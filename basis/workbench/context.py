"""Per-project data the investigation tools share, loaded once and cached per analysis run.

  frame(app)     every review of the app with its issue label from the latest run (evidence/data.py)
  space(app)     the run's complaint embeddings, centred by language exactly as Phase 3 did, plus each
                 issue's centroid and assignment threshold → "why was this review put here?", "which issue
                 is the runner-up?", "which unassigned complaints look like this issue?"
  names(run)     names people gave to issues (override the keyword titles)
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select

from .. import db
from ..config import get_settings
from ..evidence.data import latest_run_id, load_frame
from ..evidence.engine import load_latest

log = logging.getLogger(__name__)
_lock = threading.RLock()
_frames: dict[str, tuple[str, pd.DataFrame, dict, str]] = {}
_spaces: dict[str, "Space"] = {}


class NoAnalysis(LookupError):
    """The project exists but hasn't been analysed yet (HTTP 409)."""


class NotFound(LookupError):
    """A requested record doesn't exist (HTTP 404). Plain KeyErrors stay bugs (HTTP 500)."""


_title_maps: dict[str, dict[int, tuple[str, str]]] = {}


def _title_map(app_key: str, run_id: str | None) -> dict[int, tuple[str, str]]:
    """{issue_id: (old title, new title)} for keyword titles made before titles were tidied
    (see understand/titles.py). Computed from the run's issue rows (cheap) and cached per run, so every
    page shows the same titles."""
    if not run_id:
        return {}
    if run_id in _title_maps:
        return _title_maps[run_id]
    from ..understand.titles import app_words, tidy_titles
    with db.connect() as conn:
        name = conn.execute(select(db.apps.c.name).where(db.apps.c.app_key == app_key)).scalar()
        rows = conn.execute(select(db.issues.c.issue_id, db.issues.c.title, db.issues.c.keywords,
                                   db.issues.c.label_source).where(db.issues.c.run_id == run_id)).mappings().all()
    issues = {int(r["issue_id"]): dict(r) for r in rows}
    new = tidy_titles(issues, app_words(name, app_key))
    out = {k: (issues[k]["title"], t) for k, t in new.items() if issues[k].get("title") and issues[k]["title"] != t}
    _title_maps[run_id] = out
    return out


def _replace_titles(obj: Any, by_id: dict[int, tuple[str, str]], pairs: list[tuple[str, str]]) -> Any:
    """Swap titles in an evidence document. Inside anything that carries an issue_id, that issue's own
    title is used; elsewhere only titles that were unique to one issue are replaced."""
    if isinstance(obj, str):
        for old, new in pairs:
            if old in obj:
                obj = obj.replace(old, new)
        return obj
    if isinstance(obj, list):
        return [_replace_titles(x, by_id, pairs) for x in obj]
    if isinstance(obj, dict):
        iid = obj.get("issue_id")
        local = pairs
        if isinstance(iid, (int, float)) and int(iid) in by_id:
            local = [by_id[int(iid)]] + pairs
            if obj.get("title") == by_id[int(iid)][0]:
                obj = {**obj, "title": by_id[int(iid)][1]}
        return {k: _replace_titles(v, by_id, local) for k, v in obj.items()}
    return obj


def frame(app_key: str) -> tuple[pd.DataFrame, dict[int, dict[str, Any]], str]:
    run_id = latest_run_id(app_key)
    if not run_id:
        raise NoAnalysis(f"'{app_key}' hasn't been analysed yet.")
    with _lock:
        hit = _frames.get(app_key)
        if hit and hit[0] == run_id:
            return hit[1], hit[2], run_id
        f, meta, _ = load_frame(app_key, run_id)
        try:
            for iid, (_, new) in _title_map(app_key, run_id).items():
                if iid in meta:
                    meta[iid]["title"] = new
        except Exception:  # pragma: no cover - titles are cosmetic
            log.exception("retitle failed")
        _frames[app_key] = (run_id, f, meta, run_id)
        return f, meta, run_id


