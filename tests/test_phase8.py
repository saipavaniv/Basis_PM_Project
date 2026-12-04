"""Phase 8: more sources (GitHub, CSV), store-aware versions, readable titles, DB merge, job processes."""
import json
import sqlite3
import time

import numpy as np
import pandas as pd
import pytest

from basis import config, db
from basis.collect import sources
from basis.evidence.versions import effects, timeline, version_key, vkeys
from basis.understand.titles import app_words, tidy_titles

from . import synth


# --------------------------------------------------------------------------- versions
def test_version_keys_are_store_aware():
    assert version_key("8.130.1 build 10") == "8.130.1"
    assert version_key("27.8.1", store="apple") == "ios-27.8.1"
    assert version_key("ios-27.8.1") == "ios-27.8.1"
    f = pd.DataFrame({"app_version": ["20.0.7", "27.8.1", None], "store": ["play", "apple", "play"]})
    assert vkeys(f).tolist() == ["20.0.7", "ios-27.8.1", None]


def test_release_effects_compare_within_one_store():
    rng = np.random.default_rng(0)
    rows = []
    t0 = pd.Timestamp("2026-01-05", tz="UTC")
    # Android 20.0.x and iOS 27.x interleave in time; the iOS release has a planted regression
    for store, versions in (("play", ["20.0.3", "20.0.4", "20.0.5"]), ("apple", ["27.7.3", "27.8.0", "27.8.1"])):
        for j, v in enumerate(versions):
            for k in range(300):
                bad = store == "apple" and v == "27.8.1"
                issue = 1 if rng.random() < (0.5 if bad else 0.1) else 2
                rows.append({"app_version": v, "store": store, "issue_id": issue, "is_complaint": True,
                             "rating": 1.0, "created_at": t0 + pd.Timedelta(days=10 * j + k / 40)})
    f = pd.DataFrame(rows)
    tl = timeline(f, 40)
    assert set(tl.store) == {"play", "apple"}
    res = effects(f, [1, 2], min_reviews=40)
    regs = {(r["version"], tuple(r["baseline"])) for r in res["regressions"] if r["issue_id"] == 1}
    assert ("ios-27.8.1", ("ios-27.7.3", "ios-27.8.0")) in regs
    for r in res["regressions"] + res["fixes"]:      # never compares across stores
        assert all(b.startswith("ios-") == r["version"].startswith("ios-") for b in r["baseline"])


# --------------------------------------------------------------------------- titles
def test_keyword_titles_drop_fillers_app_name_and_duplicates():
    issues = {
        0: {"title": "order · nhi · bhi", "keywords": ["order", "nhi", "bhi", "zomato", "nahi", "kiya"], "label_source": "keywords"},
        1: {"title": "zomato · order · customer", "keywords": ["zomato", "order", "customer", "support", "refund", "delivered"], "label_source": "keywords"},
        2: {"title": "zomato · order · customer", "keywords": ["zomato", "order", "customer", "support", "late", "cold"], "label_source": "keywords"},
        3: {"title": "OTP never arrives", "keywords": ["otp", "login"], "label_source": "llm"},
        4: {"title": "customer · support · order", "keywords": ["customer", "support", "order", "chat", "bot"], "label_source": "keywords"},
        5: {"title": "price · order · customer", "keywords": ["price", "order", "customer", "high", "fees"], "label_source": "keywords"},
    }
    new = tidy_titles(issues, app_words("Zomato: Food Delivery & Dining", "zomato_food_delivery_dining"))
    assert 3 not in new                               # LLM titles are never touched
    assert "nhi" not in new[0] and "zomato" not in new[1]
    assert len(set(new.values())) == len(new)         # unique
    assert "zomoto" not in tidy_titles({9: {"title": "zomoto · cold · food", "keywords": ["zomoto", "cold", "food"]}},
                                       app_words("Zomato"))[9]


# --------------------------------------------------------------------------- sources
def test_github_parsing_and_markdown_cleaning():
    assert sources.parse_github("https://github.com/vercel/next.js/issues?q=is%3Aopen") == ("vercel", "next.js")
    assert sources.parse_github("facebook/react") == ("facebook", "react")
    assert sources.parse_github("Zomato food delivery") is None
    body = ("<!-- template -->\n### Describe the bug\nApp crashes when I open settings on v2.3.1\n"
            "```\nTraceback ...\n```\nSee https://example.com/x and ![img](http://i.png)\n- [x] I searched")
    t = sources.clean_markdown(body)
    assert "crashes when I open settings" in t and "http" not in t and "Traceback" not in t and "template" not in t
    assert sources._version_in(body) == "2.3.1"


