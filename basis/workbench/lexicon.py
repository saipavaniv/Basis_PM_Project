"""Domain knowledge used by root-cause analysis and strategy views.

Small, transparent word lists (English + romanised Hindi/Hinglish + common Devanagari) rather than a model,
so every tag a PM sees can be traced to the words that produced it. Patterns are matched on `text_norm`
(lower-case, punctuation stripped).
"""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import pandas as pd

# Where in the user's journey a complaint happens. Domain-neutral enough for delivery, payments,
# travel, streaming and fintech apps; a review can touch several steps.
JOURNEY: dict[str, list[str]] = {
    "Account and login": ["login", "log in", "logged out", "sign in", "signup", "sign up", "otp", "password", "verify",
                          "verification", "kyc", "account blocked", "account suspended", "account locked", "pin",
                          "aadhaar", "face id", "fingerprint", "लॉगिन", "ओटीपी"],
    "Search and browse": ["search", "menu", "filter", "find", "catalog", "catalogue", "listing", "not showing",
                          "not available", "out of stock", "recommendation", "browse"],
    "Cart, price and offers": ["cart", "checkout", "coupon", "promo", "offer", "discount", "price", "pricing",
                               "expensive", "costly", "charges", "fee", "fees", "surge", "platform fee", "gst",
                               "mehnga", "mehenga", "mahanga", "महंगा"],
    "Payment": ["payment", "pay ", "paid", "upi", "card", "wallet", "transaction", "deducted", "debited", "bank",
                "net banking", "emi", "money cut", "paisa kat", "paise kat", "पेमेंट", "पैसे कट"],
    "Delivery and fulfilment": ["delivery", "delivered", "deliver", "late", "delay", "delayed", "rider", "driver",
                                "delivery partner", "delivery boy", "courier", "tracking", "track", "arrived",
                                "cold food", "spilled", "missing item", "wrong order", "wrong item", "pickup",
                                "ride", "cab", "train", "ticket", "booking", "डिलीवरी"],
    "Refund and cancellation": ["refund", "refunded", "cancel", "cancelled", "canceled", "cancellation", "return",
                                "money back", "paisa wapas", "paise wapas", "wapas nahi", "रिफंड", "कैंसिल"],
    "Customer support": ["customer care", "customer support", "customer service", "support", "helpline", "agent",
                         "executive", "chat support", "chatbot", "chat bot", "bot", "no response", "call center",
                         "complaint", "escalate", "ticket raised", "कस्टमर केयर"],
    "App performance": ["crash", "crashes", "crashing", "slow", "lag", "hang", "hangs", "freeze", "stuck", "loading",
                        "not opening", "not working", "bug", "glitch", "error", "update", "server", "network error",
                        "black screen", "white screen", "battery", "buffering"],
    "Quality of product or content": ["quality", "taste", "stale", "fresh", "hygiene", "quantity", "portion",
                                      "damaged", "fake", "expired", "content", "subtitles", "video quality",
                                      "audio", "resolution", "episodes"],
}

# Companies and parties outside the app that complaints blame (a fishbone "third parties" bone)
THIRD_PARTIES: dict[str, list[str]] = {
    "Restaurant or seller": ["restaurant", "seller", "merchant", "vendor", "store", "shop", "hotel"],
    "Delivery partner or driver": ["delivery partner", "delivery boy", "rider", "driver", "captain", "courier", "agent"],
    "Bank or card network": ["bank", "sbi", "hdfc", "icici", "axis", "kotak", "card", "visa", "mastercard", "rupay"],
    "UPI or wallet app": ["upi", "gpay", "google pay", "phonepe", "paytm", "bhim", "wallet", "npci"],
    "Telecom or SMS": ["sms", "otp not", "network", "jio", "airtel", "vodafone", " vi "],
    "Government or railways": ["irctc", "railway", "aadhaar", "uidai", "government", "govt"],
}

# Phrases that introduce a cause in a review ("…because the restaurant cancelled")
CAUSE_MARKERS = [r"because", r"since", r"due to", r"after", r"when i", r"when the", r"every time", r"whenever",
                 r"as soon as", r"caused by", r"kyunki", r"kyuki", r"jab", r"ke baad", r"ki wajah se", r"wajah se",
                 r"क्योंकि", r"के बाद"]

