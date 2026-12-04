"""Who proposes the next experiment?

  llm     an LLM reads research/program.md, the current best recipe, the knob space and the lab notebook,
          and proposes ONE idea (1–3 knob changes) with a reason. Validated against SPACE; on any failure
          we fall back to `mutate` so the loop never stalls.
  optuna  Tree-structured Parzen Estimator (Bayesian optimisation) over the fast knobs.
  mutate  adaptive local search: perturb 1–2 knobs around the best recipe; knobs that produced wins are
          chosen more often (a simple bandit); step sizes shrink after many misses.
"""
from __future__ import annotations

import json
import logging
import random
from typing import Any

import yaml

from .. import recipe as recipes
from ..llm import LLM, LLMError

log = logging.getLogger(__name__)


def knob_names(fast_only: bool) -> list[str]:
    return [p for p, k in recipes.SPACE.items() if k.scored and not (fast_only and k.slow)]


class Proposer:
    name = "base"

    def propose(self, best: dict, history: list[dict]) -> dict[str, Any]:  # pragma: no cover - interface
        raise NotImplementedError

    def observe(self, proposal: dict, score: float | None, kept: bool) -> None:
        pass


class MutateProposer(Proposer):
    name = "mutate"

    def __init__(self, seed: int = 0, fast_only: bool = False, slow_prob: float = 0.15):
        self.rng = random.Random(seed)
        self.fast_only = fast_only
        self.slow_prob = slow_prob
        self.wins: dict[str, float] = {}
        self.tries: dict[str, float] = {}
        self.misses_in_row = 0

    def _pick(self) -> list[str]:
        slow = [p for p in knob_names(False) if recipes.SPACE[p].slow]
        fast = knob_names(True)
        pool = slow if (not self.fast_only and self.rng.random() < self.slow_prob) else fast
        # Thompson-style weights: (wins+1)/(tries+2)
        weights = [(self.wins.get(p, 0) + 1) / (self.tries.get(p, 0) + 2) for p in pool]
        n = 1 if self.rng.random() < 0.6 else 2
        picks: list[str] = []
        while len(picks) < n:
            p = self.rng.choices(pool, weights=weights)[0]
            if p not in picks:
                picks.append(p)
        return picks

    def _mutate(self, path: str, current: Any) -> Any:
        k = recipes.SPACE[path]
        scale = 1.0 if self.misses_in_row < 8 else 0.5
        if k.kind in ("float", "int"):
            step = (k.step or (k.high - k.low) / 10) * scale
            for _ in range(10):
                new = current + self.rng.choice([-1, 1]) * step * self.rng.choice([1, 1, 2])
                new = recipes.coerce(path, new)
                if new != current:
                    return new
            return recipes.coerce(path, self.rng.uniform(k.low, k.high))
        if k.kind == "choice":
            return self.rng.choice([c for c in k.choices if c != current])
        if k.kind == "subset":
            cur = list(current)
            f = self.rng.choice(list(k.choices))
            if f in cur and len(cur) > 1:
                cur.remove(f)
            elif f not in cur:
                cur.append(f)
            return cur
        return current

    def propose(self, best: dict, history: list[dict]) -> dict[str, Any]:
        changes = {}
        for p in self._pick():
            changes[p] = self._mutate(p, recipes.get(best, p))
        desc = "; ".join(f"{p}: {_fmt(recipes.get(best, p))} → {_fmt(v)}" for p, v in changes.items())
        return {"changes": changes, "description": desc, "proposer": self.name}

    def observe(self, proposal: dict, score: float | None, kept: bool) -> None:
        for p in proposal.get("changes", {}):
            self.tries[p] = self.tries.get(p, 0) + 1
            if kept:
                self.wins[p] = self.wins.get(p, 0) + 1
        self.misses_in_row = 0 if kept else self.misses_in_row + 1


