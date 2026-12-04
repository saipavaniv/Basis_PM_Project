"""Projects: one per app. Discovery (name or store link → verified app), creation, listing, global search."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select, update

from .. import db
from ..evidence.engine import load_latest
from ..jsonutil import jsonable
from . import context


def preview(query: str, country: str = "in", lang: str = "en") -> dict[str, Any]:
    """Resolve what the person typed to store listings, with enough detail to verify it's the right app."""
    from ..collect import appstore, play
    from ..collect.resolver import resolve
    query = (query or "").strip()
    if len(query) < 2:
        raise ValueError("Type an app name, a Google Play or App Store link, the company's website, or a GitHub repo.")
    from ..collect.sources import GitHubError, github_details, parse_github
    gh = parse_github(query)
    if gh and ("github" in query.lower() or "/" in query):
        try:
            d = github_details(*gh)
        except GitHubError as exc:
            if "github" in query.lower():
                raise ValueError(str(exc)) from exc
            d = None                                   # "owner/repo"-looking text that isn't a repo → try the stores
        if d:
            return jsonable({"kind": "github", "name": d["full_name"], "github": d, "play": None, "apple": None,
                             "notes": [] if d["has_issues"] else ["This repository has issues turned off."],
                             "suggested_key": slug(d["repo"]), "exists": _exists_github(d["owner"], d["repo"]),
                             "alternatives": [], "country": country, "lang": lang})
    res = resolve(query, country=country, lang=lang)
    out = {**res.to_dict(), "play": None, "apple": None, "country": country, "lang": lang}
    if res.play_id:
        d = play.app_details(res.play_id, country, lang) or {}
        out["play"] = {"id": res.play_id, "title": d.get("title"), "developer": d.get("developer"), "icon": d.get("icon"),
                       "score": d.get("score"), "ratings": d.get("ratings"), "reviews": d.get("reviews"),
                       "installs": d.get("installs"), "genre": d.get("genre"), "version": d.get("version"),
                       "updated": d.get("lastUpdatedOn"), "url": d.get("url"), "confidence": res.play_confidence}
    if res.apple_id:
        d = appstore.lookup(res.apple_id, country) or {}
        out["apple"] = {"id": res.apple_id, "title": d.get("trackName"), "developer": d.get("sellerName"),
                        "icon": d.get("artworkUrl100"), "score": d.get("averageUserRating"),
                        "ratings": d.get("userRatingCount"), "genre": d.get("primaryGenreName"),
                        "version": d.get("version"), "url": d.get("trackViewUrl"), "confidence": res.apple_confidence}
    out["suggested_key"] = slug(res.name or query)
    out["exists"] = _exists(res.play_id, res.apple_id)
    return jsonable(out)


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s[:40] or "app"


def _exists(play_id: str | None, apple_id: str | None) -> str | None:
    if not play_id and not apple_id:
        return None
    a = db.apps.c
    conds = []
    if play_id:
        conds.append(a.play_id == play_id)
    if apple_id:
        conds.append(a.apple_id == apple_id)
    from sqlalchemy import or_
    with db.connect() as conn:
        row = conn.execute(select(a.app_key).where(or_(*conds))).first()
    return row.app_key if row else None


def _exists_github(owner: str, repo: str) -> str | None:
    with db.connect() as conn:
        for k, notes in conn.execute(select(db.apps.c.app_key, db.apps.c.resolver_notes)):
            gh = (notes or {}).get("github") or {}
            if gh.get("owner", "").lower() == owner.lower() and gh.get("repo", "").lower() == repo.lower():
                return k
    return None


def _save_upload(key: str, upload: dict[str, Any]) -> dict[str, Any]:
    """Keep the uploaded file next to the data, so re-analysis re-imports exactly the same rows."""
    from ..config import get_settings
    from ..collect.sources import inspect_table
    filename = re.sub(r"[^\w.\-]+", "_", upload.get("filename") or "feedback.csv")[:80]
    content = upload.get("content") or ""
    if not content.strip():
        raise ValueError("The uploaded file is empty.")
    mapping = upload.get("mapping") or inspect_table(content, filename)["mapping"]
    folder = get_settings().data_dir / "uploads" / key
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{db.utcnow():%Y%m%d%H%M%S}_{filename}"
    path.write_text(content, encoding="utf-8")
    return {"path": str(path), "filename": filename, "mapping": mapping, "added_at": db.utcnow().isoformat()}