def _gh_issue(n, title, body, day, pr=False):
    d = {"number": n, "title": title, "body": body, "created_at": f"2026-0{1 + day // 28}-{1 + day % 28:02d}T10:00:00Z",
         "comments": 1, "reactions": {"total_count": 2}, "user": {"login": f"u{n}"}, "labels": []}
    if pr:
        d["pull_request"] = {}
    return d


class _Resp:
    def __init__(self, data, link=""):
        self._d, self.headers, self.status_code = data, {"Link": link}, 200

    def json(self):
        return self._d


def test_github_collect_and_csv_import(tmp_path, monkeypatch):
    synth.seed(tmp_path, weeks=2)
    issues = [_gh_issue(i, f"Crash on launch {i}", "The app crashes on launch after update v1.2.0", i)
              for i in range(1, 40)] + [_gh_issue(99, "Bump deps", "chore", 3, pr=True)]
    comments = [{"id": 5, "body": "Same here on Android 14, still broken", "created_at": "2026-02-01T00:00:00Z",
                 "issue_url": "https://api.github.com/repos/o/r/issues/3", "html_url": "https://github.com/o/r/issues/3",
                 "user": {"login": "x", "type": "User"}, "reactions": {"total_count": 0}},
                {"id": 6, "body": "Automated message from a bot about stale issues", "created_at": "2026-02-01T00:00:00Z",
                 "issue_url": "x/3", "html_url": "https://github.com/o/r/issues/3", "user": {"login": "b", "type": "Bot"}}]

    def fake_get(path, params=None, attempts=4):
        if path.endswith("/issues/comments"):
            return _Resp(comments if params["page"] == 1 else [])
        if path.endswith("/issues"):
            return _Resp(issues if params["page"] == 1 else [])
        return _Resp({"owner": {"login": "o", "avatar_url": "a"}, "name": "r", "full_name": "o/r", "has_issues": True})
    monkeypatch.setattr(sources, "_gh_get", fake_get)

    from basis.collect.collector import collect
    from basis.workbench import projects
    out = projects.create({"name": "o/r", "source": "github", "github": {"owner": "o", "repo": "r"}}, None)
    res = collect([out["app_key"]], max_reviews=1000, min_history_days=30, progress=lambda m: None)
    assert res[0].store == "github" and res[0].fetched == 39          # the PR is skipped
    with db.connect() as conn:
        rows = conn.execute(db.reviews.select().where(db.reviews.c.app_key == out["app_key"])).mappings().all()
    assert len(rows) == 40                                             # 39 issues + 1 human comment
    assert {r["rating"] for r in rows} == {0} and any(r["app_version"] == "1.2.0" for r in rows)
    with pytest.raises(ValueError):
        projects.create({"name": "dup", "source": "github", "github": {"owner": "O", "repo": "R"}}, None)

    csv_text = "id,Comment,Score,Submitted\n" + "\n".join(
        f"{i},Checkout button does nothing on step {i % 3},{(i % 10)},2026-02-{1 + i % 27:02d}" for i in range(60))
    info = sources.inspect_table(csv_text, "nps.csv")
    assert info["mapping"]["text"] == "Comment" and info["mapping"]["rating"] == "Score"
    assert info["mapping"]["date"] == "Submitted" and info["rows"] == 60
    p = projects.create({"name": "NPS export", "source": "csv",
                         "upload": {"filename": "nps.csv", "content": csv_text, "mapping": info["mapping"]}}, None)
    res = collect([p["app_key"]], progress=lambda m: None)
    assert res[0].store == "csv" and res[0].fetched == 60 and res[0].extra["rating_scale"] == "0–10"
    res2 = collect([p["app_key"]], progress=lambda m: None)            # re-import is idempotent
    assert res2[0].inserted == 0
    listed = {x["app_key"]: x for x in projects.list_projects()}
    assert listed[p["app_key"]]["source"] == "csv" and listed[out["app_key"]]["source"] == "github"


