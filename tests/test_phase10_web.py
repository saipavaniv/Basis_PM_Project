"""Collecting feedback from websites: detection, polite fetching, parsing, SSRF and ToS guards."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from basis.collect import web

PAGES: dict[str, tuple[str, str]] = {}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in PAGES:
            ctype, body = PAGES[path]
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body.encode())
        elif path == "/moved":
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture(scope="module")
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    PAGES.clear()
    PAGES["/robots.txt"] = ("text/plain", "User-agent: *\nDisallow: /private\n")
    PAGES["/reviews"] = ("text/html", """<html><head><title>Acme reviews</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Acme",
"review":[{"@type":"Review","reviewBody":"The app logs me out every time I switch tabs, very annoying.",
"datePublished":"2026-10-01","reviewRating":{"@type":"Rating","ratingValue":"2","bestRating":"5"},"author":{"name":"A"}},
{"@type":"Review","reviewBody":"Refund took three weeks and support never replied to my emails.",
"datePublished":"2026-10-03","reviewRating":{"@type":"Rating","ratingValue":"8","bestRating":"10"}}]}</script>
</head><body>hello</body></html>""")
    PAGES["/comments"] = ("text/html", """<html><head><title>Community</title></head><body>
<nav><div class="comment">menu item that is not a comment at all, should be skipped</div></nav>
<div class="comment-list">
 <div class="comment" id="c1"><time datetime="2026-11-02T10:00:00Z">2 Nov</time><p>Checkout fails when I use UPI on the latest update.</p></div>
 <div class="comment"><p>Search results are irrelevant since the redesign, I can't find anything.</p></div>
</div><a rel="next" href="/comments2">Next</a></body></html>""")
    PAGES["/comments2"] = ("text/html", """<html><body><div class="comment"><p>Dark mode resets every time I open the app.</p></div></body></html>""")
    PAGES["/private/x"] = ("text/html", "<div class='review'>secret review text that must not be read</div>")
    PAGES["/feed.xml"] = ("application/rss+xml", """<?xml version="1.0"?><rss><channel><title>Acme forum</title>
