"""Phase 5 harness: walk-forward folds with NO peeking into the future.

FIXED BY DESIGN: the Phase 6 loop may not change anything in this file. Like `prepare.py` in Karpathy's
autoresearch, the evaluation is constant, so a better score can only come from a better recipe.

For each app and each cutoff week T (the last few 4-week windows):

    train  = complaints before T        → group them into issues with the recipe (re-clustered per fold)
    future = complaints in [T, T+4 weeks) → assigned to the TRAIN issues by nearest centre, with each issue's
                                            own similarity threshold (never re-clustered → no leakage)

Language centring is also fitted on train only. Clusterings are cached by (data, cutoff, recipe-understand
hash, embedder, seed), so experiments that change only fast knobs reuse them and take seconds.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .. import recipe as recipes
from ..config import get_settings
from ..evidence.data import NOT_COMPLAINT, UNASSIGNED, load_reviews, prepare, week_start
from ..understand import cluster as clu

log = logging.getLogger(__name__)

HARNESS: dict[str, Any] = {
    "horizon_weeks": 4,          # predict the next 4 weeks
    "folds": 3,                  # last 3 cutoffs per app
    "step_weeks": 4,             # 4 weeks between cutoffs (non-overlapping futures)
    "min_train_weeks": 10,       # at least 10 full weeks of history before a cutoff
    "min_train_complaints": 300,
    "min_test_complaints": 40,
    "rise_lift": 1.5,            # "rising" = future share ≥ 1.5 × the 8 weeks before the cutoff…
    "rise_min_count": 5,         # …and at least 5 complaints in the future window
    "min_issue_train": 10,       # issues smaller than this in train are ignored in scoring
    "interval": 0.8,             # forecast intervals are 80% intervals; calibration target
    "seed": 42,
    "bootstrap": 500,
    "weights": {"coverage": 0.20, "forecast": 0.25, "rising": 0.20, "priority": 0.20, "calibration": 0.15},
    "gates": {"max_largest_share": 0.25, "min_coverage": 0.50, "min_pass_rate": 0.8},
}


@dataclass
class Fold:
    app_key: str
    cutoff: pd.Timestamp
    end: pd.Timestamp
    frame: pd.DataFrame                    # all reviews before `end`; issue_id = train labels / future assignment
    meta: dict[int, dict[str, Any]]
    gates: dict[str, Any] = field(default_factory=dict)
    cache_key: str = ""

    @property
    def fold_id(self) -> str:
        return f"{self.app_key}@{self.cutoff:%Y-%m-%d}"


def fit_center(vectors: np.ndarray, langs: np.ndarray, min_group: int = 30):
    means = {"__global__": vectors.mean(axis=0)}
    for lang in np.unique(langs):
        m = langs == lang
        if m.sum() >= min_group:
            means[lang] = vectors[m].mean(axis=0)
    return means


def apply_center(vectors: np.ndarray, langs: np.ndarray, means: dict) -> np.ndarray:
    """Same transform as understand.cluster.center_by_language, but with means fitted on train only."""
    out = vectors - means["__global__"]
    for lang, mu in means.items():
        if lang == "__global__":
            continue
        m = langs == lang
        out[m] = vectors[m] - mu
    n = np.linalg.norm(out, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (out / n).astype(np.float32)


def cutoffs(created: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """(cutoff, end) pairs, newest first. `end` never goes past the last complete week."""
    H, step = HARNESS["horizon_weeks"], HARNESS["step_weeks"]
    last_week = week_start(pd.Series([created.max()])).iloc[0]          # incomplete week → excluded
    first_full = week_start(pd.Series([created.min()])).iloc[0] + pd.Timedelta(weeks=1)
    out = []
    for k in range(HARNESS["folds"]):
        end = last_week - pd.Timedelta(weeks=k * step)
        cut = end - pd.Timedelta(weeks=H)
        if (cut - first_full).days >= 7 * HARNESS["min_train_weeks"]:
            out.append((cut, end))
    return out


def _venting(text_norm: pd.Series) -> np.ndarray:
    from ..clean.quality import _content_tokens
    return text_norm.fillna("").map(lambda t: len(_content_tokens(t.split())) <= 1).to_numpy()


def _keywords(texts: list[str], labels: np.ndarray) -> dict[int, list[str]]:
    from ..understand.label import keywords_per_cluster
    try:
        return keywords_per_cluster(texts, labels, top=5)
    except Exception:  # pragma: no cover - keywords are cosmetic here
        return {}


def build_folds(app_key: str, recipe: dict, embedder=None, use_cache: bool = True) -> tuple[list[Fold], str | None]:
    """All walk-forward folds for one app (or ([], reason) when the app lacks history)."""
    from ..understand.embed import TfidfEmbedder, embed_reviews, get_embedder
    from ..understand.pipeline import MAX_STARS

    allr = load_reviews(app_key)
    if allr.empty:
        return [], "no reviews"
    allr = allr.assign(issue_id=NOT_COMPLAINT)
    is_c = allr.keep.fillna(False).astype(bool) & (allr.rating.isna() | (allr.rating <= MAX_STARS)) \
        & allr.text_clean.notna()
    allr.loc[is_c, "issue_id"] = UNASSIGNED
    allr = prepare(allr)
    comp = allr[allr.issue_id == UNASSIGNED].reset_index(drop=True)
    pairs = cutoffs(allr.created_at)
    if not pairs:
        return [], f"less than {HARNESS['min_train_weeks']} weeks of history before the first cutoff"
    emb = embedder or get_embedder()
    vecs = embed_reviews(app_key, comp.review_id.tolist(), comp.text_clean.tolist(), emb)
    langs = comp.lang.fillna("und").to_numpy()
    u = recipes.validate(recipe)["understand"]
    folds = []
    for cut, end in pairs:
        tr = (comp.created_at < cut).to_numpy()
        te = ((comp.created_at >= cut) & (comp.created_at < end)).to_numpy()
        if tr.sum() < HARNESS["min_train_complaints"] or te.sum() < HARNESS["min_test_complaints"]:
            continue
        key = _cache_key(app_key, cut, end, comp.review_id[tr | te], emb.name, u)
        cached = _load_cache(app_key, key) if (use_cache and not isinstance(emb, TfidfEmbedder)) else None
        if cached is None:
            means = fit_center(vecs[tr], langs[tr])
            v_tr = apply_center(vecs[tr], langs[tr], means)
            v_te = apply_center(vecs[te], langs[te], means)
            res = clu.cluster(v_tr, seed=HARNESS["seed"], **recipes.cluster_kwargs(recipe, int(tr.sum())))
            train_labels = res.labels
            test_labels = np.full(int(te.sum()), UNASSIGNED)
            if res.centroids:
                ids = np.array(sorted(res.centroids))
                mat = np.stack([res.centroids[c] for c in ids])
                thr = np.array([float(np.quantile(res.similarity[(res.labels == c) & (res.how == "cluster")]
                                                  if ((res.labels == c) & (res.how == "cluster")).any()
                                                  else res.similarity[res.labels == c], u["rescue_quantile"]))
                                for c in ids])
                s = v_te @ mat.T
                best = s.argmax(axis=1)
                ok = s[np.arange(len(best)), best] >= thr[best]
                test_labels = np.where(ok, ids[best], UNASSIGNED)
            cached = {"train": train_labels.astype(int), "test": test_labels.astype(int),
                      "params": {k: v for k, v in res.params.items() if k != "knobs"}}
            if use_cache and not isinstance(emb, TfidfEmbedder):
                _save_cache(app_key, key, cached)
        frame = allr[allr.created_at < end].copy()
        lab = pd.Series(np.r_[cached["train"], cached["test"]],
                        index=np.r_[comp.review_id[tr].to_numpy(), comp.review_id[te].to_numpy()])
        m = frame.review_id.isin(lab.index)
        frame.loc[m, "issue_id"] = frame.loc[m, "review_id"].map(lab).astype(int)
        frame["issue_id"] = frame.issue_id.astype(int)
        frame["is_complaint"] = frame.issue_id != NOT_COMPLAINT
        folds.append(Fold(app_key, cut, end, frame, _meta(comp[tr], cached["train"]),
                          _gates(cached["train"]), key))
    if not folds:
        return [], "not enough complaints before/after the cutoffs"
    return folds, None


def _meta(train: pd.DataFrame, labels: np.ndarray) -> dict[int, dict[str, Any]]:
    """Issue metadata from TRAIN data only (no LLM in the backtest: names don't change the numbers)."""
    kw = _keywords(train.text_norm.fillna("").tolist(), labels)
    vent = _venting(train.text_norm)
    out = {}
    for c in sorted(set(labels.tolist()) - {UNASSIGNED}):
        m = labels == c
        out[int(c)] = {"issue_id": int(c), "title": " · ".join(kw.get(c, [])[:4]) or f"issue {c}", "category": "other",
                       "label_source": "keywords", "avg_rating": float(train.rating[m].mean()), "coherence": None,
                       "size": int(m.sum()), "general": bool(vent[m].mean() >= 0.5), "keywords": kw.get(c, [])}
    return out


def _gates(labels: np.ndarray) -> dict[str, Any]:
    n = len(labels)
    k = len(set(labels.tolist()) - {UNASSIGNED})
    largest = max((labels == c).mean() for c in set(labels.tolist()) - {UNASSIGNED}) if k else 1.0
    coverage = float((labels >= 0).mean()) if n else 0.0
    need = max(5, min(40, n // 300))
    g = HARNESS["gates"]
    return {"issues": k, "min_issues": need, "largest_share": round(float(largest), 3), "coverage": round(coverage, 3),
            "passed": bool(k >= need and largest <= g["max_largest_share"] and coverage >= g["min_coverage"])}


def _cache_key(app_key, cut, end, ids: pd.Series, emb_name: str, u: dict) -> str:
    h = hashlib.sha1()
    h.update(json.dumps([app_key, cut.isoformat(), end.isoformat(), emb_name, u, HARNESS["seed"]], sort_keys=True).encode())
    h.update("\n".join(ids.tolist()).encode())
    return h.hexdigest()[:16]


def _cache_dir(app_key: str):
    d = get_settings().data_dir / "backtest_cache" / app_key
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_cache(app_key: str, key: str):
    p = _cache_dir(app_key) / f"{key}.npz"
    if not p.exists():
        return None
    z = np.load(p, allow_pickle=False)
    return {"train": z["train"], "test": z["test"], "params": json.loads(str(z["params"]))}


def _save_cache(app_key: str, key: str, c: dict) -> None:
    np.savez_compressed(_cache_dir(app_key) / f"{key}.npz", train=c["train"], test=c["test"],
                        params=np.array(json.dumps(c["params"], default=str)))
