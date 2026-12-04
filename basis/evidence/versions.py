"""Which app release made which problem better or worse?

Releases aren't published with dates, so we infer them: a version's release date is when its reviews
start appearing (2nd percentile of its review dates, robust to a few beta testers).

For every version × issue we compare how often the issue appears among that version's reviews with the
two versions before it (exact Fisher tests in both directions), then control the false-discovery rate
across ALL version × issue tests with Benjamini–Hochberg. Only survivors with a meaningful size of
effect become "regression" or "fix" claims. This is association, not proof of causation — the claims
say so.

iOS and Android ship different version numbers (Zomato: 27.8.1 on iOS, 20.0.7 on Android), so App Store
versions are keyed "ios-27.8.1" and every release is only ever compared with earlier releases from the
same store.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from . import stats

_NUM = re.compile(r"\d+")


IOS = "ios-"


def version_key(v: Any, parts: int = 3, store: str | None = None) -> str | None:
    """'8.130.1 build 10 50852' → '8.130.1';  'v6.4' → '6.4';  junk → None.
    App Store versions (store='apple', or an already-keyed 'ios-27.8.1') keep an 'ios-' prefix."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    sv = str(v).strip()
    ios = store == "apple" or sv.lower().startswith(("ios-", "ios ", "ios"))
    nums = _NUM.findall(sv)
    if not nums:
        return None
    key = ".".join(str(int(x)) for x in nums[:parts])
    return IOS + key if ios else key


def vkeys(frame: pd.DataFrame) -> pd.Series:
    """Store-aware version key for every row of a review frame."""
    if "store" not in frame.columns:
        return frame.app_version.map(version_key)
    return pd.Series([version_key(v, store=s) for v, s in zip(frame.app_version, frame.store)],
                     index=frame.index, dtype=object)


def version_store(key: str) -> str:
    return "apple" if str(key).startswith(IOS) else "play"


def _sort_key(v: str) -> tuple:
    return tuple(int(x) for x in str(v).removeprefix(IOS).split("."))


def timeline(frame: pd.DataFrame, min_reviews: int = 15) -> pd.DataFrame:
    f = frame.assign(vkey=vkeys(frame)).dropna(subset=["vkey"])
    if f.empty:
        return pd.DataFrame(columns=["version", "store", "released", "reviews", "complaints", "mean_rating",
                                     "complaint_rate"])
    g = f.groupby("vkey")
    out = pd.DataFrame({
        "released": g.created_at.quantile(0.02),
        "last_seen": g.created_at.max(),
        "reviews": g.size(),
        "complaints": g.is_complaint.sum(),
        "mean_rating": g.rating.mean(),
    })
    out = out[out.reviews >= min_reviews].reset_index().rename(columns={"vkey": "version"})
    out["complaint_rate"] = out.complaints / out.reviews
    out["store"] = out.version.map(version_store)
    out["order"] = out.version.map(_sort_key)
    return out.sort_values(["released", "order"]).drop(columns="order").reset_index(drop=True)


