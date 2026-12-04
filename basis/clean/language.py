"""Language + script detection tuned for Indian app reviews.

Indian reviews mix three things a generic detector gets wrong:
  1. Native scripts (Devanagari, Tamil, Telugu, ...) — the script itself tells
     us the language family, so we read Unicode blocks first.
  2. Hinglish — Hindi written in English letters ("payment nahi ho raha").
     Generic detectors call this English or Indonesian. We detect it with a
     lexicon of unambiguous romanised-Hindi words.
  3. Very short texts ("good app") where no detector is reliable — these are
     marked with low confidence instead of being forced into a guess.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

# Unicode blocks → script name and the language it implies (None = ask the detector)
_SCRIPTS: list[tuple[int, int, str, str | None]] = [
    (0x0900, 0x097F, "devanagari", None),   # hi / mr / ne
    (0x0980, 0x09FF, "bengali", "bn"),
    (0x0A00, 0x0A7F, "gurmukhi", "pa"),
    (0x0A80, 0x0AFF, "gujarati", "gu"),
    (0x0B00, 0x0B7F, "oriya", "or"),
    (0x0B80, 0x0BFF, "tamil", "ta"),
    (0x0C00, 0x0C7F, "telugu", "te"),
    (0x0C80, 0x0CFF, "kannada", "kn"),
    (0x0D00, 0x0D7F, "malayalam", "ml"),
    (0x0600, 0x06FF, "arabic", "ur"),
    (0x0400, 0x04FF, "cyrillic", "ru"),
    (0x4E00, 0x9FFF, "han", "zh"),
    (0x3040, 0x30FF, "kana", "ja"),
    (0xAC00, 0xD7AF, "hangul", "ko"),
]

# Romanised Hindi words that are NOT also common English words.
# (Deliberately excludes ambiguous ones like "to", "me", "main", "hi", "par", "bar", "the".)
HINGLISH_WORDS = frozenset("""
hai hain h hn nahi nahin nhi nai nahe kya kyu kyun kyon kiya kiye kar karo karna karne karke karte karta karti kr krna
krte krke krta raha rahi rahe rha rhi rhe liye liya lia diya dia diye gaya gya gayi gyi gaye hua hui hue hota hoti hote
bahut bahot bohot bhut bohat bekar bakwas bakwaas accha acha achha achchha achi acchi paisa paise pese rupaye rupay
wapas vapas jab abhi kab kuch kuchh sab sabse ek mera meri mere tum aap apna apni apne wala wali wale yeh woh vo
isme usme iska uska iski uski isko usko phir fir toh bhi aur ko ka ki ke se mein mai hum humko hame hamara hamari
kaise kaisa kitna kitne koi kisi dena lena aata aati jata jati jaata jaati chahiye chaiye kaam kam bilkul jaldi der
baar din ghante mahina sahi galat dikkat pareshani samasya shikayat bekaar ghatiya faltu bura buri bure
batao bataye bolo bola boli bole samajh kat katt kata wapis ruka ruki ruke chalu
tha thi hoga hogi honge sakta sakti sakte payenge milta milti mila mili dekh dekho dekha jaise waise
""".split())

# Very common in Hinglish but also English-ish; only counted when two strong words are present.
_WEAK_HINGLISH = frozenset({"to", "me", "main", "par", "pe", "na", "ho", "hi", "bhai", "yaar", "ji", "sir"})


@dataclass
class LangResult:
    lang: str            # ISO-ish code: en, hi, ta, ... | hinglish | und
    script: str          # latin | devanagari | ... | mixed | none
    confidence: float


def detect_script(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    latin = 0
    for ch in text:
        cp = ord(ch)
        if ("a" <= ch.lower() <= "z"):
            latin += 1
            continue
        for lo, hi, name, _ in _SCRIPTS:
            if lo <= cp <= hi:
                counts[name] = counts.get(name, 0) + 1
                break
    if latin:
        counts["latin"] = latin
    if not counts:
        return "none", counts
    top = max(counts, key=counts.get)
    total = sum(counts.values())
    if counts[top] / total < 0.6 and len(counts) > 1:
        return "mixed:" + top, counts
    return top, counts


@lru_cache(maxsize=1)
def _detector():
    from lingua import Language, LanguageDetectorBuilder
    langs = [Language.ENGLISH, Language.HINDI, Language.MARATHI, Language.SPANISH, Language.PORTUGUESE,
             Language.FRENCH, Language.GERMAN, Language.INDONESIAN, Language.MALAY, Language.TAGALOG,
             Language.ITALIAN, Language.DUTCH, Language.TURKISH]
    return LanguageDetectorBuilder.from_languages(*langs).with_preloaded_language_models().build()


_LINGUA_CODES = {"ENGLISH": "en", "HINDI": "hi", "MARATHI": "mr", "SPANISH": "es", "PORTUGUESE": "pt", "FRENCH": "fr",
                 "GERMAN": "de", "INDONESIAN": "id", "MALAY": "ms", "TAGALOG": "tl", "ITALIAN": "it", "DUTCH": "nl",
                 "TURKISH": "tr"}


def hinglish_score(tokens: list[str]) -> tuple[int, float]:
    strong = sum(1 for t in tokens if t in HINGLISH_WORDS)
    weak = sum(1 for t in tokens if t in _WEAK_HINGLISH)
    effective = strong + (weak if strong >= 2 else 0)
    return strong, effective / max(len(tokens), 1)


def detect(clean_text: str, norm_tokens: list[str]) -> LangResult:
    script, _ = detect_script(clean_text)
    if script == "none":
        return LangResult("und", "none", 0.0)
    base = script.split(":")[-1]

    if base != "latin":
        implied = next((code for _, _, name, code in _SCRIPTS if name == base), None)
        if implied:
            return LangResult(implied, script, 0.95 if not script.startswith("mixed") else 0.7)
        # Devanagari: Hindi vs Marathi
        res = _detector().compute_language_confidence_values(clean_text)[0]
        code = _LINGUA_CODES.get(res.language.name, "hi")
        code = code if code in ("hi", "mr") else "hi"
        return LangResult(code, script, round(float(res.value), 3))

    # Latin script: Hinglish first
    strong, ratio = hinglish_score(norm_tokens)
    if strong >= 2 and ratio >= 0.2 or strong >= 1 and ratio >= 0.34 and len(norm_tokens) <= 6:
        return LangResult("hinglish", script, round(min(1.0, 0.5 + ratio), 3))
    if len(norm_tokens) < 3:
        # Too short to judge reliably; English is by far the most common short review in Indian stores.
        return LangResult("en", script, 0.4)
    res = _detector().compute_language_confidence_values(clean_text)[0]
    code = _LINGUA_CODES.get(res.language.name, "und")
    conf = float(res.value)
    # Lingua often calls broken English "Indonesian/Malay/Tagalog"; trust that only when confident.
    if code in ("id", "ms", "tl") and conf < 0.8:
        code, conf = "en", 0.5
    if code in ("hi", "mr"):          # Hindi words in Latin letters that our lexicon missed
        code = "hinglish"
    # In Indian stores, a low-confidence European guess is almost always short or broken English
    # (real reports showed ~1.5% of English reviews mislabelled nl/de/fr/it at confidence ≈ 0.3).
    if code not in ("en", "hinglish") and conf < 0.6:
        code, conf = "en", 0.5
    return LangResult(code, script, round(conf, 3))
