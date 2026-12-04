"""Comparison lab: two slices of reviews, side by side, with honest coverage.

  versions   version A vs version B of one app
  periods    two date windows of one app
  languages  two languages of one app
  apps       two apps over the SAME calendar window; issues are matched across apps by meaning
             (centroids of their reviews in the shared multilingual embedding space)

Every row has both rates with their counts, the difference, a two-sided Fisher exact p-value and a
Benjamini–Hochberg q-value across all rows. Rows are labelled emerging / declining / shared / only-in.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..evidence import stats
from ..evidence.versions import timeline, version_key, vkeys
from ..jsonutil import jsonable
from . import context
from .hypotheses import LANG_NAMES

MATCH_MIN = 0.86          # cosine between issue centroids (raw e5 space) to call two issues "the same problem"


def _fisher2(k1, n1, k0, n0) -> float:
    return min(1.0, 2 * min(stats.fisher_greater(k1, n1, k0, n0), stats.fisher_less(k1, n1, k0, n0)))


def _rows(pairs: list[tuple], nA: int, nB: int, scope: str) -> list[dict]:
    """pairs: (id_a, title_a, kA, id_b, title_b, kB)"""
    out = []
    for ia, ta, kA, ib, tb, kB in pairs:
        rA, rB = (kA / nA if nA else 0.0), (kB / nB if nB else 0.0)
        rr, lo, hi = stats.rate_ratio(kA, nA, kB, nB)
        out.append({"a": {"issue_id": ia, "title": ta, "count": kA, "rate": rA, "ci": stats.wilson(kA, nA)},
                    "b": {"issue_id": ib, "title": tb, "count": kB, "rate": rB, "ci": stats.wilson(kB, nB)},
                    "diff": rB - rA, "ratio": 1 / rr if rr else None, "p": _fisher2(kA, nA, kB, nB), "scope": scope})
    if out:
        q = stats.bh_fdr([r["p"] for r in out])
        for r, qi in zip(out, q):
            r["q"] = float(qi)
            a, b = r["a"]["count"], r["b"]["count"]
            if r["a"]["issue_id"] is None:
                r["status"] = "only_b"
            elif r["b"]["issue_id"] is None:
                r["status"] = "only_a"
            elif r["q"] < 0.05 and r["b"]["rate"] > r["a"]["rate"]:
                r["status"] = "higher_in_b" if a else "emerging"
            elif r["q"] < 0.05:
                r["status"] = "lower_in_b" if b else "disappeared"
            else:
                r["status"] = "similar"
    return sorted(out, key=lambda r: (r["q"] if r["q"] is not None else 1, -abs(r["diff"])))


def _coverage(f: pd.DataFrame, m: pd.Series, label: str) -> dict:
    s = f[m]
    return {"label": label, "reviews": int(len(s)), "complaints": int(s.is_complaint.sum()),
            "in_issues": int((s.issue_id >= 0).sum()),
            "from": s.created_at.min().isoformat() if len(s) else None,
            "to": s.created_at.max().isoformat() if len(s) else None,
            "mean_rating": float(s.rating.mean()) if len(s) else None,
            "version_missing": float(s.app_version.isna().mean()) if len(s) else None,
            "languages": {k: int(v) for k, v in s.lang.fillna("und").value_counts().head(6).items()}}


def compare_within(app_key: str, mode: str, a: Any, b: Any, scope: str = "complaints") -> dict[str, Any]:
    f, meta, run_id = context.frame(app_key)
    names = context.titles(app_key)
    if mode == "versions":
        if version_key(a) == version_key(b):
            raise ValueError("A and B are the same version. Pick two different releases.")
        vk = vkeys(f)
        mA, mB = vk == version_key(a), vk == version_key(b)
        la, lb = f"version {version_key(a)}", f"version {version_key(b)}"
    elif mode == "periods":
        (a0, a1), (b0, b1) = a, b
        ts = lambda x: pd.Timestamp(x, tz="UTC")
        mA = (f.created_at >= ts(a0)) & (f.created_at < ts(a1))
        mB = (f.created_at >= ts(b0)) & (f.created_at < ts(b1))
        la, lb = f"{a0} → {a1}", f"{b0} → {b1}"
    elif mode == "languages":
        mA, mB = f.lang == a, f.lang == b
        la, lb = LANG_NAMES.get(a, a), LANG_NAMES.get(b, b)
    else:
        raise ValueError("mode must be versions, periods, languages or apps")
    if scope == "complaints":
        mA, mB = mA & f.is_complaint, mB & f.is_complaint
    A, B = f[mA], f[mB]
    if len(A) < 20 or len(B) < 20:
        raise ValueError(f"Too few reviews to compare ({len(A)} vs {len(B)}). Widen the selection.")
    cA, cB = A[A.issue_id >= 0].issue_id.value_counts(), B[B.issue_id >= 0].issue_id.value_counts()
    ids = sorted(set(cA.index) | set(cB.index))
    pairs = [(int(i), names.get(int(i)), int(cA.get(i, 0)), int(i), names.get(int(i)), int(cB.get(i, 0))) for i in ids]
    rows = _rows(pairs, len(A), len(B), scope)
    for r in rows:                                 # same app → issues are always shared
        if r["status"] in ("only_a", "only_b"):
            r["status"] = "similar"
    return jsonable({"mode": mode, "app": app_key, "a": _coverage(f, mA, la), "b": _coverage(f, mB, lb), "rows": rows,
                     "summary": _summary(rows), "notes": _notes(f, mA, mB, mode), "run_id": run_id})


def match_issues(app_a: str, app_b: str, min_sim: float = MATCH_MIN) -> list[tuple[int, int, float]]:
    """(issue in A, issue in B, cosine) for problems that are each other's nearest match across two projects."""
    sa, sb = context.space(app_a), context.space(app_b)
    matched: list[tuple[int, int, float]] = []
    if sa is None or sb is None or sa.raw.shape[1] != sb.raw.shape[1]:
        return matched
    S = sa.raw_centroids @ sb.raw_centroids.T
    best_b, best_a = S.argmax(axis=1), S.argmax(axis=0)
    for i, j in enumerate(best_b):
        if best_a[j] == i and S[i, j] >= min_sim:                    # mutual best match above threshold
            matched.append((int(sa.issue_ids[i]), int(sb.issue_ids[j]), float(S[i, j])))
    return matched