_evidence_cache: dict[str, tuple[float, dict]] = {}


def _tidied(app_key: str, ev: dict[str, Any]) -> dict[str, Any]:
    try:
        by_id = _title_map(app_key, ev.get("run_id"))
        if not by_id:
            return ev
        from collections import Counter
        n = Counter(old for old, _ in by_id.values())
        unique = [(old, new) for old, new in by_id.values() if n[old] == 1]
        return _replace_titles(ev, by_id, unique)
    except Exception:  # pragma: no cover
        log.exception("retitle failed")
        return ev


def evidence(app_key: str) -> dict[str, Any]:
    """Latest evidence JSON (cached by file mtime) with people's issue names applied."""
    import copy
    path = get_settings().outputs_dir / app_key / "evidence_latest.json"
    if not path.exists():
        raise NoAnalysis(f"No evidence for '{app_key}' yet. Run the analysis first.")
    mtime = path.stat().st_mtime
    with _lock:
        hit = _evidence_cache.get(app_key)
        if not hit or hit[0] != mtime:
            hit = (mtime, _tidied(app_key, load_latest(app_key)))
            _evidence_cache[app_key] = hit
    ev = copy.deepcopy(hit[1])
    names = issue_names(ev["run_id"])
    if names:
        for k, v in ev["issues"].items():
            if int(k) in names:
                v["auto_title"] = v["title"]
                v["title"] = names[int(k)]
    return ev


def evidence_meta(app_key: str) -> dict[str, Any] | None:
    """Cheap, cached (by file mtime) summary of the latest evidence, without copying the whole document."""
    path = get_settings().outputs_dir / app_key / "evidence_latest.json"
    if not path.exists():
        return None
    mtime = path.stat().st_mtime
    with _lock:
        hit = _evidence_cache.get(app_key)
        if not hit or hit[0] != mtime:
            hit = (mtime, _tidied(app_key, load_latest(app_key)))
            _evidence_cache[app_key] = hit
    ev = hit[1]
    return {"summary": ev["summary"], "as_of": ev["as_of"], "run_id": ev["run_id"]}


_bt_cache: dict[str, tuple[float, dict]] = {}


def backtest_meta(split: str) -> dict[str, Any] | None:
    path = get_settings().outputs_dir / "backtest" / f"latest_{split}.json"
    if not path.exists():
        return None
    mtime = path.stat().st_mtime
    with _lock:
        hit = _bt_cache.get(split)
        if not hit or hit[0] != mtime:
            import json
            data = json.loads(path.read_text(encoding="utf-8"))
            hit = (mtime, {"per_app": data.get("per_app", {}), "pus": data.get("pus")})
            _bt_cache[split] = hit
    return hit[1]


def issue_names(run_id: str) -> dict[int, str]:
    with db.connect() as conn:
        return {r.issue_id: r.name for r in conn.execute(select(db.issue_names).where(db.issue_names.c.run_id == run_id))}


def titles(app_key: str) -> dict[int, str]:
    _, meta, run_id = frame(app_key)
    out = {i: m.get("title") or f"Issue {i}" for i, m in meta.items()}
    out.update(issue_names(run_id))
    return out


# --------------------------------------------------------------------------- embedding space
@dataclass
class Space:
    run_id: str
    ids: list[str]                       # complaint review ids in this run
    index: dict[str, int]
    raw: np.ndarray                      # raw (normalised) vectors
    centred: np.ndarray                  # language-centred, as used for clustering
    labels: np.ndarray
    issue_ids: np.ndarray                # sorted issue ids, rows of the centroid matrices
    centroids: np.ndarray                # centred-space centroids (for assignment reasoning)
    raw_centroids: np.ndarray            # raw-space centroids (comparable with query text and other apps)
    thresholds: dict[int, float]

    def sims(self, rows: np.ndarray) -> np.ndarray:
        return self.centred[rows] @ self.centroids.T


