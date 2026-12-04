"""Impact sizing and RICE prioritisation, pre-filled from the evidence.

Sizing: only a small share of affected users ever write a review, so complaints are scaled up by an
assumed review rate. The rate is the biggest uncertainty, so it is a range the PM can edit, and the
result is a range: (count's 95% Poisson interval) ÷ (review-rate range).

RICE = Reach × Impact × Confidence ÷ Effort (Intercom's framework). Reach, Impact and Confidence come
from the evidence; Effort is the one number only the team can give, so the PM types it in.
"""
from __future__ import annotations

import csv
import io
import math
from typing import Any

import pandas as pd
from scipy import stats as sps
from sqlalchemy import select

from .. import db
from ..jsonutil import jsonable
from . import context

DEFAULTS = {"rate_low": 0.005, "rate_high": 0.03, "weeks": 4}


def _poisson_ci(k: int, z: float = 0.95) -> tuple[float, float]:
    a = (1 - z) / 2
    lo = 0.0 if k == 0 else sps.chi2.ppf(a, 2 * k) / 2
    hi = sps.chi2.ppf(1 - a, 2 * k + 2) / 2
    return float(lo), float(hi)


def _impact(severity: float | None) -> tuple[float, str]:
    s = severity or 0.0
    for cut, val, name in ((0.8, 3, "massive"), (0.6, 2, "high"), (0.4, 1, "medium"), (0.2, 0.5, "low")):
        if s >= cut:
            return val, name
    return 0.25, "minimal"


def _confidence(k: int, tier: str | None, precision: float | None) -> tuple[float, str]:
    if precision is not None and precision < 0.7:
        return 0.5, f"reviewers found only {precision:.0%} of sampled reviews belong here"
    if k >= 200 and tier in ("P0", "P1"):
        return 1.0, f"{k} complaints and a {tier} evidence tier"
    if k >= 50:
        return 0.8, f"{k} complaints"
    return 0.5, f"only {k} complaints"


def _efforts(app_key: str) -> dict[str, float]:
    with db.connect() as conn:
        v = conn.execute(select(db.kv.c.value).where(db.kv.c.key == f"effort:{app_key}")).scalar()
    return {str(k): float(x) for k, x in (v or {}).items() if x}


def set_efforts(app_key: str, efforts: dict[str, float | None]) -> dict[str, float]:
    cur = _efforts(app_key)
    for k, v in efforts.items():
        if v is None or v == "" or float(v) <= 0:
            cur.pop(str(k), None)
        else:
            cur[str(k)] = round(min(float(v), 520.0), 2)
    with db.connect() as conn:
        db.upsert(conn, db.kv, [{"key": f"effort:{app_key}", "value": cur}], ["key"])
    return cur


