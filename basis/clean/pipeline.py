"""Phase 2 cleaning pipeline: reviews → clean_reviews."""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Callable

import pandas as pd
from sqlalchemy import select

from .. import db
from . import language, quality, text

log = logging.getLogger(__name__)

TEMPLATE_MIN_CHARS = 40          # identical long texts from different accounts = copy-paste campaign
TEMPLATE_MIN_COPIES = 3


def _load(app_key: str) -> pd.DataFrame:
    with db.connect() as conn:
        df = pd.read_sql(select(db.reviews.c.review_id, db.reviews.c.app_key, db.reviews.c.store, db.reviews.c.rating,
                                db.reviews.c.title, db.reviews.c.text, db.reviews.c.author_hash,
                                db.reviews.c.created_at).where(db.reviews.c.app_key == app_key), conn)
    if not df.empty:
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True, format="mixed")
    return df.sort_values("created_at").reset_index(drop=True)


def clean_app(app_key: str) -> dict[str, Any]:
    df = _load(app_key)
    if df.empty:
        return {"app": app_key, "reviews": 0}
    rows: list[dict[str, Any]] = []
    now = db.utcnow()
    for r in df.itertuples(index=False):
        raw = r.text or ""
        if r.store != "play" and r.title and r.title.strip() and r.title.strip().lower() not in raw.lower():
            raw = f"{r.title.strip()}. {raw}"          # App Store / GitHub titles often hold the actual complaint
        clean, masked = text.clean_text(raw)
        norm = text.normalise_for_matching(clean)
        toks = text.tokens(norm)
        emoji = text.count_emoji(clean)
        lang = language.detect(clean, toks) if clean else language.LangResult("und", "none", 0.0)
        flags = quality.assess(clean, norm, toks, int(r.rating or 0), emoji) if clean else None
        rows.append({
            "review_id": r.review_id, "app_key": app_key, "text_clean": clean, "text_norm": norm,
            "lang": lang.lang, "script": lang.script, "lang_confidence": lang.confidence, "word_count": len(toks),
            "emoji_count": emoji, "pii_masked": masked, "is_duplicate": False, "duplicate_of": None, "dup_kind": None,
            "is_spam": bool(flags and flags.is_spam), "spam_reason": flags.spam_reason if flags else None,
            "is_low_info": bool(flags is None or flags.is_low_info),
            "rating_text_mismatch": bool(flags and flags.rating_text_mismatch),
            "keep": False, "cleaned_at": now, "_author": r.author_hash,
        })

    # ---- duplicates (rows are in time order, so the first copy is the original)
    first_by_author_text: dict[tuple, str] = {}
    by_text: dict[str, list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        norm = row["text_norm"]
        if not norm:
            continue
        key = (row["_author"], norm)
        if row["_author"] and key in first_by_author_text:
            row.update(is_duplicate=True, duplicate_of=first_by_author_text[key], dup_kind="same_author")
        else:
            first_by_author_text[key] = row["review_id"]
        if len(norm) >= TEMPLATE_MIN_CHARS:
            by_text[norm].append(i)
    for idxs in by_text.values():
        authors = {rows[i]["_author"] for i in idxs}
        if len(idxs) >= TEMPLATE_MIN_COPIES and len(authors) >= TEMPLATE_MIN_COPIES:
            original = rows[idxs[0]]["review_id"]
            for i in idxs[1:]:
                if not rows[i]["is_duplicate"]:
                    rows[i].update(is_duplicate=True, duplicate_of=original, dup_kind="template")

    for row in rows:
        row["keep"] = bool(row["text_norm"]) and not (row["is_duplicate"] or row["is_spam"] or row["is_low_info"])
        row.pop("_author")

    with db.connect() as conn:
        db.upsert(conn, db.clean_reviews, rows, ["review_id"], update=True)

    out = pd.DataFrame(rows)
    return {
        "app": app_key, "reviews": len(out), "kept": int(out.keep.sum()), "kept_pct": round(100 * out.keep.mean(), 1),
        "low_info": int(out.is_low_info.sum()), "spam": int(out.is_spam.sum()), "duplicates": int(out.is_duplicate.sum()),
        "pii_masked": int(out.pii_masked.sum()), "mismatch": int(out.rating_text_mismatch.sum()),
        "langs": out.lang.value_counts().head(6).to_dict(),
    }


def clean(app_keys: list[str] | None = None, progress: Callable[[str], None] = print) -> dict[str, Any]:
    with db.connect() as conn:
        q = select(db.apps.c.app_key).order_by(db.apps.c.app_key)
        keys = [k for (k,) in conn.execute(q)]
    if app_keys:
        unknown = set(app_keys) - set(keys)
        if unknown:
            raise ValueError(f"Unknown app key(s): {', '.join(sorted(unknown))}")
        keys = [k for k in keys if k in app_keys]
    totals: dict[str, Any] = {"apps": 0, "reviews": 0, "kept": 0}
    for k in keys:
        s = clean_app(k)
        if not s["reviews"]:
            progress(f"[{k}] no reviews yet — skipped")
            continue
        totals["apps"] += 1
        totals["reviews"] += s["reviews"]
        totals["kept"] += s["kept"]
        progress(f"[{k}] {s['reviews']:,} reviews → kept {s['kept']:,} ({s['kept_pct']}%) · low-info {s['low_info']:,} · "
                 f"spam {s['spam']:,} · dupes {s['duplicates']:,} · PII masked {s['pii_masked']:,} · langs {s['langs']}")
    if totals["reviews"]:
        totals["kept_pct"] = round(100 * totals["kept"] / totals["reviews"], 1)
    return totals
