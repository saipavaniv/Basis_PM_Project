"""Read-side services for the API (no HTTP here, so they are easy to test and reuse)."""
from __future__ import annotations

import json
import logging
import re
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select

from .. import db
from ..config import get_settings
from ..evidence.claims import _numbers
from ..evidence.data import latest_run_id
from ..evidence.engine import load_latest
from ..jsonutil import jsonable

log = logging.getLogger(__name__)


from ..workbench.context import NotFound  # noqa: E402,F401  (one NotFound for the whole API)


# --------------------------------------------------------------------------- apps
def list_apps() -> list[dict[str, Any]]:
    with db.connect() as conn:
        apps = conn.execute(select(db.apps).order_by(db.apps.c.app_key)).mappings().all()
        counts = {r[0]: (r[1], r[2], r[3]) for r in conn.execute(
            select(db.reviews.c.app_key, func.count(), func.min(db.reviews.c.created_at), func.max(db.reviews.c.created_at))
            .group_by(db.reviews.c.app_key))}
        scores = _latest_store_scores(conn)
    out = []
    for a in apps:
        n, first, last = counts.get(a["app_key"], (0, None, None))
        ev = load_latest(a["app_key"]) if n else None
        out.append({
            "app_key": a["app_key"], "name": a["name"], "category": a["category"], "holdout": bool(a["holdout"]),
            "play_id": a["play_id"], "apple_id": a["apple_id"], "reviews": int(n),
            "first_review": first, "last_review": last, "store": scores.get(a["app_key"]),
            "status": "analyzed" if ev else ("collected" if n else "new"),
            "summary": ev.get("summary") if ev else None,
        })
    return jsonable(out)


def _latest_store_scores(conn) -> dict[str, dict]:
    s = db.app_snapshots.c
    latest = select(s.app_key, s.store, func.max(s.fetched_at).label("f")).group_by(s.app_key, s.store).subquery()
    rows = conn.execute(select(s.app_key, s.store, s.score, s.ratings_count, s.installs_label, s.version, s.title)
                        .join(latest, (latest.c.app_key == s.app_key) & (latest.c.store == s.store)
                              & (latest.c.f == s.fetched_at))).all()
    out: dict[str, dict] = {}
    for r in rows:
        out.setdefault(r.app_key, {})[r.store] = {"score": r.score, "ratings": r.ratings_count,
                                                  "installs": r.installs_label, "version": r.version}
    return out


def app_detail(app_key: str) -> dict[str, Any]:
    with db.connect() as conn:
        a = conn.execute(select(db.apps).where(db.apps.c.app_key == app_key)).mappings().first()
        if not a:
            raise NotFound(f"Unknown app '{app_key}'")
        r, c = db.reviews.c, db.clean_reviews.c
        by_store = {row[0]: row[1] for row in conn.execute(
            select(r.store, func.count()).where(r.app_key == app_key).group_by(r.store))}
        by_rating = {int(row[0]): row[1] for row in conn.execute(
            select(r.rating, func.count()).where(r.app_key == app_key).group_by(r.rating))}
        langs = {row[0] or "und": row[1] for row in conn.execute(
            select(c.lang, func.count()).where(c.app_key == app_key).where(c.keep.is_(True)).group_by(c.lang)
            .order_by(func.count().desc()).limit(12))}
        kept = conn.execute(select(func.count()).where(c.app_key == app_key).where(c.keep.is_(True))).scalar()
        run = conn.execute(select(db.understanding_runs).where(db.understanding_runs.c.app_key == app_key)
                           .order_by(db.understanding_runs.c.created_at.desc()).limit(1)).mappings().first()
        scores = _latest_store_scores(conn).get(app_key)
    ev = load_latest(app_key)
    return jsonable({"app": dict(a), "reviews_by_store": by_store, "reviews_by_rating": by_rating,
                     "kept": kept, "languages": langs, "store": scores,
                     "understanding": {"run_id": run["run_id"], "created_at": run["created_at"],
                                       "metrics": run["metrics"]} if run else None,
                     "evidence": {"evidence_id": ev["evidence_id"], "as_of": ev["as_of"], "summary": ev["summary"]}
                     if ev else None})


def _evidence(app_key: str) -> dict[str, Any]:
    from ..workbench import context
    return context.evidence(app_key)


