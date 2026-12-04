"""Apple App Store: lookup, search and recent reviews.

Apple exposes two open endpoints:
  * iTunes Search/Lookup API  — app metadata (rating, rating count, version...)
  * Customer-reviews RSS feed — newest reviews, max 10 pages x 50 = 500 per country

There is no way to get older App Store reviews without the developer's own
App Store Connect account, so Apple data is used for "what's happening now"
and cross-store checks, while Google Play provides the deep history.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from .http import RetryStats, get_json

log = logging.getLogger(__name__)

LOOKUP_URL = "https://itunes.apple.com/lookup"
SEARCH_URL = "https://itunes.apple.com/search"
RSS_URL = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"
MAX_PAGES = 10


def lookup(apple_id: str, country: str) -> dict[str, Any] | None:
    data = get_json(LOOKUP_URL, {"id": apple_id, "country": country}, attempts=4)
    results = (data or {}).get("results") or []
    return results[0] if results else None


def search(term: str, country: str, limit: int = 5) -> list[dict[str, Any]]:
    try:
        data = get_json(SEARCH_URL, {"term": term, "country": country, "entity": "software", "limit": limit}, attempts=3)
    except Exception as exc:  # noqa: BLE001
        log.warning("App Store search failed for %r: %s", term, exc)
        return []
    return (data or {}).get("results") or []


def snapshot_row(app_key: str, d: dict[str, Any], fetched_at: datetime) -> dict[str, Any]:
    updated = d.get("currentVersionReleaseDate")
    return {
        "app_key": app_key,
        "store": "apple",
        "fetched_at": fetched_at,
        "title": d.get("trackName"),
        "developer": d.get("sellerName") or d.get("artistName"),
        "genre": d.get("primaryGenreName"),
        "installs_label": None,            # Apple does not publish installs
        "min_installs": None,
        "score": d.get("averageUserRating"),
        "ratings_count": d.get("userRatingCount"),
        "reviews_count": None,
        "histogram": None,
        "version": d.get("version"),
        "updated": datetime.fromisoformat(updated.replace("Z", "+00:00")) if updated else None,
        "released": d.get("releaseDate"),
        "developer_website": d.get("sellerUrl"),
        "raw": {k: d.get(k) for k in ("trackId", "trackViewUrl", "bundleId", "price", "contentAdvisoryRating",
                                     "averageUserRatingForCurrentVersion", "userRatingCountForCurrentVersion",
                                     "releaseNotes", "minimumOsVersion")},
    }


def _label(node: Any, *path: str) -> Any:
    for p in path:
        if not isinstance(node, dict):
            return None
        node = node.get(p)
    return node


def fetch_reviews(apple_id: str, country: str, pause_s: float = 0.4) -> tuple[list[dict[str, Any]], int, int]:
    """Return (reviews, pages_read, retries). Stops early when a page is empty."""
    out: list[dict[str, Any]] = []
    stats = RetryStats()
    pages = 0
    for page in range(1, MAX_PAGES + 1):
        data = get_json(RSS_URL.format(country=country, page=page, app_id=apple_id), attempts=4, stats=stats)
        entries = _label(data, "feed", "entry") or []
        if isinstance(entries, dict):
            entries = [entries]
        pages += 1
        page_reviews = []
        for e in entries:
            if "im:rating" not in e:      # the first entry is sometimes the app itself
                continue
            updated = _label(e, "updated", "label")
            try:
                created = datetime.fromisoformat(updated).astimezone(timezone.utc) if updated else None
            except ValueError:
                created = None
            page_reviews.append({
                "id": _label(e, "id", "label"),
                "author": _label(e, "author", "name", "label"),
                "rating": int(_label(e, "im:rating", "label") or 0),
                "title": _label(e, "title", "label"),
                "text": _label(e, "content", "label"),
                "version": _label(e, "im:version", "label"),
                "votes": int(_label(e, "im:voteCount", "label") or 0),
                "created_at": created,
            })
        if not page_reviews:
            break
        out.extend(page_reviews)
        time.sleep(pause_s)
    return out, pages, stats.retries
