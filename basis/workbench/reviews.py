"""Review explorer, data coverage, and the review "cards" every evidence view shows.

A card always keeps the ORIGINAL text, the cleaned text, and (if one exists) a translation as separate
fields, and says explicitly when metadata (version, language) was not provided by the store.
"""
from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import and_, func, or_, select

from .. import db
from ..clean.translate import get_translations
from ..evidence.data import latest_run_id
from ..evidence.versions import version_key
from ..jsonutil import jsonable
from . import context

QUALITY = {
    "kept": lambda c: c.keep.is_(True),
    "low_info": lambda c: c.is_low_info.is_(True),
    "spam": lambda c: c.is_spam.is_(True),
    "duplicate": lambda c: c.is_duplicate.is_(True),
}


def cards(review_ids: list[str], app_key: str | None = None, explain: bool = False) -> list[dict[str, Any]]:
    """Full review records in the given order (missing ids are skipped)."""
    if not review_ids:
        return []
    r, c = db.reviews.c, db.clean_reviews.c
    rows: list[dict] = []
    with db.connect() as conn:
        for i in range(0, len(review_ids), 900):
            chunk = review_ids[i:i + 900]
            rows += [dict(x._mapping) for x in conn.execute(
                select(r.review_id, r.app_key, r.store, r.rating, r.title, r.text, r.created_at, r.app_version,
                       r.thumbs_up, r.reply_text, c.text_clean, c.lang, c.script, c.lang_confidence, c.is_low_info,
                       c.is_spam, c.is_duplicate, c.keep, c.pii_masked)
                .select_from(db.reviews.outerjoin(db.clean_reviews, c.review_id == r.review_id))
                .where(r.review_id.in_(chunk)))]
    by = {x["review_id"]: x for x in rows}
    ordered = [by[i] for i in review_ids if i in by]
    trans = get_translations([x["text_clean"] for x in ordered if x.get("text_clean") and x.get("lang") not in (None, "en")])
    from ..clean.translate import text_hash
    labels = _labels(app_key or (ordered[0]["app_key"] if ordered else None), [x["review_id"] for x in ordered])
    why = context.explain_assignments(app_key, [x["review_id"] for x in ordered]) if (explain and app_key) else {}
    out = []
    for x in ordered:
        t = x.get("text_clean")
        out.append({
            **x,
            "original_text": x.pop("text"),
            "translation": trans.get(text_hash(t)) if t else None,
            "version_key": version_key(x.get("app_version"), store=x.get("store")),
            "missing": [k for k, v in (("version", x.get("app_version")), ("language", x.get("lang"))) if not v
                        or v == "und"],
            "issue_id": labels.get(x["review_id"], {}).get("issue_id"),
            "assignment": labels.get(x["review_id"]),
            "why": why.get(x["review_id"]),
        })
    return jsonable(out)


def _labels(app_key: str | None, ids: list[str]) -> dict[str, dict]:
    if not app_key or not ids:
        return {}
    run_id = latest_run_id(app_key)
    if not run_id:
        return {}
    a = db.issue_assignments.c
    out = {}
    with db.connect() as conn:
        for i in range(0, len(ids), 900):
            for row in conn.execute(select(a.review_id, a.issue_id, a.similarity, a.how)
                                    .where(a.run_id == run_id).where(a.review_id.in_(ids[i:i + 900]))):
                out[row.review_id] = {"issue_id": row.issue_id, "similarity": row.similarity, "how": row.how}
    return out


