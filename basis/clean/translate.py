"""Translation of non-English reviews (on demand, cached).

We deliberately do NOT translate every review: the Phase 3 embedding model is
multilingual, so "OTP नहीं आ रहा" and "OTP not coming" land next to each other
without translation. Translation is only needed for what a human reads:
quotes in reports, representative examples shown to the LLM, and audits.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Iterable

import pandas as pd
from sqlalchemy import select

from .. import db
from ..llm import LLM, LLMError, get_llm

log = logging.getLogger(__name__)

SYSTEM = ("You translate Indian app-store reviews into plain English. Reviews may be in Hindi, Tamil, Telugu, "
          "other Indian languages, or Hinglish (Hindi written in English letters). Keep product terms (OTP, UPI, KYC, "
          "refund, order) as they are. Preserve the reviewer's meaning and tone; do not add anything.")


def text_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def translate_texts(items: list[tuple[str, str]], llm: LLM, batch_size: int = 20) -> dict[str, str]:
    """items: [(text, source_lang)] → {text_hash: english}. Uses and fills the DB cache."""
    hashes = {text_hash(t): (t, lang) for t, lang in items if t}
    out: dict[str, str] = {}
    with db.connect() as conn:
        for i in range(0, len(hashes), 900):
            chunk = list(hashes)[i:i + 900]
            for h, tr in conn.execute(select(db.translations.c.text_hash, db.translations.c.translation)
                                      .where(db.translations.c.text_hash.in_(chunk), db.translations.c.target_lang == "en")):
                out[h] = tr
    todo = [(h, t, l) for h, (t, l) in hashes.items() if h not in out]
    for i in range(0, len(todo), batch_size):
        batch = todo[i:i + batch_size]
        numbered = "\n".join(f"{j + 1}. [{l}] {t[:600]}" for j, (_, t, l) in enumerate(batch))
        prompt = (f"Translate each review to English. Return a JSON array of {len(batch)} strings, in the same order.\n\n"
                  f"{numbered}")
        try:
            result = llm.complete_json(prompt, SYSTEM, max_tokens=200 + 120 * len(batch))
        except LLMError as exc:
            log.warning("translation batch failed: %s", exc)
            continue
        if not isinstance(result, list) or len(result) != len(batch):
            log.warning("translation batch returned %s items for %s inputs; skipped",
                        len(result) if isinstance(result, list) else "non-list", len(batch))
            continue
        rows = []
        now = db.utcnow()
        for (h, _, l), tr in zip(batch, result):
            tr = str(tr).strip()
            out[h] = tr
            rows.append({"text_hash": h, "target_lang": "en", "source_lang": l, "translation": tr,
                         "provider": llm.name, "created_at": now})
        with db.connect() as conn:
            db.upsert(conn, db.translations, rows, ["text_hash", "target_lang"], update=True)
    return out


def translate_sample(app_keys: Iterable[str] | None = None, per_app: int = 150, llm: LLM | None = None) -> int:
    """Translate the most useful non-English kept reviews per app (most-liked first, then newest)."""
    llm = llm or get_llm()
    if llm is None:
        raise ValueError("No LLM configured. Add ANTHROPIC_API_KEY (or OPENAI_API_KEY + LLM_MODEL) to .env")
    with db.connect() as conn:
        q = (select(db.clean_reviews.c.text_clean, db.clean_reviews.c.lang, db.clean_reviews.c.app_key,
                    db.reviews.c.thumbs_up, db.reviews.c.created_at)
             .join(db.reviews, db.reviews.c.review_id == db.clean_reviews.c.review_id)
             .where(db.clean_reviews.c.keep.is_(True), db.clean_reviews.c.lang.notin_(["en", "und"])))
        if app_keys:
            q = q.where(db.clean_reviews.c.app_key.in_(list(app_keys)))
        df = pd.read_sql(q, conn)
    if df.empty:
        return 0
    df = df.sort_values(["thumbs_up", "created_at"], ascending=False)
    picked = df.groupby("app_key").head(per_app)
    done = translate_texts(list(zip(picked.text_clean, picked.lang)), llm)
    return len(done)


def get_translations(texts: Iterable[str]) -> dict[str, str]:
    """Cached English translations for texts (missing ones are simply absent)."""
    hs = {text_hash(t): t for t in texts if t}
    out: dict[str, str] = {}
    with db.connect() as conn:
        for i in range(0, len(hs), 900):
            chunk = list(hs)[i:i + 900]
            for h, tr in conn.execute(select(db.translations.c.text_hash, db.translations.c.translation)
                                      .where(db.translations.c.text_hash.in_(chunk), db.translations.c.target_lang == "en")):
                out[hs[h]] = tr
    return out
