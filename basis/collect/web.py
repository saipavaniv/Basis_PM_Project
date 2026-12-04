"""Feedback from the open web: communities, forums, feeds and review pages.

Supported (each through the route the site itself offers, never by working around it):

  reddit       a subreddit, a Reddit search or one thread, via Reddit's official API.
               Needs REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET (free "script" app at reddit.com/prefs/apps).
  hackernews   one Hacker News thread, or every story and comment that mentions a product (Algolia's public API).
  youtube      the comments on a YouTube video (YouTube Data API; needs YOUTUBE_API_KEY, free quota).
  discourse    any Discourse community forum (community.example.com): topics and replies via its public JSON API.
  feed         an RSS or Atom feed (product forums, changelogs with comments, blog comments).
  page         any other page that robots.txt lets bots read: reviews marked up with schema.org (most review
               widgets do this), otherwise blocks that look like reviews or comments, following "next page" links.

Sites whose terms forbid automated collection (Trustpilot, G2, Capterra, Amazon, Google Maps, Glassdoor, social
networks) are refused with a pointer to their official export, which can be uploaded as a file instead.
Every request identifies itself, waits between calls and checks robots.txt.
"""
from __future__ import annotations

import base64
import hashlib
import html as htmllib
import ipaddress
import socket
import json
import logging
import os
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Iterator
from urllib.parse import parse_qs, urljoin, urlparse
from xml.etree import ElementTree as ET

import requests

from .. import db

log = logging.getLogger(__name__)
Progress = Callable[[str], None]

UA = "BasisFeedbackBot/1.0 (+https://github.com/saipavaniv/Basis_PM_Project; product research, respects robots.txt)"
PAUSE_S = 1.0

# Sites whose terms of service forbid scraping. We say so instead of pretending.
FORBIDDEN = {
    "trustpilot.": "Trustpilot's terms forbid automated collection. If it's your company, export reviews from "
                   "Trustpilot Business (Reviews → Export) and upload the CSV.",
    "g2.com": "G2's terms forbid scraping. Vendors can export their reviews from G2 (my.g2.com) and upload the CSV.",
    "capterra.": "Capterra's terms forbid scraping. Vendors can export reviews from the Gartner Digital Markets "
                 "vendor portal and upload the CSV.",
    "amazon.": "Amazon's terms forbid scraping product reviews. Sellers can export customer feedback from Seller "
               "Central and upload the CSV.",
    "flipkart.com": "Flipkart's terms forbid scraping. Sellers can export ratings from the Seller Hub and upload them.",
    "google.com/maps": "Google Maps reviews can't be collected automatically. Business owners can export them via "
                       "Google Business Profile (Takeout) and upload the file.",
    "maps.app.goo.gl": "Google Maps reviews can't be collected automatically. Use a Google Business Profile export.",
    "glassdoor.": "Glassdoor's terms forbid scraping.",
    "yelp.": "Yelp's terms forbid scraping. Yelp offers an official Fusion API for business owners.",
    "tripadvisor.": "Tripadvisor's terms forbid scraping. Owners can use the Tripadvisor Content API.",
    "linkedin.com": "LinkedIn's terms forbid scraping.",
    "facebook.com": "Facebook's terms forbid scraping. Page owners can export comments with Meta's tools.",
    "instagram.com": "Instagram's terms forbid scraping.",
    "twitter.com": "X (Twitter) only allows collection through its paid API.",
    "x.com": "X (Twitter) only allows collection through its paid API.",
    "play.google.com": "That's a Google Play listing: use the “App stores” tab.",
    "apps.apple.com": "That's an App Store listing: use the “App stores” tab.",
    "github.com": "That's a GitHub repository: use the “GitHub repository” tab.",
}


class WebError(RuntimeError):
    """Something the person can act on (shown as-is in the app)."""


@dataclass
class Item:
    id: str
    text: str
    created_at: datetime | None = None
    title: str | None = None
    rating: int = 0                       # 1–5, or 0 when the source has no stars
    score: int | None = None              # upvotes / likes
    author: str | None = None
    url: str | None = None
    version: str | None = None


@dataclass
class Source:
    kind: str
    url: str
    label: str
    params: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- HTTP, politely
_session: requests.Session | None = None
_last_call: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def _http() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8"})
    return _session


