"""Readable keyword titles when no LLM names the problems.

c-TF-IDF keywords are good evidence but poor titles: Hinglish fillers ("nhi", "bhi"), the app's own
name, and words every problem shares ("order", "customer") crowd out what makes a problem different.
`tidy_titles` rebuilds keyword titles from the words that are specific to each problem and makes
every title unique. LLM-written titles and names people gave are never touched.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

# Romanised Hindi / Hinglish function words and fillers (not problem content)
HINGLISH_STOP = frozenset("""
nhi nahi nahin nai na nhin bhi bi kiya kia kya kyu kyun kyon kab kaise kese kaisa kaha kahan jab tab ab abhi
hai hain he h ho hota hoti hote hua hui hue tha thi the raha rahi rahe rha rhi rhe kar karo karna karne karte
krte krna kro kr diya diye di dete deta deti de do dena lena liya liye le lo mil mila mile milta milti
ye yeh wo woh vo is us iss uss isme usme isko usko inka unka mera meri mere tera teri tere apna apni apne
humko hume hum mujhe muje mujhko tum tumhara aap aapka aapki koi kuch kuchh sab sabhi bahut bhut bohot
aur or ya par pe se ko ka ki ke me mai mein main tak wala wali wale hi to toh ek do teen bar baar
ji bhai yaar yr bro sir madam mam please plz pls hii hello hi thnk thnks tnx
""".split())

# English words that never name a problem on their own
VAGUE = frozenset("""
issue issues problem problems proper properly first always never every far less many much need needs improve
improvement taking takes take took give given getting since ever time times day days really actually
then than because when after before while again still only even just there their they them what which who
""".split())

# English words that reviewers type in Devanagari (transliterated), which carry no problem meaning
DEVANAGARI_FILLER = frozenset("""
एंड वेरी थिस इज़ इस है हैं नहीं नही भी का की के को से में मे और या तो ही था थी थे हो रहा रही रहे
कर करो करना दिया दे दो लिया एक यह ये वो वह मैं मेरा मेरी हम आप आपका ऐप एप्प एप गुड बैड बहुत आई यू माय
""".split())

_SPLIT = re.compile(r"[^\w]+", re.UNICODE)


def app_words(*names: str | None) -> set[str]:
    """'Zomato: Food Delivery & Dining' + 'zomato_food_delivery_dining' → {'zomato', 'food', 'delivery', 'dining'}"""
    out: set[str] = set()
    for n in names:
        for w in _SPLIT.split((n or "").lower().replace("_", " ")):
            if len(w) > 2:
                out.add(w)
    return out


def _near_app_name(word: str, extra: set[str]) -> bool:
    """'zomoto' / 'zomatoo' are the app's name, misspelt."""
    if len(word) < 5:
        return False
    from difflib import SequenceMatcher
    return any(len(a) >= 5 and SequenceMatcher(None, word, a).ratio() >= 0.8 for a in extra)


def _is_filler(term: str, extra: set[str]) -> bool:
    parts = term.split()
    return all(p in HINGLISH_STOP or p in DEVANAGARI_FILLER or p in VAGUE or p in extra or len(p) <= 1
               or p.isdigit() or _near_app_name(p, extra) for p in parts)


def is_keyword_title(issue: dict[str, Any]) -> bool:
    src = issue.get("label_source")
    if src and src != "keywords":
        return False
    t = issue.get("title") or ""
    if t.startswith("General dissatisfaction"):
        return False
    kws = issue.get("keywords") or []
    return bool(kws) and (" · " in t or t == "unlabelled issue" or t == " · ".join(kws[:3]))


def tidy_titles(issues: dict[Any, dict[str, Any]], app_name_words: set[str] | None = None,
                n_words: int = 3) -> dict[Any, str]:
    """{issue_id: new title} for keyword-titled issues (others are left out of the result)."""
    extra = set(app_name_words or set())
    kw_issues = {k: v for k, v in issues.items() if is_keyword_title(v)}
    if not kw_issues:
        return {}
    cleaned = {k: [w for w in (v.get("keywords") or []) if not _is_filler(w, extra)] for k, v in kw_issues.items()}
    # words in the keyword lists of more than 40% of the problems describe the app, not one problem
    spread = Counter(w for ws in cleaned.values() for w in set(ws))
    common = {w for w, c in spread.items() if len(cleaned) >= 5 and c / len(cleaned) > 0.4}
    titles: dict[Any, list[str]] = {}
    for k, ws in cleaned.items():
        specific = [w for w in ws if w not in common]
        pick = (specific + [w for w in ws if w in common])[:n_words] if len(specific) < 2 else specific[:n_words]
        titles[k] = pick or (kw_issues[k].get("keywords") or ["unlabelled issue"])[:n_words]
    # make every title unique: add the next keyword that the clashing problems don't share
    for _ in range(3):
        groups: dict[str, list[Any]] = {}
        for k, ws in titles.items():
            groups.setdefault(" · ".join(ws), []).append(k)
        clashes = [ks for ks in groups.values() if len(ks) > 1]
        if not clashes:
            break
        for ks in clashes:
            for k in ks:
                others = {w for o in ks if o != k for w in cleaned[o]}
                extra_w = next((w for w in cleaned[k] if w not in titles[k] and w not in others), None) \
                    or next((w for w in cleaned[k] if w not in titles[k]), None)
                if extra_w:
                    titles[k] = titles[k] + [extra_w]
    out, seen = {}, Counter()
    for k, ws in titles.items():
        t = " · ".join(ws)
        raw = kw_issues[k].get("keywords") or []
        if len(ws) < 2 and sum(w in HINGLISH_STOP for w in raw) >= 3:
            t += " (Hinglish reviews)"
        seen[t] += 1
        out[k] = t if seen[t] == 1 else f"{t} ({seen[t]})"
    return out
