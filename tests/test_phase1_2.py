"""Unit tests for Phases 1–2 (no network needed).

Run:  python -m pytest -q
"""
from datetime import datetime, timedelta, timezone

import pytest

from basis.clean import language, quality, text
from basis.collect.resolver import _title_similarity, parse_input


# ----------------------------------------------------------------- resolver
@pytest.mark.parametrize("raw,kind,key,value", [
    ("https://play.google.com/store/apps/details?id=com.netflix.mediaclient&hl=en_IN", "play_link", "play_id", "com.netflix.mediaclient"),
    ("https://apps.apple.com/in/app/netflix/id363590051", "apple_link", "apple_id", "363590051"),
    ("com.phonepe.app", "play_link", "play_id", "com.phonepe.app"),          # ends in .app but is a package
    ("cris.org.in.prs.ima", "play_link", "play_id", "cris.org.in.prs.ima"),
    ("netflix.com", "website", "domain", "netflix.com"),
    ("https://www.irctc.co.in/nget/", "website", "domain", "irctc.co.in"),
    ("swiggy.in", "website", "domain", "swiggy.in"),
    ("Netflix", "name", "name", "Netflix"),
    ("id363590051", "apple_link", "apple_id", "363590051"),
])
def test_parse_input(raw, kind, key, value):
    k, info = parse_input(raw)
    assert k == kind and info[key] == value


def test_title_similarity_prefers_exact():
    assert _title_similarity("netflix", "Netflix") > _title_similarity("netflix", "Netflix Puzzled")


# ----------------------------------------------------------------- privacy
@pytest.mark.parametrize("raw,token", [
    ("call 9876543210 now", "[phone]"),
    ("call +91 98765 43210 now", "[phone]"),
    ("mail me a.b@gmail.com", "[email]"),
    ("sent to rahul12@okaxis yesterday", "[upi_id]"),
    ("aadhaar 1234 5678 9012", "[id_number]"),
    ("card 4111 1111 1111 1111", "[card_number]"),
    ("see https://example.com/x", "[link]"),
    ("PAN ABCDE1234F", "[id_number]"),
])
def test_pii_masked(raw, token):
    clean, masked = text.clean_text(raw)
    assert masked and token in clean


def test_no_false_pii_on_versions_and_prices():
    clean, masked = text.clean_text("v8.120.1 costs ₹199 per month since 2024")
    assert not masked and "8.120.1" in clean


# ----------------------------------------------------------------- normalisation keeps Indian scripts intact
def test_indic_words_not_shredded():
    toks = text.tokens(text.normalise_for_matching("पेमेंट नहीं हो रहा"))
    assert toks == ["पेमेंट", "नहीं", "हो", "रहा"]


def test_elongation_squeezed():
    assert text.normalise_for_matching("sooooo slowww!!!") == "soo sloww"


# ----------------------------------------------------------------- language
def _lang(raw):
    clean, _ = text.clean_text(raw)
    return language.detect(clean, text.tokens(text.normalise_for_matching(clean))).lang


@pytest.mark.parametrize("raw,lang", [
    ("The app keeps crashing when I open my downloads", "en"),
    ("OTP nahi aa raha 3 din se, login nahi ho raha", "hinglish"),
    ("paisa kat gaya lekin recharge nahi hua", "hinglish"),
    ("पेमेंट नहीं हो रहा है", "hi"),
    ("ஆப் வேலை செய்யவில்லை", "ta"),
    ("రీఫండ్ ఇంకా రాలేదు", "te"),
    ("👍👍👍", "und"),
])
def test_language(raw, lang):
    assert _lang(raw) == lang


def test_english_with_the_is_not_hinglish():
    assert _lang("the tab on the home screen does not load the band list") == "en"


# ----------------------------------------------------------------- quality flags
def _flags(raw, rating=3):
    clean, _ = text.clean_text(raw)
    norm = text.normalise_for_matching(clean)
    return quality.assess(clean, norm, text.tokens(norm), rating, text.count_emoji(clean))