def _allowed(url: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            _public_only(base + "/robots.txt")
            r = _http().get(base + "/robots.txt", timeout=15, allow_redirects=False)
            if r.status_code >= 400:
                rp = None                      # no robots.txt: allowed
            else:
                rp.parse(r.text.splitlines())
        except (requests.RequestException, WebError):
            rp = None
        _robots[base] = rp
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(UA, url)


def _public_only(url: str) -> None:
    """Refuse anything but public http(s) hosts on normal ports, so a link typed into Basis can't make the server
    read its own machine or private network (SSRF): localhost, 10.x, 192.168.x, cloud metadata at 169.254.x …"""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise WebError("Only http and https links are supported.")
    if os.environ.get("BASIS_WEB_ALLOW_PRIVATE") == "1":          # tests and intranet-only installs
        return
    if p.port not in (None, 80, 443):
        raise WebError("Only links on the standard web ports (80/443) are supported.")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror as exc:
        raise WebError(f"Couldn't find {p.hostname}. Check the link.") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise WebError("That link points to a private or local address, which Basis won't fetch.")


def _get(url: str, *, params: dict | None = None, headers: dict | None = None, check_robots: bool = True,
         attempts: int = 3) -> requests.Response:
    _public_only(url)
    if check_robots and not _allowed(url):
        raise WebError(f"{urlparse(url).netloc}'s robots.txt asks bots not to read {urlparse(url).path or '/'}, "
                       "so Basis won't. Export the feedback from that site and upload it as a file instead.")
    host = urlparse(url).netloc
    for i in range(attempts):
        wait = PAUSE_S - (time.time() - _last_call.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last_call[host] = time.time()
        try:
            r = _http().get(url, params=params, headers=headers, timeout=25, allow_redirects=False)
            hops = 0
            while r.is_redirect and hops < 5:                    # check every hop, not just the first link
                nxt = urljoin(r.url, r.headers.get("Location", ""))
                _public_only(nxt)
                r = _http().get(nxt, headers=headers, timeout=25, allow_redirects=False)
                hops += 1
        except requests.RequestException as exc:
            if i == attempts - 1:
                raise WebError(f"Couldn't reach {host}: {exc.__class__.__name__}.") from exc
            time.sleep(2 * (i + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(min(60, int(r.headers.get("Retry-After") or 0) or 5 * (i + 1)))
            continue
        if r.status_code in (401, 403):
            raise WebError(f"{host} refused the request ({r.status_code}). It may need a sign-in or block bots.")
        if r.status_code == 404:
            raise WebError(f"Nothing at {url} (404).")
        r.raise_for_status()
        return r
    raise WebError(f"{host} kept answering 'too many requests'. Try again later.")


# --------------------------------------------------------------------------- what kind of link is this?
def detect(url: str) -> Source:
    url = (url or "").strip()
    if not re.match(r"(?i)^https?://", url):
        url = "https://" + url
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.").removeprefix("old.").removeprefix("m.")
    full = (host + p.path).lower()
    for dom, why in FORBIDDEN.items():
        if dom in full:
            raise WebError(why)
    q = parse_qs(p.query)
    if host.endswith("reddit.com"):
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 4 and parts[0] == "r" and parts[2] == "comments":
            return Source("reddit", url, f"Reddit thread in r/{parts[1]}", {"thread": parts[3], "sub": parts[1]})
        if len(parts) >= 2 and parts[0] == "r":
            if len(parts) >= 3 and parts[2] == "search" and q.get("q"):
                return Source("reddit", url, f"Reddit: “{q['q'][0]}” in r/{parts[1]}", {"sub": parts[1], "q": q["q"][0]})
            return Source("reddit", url, f"r/{parts[1]}", {"sub": parts[1]})
        if parts and parts[0] == "search" and q.get("q"):
            return Source("reddit", url, f"Reddit search: “{q['q'][0]}”", {"q": q["q"][0]})
        raise WebError("Paste a subreddit (reddit.com/r/swiggy), a Reddit search or a thread link.")
    if host == "news.ycombinator.com" and q.get("id"):
        return Source("hackernews", url, f"Hacker News thread {q['id'][0]}", {"item": q["id"][0]})
    if host == "hn.algolia.com":
        term = (q.get("query") or q.get("q") or [""])[0]
        if not term:
            raise WebError("Add a search term, e.g. hn.algolia.com/?query=notion")
        return Source("hackernews", url, f"Hacker News: “{term}”", {"q": term})
    if host in ("youtube.com", "youtu.be"):
        vid = q.get("v", [None])[0] if host == "youtube.com" else p.path.strip("/")
        if host == "youtube.com" and p.path.startswith("/shorts/"):
            vid = p.path.split("/")[2]
        if not vid:
            raise WebError("Paste a link to one YouTube video.")
        return Source("youtube", url, f"YouTube comments on {vid}", {"video": vid})
    # look at the page itself
    r = _get(url)
    ctype = r.headers.get("Content-Type", "")
    body = r.text
    if "xml" in ctype or body.lstrip().startswith("<?xml") or "<rss" in body[:500] or "<feed" in body[:500]:
        return Source("feed", url, _feed_title(body) or f"Feed at {host}")
    origin = f"{p.scheme}://{p.netloc}"
    if re.search(r'<meta[^>]+name="generator"[^>]+content="Discourse', body, re.I) or "discourse-assets" in body[:20000]:
        topic = re.search(r"/t/[^/]+/(\d+)", p.path)
        return Source("discourse", url, f"{host} forum" + (" thread" if topic else ""),
                      {"origin": origin, "topic": topic.group(1) if topic else None,
                       "category": p.path if p.path.startswith("/c/") else None})
    return Source("page", url, _page_title(body) or host)


# --------------------------------------------------------------------------- collectors (generators of Items)
def items(src: Source, *, max_items: int = 3000, since: datetime | None = None,
          progress: Progress = lambda m: None) -> Iterator[Item]:
    fn = {"reddit": _reddit, "hackernews": _hn, "youtube": _youtube, "discourse": _discourse, "feed": _feed,
          "page": _page}[src.kind]
    n = 0
    for it in fn(src, max_items=max_items, since=since, progress=progress):
        if not it.text or len(it.text.strip()) < 15:
            continue
        n += 1
        yield it
        if n >= max_items:
            return


# ---- Reddit (official API, app-only OAuth)
_reddit_token: dict[str, Any] = {}


def _reddit_auth() -> dict[str, str]:
    cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not cid or not secret:
        raise WebError("Reddit needs a free API key. Create a “script” app at reddit.com/prefs/apps, then add "
                       "REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET to .env and restart Basis.")
    if _reddit_token.get("exp", 0) < time.time() + 60:
        r = requests.post("https://www.reddit.com/api/v1/access_token", data={"grant_type": "client_credentials"},
                          headers={"User-Agent": UA,
                                   "Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode()},
                          timeout=20)
        if r.status_code != 200 or "access_token" not in r.json():
            raise WebError("Reddit rejected the API key in .env. Check REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET.")
        d = r.json()
        _reddit_token.update(token=d["access_token"], exp=time.time() + int(d.get("expires_in", 3600)))
    return {"Authorization": f"bearer {_reddit_token['token']}", "User-Agent": UA}


def _reddit_item(d: dict, kind: str) -> Item:
    text = d.get("selftext") if kind == "post" else d.get("body")
    return Item(id=f"reddit:{d.get('name') or d.get('id')}", title=(d.get("title") or None) if kind == "post" else None,
                text=_strip_md(((d.get("title") or "") + ". " if kind == "post" else "") + (text or "")),
                created_at=_from_ts(d.get("created_utc")), score=d.get("score"), author=d.get("author"),
                url="https://www.reddit.com" + (d.get("permalink") or ""))


def _reddit_comments(thread: str, h: dict, budget: int) -> Iterator[Item]:
    r = _get(f"https://oauth.reddit.com/comments/{thread}", params={"limit": 500, "depth": 6, "sort": "top"},
             headers=h, check_robots=False)
    data = r.json()
    if isinstance(data, list) and data:
        post = (data[0]["data"]["children"] or [{}])[0].get("data")
        if post:
            yield _reddit_item(post, "post")
        stack = list(data[1]["data"]["children"]) if len(data) > 1 else []
        n = 0
        while stack and n < budget:
            c = stack.pop(0)
            if c.get("kind") != "t1":
                continue
            d = c["data"]
            if d.get("body") not in ("[deleted]", "[removed]"):
                n += 1
                yield _reddit_item(d, "comment")
            rep = d.get("replies")
            if isinstance(rep, dict):
                stack.extend(rep["data"]["children"])


def _reddit(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    h = _reddit_auth()                         # Reddit's robots.txt covers crawlers, not its OAuth API
    p = src.params
    if p.get("thread"):
        yield from _reddit_comments(p["thread"], h, max_items)
        return
    if p.get("q"):
        path = f"/r/{p['sub']}/search" if p.get("sub") else "/search"
        params = {"q": p["q"], "sort": "new", "limit": 100, "restrict_sr": 1 if p.get("sub") else 0, "t": "all"}
    else:
        path, params = f"/r/{p['sub']}/new", {"limit": 100}
    after, n, busy = None, 0, []
    while n < max_items:
        r = _get("https://oauth.reddit.com" + path, params={**params, **({"after": after} if after else {})},
                 headers=h, check_robots=False)
        listing = r.json().get("data", {})
        posts = [c["data"] for c in listing.get("children", []) if c.get("kind") == "t3"]
        if not posts:
            break
        for d in posts:
            it = _reddit_item(d, "post")
            if since and it.created_at and it.created_at < since:
                return
            n += 1
            yield it
            if (d.get("num_comments") or 0) >= 5:
                busy.append(d)
        progress(f"reddit: {n} posts")
        after = listing.get("after")
        if not after:
            break
    # the discussion under the busiest posts carries most of the detail
    left = max_items - n
    for d in sorted(busy, key=lambda d: -(d.get("num_comments") or 0))[:25]:
        if left <= 0:
            break
        for it in _reddit_comments(d["id"], h, min(left, 200)):
            if it.id.endswith(d["name"]):
                continue                        # the post itself was already yielded
            left -= 1
            yield it
        progress(f"reddit: comments from {d.get('num_comments')}-comment thread")


# ---- Hacker News (Algolia public API)
def _hn(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    base = "https://hn.algolia.com/api/v1"
    if src.params.get("item"):
        d = _get(f"{base}/items/{src.params['item']}", check_robots=False).json()
        stack = [d]
        while stack:
            x = stack.pop(0)
            if x.get("text") or x.get("title"):
                yield Item(id=f"hn:{x['id']}", title=x.get("title"), text=_html_text((x.get("title") or "") + " " + (x.get("text") or "")),
                           created_at=_from_ts(x.get("created_at_i")), score=x.get("points"), author=x.get("author"),
                           url=f"https://news.ycombinator.com/item?id={x['id']}")
            stack.extend(x.get("children") or [])
        return
    before, n = None, 0
    while n < max_items:
        params = {"query": src.params["q"], "tags": "(story,comment)", "hitsPerPage": 200}
        if before:
            params["numericFilters"] = f"created_at_i<{before}"
        hits = _get(f"{base}/search_by_date", params=params, check_robots=False).json().get("hits", [])
        if not hits:
            break
        for x in hits:
            it = Item(id=f"hn:{x['objectID']}", title=x.get("title"),
                      text=_html_text((x.get("title") or "") + " " + (x.get("story_text") or x.get("comment_text") or "")),
                      created_at=_from_ts(x.get("created_at_i")), score=x.get("points"), author=x.get("author"),
                      url=f"https://news.ycombinator.com/item?id={x['objectID']}")
            if since and it.created_at and it.created_at < since:
                return
            n += 1
            yield it
        before = hits[-1]["created_at_i"]
        progress(f"hacker news: {n} posts and comments")


# ---- YouTube (Data API v3)
def _youtube(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise WebError("YouTube comments need a free API key: enable “YouTube Data API v3” in Google Cloud Console, "
                       "create an API key, add YOUTUBE_API_KEY to .env and restart Basis.")
    token, n = None, 0
    while n < max_items:
        params = {"part": "snippet", "videoId": src.params["video"], "maxResults": 100, "order": "time",
                  "textFormat": "plainText", "key": key}
        if token:
            params["pageToken"] = token
        try:
            d = _get("https://www.googleapis.com/youtube/v3/commentThreads", params=params, check_robots=False).json()
        except WebError as exc:
            raise WebError(f"YouTube refused: check YOUTUBE_API_KEY, and that the video allows comments. ({exc})") from exc
        for t in d.get("items", []):
            s = t["snippet"]["topLevelComment"]["snippet"]
            it = Item(id=f"yt:{t['id']}", text=s.get("textOriginal") or s.get("textDisplay") or "",
                      created_at=_parse_date(s.get("publishedAt")), score=s.get("likeCount"),
                      author=s.get("authorChannelId", {}).get("value"))
            if since and it.created_at and it.created_at < since:
                return
            n += 1
            yield it
        progress(f"youtube: {n} comments")
        token = d.get("nextPageToken")
        if not token:
            break


# ---- Discourse forums
def _discourse(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    origin = src.params["origin"]
    topics = []
    if src.params.get("topic"):
        topics = [src.params["topic"]]
    else:
        path = (src.params.get("category") or "").rstrip("/")
        listing = f"{origin}{path}.json" if path else f"{origin}/latest.json"
        page = 0
        while len(topics) < max(10, max_items // 8) and page < 40:
            d = _get(listing, params={"page": page, "order": "created"}).json()
            ts = [t for t in d.get("topic_list", {}).get("topics", []) if t["id"] not in topics]
            if not ts:
                break                                  # empty or repeated page: the listing has ended
            old = False
            for t in ts:
                if since and _parse_date(t.get("created_at")) and _parse_date(t.get("created_at")) < since:
                    old = True
                    continue
                topics.append(t["id"])
            page += 1
            progress(f"forum: {len(topics)} topics found")
            if old:
                break
    n = 0
    for tid in topics:
        d = _get(f"{origin}/t/{tid}.json").json()
        title = d.get("title")
        for i, post in enumerate(d.get("post_stream", {}).get("posts", [])):
            text = _html_text(post.get("cooked") or "")
            yield Item(id=f"discourse:{urlparse(origin).netloc}:{post['id']}", title=title if i == 0 else None,
                       text=(f"{title}. " if i == 0 and title else "") + text, created_at=_parse_date(post.get("created_at")),
                       score=next((a.get("count") for a in post.get("actions_summary") or [] if a.get("id") == 2), None),
                       author=post.get("username"), url=f"{origin}/t/{tid}/{post.get('post_number')}")
            n += 1
            if n >= max_items:
                return
        progress(f"forum: {n} posts from {topics.index(tid) + 1}/{len(topics)} topics")


# ---- RSS / Atom
def _feed_title(xml: str) -> str | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", xml, re.S | re.I)
    return _html_text(m.group(1))[:120] if m else None


def _feed(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    root = ET.fromstring(_get(src.url).content)
    ns = {"a": "http://www.w3.org/2005/Atom", "c": "http://purl.org/rss/1.0/modules/content/"}
    entries = root.findall(".//item") or root.findall(".//a:entry", ns)
    for e in entries[:max_items]:
        def t(*names):
            for nm in names:
                x = e.find(nm, ns)
                if x is not None and (x.text or "").strip():
                    return x.text
            return None
        link = t("link") or (e.find("a:link", ns).get("href") if e.find("a:link", ns) is not None else None)
        title = t("title", "a:title")
        body = t("c:encoded", "description", "a:content", "a:summary") or ""
        yield Item(id="feed:" + hashlib.sha1((link or title or body[:200]).encode()).hexdigest()[:20], title=title,
                   text=_html_text(f"{title or ''}. {body}"), created_at=_parse_date(t("pubDate", "a:updated", "a:published")),
                   url=link, author=t("author", "a:author/a:name"))


# ---- any page: schema.org reviews first, then review/comment-looking blocks
REVIEWISH = re.compile(r"(?i)(^|[-_ ])(review|comment|testimonial|feedback|reply|answer|post-?body|message-?body|"
                       r"user-?content|ugc|rating-?text)s?($|[-_ \d])")


class _Blocks(HTMLParser):
    """Text of elements whose class/id/itemprop says review or comment (innermost ones win, so a "comment-list"
    wrapper doesn't swallow its comments), plus JSON-LD, dates, ratings and the next-page link."""
    VOID = {"br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed"}
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.open: list[dict] = []          # captures in progress, outermost first
        self.blocks: list[dict] = []
        self.jsonld: list[str] = []
        self._in_ld = False
        self._ld: list[str] = []
        self._skip = 0
        self.next: str | None = None
        self.title: str | None = None
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_ld, self._ld = True, []
            return
        if tag == "title":
            self._in_title = True
        if tag in ("a", "link") and "next" in a.get("rel", "").lower().split() and a.get("href"):
            self.next = self.next or a["href"]
        cur = self.open[-1] if self.open else None
        if cur is not None:
            if tag == "br":
                for c in self.open:
                    c["parts"].append("\n")
            if tag == "time" and a.get("datetime"):
                cur["date"] = cur.get("date") or a["datetime"]
            if a.get("itemprop") == "ratingValue" and a.get("content"):
                cur["rating"] = a["content"]
            m = re.search(r"(\d(?:\.\d)?)\s*(?:out of|/|of)\s*5", a.get("aria-label", ""))
            if m and not cur.get("rating"):
                cur["rating"] = m.group(1)
        if tag in self.VOID:
            return
        self.stack.append(tag)
        if tag in self.SKIP:
            self._skip += 1
            return
        key = " ".join([a.get("class", ""), a.get("id", ""), a.get("itemprop", ""), a.get("data-testid", "")])
        if not self._skip and REVIEWISH.search(key):
            for c in self.open:
                c["nested"] = True
            self.open.append({"depth": len(self.stack), "parts": [], "date": a.get("datetime"), "nested": False})

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            self.jsonld.append("".join(self._ld))
            return
        if tag == "title":
            self._in_title = False
        if tag in self.VOID or tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            if t in self.SKIP and self._skip:
                self._skip -= 1
            while self.open and self.open[-1]["depth"] > len(self.stack):
                c = self.open.pop()
                text = re.sub(r"[ \t]+", " ", "".join(c["parts"])).strip()
                if text and not c["nested"]:
                    self.blocks.append({**c, "text": re.sub(r"\n\s*\n+", "\n", text)})
            if t == tag:
                break

    def handle_data(self, data):
        if self._in_ld:
            self._ld.append(data)
        elif self._in_title and not self.title:
            self.title = data.strip()
        elif self.open and not self._skip:
            for c in self.open:
                c["parts"].append(data)


def _page_title(body: str) -> str | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    return htmllib.unescape(m.group(1)).strip()[:120] if m else None


def _ld_reviews(blobs: list[str]) -> list[dict]:
    out = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            t = x.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(str(tt).lower() in ("review", "comment", "answer", "userreview") for tt in types):
                rr = x.get("reviewRating") or {}
                best = float(rr.get("bestRating") or 5) if isinstance(rr, dict) else 5
                val = rr.get("ratingValue") if isinstance(rr, dict) else None
                out.append({"text": x.get("reviewBody") or x.get("text") or x.get("description") or "",
                            "title": x.get("name") or x.get("headline"),
                            "date": x.get("datePublished") or x.get("dateCreated"),
                            "rating": (float(val) / best * 5) if val not in (None, "") else None,
                            "author": (x.get("author") or {}).get("name") if isinstance(x.get("author"), dict) else x.get("author")})
            for v in x.values():
                walk(v)

    for b in blobs:
        try:
            walk(json.loads(b))
        except (ValueError, TypeError):
            continue
    return out


def _page(src: Source, *, max_items: int, since, progress) -> Iterator[Item]:
    url, seen_pages, n, seen = src.url, set(), 0, set()
    while url and url not in seen_pages and len(seen_pages) < 60 and n < max_items:
        seen_pages.add(url)
        p = _Blocks()
        p.feed(_get(url).text)
        found = _ld_reviews(p.jsonld)
        if not found:
            # keep the innermost review-looking blocks of a reasonable size
            found = [b for b in p.blocks if 25 <= len(b["text"]) <= 5000]
        new = 0
        for b in found:
            text = _html_text(b.get("text") or "")
            h = hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:20]
            if h in seen or len(text) < 15:
                continue
            seen.add(h)
            r = b.get("rating")
            try:
                rating = int(round(float(r))) if r not in (None, "") else 0
            except ValueError:
                rating = 0
            new += 1
            n += 1
            yield Item(id=f"page:{urlparse(src.url).netloc}:{h}", title=b.get("title"), text=text,
                       created_at=_parse_date(b.get("date")), rating=max(0, min(5, rating)),
                       author=b.get("author"), url=url)
        progress(f"page {len(seen_pages)}: {n} items")
        if not new:
            break
        url = urljoin(url, p.next) if p.next else None


# --------------------------------------------------------------------------- helpers
def _from_ts(x) -> datetime | None:
    try:
        return datetime.fromtimestamp(float(x), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def _parse_date(s: str | None) -> datetime | None:
    if not s:
        return None
    import pandas as pd
    try:
        d = pd.to_datetime(s, utc=True)
        return None if pd.isna(d) else d.to_pydatetime()
    except (ValueError, TypeError, OverflowError):
        try:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(s).astimezone(timezone.utc)
        except (TypeError, ValueError):
            return None


def _html_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s or "")
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = htmllib.unescape(s)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()[:4000]


def _strip_md(s: str) -> str:
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s or "")
    s = re.sub(r"[*_`>#~]+", "", s)
    return htmllib.unescape(s).strip()[:4000]


# --------------------------------------------------------------------------- preview + store
def preview(url: str) -> dict[str, Any]:
    src = detect(url)
    sample = []
    for it in items(src, max_items=6):
        sample.append({"text": it.text[:300], "date": it.created_at, "rating": it.rating or None, "url": it.url})
    notes = []
    if not sample:
        raise WebError("Basis could reach that page but found no reviews or comments on it. Try the page that "
                       "lists the reviews themselves, the site's forum, or its RSS feed.")
    if any(s["date"] is None for s in sample):
        notes.append("Some items have no date. They'll count as collected today, which weakens trend analysis.")
    if not any(s["rating"] for s in sample):
        notes.append("No star ratings here, so every item is treated as feedback (like GitHub issues).")
    return {"kind": src.kind, "url": src.url, "label": src.label, "params": src.params, "sample": sample,
            "notes": notes}


def collect(app: Any, *, max_items: int = 5000, min_history_days: int = 365, progress: Progress = print):
    """Every web source attached to a project, newest first, stored as store='web'."""
    from .collector import CollectResult, _author_hash, _refresh_state
    from .sources import _version_in
    res = CollectResult(app.app_key, "web")
    since = datetime.now(timezone.utc) - timedelta(days=min_history_days)
    fetched_at = db.utcnow()
    srcs = ((app.resolver_notes or {}).get("web") or {}).get("sources") or []
    errors = []
    for s in srcs:
        src = Source(s["kind"], s["url"], s.get("label") or s["url"], s.get("params") or {})
        rows = []
        try:
            for it in items(src, max_items=max_items, since=since, progress=lambda m: progress(f"[{app.app_key}] {m}")):
                rows.append({
                    "review_id": ("web:" + it.id)[:200], "app_key": app.app_key, "store": "web",
                    "rating": int(it.rating or 0), "title": (it.title or None) and it.title[:500], "text": it.text[:4000],
                    "thumbs_up": int(it.score) if isinstance(it.score, (int, float)) else None,
                    "app_version": it.version or _version_in(it.title, it.text),
                    "created_at": it.created_at or fetched_at, "reply_text": None, "replied_at": None,
                    "author_hash": _author_hash(app.app_key, it.author) if it.author else None,
                    "country": None, "lang_requested": None, "fetched_at": fetched_at,
                })
                if len(rows) >= 500:
                    with db.connect() as conn:
                        res.inserted += max(0, db.upsert(conn, db.reviews, rows, ["review_id"], update=True))
                    res.fetched += len(rows)
                    rows = []
        except WebError as exc:
            errors.append(f"{src.label}: {exc}")
            progress(f"[{app.app_key}] {src.label}: {exc}")
        if rows:
            with db.connect() as conn:
                res.inserted += max(0, db.upsert(conn, db.reviews, rows, ["review_id"], update=True))
            res.fetched += len(rows)
        progress(f"[{app.app_key}] {src.label}: done, {res.fetched} items so far")
    with db.connect() as conn:
        _refresh_state(conn, app.app_key, "web")
    if errors:
        res.status = "partial" if res.fetched else "failed"
        res.message = " · ".join(errors)
    return res
