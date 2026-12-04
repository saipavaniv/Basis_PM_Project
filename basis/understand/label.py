"""Name each issue and judge how coherent it is.

Naming uses ~12 representative reviews (closest to the issue centre, picked with diversity so we
don't show 12 copies of the same sentence) plus distinctive keywords (class-based TF-IDF).

The three layers from the project design:
  symptom    — what users see                      ("app shows 'payment failed'")
  problem    — likely underlying problem            ("UPI callback times out; money debited, order not placed")
  user_need  — the need behind it (a HYPOTHESIS)    ("confidence that money is safe when a payment fails")

Coherence is judged separately and blind: a judge sees the issue title and RANDOM members (not the
representatives used for naming) and marks which ones really belong. Share that belong = purity.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..llm import LLM, LLMError

log = logging.getLogger(__name__)

CATEGORIES = ["bug/crash", "performance", "login/account", "payments/refunds", "pricing/subscription", "ads",
              "content/catalogue", "delivery/fulfilment", "customer support", "ux/design", "notifications",
              "security/fraud", "compatibility/device", "other"]

_STOP = set("""a an the this that it its is was are am be been to of in on and or for with at by from as but if so
not no do does did done have has had i me my we our you your they them their he she his her there here what which who
whom when where why how all any both each few more most other some such only own same than too very can will just
app apps application please plz pls also even get got one use using used now still again after before""".split())


@dataclass
class IssueLabel:
    title: str
    symptom: str = ""
    problem: str = ""
    user_need: str = ""
    category: str = "other"
    single_issue: bool = True
    source: str = "keywords"
    extra: dict[str, Any] = field(default_factory=dict)


def keywords_per_cluster(norm_texts: list[str], labels: np.ndarray, top: int = 8,
                         extra_stop: set[str] | None = None) -> dict[int, list[str]]:
    """Class-based TF-IDF: words frequent in THIS issue but not in all issues.
    Generic sentiment words ("worst", "good", "time") and the app's own name are excluded."""
    import warnings

    from sklearn.feature_extraction.text import CountVectorizer

    from ..clean.quality import GENERIC_WORDS
    warnings.filterwarnings("ignore", message="Your stop_words may be inconsistent")
    stop = _STOP | GENERIC_WORDS | (extra_stop or set())
    ids = sorted(set(labels.tolist()) - {-1})
    if not ids:
        return {}
    docs = [" ".join(norm_texts[i] for i in np.where(labels == c)[0]) for c in ids]
    # text_norm is already normalised & space-separated; splitting on spaces keeps Hindi/Tamil words whole
    # (a regex tokenizer cuts them at vowel signs: "अपडेट" → "अपड").
    cv = CountVectorizer(ngram_range=(1, 2), min_df=1, max_features=60_000, lowercase=False,
                         tokenizer=lambda t: [w for w in t.split() if len(w) > 1 and w not in stop],
                         token_pattern=None)
    tf = cv.fit_transform(docs).astype(float)
    tf = tf.multiply(1 / np.maximum(tf.sum(axis=1), 1)).tocsr()
    df = (tf > 0).sum(axis=0).A1
    idf = np.log(1 + len(ids) / np.maximum(df, 1))
    vocab = np.array(cv.get_feature_names_out())
    out = {}
    for row, c in enumerate(ids):
        scores = tf[row].toarray().ravel() * idf
        best = [i for i in scores.argsort()[::-1][:top * 3] if scores[i] > 0]   # never pad with other issues' words
        words: list[str] = []
        for w in vocab[best]:
            if not any(w in x or x in w for x in words):   # avoid "refund" + "refund not"
                words.append(w)
            if len(words) == top:
                break
        out[c] = words
    return out


