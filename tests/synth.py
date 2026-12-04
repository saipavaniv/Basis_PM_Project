"""Synthetic app with KNOWN history, shared by the Phase 4–7 tests.

26 weeks of reviews for app "s":
  * otp        steady ~30% of complaints
  * buffering  slowly declining
  * refund     ~12% until version 2.0 ships (week 18), then ~50%  ← planted regression + change point
  * positive 5★ reviews (not complaints)
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from basis import config, db

PHRASES = {
    "otp": ["otp not received while login", "login otp never comes", "otp sms not coming cannot sign in",
            "not getting otp for login since morning", "otp delayed login fails every time"],
    "refund": ["refund not credited after cancellation", "money deducted refund still pending",
               "cancelled order but refund not received", "refund taking more than 10 days", "where is my refund amount"],
    "buffering": ["video keeps buffering on wifi", "streaming stuck buffering every minute",
                  "playback buffering even on fast internet", "movie buffering and lagging", "constant buffering while watching"],
}
POSITIVE = ["great app love it", "very good experience", "excellent service thanks", "works perfectly fine"]
START = datetime(2026, 3, 2, tzinfo=timezone.utc)      # a Monday
START_TS = __import__("pandas").Timestamp(START)
WEEKS = 26
RELEASE_WEEK = 18


def mix(week: int) -> dict[str, float]:
    refund = 0.12 if week < RELEASE_WEEK else 0.50
    buffering = max(0.10, 0.45 - 0.012 * week)
    otp = 1.0 - refund - buffering
    return {"otp": otp, "refund": refund, "buffering": buffering}


def seed(tmp_path, app_key: str = "s", complaints_per_day: int = 12, seed_: int = 0, weeks: int = WEEKS,
         holdout: bool = False, fresh: bool = True):
    if fresh:
        config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "reports"))
        db._engines.clear()
    rng = random.Random(seed_)
    now = START + timedelta(weeks=weeks)
    reviews, cleaned, truth = [], [], {}
    i = 0
    for day in range(weeks * 7):
        week = day // 7
        version = "1.9.0" if week < RELEASE_WEEK else "2.0.1"
        if week < 8:
            version = "1.8.2"
        for _ in range(complaints_per_day):
            m = mix(week)
            topic = rng.choices(list(m), weights=list(m.values()))[0]
            text = rng.choice(PHRASES[topic]) + rng.choice(["", " please fix", " very annoying", " since update",
                                                             " third time today", " worst"])
            rid = f"play:{app_key}{i}"
            truth[rid] = topic
            created = START + timedelta(days=day, hours=rng.randint(0, 23))
            reviews.append({"review_id": rid, "app_key": app_key, "store": "play", "rating": rng.choice([1, 1, 2, 3]),
                            "text": text, "created_at": created, "fetched_at": now, "app_version": version,
                            "thumbs_up": rng.randint(0, 3)})
            cleaned.append({"review_id": rid, "app_key": app_key, "text_clean": text, "text_norm": text, "lang": "en",
                            "keep": True, "is_low_info": False, "is_spam": False, "is_duplicate": False})
            i += 1
        for _ in range(complaints_per_day):
            text = rng.choice(POSITIVE)
            rid = f"play:{app_key}{i}"
            created = START + timedelta(days=day, hours=rng.randint(0, 23))
            reviews.append({"review_id": rid, "app_key": app_key, "store": "play", "rating": 5, "text": text,
                            "created_at": created, "fetched_at": now, "app_version": version, "thumbs_up": 0})
            cleaned.append({"review_id": rid, "app_key": app_key, "text_clean": text, "text_norm": text, "lang": "en",
                            "keep": True, "is_low_info": True, "is_spam": False, "is_duplicate": False})
            i += 1
    with db.connect() as conn:
        db.upsert(conn, db.apps, [{"app_key": app_key, "name": f"Synth {app_key.upper()}", "country": "in",
                                   "lang": "en", "holdout": holdout, "category": "test"}], ["app_key"])
        db.upsert(conn, db.reviews, reviews, ["review_id"])
        db.upsert(conn, db.clean_reviews, cleaned, ["review_id"])
    return truth


def fake_llm(prompt: str, system: str) -> str:
    import json
    if "Return a JSON array of booleans" in prompt:
        items = [l for l in prompt.splitlines() if l[:3].strip().rstrip(".").isdigit()]
        return json.dumps([True] * len(items))
    if "same_root_cause" in prompt:
        return json.dumps({"same_root_cause": False, "shared_cause": "", "explanation": "different systems"})
    body = prompt.lower().split("reviews (")[-1][:800]
    if "otp" in body:
        title, cat = "OTP not arriving at login", "login/account"
    elif "refund" in body:
        title, cat = "Refund not received", "payments/refunds"
    else:
        title, cat = "Video buffering", "performance"
    return json.dumps({"title": title, "symptom": "s", "problem": "p", "user_need": "n", "category": cat,
                       "single_issue": True, "mixed_topics": []})
