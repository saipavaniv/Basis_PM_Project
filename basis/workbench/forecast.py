"""Predictive analysis for one project: next-4-week forecasts + how well forecasting did in the backtest.

Forecasts use the SAME model and recipe that the backtest graded (backtest/forecast.py), trained on this
project's full history. Next to them we show that model's track record on this project's past folds, so a
forecast is never shown without its measured error.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .. import recipe as recipes
from ..backtest.forecast import Forecaster
from ..backtest.harness import HARNESS
from ..backtest.runner import load_latest
from ..evidence.analysis import text_severity
from ..evidence.data import build_panel
from ..jsonutil import jsonable
from . import context


def forecast(app_key: str) -> dict[str, Any]:
    f, meta, run_id = context.frame(app_key)
    ev = context.evidence(app_key)
    recipe = recipes.load()
    ids = sorted(meta)
    panel = build_panel(f, ids)
    if panel.m < 10:
        raise ValueError(f"Forecasting needs at least 10 complete weeks of history; this project has {panel.m}.")
    texts = f[f.issue_id >= 0].groupby("issue_id").text_clean.apply(lambda s: s.fillna("").tolist()[:300])
    sev = {i: text_severity(texts.get(i, [])) for i in ids}
    H = HARNESS["horizon_weeks"]
    out = Forecaster(recipe["forecast"], H, HARNESS["seed"]).fit_predict(panel, ids, sev, HARNESS["interval"])
    rows = []
    for i, p in out.items():
        v = ev["issues"].get(str(i), {})
        base = p["base8"]
        ratio = (p["pred"] + 1e-3) / (base + 1e-3)
        rows.append({"issue_id": i, "title": v.get("title"), "tier": v.get("tier"), "pred": p["pred"], "lo": p["lo"],
                     "hi": p["hi"], "naive": p["naive"], "last8": base, "change": ratio,
                     "alert": bool((v.get("alert") or {}).get("fired")), "trend_p": (v.get("trend") or {}).get("p"),
                     "growth": (v.get("trend") or {}).get("growth"),
                     "history": panel.share(i)[-16:].round(5).tolist(),
                     "flag": "rising" if ratio >= HARNESS["rise_lift"] and p["lo"] > base else
                             ("falling" if ratio <= 1 / HARNESS["rise_lift"] and p["hi"] < base else None)})
    rows.sort(key=lambda r: -r["change"])
    return jsonable({"app": app_key, "horizon_weeks": H, "interval": HARNESS["interval"],
                     "model": recipe["forecast"]["model"], "recipe_hash": recipes.recipe_hash(recipe),
                     "weeks": [w.isoformat() for w in panel.weeks[-16:]], "rows": rows,
                     "track_record": track_record(app_key),
                     "notes": ["Forecasts are of each issue's share of complaints, not absolute counts.",
                               f"{int(HARNESS['interval'] * 100)}% intervals are split-conformal; the backtest checks "
                               "how often reality landed inside them.",
                               "A forecast extrapolates recent patterns; releases and outages can break it."]})


def track_record(app_key: str) -> dict[str, Any] | None:
    from ..backtest.runner import load_for_project
    for bt in (load_for_project(app_key), load_latest("dev"), load_latest("holdout")):
        if not bt:
            continue
        folds = [fo for fo in bt["folds"] if fo["app"] == app_key]
        if folds:
            return {"split": bt.get("split"), "backtest_id": bt.get("backtest_id"), "recipe_hash": bt.get("recipe_hash"),
                    "per_app": bt["per_app"].get(app_key), "metrics": metrics(folds),
                    "folds": [{k: fo.get(k) for k in ("fold", "cutoff", "end", "issues_scored", "coverage_future",
                                                       "tae_model", "tae_naive", "interval_hits", "interval_n",
                                                       "spearman", "rising", "alerts", "alert_precision", "alert_recall")}
                              for fo in folds],
                    "points": [{"fold": fo["fold"], "issue_id": r["issue_id"], "y": r["y"], "pred": r["pred"],
                                "naive": r["naive"], "lo": r["lo"], "hi": r["hi"]}
                               for fo in folds for r in fo.get("rows", [])]}
    return None


def metrics(folds: list[dict]) -> dict[str, Any]:
    from ..backtest.score import classic_metrics
    return classic_metrics(folds)