class OptunaProposer(Proposer):
    name = "optuna"

    def __init__(self, seed: int = 0, fast_only: bool = True):
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        self.optuna = optuna
        self.study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
        self.knobs = knob_names(fast_only)
        self.trial = None

    def propose(self, best: dict, history: list[dict]) -> dict[str, Any]:
        if not self.study.trials:
            # anchor the search at the current best so TPE starts from what we know works
            self.study.enqueue_trial(self._encode(best))
        t = self.study.ask()
        changes = {}
        for p in self.knobs:
            k = recipes.SPACE[p]
            if k.kind == "float":
                v = t.suggest_float(p, k.low, k.high)
            elif k.kind == "int":
                v = t.suggest_int(p, int(k.low), int(k.high))
            elif k.kind == "choice":
                v = t.suggest_categorical(p, list(k.choices))
            else:
                v = [f for f in k.choices if t.suggest_categorical(f"{p}.{f}", [True, False])]
                v = v or ["mean4"]
            if recipes.coerce(p, v) != recipes.get(best, p):
                changes[p] = v
        self.trial = t
        return {"changes": changes, "description": f"TPE sample #{t.number} ({len(changes)} knobs differ)",
                "proposer": self.name, "replace": True}

    def _encode(self, recipe: dict) -> dict:
        out = {}
        for p in self.knobs:
            k = recipes.SPACE[p]
            v = recipes.get(recipe, p)
            if k.kind == "subset":
                for f in k.choices:
                    out[f"{p}.{f}"] = f in v
            else:
                out[p] = v
        return out

    def observe(self, proposal: dict, score: float | None, kept: bool) -> None:
        if self.trial is not None:
            self.study.tell(self.trial, score if score is not None else 0.0)
            self.trial = None


LLM_SYSTEM = "You are a meticulous ML research engineer running careful, one-idea-at-a-time experiments."
LLM_PROMPT = """{program}

## Current best recipe (PUS {best_pus})
```yaml
{recipe}
```

## Knobs you may change (path: kind [low, high] or choices){slow_note}
{space}

## Lab notebook (most recent last)
{history}

Propose the NEXT experiment. Think about what the notebook says worked and what didn't; do not repeat a
discarded change. Return JSON only:
{{"description": "<hypothesis → change, like a commit message>", "changes": {{"<knob.path>": <value>, ...}}}}
Change 1 to 3 knobs."""


class LLMProposer(Proposer):
    name = "llm"

    def __init__(self, llm: LLM, program: str, fast_only: bool = False, seed: int = 0):
        self.llm = llm
        self.program = program
        self.fast_only = fast_only
        self.fallback = MutateProposer(seed, fast_only)

    def propose(self, best: dict, history: list[dict]) -> dict[str, Any]:
        space = "\n".join(
            f"- {p}: {k.kind} " + (f"{list(k.choices)}" if k.kind in ("choice", "subset") else f"[{k.low}, {k.high}]")
            + (" (slow)" if k.slow else "") + (f" — {k.doc}" if k.doc else "")
            for p, k in recipes.SPACE.items() if k.scored and not (self.fast_only and k.slow))
        hist = "\n".join(f"#{h['exp_id']} {h['status']:<8} PUS {h.get('pus') or 0:.2f} Δ{h.get('delta') or 0:+.2f} "
                         f"P(better)={h.get('p_improve') or 0:.2f}  {h.get('description', '')[:140]}"
                         for h in history[-25:]) or "(empty)"
        prompt = LLM_PROMPT.format(program=self.program[:6000], best_pus=f"{history[-1]['pus']:.2f}" if history else "?",
                                   recipe=yaml.safe_dump(best, sort_keys=False), space=space, history=hist,
                                   slow_note=" — only FAST knobs this session" if self.fast_only else "")
        try:
            out = self.llm.complete_json(prompt, system=LLM_SYSTEM, max_tokens=600)
            changes = {}
            for p, v in (out.get("changes") or {}).items():
                if p in recipes.SPACE and recipes.SPACE[p].scored and not (self.fast_only and recipes.SPACE[p].slow):
                    changes[p] = recipes.coerce(p, v)
            changes = {p: v for p, v in list(changes.items())[:3] if v != recipes.get(best, p)}
            if not changes:
                raise LLMError("no valid changes proposed")
            return {"changes": changes, "description": str(out.get("description", ""))[:300], "proposer": self.name}
        except (LLMError, AttributeError, TypeError, ValueError, recipes.RecipeError) as exc:
            log.warning("LLM proposal failed (%s); using local search instead", exc)
            p = self.fallback.propose(best, history)
            p["proposer"] = "mutate(fallback)"
            return p

    def observe(self, proposal: dict, score: float | None, kept: bool) -> None:
        self.fallback.observe(proposal, score, kept)


def make_proposer(kind: str, *, seed: int, fast_only: bool, program: str) -> Proposer:
    if kind in ("auto", "llm"):
        from ..llm import get_llm
        model = get_llm("auto")
        if model is not None:
            return LLMProposer(model, program, fast_only, seed)
        if kind == "llm":
            raise LLMError("--proposer llm needs an LLM key (see .env.example)")
    if kind == "optuna":
        return OptunaProposer(seed, fast_only=fast_only)
    # without an LLM, local search around the hand-tuned recipe is far more sample-efficient than
    # global Bayesian search over 30+ knobs when we can afford only tens of experiments
    return MutateProposer(seed, fast_only)


def _fmt(v: Any) -> str:
    return json.dumps(v) if isinstance(v, list) else str(v)
