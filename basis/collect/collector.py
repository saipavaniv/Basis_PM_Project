"""Collection orchestration: catalogue → stores → database.

Google Play strategy (per app)
  1. "update"   — read newest pages until we reach a review we already have.
  2. "backfill" — continue from the saved continuation token into older
                  history until we hold `max_reviews` reviews AND at least
                  `min_history_days` of history (capped by `hard_cap`).
Every page is written immediately and the token saved, so an interrupted run
(network drop, laptop sleep, Ctrl+C) resumes exactly where it stopped.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable

from sqlalchemy import func, select

from .. import db
from ..config import get_settings, load_app_catalogue
from . import appstore, play, resolver

log = logging.getLogger(__name__)
Progress = Callable[[str], None]


def _author_hash(app_key: str, name: str | None) -> str | None:
    if not name:
        return None
    return hashlib.sha256(f"{app_key}|{name}".encode()).hexdigest()[:16]


def _slug(text: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s[:40] or "app"


# --------------------------------------------------------------------- catalogue
def sync_catalogue(path=None) -> list[dict[str, Any]]:
    """Copy config/apps.yaml into the apps table (config wins for ids it sets)."""
    _, apps = load_app_catalogue(path)
    now = db.utcnow()
    with db.connect() as conn:
        existing = {r.app_key: r for r in conn.execute(select(db.apps))}
        rows = []
        for a in apps:
            prev = existing.get(a["key"])
            rows.append({
                "app_key": a["key"], "name": a["name"], "category": a.get("category"),
                "play_id": a.get("play_id") or (prev.play_id if prev else None),
                "apple_id": str(a["apple_id"]) if a.get("apple_id") else (prev.apple_id if prev else None),
                "country": a.get("country", "in"), "lang": a.get("lang", "en"),
                "holdout": bool(a.get("holdout")), "website": a.get("website") or (prev.website if prev else None),
                "source": "config", "resolver_notes": prev.resolver_notes if prev else None,
                "created_at": prev.created_at if prev else now, "updated_at": now,
            })
        db.upsert(conn, db.apps, rows, ["app_key"])
        stale = [k for k, r in existing.items() if r.source == "config" and k not in {a["key"] for a in apps}]
        if stale:  # removed from apps.yaml → drop from the catalogue (their reviews stay in the database)
            conn.execute(db.apps.delete().where(db.apps.c.app_key.in_(stale)))
    return apps


def add_from_link(link: str, *, key: str | None = None, category: str | None = None, country: str = "in",
                  lang: str = "en", holdout: bool = False) -> dict[str, Any]:
    res = resolver.resolve(link, country=country, lang=lang)
    if not res.play_id and not res.apple_id:
        raise ValueError("Could not find this app on Google Play or the App Store. " + " ".join(res.notes))
    app_key = key or _slug(res.name or res.play_id or res.apple_id)
    now = db.utcnow()
    with db.connect() as conn:
        db.upsert(conn, db.apps, [{
            "app_key": app_key, "name": res.name or app_key, "category": category, "play_id": res.play_id,
            "apple_id": res.apple_id, "country": country, "lang": lang, "holdout": holdout,
            "website": res.website, "source": "link", "resolver_notes": res.to_dict(),
            "created_at": now, "updated_at": now,
        }], ["app_key"])
    return {"app_key": app_key, **res.to_dict()}


def resolve_missing_apple_ids(progress: Progress = print) -> None:
    """For catalogue apps without an App Store id, search for one using the Play title + website."""
    with db.connect() as conn:
        rows = list(conn.execute(select(db.apps).where(db.apps.c.apple_id.is_(None))))
    for r in rows:
        res = resolver.resolve(r.play_id or r.name, country=r.country, lang=r.lang)
        if not res.apple_id and r.play_id:   # Play id may be wrong/delisted → fall back to the app's name
            res = resolver.resolve(r.name, country=r.country, lang=r.lang)
        with db.connect() as conn:
            conn.execute(db.apps.update().where(db.apps.c.app_key == r.app_key).values(
                apple_id=res.apple_id, website=r.website or res.website, resolver_notes=res.to_dict(),
                updated_at=db.utcnow()))
        progress(f"[{r.app_key}] App Store → {res.apple_id or 'not found'} (confidence {res.apple_confidence})"
                 + (f" — {'; '.join(res.notes)}" if res.notes else ""))


# --------------------------------------------------------------------- collection
@dataclass
class CollectResult:
    app_key: str
    store: str
    fetched: int = 0
    inserted: int = 0
    pages: int = 0
    retries: int = 0
    status: str = "ok"
    message: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def _play_rows(app_key: str, country: str, lang: str, items: list[dict[str, Any]], fetched_at: datetime) -> list[dict]:
    rows = []
    for it in items:
        rid, at = it.get("reviewId"), it.get("at_utc")
        if not rid or at is None:
            continue
        rows.append({
            "review_id": f"play:{rid}", "app_key": app_key, "store": "play",
            "rating": int(it.get("score") or 0), "title": None, "text": it.get("content"),
            "thumbs_up": it.get("thumbsUpCount"), "app_version": it.get("reviewCreatedVersion") or it.get("appVersion"),
            "created_at": at, "reply_text": it.get("replyContent"), "replied_at": it.get("replied_at_utc"),
            "author_hash": _author_hash(app_key, it.get("userName")), "country": country,
            "lang_requested": lang, "fetched_at": fetched_at,
        })
    return rows


def _state(conn, app_key: str, store: str):
    return conn.execute(select(db.collection_state).where(db.collection_state.c.app_key == app_key,
                                                          db.collection_state.c.store == store)).first()


def _refresh_state(conn, app_key: str, store: str, **values) -> None:
    agg = conn.execute(select(func.count(), func.min(db.reviews.c.created_at), func.max(db.reviews.c.created_at))
                       .where(db.reviews.c.app_key == app_key, db.reviews.c.store == store)).one()
    row = {"app_key": app_key, "store": store, "total": agg[0], "oldest_at": agg[1], "newest_at": agg[2],
           "updated_at": db.utcnow(), **values}
    db.upsert(conn, db.collection_state, [row], ["app_key", "store"])


def collect_play(app: Any, *, max_reviews: int, min_history_days: int, hard_cap: int,
                 progress: Progress = print) -> CollectResult:
    s = get_settings()
    res = CollectResult(app.app_key, "play")
    started = db.utcnow()
    with db.connect() as conn:
        snap = play.app_details(app.play_id, app.country, app.lang)
        if snap is None:
            res.status, res.message = "failed", f"Google Play app '{app.play_id}' not found"
            _log_run(res, started)
            return res
        conn.execute(db.app_snapshots.insert().values(**play.snapshot_row(app.app_key, snap, started)))
        state = _state(conn, app.app_key, "play")
        known_newest = db.as_utc(state.newest_at) if state else None

    def write(items: list[dict[str, Any]], token: str | None, *, save_token: bool) -> int:
        rows = _play_rows(app.app_key, app.country, app.lang, items, db.utcnow())
        with db.connect() as conn:
            new = db.upsert(conn, db.reviews, rows, ["review_id"], update=True)
            extra = {"backfill_token": token, "exhausted": token is None} if save_token else {}
            _refresh_state(conn, app.app_key, "play", **extra)
        return new

    def enough() -> bool:
        with db.connect() as conn:
            st = _state(conn, app.app_key, "play")
        if st is None:
            return False
        total = st.total or 0
        if total >= hard_cap:
            return True
        span = (db.as_utc(st.newest_at) - db.as_utc(st.oldest_at)) if st.newest_at and st.oldest_at else timedelta(0)
        return total >= max_reviews and span >= timedelta(days=min_history_days)

    try:
        # ---- 1. update: newest pages until we meet known reviews
        if state is not None:
            for page in play.iter_review_pages(app.play_id, app.country, app.lang, page_size=s.page_size,
                                               pause_s=s.request_pause_s, attempts=s.max_retries):
                res.pages += 1
                res.retries += page.retries
                res.fetched += len(page.reviews)
                res.inserted += write(page.reviews, None, save_token=False)
                oldest_in_page = min((r["at_utc"] for r in page.reviews if r.get("at_utc")), default=None)
                if not page.reviews or (known_newest and oldest_in_page and oldest_in_page <= known_newest):
                    break
            progress(f"[{app.app_key}] play update: +{res.inserted} new reviews")

        # ---- 2. backfill: deep history from the saved token (or from the top on first run)
        with db.connect() as conn:
            state = _state(conn, app.app_key, "play")
        if state is not None and state.exhausted:
            progress(f"[{app.app_key}] play history already fully collected ({state.total} reviews)")
        elif not enough():
            start_token = state.backfill_token if state is not None else None
            if state is not None and start_token is None and (state.total or 0) > 0:
                progress(f"[{app.app_key}] no resume token saved; restarting backfill from newest")
            for page in play.iter_review_pages(app.play_id, app.country, app.lang, start_token=start_token,
                                               page_size=s.page_size, pause_s=s.request_pause_s,
                                               attempts=s.max_retries):
                res.pages += 1
                res.retries += page.retries
                res.fetched += len(page.reviews)
                res.inserted += write(page.reviews, page.token, save_token=True)
                if res.pages % 25 == 0:
                    with db.connect() as conn:
                        st = _state(conn, app.app_key, "play")
                    progress(f"[{app.app_key}] play: {st.total} reviews stored, oldest {db.as_utc(st.oldest_at):%Y-%m-%d}")
                if page.token is None or enough():
                    break
    except KeyboardInterrupt:
        res.status, res.message = "partial", "interrupted by user — re-run to resume"
        _log_run(res, started)
        raise
    except Exception as exc:  # noqa: BLE001
        res.status, res.message = "partial", f"{type(exc).__name__}: {exc} — re-run to resume"
        log.exception("Play collection failed for %s", app.app_key)
    _log_run(res, started)
    return res


def collect_apple(app: Any, progress: Progress = print) -> CollectResult:
    res = CollectResult(app.app_key, "apple")
    started = db.utcnow()
    if not app.apple_id:
        res.status, res.message = "skipped", "no App Store id"
        _log_run(res, started)
        return res
    try:
        meta = appstore.lookup(app.apple_id, app.country)
        if meta is None:
            res.status, res.message = "failed", f"App Store id {app.apple_id} not found in '{app.country}'"
            _log_run(res, started)
            return res
        items, pages, retries = appstore.fetch_reviews(app.apple_id, app.country, pause_s=get_settings().request_pause_s)
        res.pages, res.retries, res.fetched = pages, retries, len(items)
        fetched_at = db.utcnow()
        rows = [{
            "review_id": f"apple:{it['id']}", "app_key": app.app_key, "store": "apple", "rating": it["rating"],
            "title": it["title"], "text": it["text"], "thumbs_up": it["votes"], "app_version": it["version"],
            "created_at": it["created_at"], "reply_text": None, "replied_at": None,
            "author_hash": _author_hash(app.app_key, it["author"]), "country": app.country,
            "lang_requested": None, "fetched_at": fetched_at,
        } for it in items if it.get("id") and it.get("created_at")]
        with db.connect() as conn:
            conn.execute(db.app_snapshots.insert().values(**appstore.snapshot_row(app.app_key, meta, started)))
            res.inserted = db.upsert(conn, db.reviews, rows, ["review_id"], update=True)
            _refresh_state(conn, app.app_key, "apple", exhausted=True)
        progress(f"[{app.app_key}] apple: {res.fetched} recent reviews (+{res.inserted} new)")
    except Exception as exc:  # noqa: BLE001
        res.status, res.message = "partial", f"{type(exc).__name__}: {exc}"
        log.exception("Apple collection failed for %s", app.app_key)
    _log_run(res, started)
    return res


def _log_run(res: CollectResult, started: datetime) -> None:
    with db.connect() as conn:
        conn.execute(db.collection_runs.insert().values(
            app_key=res.app_key, store=res.store, started_at=started, finished_at=db.utcnow(), pages=res.pages,
            fetched=res.fetched, inserted=res.inserted, retries=res.retries, status=res.status, message=res.message))


def collect(app_keys: list[str] | None = None, *, stores=("play", "apple"), max_reviews: int | None = None,
            min_history_days: int | None = None, hard_cap: int | None = None,
            progress: Progress = print) -> list[CollectResult]:
    defaults, _ = load_app_catalogue()
    max_reviews = max_reviews or int(defaults.get("max_reviews", 60000))
    min_history_days = min_history_days if min_history_days is not None else int(defaults.get("min_history_days", 120))
    hard_cap = hard_cap or int(defaults.get("hard_cap", 150000))
    hard_cap = max(hard_cap, max_reviews)
    with db.connect() as conn:
        q = select(db.apps)
        if app_keys:
            q = q.where(db.apps.c.app_key.in_(app_keys))
        targets = list(conn.execute(q.order_by(db.apps.c.app_key)))
    missing = set(app_keys or []) - {t.app_key for t in targets}
    if missing:
        raise ValueError(f"Unknown app key(s): {', '.join(sorted(missing))}. Run `python -m basis init` or `add` first.")
    results = []
    for app in targets:
        progress(f"=== {app.name} ({app.app_key})")
        notes = app.resolver_notes or {}
        if (notes.get("web") or {}).get("sources"):
            from .web import collect as collect_web
            results.append(collect_web(app, max_items=min(max_reviews, hard_cap),
                                       min_history_days=max(min_history_days, 365), progress=progress))
            if not (app.play_id or app.apple_id or notes.get("github") or notes.get("csv")):
                continue
        if notes.get("github"):
            from .sources import collect_github
            results.append(collect_github(app, max_items=min(max_reviews, hard_cap),
                                          min_history_days=max(min_history_days, 365), progress=progress))
            continue
        if notes.get("csv"):
            from pathlib import Path

            from .sources import import_table
            for f in (notes["csv"].get("files") or []):
                p = Path(f["path"])
                if not p.exists():
                    progress(f"[{app.app_key}] csv: {f.get('filename')} is missing from data/uploads, skipped")
                    continue
                r = import_table(app.app_key, p.read_text(encoding="utf-8"), f.get("filename") or p.name,
                                 f.get("mapping") or {}, progress=progress)
                results.append(CollectResult(app.app_key, "csv", fetched=r["rows"], inserted=r["new"],
                                             extra=r))
            continue
        if "apple" in stores and app.apple_id:
            results.append(collect_apple(app, progress))
        if "play" in stores and app.play_id:
            results.append(collect_play(app, max_reviews=max_reviews, min_history_days=min_history_days,
                                        hard_cap=hard_cap, progress=progress))
    return results