def add_upload(app_key: str, upload: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    from ..auth import log_activity
    with db.connect() as conn:
        row = conn.execute(select(db.apps).where(db.apps.c.app_key == app_key)).mappings().first()
        if row is None:
            raise context.NotFound(f"No project '{app_key}'")
        notes = dict(row["resolver_notes"] or {})
        if not notes.get("csv"):
            raise ValueError("Files can only be added to a project created from a file upload.")
        entry = _save_upload(app_key, upload)
        notes["csv"] = {"files": list((notes.get("csv") or {}).get("files") or []) + [entry]}
        conn.execute(update(db.apps).where(db.apps.c.app_key == app_key).values(resolver_notes=notes,
                                                                                updated_at=db.utcnow()))
    log_activity(user_id, app_key, "project", f"Added {entry['filename']}")
    return {"app_key": app_key, "file": entry["filename"]}


def _web_source(x: dict[str, Any]) -> dict[str, Any]:
    """Re-check a link on the server (never trust the browser's idea of what kind of source it is)."""
    from ..collect import web
    try:
        src = web.detect(x.get("url") or "")
    except web.WebError as exc:
        raise ValueError(str(exc)) from exc
    return {"kind": src.kind, "url": src.url, "label": src.label, "params": src.params, "added_at": db.utcnow().isoformat()}


def add_web_source(app_key: str, url: str, user_id: int | None) -> dict[str, Any]:
    """Attach a community, forum, feed or review page to any project (an app's subreddit next to its store reviews)."""
    from ..auth import log_activity
    entry = _web_source({"url": url})
    with db.connect() as conn:
        row = conn.execute(select(db.apps).where(db.apps.c.app_key == app_key)).mappings().first()
        if row is None:
            raise context.NotFound(f"No project '{app_key}'")
        notes = dict(row["resolver_notes"] or {})
        srcs = list((notes.get("web") or {}).get("sources") or [])
        if any(s["url"] == entry["url"] for s in srcs):
            raise ValueError("This link is already a source of the project.")
        notes["web"] = {"sources": srcs + [entry]}
        conn.execute(update(db.apps).where(db.apps.c.app_key == app_key).values(resolver_notes=notes,
                                                                                updated_at=db.utcnow()))
    log_activity(user_id, app_key, "project", f"Added source {entry['label']}")
    return {"app_key": app_key, "source": {k: entry[k] for k in ("kind", "url", "label")}}


def remove_web_source(app_key: str, url: str, user_id: int | None) -> dict[str, Any]:
    from ..auth import log_activity
    with db.connect() as conn:
        row = conn.execute(select(db.apps).where(db.apps.c.app_key == app_key)).mappings().first()
        if row is None:
            raise context.NotFound(f"No project '{app_key}'")
        notes = dict(row["resolver_notes"] or {})
        srcs = [s for s in (notes.get("web") or {}).get("sources") or [] if s["url"] != url]
        if not srcs and not (row["play_id"] or row["apple_id"] or notes.get("github") or notes.get("csv")):
            raise ValueError("This is the project's only source. Add another before removing it.")
        notes["web"] = {"sources": srcs}
        conn.execute(update(db.apps).where(db.apps.c.app_key == app_key).values(resolver_notes=notes,
                                                                                updated_at=db.utcnow()))
    log_activity(user_id, app_key, "project", "Removed a web source")
    return {"app_key": app_key}


def create(payload: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    from ..auth import log_activity
    name = (payload.get("name") or "").strip()
    kind = payload.get("source") or "store"
    play_id, apple_id = payload.get("play_id") or None, payload.get("apple_id") or None
    if not name:
        raise ValueError("Give the project a name.")
    notes: dict[str, Any] = {"icon": payload.get("icon"), "created_by": user_id}
    if kind == "github":
        gh = payload.get("github") or {}
        if not gh.get("owner") or not gh.get("repo"):
            raise ValueError("Pick a GitHub repository.")
        existing = _exists_github(gh["owner"], gh["repo"])
        if existing:
            raise ValueError(f"This repository already has a project: '{existing}'.")
        notes["github"] = {"owner": gh["owner"], "repo": gh["repo"]}
        play_id = apple_id = None
    elif kind == "web":
        srcs = payload.get("web") or []
        if not srcs:
            raise ValueError("Add at least one website, forum or community link.")
        notes["web"] = {"sources": [_web_source(x) for x in srcs]}
        play_id = apple_id = None
    elif kind == "csv":
        if not payload.get("upload"):
            raise ValueError("Upload a CSV or JSON file of feedback.")
        play_id = apple_id = None
    else:
        if not play_id and not apple_id:
            raise ValueError("Pick at least one store listing (Google Play or App Store).")
        existing = _exists(play_id, apple_id)
        if existing:
            raise ValueError(f"This app already has a project: '{existing}'.")
    key = slug(payload.get("key") or name)
    with db.connect() as conn:
        base, n = key, 2
        while conn.execute(select(db.apps.c.app_key).where(db.apps.c.app_key == key)).first():
            key, n = f"{base}_{n}", n + 1
        now = db.utcnow()
        if kind == "csv":
            notes["csv"] = {"files": [_save_upload(key, payload["upload"])]}
        conn.execute(db.apps.insert().values(
            app_key=key, name=name[:200], category=payload.get("category"), play_id=play_id, apple_id=apple_id,
            country=payload.get("country") or "in", lang=payload.get("lang") or "en", holdout=False,
            website=payload.get("website"), source={"github": "github", "csv": "csv", "web": "web"}.get(kind, "workspace"),
            resolver_notes=notes, created_at=now, updated_at=now))
    forget_counts()
    log_activity(user_id, key, "project", f"Created project {name}")
    return {"app_key": key, "name": name}


_count_cache: dict[str, Any] = {"at": 0.0, "data": None}


def _review_counts(app_key: str | None = None) -> dict[str, tuple[int, Any, Any]]:
    """Reviews per project (count, first, last). The all-projects version is cached for 15 s: with a few
    million reviews the GROUP BY is the most expensive query the sidebar makes."""
    import time
    r = db.reviews.c
    q = select(r.app_key, func.count(), func.min(r.created_at), func.max(r.created_at))
    if app_key is not None:
        with db.connect() as conn:
            return {k: (n, lo, hi) for k, n, lo, hi in conn.execute(q.where(r.app_key == app_key).group_by(r.app_key))}
    url = str(db.get_engine().url)
    if _count_cache["data"] is not None and _count_cache.get("url") == url and time.time() - _count_cache["at"] < 15:
        return _count_cache["data"]
    with db.connect() as conn:
        data = {k: (n, lo, hi) for k, n, lo, hi in conn.execute(q.group_by(r.app_key))}
    _count_cache.update(at=time.time(), data=data, url=url)
    return data


def forget_counts() -> None:
    _count_cache["data"] = None


def list_projects(app_key: str | None = None) -> list[dict[str, Any]]:
    with db.connect() as conn:
        q = select(db.apps).order_by(db.apps.c.name)
        if app_key is not None:
            q = q.where(db.apps.c.app_key == app_key)
        apps = conn.execute(q).mappings().all()
        jobs = {}
        for row in conn.execute(select(db.jobs.c.job_id, db.jobs.c.params, db.jobs.c.status, db.jobs.c.progress,
                                       db.jobs.c.message).where(db.jobs.c.kind == "analyze")
                                .order_by(db.jobs.c.created_at.desc()).limit(200)):
            k = (row.params or {}).get("app_key")
            if k and k not in jobs:
                jobs[k] = {"job_id": row.job_id, "status": row.status, "progress": row.progress, "message": row.message}
    running = any(j["status"] in ("queued", "running") for j in jobs.values())
    if app_key is not None:
        counts = _review_counts(app_key)
    else:
        counts = _fresh_counts() if running else _review_counts()
    bt = {}
    for split in ("dev", "holdout"):
        b = context.backtest_meta(split)
        if b:
            for k, v in b.get("per_app", {}).items():
                bt[k] = {"pus": v["pus"], "split": split}
    out = []
    for x in apps:
        n, lo, hi = counts.get(x["app_key"], (0, None, None))
        ev = context.evidence_meta(x["app_key"]) if n else None
        notes = x["resolver_notes"] or {}
        out.append({
            "app_key": x["app_key"], "name": x["name"], "category": x["category"], "holdout": bool(x["holdout"]),
            "play_id": x["play_id"], "apple_id": x["apple_id"], "icon": notes.get("icon"),
            "source": ("github" if notes.get("github") else "csv" if notes.get("csv") else
                       "store" if (x["play_id"] or x["apple_id"]) else "web" if notes.get("web") else "store"),
            "github": notes.get("github"),
            "web": [{"kind": w["kind"], "url": w["url"], "label": w.get("label")}
                    for w in (notes.get("web") or {}).get("sources", [])],
            "reviews": int(n), "first_review": lo, "last_review": hi, "created_at": x["created_at"],
            "status": "analysed" if ev else ("collected" if n else "empty"),
            "issues": ev["summary"]["issues"] if ev else None, "alerts": ev["summary"]["alerts"] if ev else None,
            "tiers": ev["summary"]["tiers"] if ev else None, "as_of": ev["as_of"] if ev else None,
            "top": ev["summary"]["top"][:3] if ev else [], "score": bt.get(x["app_key"]), "job": jobs.get(x["app_key"]),
        })
    return jsonable(out)


def _fresh_counts() -> dict[str, tuple[int, Any, Any]]:
    """While a collection is running the counts move; refresh them (cached for 3 s only)."""
    import time
    if (_count_cache["data"] is not None and _count_cache.get("url") == str(db.get_engine().url)
            and time.time() - _count_cache["at"] < 3):
        return _count_cache["data"]
    forget_counts()
    return _review_counts()


def project(app_key: str) -> dict[str, Any]:
    p = next(iter(list_projects(app_key)), None)
    if p is None:
        raise context.NotFound(f"No project '{app_key}'")
    return p


def search(q: str, limit: int = 8) -> dict[str, Any]:
    """Global search across projects, problems, hypotheses and decisions."""
    q = (q or "").strip().lower()
    if len(q) < 2:
        return {"projects": [], "issues": [], "hypotheses": [], "decisions": []}
    projects = [p for p in list_projects() if q in p["name"].lower() or q in p["app_key"]][:limit]
    issues = []
    with db.connect() as conn:
        keys = [r[0] for r in conn.execute(select(db.apps.c.app_key))]
    for k in keys:
        try:
            ev = context.evidence(k)
        except context.NoAnalysis:
            ev = None
        if not ev:
            continue
        for v in ev["issues"].values():
            hay = " ".join([v.get("title") or ""] + list(v.get("keywords") or [])).lower()
            if q in hay:
                issues.append({"app_key": k, "issue_id": v["issue_id"], "title": v["title"], "tier": v["tier"],
                               "priority": v["priority"]["score"]})
    issues.sort(key=lambda x: -x["priority"])
    h, d = db.hypotheses.c, db.decisions.c
    with db.connect() as conn:
        hyps = [dict(r._mapping) for r in conn.execute(select(h.id, h.app_key, h.text, h.verdict)
                                                      .where(func.lower(h.text).contains(q)).limit(limit))]
        decs = [dict(r._mapping) for r in conn.execute(select(d.id, d.app_key, d.decision, d.status, d.issue_title)
                                                      .where(func.lower(d.decision).contains(q)).limit(limit))]
    return jsonable({"projects": projects, "issues": issues[:limit], "hypotheses": hyps, "decisions": decs})
