"""Challenge a finding: "Is this really an OTP problem, or is it network connectivity?"

An investigation, not a chat. Four independent checks, each with its own number:

  1. co-mention   how often the issue's reviews mention the alternative, vs. how often other complaints do
                  (lift + one-sided Fisher exact test)
  2. meaning      share of the issue's reviews that sit closer to the alternative issue than to their own
  3. timing       do the two issues rise and fall together week to week? (Spearman on weekly shares)
  4. ratings      do reviews that mention the alternative rate differently? (context, not a verdict input)

Verdict
  holds                      the alternative is rarely mentioned / not over-represented
  partly_explained           the alternative is over-represented in a meaningful minority of reviews
  alternative_more_likely    most reviews mention it AND most sit closer to the alternative's centre
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from ..evidence import stats
from ..evidence.data import build_panel
from ..jsonutil import jsonable
from . import context, matching
from .reviews import cards


def challenge(app_key: str, issue_id: int, alternative: str, alt_issue_id: int | None = None) -> dict[str, Any]:
    alternative = (alternative or "").strip()
    if len(alternative) < 3:
        raise ValueError("Describe the alternative explanation, e.g. 'network connectivity'.")
    f, meta, run_id = context.frame(app_key)
    if issue_id not in meta:
        raise context.NotFound(f"Issue {issue_id} not found")
    names = context.titles(app_key)
    cands = matching.match_issues(app_key, alternative, k=5, exclude={issue_id})
    alt_id = alt_issue_id if alt_issue_id is not None else (cands[0]["issue_id"] if cands and cands[0]["score"] >= 0.2 else None)
    words = matching.tokens(alternative)
    lex = matching.expand(words)
    own = set(matching.tokens(" ".join(meta[issue_id].get("keywords") or []) + " " + (names.get(issue_id) or "")))
    if alt_id is not None:
        # the alternative issue's distinctive words only: words it shares with the challenged issue would
        # make every review of the challenged issue look like a co-mention
        lex |= set(matching.tokens(" ".join((meta[alt_id].get("keywords") or [])[:4]))) - own
    lex -= own - set(words)
    if not lex:
        raise ValueError("Couldn't extract any meaningful words from the alternative.")
    pattern = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, lex), key=len, reverse=True)) + r")\b")

    comp = f[f.is_complaint].copy()
    comp["mentions"] = comp.text_clean.fillna("").str.lower().str.contains(pattern)
    mine = comp[comp.issue_id == issue_id]
    rest = comp[(comp.issue_id != issue_id)]
    k1, n1 = int(mine.mentions.sum()), len(mine)
    k0, n0 = int(rest.mentions.sum()), len(rest)
    rr, lo, hi = stats.rate_ratio(k1, n1, k0, n0)
    p_co = stats.fisher_greater(k1, n1, k0, n0)
    share = k1 / n1 if n1 else 0.0

    # 2. meaning: who is closer to the alternative's centre than to their own?
    closer = None
    sp = context.space(app_key)
    if sp is not None and alt_id is not None:
        rows = np.array([sp.index[r] for r in mine.review_id if r in sp.index], dtype=int)
        if len(rows):
            ja = int(np.searchsorted(sp.issue_ids, alt_id))
            jo = int(np.searchsorted(sp.issue_ids, issue_id))
            closer = float((sp.centred[rows] @ sp.centroids[ja] > sp.centred[rows] @ sp.centroids[jo]).mean())

    # 3. timing
    timing = None
    if alt_id is not None:
        panel = build_panel(f, [issue_id, alt_id])
        if panel.m >= 8:
            a, b = panel.share(issue_id), panel.share(alt_id)
            rho = stats.spearman(a, b)
            timing = {"spearman": rho, "weeks": int(panel.m), "series": {"issue": a.round(4).tolist(),
                                                                          "alternative": b.round(4).tolist()},
                      "weeks_index": [w.isoformat() for w in panel.weeks]}

    # 4. ratings of mentioners vs non-mentioners inside the issue
    rating = None
    if k1 >= 5 and n1 - k1 >= 5:
        rating = {"mentioning": float(mine[mine.mentions].rating.mean()),
                  "not_mentioning": float(mine[~mine.mentions].rating.mean())}

    if n1 < 20:
        verdict = "inconclusive"
    elif share >= 0.4 and p_co < 0.05 and (closer is None or closer >= 0.5):
        verdict = "alternative_more_likely"
    elif share >= 0.15 and p_co < 0.05 and rr >= 1.5:
        verdict = "partly_explained"
    else:
        verdict = "holds"
    title, alt_title = names.get(issue_id), names.get(alt_id) if alt_id is not None else alternative
    head = {
        "holds": f"The finding holds. Only {share:.0%} of '{title}' reviews mention {alternative}"
                 + (f" ({rr:.1f}× the rate in other complaints)." if rr > 1 else ", no more than other complaints do."),
        "partly_explained": f"Partly. {share:.0%} of '{title}' reviews also mention {alternative} — {rr:.1f}× more than "
                            "other complaints. Some of these reports may share that cause.",
        "alternative_more_likely": f"The alternative fits better. {share:.0%} of reviews mention {alternative} and "
                                   f"{(closer or 0):.0%} sit closer to '{alt_title}' than to '{title}'.",
        "inconclusive": "Too few reviews in this issue to test the alternative.",
    }[verdict]
    ex_alt = mine[mine.mentions].sort_values("similarity", ascending=False).review_id.head(5).tolist()
    ex_orig = mine[~mine.mentions].sort_values("similarity", ascending=False).review_id.head(5).tolist()
    return jsonable({
        "issue_id": issue_id, "issue_title": title, "alternative": alternative, "verdict": verdict, "headline": head,
        "alternative_issue": {"issue_id": alt_id, "title": alt_title} if alt_id is not None else None,
        "alternative_candidates": cands, "lexicon": sorted(lex),
        "checks": [
            {"name": "Co-mention", "value": share, "fraction": [k1, n1],
             "detail": f"vs {k0 / n0:.1%} of other complaints (×{rr:.2f}, 95% CI ×{lo:.2f}–×{hi:.2f})",
             "p_value": p_co, "test": "one-sided Fisher exact"},
            {"name": "Closer in meaning to the alternative", "value": closer,
             "detail": "share of this issue's reviews nearer the alternative issue's centre" if closer is not None
             else "needs embeddings and a matching alternative issue"},
            {"name": "Moves together over time", "value": timing["spearman"] if timing else None,
             "detail": f"Spearman ρ of weekly shares over {timing['weeks']} weeks" if timing else "needs 8+ weeks"},
            {"name": "Ratings", "value": rating,
             "detail": "mean ★ of reviews that do / don't mention the alternative" if rating else "too few to compare"},
        ],
        "timing": timing,
        "evidence_for_alternative": cards(ex_alt, app_key),
        "evidence_for_original": cards(ex_orig, app_key),
        "limitations": ["Mentions are found by keywords (with synonyms), so sarcasm or unusual spelling can be missed.",
                        "Co-occurrence and co-movement show association, not cause.",
                        "Reviewers describe symptoms; the technical root cause may be neither explanation."],
        "run_id": run_id,
    })


def save(app_key: str, issue_id: int, alternative: str, result: dict, user_id: int | None) -> int:
    from .. import db
    with db.connect() as conn:
        cid = conn.execute(db.challenges.insert().values(app_key=app_key, issue_id=issue_id, run_id=result["run_id"],
                                                         alternative=alternative, result=result, verdict=result["verdict"],
                                                         user_id=user_id, created_at=db.utcnow())).inserted_primary_key[0]
    return int(cid)


def history(app_key: str, issue_id: int | None = None) -> list[dict]:
    from sqlalchemy import select
    from .. import db
    c = db.challenges.c
    q = select(c.id, c.issue_id, c.alternative, c.verdict, c.created_at).where(c.app_key == app_key).order_by(c.id.desc())
    if issue_id is not None:
        q = q.where(c.issue_id == issue_id)
    with db.connect() as conn:
        return jsonable([dict(r._mapping) for r in conn.execute(q.limit(30))])