# Feature requests: "please add", "wish it had", "hona chahiye"
REQUEST_PATTERNS = [
    r"\bplease add\b", r"\bplz add\b", r"\bpls add\b", r"\bkindly add\b", r"\bcan you (?:please )?add\b",
    r"\bcould you (?:please )?add\b", r"\badd (?:an |a |the )?(?:option|feature|button|setting|filter)\b",
    r"\bi wish\b", r"\bwish (?:it|there|you|they) (?:had|was|were|would|could)\b", r"\bwould be (?:nice|great|good|better|helpful)\b",
    r"\bit would be (?:great|nice|helpful)\b", r"\bshould (?:have|add|provide|include|bring|allow|introduce)\b",
    r"\bneed (?:a|an|the) (?:option|feature|setting|filter|button)\b", r"\bfeature request\b", r"\ballow (?:us|users) to\b",
    r"\bgive (?:us )?(?:an |a )?option\b", r"\bprovide (?:an |a )?option\b", r"\bplease (?:bring|introduce|provide|include|enable)\b",
    r"\bplease make\b", r"\bplease give\b", r"\boption to\b", r"\badd karo\b", r"\bhona chahiye\b",
    r"\bdena chahiye\b", r"\bdaal do\b",
]


def _pattern(words: list[str]) -> re.Pattern:
    alts = sorted({w.strip().lower() for w in words if w.strip()}, key=len, reverse=True)
    return re.compile(r"(?<![\w])(?:" + "|".join(re.escape(a) for a in alts) + r")")


@lru_cache(maxsize=None)
def _compiled(kind: str) -> dict[str, re.Pattern]:
    src = JOURNEY if kind == "journey" else THIRD_PARTIES
    return {k: _pattern(v) for k, v in src.items()}


def tag(texts: pd.Series, kind: str = "journey") -> pd.DataFrame:
    """Boolean matrix: one column per journey step (or third party), one row per text."""
    t = texts.fillna("").str.lower()
    return pd.DataFrame({k: t.str.contains(p, regex=True) for k, p in _compiled(kind).items()}, index=texts.index)


_REQ = re.compile("|".join(REQUEST_PATTERNS))


def is_request(texts: pd.Series) -> pd.Series:
    return texts.fillna("").str.lower().str.contains(_REQ, regex=True)


_CAUSE = re.compile(r"(?:^|\b)(?:" + "|".join(CAUSE_MARKERS) + r")\b\s+([^.!?।]{6,90})")


def cause_spans(text: str) -> list[str]:
    """Text right after a cause marker: 'because the restaurant cancelled my order' → 'the restaurant cancelled…'"""
    return [m.group(1).strip() for m in _CAUSE.finditer(text or "")]


STOP = frozenset("""
a an the and or but if then so to of in on at for from by with without is are was were be been being am i me my we
our you your he she it its they them their this that these those there here what which who whom whose when where why
how all any some no not only very too just also can could would should will shall may might must do does did done
as like than more most less such same other others own via per into onto upon about over under up down out off
have has had having get got gets getting go goes went gone make made app apps application please plz pls even
still again ever never one two time times day days hai hain ho ka ki ke ko se me mein ye yeh wo woh bhi nahi nhi na
kya kar karo kiya hua hui tha thi the raha rahi rahe toh to aur ek par pe
""".split())


# Opinion words say how users feel, not what went wrong; they are left out of "what users describe"
SENTIMENT = frozenset("""
worst bad very poor terrible horrible pathetic useless disappointing disappointed disgusting rubbish waste
worse awful nonsense ridiculous frustrating frustrated annoying irritating fraud fake scam cheat cheating cheated
good great nice best excellent amazing awesome love like hate happy unhappy satisfied unsatisfied experience
extremely really totally completely absolutely highly seriously literally honestly actually simply
service services company customer customers user users people guys team bekar bakwas ghatiya bekaar faltu
don dont doesn didn isn wasn won use using used download downloaded recommend uninstall uninstalled install
installed star stars rating ratings give gave review reviews anyone everyone someone thing things way much many
""".split())