def representatives(vectors: np.ndarray, member_idx: np.ndarray, centroid: np.ndarray, k: int = 12,
                    diversity: float = 0.35) -> list[int]:
    """Maximal marginal relevance: close to the centre, but not near-duplicates of each other."""
    if len(member_idx) <= k:
        return member_idx.tolist()
    sims = vectors[member_idx] @ centroid
    pool = member_idx[np.argsort(-sims)[: min(len(member_idx), 150)]]
    pool_sims = dict(zip(member_idx.tolist(), sims.tolist()))
    chosen = [int(pool[0])]
    while len(chosen) < k:
        best, best_score = None, -1e9
        for i in pool:
            i = int(i)
            if i in chosen:
                continue
            redundancy = max(float(vectors[i] @ vectors[j]) for j in chosen)
            score = (1 - diversity) * pool_sims[i] - diversity * redundancy
            if score > best_score:
                best, best_score = i, score
        if best is None:
            break
        chosen.append(best)
    return chosen


NAME_SYSTEM = ("You are a senior product manager analysing app-store complaints. You are precise and never invent "
               "facts that are not supported by the reviews. Reviews may be in English, Hindi, Hinglish or other "
               "Indian languages.")

NAME_PROMPT = """App: {app}
These complaints were grouped together automatically. Distinctive keywords: {keywords}

Reviews (★ rating · app version · text):
{reviews}

Describe the ONE problem these reviews share. Return JSON:
{{
  "title": "plain-English issue name, max 7 words, specific (e.g. 'OTP not arriving at login', not 'Login issues')",
  "symptom": "what users experience, one sentence",
  "problem": "the most likely underlying product/technical problem, one sentence; say 'unclear' if the reviews don't support a cause",
  "user_need": "the need behind the complaint, one sentence (this is a hypothesis to verify with users)",
  "category": one of {categories},
  "single_issue": true if most reviews describe the same problem, false if this is a mix of different problems,
  "mixed_topics": ["if single_issue is false, list the different problems"]
}}"""

JUDGE_PROMPT = """Issue: "{title}" — {symptom}

For each review below, answer whether it is mainly about THIS issue.
Return a JSON array of booleans, one per review, in order.

{reviews}"""


def name_issue(llm: LLM | None, app: str, keywords: list[str], rep_rows: list[dict[str, Any]]) -> IssueLabel:
    fallback = IssueLabel(title=" · ".join(keywords[:3]) or "unlabelled issue", source="keywords")
    if llm is None:
        return fallback
    lines = "\n".join(f"- {str(r['rating']) + '★' if r.get('rating') else 'unrated'} · v{r.get('app_version') or '?'} · {r['text'][:350]}" for r in rep_rows)
    try:
        d = llm.complete_json(NAME_PROMPT.format(app=app, keywords=", ".join(keywords), reviews=lines,
                                                 categories=CATEGORIES), NAME_SYSTEM, max_tokens=600)
    except LLMError as exc:
        log.warning("naming failed (%s); using keywords", exc)
        return fallback
    if not isinstance(d, dict) or not d.get("title"):
        return fallback
    cat = d.get("category") if d.get("category") in CATEGORIES else "other"
    return IssueLabel(title=str(d["title"])[:120], symptom=str(d.get("symptom", "")), problem=str(d.get("problem", "")),
                      user_need=str(d.get("user_need", "")), category=cat,
                      single_issue=bool(d.get("single_issue", True)), source=f"llm:{llm.name}",
                      extra={"mixed_topics": d.get("mixed_topics") or []})


def judge_purity(llm: LLM | None, label: IssueLabel, texts: list[str]) -> float | None:
    if llm is None or not texts:
        return None
    numbered = "\n".join(f"{i + 1}. {t[:300]}" for i, t in enumerate(texts))
    try:
        res = llm.complete_json(JUDGE_PROMPT.format(title=label.title, symptom=label.symptom, reviews=numbered),
                                NAME_SYSTEM, max_tokens=300)
    except LLMError as exc:
        log.warning("purity judge failed: %s", exc)
        return None
    if not isinstance(res, list) or len(res) != len(texts):
        return None
    return float(np.mean([bool(x) for x in res]))


def random_members(member_idx: np.ndarray, exclude: list[int], k: int, seed: int) -> list[int]:
    rng = random.Random(seed)
    pool = [int(i) for i in member_idx if int(i) not in set(exclude)] or [int(i) for i in member_idx]
    rng.shuffle(pool)
    return pool[:k]