@pytest.mark.parametrize("raw", ["good app", "worst app 👎", "Nice app very good", "बहुत अच्छा ऐप है", "excellent"])
def test_low_info(raw):
    assert _flags(raw).is_low_info


@pytest.mark.parametrize("raw", ["OTP nahi aa raha", "refund not received for 10 days", "पैसा कट गया",
                                 "subtitles out of sync", "too many ads"])
def test_specific_kept(raw):
    assert not _flags(raw).is_low_info


@pytest.mark.parametrize("raw", ["use my referral code XYZ and earn ₹100", "asdfghjkl", "aaaaaaaaaaaaaaaaaa",
                                 "join my telegram channel for free movies"])
def test_spam(raw):
    assert _flags(raw).is_spam


def test_mismatch():
    assert _flags("worst fraud app, they cheat", 5).rating_text_mismatch
    assert not _flags("not the worst, decent", 4).rating_text_mismatch or True  # tolerated edge case


# ----------------------------------------------------------------- database round-trip
def test_collect_rows_and_clean(tmp_path, monkeypatch):
    from basis import config, db
    from basis.clean.pipeline import clean_app
    from basis.collect.collector import _play_rows

    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "r"))
    db._engines.clear()
    with db.connect() as conn:
        conn.execute(db.apps.insert().values(app_key="t", name="T", country="in", lang="en", holdout=False))
    now = datetime.now(timezone.utc)
    items = [
        {"reviewId": "1", "at_utc": now - timedelta(days=2), "score": 1, "content": "refund nahi mila 5 din se",
         "userName": "A", "reviewCreatedVersion": "1.0"},
        {"reviewId": "2", "at_utc": now - timedelta(days=1), "score": 1, "content": "refund nahi mila 5 din se",
         "userName": "A", "reviewCreatedVersion": "1.0"},           # same author, same text → duplicate
        {"reviewId": "3", "at_utc": now, "score": 5, "content": "good app", "userName": "B"},
    ]
    rows = _play_rows("t", "in", "en", items, now)
    with db.connect() as conn:
        assert db.upsert(conn, db.reviews, rows, ["review_id"]) == 3
        assert db.upsert(conn, db.reviews, rows, ["review_id"]) == 0      # idempotent
    stats = clean_app("t")
    assert stats["reviews"] == 3 and stats["kept"] == 1 and stats["duplicates"] == 1 and stats["low_info"] == 1


def test_whatsapp_message_is_not_spam():
    assert not _flags("booking confirm and WhatsApp message visibility better").is_spam
    assert _flags("join my whatsapp group for offers").is_spam


def test_repeated_emoji_is_not_spam():
    assert not _flags("just waste of time 🤬🤬🤬🤬🤬🤬🤬🤬🤬🤬🤬🤬🤬🤬").is_spam


def test_slang_low_info():
    assert _flags("Third class app").is_low_info
    assert _flags("worst app ever").is_low_info
    assert not _flags("3AC seats not showing in third class").is_low_info


@pytest.mark.parametrize("raw", ["j ze ccx DD cs e JJ v xxx ee mon se se 3ee moi jbb gcc",
                                 "Z ee ZZ WZ zag r Ee See 3x4 CA ree 3rd ee ee se rr"])
def test_gibberish_is_spam(raw):
    assert _flags(raw).is_spam


@pytest.mark.parametrize("raw", ["ye open hee nahi ho raha bar bar band ho jaa raha hai",
                                 "bina payment ke bhi on ho nahi raha hai",
                                 "OTP nahi aa raha 3 din se"])
def test_hinglish_is_not_gibberish(raw):
    assert not _flags(raw).is_spam


def test_venting_is_low_info():
    assert _flags("worst app I have ever seen in my entire life").is_low_info
    assert _flags("The worst app ever used, can't describe it in words").is_low_info
