"""Phase 4 core: turn issues + time into numbers a PM can defend.

`analyze()` is PURE (data in, dict out, no database), so the backtest (Phase 5) can call exactly the
same code "as of" any past date. That's what makes the evidence testable: if the priorities and alerts
computed with data up to week T didn't anticipate what happened after T, the score shows it.
"""
from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
import pandas as pd

from .. import recipe as recipes
from . import stats
from . import versions as ver
from .data import Panel, build_panel

RECENT_WEEKS = 4   # "current share" window (display)

# --------------------------------------------------------------------------- severity
# What kind of harm does an issue do? Money and access problems hurt more than cosmetic ones.
# Patterns cover English + common Hinglish phrasing; the LLM category (if any) is blended in.
SEVERITY_PATTERNS: list[tuple[float, re.Pattern]] = [
    (1.00, re.compile(r"\b(money|payment|paid|pay|deduct\w*|debit\w*|refund\w*|charg\w*|transaction|upi|wallet|"
                      r"fraud|scam|stolen|paisa|paise|rupee\w*|rs\.?|inr|kat\s*gay[ae]|cut\s*ho)\b")),
    (0.85, re.compile(r"\b(login|log\s*in|sign\s*in|otp|password|account|blocked|locked|verify|verification|kyc|"
                      r"aadhaar|aadhar|banned|suspend\w*)\b")),
    (0.80, re.compile(r"\b(crash\w*|not\s+open\w*|won'?t\s+open|doesn'?t\s+open|stuck|freez\w*|hang\w*|"
                      r"white\s+screen|blank\s+screen|black\s+screen|force\s+clos\w*|not\s+working|band\s+ho)\b")),
    (0.70, re.compile(r"\b(lost|delet\w*|missing|disappear\w*|gone|data)\b")),
    (0.55, re.compile(r"\b(slow|lag\w*|loading|buffer\w*|late|delay\w*)\b")),
]
CATEGORY_SEVERITY = {"payments/refunds": 1.0, "login/account": 0.85, "bug/crash": 0.8, "data/privacy": 0.75,
                     "delivery/fulfilment": 0.7, "performance": 0.55, "customer support": 0.6,
                     "pricing/subscription": 0.55, "ads": 0.45, "content": 0.4, "ui/ux": 0.4, "feature request": 0.3,
                     "general": 0.3, "other": 0.5}


def text_severity(texts: list[str]) -> float:
    """Mean over complaints of the highest-severity harm each one mentions (0.4 if none)."""
    if not texts:
        return 0.4
    vals = []
    for t in texts:
        t = (t or "").lower()
        vals.append(next((w for w, pat in SEVERITY_PATTERNS if pat.search(t)), 0.4))
    return float(np.mean(vals))


# --------------------------------------------------------------------------- per-issue pieces
def pooled(k: np.ndarray, n: np.ndarray, weeks: int) -> tuple[float, float, float]:
    kk, nn = float(k[-weeks:].sum()), float(n[-weeks:].sum())
    return kk, nn, (kk / nn if nn else 0.0)


def issue_alert(k, n, recent: int, baseline: int) -> dict[str, Any] | None:
    if len(k) < recent + 2:
        return None
    kR, nR = float(k[-recent:].sum()), float(n[-recent:].sum())
    kB, nB = float(k[-(recent + baseline):-recent].sum()), float(n[-(recent + baseline):-recent].sum())
    if nR == 0 or nB == 0:
        return None
    rr, lo, hi = stats.rate_ratio(kR, nR, kB, nB)
    return {"k_recent": int(kR), "n_recent": int(nR), "k_base": int(kB), "n_base": int(nB),
            "rate_recent": kR / nR, "rate_base": kB / nB, "lift": rr, "lift_ci": [lo, hi],
            "p": stats.fisher_greater(int(kR), int(nR), int(kB), int(nB)),
            "p_bayes": stats.prob_greater(int(kR), int(nR), int(kB), int(nB), draws=4000)}


def rating_sensitivity(panel: Panel, i: int, min_weeks: int = 10) -> dict[str, Any] | None:
    """Weekly app rating vs this issue's share (controlling for a linear time trend), HC3 robust SE.
    Reported per +1 percentage point of complaint share."""
    m = (panel.total >= 20) & np.isfinite(panel.rating_mean)
    if m.sum() < min_weeks:
        return None
    share = panel.share(i)[m] * 100
    if np.std(share) == 0:
        return None
    t = np.arange(panel.m)[m].astype(float)
    X = np.column_stack([np.ones(m.sum()), share, (t - t.mean()) / max(1.0, t.std())])
    beta, se = stats.ols_hc3(panel.rating_mean[m], X)
    return {"stars_per_pp": round(float(beta[1]), 4), "se": round(float(se[1]), 4),
            "ci": [round(float(beta[1] - 1.96 * se[1]), 4), round(float(beta[1] + 1.96 * se[1]), 4)],
            "weeks": int(m.sum())}


