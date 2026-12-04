"""One small interface over LLM providers.

Providers
  anthropic — ANTHROPIC_API_KEY (+ optional LLM_MODEL)
  openai    — OPENAI_API_KEY + LLM_MODEL (+ OPENAI_BASE_URL for any OpenAI-compatible server,
              e.g. a local Ollama/LM Studio, Groq, Together, Gemini's OpenAI endpoint)
  callable  — any Python function(prompt:str, system:str) -> str  (tests, notebooks)

Everything the LLM produces is cached and labelled with the provider/model so
results are reproducible and costs are not paid twice.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from .config import get_settings

log = logging.getLogger(__name__)

DEFAULT_ANTHROPIC_MODEL = "claude-haiku-5-5"


class LLMError(RuntimeError):
    pass


@dataclass
class LLM:
    name: str
    _fn: Callable[[str, str, int], str]
    calls: int = 0
    seconds: float = 0.0
    cache: dict[str, str] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def complete(self, prompt: str, system: str = "", max_tokens: int = 1500) -> str:
        key = hashlib.sha1(f"{system}\n---\n{prompt}".encode()).hexdigest()
        if key in self.cache:
            return self.cache[key]
        t = time.time()
        out = self._fn(prompt, system, max_tokens)
        with self._lock:                       # safe when issues are labelled in parallel threads
            self.seconds += time.time() - t
            self.calls += 1
            self.cache[key] = out
        return out

    def complete_json(self, prompt: str, system: str = "", max_tokens: int = 1500, retries: int = 2) -> Any:
        last_err: Exception | None = None
        p = prompt
        for _ in range(retries + 1):
            raw = self.complete(p, system, max_tokens)
            try:
                return parse_json(raw)
            except ValueError as exc:
                last_err = exc
                p = prompt + "\n\nReturn ONLY valid JSON. No prose, no markdown fences."
        raise LLMError(f"{self.name}: could not parse JSON ({last_err})")


def parse_json(raw: str) -> Any:
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("[", "]"), ("{", "}")):
        a, b = s.find(open_c), s.rfind(close_c)
        if a != -1 and b > a:
            try:
                return json.loads(s[a:b + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"no JSON found in: {raw[:200]!r}")


class _Skip(LLMError):
    """This model can't serve the request now (retired, overloaded, out of quota): try the next model."""


_RETIRED = re.compile(r"no longer available|not found|is not supported|does not exist|deprecated|unknown model",
                      re.I)
_DAILY = re.compile(r"per ?day|PerDay|daily|quota", re.I)


class _RateGate:
    """Spaces calls so a free tier's requests-per-minute limit is never hit (shared by all threads)."""

    def __init__(self, rpm: float | None):
        self.interval = 60.0 / rpm if rpm and rpm > 0 else 0.0
        self.next_at = 0.0
        self.lock = threading.Lock()

    def wait(self) -> None:
        if not self.interval:
            return
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next_at)
            self.next_at = at + self.interval
        if at > now:
            time.sleep(at - now)


def _post_with_retries(url: str, headers: dict, body: dict, attempts: int = 4, timeout: float = 60,
                       gate: _RateGate | None = None) -> dict:
    delay = 3.0
    for attempt in range(1, attempts + 1):
        if gate:
            gate.wait()
        try:
            r = requests.post(url, headers=headers, json=body, timeout=timeout)
        except requests.RequestException as exc:
            if attempt == attempts:
                raise _Skip(f"no response ({type(exc).__name__})") from exc
            time.sleep(delay); delay *= 2
            continue
        if r.status_code in (400, 404) and _RETIRED.search(r.text):
            raise _Skip(f"HTTP {r.status_code}: model unavailable")
        if r.status_code == 429 and _DAILY.search(r.text) and "minute" not in r.text.lower():
            raise _Skip("HTTP 429: daily quota used up")
        if r.status_code in (429, 500, 502, 503, 504, 529):
            if attempt == attempts:
                raise _Skip(f"HTTP {r.status_code}: busy")
            retry_after = r.headers.get("retry-after")
            time.sleep(min(60.0, float(retry_after)) if retry_after and retry_after.isdigit() else delay)
            delay *= 2
            continue
        if r.status_code >= 400:
            raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r.json()
    raise LLMError("unreachable")


def _anthropic(api_key: str, model: str) -> Callable[[str, str, int], str]:
    def call(prompt: str, system: str, max_tokens: int) -> str:
        body: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "temperature": 0,
                                "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        data = _post_with_retries("https://api.anthropic.com/v1/messages",
                                  {"x-api-key": api_key, "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"}, body)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    return call


GEMINI_FREE_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest"]


