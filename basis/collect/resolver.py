"""Turn whatever the user pastes into store ids.

Accepted inputs
  * Google Play link   https://play.google.com/store/apps/details?id=com.netflix.mediaclient
  * App Store link     https://apps.apple.com/in/app/netflix/id363590051
  * Website            https://www.netflix.com  /  netflix.com
  * Plain name         "Netflix"

For a website or name we search both stores and score each candidate on
(a) how well the title matches, (b) whether the developer's website domain
matches the link, and (c) popularity. The answer always carries a confidence
and the runner-up candidates so a human can confirm instead of trusting a
silent guess.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import appstore, play

PLAY_HOST = "play.google.com"
APPLE_HOSTS = {"apps.apple.com", "itunes.apple.com"}
_GENERIC_WORDS = {"app", "apps", "india", "the", "official", "online", "shopping", "mobile"}
# Words that mark a company's secondary apps (we want the main consumer app by default).
_SIDE_APP_WORDS = {"partner", "partners", "business", "seller", "sellers", "merchant", "driver", "drivers", "captain",
                   "vendor", "restaurant", "lite", "tv", "wear", "kids", "admin", "dashboard", "fleet", "rider"}


@dataclass
class Candidate:
    store: str
    store_id: str
    title: str
    developer: str | None
    website: str | None
    popularity: float
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)


@dataclass
class Resolution:
    query: str
    kind: str                      # play_link | apple_link | website | name
    name: str | None = None
    play_id: str | None = None
    apple_id: str | None = None
    website: str | None = None
    play_confidence: float = 0.0
    apple_confidence: float = 0.0
    alternatives: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _domain(url: str | None) -> str | None:
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    return host or None


def _root_domain(host: str | None) -> str | None:
    """netflix.com, help.netflix.com → netflix.com ; swiggy.in → swiggy.in ; x.gov.in → x.gov.in"""
    if not host:
        return None
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "gov", "org", "net", "ac", "nic", "com"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _brand_from_domain(host: str) -> str:
    root = _root_domain(host) or host
    return root.split(".")[0]


def _norm(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return " ".join(w for w in s.split() if w not in _GENERIC_WORDS)


def _norm_all(s: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower()).split())


def _title_similarity(query: str, title: str) -> float:
    q, t = _norm(query), _norm(title)
    if not q or not t:
        return 0.0
    ratio = SequenceMatcher(None, q, t).ratio()
    q_tokens, t_tokens = q.split(), t.split()
    starts = 1.0 if t.startswith(q) or q.startswith(t) else 0.0
    contains = 1.0 if all(w in t_tokens for w in q_tokens) or q.replace(" ", "") in t.replace(" ", "") else 0.0
    # Extra words in the title ("... Delivery Partner App") lower the score slightly, so the
    # main consumer app beats side apps from the same company.
    coverage = len(q_tokens) / max(len(t_tokens), 1)
    return max(ratio, (0.6 * starts + 0.4 * contains) * (0.8 + 0.2 * coverage), 0.85 * contains * (0.85 + 0.15 * coverage))


_PACKAGE_PREFIXES = {"com", "in", "org", "net", "io", "co", "app", "gov", "me", "tv", "ai", "us", "uk", "de", "au", "br",
                     "jp", "cn", "fr", "nl", "se", "es", "it", "ru", "ca", "sg", "id", "vn", "kr", "tw"}


def _looks_like_package(raw: str) -> bool:
    """com.phonepe.app / in.swiggy.android / cris.org.in.prs.ima → True ;  netflix.com / irctc.co.in → False"""
    if "/" in raw or ":" in raw or not re.fullmatch(r"[A-Za-z][\w]*(\.[\w]+)+", raw):
        return False
    parts = raw.split(".")
    if parts[0].lower() == "www":
        return False
    return parts[0].lower() in _PACKAGE_PREFIXES or len(parts) >= 4


def parse_input(text: str) -> tuple[str, dict[str, str]]:
    raw = text.strip()
    if _looks_like_package(raw):
        return "play_link", {"play_id": raw}          # bare package name like com.netflix.mediaclient
    if re.fullmatch(r"(id)?\d{6,12}", raw):
        return "apple_link", {"apple_id": raw.removeprefix("id")}
    looks_like_url = "://" in raw or re.search(r"\.[a-z]{2,}(/|$)", raw.lower())
    if looks_like_url:
        url = raw if "://" in raw else "https://" + raw
        p = urlparse(url)
        host = (p.hostname or "").lower()
        if host == PLAY_HOST:
            pid = parse_qs(p.query).get("id", [None])[0]
            if pid:
                return "play_link", {"play_id": pid}
        if host in APPLE_HOSTS:
            m = re.search(r"/id(\d+)", p.path)
            if m:
                return "apple_link", {"apple_id": m.group(1)}
        return "website", {"website": url, "domain": _domain(url) or ""}
    return "name", {"name": raw}


def _score(c: Candidate, query_name: str, domain: str | None) -> Candidate:
    sim = _title_similarity(query_name, c.title)
    c.score = 0.55 * sim
    c.reasons.append(f"title match {sim:.2f}")
    if domain:
        cand_root = _root_domain(_domain(c.website))
        if cand_root and cand_root == _root_domain(domain):
            c.score += 0.35
            c.reasons.append("developer website matches the link")
        elif cand_root and cand_root.split(".")[0] == (_root_domain(domain) or "").split(".")[0]:
            c.score += 0.28   # same brand, different TLD (swiggy.in vs swiggy.com)
            c.reasons.append(f"developer website {cand_root} is the same brand")
        elif cand_root:
            c.reasons.append(f"developer website is {cand_root}")
    pop = min(c.popularity, 1.0)
    c.score += 0.20 * pop
    c.reasons.append(f"popularity vs other matches {pop:.2f}")
    title_words = set(_norm_all(c.title).split())
    side = title_words & _SIDE_APP_WORDS
    if side and not (set(_norm_all(query_name).split()) & _SIDE_APP_WORDS):
        c.score -= 0.15
        c.reasons.append(f"looks like a side app ({', '.join(sorted(side))})")
    c.score = round(min(c.score, 1.0), 3)
    return c


def _play_candidates(query: str, country: str, lang: str, enrich: int = 3) -> list[Candidate]:
    hits = play.search(query, country=country, lang=lang, n_hits=6)
    out: list[Candidate] = []
    for i, h in enumerate(hits):
        app_id = h.get("appId")
        if not app_id:
            continue
        website = None
        installs = h.get("minInstalls") or 0
        if i < enrich:  # search results lack the developer website; fetch details for the top few
            d = play.app_details(app_id, country, lang, attempts=2) or {}
            website = d.get("developerWebsite")
            installs = d.get("minInstalls") or installs
        out.append(Candidate("play", app_id, h.get("title") or app_id, h.get("developer"), website,
                             popularity=float(installs or 0)))
    return _relative_popularity(out)


def _apple_candidates(query: str, country: str) -> list[Candidate]:
    out = []
    for h in appstore.search(query, country=country, limit=6):
        count = h.get("userRatingCount") or 0
        out.append(Candidate("apple", str(h.get("trackId")), h.get("trackName") or "", h.get("sellerName"),
                             h.get("sellerUrl"), popularity=float(count)))
    return _relative_popularity(out)


def _relative_popularity(cands: list[Candidate]) -> list[Candidate]:
    """installs / ratings → 0..1 relative to the most popular candidate (fourth root keeps it gentle)."""
    top = max((c.popularity for c in cands), default=0.0)
    for c in cands:
        c.popularity = (c.popularity / top) ** 0.25 if top > 0 else 0.0
    return cands


def resolve(text: str, country: str = "in", lang: str = "en") -> Resolution:
    kind, info = parse_input(text)
    res = Resolution(query=text, kind=kind)
    domain = info.get("domain")

    if kind == "play_link":
        res.play_id, res.play_confidence = info["play_id"], 1.0
        d = play.app_details(res.play_id, country, lang)
        if d is None:
            res.notes.append(f"Google Play has no app '{res.play_id}' in store country '{country}'.")
            res.play_confidence = 0.0
        else:
            res.name, res.website = d.get("title"), d.get("developerWebsite")
            domain = _domain(res.website)
    elif kind == "apple_link":
        res.apple_id, res.apple_confidence = info["apple_id"], 1.0
        d = appstore.lookup(res.apple_id, country)
        if d is None:
            res.notes.append(f"App Store has no app id {res.apple_id} in country '{country}'.")
            res.apple_confidence = 0.0
        else:
            res.name, res.website = d.get("trackName"), d.get("sellerUrl")
            domain = _domain(res.website)
    elif kind == "website":
        res.website = info["website"]
        res.name = _brand_from_domain(domain or "")
    else:
        res.name = info["name"]

    query_name = res.name or ""
    if not query_name:
        res.notes.append("Could not work out an app name to search for.")
        return res

    # Search whichever store we don't have yet.
    for store in ("play", "apple"):
        if (store == "play" and res.play_id) or (store == "apple" and res.apple_id):
            continue
        cands = _play_candidates(query_name, country, lang) if store == "play" else _apple_candidates(query_name, country)
        cands = sorted((_score(c, query_name, domain) for c in cands), key=lambda c: c.score, reverse=True)
        if not cands:
            res.notes.append(f"No {store} search results for {query_name!r}.")
            continue
        best = cands[0]
        margin = best.score - (cands[1].score if len(cands) > 1 else 0.0)
        confidence = round(min(1.0, best.score + 0.5 * margin), 3)
        res.alternatives.extend({"store": c.store, "id": c.store_id, "title": c.title, "developer": c.developer,
                                 "score": c.score, "why": c.reasons} for c in cands[:4])
        if best.score < 0.45:
            res.notes.append(f"Best {store} match '{best.title}' is weak (score {best.score}); not auto-selected.")
            continue
        if store == "play":
            res.play_id, res.play_confidence = best.store_id, confidence
        else:
            res.apple_id, res.apple_confidence = best.store_id, confidence
        if kind in ("website", "name") and res.name and _norm(best.title):
            res.name = best.title if store == "play" or not res.play_id else res.name
        if confidence < 0.7:
            res.notes.append(f"{store} match '{best.title}' has moderate confidence ({confidence}); please confirm.")
    return res