def frequent_terms(texts: pd.Series, top: int = 5, n_max: int = 3, extra_stop: set | None = None,
                   min_count: int = 3) -> list[dict]:
    """Most common phrases (document frequency), longer phrases preferred when they are almost as common."""
    from collections import Counter
    stop = _generic() | frozenset(extra_stop or ())
    c = Counter()
    for t in texts.fillna(""):
        c.update(set(ngrams(t, n_max, stop)))
    n = max(len(texts), 1)
    scored = [(w, k, k * (1 + 0.6 * (len(w.split()) - 1))) for w, k in c.items() if k >= min_count]
    scored.sort(key=lambda x: -x[2])
    out, seen = [], []
    for w, k, _ in scored:
        if any(w in s_ or s_ in w for s_ in seen):
            continue
        out.append({"term": w, "count": int(k), "rate": k / n})
        seen.append(w)
        if len(out) >= top:
            break
    return out


# Hinglish grammar words that the naming stop list keeps (they help titles read naturally) but that say nothing
# about a cause on their own.
HINGLISH_FILLER = frozenset("""
jo log logo logon kabhi jata jati jaata jaati jate gaya gayi gaye gye karta karti karte kiya kiye diya diye liya
liye wala wali wale hua hui hue raha rahe rahi ab abhi phir fir bas bohot bahut bhai yaar ji sir mam madam
ne ko se ka ki ke sabse sab kam zyada jyada bilkul ekdam
""".split())


def _generic() -> frozenset:
    from ..understand.titles import DEVANAGARI_FILLER, HINGLISH_STOP, VAGUE
    return frozenset(STOP | SENTIMENT | HINGLISH_STOP | DEVANAGARI_FILLER | VAGUE | HINGLISH_FILLER)


def ngrams(text: str, n_max: int = 3, stop: frozenset | set | None = None) -> list[str]:
    stop = stop if stop is not None else STOP
    toks = [w for w in re.findall(r"[\w\u0900-\u097F]+", (text or "").lower()) if len(w) > 1]
    out = []
    for n in range(1, n_max + 1):
        for i in range(len(toks) - n + 1):
            g = toks[i:i + n]
            if g[0] in stop or g[-1] in stop or any(w.isdigit() for w in g):
                continue
            out.append(" ".join(g))
    return out


def distinctive_terms(target: pd.Series, background: pd.Series, top: int = 12, n_max: int = 2,
                      min_count: int = 5, extra_stop: set | None = None, generic: bool = True) -> list[dict]:
    """Words that set the target texts apart from the background: log-odds ratio with an informative
    Dirichlet prior (Monroe, Colaresi & Quinn 2008, "Fightin' Words"). Returns z-scores, so rare chance words
    don't win the way they do with raw ratios."""
    from collections import Counter
    stop = (_generic() if generic else STOP) | frozenset(extra_stop or ())
    ct, cb = Counter(), Counter()
    for t in target.fillna(""):
        ct.update(set(ngrams(t, n_max, stop)))     # document frequency: one vote per review
    for t in background.fillna(""):
        cb.update(set(ngrams(t, n_max, stop)))
    if not ct:
        return []
    vocab = [w for w, c in ct.items() if c >= min_count]
    if not vocab:
        return []
    allw = set(ct) | set(cb)                       # the prior comes from the whole corpus, both sides
    a0 = sum(ct.get(w, 0) + cb.get(w, 0) for w in allw) or 1
    alpha_scale = 500.0 / a0                        # prior strength ~ 500 pseudo-counts in total
    nt, nb = sum(ct.values()), sum(cb.values())
    A = a0 * alpha_scale
    out = []
    for w in vocab:
        aw = (ct.get(w, 0) + cb.get(w, 0)) * alpha_scale
        yt, yb = ct[w], cb.get(w, 0)
        a = np.log((yt + aw) / (nt + A - yt - aw)) - np.log((yb + aw) / (nb + A - yb - aw))
        var = 1 / (yt + aw) + 1 / (yb + aw)
        out.append({"term": w, "z": float(a / np.sqrt(var)), "target": int(yt), "background": int(yb),
                    "target_rate": yt / max(len(target), 1), "background_rate": yb / max(len(background), 1)})
    out.sort(key=lambda r: -r["z"])
    # drop a unigram when a bigram containing it ranks above it (keeps "delivery partner", drops "partner")
    kept, seen = [], set()
    for r in out:
        if r["z"] < 2.5:
            break
        parts = r["term"].split()
        if len(parts) == 1 and any(r["term"] in s.split() for s in seen):
            continue
        kept.append(r)
        seen.add(r["term"])
        if len(kept) >= top:
            break
    return kept
