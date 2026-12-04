"""Google Play: app details, search and reviews.

We use the open-source `google-play-scraper` package for parsing, but drive
pagination ourselves. The package's own `reviews()` loop silently stops on
any network error (it treats an exception as "no more pages"), which would
quietly truncate a dataset. Here every page is retried, and the continuation
token is returned after each page so collection can be resumed later.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterator

from google_play_scraper import Sort
from google_play_scraper import app as gp_app
from google_play_scraper import search as gp_search
from google_play_scraper.constants.element import ElementSpecs
from google_play_scraper.constants.request import Formats
from google_play_scraper.exceptions import NotFoundError
from google_play_scraper.features.reviews import _fetch_review_items

from .http import RetryStats, with_retries

# google-play-scraper switches OFF HTTPS certificate verification for the whole process when imported
# (ssl._create_default_https_context = ssl._create_unverified_context). Restore the secure default.
import ssl  # noqa: E402

ssl._create_default_https_context = ssl.create_default_context

log = logging.getLogger(__name__)


def _to_utc(value: Any) -> datetime | None:
    """google-play-scraper builds naive *local-time* datetimes; convert to aware UTC."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return None


def app_details(play_id: str, country: str, lang: str, attempts: int = 4) -> dict[str, Any] | None:
    def _do():
        try:
            return gp_app(play_id, lang=lang, country=country)
        except NotFoundError:
            return None
    return with_retries(_do, attempts=attempts, what=f"play details {play_id}")


def _search_page_ids(query: str, country: str, lang: str) -> list[str]:
    """App ids in the order they appear on the Play search page (used to repair the 'featured' hit)."""
    import re
    from urllib.parse import quote

    from .http import session
    url = f"https://play.google.com/store/search?q={quote(query)}&c=apps&gl={country}&hl={lang}"
    html = with_retries(lambda: session().get(url, timeout=30).text, attempts=3, what="play search page")
    seen: list[str] = []
    for pid in re.findall(r"details\?id=([\w.]+)", html):
        if pid not in seen:
            seen.append(pid)
    return seen


def search(query: str, country: str, lang: str, n_hits: int = 5) -> list[dict[str, Any]]:
    """Search Google Play. The scraper returns the big 'featured' top result without an appId,
    so missing ids are recovered from the search page HTML (in page order)."""
    try:
        hits = with_retries(lambda: gp_search(query, n_hits=n_hits, lang=lang, country=country), attempts=3,
                            what=f"play search {query!r}") or []
    except Exception as exc:  # noqa: BLE001
        log.warning("Play search failed for %r: %s", query, exc)
        return []
    if any(not h.get("appId") for h in hits):
        try:
            page_ids = _search_page_ids(query, country, lang)
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not repair Play search ids: %s", exc)
            page_ids = []
        known = {h.get("appId") for h in hits if h.get("appId")}
        spare = [p for p in page_ids if p not in known]
        for h in hits:
            if not h.get("appId") and spare:
                h["appId"] = spare.pop(0)
    return [h for h in hits if h.get("appId")]


def snapshot_row(app_key: str, d: dict[str, Any], fetched_at: datetime) -> dict[str, Any]:
    updated = d.get("updated")
    return {
        "app_key": app_key,
        "store": "play",
        "fetched_at": fetched_at,
        "title": d.get("title"),
        "developer": d.get("developer"),
        "genre": d.get("genre"),
        "installs_label": d.get("installs"),
        "min_installs": d.get("minInstalls"),
        "score": d.get("score"),
        "ratings_count": d.get("ratings"),
        "reviews_count": d.get("reviews"),
        "histogram": d.get("histogram"),
        "version": d.get("version"),
        "updated": _to_utc(updated) if updated else None,
        "released": d.get("released"),
        "developer_website": d.get("developerWebsite"),
        "raw": {k: d.get(k) for k in ("appId", "url", "free", "containsAds", "contentRating", "realInstalls",
                                     "androidVersion", "summary", "recentChanges", "lastUpdatedOn")},
    }


@dataclass
class ReviewPage:
    reviews: list[dict[str, Any]]
    token: str | None          # None => no more pages
    retries: int


def _parse_review(raw: list) -> dict[str, Any]:
    out = {}
    for key, spec in ElementSpecs.Review.items():
        try:
            out[key] = spec.extract_content(raw)
        except Exception:  # noqa: BLE001 - one bad field must not drop the review
            out[key] = None
    # Recover the timestamp directly (the spec converts it to naive local time).
    try:
        out["at_utc"] = datetime.fromtimestamp(raw[5][0], tz=timezone.utc)
    except Exception:  # noqa: BLE001
        out["at_utc"] = _to_utc(out.get("at"))
    try:
        out["replied_at_utc"] = datetime.fromtimestamp(raw[7][2][0], tz=timezone.utc)
    except Exception:  # noqa: BLE001
        out["replied_at_utc"] = None
    return out


def iter_review_pages(play_id: str, country: str, lang: str, *, start_token: str | None = None,
                      page_size: int = 200, pause_s: float = 0.4, attempts: int = 5) -> Iterator[ReviewPage]:
    """Yield pages of newest-first reviews. Resume from `start_token` if given."""
    url = Formats.Reviews.build(lang=lang, country=country)
    token = start_token
    first = True
    while True:
        if not first and token is None:
            return
        first = False
        stats = RetryStats()

        def _do(tok=token):
            return _fetch_review_items(url, play_id, Sort.NEWEST.value, page_size, None, None, tok)

        items, next_token = with_retries(_do, attempts=attempts, stats=stats, what=f"play reviews {play_id}")
        if isinstance(next_token, list):  # the scraper's own end-of-feed signal
            next_token = None
        parsed = [_parse_review(it) for it in items]
        yield ReviewPage(parsed, next_token, stats.retries)
        if not parsed:
            return
        token = next_token
        time.sleep(pause_s)