<item><title>Login loop on Android</title><link>https://x/1</link><description>&lt;p&gt;After 5.2 I get sent back to login.&lt;/p&gt;</description><pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate></item>
<item><title>Feature request: export</title><link>https://x/2</link><description>Please let me export my data to CSV.</description></item>
</channel></rss>""")
    PAGES["/forum"] = ("text/html", '<html><head><meta name="generator" content="Discourse 3.2"><title>Acme Community</title></head></html>')
    PAGES["/latest.json"] = ("application/json", json.dumps({"topic_list": {"topics": [{"id": 7, "created_at": "2026-11-01T00:00:00Z"}]}}))
    PAGES["/t/7.json"] = ("application/json", json.dumps({"title": "Sync is broken", "post_stream": {"posts": [
        {"id": 70, "post_number": 1, "cooked": "<p>My notes stopped syncing between phone and laptop.</p>", "created_at": "2026-11-01T00:00:00Z", "username": "u1",
         "actions_summary": [{"id": 2, "count": 4}]},
        {"id": 71, "post_number": 2, "cooked": "<p>Same here since yesterday's update, very frustrating.</p>", "created_at": "2026-11-02T00:00:00Z", "username": "u2"}]}}))
    yield base
    srv.shutdown()


@pytest.fixture(autouse=True)
def allow_local(monkeypatch):
    monkeypatch.setenv("BASIS_WEB_ALLOW_PRIVATE", "1")
    monkeypatch.setattr(web, "PAUSE_S", 0.0)
    web._robots.clear()


def test_schema_org_reviews_with_ratings(site):
    src = web.detect(site + "/reviews")
    assert src.kind == "page" and src.label == "Acme reviews"
    got = list(web.items(src))
    assert [i.rating for i in got] == [2, 4]                        # 8/10 → 4 stars
    assert got[0].created_at.year == 2026 and "logs me out" in got[0].text


def test_comment_blocks_follow_next_page_and_skip_nav(site):
    got = list(web.items(web.detect(site + "/comments")))
    texts = [i.text for i in got]
    assert len(got) == 3 and any("UPI" in t for t in texts) and any("Dark mode" in t for t in texts)
    assert not any("menu item" in t for t in texts)
    assert got[0].created_at is not None and got[0].created_at.day == 2


def test_robots_txt_is_respected(site):
    with pytest.raises(web.WebError, match="robots.txt"):
        web.detect(site + "/private/x")


def test_rss_feed(site):
    src = web.detect(site + "/feed.xml")
    assert src.kind == "feed" and src.label == "Acme forum"
    got = list(web.items(src))
    assert len(got) == 2 and "sent back to login" in got[0].text and got[0].created_at.month == 11


def test_discourse_forum(site):
    src = web.detect(site + "/forum")
    assert src.kind == "discourse"
    got = list(web.items(src))
    assert len(got) == 2 and got[0].text.startswith("Sync is broken.") and got[0].score == 4


@pytest.mark.parametrize("url,word", [("https://www.trustpilot.com/review/acme.com", "Trustpilot"),
                                      ("https://www.amazon.in/product-reviews/B0X", "Amazon"),
                                      ("https://play.google.com/store/apps/details?id=x", "App stores")])
def test_forbidden_sites_explain_what_to_do(url, word):
    with pytest.raises(web.WebError, match=word):
        web.detect(url)


def test_reddit_without_key_says_how_to_get_one(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    src = web.detect("https://www.reddit.com/r/swiggy/")
    assert src.kind == "reddit" and src.params == {"sub": "swiggy"}
    with pytest.raises(web.WebError, match="REDDIT_CLIENT_ID"):
        list(web.items(src))
    assert web.detect("https://reddit.com/r/swiggy/comments/abc123/late_orders/").params["thread"] == "abc123"
    assert web.detect("https://news.ycombinator.com/item?id=4242").params == {"item": "4242"}
    assert web.detect("https://youtu.be/dQw4w9WgXcQ").params == {"video": "dQw4w9WgXcQ"}


def test_ssrf_guard(site, monkeypatch):
    monkeypatch.delenv("BASIS_WEB_ALLOW_PRIVATE")
    for bad in (site + "/reviews", "http://localhost/x", "http://169.254.169.254/latest", "file:///etc/passwd",
                "http://10.0.0.5/"):
        with pytest.raises(web.WebError):
            web._get(bad, check_robots=False)
    monkeypatch.setenv("BASIS_WEB_ALLOW_PRIVATE", "1")
    monkeypatch.setattr(web, "_public_only", lambda u: (_ for _ in ()).throw(web.WebError("private")) if "169.254" in u else None)
    with pytest.raises(web.WebError, match="private"):               # a redirect to a private address is refused
        web._get(site + "/moved", check_robots=False)


def test_project_from_website_end_to_end(site, tmp_path):
    from basis import config, db
    from basis.collect.collector import collect as collect_all
    from basis.workbench import projects
    config.set_settings(config.Settings(data_dir=tmp_path, reports_dir=tmp_path / "reports"))
    db._engines.clear()
    db.init_db() if hasattr(db, "init_db") else None
    out = projects.create({"name": "Acme", "source": "web", "web": [{"url": site + "/comments"}, {"url": site + "/feed.xml"}]}, None)
    p = projects.list_projects(out["app_key"])[0]
    assert p["source"] == "web" and [w["kind"] for w in p["web"]] == ["page", "feed"]
    res = collect_all([out["app_key"]], progress=lambda m: None)
    assert sum(r.fetched for r in res) == 5
    projects.add_web_source(out["app_key"], site + "/reviews", None)
    with pytest.raises(ValueError, match="already"):
        projects.add_web_source(out["app_key"], site + "/reviews", None)
