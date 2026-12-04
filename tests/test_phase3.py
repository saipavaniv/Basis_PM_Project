"""Phase 3 end-to-end test on synthetic complaints with KNOWN topics (no network, no model download).

Three planted problems must come back as separate issues with high purity.
"""
import json
import random
from datetime import datetime, timedelta, timezone

import numpy as np

from basis import config, db, llm
from basis.understand import cluster as clu
from basis.understand.embed import TfidfEmbedder

TOPICS = {
    "otp": ["otp not received while login", "login otp never comes", "otp sms not coming cannot sign in",
            "not getting otp for login since morning", "otp delayed login fails every time"],
    "refund": ["refund not credited after cancellation", "money deducted refund still pending",
               "cancelled order but refund not received", "refund taking more than 10 days", "where is my refund amount"],
    "buffering": ["video keeps buffering on wifi", "streaming stuck buffering every minute",
                  "playback buffering even on fast internet", "movie buffering and lagging", "constant buffering while watching"],
}


def _fake_llm(prompt: str, system: str) -> str:
    if "Return a JSON array of booleans" in prompt:
        items = [l for l in prompt.splitlines() if l[:3].strip().rstrip(".").isdigit()]
        return json.dumps([True] * len(items))
    if "same_root_cause" in prompt:
        return json.dumps({"same_root_cause": False, "shared_cause": "", "explanation": "different systems"})
    body = prompt.lower().split("reviews (")[-1][:800]
    title = "OTP not arriving at login" if "otp" in body else ("Refund not received" if "refund" in body else "Video buffering")
    return json.dumps({"title": title, "symptom": "s", "problem": "p", "user_need": "n", "category": "other",
                       "single_issue": True, "mixed_topics": []})


def _seed_db(tmp_path):
    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "r"))
    db._engines.clear()
    rng = random.Random(0)
    now = datetime.now(timezone.utc)
    reviews, cleaned, truth = [], [], {}
    i = 0
    for topic, phrases in TOPICS.items():
        for k in range(120):
            base = rng.choice(phrases)
            extra = rng.choice(["", " please fix", " very annoying", " since update", " third time today", " worst"])
            text = base + extra
            rid = f"play:{i}"
            truth[rid] = topic
            created = now - timedelta(days=rng.randint(0, 120))
            reviews.append({"review_id": rid, "app_key": "t", "store": "play", "rating": rng.choice([1, 1, 2, 3]),
                            "text": text, "created_at": created, "fetched_at": now, "app_version": rng.choice(["1.0", "1.1"]),
                            "thumbs_up": 0})
            cleaned.append({"review_id": rid, "app_key": "t", "text_clean": text, "text_norm": text, "lang": "en",
                            "keep": True, "is_low_info": False, "is_spam": False, "is_duplicate": False})
            i += 1
    with db.connect() as conn:
        conn.execute(db.apps.insert().values(app_key="t", name="TestApp", country="in", lang="en", holdout=False))
        db.upsert(conn, db.reviews, reviews, ["review_id"])
        db.upsert(conn, db.clean_reviews, cleaned, ["review_id"])
    return truth


def test_understand_recovers_planted_topics(tmp_path):
    from basis.understand.pipeline import understand
    truth = _seed_db(tmp_path)
    llm.register_callable(_fake_llm, "fake")
    try:
        out = understand("t", llm="auto", embedder=TfidfEmbedder(dims=64), min_cluster_size=20, check_stability=True)
    finally:
        llm._registered = None
    m = out["metrics"]
    assert m["complaints"] == 360
    assert m["coverage"] >= 0.8
    # every planted topic should dominate exactly one big issue
    with db.connect() as conn:
        rows = conn.execute(db.issue_assignments.select().where(db.issue_assignments.c.run_id == out["run_id"])).fetchall()
    by_issue: dict[int, list[str]] = {}
    for r in rows:
        if r.issue_id >= 0:
            by_issue.setdefault(r.issue_id, []).append(truth[r.review_id])
    purities = {i: max(v.count(t) for t in TOPICS) / len(v) for i, v in by_issue.items()}
    # TF-IDF (character n-grams) may split one topic by phrasing, but must never MIX topics
    assert min(purities.values()) > 0.9
    found = {max(TOPICS, key=v.count) for v in by_issue.values()}
    assert found == set(TOPICS)
    # the (fake) LLM names follow the content of each issue
    titles = {v["title"] for v in out["issues"].values()}
    assert {"OTP not arriving at login", "Refund not received", "Video buffering"} <= titles
    assert m["mean_purity"] == 1.0          # fake judge says all match
    assert (tmp_path / "outputs" / "t" / "issues_latest.json").exists()


