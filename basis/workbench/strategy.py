"""Product strategy views: where a competitor is ahead (complaints AND praise, by journey step and by
matched problem), and what users ask for (feature requests, kept apart from bug reports).

All comparisons use the same calendar weeks for both apps, and every difference carries a Fisher exact
test with Benjamini-Hochberg FDR, so "they're better at refunds" means a difference that is unlikely
to be chance.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..evidence import stats
from ..jsonutil import jsonable
from . import context, lexicon


def _two_sided(k1: int, n1: int, k0: int, n0: int) -> float:
    if not n1 or not n0:
        return 1.0
    return min(1.0, 2 * min(stats.fisher_greater(k1, n1, k0, n0), stats.fisher_less(k1, n1, k0, n0)))


def _examples(d: pd.DataFrame, k: int = 2) -> list[dict]:
    d = d.sort_values(["thumbs_up", "created_at"], ascending=False).head(k)
    return [{"review_id": r.review_id, "text": (r.text_clean or "")[:240],
             "rating": None if pd.isna(r.rating) else int(r.rating), "date": r.created_at.isoformat()}
            for r in d.itertuples()]


MIN_RATED = 100


def _common_window(fa: pd.DataFrame, fb: pd.DataFrame, weeks: int):
    """Kept reviews of both projects in the last `weeks` weeks that both cover."""
    end = min(fa.created_at.max(), fb.created_at.max())
    start = max(fa.created_at.min(), fb.created_at.min(), end - pd.Timedelta(weeks=weeks))
    if pd.isna(start) or pd.isna(end) or start >= end:
        return fa.iloc[:0], fb.iloc[:0], start, end
    A = fa[(fa.created_at >= start) & (fa.created_at <= end) & fa.keep.fillna(True).astype(bool)]
    B = fb[(fb.created_at >= start) & (fb.created_at <= end) & fb.keep.fillna(True).astype(bool)]
    return A, B, start, end


def gap(app_a: str, app_b: str, weeks: int = 12) -> dict[str, Any]:
    """A = this project, B = the competitor. Positive gap = B does better than A."""
    if app_a == app_b:
        raise ValueError("Pick a different project to compare with.")
    fa, _, _ = context.frame(app_a)
    fb, _, _ = context.frame(app_b)
    A, B, start, end = _common_window(fa, fb, weeks)
    na, nb = int(A.rating.notna().sum()), int(B.rating.notna().sum())
    if min(na, nb) < MIN_RATED:
        raise ValueError(f"Too few rated reviews in the weeks both projects cover ({na:,} here, {nb:,} for the "
                         f"other project; each needs {MIN_RATED}). Re-collect the older project so their dates "
                         "overlap, or pick another competitor.")
    tA, tB = lexicon.tag(A.text_norm, "journey"), lexicon.tag(B.text_norm, "journey")
    cA, cB = A.rating <= 3, B.rating <= 3
    pA, pB = A.rating >= 4, B.rating >= 4
    rows = []
    for step in tA.columns:
        r = {"step": step}
        for name, mA, mB in (("complaints", cA, cB), ("praise", pA, pB)):
            kA, nA = int((tA[step] & mA).sum()), int(mA.sum())
            kB, nB = int((tB[step] & mB).sum()), int(mB.sum())
            r[name] = {"a": kA / nA if nA else 0.0, "b": kB / nB if nB else 0.0, "ka": kA, "kb": kB, "na": nA, "nb": nB,
                       "p": _two_sided(kA, nA, kB, nB)}
        rows.append(r)
    q = stats.bh_fdr([r[x]["p"] for r in rows for x in ("complaints", "praise")])
    for i, r in enumerate(rows):
        r["complaints"]["q"], r["praise"]["q"] = float(q[2 * i]), float(q[2 * i + 1])
        c, p = r["complaints"], r["praise"]
        comp_dir = (1 if c["q"] < 0.05 and c["a"] > c["b"] * 1.15 else
                    -1 if c["q"] < 0.05 and c["b"] > c["a"] * 1.15 else 0)      # +1: A's users complain more
        praise_dir = (1 if p["q"] < 0.05 and p["b"] > p["a"] * 1.15 else
                      -1 if p["q"] < 0.05 and p["a"] > p["b"] * 1.15 else 0)    # +1: B's users praise it more
        total = comp_dir + praise_dir
        r["verdict"], r["label"] = {2: ("their_strength", "Their strength, your weakness"), 1: ("they_lead", "They're ahead"),
                                    -1: ("you_lead", "You're ahead"), -2: ("your_strength", "Your strength")}.get(
            total, ("mixed", "Mixed signals") if (comp_dir or praise_dir) else ("even", "No clear difference"))
        # one number for the heat map: + = competitor better. Log ratios so 2× and ½× are symmetric.
        eps = 1e-3
        r["score"] = float(np.clip((np.log((c["a"] + eps) / (c["b"] + eps)) if comp_dir else 0.0)
                                   + (np.log((p["b"] + eps) / (p["a"] + eps)) if praise_dir else 0.0), -2, 2))
        if r["verdict"] in ("their_strength", "they_lead"):
            r["their_praise"] = _examples(B[tB[step] & pB])
            r["your_complaints"] = _examples(A[tA[step] & cA])
    rows.sort(key=lambda r: -r["score"])
    # matched problems: where A's complaint share is significantly higher than B's for the same problem
    from .compare import match_issues
    ta, tb = context.titles(app_a), context.titles(app_b)
    CA, CB = A[cA & (A.issue_id >= 0)], B[cB & (B.issue_id >= 0)]
    matched = []
    for ia, ib, sim in match_issues(app_a, app_b):
        kA, kB = int((CA.issue_id == ia).sum()), int((CB.issue_id == ib).sum())
        matched.append({"a": {"issue_id": ia, "title": ta.get(ia), "share": kA / max(len(CA), 1), "count": kA},
                        "b": {"issue_id": ib, "title": tb.get(ib), "share": kB / max(len(CB), 1), "count": kB},
                        "similarity": sim, "p": _two_sided(kA, len(CA), kB, len(CB))})
    if matched:
        for m, qi in zip(matched, stats.bh_fdr([m["p"] for m in matched])):
            m["q"] = float(qi)
            m["ratio"] = (m["a"]["share"] + 1e-4) / (m["b"]["share"] + 1e-4)
    matched.sort(key=lambda m: -m["ratio"])
    names = {p_: n for p_, n in ((app_a, None), (app_b, None))}
    from .projects import list_projects
    for p_ in list_projects():
        if p_["app_key"] in names:
            names[p_["app_key"]] = p_["name"]
    return jsonable({"a": {"app_key": app_a, "name": names[app_a], "reviews": len(A), "complaints": int(cA.sum()),
                           "praise": int(pA.sum()), "mean_rating": float(A.rating.mean())},
                     "b": {"app_key": app_b, "name": names[app_b], "reviews": len(B), "complaints": int(cB.sum()),
                           "praise": int(pB.sum()), "mean_rating": float(B.rating.mean())},
                     "window": {"start": start, "end": end}, "steps": rows, "problems": matched,
                     "notes": ["Each journey step is found by its words (see the step's word list). Complaints are 1–3★, "
                               "praise 4–5★. Shares are of each app's own complaints or praise over the same weeks; "
                               "differences use Fisher's exact test with FDR control (q < 0.05) and must be at least "
                               "15% apart.",
                               "Problems are matched across apps when they are each other's nearest problem in meaning."]})


REQUEST_WORDS = frozenset("""add added adding feature features option options please kindly wish should would could
nice great allow provide give request requested introduce bring make need needs want wanted hona chahiye dena karo
daal better improve improvement also able""".split())


def feature_requests(app_key: str, weeks: int = 26) -> dict[str, Any]:
    """Reviews that ask for something ("please add", "wish it had", "hona chahiye"), grouped into themes."""
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer
    f, _, _ = context.frame(app_key)
    end = f.created_at.max()
    d = f[(f.created_at > end - pd.Timedelta(weeks=weeks)) & f.keep.fillna(True).astype(bool)]
    d = d[d.text_norm.fillna("").str.len() >= 25]
    req = d[lexicon.is_request(d.text_norm)]
    total = len(d)
    if len(req) < 15:
        return jsonable({"app_key": app_key, "requests": len(req), "reviews": total, "themes": [],
                         "notes": ["Fewer than 15 reviews ask for something in this period."]})
    from ..understand.titles import app_words
    ev = context.evidence(app_key)
    stop = sorted(lexicon._generic() | app_words(ev.get("app_name"), app_key) | REQUEST_WORDS)
    tf = TfidfVectorizer(min_df=2, max_features=6000, ngram_range=(1, 2), stop_words=stop, sublinear_tf=True)
    try:
        X = tf.fit_transform(req.text_norm.fillna(""))
    except ValueError:
        X = None
    k = int(np.clip(round(np.sqrt(len(req) / 12)), 2, 12))
    if X is not None and X.shape[1] >= k:
        lab = KMeans(n_clusters=k, n_init=4, random_state=0).fit_predict(X)
    else:
        lab = np.zeros(len(req), dtype=int)
    req = req.assign(theme=lab)
    recent = req.created_at > end - pd.Timedelta(weeks=4)
    themes = []
    for c in sorted(set(lab)):
        g = req[req.theme == c]
        terms = lexicon.distinctive_terms(g.text_norm, req[req.theme != c].text_norm, top=3, min_count=3,
                                          extra_stop=set(stop)) or lexicon.frequent_terms(g.text_norm, top=3, n_max=2,
                                                                                          extra_stop=set(stop))
        kr, nr = int((recent & (req.theme == c)).sum()), int(recent.sum())
        ko, no = len(g) - kr, len(req) - nr
        themes.append({"theme": int(c), "name": " · ".join(t["term"] for t in terms) or "other requests",
                       "count": len(g), "share_of_requests": len(g) / len(req), "mean_rating": float(g.rating.mean())
                       if g.rating.notna().any() else None, "low_rating_share": float((g.rating <= 3).mean())
                       if g.rating.notna().any() else None,
                       "recent_share": kr / nr if nr else 0.0, "earlier_share": ko / no if no else 0.0,
                       "rising": bool(nr and no and stats.fisher_greater(kr, nr, ko, no) < 0.05),
                       "examples": _examples(g, 3)})
    themes.sort(key=lambda t: -t["count"])
    return jsonable({"app_key": app_key, "weeks": weeks, "requests": len(req), "reviews": total,
                     "share": len(req) / total if total else 0.0, "themes": themes,
                     "notes": ["A review counts as a request when it uses request language (“please add”, “I wish”, "
                               "“should have”, “option to”, “hona chahiye”…). Themes are groups of similar requests "
                               "(TF-IDF + k-means); “rising” compares the last 4 weeks with the rest (Fisher p < 0.05)."]})


def competitors(app_key: str) -> list[dict[str, Any]]:
    """Other analysed store projects, most comparable first: same category, then most problems in common."""
    from .compare import match_issues
    from .projects import list_projects
    projects = list_projects()
    me = next((p for p in projects if p["app_key"] == app_key), None)
    mine = None
    out = []
    for p in projects:
        if p["app_key"] == app_key or p["status"] != "analysed" or p.get("source") in ("github", "csv", "web"):
            continue
        try:
            shared = len(match_issues(app_key, p["app_key"], min_sim=0.84))
        except Exception:  # noqa: BLE001
            shared = 0
        try:                         # can the two actually be compared? (enough rated reviews in common weeks)
            if mine is None:
                mine = context.frame(app_key)[0]
            A, B, _, _ = _common_window(mine, context.frame(p["app_key"])[0], 12)
            overlap = int(min(A.rating.notna().sum(), B.rating.notna().sum()))
        except Exception:  # noqa: BLE001
            overlap = 0
        same = bool(me and me.get("category") and me["category"] == p.get("category"))
        out.append({"app_key": p["app_key"], "name": p["name"], "category": p.get("category"),
                    "shared_problems": shared, "same_category": same, "comparable": overlap >= MIN_RATED,
                    "overlap_reviews": overlap})
    out.sort(key=lambda x: (not x["comparable"], not x["same_category"], -x["shared_problems"], x["name"]))
    return jsonable(out)
