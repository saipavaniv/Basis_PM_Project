"""Decision ledger: problem → evidence → decision → expected outcome → what was observed later.

Evidence is frozen when the decision is recorded, so the ledger shows what was known at the time.
Analysis runs renumber issues, so each decision also stores the issue's "signature" (keywords +
embedding centroid); outcome checks find the same problem in the latest run by that signature.

The outcome check compares the issue's share of complaints in the weeks before the decision with the
weeks after it (Fisher exact test) and says so plainly: an observed change is not proof the decision
caused it.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select, update

from .. import db
from ..evidence import stats
from ..jsonutil import jsonable
from . import context

STATUSES = ("proposed", "in_progress", "shipped", "abandoned")
FIELDS = ("decision", "rationale", "intervention", "expected_outcome", "expected_direction", "status", "owner",
          "review_after")


def _signature(app_key: str, issue_id: int) -> dict[str, Any]:
    _, meta, run_id = context.frame(app_key)
    sig: dict[str, Any] = {"run_id": run_id, "keywords": (meta[issue_id].get("keywords") or [])[:8]}
    sp = context.space(app_key)
    if sp is not None and issue_id in set(sp.issue_ids.tolist()):
        j = int(np.searchsorted(sp.issue_ids, issue_id))
        sig["centroid"] = np.round(sp.raw_centroids[j], 5).tolist()
    return sig


def create(app_key: str, payload: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    if not (payload.get("decision") or "").strip():
        raise ValueError("Write down the decision.")
    issue_id = payload.get("issue_id")
    ev = context.evidence(app_key)
    snap, title, prio, tier, sig, run_id = None, payload.get("issue_title"), None, None, None, None
    if issue_id is not None:
        v = ev["issues"].get(str(issue_id))
        if v is None:
            raise ValueError(f"Issue {issue_id} doesn't exist in the current analysis.")
        title, prio, tier, run_id = v["title"], v["priority"]["score"], v["tier"], ev["run_id"]
        snap = {"claims": v["claims"], "share_recent": v["share_recent"], "share_recent_ci": v["share_recent_ci"],
                "k_recent": v["k_recent"], "n_recent": v["n_recent"], "trend": v["trend"], "impact": v.get("impact"),
                "priority": v["priority"], "as_of": ev["as_of"], "evidence_id": ev["evidence_id"]}
        sig = _signature(app_key, int(issue_id))
    status = payload.get("status") or "proposed"
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    now = db.utcnow()
    decided = pd.Timestamp(payload["decided_at"], tz="UTC").to_pydatetime() if payload.get("decided_at") else now
    review_after = pd.Timestamp(payload["review_after"], tz="UTC").to_pydatetime() if payload.get("review_after") else None
    with db.connect() as conn:
        did = conn.execute(db.decisions.insert().values(
            app_key=app_key, run_id=run_id, issue_id=issue_id, issue_title=title, issue_signature=sig, evidence=snap,
            priority=prio, tier=tier, decision=payload["decision"].strip(), rationale=payload.get("rationale"),
            intervention=payload.get("intervention"), expected_outcome=payload.get("expected_outcome"),
            expected_direction=payload.get("expected_direction") or "down", status=status, owner=payload.get("owner"),
            decided_at=decided, review_after=review_after, created_by=user_id, created_at=now, updated_at=now,
        )).inserted_primary_key[0]
    return get(app_key, int(did))


def update_decision(app_key: str, did: int, payload: dict[str, Any], user_id: int | None) -> dict[str, Any]:
    vals = {k: payload[k] for k in FIELDS if k in payload}
    if "status" in vals and vals["status"] not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    if "review_after" in vals and vals["review_after"]:
        vals["review_after"] = pd.Timestamp(vals["review_after"], tz="UTC").to_pydatetime()
    old = get(app_key, did)
    with db.connect() as conn:
        conn.execute(update(db.decisions).where(db.decisions.c.id == did).values(**vals, updated_at=db.utcnow()))
    if "status" in vals and vals["status"] != old["status"]:
        add_note(app_key, did, "follow_up", f"Status changed from {old['status']} to {vals['status']}.", user_id)
    return get(app_key, did)


def add_note(app_key: str, did: int, kind: str, text: str, user_id: int | None, data: dict | None = None) -> dict:
    if kind not in ("follow_up", "outcome", "check"):
        raise ValueError("kind must be follow_up, outcome or check")
    if not text.strip():
        raise ValueError("Note can't be empty.")
    get(app_key, did)
    with db.connect() as conn:
        conn.execute(db.decision_notes.insert().values(decision_id=did, kind=kind, text=text.strip(), data=data,
                                                       user_id=user_id, created_at=db.utcnow()))
    return get(app_key, did)


def get(app_key: str, did: int) -> dict[str, Any]:
    d, n, u = db.decisions.c, db.decision_notes.c, db.users.c
    with db.connect() as conn:
        row = conn.execute(select(db.decisions).where(d.id == did).where(d.app_key == app_key)).mappings().first()
        if row is None:
            raise context.NotFound(f"No decision #{did}")
        notes = conn.execute(select(db.decision_notes, u.name.label("user_name"))
                             .select_from(db.decision_notes.outerjoin(db.users, u.user_id == n.user_id))
                             .where(n.decision_id == did).order_by(n.id)).mappings().all()
    return jsonable({**dict(row), "notes": [dict(x) for x in notes]})


def ledger(app_key: str) -> list[dict[str, Any]]:
    d = db.decisions.c
    with db.connect() as conn:
        rows = conn.execute(select(d.id, d.issue_id, d.issue_title, d.decision, d.status, d.priority, d.tier, d.owner,
                                   d.decided_at, d.review_after, d.expected_direction, d.updated_at)
                            .where(d.app_key == app_key).order_by(d.decided_at.desc())).mappings().all()
    return jsonable([dict(r) for r in rows])


def _find_issue(app_key: str, dec: dict) -> tuple[int | None, float | None]:
    """Where is the decision's problem in the latest analysis?"""
    _, meta, run_id = context.frame(app_key)
    sig = dec.get("issue_signature") or {}
    if sig.get("run_id") == run_id and dec.get("issue_id") in meta:
        return dec["issue_id"], 1.0
    sp = context.space(app_key)
    if sig.get("centroid") and sp is not None:
        c = np.array(sig["centroid"], dtype=np.float32)
        c /= max(float(np.linalg.norm(c)), 1e-9)
        s = sp.raw_centroids @ c
        j = int(s.argmax())
        return (int(sp.issue_ids[j]), float(s[j])) if s[j] >= 0.85 else (None, float(s[j]))
    kw = set(sig.get("keywords") or [])
    if kw:
        best = max(meta, key=lambda i: len(kw & set(meta[i].get("keywords") or [])))
        ov = len(kw & set(meta[best].get("keywords") or [])) / len(kw)
        return (best, ov) if ov >= 0.5 else (None, ov)
    return None, None