def test_merge_rule_joins_identical_clusters():
    rng = np.random.default_rng(0)
    a = rng.normal(size=(50, 16)) + 5
    b = rng.normal(size=(50, 16)) - 5
    v = np.vstack([a, b])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    labels = np.array([0] * 25 + [1] * 25 + [2] * 50)      # cluster 0 and 1 are the same blob
    cents = clu._centroids(v, labels)
    new, merged = clu._merge(v, labels, cents)
    assert merged == 1 and len(set(new.tolist())) == 2


def test_clustering_is_reproducible_with_duplicates():
    """Same data + same seed must give the same issues (Phase 6 compares experiments on this)."""
    rng = np.random.default_rng(1)
    base = np.vstack([rng.normal(size=(30, 24)) + c for c in (0, 3, 6)])
    v = np.repeat(base, 4, axis=0)            # every vector duplicated 4x, like copy-pasted reviews
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    runs = [clu.cluster(v, seed=7, min_cluster_size=15).labels for _ in range(3)]
    assert all((runs[0] == r).all() for r in runs[1:])
    lows = [clu.reduce(v, 7) for _ in range(3)]
    assert all(np.allclose(lows[0], x) for x in lows[1:])


def test_anisotropic_embeddings_do_not_collapse():
    """Regression for the real-data failure: when every review shares a big common direction
    (all are 'app reviews'), issues must still separate instead of collapsing into one."""
    rng = np.random.default_rng(3)
    dim, topics, per = 64, 6, 150
    common = rng.normal(size=dim) * 4.0                  # the shared "this is an app review" direction
    centers = rng.normal(size=(topics, dim))
    v = np.vstack([common + centers[t] + rng.normal(scale=0.6, size=(per, dim)) for t in range(topics)])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    truth = np.repeat(np.arange(topics), per)
    res = clu.cluster(clu.center(v), seed=1)
    found = set(res.labels.tolist()) - {-1}
    assert len(found) >= topics - 1
    share = max((res.labels == c).mean() for c in found)
    assert share <= 0.3
    # issues are pure
    for c in found:
        members = truth[res.labels == c]
        assert np.bincount(members).max() / len(members) > 0.85


def test_oversized_issue_is_split():
    rng = np.random.default_rng(5)
    a = rng.normal(size=(400, 32)) + np.r_[6, np.zeros(31)]
    b = rng.normal(size=(400, 32)) + np.r_[0, 6, np.zeros(30)]
    c = rng.normal(size=(100, 32)) + np.r_[0, 0, 9, np.zeros(29)]
    v = np.vstack([a, b, c])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    labels = np.array([0] * 800 + [1] * 100)              # a+b wrongly glued into one issue (89%)
    new, rounds = clu._split_oversized(v, labels, seed=1, mcs=20, ms=7)
    assert rounds >= 1 and len(set(new.tolist()) - {-1}) >= 3


def test_language_centering_groups_by_topic_not_language():
    rng = np.random.default_rng(9)
    dim = 48
    lang_dir = rng.normal(size=dim) * 3        # strong "this is Hinglish" direction
    topics = rng.normal(size=(2, dim)) * 1.5
    rows, langs, truth = [], [], []
    for t in range(2):
        for lang in ("en", "hinglish"):
            shift = lang_dir if lang == "hinglish" else 0
            rows.append(topics[t] + shift + rng.normal(scale=0.5, size=(120, dim)))
            langs += [lang] * 120
            truth += [t] * 120
    v = np.vstack(rows)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    res = clu.cluster(clu.center_by_language(v, langs), seed=2)
    truth, langs = np.array(truth), np.array(langs)
    mixed = np.zeros(len(langs), dtype=bool)
    for c in set(res.labels.tolist()) - {-1}:
        m = res.labels == c
        assert np.bincount(truth[m]).max() / m.sum() > 0.85            # one topic per issue
        if 0.2 < (langs[m] == "hinglish").mean() < 0.8:
            mixed |= m
    assert mixed[langs == "hinglish"].mean() > 0.8                    # Hinglish sits WITH English
    # without language centring the same data splits by language instead
    base = clu.cluster(clu.center(v), seed=2)
    hing_with_en = 0
    for c in set(base.labels.tolist()) - {-1}:
        m = base.labels == c
        if 0.2 < (langs[m] == "hinglish").mean() < 0.8:
            hing_with_en += (m & (langs == "hinglish")).sum()
    assert hing_with_en / (langs == "hinglish").sum() < 0.5


def test_keywords_keep_hindi_words_whole():
    from basis.understand.label import keywords_per_cluster
    texts = ["अपडेट के बाद नहीं खुलता"] * 5 + ["refund not received"] * 5
    kw = keywords_per_cluster(texts, np.array([0] * 5 + [1] * 5))
    assert any("अपडेट" in w for w in kw[0]) and not any("अपड" in w.split() for w in kw[0])
    assert not any("refund" in w for w in kw[0])          # no words borrowed from other issues
