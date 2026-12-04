"""Text normalisation and privacy masking.

Two versions of every review are kept:
  * text_clean — what people read in reports and the UI: whitespace tidied,
                 personal data masked, emojis kept (they carry sentiment).
  * text_norm  — what the machine compares: lowercase, no emojis/punctuation,
                 stretched words squeezed ("plsss" → "pls", "sooo" → "soo").
"""
from __future__ import annotations

import re
import unicodedata

# ------------------------------------------------------------------ privacy masks
# Order matters: the most specific patterns run first.
_PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("[link]", re.compile(r"(?i)\b(?:https?://|www\.)\S+")),
    ("[email]", re.compile(r"(?i)\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    # UPI ids: name@okaxis, 98xxxx@ybl, x@paytm ...
    ("[upi_id]", re.compile(r"(?i)\b[\w.\-]{2,}@(?:ok\w+|ybl|ibl|axl|paytm|upi|apl|yapl|ptyes|ptaxis|pthdfc|ptsbi|"
                            r"axisbank|icici|hdfcbank|sbi|kotak|airtel|jio|fam|slc|waaxis|wasbi|wahdfcbank|"
                            r"waicici|freecharge|mbk|ikwik|abfspay|superyes|naviaxis|pingpay)\b")),
    # card numbers (13–19 digits, optionally grouped)
    ("[card_number]", re.compile(r"\b(?:\d[ -]?){12,18}\d\b")),
    # Aadhaar-style 12 digits grouped 4-4-4
    ("[id_number]", re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}\b")),
    # Indian / international phone numbers
    ("[phone]", re.compile(r"(?<!\w)(?:\+?91[\s-]?|0)?(?:[6-9]\d{2}[\s-]?\d{3}[\s-]?\d{4}|[6-9]\d{4}[\s-]?\d{5})(?!\w)")),
    # any other long digit run (account numbers, PAN-like ids, order ids are usually ≥ 9 digits)
    ("[number]", re.compile(r"\b\d{9,}\b")),
    # PAN card format
    ("[id_number]", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
]

_CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f​-‏  ⁠﻿]")
_WS = re.compile(r"\s+")
_ELONGATED = re.compile(r"(\w)\1{2,}")          # "sooooo" → "soo"
_REPEAT_PUNCT = re.compile(r"([!?.,])\1{2,}")   # "!!!!!" → "!!"

# Emoji / pictographs (broad but safe ranges)
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF←-⇿⌀-⏿️‍]"
)


def mask_pii(text: str) -> tuple[str, bool]:
    masked = False
    for token, pattern in _PII_PATTERNS:
        new = pattern.sub(token, text)
        if new != text:
            masked = True
            text = new
    return text, masked


def count_emoji(text: str) -> int:
    return len(_EMOJI.findall(text))


def clean_text(raw: str | None) -> tuple[str, bool]:
    """Readable cleaned text + whether any personal data was masked."""
    if not raw:
        return "", False
    t = unicodedata.normalize("NFKC", str(raw))
    t = _CONTROL.sub(" ", t)
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = _REPEAT_PUNCT.sub(r"\1\1", t)
    t = _WS.sub(" ", t).strip()
    return mask_pii(t)


def normalise_for_matching(clean: str) -> str:
    t = clean.lower()
    t = _EMOJI.sub(" ", t)
    t = re.sub(r"\[(link|email|upi_id|card_number|id_number|phone|number)\]", r" \1 ", t)
    t = _ELONGATED.sub(r"\1\1", t)
    # Keep letters/digits of every script AND combining marks: Indian vowel signs (e.g. Devanagari "े", Tamil "ை")
    # are Unicode category M*, which regex \w does not match — dropping them would shred every Hindi/Tamil word.
    t = "".join(ch if (ch.isalnum() or ch.isspace() or unicodedata.category(ch)[0] == "M") else " " for ch in t)
    return _WS.sub(" ", t).strip()


def tokens(norm: str) -> list[str]:
    return norm.split()
