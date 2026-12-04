"""Scoring: the Product Understanding Score (PUS, 0–100) and its parts.

Each fold asks five questions about the future we did NOT see:

  coverage     Did our map of problems (built before T) explain next month's complaints?
               share of future complaints that land in a known issue
  forecast     Did we predict how big each problem would be?
               skill vs the naive "same as last 4 weeks" forecast: 1 − Σ|error_model| / Σ|error_naive|
  rising       Did we flag the problems that went on to grow ≥1.5×?
               average precision of our rise score, normalised by the base rate (0 = random, 1 = perfect)
  priority     Did the problems we ranked as most important actually cost the most stars next month?
               Spearman correlation of priority at T with realised rating drag after T
  calibration  When we said "80% interval", was it right ~80% of the time?

  PUS = 100 × Σ weight × part   (weights fixed in the harness)

Uncertainty: folds are resampled (bootstrap) to give a 95% interval, and two recipes are compared on the
SAME folds (paired bootstrap) so the Phase 6 loop only keeps changes that beat noise.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from .. import recipe as recipes
from ..evidence import stats
from ..evidence.analysis import analyze, text_severity
from ..evidence.data import build_panel
from .forecast import Forecaster
from .harness import HARNESS, Fold


def realized_drag(frame: pd.DataFrame, start, end, ids) -> dict[int, float]:
    w = frame[(frame.created_at >= start) & (frame.created_at < end)]
    if w.empty:
        return {i: 0.0 for i in ids}
    stars = w.rating.clip(1, 5).to_numpy(float)
    lab = w.issue_id.to_numpy()
    N = len(stars)
    tot = stars.sum()
    out = {}
    for i in ids:
        m = lab == i
        n = int(m.sum())
        if n == 0 or n == N:
            out[i] = 0.0
            continue
        mi = stars[m].mean()
        mr = (tot - stars[m].sum()) / (N - n)
        out[i] = n / N * (mr - mi)
    return out


def evaluate_fold(fold: Fold, recipe: dict) -> dict[str, Any]:
    recipe = recipes.validate(recipe)
    H = HARNESS["horizon_weeks"]
    T, end = fold.cutoff, fold.end
    train = fold.frame[fold.frame.created_at < T]
    future = fold.frame[fold.frame.created_at >= T]
    ids_all = sorted(fold.meta)
    sizes = train[train.issue_id >= 0].issue_id.value_counts()
    ids = [i for i in ids_all if sizes.get(i, 0) >= HARNESS["min_issue_train"]]

    # --- the evidence engine, "as of" T (exactly the code Phase 4 runs today)
    ana = analyze(train, fold.meta, recipe, T, with_versions=False, with_impact=False)
    panel = build_panel(train, ids_all, T)

    # --- forecasts
    texts = train[train.issue_id >= 0].groupby("issue_id").text_clean.apply(lambda s: s.fillna("").tolist()[:300])
    severity = {i: text_severity(texts.get(i, [])) for i in ids}
    fc = Forecaster(recipe["forecast"], H, HARNESS["seed"]).fit_predict(panel, ids, severity, HARNESS["interval"])

    # --- what actually happened
    fc_comp = future[future.is_complaint]
    n_future = len(fc_comp)
    k_future = fc_comp[fc_comp.issue_id >= 0].issue_id.value_counts()
    drag = realized_drag(fold.frame, T, end, ids)

    rows = []
    for i in ids:
        f = fc.get(i)
        if f is None:
            continue
        y = float(k_future.get(i, 0)) / n_future if n_future else 0.0
        iss = ana["issues"].get(i, {})
        alert = bool(iss.get("alert") and iss["alert"].get("fired"))
        base = f["base8"]
        rise = int(y >= HARNESS["rise_lift"] * base and k_future.get(i, 0) >= HARNESS["rise_min_count"]
                   and not fold.meta[i].get("general"))
        ratio = (f["pred"] + 1e-3) / (base + 1e-3)
        rows.append({"issue_id": i, "y": y, "pred": f["pred"], "naive": f["naive"], "lo": f["lo"], "hi": f["hi"],
                     "base8": base, "rise": rise, "rise_score": math.log(ratio) + (1.0 if alert else 0.0),
                     "alert": alert, "priority": iss.get("priority", {}).get("score", 0.0), "drag": drag.get(i, 0.0),
                     "k_future": int(k_future.get(i, 0))})
    r = pd.DataFrame(rows)
    test_labels = fc_comp.issue_id.to_numpy()
    out: dict[str, Any] = {
        "fold": fold.fold_id, "app": fold.app_key, "cutoff": T.isoformat(), "end": end.isoformat(),
        "gates": fold.gates, "issues_scored": int(len(r)), "train_complaints": int(train.is_complaint.sum()),
        "future_complaints": int(n_future),
        "coverage_future": float((test_labels >= 0).mean()) if n_future else 0.0,
        "coverage_train": fold.gates["coverage"],
    }
    if r.empty:
        out.update({"tae_model": 0.0, "tae_naive": 0.0, "interval_hits": 0, "interval_n": 0, "spearman": float("nan"),
                    "rows": []})
        return out
    out.update({
        "tae_model": float(np.abs(r.pred - r.y).sum()),
        "tae_naive": float(np.abs(r.naive - r.y).sum()),
        "interval_hits": int(((r.y >= r.lo) & (r.y <= r.hi)).sum()), "interval_n": int(len(r)),
        "interval_width": float((r.hi - r.lo).mean()),
        "spearman": stats.spearman(r.priority, r.drag) if len(r) >= 5 else float("nan"),
        "ndcg10": ndcg(r.priority.to_numpy(), np.clip(r.drag.to_numpy(), 0, None), 10),
        "rising": int(r.rise.sum()), "alerts": int(r.alert.sum()),
        "alert_precision": float(r[r.alert].rise.mean()) if r.alert.any() else None,
        "alert_recall": float(r[r.rise == 1].alert.mean()) if r.rise.any() else None,
        "rows": r[["issue_id", "y", "pred", "naive", "lo", "hi", "rise", "rise_score", "alert", "priority", "drag",
                   "k_future"]].round(6).to_dict("records"),
    })
    return out


def ndcg(score: np.ndarray, gain: np.ndarray, k: int) -> float:
    if len(score) == 0 or gain.sum() <= 0:
        return float("nan")
    order = np.argsort(-score)[:k]
    disc = 1 / np.log2(np.arange(2, len(order) + 2))
    dcg = float((gain[order] * disc).sum())
    ideal = float((np.sort(gain)[::-1][:k] * disc[:min(k, len(gain))]).sum())
    return dcg / ideal if ideal > 0 else float("nan")


# --------------------------------------------------------------------------- aggregation
def components(folds: list[dict[str, Any]]) -> dict[str, Any]:
    """Pool fold results into the five parts of the PUS (each 0..1) + the raw numbers behind them."""
    if not folds:
        return {"valid": False, "reason": "no folds"}
    cov = float(np.mean([f["coverage_future"] for f in folds]))
    tm = sum(f["tae_model"] for f in folds)
    tn = sum(f["tae_naive"] for f in folds)
    skill = 1 - tm / tn if tn > 0 else 0.0
    ys, sc = [], []
    for f in folds:
        for r in f.get("rows", []):
            ys.append(r["rise"])
            sc.append(r["rise_score"])
    base_rate = float(np.mean(ys)) if ys else 0.0
    ap = stats.average_precision(ys, sc) if ys and sum(ys) else float("nan")
    rising = (ap - base_rate) / (1 - base_rate) if np.isfinite(ap) and base_rate < 1 else 0.0
    sp = [(f["spearman"], f["issues_scored"]) for f in folds
          if f.get("spearman") is not None and np.isfinite(f["spearman"])]
    rho = float(np.average([s for s, _ in sp], weights=[w for _, w in sp])) if sp else 0.0
    hits = sum(f["interval_hits"] for f in folds)
    n = sum(f["interval_n"] for f in folds)
    cover = hits / n if n else 0.0
    target = HARNESS["interval"]
    parts = {"coverage": cov, "forecast": float(np.clip(0.5 + skill, 0, 1)), "rising": float(np.clip(rising, 0, 1)),
             "priority": (rho + 1) / 2, "calibration": max(0.0, 1 - abs(cover - target) / target)}
    w = HARNESS["weights"]
    pus = 100 * sum(w[k] * parts[k] for k in w)
    pass_rate = float(np.mean([f["gates"]["passed"] for f in folds]))
    return {"pus": round(pus, 3), "parts": {k: round(v, 4) for k, v in parts.items()},
            "raw": {"coverage_future": round(cov, 4), "forecast_skill": round(skill, 4), "tae_model": round(tm, 4),
                    "tae_naive": round(tn, 4), "rising_ap": None if not np.isfinite(ap) else round(ap, 4),
                    "rising_base_rate": round(base_rate, 4), "priority_spearman": round(rho, 4),
                    "interval_coverage": round(cover, 4), "issues_scored": n, "folds": len(folds)},
            "gate_pass_rate": round(pass_rate, 3), "valid": pass_rate >= HARNESS["gates"]["min_pass_rate"]}


def bootstrap(folds: list[dict[str, Any]], B: int | None = None, seed: int = 0) -> tuple[float, float]:
    B = B or HARNESS["bootstrap"]
    if len(folds) < 2:
        p = components(folds).get("pus", 0.0)
        return p, p
    rng = np.random.default_rng(seed)
    vals = [components([folds[j] for j in rng.integers(0, len(folds), len(folds))])["pus"] for _ in range(B)]
    return float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))


def paired(new: list[dict[str, Any]], old: list[dict[str, Any]], B: int | None = None, seed: int = 0) -> dict[str, float]:
    """P(new recipe beats old) by resampling the SAME folds for both (folds matched by id)."""
    B = B or HARNESS["bootstrap"]
    a = {f["fold"]: f for f in new}
    b = {f["fold"]: f for f in old}
    common = sorted(set(a) & set(b))
    if not common:
        return {"delta": float("nan"), "p_improve": 0.0, "folds": 0}
    A = [a[k] for k in common]
    Bf = [b[k] for k in common]
    delta = components(A)["pus"] - components(Bf)["pus"]
    rng = np.random.default_rng(seed)
    wins = 0
    for _ in range(B):
        idx = rng.integers(0, len(common), len(common))
        d = components([A[j] for j in idx])["pus"] - components([Bf[j] for j in idx])["pus"]
        wins += d > 0
    return {"delta": round(delta, 3), "p_improve": round(wins / B, 3), "folds": len(common)}


def classic_metrics(folds: list[dict]) -> dict[str, Any]:
    """Classic forecast + detection metrics from backtest rows (MAE, RMSE, directional accuracy, P/R/F1)."""
    rows = [r for fo in folds for r in fo.get("rows", [])]
    if not rows:
        return {}
    y = np.array([r["y"] for r in rows])
    p = np.array([r["pred"] for r in rows])
    nv = np.array([r["naive"] for r in rows])
    lo = np.array([r["lo"] for r in rows])
    hi = np.array([r["hi"] for r in rows])
    moved = np.abs(y - nv) > 0.005                       # ignore issues that didn't really move
    dir_acc = float((np.sign(p - nv)[moved] == np.sign(y - nv)[moved]).mean()) if moved.any() else None
    rise = np.array([r["rise"] for r in rows], bool)
    alert = np.array([r["alert"] for r in rows], bool)
    tp = int((rise & alert).sum())
    prec = tp / alert.sum() if alert.sum() else None
    rec = tp / rise.sum() if rise.sum() else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
    return {"n": len(rows), "mae": float(np.abs(p - y).mean()), "mae_naive": float(np.abs(nv - y).mean()),
            "rmse": float(np.sqrt(((p - y) ** 2).mean())), "rmse_naive": float(np.sqrt(((nv - y) ** 2).mean())),
            "directional_accuracy": dir_acc, "interval_coverage": float(((y >= lo) & (y <= hi)).mean()),
            "interval_width": float((hi - lo).mean()),
            "emerging": {"rising": int(rise.sum()), "alerts": int(alert.sum()), "true_positives": tp,
                         "precision": prec, "recall": rec, "f1": f1}}