def check_outcome(app_key: str, did: int, weeks: int = 8, user_id: int | None = None, save: bool = True) -> dict:
    dec = get(app_key, did)
    f, meta, run_id = context.frame(app_key)
    issue_id, sim = _find_issue(app_key, dec)
    if issue_id is None:
        raise ValueError("This problem can't be found in the latest analysis (it may have merged into another issue).")
    t0 = pd.Timestamp(dec["decided_at"])
    if t0.tzinfo is None:
        t0 = t0.tz_localize("UTC")
    comp = f[f.is_complaint]
    before = comp[(comp.created_at < t0) & (comp.created_at >= t0 - pd.Timedelta(weeks=weeks))]
    after = comp[(comp.created_at >= t0) & (comp.created_at < t0 + pd.Timedelta(weeks=weeks))]
    weeks_after = max(0.0, (comp.created_at.max() - t0).days / 7)
    if len(after) < 30:
        res = {"status": "too_early", "weeks_after": round(weeks_after, 1),
               "text": f"Only {len(after)} complaints since the decision — check again later."}
    else:
        k0, n0 = int((before.issue_id == issue_id).sum()), len(before)
        k1, n1 = int((after.issue_id == issue_id).sum()), len(after)
        rr, lo, hi = stats.rate_ratio(k1, n1, k0, n0)
        want_down = dec.get("expected_direction", "down") == "down"
        p = stats.fisher_less(k1, n1, k0, n0) if want_down else stats.fisher_greater(k1, n1, k0, n0)
        moved = (rr < 1) if want_down else (rr > 1)
        p_two = min(1.0, 2 * min(stats.fisher_less(k1, n1, k0, n0), stats.fisher_greater(k1, n1, k0, n0)))
        status = "as_expected" if (moved and p < 0.05) else ("opposite" if (not moved and (
            stats.fisher_greater(k1, n1, k0, n0) if want_down else stats.fisher_less(k1, n1, k0, n0)) < 0.05) else "no_clear_change")
        res = {"status": status, "issue_id": issue_id, "match_similarity": sim, "weeks": weeks,
               "weeks_after": round(weeks_after, 1), "before": {"k": k0, "n": n0, "rate": k0 / n0 if n0 else None},
               "after": {"k": k1, "n": n1, "rate": k1 / n1 if n1 else None}, "ratio": rr, "ci": [lo, hi], "p_value": p, "p_two_sided": p_two,
               "text": (f"Share of complaints went from {k0 / max(n0, 1):.1%} ({k0}/{n0}) in the {weeks} weeks before to "
                        f"{k1 / max(n1, 1):.1%} ({k1}/{n1}) after (×{rr:.2f}, two-sided p={p_two:.3g}). "
                        + {"as_expected": "This matches the expected outcome.",
                           "opposite": "This is the opposite of what was expected.",
                           "no_clear_change": "No clear change yet."}[status]
                        + " Observed change is not proof the decision caused it.")}
    if save:
        add_note(app_key, did, "check", res["text"], user_id, res)
    return jsonable(res)