def test_unrated_feedback_is_analysed(tmp_path):
    """GitHub-style items (rating 0) flow through understand + evidence without rating statistics breaking."""
    from basis.evidence.engine import build_evidence
    from basis.understand.embed import TfidfEmbedder
    from basis.understand.pipeline import understand
    synth.seed(tmp_path, weeks=12)
    with db.connect() as conn:
        conn.execute(db.reviews.update().values(rating=0, store="github"))
    understand("s", embedder=TfidfEmbedder(dims=64), min_cluster_size=60, check_stability=False, llm="none")
    ev = build_evidence("s", llm="none")
    assert ev["summary"]["issues"] >= 2
    doc = json.dumps(ev, default=str)
    assert "NaN" not in doc


# --------------------------------------------------------------------------- db merge
def test_db_merge_copies_rows_once(tmp_path):
    from basis import maintenance
    synth.seed(tmp_path / "old", weeks=2)
    old = tmp_path / "old" / "basis.db"
    config.set_settings(config.Settings(data_dir=tmp_path / "new", reports_dir=tmp_path / "r"))
    db._engines.clear()
    db.init_db()
    counts = maintenance.merge(old, progress=lambda m: None)
    assert counts["reviews"] > 0 and counts["apps"] == 1
    assert maintenance.merge(old, progress=lambda m: None) == {}        # second run is a no-op
    con = sqlite3.connect(tmp_path / "new" / "basis.db")
    names = {r[1] for r in con.execute("PRAGMA index_list('reviews')")}
    assert "ix_reviews_app_created" in names


def test_legacy_database_name_is_used(tmp_path):
    (tmp_path / "hindsight.db").write_bytes(b"")
    s = config.Settings(data_dir=tmp_path)
    assert s.database_url.endswith("hindsight.db")
    (tmp_path / "basis.db").write_bytes(b"")
    assert config.Settings(data_dir=tmp_path).database_url.endswith("basis.db")


# --------------------------------------------------------------------------- jobs in a separate process
def test_job_runs_in_a_separate_process(tmp_path, monkeypatch):
    from basis.api.jobs import JobManager
    from basis.evidence.engine import build_evidence  # noqa: F401  (import warms the module for the child)
    from basis.understand.embed import TfidfEmbedder
    from basis.understand.pipeline import understand
    synth.seed(tmp_path, weeks=8)
    understand("s", embedder=TfidfEmbedder(dims=32), min_cluster_size=40, check_stability=False, llm="none")
    jm = JobManager(mode="process")
    params = {"app_key": "s", "steps": ["evidence"], "llm": "none"}
    from basis.api.jobs import pipeline_job
    jid = jm.submit("analyze", params, pipeline_job(params))
    for _ in range(240):
        job = jm.get(jid)
        if job["status"] in ("done", "failed"):
            break
        time.sleep(0.5)
    assert job["status"] == "done", job.get("error")
    assert job["result"]["app_key"] == "s" and any("alerts" in x["msg"] for x in job["log"])
    lines, last = jm.live_log(jid, 0)
    assert lines and jm.live_log(jid, last)[0] == []


# --------------------------------------------------------------------------- LLM fallbacks
class _R:
    def __init__(self, code, body, headers=None):
        self.status_code, self._b, self.headers = code, body, headers or {}
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return self._b


def test_llm_falls_back_to_a_working_model(monkeypatch):
    from basis import llm
    seen = []

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.append(json["model"])
        if json["model"] == "retired":
            return _R(404, "This model models/retired is no longer available to new users.")
        if json["model"] == "busy":
            return _R(503, "This model is currently experiencing high demand.")
        return _R(200, {"choices": [{"message": {"content": "ready"}}]})
    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    fn = llm._openai("k", ["retired", "busy", "good"], "https://x/v1")
    assert fn("hi", "", 10) == "ready"
    assert seen.count("busy") == 4 and fn.models[0] == "good"      # busy retried, then skipped
    seen.clear()
    assert fn("again", "", 10) == "ready" and seen == ["good"]     # the working model is remembered


def test_llm_rate_gate_spaces_calls():
    from basis.llm import _RateGate
    g = _RateGate(rpm=600)            # one call every 0.1 s
    t = time.monotonic()
    for _ in range(4):
        g.wait()
    assert time.monotonic() - t >= 0.29
