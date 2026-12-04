"""Small HTTP helper with retries and polite pacing."""
from __future__ import annotations

import logging
import random
import socket
import threading
import time
from typing import Any, Callable, TypeVar

import requests

log = logging.getLogger(__name__)
T = TypeVar("T")

# Libraries that call urlopen() without a timeout inherit this (seconds between bytes).
socket.setdefaulttimeout(45)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 Basis-research/0.1"
)

_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"})
    return _session


class RetryStats:
    def __init__(self) -> None:
        self.retries = 0


def call_with_deadline(fn: Callable[[], T], seconds: float) -> T:
    """Run fn() but give up after `seconds` no matter what.

    Socket timeouts only limit the gap between bytes; a server that trickles data (or a library that
    sets no timeout at all) can otherwise block forever. The worker thread is a daemon, so an abandoned
    call can never keep the program alive."""
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller's thread
            box["error"] = exc

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f"no complete response within {seconds:.0f}s")
    if "error" in box:
        raise box["error"]
    return box["value"]


def with_retries(fn: Callable[[], T], *, attempts: int = 5, base_delay: float = 1.5,
                 stats: RetryStats | None = None, what: str = "request", deadline: float = 90.0) -> T:
    """Call fn() with a hard deadline; on failure retry with exponential backoff + jitter."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return call_with_deadline(fn, deadline)
        except Exception as exc:  # noqa: BLE001 - we re-raise after the last attempt
            last = exc
            if attempt == attempts:
                break
            delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
            if stats is not None:
                stats.retries += 1
            log.warning("%s failed (%s: %s) — retry %d/%d in %.1fs", what, type(exc).__name__, exc, attempt, attempts - 1, delay)
            time.sleep(delay)
    assert last is not None
    raise last


def get_json(url: str, params: dict[str, Any] | None = None, timeout: float = 30, **retry_kw: Any) -> Any:
    def _do() -> Any:
        resp = session().get(url, params=params, timeout=(10, timeout))
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
    return with_retries(_do, what=f"GET {url}", **retry_kw)