def overview(app_key: str) -> dict[str, Any]:
    ev = _evidence(app_key)
    top = [issue_card(ev["issues"][str(i)]) for i in ev["ranking"][:10]]
    return {"app": app_key, "app_name": ev.get("app_name"), "as_of": ev["as_of"], "weeks": ev["weeks"],
            "series": ev["app_level"]["series"], "change_points": ev["app_level"]["change_points"],
            "mean_rating": ev["app_level"]["mean_rating"], "reviews_total": ev["app_level"]["reviews_total"],
            "complaints_total": ev["app_level"]["complaints_total"], "alerts": ev["alerts"], "top_issues": top,
            "brief": ev.get("brief"), "summary": ev["summary"], "run_id": ev["run_id"],
            "evidence_id": ev["evidence_id"], "recipe_hash": ev.get("recipe_hash"),
            "release_markers": [{"version": t["version"], "released": t["released"]} for t in ev["versions"]["timeline"]],
            "versions": {"timeline": ev["versions"]["timeline"][-20:],
                         "flagged": [q for q in ev["versions"]["version_quality"] if q.get("flag")][-10:]}}


def issue_card(v: dict[str, Any]) -> dict[str, Any]:
    tr = v["trend"]
    return {"issue_id": v["issue_id"], "title": v["title"], "category": v.get("category"), "tier": v["tier"],
            "rank": v.get("rank"), "priority": v["priority"]["score"], "priority_parts": v["priority"],
            "share_recent": v["share_recent"], "share_recent_ci": v["share_recent_ci"], "total": v["total"],
            "growth_per_week": tr["growth"], "trend_p": tr["p"], "severity": v["severity"],
            "drag": (v.get("impact") or {}).get("drag"), "alert": bool(v.get("alert") and v["alert"].get("fired")),
            "spark": v["series"]["share"][-16:], "keywords": v.get("keywords"), "coherence": v.get("coherence"),
            "auto_title": v.get("auto_title"), "k_recent": v["k_recent"], "n_recent": v["n_recent"],
            "drag_ci": (v.get("impact") or {}).get("drag_ci"),
            "change_points": len(v.get("change_points") or []),
            "regressions": [r["version"] for r in v["versions"]["regressions"]]}


def list_issues(app_key: str, sort: str = "priority", tier: str | None = None, q: str | None = None,
                category: str | None = None) -> list[dict[str, Any]]:
    ev = _evidence(app_key)
    cards = [issue_card(v) for v in ev["issues"].values()]
    if tier:
        cards = [c for c in cards if c["tier"] == tier.upper()]
    if category:
        cards = [c for c in cards if c["category"] == category]
    if q:
        ql = q.lower()
        cards = [c for c in cards if ql in (c["title"] or "").lower() or any(ql in k.lower() for k in c["keywords"] or [])]
    key = {"priority": lambda c: -c["priority"], "share": lambda c: -c["share_recent"],
           "growth": lambda c: -c["growth_per_week"], "drag": lambda c: -(c["drag"] or 0),
           "severity": lambda c: -c["severity"]}.get(sort)
    if key is None:
        raise ValueError(f"sort must be one of priority, share, growth, drag, severity")
    return sorted(cards, key=key)


def issue_detail(app_key: str, issue_id: int) -> dict[str, Any]:
    ev = _evidence(app_key)
    v = ev["issues"].get(str(issue_id))
    if v is None:
        raise NotFound(f"Issue {issue_id} not found for '{app_key}'")
    reps = reviews_by_ids(v.get("representative_ids") or [])
    rc = next((r for r in ev.get("root_causes", []) if v.get("root_cause_id") is not None
               and r["root_cause_id"] == v["root_cause_id"]), None)
    return {**v, "weeks": ev["weeks"], "examples": reps, "root_cause": rc, "card": issue_card(v)}


def reviews_by_ids(ids: list[str]) -> list[dict[str, Any]]:
    if not ids:
        return []
    r, c = db.reviews.c, db.clean_reviews.c
    with db.connect() as conn:
        rows = conn.execute(select(r.review_id, r.store, r.rating, r.created_at, r.app_version, r.thumbs_up,
                                   c.text_clean, c.lang)
                            .join(db.clean_reviews, c.review_id == r.review_id).where(r.review_id.in_(ids))).mappings().all()
    order = {k: i for i, k in enumerate(ids)}
    return jsonable(sorted([dict(x) for x in rows], key=lambda x: order.get(x["review_id"], 0)))