def prioritise(app_key: str, rate_low: float | None = None, rate_high: float | None = None,
               weeks: int | None = None) -> dict[str, Any]:
    rl = float(rate_low or DEFAULTS["rate_low"])
    rh = float(rate_high or DEFAULTS["rate_high"])
    if not (0 < rl <= rh < 1):
        raise ValueError("The review rate range must satisfy 0 < low ≤ high < 100%.")
    w = int(weeks or DEFAULTS["weeks"])
    f, meta, run_id = context.frame(app_key)
    ev = context.evidence(app_key)
    titles = context.titles(app_key)
    end = f.created_at.max()
    win = f[(f.created_at > end - pd.Timedelta(weeks=w)) & f.is_complaint]
    counts = win[win.issue_id >= 0].issue_id.value_counts()
    efforts = _efforts(app_key)
    try:
        from .inspect import label_quality
        quality = {int(k): v for k, v in (label_quality(app_key).get("per_issue") or {}).items()}
    except Exception:  # noqa: BLE001
        quality = {}
    rows = []
    for sid, iss in (ev.get("issues") or {}).items():
        iid = int(sid)
        k = int(counts.get(iid, 0))
        lo, hi = _poisson_ci(k)
        affected = {"low": lo / rh, "mid": k / math.sqrt(rl * rh), "high": hi / rl}
        quarter = 13 / w
        reach = affected["mid"] * quarter
        imp, imp_name = _impact(iss.get("severity"))
        q = quality.get(iid) or {}
        prec = q.get("precision") if q.get("inspected", 0) >= 10 else None
        conf, conf_why = _confidence(k, iss.get("tier"), prec)
        effort = efforts.get(sid)
        drag = (iss.get("impact") or {}).get("drag")
        rows.append({"issue_id": iid, "title": titles.get(iid) or iss.get("title"), "tier": iss.get("tier"),
                     "complaints": k, "affected": affected, "reach_quarter": reach,
                     "impact": imp, "impact_label": imp_name, "severity": iss.get("severity"),
                     "confidence": conf, "confidence_why": conf_why, "effort": effort,
                     "rice": (reach * imp * conf / effort) if effort else None,
                     "rating_drag": drag, "trend": (iss.get("trend") or {}).get("growth")})
    rows.sort(key=lambda r: (r["rice"] is None, -(r["rice"] or 0), -r["reach_quarter"] * r["impact"] * r["confidence"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return jsonable({"app_key": app_key, "as_of": end, "assumptions": {"rate_low": rl, "rate_high": rh, "weeks": w},
                     "rows": rows,
                     "notes": [f"Affected users = complaints in the last {w} weeks ÷ the share of affected users who write "
                               f"a review ({rl:.1%}–{rh:.1%}). The range uses the count's 95% Poisson interval and "
                               "both ends of the review rate.",
                               "Reach is per quarter (13 weeks). Impact comes from how severe the complaints are "
                               "(ratings and words like “money deducted”): 3 massive, 2 high, 1 medium, 0.5 low, "
                               "0.25 minimal. Confidence: 100% with 200+ complaints and a P0/P1 tier, 80% with 50+, "
                               "else 50%.",
                               "Effort is in person-weeks. Only the team knows it, so type it in to get a RICE score."]})


def to_csv(app_key: str, **kw) -> str:
    data = prioritise(app_key, **kw)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "problem", "tier", "complaints", "affected_low", "affected_mid", "affected_high",
                "reach_per_quarter", "impact", "confidence", "effort_person_weeks", "rice", "rating_drag_stars"])
    for r in data["rows"]:
        title = str(r["title"] or "")
        if title[:1] in ("=", "+", "-", "@"):                  # spreadsheet formula injection
            title = "'" + title
        w.writerow([r["rank"], title, r["tier"], r["complaints"], round(r["affected"]["low"]),
                    round(r["affected"]["mid"]), round(r["affected"]["high"]), round(r["reach_quarter"]),
                    r["impact"], r["confidence"], r["effort"] or "", round(r["rice"], 1) if r["rice"] else "",
                    r["rating_drag"] if r["rating_drag"] is not None else ""])
    return buf.getvalue()


def fix_plan(app_key: str, issue_id: int, drop: float = 0.2, alpha: float = 0.05, power: float = 0.8,
             pre_weeks: int = 8) -> dict[str, Any]:
    """How many weeks of reviews after a fix are needed to see a given relative drop in this problem's share?
    One-sided two-proportion z-test, the pre-fix period fixed at `pre_weeks`."""
    if not 0.02 <= drop <= 0.95:
        raise ValueError("Pick a drop between 2% and 95%.")
    f, meta, _ = context.frame(app_key)
    if issue_id not in meta:
        raise context.NotFound(f"No problem {issue_id} in this project.")
    end = f.created_at.max()
    C = f[f.is_complaint & (f.created_at > end - pd.Timedelta(weeks=pre_weeks))]
    n_pre = len(C)
    k_pre = int((C.issue_id == issue_id).sum())
    p0 = k_pre / n_pre if n_pre else 0.0
    per_week = n_pre / pre_weeks if pre_weeks else 0.0
    za, zb = sps.norm.ppf(1 - alpha), sps.norm.ppf(power)

    def power_at(n_post: float, d: float) -> float:
        p1 = p0 * (1 - d)
        se = math.sqrt(p0 * (1 - p0) / n_pre + p1 * (1 - p1) / n_post) if n_pre and n_post else float("inf")
        return float(sps.norm.cdf((p0 - p1) / se - za)) if se > 0 else 0.0

    def mdd(n_post: float) -> float:
        lo, hi = 0.0, 0.99                      # smallest relative drop detectable with `power`
        for _ in range(40):
            mid = (lo + hi) / 2
            if power_at(n_post, mid) >= power:
                hi = mid
            else:
                lo = mid
        return hi

    weeks_needed = None
    if p0 > 0 and per_week > 0:
        for wk in range(1, 105):
            if power_at(per_week * wk, drop) >= power:
                weeks_needed = wk
                break
    curve = [{"weeks": wk, "detectable_drop": mdd(per_week * wk) if p0 > 0 and per_week > 0 else None}
             for wk in (1, 2, 3, 4, 6, 8, 12, 16)]
    return jsonable({"issue_id": issue_id, "title": context.titles(app_key).get(issue_id), "share_now": p0,
                     "complaints_per_week": per_week, "pre_weeks": pre_weeks, "drop": drop, "alpha": alpha,
                     "power": power, "target_share": p0 * (1 - drop), "weeks_needed": weeks_needed, "curve": curve,
                     "note": (f"With about {per_week:.0f} complaints a week and this problem at {p0:.1%}, a {drop:.0%} "
                              f"drop (to {p0 * (1 - drop):.1%}) shows up with {power:.0%} power at a {alpha:.0%} "
                              f"one-sided level after {weeks_needed} week(s) of post-fix reviews."
                              if weeks_needed else
                              "This drop can't be detected within two years at the current review volume. Track a "
                              "larger drop, or measure the fix with product analytics instead.")})