def effects(frame: pd.DataFrame, issue_ids, min_reviews: int = 40, min_lift: float = 1.5, fdr: float = 0.05,
            min_issue_reviews: int = 20) -> dict[str, Any]:
    """Regressions and fixes per (version, issue), FDR-controlled."""
    tl = timeline(frame, min_reviews)
    if len(tl) < 2:
        return {"timeline": _tl_records(tl), "tests": 0, "regressions": [], "fixes": [], "version_quality": []}
    f = frame.assign(vkey=vkeys(frame))
    f = f[f.vkey.isin(set(tl.version))]
    n_by_v = f.groupby("vkey").size()
    k_by = f[f.issue_id >= 0].groupby(["vkey", "issue_id"]).size()
    comp_by_v = f.groupby("vkey").is_complaint.sum()
    issue_tot = f[f.issue_id >= 0].groupby("issue_id").size()
    ids = [i for i in issue_ids if issue_tot.get(i, 0) >= min_issue_reviews]

    tests, quality = [], []
    pairs = []                                     # (version, the two releases before it in the same store)
    for _, g in tl.groupby("store", sort=False):
        vs = g.version.tolist()
        pairs += [(vs[j], vs[max(0, j - 2):j]) for j in range(1, len(vs))]
    for v, base in pairs:
        n1, n0 = int(n_by_v[v]), int(sum(n_by_v[b] for b in base))
        # version-level: did the share of reviews that are complaints change?
        c1, c0 = int(comp_by_v[v]), int(sum(comp_by_v[b] for b in base))
        rr, lo, hi = stats.rate_ratio(c1, n1, c0, n0)
        quality.append({"version": v, "baseline": base, "complaint_rate": round(c1 / n1, 4),
                        "baseline_rate": round(c0 / n0, 4), "ratio": round(rr, 3), "ci": [round(lo, 3), round(hi, 3)],
                        "p_worse": stats.fisher_greater(c1, n1, c0, n0), "reviews": n1})
        for i in ids:
            k1 = int(k_by.get((v, i), 0))
            k0 = int(sum(k_by.get((b, i), 0) for b in base))
            if k1 + k0 < 5:
                continue
            rr, lo, hi = stats.rate_ratio(k1, n1, k0, n0)
            tests.append({"version": v, "baseline": base, "issue_id": int(i), "k": k1, "n": n1, "k_base": k0,
                          "n_base": n0, "rate": k1 / n1, "base_rate": k0 / n0, "lift": rr, "ci": [lo, hi],
                          "p_up": stats.fisher_greater(k1, n1, k0, n0), "p_down": stats.fisher_less(k1, n1, k0, n0)})
    regressions, fixes = [], []
    if tests:
        q_up = stats.bh_fdr([t["p_up"] for t in tests] + [t["p_down"] for t in tests])
        q_down = q_up[len(tests):]
        q_up = q_up[:len(tests)]
        for t, qu, qd in zip(tests, q_up, q_down):
            rec = {**t, "q_up": float(qu), "q_down": float(qd), "lift": round(t["lift"], 3),
                   "ci": [round(t["ci"][0], 3), round(t["ci"][1], 3)], "rate": round(t["rate"], 5),
                   "base_rate": round(t["base_rate"], 5)}
            if qu < fdr and t["lift"] >= min_lift and t["k"] >= 5:
                regressions.append(rec)
            elif qd < fdr and t["lift"] <= 1 / min_lift and t["k_base"] >= 5:
                fixes.append(rec)
    qv = stats.bh_fdr([q["p_worse"] for q in quality]) if quality else []
    for q, v in zip(quality, qv):
        q["q_worse"] = float(v)
        q["flag"] = "worse" if v < fdr and q["ratio"] >= 1.15 else None
    regressions.sort(key=lambda r: (r["q_up"], -r["lift"]))
    fixes.sort(key=lambda r: (r["q_down"], r["lift"]))
    return {"timeline": _tl_records(tl), "tests": 2 * len(tests), "regressions": regressions, "fixes": fixes,
            "version_quality": quality}


def _tl_records(tl: pd.DataFrame) -> list[dict]:
    out = []
    for r in tl.itertuples():
        out.append({"version": r.version, "store": r.store, "released": r.released.isoformat(), "last_seen": r.last_seen.isoformat(),
                    "reviews": int(r.reviews), "complaints": int(r.complaints),
                    "mean_rating": round(float(r.mean_rating), 3), "complaint_rate": round(float(r.complaint_rate), 4)})
    return out


def releases_near(tl_records: list[dict], when: pd.Timestamp, before_days: int = 14, after_days: int = 4) -> list[str]:
    """Versions released shortly before (or right at) a change point."""
    out = []
    for r in tl_records:
        rel = pd.Timestamp(r["released"])
        if when - pd.Timedelta(days=before_days) <= rel <= when + pd.Timedelta(days=after_days):
            out.append(r["version"])
    return out
