"""Evidence Inspector: everything behind one issue, plus human corrections.

People can confirm a review belongs to an issue, move it to another (or to a custom issue they create),
or reject it. Labels never silently rewrite the statistics; they are
  1. applied to review lists (a moved review shows up where the person put it, marked as such), and
  2. turned into measurements: per-issue precision with Wilson intervals, and agreement (ARI / NMI)
     between the latest automatic grouping and the groups people formed — so a new analysis run, or a
     Phase 6 experiment, can be checked against human judgement.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select

from .. import db
from ..evidence import stats
from ..evidence.data import latest_run_id
from ..evidence.versions import vkeys
from ..jsonutil import jsonable
from . import context
from .reviews import cards

ACTIONS = ("confirm", "move", "reject")


def inspect(app_key: str, issue_id: int) -> dict[str, Any]:
    ev = context.evidence(app_key)
    v = ev["issues"].get(str(issue_id))
    if v is None:
        raise context.NotFound(f"Issue {issue_id} not found")
    f, meta, run_id = context.frame(app_key)
    members = f[f.issue_id == issue_id]
    n_comp = int(f.is_complaint.sum())
    vk = vkeys(members)
    ver = vk.value_counts()
    # how over-represented is each version, compared with complaints overall?
    all_vk = vkeys(f[f.is_complaint]).value_counts()
    versions = [{"version": k, "count": int(c), "share_of_issue": c / len(members),
                 "rate_in_version": c / all_vk.get(k, c)} for k, c in ver.head(12).items()]
    langs = members.lang.fillna("und").value_counts()
    exp = context.explain_assignments(app_key, members.review_id.tolist())
    margins = sorted(((r, e["margin"]) for r, e in exp.items() if e["margin"] is not None), key=lambda x: x[1])
    ambiguous_ids = [r for r, mg in margins if mg < 0.02][:12]
    related = _nearby_unassigned(app_key, issue_id, 8)
    lim = _limitations(v, members, meta[issue_id], vk)
    return jsonable({
        **{k: v[k] for k in ("issue_id", "title", "category", "share_recent", "share_recent_ci", "k_recent", "n_recent",
                             "share_all", "total", "trend", "change_points", "severity", "severity_text", "impact",
                             "sensitivity", "priority", "series", "versions", "alert", "tier", "rank", "keywords",
                             "coherence", "claims", "symptom", "problem", "user_need")},
        "auto_title": v.get("auto_title"),
        "weeks": ev["weeks"],
        "weekly_complaints": ev["app_level"]["series"]["complaints"],
        "denominators": {"issue_reviews": int(len(members)), "complaints": n_comp,
                         "reviews": int(len(f)), "recent_window_weeks": 4},
        "distributions": {
            "rating": {str(s): int((members.rating == s).sum()) for s in (1, 2, 3)},
            "language": [{"lang": k, "count": int(c)} for k, c in langs.items()],
            "store": {k: int(c) for k, c in members.store.value_counts().items()},
            "version": versions,
            "version_missing": int(vk.isna().sum()),
        },
        "assignment": {
            "threshold": (context.space(app_key).thresholds.get(issue_id) if context.space(app_key) else None),
            "ambiguous": cards(ambiguous_ids, app_key, explain=True),
            "nearby_unassigned": related,
            "explained": context.space(app_key) is not None,
        },
        "examples": cards(v.get("representative_ids") or meta[issue_id].get("representative_ids") or [], app_key, explain=True),
        "labels": label_quality(app_key)["per_issue"].get(str(issue_id)),
        "limitations": lim,
        "run_id": run_id,
    })


def _nearby_unassigned(app_key: str, issue_id: int, k: int) -> list[dict]:
    sp = context.space(app_key)
    if sp is None:
        return []
    j = int(np.searchsorted(sp.issue_ids, issue_id))
    if j >= len(sp.issue_ids) or sp.issue_ids[j] != issue_id:
        return []
    rows = np.where(sp.labels == -1)[0]
    if len(rows) == 0:
        return []
    s = sp.centred[rows] @ sp.centroids[j]
    best = rows[np.argsort(-s)[:k]]
    out = cards([sp.ids[r] for r in best], app_key)
    for c, r in zip(out, best):
        c["similarity_to_issue"] = float(sp.centred[r] @ sp.centroids[j])
        c["threshold"] = sp.thresholds.get(issue_id)
    return out


def _limitations(v: dict, members: pd.DataFrame, meta: dict, vk: pd.Series) -> list[str]:
    out = []
    n = len(members)
    if n < 50:
        out.append(f"Only {n} reviews: percentages have wide intervals.")
    miss = float(vk.isna().mean()) if n else 0
    if miss > 0.1:
        out.append(f"{100 * miss:.0f}% of these reviews have no app version, so the version breakdown covers the rest.")
    if (meta.get("label_source") or "keywords") != "llm":
        out.append("The title is built from keywords (no AI naming was run). Rename it if you know the real problem.")
    if meta.get("general"):
        out.append("Mostly vague dissatisfaction without a specific problem; not actionable on its own.")
    if v.get("coherence") is not None and v["coherence"] < 0.8:
        out.append(f"An AI check found {100 * (1 - v['coherence']):.0f}% of sampled reviews don't fit this issue well.")
    out.append("Change points and version effects are statistical associations, not proof of cause.")
    return out


# --------------------------------------------------------------------------- reviews of an issue (with corrections applied)
def issue_reviews(app_key: str, issue_id: int, *, limit: int = 50, offset: int = 0, sort: str = "typical",
                  rating: int | None = None, lang: str | None = None, version: str | None = None,
                  q: str | None = None, include_moved_in: bool = True) -> dict[str, Any]:
    f, meta, run_id = context.frame(app_key)
    labels = _latest_labels(app_key, run_id)
    moved_out = {r for r, l in labels.items() if l["issue_id"] == issue_id and l["action"] in ("move", "reject")}
    moved_in = {r for r, l in labels.items() if l["action"] == "move" and l.get("target_issue_id") == issue_id}
    m = (f.issue_id == issue_id) & ~f.review_id.isin(moved_out)
    if include_moved_in:
        m |= f.review_id.isin(moved_in)
    sub = f[m]
    if rating:
        sub = sub[sub.rating == rating]
    if lang:
        sub = sub[sub.lang == lang]
    if version:
        sub = sub[sub.app_version.fillna("").str.startswith(version)]
    if q:
        sub = sub[sub.text_clean.fillna("").str.contains(q, case=False, regex=False)]
    key = {"typical": ("similarity", False), "atypical": ("similarity", True), "recent": ("created_at", False),
           "helpful": ("thumbs_up", False)}.get(sort)
    if key is None:
        raise ValueError("sort must be typical, atypical, recent or helpful")
    sub = sub.sort_values(key[0], ascending=key[1], na_position="last")
    page = sub.review_id.iloc[offset:offset + limit].tolist()
    items = cards(page, app_key, explain=True)
    for c in items:
        l = labels.get(c["review_id"])
        c["label"] = l
        c["moved_in"] = c["review_id"] in moved_in
    return jsonable({"total": int(len(sub)), "limit": limit, "offset": offset, "items": items,
                     "corrections": {"moved_out": len(moved_out), "moved_in": len(moved_in)}})


def _latest_labels(app_key: str, run_id: str) -> dict[str, dict]:
    l = db.review_labels.c
    with db.connect() as conn:
        rows = conn.execute(select(db.review_labels).where(l.app_key == app_key).where(l.run_id == run_id)
                            .order_by(l.id)).mappings().all()
    out: dict[str, dict] = {}
    for r in rows:
        out[r["review_id"]] = dict(r)          # latest label per review wins
    return out


def add_labels(app_key: str, issue_id: int, review_ids: list[str], action: str, user_id: int | None,
               target_issue_id: int | None = None, target_custom_id: int | None = None, note: str | None = None) -> dict:
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {ACTIONS}")
    if action == "move" and target_issue_id is None and target_custom_id is None:
        raise ValueError("Choose where to move the reviews.")
    if not review_ids:
        raise ValueError("Select at least one review.")
    f, meta, run_id = context.frame(app_key)
    if target_issue_id is not None and target_issue_id not in meta:
        raise ValueError(f"Issue {target_issue_id} doesn't exist.")
    if target_custom_id is not None:
        with db.connect() as conn:
            if not conn.execute(select(db.custom_issues.c.id).where(db.custom_issues.c.id == target_custom_id)
                                .where(db.custom_issues.c.app_key == app_key)).first():
                raise ValueError("That custom issue doesn't exist.")
    current = f.set_index("review_id").issue_id
    now = db.utcnow()
    rows = []
    for r in review_ids:
        if r not in current.index:
            continue
        rows.append({"app_key": app_key, "run_id": run_id, "review_id": r, "issue_id": int(current[r]), "action": action,
                     "target_issue_id": target_issue_id, "target_custom_id": target_custom_id, "note": note,
                     "user_id": user_id, "created_at": now})
    if not rows:
        raise ValueError("None of those reviews belong to this project's analysis.")
    with db.connect() as conn:
        conn.execute(db.review_labels.insert(), rows)
    return {"saved": len(rows), "quality": label_quality(app_key)["per_issue"].get(str(issue_id))}


def undo_label(app_key: str, review_id: str) -> int:
    _, _, run_id = context.frame(app_key)
    l = db.review_labels.c
    with db.connect() as conn:
        last = conn.execute(select(l.id).where(l.app_key == app_key).where(l.run_id == run_id)
                            .where(l.review_id == review_id).order_by(l.id.desc())).first()
        if not last:
            return 0
        conn.execute(db.review_labels.delete().where(l.id == last.id))
    return 1


def label_quality(app_key: str) -> dict[str, Any]:
    """Human-audit measurements for the latest run (precision per issue) and agreement with human groups."""
    run_id = latest_run_id(app_key)
    if not run_id:
        return {"per_issue": {}, "overall": None, "agreement": None}
    labels = _latest_labels(app_key, run_id)
    per: dict[str, dict] = {}
    for l in labels.values():
        d = per.setdefault(str(l["issue_id"]), {"inspected": 0, "correct": 0, "moved": 0, "rejected": 0})
        d["inspected"] += 1
        d["correct"] += l["action"] == "confirm"
        d["moved"] += l["action"] == "move"
        d["rejected"] += l["action"] == "reject"
    for d in per.values():
        lo, hi = stats.wilson(d["correct"], d["inspected"])
        d.update(precision=d["correct"] / d["inspected"], ci=[lo, hi])
    tot = sum(d["inspected"] for d in per.values())
    overall = None
    if tot:
        c = sum(d["correct"] for d in per.values())
        overall = {"inspected": tot, "correct": c, "micro_precision": c / tot,
                   "macro_precision": float(np.mean([d["precision"] for d in per.values()])),
                   "issues_audited": len(per), "ci": list(stats.wilson(c, tot))}
    return jsonable({"per_issue": per, "overall": overall, "agreement": agreement(app_key)})


def agreement(app_key: str) -> dict[str, Any] | None:
    """ARI / NMI between the latest automatic grouping and the groups people formed (any run)."""
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score
    run_id = latest_run_id(app_key)
    l = db.review_labels.c
    with db.connect() as conn:
        rows = conn.execute(select(db.review_labels).where(l.app_key == app_key).order_by(l.id)).mappings().all()
        cur = {r.review_id: r.issue_id for r in conn.execute(
            select(db.issue_assignments.c.review_id, db.issue_assignments.c.issue_id)
            .where(db.issue_assignments.c.run_id == run_id)
            .where(db.issue_assignments.c.review_id.in_([r["review_id"] for r in rows] or [""])))}
    human: dict[str, str] = {}
    for r in rows:
        if r["action"] == "confirm":
            human[r["review_id"]] = f"{r['run_id']}:{r['issue_id']}"
        elif r["action"] == "move":
            human[r["review_id"]] = (f"custom:{r['target_custom_id']}" if r["target_custom_id"] is not None
                                     else f"{r['run_id']}:{r['target_issue_id']}")
        else:
            human.pop(r["review_id"], None)
    common = [k for k in human if k in cur]
    if len(common) < 10 or len(set(human[k] for k in common)) < 2:
        return {"reviews": len(common), "ari": None, "nmi": None,
                "note": "Label at least 10 reviews across 2+ issues to measure agreement."}
    h = [human[k] for k in common]
    a = [cur[k] for k in common]
    return {"reviews": len(common), "human_groups": len(set(h)), "ari": float(adjusted_rand_score(h, a)),
            "nmi": float(normalized_mutual_info_score(h, a)), "run_id": run_id}


# --------------------------------------------------------------------------- names + custom issues
def rename(app_key: str, issue_id: int, name: str, user_id: int | None) -> dict:
    _, meta, run_id = context.frame(app_key)
    if issue_id not in meta:
        raise context.NotFound(f"Issue {issue_id} not found")
    name = name.strip()[:200]
    with db.connect() as conn:
        if not name:
            conn.execute(db.issue_names.delete().where(db.issue_names.c.run_id == run_id)
                         .where(db.issue_names.c.issue_id == issue_id))
        else:
            db.upsert(conn, db.issue_names, [{"run_id": run_id, "issue_id": issue_id, "app_key": app_key, "name": name,
                                              "user_id": user_id, "updated_at": db.utcnow()}], ["run_id", "issue_id"])
    return {"issue_id": issue_id, "name": name or meta[issue_id]["title"]}


def custom_issues(app_key: str) -> list[dict]:
    c = db.custom_issues.c
    l = db.review_labels.c
    with db.connect() as conn:
        rows = conn.execute(select(db.custom_issues).where(c.app_key == app_key).order_by(c.id)).mappings().all()
        counts = dict(conn.execute(select(l.target_custom_id, func.count()).where(l.app_key == app_key)
                                   .where(l.target_custom_id.isnot(None)).group_by(l.target_custom_id)).all())
    return jsonable([{**dict(r), "reviews": counts.get(r["id"], 0)} for r in rows])


def create_custom_issue(app_key: str, name: str, description: str | None, user_id: int | None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the issue a name.")
    with db.connect() as conn:
        cid = conn.execute(db.custom_issues.insert().values(app_key=app_key, name=name[:200], description=description,
                                                            created_by=user_id, created_at=db.utcnow())).inserted_primary_key[0]
    return {"id": int(cid), "name": name}


def custom_issue_reviews(app_key: str, custom_id: int) -> list[dict]:
    l = db.review_labels.c
    with db.connect() as conn:
        ids = [r[0] for r in conn.execute(select(l.review_id).where(l.app_key == app_key)
                                          .where(l.target_custom_id == custom_id).order_by(l.id.desc()))]
    return cards(list(dict.fromkeys(ids)), app_key)
