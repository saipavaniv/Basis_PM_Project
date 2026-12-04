"""Forecast each issue's share of complaints over the next H weeks, with calibrated intervals.

Models (chosen by recipe.forecast.model):
  naive     pooled share of the last 4 weeks (the baseline every model must beat)
  ewma      exponentially weighted share
  glm       quasi-binomial logistic trend over the lookback window, extrapolated with damping
  hgb       gradient-boosted trees (Poisson loss) trained on this app's own history: every past week is
            an "origin" with features computed from the weeks before it and the realised next-H-week share
            as target. Features are a registry (FEATURES) the Phase 6 loop selects from.
  ensemble  mean of ewma, glm and hgb

Intervals are SPLIT-CONFORMAL: the most recent origins are held out, the model's normalised errors
there give a quantile, and that quantile scales binomial-style uncertainty. Distribution-free coverage
guarantees (under exchangeability), and Phase 5 checks the realised coverage.
"""
from __future__ import annotations

import math
import warnings
from typing import Any, Callable

import numpy as np

from ..evidence import stats
from ..evidence.data import Panel


def _pool(k, n, w):
    kk, nn = float(k[-w:].sum()), float(n[-w:].sum())
    return kk / nn if nn else 0.0


def _ewma(x: np.ndarray, alpha: float) -> float:
    if len(x) == 0:
        return 0.0
    v = float(x[0])
    for a in x[1:]:
        v = alpha * float(a) + (1 - alpha) * v
    return v


def _ols_slope(y: np.ndarray) -> float:
    if len(y) < 3:
        return 0.0
    t = np.arange(len(y), dtype=float)
    t -= t.mean()
    den = float((t * t).sum())
    return float((t * (y - y.mean())).sum() / den) if den else 0.0


# feature name → f(ctx) ; ctx has k, n (history up to the origin), share series, rating series, severity, cfg
FEATURES: dict[str, Callable[[dict], float]] = {
    "lag1": lambda c: float(c["s"][-1]) if len(c["s"]) else 0.0,
    "lag2": lambda c: float(c["s"][-2]) if len(c["s"]) > 1 else 0.0,
    "mean4": lambda c: _pool(c["k"], c["n"], 4),
    "mean8": lambda c: _pool(c["k"], c["n"], 8),
    "ewma": lambda c: _ewma(c["s"], c["cfg"]["ewma_alpha"]),
    "slope8": lambda c: _ols_slope(c["s"][-c["cfg"]["lookback_weeks"]:]) / (_pool(c["k"], c["n"], 8) + 1e-3),
    "volume": lambda c: math.log1p(float(c["n"][-4:].sum())),
    "age": lambda c: min(52.0, float(len(c["k"]) - int(np.argmax(c["k"] > 0)))) / 52 if c["k"].sum() else 0.0,
    "rating": lambda c: float(np.nanmean(c["r"][-8:])) if np.isfinite(c["r"][-8:]).any() else 2.0,
    "severity": lambda c: float(c["severity"]),
    "zero_frac": lambda c: float((c["k"][-8:] == 0).mean()),
    "trend_z": lambda c: float(np.clip(c["trend"].z, -10, 10)),
    "share_all": lambda c: float(c["k"].sum() / max(1.0, c["n"].sum())),
}


def _ctx(panel: Panel, i: int, o: int, cfg: dict, severity: float) -> dict[str, Any]:
    k = panel.counts[i][:o]
    n = panel.complaints[:o]
    s = np.where(n > 0, k / np.maximum(n, 1), 0.0)
    lb = cfg["lookback_weeks"]
    return {"k": k, "n": n, "s": s, "r": panel.ratings[i][:o], "severity": severity, "cfg": cfg,
            "trend": stats.binomial_trend(k[-lb:], n[-lb:])}


def _glm_pred(ctx: dict, H: int, damping: float) -> float:
    tr = ctx["trend"]
    w = tr.weeks
    if w < 3 or not np.isfinite(tr.slope):
        return _pool(ctx["k"], ctx["n"], 4)
    t_future = (w - 1) / 2 + damping * (H + 1) / 2          # centre of the window → middle of the horizon
    eta = max(-30.0, min(30.0, tr.intercept + tr.slope * t_future))
    return 1 / (1 + math.exp(-eta))


def _row(panel: Panel, i: int, o: int, cfg: dict, H: int, severity: float) -> dict[str, float]:
    c = _ctx(panel, i, o, cfg, severity)
    row = {f: FEATURES[f](c) for f in FEATURES}
    row["_naive"] = row["mean4"]
    row["_ewma"] = row["ewma"]
    row["_glm"] = _glm_pred(c, H, cfg["glm_damping"])
    row["_base8"] = row["mean8"]
    row["_n4"] = float(c["n"][-4:].sum())
    return row