def impact(frame: pd.DataFrame, issue_ids, as_of: pd.Timestamp, window_weeks: int) -> dict[int, dict[str, Any]]:
    start = as_of - pd.Timedelta(weeks=window_weeks)
    w = frame[(frame.created_at >= start) & (frame.created_at < as_of) & frame.rating.notna()]
    out = {}
    if w.empty:
        return out
    stars = w.rating.clip(1, 5).astype(int).to_numpy()
    lab = w.issue_id.to_numpy()
    all_hist = np.bincount(stars, minlength=6)[1:].astype(float)
    for i in issue_ids:
        m = lab == i
        ih = np.bincount(stars[m], minlength=6)[1:].astype(float)
        d, lo, hi = stats.drag_bootstrap(ih, all_hist - ih, B=1500, seed=int(i) + 7)
        out[i] = {"drag": round(d, 4), "drag_ci": [round(lo, 4), round(hi, 4)], "reviews": int(m.sum()),
                  "issue_mean": round(float(stars[m].mean()), 3) if m.any() else None,
                  "rest_mean": round(float(stars[~m].mean()), 3) if (~m).any() else None,
                  "window_weeks": window_weeks, "all_reviews": int(len(w))}
    return out


def priority(meta: dict, share_recent: float, max_share: float, severity: float, trend_z: float, n_recent: float,
             weights: dict) -> dict[str, Any]:
    """Evidence-weighted priority (0–100) with its components, so nobody has to trust a black box.

      reach      √(share / largest share)          how many people
      severity   harm type (money > access > crash > …) blended with how low they rate
      momentum   sigmoid(z of the growth trend / scale)   statistically rising → up, falling → down
      confidence enough recent reviews × coherent issue
    """
    reach = math.sqrt(share_recent / max_share) if max_share > 0 else 0.0
    momentum = stats.sigmoid(trend_z / weights["momentum_z_scale"])
    coherence = meta.get("coherence")
    clarity = coherence if coherence is not None else (0.5 if meta.get("general") else 0.9)
    confidence = (1 - math.exp(-n_recent / 15.0)) * clarity
    wr, ws, wm = weights["w_reach"], weights["w_severity"], weights["w_momentum"]
    base = (wr * reach + ws * severity + wm * momentum) / (wr + ws + wm)
    score = 100 * math.sqrt(max(confidence, 0.0)) * base
    if meta.get("general"):
        score *= 0.5            # venting without a specific problem is not actionable
    return {"score": round(score, 2), "reach": round(reach, 3), "severity": round(severity, 3),
            "momentum": round(momentum, 3), "confidence": round(confidence, 3), "actionable": not meta.get("general")}


def tier(score: float, alert: bool, severity: float, actionable: bool) -> str:
    if not actionable:
        return "P3"
    if score >= 60 or (alert and severity >= 0.8):
        return "P0"
    if score >= 45 or alert:
        return "P1"
    if score >= 30:
        return "P2"
    return "P3"


