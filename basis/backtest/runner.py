"""Phase 5 entry point:  python -m basis backtest [--split dev|holdout] [--app ...]

Runs the walk-forward harness for every app in the split, scores each fold, pools them into the Product
Understanding Score with a bootstrap 95% interval, and stores everything (database + JSON).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, Callable

from sqlalchemy import select

from .. import db
from .. import recipe as recipes
from ..config import get_settings
from ..jsonutil import jsonable
from .harness import HARNESS, build_folds
from .score import bootstrap, classic_metrics, components, evaluate_fold

log = logging.getLogger(__name__)


def split_apps(split: str) -> list[str]:
    """dev = apps the loop may learn from; holdout = the final exam. Only apps that have reviews."""
    with db.connect() as conn:
        rows = conn.execute(select(db.apps.c.app_key, db.apps.c.holdout)).all()
        have = {r[0] for r in conn.execute(select(db.reviews.c.app_key).distinct())}
    if split == "dev":
        return sorted(k for k, h in rows if not h and k in have)
    if split == "holdout":
        return sorted(k for k, h in rows if h and k in have)
    raise ValueError(f"unknown split '{split}'")


def run_backtest(apps: list[str] | None = None, split: str = "dev", recipe: dict | None = None, embedder=None,
                 persist: bool = True, progress: Callable[[str], None] | None = None,
                 use_cache: bool = True, tag_latest: bool = True, latest_name: str | None = None) -> dict[str, Any]:
    """tag_latest=False for research experiments, so `latest_<split>.json` always reflects config/recipe.yaml."""
    t0 = time.time()
    recipe = recipes.validate(recipe) if recipe is not None else recipes.load()
    apps = apps or split_apps(split)
    say = progress or (lambda m: log.info(m))
    if not apps:
        raise ValueError(f"No apps with reviews in split '{split}'.")
    folds, skipped = [], {}
    for app in apps:
        say(f"[{app}] building folds")
        try:
            fs, reason = build_folds(app, recipe, embedder, use_cache)
        except ValueError as exc:
            fs, reason = [], str(exc)
        if not fs:
            skipped[app] = reason
            say(f"[{app}] skipped: {reason}")
            continue
        for f in fs:
            r = evaluate_fold(f, recipe)
            folds.append(r)
            say(f"[{app}] fold {f.cutoff:%Y-%m-%d}: coverage {r['coverage_future']:.0%}, "
                f"issues {r['issues_scored']}, gates {'ok' if f.gates['passed'] else 'FAIL'}")
    folds = jsonable(folds)
    comp = components(folds)
    comp["metrics"] = classic_metrics(folds)
    lo, hi = bootstrap(folds)
    per_app = {}
    for app in sorted({f["app"] for f in folds}):
        c = components([f for f in folds if f["app"] == app])
        per_app[app] = {"pus": c["pus"], "parts": c["parts"], "raw": c["raw"], "valid": c["valid"]}
    result = {"split": split, "apps": apps, "skipped": skipped, "recipe_hash": recipes.recipe_hash(recipe),
              "harness": dict(HARNESS), "pus": comp.get("pus"), "ci": [round(lo, 2), round(hi, 2)],
              "components": comp, "per_app": per_app, "folds": folds, "seconds": round(time.time() - t0, 1)}
    result = jsonable(result)
    if persist and folds:
        bid = f"bt-{split}-{db.utcnow():%Y%m%d%H%M%S}-{result['recipe_hash'][:6]}-{uuid.uuid4().hex[:4]}"
        result["backtest_id"] = bid
        with db.connect() as conn:
            conn.execute(db.backtest_runs.insert().values(
                backtest_id=bid, created_at=db.utcnow(), split=split, recipe_hash=result["recipe_hash"], apps=apps,
                harness=result["harness"], pus=result["pus"], ci_low=lo, ci_high=hi, components=comp,
                per_app=per_app, units=[{k: v for k, v in f.items() if k != "rows"} for f in folds],
                seconds=result["seconds"]))
        out = get_settings().outputs_dir / "backtest"
        out.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=1)
        (out / f"{bid}.json").write_text(text, encoding="utf-8")
        if tag_latest:
            (out / f"latest_{split}.json").write_text(text, encoding="utf-8")
    if persist and latest_name:          # a single project's own backtest (kept even when every fold was skipped)
        out = get_settings().outputs_dir / "backtest"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{latest_name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def project_latest_path(app_key: str):
    return get_settings().outputs_dir / "backtest" / f"latest_app_{app_key}.json"


def load_for_project(app_key: str) -> dict[str, Any] | None:
    """The most relevant backtest for one project: its own run if newer, else the workspace dev/holdout run."""
    candidates = []
    own = project_latest_path(app_key)
    if own.exists():
        candidates.append(own)
    for split in ("dev", "holdout"):
        p = get_settings().outputs_dir / "backtest" / f"latest_{split}.json"
        if p.exists():
            candidates.append(p)
    for p in sorted(candidates, key=lambda x: x.stat().st_mtime, reverse=True):
        data = json.loads(p.read_text(encoding="utf-8"))
        if app_key in (data.get("per_app") or {}) or (p == own):
            return data
    return None


def load_latest(split: str = "dev") -> dict[str, Any] | None:
    p = get_settings().outputs_dir / "backtest" / f"latest_{split}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
