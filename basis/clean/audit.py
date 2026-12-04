"""Independent audit of the cleaning rules.

The rules in quality.py are fast but blunt. To know how often they are wrong,
we draw a random stratified sample and ask an LLM judge — blind to our flags —
whether each review contains specific, usable feedback. Comparing the two
gives estimated error rates we can publish alongside the data:

  * low-info precision — of reviews we dropped as "low information", how many truly were?
  * kept precision     — of reviews we kept, how many really say something specific?
  * spam precision     — of reviews we flagged as spam, how many really are?
"""
from __future__ import annotations

import json
import random
from typing import Any

import pandas as pd
from sqlalchemy import select

from .. import db
from ..config import get_settings
from ..llm import LLM, get_llm

SYSTEM = ("You are auditing app-store reviews for a product team. Judge each review on its own. "
          "Reviews may be in English, Hindi, Hinglish or other Indian languages.")

PROMPT = """For each review decide:
- "specific": true if the review says something SPECIFIC a product team could act on or learn from
  (a feature, a bug, a payment/refund issue, delivery, pricing, ads, content, login/OTP, crash, speed, support...).
  false if it only expresses general sentiment ("good app", "worst app", "nice", "very bad experience") with nothing specific.
- "spam": true only for promotion, referral codes, links, gibberish or keyboard mashing.

Return a JSON array with one object per review, in order: {{"i": <number>, "specific": true|false, "spam": true|false}}

Reviews:
{items}"""


def run_audit(sample_per_group: int = 40, seed: int = 7, llm: LLM | None = None) -> dict[str, Any]:
    llm = llm or get_llm()
    if llm is None:
        raise ValueError("The audit needs an LLM (ANTHROPIC_API_KEY or OPENAI_API_KEY + LLM_MODEL).")
    with db.connect() as conn:
        c = db.clean_reviews.c
        df = pd.read_sql(select(c.review_id, c.app_key, c.text_clean, c.lang, c.keep, c.is_low_info, c.is_spam,
                                c.is_duplicate).where(c.text_clean != ""), conn)
    rng = random.Random(seed)
    groups = {
        "kept": df[df.keep],
        "low_info": df[df.is_low_info & ~df.is_spam],
        "spam": df[df.is_spam],
    }
    sample = []
    for g, d in groups.items():
        idx = list(d.index)
        rng.shuffle(idx)
        for i in idx[:sample_per_group]:
            sample.append((g, df.loc[i]))

    judged: list[dict[str, Any]] = []
    for start in range(0, len(sample), 20):
        batch = sample[start:start + 20]
        items = "\n".join(f"{j + 1}. {row.text_clean[:500]}" for j, (_, row) in enumerate(batch))
        res = llm.complete_json(PROMPT.format(items=items), SYSTEM, max_tokens=1200)
        by_i = {int(x.get("i", k + 1)): x for k, x in enumerate(res if isinstance(res, list) else [])}
        for j, (g, row) in enumerate(batch):
            v = by_i.get(j + 1)
            if v is None:
                continue
            judged.append({"group": g, "review_id": row.review_id, "app": row.app_key, "lang": row.lang,
                           "text": row.text_clean[:300], "specific": bool(v.get("specific")), "spam": bool(v.get("spam"))})
    j = pd.DataFrame(judged)

    def rate(mask: pd.Series) -> float | None:
        return round(float(mask.mean()), 3) if len(mask) else None

    kept, low, spam = j[j.group == "kept"], j[j.group == "low_info"], j[j.group == "spam"]
    result = {
        "judge": llm.name, "sample_per_group": sample_per_group, "judged": len(j),
        "kept_precision": rate(kept.specific),            # kept AND judge says specific
        "low_info_precision": rate(~low.specific),        # dropped as low-info AND judge agrees
        "spam_precision": rate(spam.spam | ~spam.specific),
        "examples_disagree": {
            "kept_but_not_specific": kept[~kept.specific].text.head(5).tolist(),
            "dropped_but_specific": low[low.specific].text.head(8).tolist(),
            "spam_but_judge_disagrees": spam[~spam.spam & spam.specific].text.head(5).tolist(),
        },
    }
    out = get_settings().outputs_dir / "audit_cleaning.json"
    out.write_text(json.dumps({"summary": result, "judgements": judged}, indent=2, ensure_ascii=False), encoding="utf-8")
    return result
