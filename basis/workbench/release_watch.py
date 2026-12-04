"""Release watch: flag within days when a new release makes a problem worse.

For every release and every problem, complaints are read one by one in the order they arrive and fed to a
Wald sequential probability ratio test (SPRT):

    H0: the problem's share of this release's complaints equals its share in the two releases before it
    H1: the share is 1.5× higher (a regression)

The log-likelihood ratio grows with each complaint about the problem and shrinks with each complaint
about something else. Crossing the upper bound raises an alarm; crossing the lower bound clears the
release for that problem. Unlike a test run once a month, a sequential test may be checked after every
review without inflating false alarms (alpha is split across problems with Bonferroni).

The same test is replayed over every past release, and its alarms are compared with what a single
end-of-release Fisher test finds with all the data: how many regressions it caught, and how many days
after release.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from ..evidence import stats
from ..evidence.versions import timeline, vkeys
from ..jsonutil import jsonable
from . import context

THETA = 1.5            # the regression size the test is tuned to detect (×)
ALPHA, BETA = 0.05, 0.2
MIN_BASE = 150         # complaints needed in the baseline releases
MIN_P0 = 0.01          # problems rarer than 1% of complaints are not watched


def _sprt(x: np.ndarray, p0: float, alpha: float) -> tuple[str, int | None]:
    """Run the SPRT over 0/1 observations; returns (status, index of the deciding observation)."""
    p1 = min(0.95, p0 * THETA)
    up, down = math.log((1 - BETA) / alpha), math.log(BETA / (1 - alpha))
    a, b = math.log(p1 / p0), math.log((1 - p1) / (1 - p0))
    llr = np.cumsum(np.where(x == 1, a, b))
    hit_up = np.flatnonzero(llr >= up)
    hit_dn = np.flatnonzero(llr <= down)
    first_up = int(hit_up[0]) if len(hit_up) else None
    first_dn = int(hit_dn[0]) if len(hit_dn) else None
    if first_up is not None and (first_dn is None or first_up < first_dn):
        return "alarm", first_up
    if first_dn is not None:
        return "cleared", first_dn
    return "watching", None


def _release_rows(C: pd.DataFrame, tl: pd.DataFrame, titles: dict[int, str], issue_ids: list[int]) -> list[dict]:
    """Every release with ≥ 60 complaints and two earlier releases on the same store to compare with."""
    out = []
    for store, g in tl.groupby("store", sort=False):
        vs = g.sort_values("released")
        rows = vs.to_dict("records")
        for j in range(2, len(rows)):
            r = rows[j]
            base_v = [rows[j - 1]["version"], rows[j - 2]["version"]]
            cur = C[C.vkey == r["version"]].sort_values("created_at")
            base = C[C.vkey.isin(base_v)]
            if len(cur) < 60 or len(base) < MIN_BASE:
                continue
            released = pd.Timestamp(r["released"])
            day = ((cur.created_at - released).dt.total_seconds() // 86400).clip(lower=0).astype(int).to_numpy()
            watched = []
            for i in issue_ids:
                k0 = int((base.issue_id == i).sum())
                p0 = (k0 + 0.5) / (len(base) + 1)
                if p0 < MIN_P0:
                    continue
                watched.append((i, k0, p0))
            alpha = ALPHA / max(len(watched), 1)
            per = []
            for i, k0, p0 in watched:
                x = (cur.issue_id.to_numpy() == i).astype(int)
                status, at = _sprt(x, p0, alpha)
                k1, n1 = int(x.sum()), len(x)
                end_p = stats.fisher_greater(k1, n1, k0, len(base))
                per.append({"issue_id": i, "title": titles.get(i), "status": status,
                            "day": int(day[at]) if at is not None else None,
                            "reviews_at_decision": (at + 1) if at is not None else None,
                            "baseline": p0, "share": k1 / n1, "ratio": (k1 / n1) / p0 if p0 else None,
                            "k": k1, "n": n1, "p_end": end_p})
            if per:
                q = stats.bh_fdr([x["p_end"] for x in per])
                for x, qi in zip(per, q):
                    x["q_end"] = float(qi)
                    x["regressed_at_end"] = bool(qi < 0.05 and (x["ratio"] or 0) >= 1.25)
            out.append({"version": r["version"], "store": store, "released": released, "last_seen": r["last_seen"],
                        "complaints": len(cur), "baseline_versions": base_v, "baseline_complaints": len(base),
                        "days_observed": int(day.max()) if len(day) else 0, "problems": per,
                        "alarms": sorted([x for x in per if x["status"] == "alarm"], key=lambda x: x["day"])})
    return out


def watch(app_key: str, recent_days: int = 45) -> dict[str, Any]:
    f, meta, run_id = context.frame(app_key)
    C = f[f.is_complaint].copy()
    C["vkey"] = vkeys(C)
    C = C.dropna(subset=["vkey"])
    if C.empty:
        return jsonable({"app_key": app_key, "releases": [], "recent": [], "backtest": None,
                         "notes": ["This project's feedback carries no version numbers, so releases can't be watched."]})
    tl = timeline(f, 30)
    titles = context.titles(app_key)
    issue_ids = sorted(int(i) for i in C.issue_id.unique() if i >= 0)
    rows = _release_rows(C, tl, titles, issue_ids)
    end = f.created_at.max()
    recent = [r for r in rows if r["released"] >= end - pd.Timedelta(days=recent_days)]
    recent.sort(key=lambda r: r["released"], reverse=True)
    # backtest: SPRT alarms vs regressions found by one Fisher test at the end of each release's life
    caught, days, missed, false_alarms, total_alarms = 0, [], 0, 0, 0
    for r in rows:
        for x in r["problems"]:
            if x["status"] == "alarm":
                total_alarms += 1
            if x["regressed_at_end"]:
                if x["status"] == "alarm":
                    caught += 1
                    days.append(x["day"])
                else:
                    missed += 1
            elif x["status"] == "alarm":
                false_alarms += 1
    bt = None
    if caught + missed:
        bt = {"releases": len(rows), "regressions": caught + missed, "caught": caught, "missed": missed,
              "recall": caught / (caught + missed), "median_days": float(np.median(days)) if days else None,
              "p75_days": float(np.percentile(days, 75)) if days else None, "alarms": total_alarms,
              "unconfirmed_alarms": false_alarms}
    notes = [f"Each release is compared with the two releases before it on the same store. The test is tuned to a "
             f"{THETA:.1f}× rise, with a {ALPHA:.0%} false-alarm rate shared across the problems watched (Bonferroni) "
             f"and {1 - BETA:.0%} power."]
    if not rows:
        notes.append("Not enough releases with complaints yet (each needs 60, plus 150 in the two before it).")
    return jsonable({"app_key": app_key, "as_of": end, "theta": THETA, "alpha": ALPHA, "beta": BETA,
                     "recent": recent[:6], "history": [{k: v for k, v in r.items() if k != "problems"} for r in
                                                       sorted(rows, key=lambda r: r["released"], reverse=True)][:30],
                     "backtest": bt, "notes": notes})