def issue_reviews(app_key: str, issue_id: int, limit: int = 50, offset: int = 0, lang: str | None = None,
                  rating: int | None = None, sort: str = "recent") -> dict[str, Any]:
    run_id = latest_run_id(app_key)
    if not run_id:
        raise NotFound(f"No understanding run for '{app_key}'")
    a, r, c = db.issue_assignments.c, db.reviews.c, db.clean_reviews.c
    q = (select(r.review_id, r.store, r.rating, r.created_at, r.app_version, r.thumbs_up, c.text_clean, c.lang,
                a.similarity)
         .join(db.issue_assignments, a.review_id == r.review_id)
         .join(db.clean_reviews, c.review_id == r.review_id)
         .where(a.run_id == run_id).where(a.issue_id == issue_id))
    if lang:
        q = q.where(c.lang == lang)
    if rating:
        q = q.where(r.rating == rating)
    order = {"recent": r.created_at.desc(), "helpful": r.thumbs_up.desc(), "typical": a.similarity.desc()}.get(sort)
    if order is None:
        raise ValueError("sort must be recent, helpful or typical")
    with db.connect() as conn:
        total = conn.execute(select(func.count()).select_from(q.subquery())).scalar()
        rows = conn.execute(q.order_by(order).limit(limit).offset(offset)).mappings().all()
    return jsonable({"total": total, "limit": limit, "offset": offset, "items": [dict(x) for x in rows]})


def versions(app_key: str) -> dict[str, Any]:
    return _evidence(app_key)["versions"]


def alerts(app_key: str) -> list[dict[str, Any]]:
    return _evidence(app_key)["alerts"]


def root_causes(app_key: str) -> list[dict[str, Any]]:
    return _evidence(app_key).get("root_causes", [])


# --------------------------------------------------------------------------- semantic search
_index_lock = threading.Lock()
_indexes: dict[str, tuple[float, list[str], np.ndarray]] = {}


@lru_cache(maxsize=1)
def _embedder():
    from ..understand.embed import get_embedder
    return get_embedder()


def _index(app_key: str) -> tuple[list[str], np.ndarray] | None:
    from ..workbench.context import _embedding_file
    path = _embedding_file(app_key)
    if path is None:
        return None
    mtime = path.stat().st_mtime
    with _index_lock:
        hit = _indexes.get(app_key)
        if hit and hit[0] == mtime:
            return hit[1], hit[2]
        z = np.load(path, allow_pickle=False)
        ids = [k.split("|", 1)[0] for k in z["keys"].tolist()]
        vecs = z["vecs"].astype(np.float32)
        _indexes[app_key] = (mtime, ids, vecs)
        return ids, vecs


def search(app_key: str, q: str, k: int = 20) -> dict[str, Any]:
    q = (q or "").strip()
    if len(q) < 2:
        raise ValueError("query too short")
    from ..workbench.matching import embed_query
    idx = _index(app_key)
    qv = embed_query(q) if idx is not None else None
    if idx is None or qv is None:                       # no embeddings / model → keyword search
        r, c = db.reviews.c, db.clean_reviews.c
        with db.connect() as conn:
            rows = conn.execute(select(r.review_id).join(db.clean_reviews, c.review_id == r.review_id)
                                .where(r.app_key == app_key).where(c.text_clean.ilike(f"%{q}%"))
                                .order_by(r.created_at.desc()).limit(k)).all()
        hits = [(x[0], None) for x in rows]
        mode = "keyword"
    else:
        ids, vecs = idx
        sims = vecs @ qv
        top = np.argsort(-sims)[: k * 3]
        seen, hits = set(), []
        for j in top:
            if ids[j] not in seen:
                seen.add(ids[j])
                hits.append((ids[j], float(sims[j])))
            if len(hits) >= k:
                break
        mode = "semantic"
    from ..workbench.reviews import cards
    items = cards([h for h, _ in hits], app_key)
    sim = dict(hits)
    labels = _labels(app_key, [x["review_id"] for x in items])
    ev = load_latest(app_key) or {"issues": {}}
    for x in items:
        x["similarity"] = sim.get(x["review_id"])
        iid = labels.get(x["review_id"])
        x["issue_id"] = iid
        x["issue_title"] = ev["issues"].get(str(iid), {}).get("title") if iid is not None and iid >= 0 else None
    return {"query": q, "mode": mode, "items": items}


def _labels(app_key: str, ids: list[str]) -> dict[str, int]:
    run_id = latest_run_id(app_key)
    if not run_id or not ids:
        return {}
    a = db.issue_assignments.c
    with db.connect() as conn:
        return {r[0]: r[1] for r in conn.execute(select(a.review_id, a.issue_id).where(a.run_id == run_id)
                                                  .where(a.review_id.in_(ids)))}


# --------------------------------------------------------------------------- ask (grounded Q&A)
ASK_SYSTEM = ("You are Basis, a product-intelligence analyst. Answer ONLY from the evidence provided. "
              "Cite issues as [#id]. If the evidence does not answer the question, say so.")
ASK_PROMPT = """App: {app}
Question: {question}

Evidence (statistically verified):
{facts}

Example user complaints:
{examples}

Answer in 3-6 sentences for a product manager. Use only numbers that appear in the evidence."""