def _embedding_file(app_key: str):
    files = sorted(get_settings().embeddings_dir.glob(f"{app_key}__*.npz"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def space(app_key: str) -> Space | None:
    """None when the project has no cached embeddings (e.g. analysed with the offline TF-IDF fallback)."""
    from ..understand.cluster import center_by_language
    f, meta, run_id = frame(app_key)
    with _lock:
        hit = _spaces.get(app_key)
        if hit and hit.run_id == run_id:
            return hit
        path = _embedding_file(app_key)
        if path is None:
            return None
        with db.connect() as conn:
            a = pd.read_sql(select(db.issue_assignments.c.review_id, db.issue_assignments.c.issue_id,
                                   db.issue_assignments.c.similarity, db.issue_assignments.c.how)
                            .where(db.issue_assignments.c.run_id == run_id), conn)
        z = np.load(path, allow_pickle=False)
        keys = [k.split("|", 1)[0] for k in z["keys"].tolist()]
        pos = {k: i for i, k in enumerate(keys)}                # later duplicates (edited text) win
        a = a[a.review_id.isin(pos)].reset_index(drop=True)
        if a.empty:
            return None
        raw = z["vecs"][[pos[r] for r in a.review_id]].astype(np.float32)
        langs = f.set_index("review_id").lang.reindex(a.review_id).fillna("und").to_numpy()
        centred = center_by_language(raw, langs)
        labels = a.issue_id.to_numpy()
        ids = np.array(sorted(set(labels.tolist()) - {-1}))
        if len(ids) == 0:
            return None

        def cents(v):
            m = np.stack([v[labels == c].mean(axis=0) for c in ids])
            return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
        C = cents(centred)
        rq = 0.2
        try:
            from .. import recipe as recipes
            rq = recipes.load()["understand"]["rescue_quantile"]
        except Exception:  # pragma: no cover
            pass
        sim_own = (centred * C[np.searchsorted(ids, np.where(labels >= 0, labels, ids[0]))]).sum(axis=1)
        thr = {}
        for j, c in enumerate(ids):
            m = (labels == c) & (a.how.to_numpy() == "cluster")
            m = m if m.any() else labels == c
            thr[int(c)] = float(np.quantile(sim_own[m], rq))
        sp = Space(run_id, a.review_id.tolist(), {r: i for i, r in enumerate(a.review_id)}, raw, centred, labels,
                   ids, C, cents(raw), thr)
        _spaces[app_key] = sp
        return sp


def explain_assignments(app_key: str, review_ids: list[str]) -> dict[str, dict[str, Any]]:
    """For each review: its issue, similarity, the issue's threshold, and the runner-up issue."""
    sp = space(app_key)
    if sp is None:
        return {}
    rows = np.array([sp.index[r] for r in review_ids if r in sp.index], dtype=int)
    if len(rows) == 0:
        return {}
    S = sp.sims(rows)
    out = {}
    for r, srow in zip(rows, S):
        order = np.argsort(-srow)
        lab = int(sp.labels[r])
        own = float(srow[np.searchsorted(sp.issue_ids, lab)]) if lab >= 0 else None
        best = int(sp.issue_ids[order[0]])
        alt = next((int(sp.issue_ids[j]) for j in order if int(sp.issue_ids[j]) != lab), None)
        alt_sim = float(srow[np.searchsorted(sp.issue_ids, alt)]) if alt is not None else None
        out[sp.ids[r]] = {"issue_id": lab, "similarity": own, "threshold": sp.thresholds.get(lab),
                          "nearest_issue": best, "runner_up": alt, "runner_up_similarity": alt_sim,
                          "margin": (own - alt_sim) if own is not None and alt_sim is not None else None}
    return out


def clear_cache() -> None:
    with _lock:
        _frames.clear()
        _spaces.clear()
        _evidence_cache.clear()
        _title_maps.clear()