# --------------------------------------------------------------------------- main entry
def analyze(frame: pd.DataFrame, meta: dict[int, dict[str, Any]], recipe: dict | None = None,
            as_of: pd.Timestamp | None = None, with_versions: bool = True, with_impact: bool = True) -> dict[str, Any]:
    """Everything Phase 4 knows about one app, computed only from reviews before `as_of`."""
    recipe = recipes.validate(recipe or {})
    ev, pw = recipe["evidence"], recipe["priority"]
    if as_of is None:
        as_of = frame.created_at.max() + pd.Timedelta(seconds=1)
    as_of = pd.Timestamp(as_of)
    frame = frame[frame.created_at < as_of]
    ids = sorted(meta)
    panel = build_panel(frame, ids, as_of)
    out: dict[str, Any] = {"as_of": as_of.isoformat(), "weeks": [w.isoformat() for w in panel.weeks],
                           "recipe_hash": recipes.recipe_hash(recipe), "issues": {}, "alerts": []}
    if panel.m == 0:
        out["warning"] = "not enough history for weekly statistics"
        return out

    # ---------------------------------------------------------------- app level
    comp_rate = np.where(panel.total > 0, panel.complaints / np.maximum(panel.total, 1), 0.0)
    app_cps = stats.pelt_binomial(panel.complaints, panel.total, ev["changepoint_penalty"], ev["changepoint_min_weeks"])
    vinfo = ver.effects(frame, ids, ev["version_min_reviews"], ev["version_min_lift"], ev["alert_fdr"]) \
        if with_versions else {"timeline": [], "regressions": [], "fixes": [], "version_quality": [], "tests": 0}
    for cp in app_cps:
        cp["week"] = panel.weeks[cp["index"]].isoformat()
        cp["releases_near"] = ver.releases_near(vinfo["timeline"], panel.weeks[cp["index"]])
    out["app_level"] = {
        "series": {"total": panel.total.astype(int).tolist(), "complaints": panel.complaints.astype(int).tolist(),
                   "complaint_rate": np.round(comp_rate, 4).tolist(),
                   "rating": [None if not np.isfinite(x) else round(float(x), 3) for x in panel.rating_mean]},
        "change_points": [c for c in app_cps if c["p_value"] < 0.01],
        "complaints_total": int(frame.is_complaint.sum()), "reviews_total": int(len(frame)),
        "mean_rating": round(float(frame.rating.mean()), 3) if len(frame) else None,
    }
    out["versions"] = vinfo
    imp = impact(frame, ids, as_of, ev["impact_window_weeks"]) if with_impact else {}

    # ---------------------------------------------------------------- per issue
    recent_shares = {i: pooled(panel.counts[i], panel.complaints, RECENT_WEEKS)[2] for i in ids}
    max_share = max(recent_shares.values()) if recent_shares else 0.0
    texts = frame[frame.issue_id >= 0].groupby("issue_id").text_clean.apply(lambda s: s.fillna("").tolist()) \
        if "text_clean" in frame else {}
    alerts_raw = {}
    for i in ids:
        k = panel.counts[i]
        n = panel.complaints
        kR, nR, sR = pooled(k, n, RECENT_WEEKS)
        lo, hi = stats.wilson(kR, nR)
        tw = ev["trend_weeks"]
        trend = stats.binomial_trend(k[-tw:], n[-tw:])
        mk = stats.mann_kendall(panel.share(i)[n > 0]) if (n > 0).sum() >= 4 else {"tau": 0, "z": 0, "p": 1.0}
        cps = [c for c in stats.pelt_binomial(k, n, ev["changepoint_penalty"], ev["changepoint_min_weeks"])
               if c["p_value"] < 0.01]
        for c in cps:
            c["week"] = panel.weeks[c["index"]].isoformat()
            c["releases_near"] = ver.releases_near(vinfo["timeline"], panel.weeks[c["index"]])
        sev_text = text_severity(list(texts.get(i, []))[:400]) if len(texts) else 0.4
        m = meta[i]
        cat_sev = CATEGORY_SEVERITY.get(m.get("category") or "other", 0.5) if m.get("label_source") == "llm" else None
        avg_r = m.get("avg_rating")
        rating_sev = (5 - float(avg_r)) / 4 if (avg_r is not None and np.isfinite(float(avg_r))) else 0.6
        harm = sev_text if cat_sev is None else 0.5 * sev_text + 0.5 * cat_sev
        severity = 0.65 * harm + 0.35 * rating_sev
        al = issue_alert(k, n, ev["alert_recent_weeks"], ev["alert_baseline_weeks"])
        if al:
            alerts_raw[i] = al
        pr = priority(m, sR, max_share, severity, trend.z if np.isfinite(trend.z) else 0.0, kR, pw)
        out["issues"][i] = {
            "issue_id": i, "title": m.get("title"), "category": m.get("category"),
            "share_recent": round(sR, 5), "share_recent_ci": [round(lo, 5), round(hi, 5)],
            "k_recent": int(kR), "n_recent": int(nR),
            "share_all": round(float(k.sum() / max(1.0, n.sum())), 5), "total": int(k.sum()),
            "trend": {**trend.to_dict(), "window_weeks": tw, "mann_kendall": mk},
            "change_points": cps, "severity": round(severity, 3), "severity_text": round(sev_text, 3),
            "impact": imp.get(i), "sensitivity": rating_sensitivity(panel, i),
            "priority": pr, "series": {"count": k.astype(int).tolist(),
                                       "share": np.round(panel.share(i), 5).tolist()},
            "versions": {"regressions": [r for r in vinfo["regressions"] if r["issue_id"] == i][:5],
                         "fixes": [r for r in vinfo["fixes"] if r["issue_id"] == i][:5]},
        }

    # ---------------------------------------------------------------- alerts (FDR across issues)
    if alerts_raw:
        keys = list(alerts_raw)
        q = stats.bh_fdr([alerts_raw[i]["p"] for i in keys])
        for i, qi in zip(keys, q):
            a = alerts_raw[i]
            a["q"] = float(qi)
            a["fired"] = bool(qi < ev["alert_fdr"] and a["lift"] >= ev["alert_min_lift"]
                              and a["k_recent"] >= ev["alert_min_reviews"] and not meta[i].get("general"))
            a["lift"] = round(a["lift"], 3)
            a["lift_ci"] = [round(x, 3) for x in a["lift_ci"]]
            out["issues"][i]["alert"] = a
            if a["fired"]:
                out["alerts"].append({"issue_id": i, "title": meta[i].get("title"), "lift": a["lift"], "q": a["q"],
                                      "k_recent": a["k_recent"], "rate_recent": round(a["rate_recent"], 4),
                                      "rate_base": round(a["rate_base"], 4)})
    for i in ids:
        iss = out["issues"][i]
        iss.setdefault("alert", None)
        fired = bool(iss["alert"] and iss["alert"]["fired"])
        iss["tier"] = tier(iss["priority"]["score"], fired, iss["severity"], iss["priority"]["actionable"])
    out["alerts"].sort(key=lambda a: a["q"])
    ranked = sorted(ids, key=lambda i: -out["issues"][i]["priority"]["score"])
    for r, i in enumerate(ranked, 1):
        out["issues"][i]["rank"] = r
    out["ranking"] = ranked
    return out
