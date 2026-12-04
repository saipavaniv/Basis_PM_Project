"""Find the issue(s) a piece of text is about: "OTP verification failures" → issue #7.

Three signals, combined so none has to be perfect:
  keywords  overlap between the text's content words and the issue's keywords/title (works offline)
  meaning   cosine between the text's embedding and the issue's centroid (multilingual; needs the model)
  nearest   where the 200 complaints most similar to the text actually live (a k-NN vote over reviews)

`grounding` answers the question the ranking can't: do customers talk about this AT ALL? It counts
complaints that use the text's words and checks whether the nearest complaints concentrate in one
problem. A hypothesis about something nobody mentions gets strength "none" instead of being silently
tested against whichever problem happened to rank first.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

import numpy as np

from . import context

STOP = set("""a an the and or but if of to in on at for from by with without about into over under than then this that
these those is are was were be been being am do does did doing have has had having it its it's i me my we our you your
they them their he she his her not no nor so too very can could should would will just only also more most less least
some any all each every other such own same new latest current recent previous last first next app application apps
user users people customers customer reviews review complaints complaint negative positive feedback issue issues
problem problems reason reasons primary main top biggest major leading key driver drivers cause causes caused causing
because due related relating regarding version versions update updates release releases week weeks month months day
days year years since after before during among between versus vs compared compare increase increased increasing
decrease decreased decreasing rise rising rose fell drop dropped higher lower more less common frequent frequently
rating ratings star stars one two three four five 1 2 3 4 5 percent share actually really actual whether something
thing things getting get got make makes made many much lot lots""".split())

SYNONYMS = {
    "network": ["internet", "connection", "connectivity", "wifi", "data", "signal", "4g", "5g", "net", "offline"],
    "otp": ["verification", "code", "sms", "verify"],
    "payment": ["pay", "paid", "money", "transaction", "upi", "debited", "deducted", "refund"],
    "login": ["sign", "signin", "logout", "password", "account"],
    "crash": ["crashes", "crashing", "closes", "freeze", "stuck", "hang", "opening"],
    "slow": ["lag", "loading", "buffering", "speed", "late"],
    "ads": ["ad", "advertisement", "advertisements", "commercials"],
    "price": ["pricing", "expensive", "cost", "subscription", "plan", "charges", "fee"],
}


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[\w']+", (text or "").lower()) if t not in STOP and len(t) > 1]


def expand(words: list[str]) -> set[str]:
    out = set(words)
    for w in words:
        for k, syn in SYNONYMS.items():
            if w == k or w in syn:
                out.add(k)
                out.update(syn)
    return out


@lru_cache(maxsize=1)
def _query_embedder():
    from ..understand.embed import TfidfEmbedder, get_embedder
    emb = get_embedder()
    return None if isinstance(emb, TfidfEmbedder) else emb


def embed_query(text: str) -> np.ndarray | None:
    try:
        emb = _query_embedder()
    except Exception:  # noqa: BLE001 - semantic matching is optional
        return None
    if emb is None:
        return None
    v = emb.encode([text])[0].astype(np.float32)
    return v / max(float(np.linalg.norm(v)), 1e-9)


def match_issues(app_key: str, text: str, k: int = 5, exclude: set[int] | None = None) -> list[dict[str, Any]]:
    _, meta, _ = context.frame(app_key)
    names = context.titles(app_key)
    words = tokens(text)
    q = expand(words)
    ids = [i for i in sorted(meta) if not (exclude and i in exclude)]
    if not ids:
        return []
    kw = np.zeros(len(ids))
    for j, i in enumerate(ids):
        m = meta[i]
        bag = set(tokens(" ".join(m.get("keywords") or []) + " " + names.get(i, "")))
        if q and bag:
            hit = len(q & bag)
            direct = len(set(words) & bag)
            kw[j] = (hit + direct) / (len(set(words)) + 1)
    sem = np.zeros(len(ids))
    sp = context.space(app_key)
    qv = embed_query(text) if sp is not None else None
    if qv is not None:
        pos = {int(c): r for r, c in enumerate(sp.issue_ids)}
        raw = np.array([float(sp.raw_centroids[pos[i]] @ qv) if i in pos else 0.0 for i in ids])
        if raw.max() > raw.min():
            sem = (raw - raw.min()) / (raw.max() - raw.min())
    knn = np.zeros(len(ids))
    if qv is not None and sp is not None and len(sp.labels):
        votes = _knn_votes(sp, qv)
        knn = np.array([votes.get(i, 0.0) for i in ids])
    if qv is not None:
        knn_rel = knn / knn.max() if knn.max() > 0 else knn
        score = 0.35 * sem + 0.35 * knn_rel + 0.30 * np.clip(kw, 0, 1)
    else:
        score = kw
    order = np.argsort(-score)[:k]
    out = []
    for j in order:
        if score[j] <= 0:
            continue
        i = ids[j]
        out.append({"issue_id": int(i), "title": names.get(i), "score": round(float(score[j]), 3),
                    "keyword_overlap": round(float(kw[j]), 3), "semantic": round(float(sem[j]), 3) if qv is not None else None,
                    "nearest_share": round(float(knn[j]), 3) if qv is not None else None,
                    "keywords": (meta[i].get("keywords") or [])[:6]})
    return out


def _knn_votes(sp, qv: np.ndarray, k: int = 200) -> dict[int, float]:
    """Share of the k complaints closest to the text that belong to each problem."""
    sims = sp.raw @ qv
    k = int(min(k, max(20, len(sims) // 20), len(sims)))
    top = np.argpartition(-sims, k - 1)[:k]
    labs = sp.labels[top]
    out: dict[int, float] = {}
    for lab in labs[labs >= 0]:
        out[int(lab)] = out.get(int(lab), 0.0) + 1.0 / k
    return out


def grounding(app_key: str, text: str, issue_id: int | None = None) -> dict[str, Any]:
    """Do complaints talk about this at all, and does the matched problem really hold them?"""
    f, _, _ = context.frame(app_key)
    comp = f[f.is_complaint]
    from ..clean.quality import GENERIC_WORDS
    words = [w for w in dict.fromkeys(tokens(text)) if len(w) > 2 and w not in GENERIC_WORDS][:5]
    mentions = 0
    if words and len(comp):
        # a complaint "mentions" the claim when it uses at least half of its content words (or their synonyms)
        txt = comp.text_norm.fillna("")
        hits = np.zeros(len(comp), dtype=int)
        for w in words:
            alts = sorted(expand([w]), key=len, reverse=True)
            hits += txt.str.contains(r"\b(?:" + "|".join(re.escape(a) for a in alts) + r")", regex=True).to_numpy()
        need = max(1, -(-len(words) // 2))
        mentions = int((hits >= need).sum())
    share_in_issue = None
    sp = context.space(app_key)
    qv = embed_query(text) if sp is not None else None
    if qv is not None:
        votes = _knn_votes(sp, qv)
        if issue_id is None and votes:
            issue_id = max(votes, key=votes.get)
        share_in_issue = votes.get(int(issue_id), 0.0) if issue_id is not None else 0.0
    mention_share = mentions / max(len(comp), 1)
    if (share_in_issue is not None and share_in_issue >= 0.3) or (mentions >= 30 and mention_share >= 0.005):
        strength = "strong"
    elif (share_in_issue is not None and share_in_issue >= 0.12) or mentions >= 10:
        strength = "weak"
    else:
        strength = "none"
    return {"words": words[:8], "mentions": mentions, "mention_share": mention_share, "complaints": int(len(comp)),
            "issue_id": issue_id, "nearest_share": share_in_issue, "strength": strength,
            "semantic": qv is not None}