def explore(app_key: str, *, q: str | None = None, rating: list[int] | None = None, lang: list[str] | None = None,
            store: str | None = None, version: str | None = None, issue_id: int | None = None,
            quality: str = "all", since: str | None = None, until: str | None = None, missing: str | None = None,
            sort: str = "recent", limit: int = 50, offset: int = 0) -> dict[str, Any]:
    r, c, a = db.reviews.c, db.clean_reviews.c, db.issue_assignments.c
    run_id = latest_run_id(app_key)
    query = select(r.review_id).select_from(db.reviews.outerjoin(db.clean_reviews, c.review_id == r.review_id))
    conds = [r.app_key == app_key]
    if issue_id is not None:
        if not run_id:
            raise context.NoAnalysis("No analysis yet — issues aren't available.")
        query = query.join(db.issue_assignments, and_(a.review_id == r.review_id, a.run_id == run_id))
        conds.append(a.issue_id == issue_id)
    if q:
        like = f"%{q.strip()}%"
        conds.append(or_(r.text.ilike(like), c.text_clean.ilike(like)))
    if rating:
        conds.append(r.rating.in_(rating))
    if lang:
        conds.append(c.lang.in_(lang))
    if store:
        conds.append(r.store == store)
    if version:
        if version.startswith("ios-"):
            conds.append(r.store == "apple")
            version = version[4:]
        conds.append(r.app_version.like(f"{version}%"))
    if since:
        conds.append(r.created_at >= pd.Timestamp(since).to_pydatetime())
    if until:
        conds.append(r.created_at < pd.Timestamp(until).to_pydatetime())
    if missing == "version":
        conds.append(or_(r.app_version.is_(None), r.app_version == ""))
    if quality != "all":
        if quality not in QUALITY:
            raise ValueError(f"quality must be one of all, {', '.join(QUALITY)}")
        conds.append(QUALITY[quality](c))
    query = query.where(*conds)
    order = {"recent": r.created_at.desc(), "oldest": r.created_at.asc(), "helpful": r.thumbs_up.desc(),
             "rating_low": r.rating.asc(), "rating_high": r.rating.desc()}.get(sort)
    if order is None:
        raise ValueError("sort must be recent, oldest, helpful, rating_low or rating_high")
    with db.connect() as conn:
        total = conn.execute(select(func.count()).select_from(query.subquery())).scalar()
        ids = [x[0] for x in conn.execute(query.order_by(order).limit(limit).offset(offset))]
    return {"total": total, "limit": limit, "offset": offset, "items": cards(ids, app_key)}


def facets(app_key: str) -> dict[str, Any]:
    """Counts behind the review explorer filters + an honest data-coverage summary."""
    r, c = db.reviews.c, db.clean_reviews.c
    with db.connect() as conn:
        total = conn.execute(select(func.count()).where(r.app_key == app_key)).scalar()
        if not total:
            return {"total": 0}
        by_store = {k: v for k, v in conn.execute(select(r.store, func.count()).where(r.app_key == app_key).group_by(r.store))}
        by_rating = {int(k): v for k, v in conn.execute(select(r.rating, func.count()).where(r.app_key == app_key)
                                                        .group_by(r.rating))}
        by_lang = {k or "und": v for k, v in conn.execute(select(c.lang, func.count()).where(c.app_key == app_key)
                                                           .group_by(c.lang).order_by(func.count().desc()))}
        no_version = conn.execute(select(func.count()).where(r.app_key == app_key)
                                  .where(or_(r.app_version.is_(None), r.app_version == ""))).scalar()
        q = {k: conn.execute(select(func.count()).where(c.app_key == app_key).where(f(c))).scalar() for k, f in QUALITY.items()}
        cleaned = conn.execute(select(func.count()).where(c.app_key == app_key)).scalar()
        complaints = conn.execute(select(func.count()).select_from(db.reviews.join(db.clean_reviews, c.review_id == r.review_id))
                                  .where(r.app_key == app_key).where(c.keep.is_(True)).where(r.rating <= 3)).scalar()
        span = {k: (a, b, n) for k, a, b, n in conn.execute(
            select(r.store, func.min(r.created_at), func.max(r.created_at), func.count()).where(r.app_key == app_key)
            .group_by(r.store))}
        versions = conn.execute(select(r.app_version, r.store, func.count()).where(r.app_key == app_key)
                                .where(r.app_version.isnot(None)).group_by(r.app_version, r.store)
                                .order_by(func.max(r.created_at).desc()).limit(40)).all()
        runs = conn.execute(select(db.collection_runs).where(db.collection_runs.c.app_key == app_key)
                            .order_by(db.collection_runs.c.started_at.desc()).limit(10)).mappings().all()
    run_id = latest_run_id(app_key)
    assigned = 0
    if run_id:
        with db.connect() as conn:
            assigned = conn.execute(select(func.count()).where(db.issue_assignments.c.run_id == run_id)
                                    .where(db.issue_assignments.c.issue_id >= 0)).scalar()
    vk: dict[str, int] = {}
    for v, st, n in versions:
        k = version_key(v, store=st)
        if k:
            vk[k] = vk.get(k, 0) + n
    return jsonable({
        "total": total, "by_store": by_store, "by_rating": by_rating, "by_lang": by_lang,
        "versions": [{"version": k, "reviews": n} for k, n in vk.items()],
        "funnel": {"collected": total, "cleaned": cleaned, "kept": q["kept"], "complaints": complaints,
                   "in_an_issue": assigned},
        "quality": q,
        "missing": {"version": no_version, "version_share": no_version / total,
                    "language_undetermined": by_lang.get("und", 0)},
        "coverage": [{"store": k, "first": a, "last": b, "reviews": n} for k, (a, b, n) in span.items()],
        "ingestion": [dict(x) for x in runs],
    })