def compare_apps(app_a: str, app_b: str, weeks: int = 12, scope: str = "complaints") -> dict[str, Any]:
    if app_a == app_b:
        raise ValueError("Pick two different projects.")
    fa, ma, _ = context.frame(app_a)
    fb, mb, _ = context.frame(app_b)
    na, nb = context.titles(app_a), context.titles(app_b)
    end = min(fa.created_at.max(), fb.created_at.max())
    start = max(fa.created_at.min(), fb.created_at.min(), end - pd.Timedelta(weeks=weeks))
    if start >= end:
        raise ValueError("These projects have no overlapping time window.")
    wA = (fa.created_at >= start) & (fa.created_at <= end)
    wB = (fb.created_at >= start) & (fb.created_at <= end)
    if scope == "complaints":
        wA, wB = wA & fa.is_complaint, wB & fb.is_complaint
    A, B = fa[wA], fb[wB]
    cA, cB = A[A.issue_id >= 0].issue_id.value_counts(), B[B.issue_id >= 0].issue_id.value_counts()
    sa, sb = context.space(app_a), context.space(app_b)
    matched = match_issues(app_a, app_b)
    used_a, used_b = {m[0] for m in matched}, {m[1] for m in matched}
    pairs = [(i, na.get(i), int(cA.get(i, 0)), j, nb.get(j), int(cB.get(j, 0))) for i, j, _ in matched]
    pairs += [(int(i), na.get(int(i)), int(c), None, None, 0) for i, c in cA.items() if int(i) not in used_a and c >= 5]
    pairs += [(None, None, 0, int(j), nb.get(int(j)), int(c)) for j, c in cB.items() if int(j) not in used_b and c >= 5]
    rows = _rows(pairs, len(A), len(B), scope)
    sim = {(i, j): s for i, j, s in matched}
    for r in rows:
        r["match_similarity"] = sim.get((r["a"]["issue_id"], r["b"]["issue_id"]))
    notes = [f"Both apps are compared over the same window: {start:%d %b %Y} – {end:%d %b %Y}."]
    if sa is None or sb is None:
        notes.append("Embeddings are missing for one project, so no issues could be matched across apps.")
    else:
        notes.append(f"{len(matched)} problems matched across apps (mutual nearest issue, cosine ≥ {MATCH_MIN}).")
    return jsonable({"mode": "apps", "a": {**_coverage(fa, wA, app_a), "app": app_a},
                     "b": {**_coverage(fb, wB, app_b), "app": app_b}, "rows": rows, "summary": _summary(rows),
                     "notes": notes})


def _summary(rows: list[dict]) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        out[r["status"]] = out.get(r["status"], 0) + 1
    return out


def _notes(f, mA, mB, mode) -> list[str]:
    notes = []
    if mode == "versions":
        miss = float(f.app_version.isna().mean())
        if miss > 0.05:
            notes.append(f"{miss:.0%} of this project's reviews have no version and are left out of both groups.")
    if mode == "languages":
        notes.append("Language is detected automatically; short or mixed-script reviews can be misclassified.")
    a, b = f[mA], f[mB]
    if len(a) and len(b):
        if a.created_at.max() < b.created_at.min() or b.created_at.max() < a.created_at.min():
            notes.append("The two groups cover different time periods, so seasonal or external events can differ.")
    notes.append("Differences are associations between groups, not proof of what caused them.")
    return notes


def options(app_key: str) -> dict[str, Any]:
    f, _, _ = context.frame(app_key)
    tl = timeline(f, min_reviews=30)
    langs = f.lang.fillna("und").value_counts()
    return jsonable({"versions": tl[["version", "store", "released", "reviews"]].to_dict("records")[::-1],
                     "languages": [{"lang": k, "name": LANG_NAMES.get(k, k), "reviews": int(v)}
                                   for k, v in langs.items() if v >= 30],
                     "range": [f.created_at.min().isoformat(), f.created_at.max().isoformat()]})