def _openai(api_key: str, models: list[str], base_url: str | None, reasoning_effort: str | None = None,
            rpm: float | None = None) -> Callable[[str, str, int], str]:
    """OpenAI-compatible chat completions with a fallback list: when a model is retired, overloaded or out of
    daily quota, the next one is used, and the first model that answers is remembered."""
    url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    gate = _RateGate(rpm)
    state = {"order": list(models), "effort_ok": True}
    lock = threading.Lock()

    def one(model: str, prompt: str, system: str, max_tokens: int) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict[str, Any] = {"model": model, "messages": msgs, "max_tokens": max_tokens, "temperature": 0}
        if reasoning_effort and state["effort_ok"]:
            body["reasoning_effort"] = reasoning_effort
        headers = {"Authorization": f"Bearer {api_key}", "content-type": "application/json"}
        try:
            data = _post_with_retries(url, headers, body, gate=gate)
        except LLMError as exc:
            if "reasoning" in str(exc).lower() and "reasoning_effort" in body:   # model doesn't take the option
                state["effort_ok"] = False
                body.pop("reasoning_effort")
                data = _post_with_retries(url, headers, body, gate=gate)
            else:
                raise
        try:
            return data["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected response: {str(data)[:300]}") from exc

    def call(prompt: str, system: str, max_tokens: int) -> str:
        problems = []
        for model in list(state["order"]):
            try:
                out = one(model, prompt, system, max_tokens)
            except _Skip as exc:
                problems.append(f"{model}: {exc}")
                log.warning("LLM %s skipped: %s", model, exc)
                continue
            if state["order"][0] != model:          # remember the model that works
                with lock:
                    state["order"].remove(model)
                    state["order"].insert(0, model)
                log.info("LLM now using %s", model)
            return out
        raise LLMError("no model answered: " + "; ".join(problems))

    call.models = state["order"]  # type: ignore[attr-defined]
    return call


def _model_list(s) -> list[str]:
    models = [m.strip() for m in (s.llm_model or "").split(",") if m.strip()]
    if "generativelanguage.googleapis.com" in (s.openai_base_url or ""):
        models += [m for m in GEMINI_FREE_MODELS if m not in models]   # free-tier fallbacks
    return models


def _default_rpm(s) -> float | None:
    if s.llm_rpm:
        return float(s.llm_rpm)
    if "generativelanguage.googleapis.com" in (s.openai_base_url or ""):
        return 12.0                                    # free tier allows 15 a minute on Flash-Lite
    return None


_registered: LLM | None = None


def register_callable(fn: Callable[[str, str], str], name: str = "callable") -> LLM:
    """Plug in any function (used by tests and by notebook environments with their own LLM helper)."""
    global _registered
    _registered = LLM(name, lambda p, s, m: fn(p, s))
    return _registered


_clients: dict[tuple, LLM] = {}
_cache_lock = threading.Lock()


def get_llm(mode: str = "auto") -> LLM | None:
    """auto → registered callable, else configured provider if its key exists, else None."""
    s = get_settings()
    if mode == "none":
        return None
    if mode in ("auto", "callable") and _registered is not None:
        return _registered
    provider = s.llm_provider if mode == "auto" else mode
    if provider == "anthropic" and s.anthropic_api_key:
        model = s.llm_model or DEFAULT_ANTHROPIC_MODEL
        return LLM(f"anthropic:{model}", _anthropic(s.anthropic_api_key, model))
    if provider == "openai" and s.openai_api_key:
        models = _model_list(s)
        if not models:
            raise LLMError("Set LLM_MODEL when using LLM_PROVIDER=openai")
        key = (s.openai_api_key, tuple(models), s.openai_base_url, s.llm_reasoning_effort, _default_rpm(s))
        with _cache_lock:                    # one client per config, so the working model and rate gate are shared
            if key not in _clients:
                _clients[key] = LLM(f"openai:{models[0]}", _openai(s.openai_api_key, models, s.openai_base_url,
                                                                   s.llm_reasoning_effort, _default_rpm(s)))
            return _clients[key]
    if mode not in ("auto",):
        raise LLMError(f"LLM provider '{provider}' selected but no API key found in the environment/.env")
    return None


def llm_status() -> dict[str, Any]:
    """Why AI assist is on or off, without making a network call (cheap; used by /api/health)."""
    s = get_settings()
    provider = (s.llm_provider or "").lower()
    try:
        m = get_llm("auto")
    except LLMError as exc:
        return {"on": False, "name": None, "reason": str(exc)}
    if m is not None:
        return {"on": True, "name": m.name, "reason": None}
    if provider in ("none", "off", ""):
        return {"on": False, "name": None, "reason": "LLM_PROVIDER is 'none'"}
    if provider == "anthropic":
        return {"on": False, "name": None, "reason": "LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set"}
    if provider == "openai":
        return {"on": False, "name": None, "reason": "LLM_PROVIDER=openai but OPENAI_API_KEY is not set"}
    return {"on": False, "name": None, "reason": f"unknown LLM_PROVIDER '{s.llm_provider}' (use anthropic, openai or none)"}


def check(verbose: bool = True) -> dict[str, Any]:
    """Make one real call. On failure for an OpenAI-compatible server, list the models the key can use."""
    st = llm_status()
    out: dict[str, Any] = dict(st)
    if not st["on"]:
        return out
    m = get_llm("auto")
    t = time.time()
    try:
        reply = m.complete(f"Reply with the single word: ready ({int(t)})", max_tokens=200)
        used = getattr(m._fn, "models", [None])[0]
        out.update(ok=True, reply=(reply or "").strip()[:80], seconds=round(time.time() - t, 2), model_used=used)
        if not (reply or "").strip():
            out["hint"] = ("The model answered with no text. Thinking models can spend the whole token budget "
                           "thinking: set LLM_REASONING_EFFORT=low (or none / minimal) in .env.")
    except LLMError as exc:
        out.update(ok=False, error=str(exc)[:400])
        s = get_settings()
        if s.llm_provider == "openai" and s.openai_api_key:
            try:
                url = (s.openai_base_url or "https://api.openai.com/v1").rstrip("/") + "/models"
                r = requests.get(url, headers={"Authorization": f"Bearer {s.openai_api_key}"}, timeout=30)
                if r.ok:
                    ids = sorted(str(d.get("id", "")).removeprefix("models/") for d in r.json().get("data", []))
                    out["available_models"] = [i for i in ids if i][:60]
            except requests.RequestException:
                pass
    return out