def ask(app_key: str, question: str) -> dict[str, Any]:
    from ..llm import LLMError, get_llm
    ev = _evidence(app_key)
    hits = search(app_key, question, k=40)["items"]
    weight: dict[int, float] = {}
    for h in hits:
        if h.get("issue_id") is not None and h["issue_id"] >= 0:
            weight[h["issue_id"]] = weight.get(h["issue_id"], 0.0) + (h.get("similarity") or 0.5)
    issues = [i for i, _ in sorted(weight.items(), key=lambda kv: -kv[1])][:3] or ev["ranking"][:3]
    facts, cited = [], []
    for i in issues:
        v = ev["issues"].get(str(i))
        if not v:
            continue
        cited.append(issue_card(v))
        facts.append(f"[#{i}] {v['title']} (priority {v['priority']['score']:.0f}/100, {v['tier']})\n" +
                     "\n".join(f"  - {c['text']}" for c in v["claims"]))
    examples = "\n".join(f"- ({str(h['rating']) + '★' if h.get('rating') else 'unrated'}, {str(h['created_at'])[:10]}) {(h.get('text_clean') or '')[:200]}"
                         for h in hits[:8])
    model = None
    try:
        model = get_llm("auto")  # noqa: F841
    except LLMError:
        model = None
    answer, grounded = None, None
    if model is not None and facts:
        try:
            text = model.complete(ASK_PROMPT.format(app=ev.get("app_name", app_key), question=question,
                                                    facts="\n".join(facts), examples=examples),
                                  system=ASK_SYSTEM, max_tokens=500)
            allowed = _numbers("\n".join(facts)) | {str(n) for n in range(11)}
            unknown = _numbers(text) - allowed - {str(i) for i in issues}
            grounded = not unknown
            answer = text.strip() if grounded else None
        except LLMError as exc:
            log.warning("ask: LLM failed: %s", exc)
    if answer is None:
        answer = ("Most related problems: " + "; ".join(f"[#{c['issue_id']}] {c['title']} — {c['share_recent']:.1%} of "
                                                       f"recent complaints, priority {c['priority']:.0f}"
                                                       for c in cited)) if cited else "No matching evidence."
    return jsonable({"question": question, "answer": answer, "grounded": grounded,
                     "mode": "llm" if grounded else "evidence", "issues": cited, "examples": hits[:8]})


# --------------------------------------------------------------------------- lab (Phases 5–6)
def research_state() -> dict[str, Any]:
    from .. import recipe as recipes
    from ..research.loop import best_experiment, history
    hist = history()
    best = best_experiment()
    final_p = get_settings().research_dir / "final.json"
    return jsonable({
        "experiments": [{k: h[k] for k in ("exp_id", "parent_id", "status", "pus", "ci_low", "ci_high", "delta",
                                          "p_improve", "proposer", "description", "changes", "seconds", "created_at")}
                        for h in hist],
        "best": {"exp_id": best["exp_id"], "pus": best["pus"], "recipe": best["recipe"]} if best else None,
        "baseline": next(({"exp_id": h["exp_id"], "pus": h["pus"], "recipe": h["recipe"]} for h in hist
                          if h["status"] == "baseline"), None),
        "current_recipe": recipes.load(),
        "final": json.loads(final_p.read_text(encoding="utf-8")) if final_p.exists() else None,
    })


def recipe_space() -> dict[str, Any]:
    from .. import recipe as recipes
    return {"recipe": recipes.load(), "space": {p: {"kind": k.kind, "low": k.low, "high": k.high, "step": k.step,
                                                    "choices": list(k.choices), "slow": k.slow, "doc": k.doc}
                                                for p, k in recipes.SPACE.items()}}


def health() -> dict[str, Any]:
    from .. import __version__
    s = get_settings()
    try:
        with db.connect() as conn:
            apps = conn.execute(select(func.count()).select_from(db.apps)).scalar()
            reviews = conn.execute(select(func.count()).select_from(db.reviews)).scalar()
        ok = True
    except Exception as exc:  # pragma: no cover
        log.error("health: %s", exc)
        apps = reviews = None
        ok = False
    from ..llm import llm_status
    try:
        st = llm_status()
    except Exception as exc:  # pragma: no cover
        st = {"name": None, "reason": str(exc)}
    llm, llm_reason = st.get("name"), st.get("reason")
    from ..auth import has_users
    return {"ok": ok, "version": __version__, "database": s.database_url.split("://")[0], "apps": apps,
            "reviews": reviews, "llm": llm, "llm_reason": llm_reason, "embedding_model": s.embedding_model, "needs_setup": not has_users()}