def _target(panel: Panel, i: int, o: int, H: int) -> tuple[float, float]:
    kk = float(panel.counts[i][o:o + H].sum())
    nn = float(panel.complaints[o:o + H].sum())
    return (kk / nn if nn else 0.0), nn


class Forecaster:
    def __init__(self, cfg: dict, H: int, seed: int = 42):
        self.cfg, self.H, self.seed = cfg, H, seed
        self.model = None
        self.feats = list(cfg["features"])

    def _fit(self, rows: list[dict], ys: np.ndarray, ws: np.ndarray):
        if self.cfg["model"] not in ("hgb", "ensemble") or len(rows) < 40:
            return None
        from sklearn.ensemble import HistGradientBoostingRegressor
        X = np.array([[r[f] for f in self.feats] for r in rows])
        m = HistGradientBoostingRegressor(loss="poisson", max_iter=self.cfg["hgb_max_iter"],
                                          learning_rate=self.cfg["hgb_learning_rate"],
                                          max_depth=self.cfg["hgb_max_depth"], l2_regularization=self.cfg["hgb_l2"],
                                          min_samples_leaf=max(5, len(rows) // 40), random_state=self.seed)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m.fit(X, ys, sample_weight=ws)
        return m

    def _predict(self, model, rows: list[dict]) -> np.ndarray:
        kind = self.cfg["model"]
        naive = np.array([r["_naive"] for r in rows])
        ew = np.array([r["_ewma"] for r in rows])
        glm = np.array([r["_glm"] for r in rows])
        if model is not None:
            hgb = model.predict(np.array([[r[f] for f in self.feats] for r in rows]))
        else:
            hgb = ew
        pred = {"naive": naive, "ewma": ew, "glm": glm, "hgb": hgb, "ensemble": (ew + glm + hgb) / 3}[kind]
        lam = self.cfg["shrink_to_naive"]
        return np.clip((1 - lam) * pred + lam * naive, 0.0, 1.0)

    def fit_predict(self, panel: Panel, ids: list[int], severity: dict[int, float], level: float) -> dict[int, dict]:
        """Train on rolling origins inside `panel` (all history), predict the H weeks after it."""
        H, m = self.H, panel.m
        start = max(8, self.cfg["lookback_weeks"])
        origins = list(range(start, m - H + 1))
        rows, ys, ws, ns, when = [], [], [], [], []
        for o in origins:
            for i in ids:
                y, nn = _target(panel, i, o, H)
                if nn <= 0:
                    continue
                rows.append(_row(panel, i, o, self.cfg, H, severity.get(i, 0.5)))
                ys.append(y)
                ws.append(math.sqrt(nn))
                ns.append(nn)
                when.append(o)
        ys, ws, ns, when = map(np.asarray, (ys, ws, ns, when))

        # --- split-conformal calibration on the most recent ~30% of origins
        q = 1.645 if level == 0.9 else 1.2816                      # Gaussian fallback when history is short
        if len(origins) >= 6 and len(rows) >= 30:
            split = origins[int(len(origins) * 0.7)]
            fit_m, cal_m = when < split, when >= split
            model = self._fit([r for r, f in zip(rows, fit_m) if f], ys[fit_m], ws[fit_m])
            cal_rows = [r for r, f in zip(rows, cal_m) if f]
            pred = self._predict(model, cal_rows)
            sig = _sigma(pred, ns[cal_m])
            r = np.abs(ys[cal_m] - pred) / sig
            nc = len(r)
            if nc >= 10:
                q = float(np.quantile(r, min(1.0, math.ceil((nc + 1) * level) / nc)))
        self.model = self._fit(rows, ys, ws) if len(rows) else None
        self.q = q = q * self.cfg.get("interval_scale", 1.0)

        out = {}
        if m == 0:
            return out
        last_rows = [_row(panel, i, m, self.cfg, H, severity.get(i, 0.5)) for i in ids]
        preds = self._predict(self.model, last_rows) if last_rows else []
        for i, r, p in zip(ids, last_rows, preds):
            n_exp = max(1.0, r["_n4"] / 4 * H)
            s = float(_sigma(np.array([p]), np.array([n_exp]))[0])
            out[i] = {"pred": float(p), "lo": max(0.0, float(p - q * s)), "hi": min(1.0, float(p + q * s)),
                      "naive": r["_naive"], "base8": r["_base8"], "ewma": r["_ewma"], "glm": r["_glm"]}
        return out


def _sigma(p: np.ndarray, n: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.sqrt(p * (1 - p) / np.maximum(n, 1.0)) + 0.1 * p + 1e-3
