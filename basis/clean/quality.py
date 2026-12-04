"""Per-review quality flags.

A review is *kept for problem analysis* when it says something specific.
Flags never delete anything — every review stays in the database and still
counts for rating statistics; flags only decide what the issue-finder reads.

  low_info  "good", "worst app", "👍👍", "nice app very good" — sentiment only,
            no information about WHAT is good or bad.
  spam      links/referral codes/promotions, keyboard mash, one character
            repeated, texts that are mostly symbols.
  duplicate same author posting the same text again; or the same long text
            posted by many different accounts (copy-paste campaigns).
  mismatch  stars and words disagree ("excellent!!" with 1★, "worst, fraud" with 5★).
            Kept, but flagged so trend maths can treat stars with care.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Words that carry sentiment or filler but no information about *what* happened.
GENERIC_WORDS = frozenset("""
a an the this that it its is was are am be been very so too really much more most just also only even
app apps application aap good nice best great awesome super superb excellent amazing wonderful fantastic
fabulous brilliant perfect cool fine ok okay okk okey k gud gd nyc nic beautiful lovely love loved like liked
bad worst worse poor useless pathetic horrible terrible waste wastage rubbish trash bekar bakwas bakwaas
bekaar faltu ghatiya kharab bura mast badhiya bahut bahot bohot bhut accha acha achha achi acchi sahi
hai h he hain thank thanks thankyou thnx thx ty u you your i me my we our us very nice wow woww wonderful
experience service services overall product rating stars star one two three four five 1 2 3 4 5
not no yes plz pls please sir mam team developer developers keep it up guys sabse sab ka ki ke se ko
helpful useful easy simple fast quick smooth user friendly userfriendly interface for to of in on and or with
world life entire seen developed used made history ive i've its it's dont don't don doesn didn isn wasn
can cant won haven have has had describe words created existing planet earth human store play rating zero
negative give given worse worst rubbish ridiculous horrible horrid terrible awful useless poor bad
third 3rd class ever never fake fraud cheat scam rubbish nonsense hopeless disappointed disappointing
experience totally completely absolutely extremely highly hate pathetic waste time money
""".split()) | frozenset("""
बहुत अच्छा अच्छी अच्छे बढ़िया बेकार बकवास ऐप एप एप्प है हैं सबसे खराब घटिया सुपर नाइस गुड बेस्ट धन्यवाद यह ये
का की के में और भी मैं मुझे बहोत बोहोत शानदार बेहतरीन उपयोगी आसान
""".split())

NEGATIVE_STRONG = frozenset("""worst useless pathetic horrible terrible fraud scam cheat cheater cheating waste rubbish
bekar bakwas bakwaas faltu ghatiya chor loot disgusting""".split())
POSITIVE_STRONG = frozenset("""excellent awesome amazing superb fantastic wonderful perfect best love loved brilliant
outstanding mast badhiya""".split())
NEGATION = frozenset("not no never dont don't didnt nahi nhi na cant cannot isnt wasnt".split())

_PROMO = re.compile(r"(?i)(\[link\]|referral|refer code|promo code|use (my )?code|coupon code|earn (money|rs|₹|\d)|"
                    r"join (my|our) (telegram|whatsapp)|t\.me/|telegram channel|whatsapp (me|group)\b|subscribe (my|to my)\b|"
                    r"instagram\.com|youtube\.com|bit\.ly|download (this|the) app from|sign ?up bonus)")
_KEYBOARD_MASH = re.compile(r"(?i)\b(asdf|qwer|zxcv|hjkl|sdfg|dfgh|fghj|ghjk|jkl;|wxyz)\w*")


@dataclass
class Flags:
    is_low_info: bool
    is_spam: bool
    spam_reason: str | None
    rating_text_mismatch: bool


_VOWELS = set("aeiouy")


def _looks_like_gibberish(tokens: list[str]) -> bool:
    """'j ze ccx DD cs e JJ v xxx ee mon se' — many tiny or vowel-less Latin fragments.
    Known short Hinglish words (ho, ka, se, ye, h) are NOT counted, so real Hinglish passes."""
    from .language import HINGLISH_WORDS
    latin = [t for t in tokens if t.isascii() and t.isalpha()]
    if len(latin) < 5:
        return False
    odd = [t for t in latin if t not in HINGLISH_WORDS and t not in GENERIC_WORDS
           and (len(t) <= 2 or not (set(t) & _VOWELS) or len(set(t)) == 1)]
    return len(odd) / len(latin) >= 0.5


def _content_tokens(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t not in GENERIC_WORDS and not t.isdigit() and len(t) >= 3]


def assess(clean: str, norm: str, tokens: list[str], rating: int, emoji_count: int) -> Flags:
    letters = sum(ch.isalpha() for ch in clean)
    # --- spam
    spam_reason = None
    if _PROMO.search(clean):
        spam_reason = "promotion/link"
    elif len(clean) >= 8 and letters / max(len(clean), 1) < 0.3 and emoji_count < 3:
        spam_reason = "mostly symbols"
    elif _KEYBOARD_MASH.search(norm) and len(_content_tokens(tokens)) <= 2:
        spam_reason = "keyboard mash"
    elif _looks_like_gibberish(tokens):
        spam_reason = "gibberish"
    elif len(clean) >= 12:
        from .text import _EMOJI      # repeated emoji = emotion, not spam (handled by low-info instead)
        stripped = _EMOJI.sub("", clean).replace(" ", "")
        if stripped and max(stripped.count(c) for c in set(stripped)) / len(stripped) > 0.6:
            spam_reason = "repeated character"

    # --- low information
    content = _content_tokens(tokens)
    is_low_info = len(content) == 0 or (len(tokens) <= 3 and len(content) <= 1 and len(norm) < 18)

    # --- stars vs words
    token_set = set(tokens)
    negated = bool(token_set & NEGATION)
    neg = bool(token_set & NEGATIVE_STRONG)
    pos = bool(token_set & POSITIVE_STRONG) and not negated
    mismatch = (rating >= 4 and neg and not pos) or (rating == 1 and pos and not neg and len(tokens) <= 12)

    return Flags(is_low_info, spam_reason is not None, spam_reason, mismatch)
