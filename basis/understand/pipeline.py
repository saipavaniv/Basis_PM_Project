"""Phase 3: from cleaned complaints to named issues and root causes — with quality metrics.

    python -m basis understand --app netflix

Input  : kept reviews with ≤3★ (the complaints) for one app, from the live database or a frozen snapshot.
Output : issues + root causes in the database, a JSON file in data/outputs/<app>/, and metrics:
         coverage, purity (blind judge), stability across seeds, cross-language grouping.
"""
from __future__ import annotations

import json
import logging
import os
import random
import time
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select

from .. import db
from ..clean.translate import get_translations
from ..config import get_settings
from ..llm import get_llm
from . import cluster as clu
from . import label as lab
from .embed import embed_reviews, get_embedder
from .rootcause import find_root_causes

log = logging.getLogger(__name__)

MAX_STARS = 3          # complaints = 1–3★ reviews (3★ often = "good but X is broken")


def load_complaints(app_key: str, snapshot: str | None = None, before: pd.Timestamp | None = None) -> pd.DataFrame:
    if snapshot:
        from ..clean.freeze import load_snapshot
        df, _ = load_snapshot(snapshot)
        df = df[df.app_key == app_key]
    else:
        with db.connect() as conn:
            r, c = db.reviews.c, db.clean_reviews.c
            df = pd.read_sql(select(r.review_id, r.app_key, r.store, r.rating, r.created_at, r.app_version,
                                    r.thumbs_up, c.text_clean, c.text_norm, c.lang, c.keep)
                             .join(db.clean_reviews, db.clean_reviews.c.review_id == r.review_id)
                             .where(r.app_key == app_key), conn)
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True, format="mixed")
    from ..evidence.data import unrated_to_nan
    df["rating"] = unrated_to_nan(df["rating"])
    # complaints = 1–3★ reviews; items without stars (GitHub issues, unrated CSV rows) are all feedback
    df = df[df.keep.fillna(False).astype(bool) & (df.rating.isna() | (df.rating <= MAX_STARS))]
    if before is not None:
        df = df[df.created_at < before]
    return df.sort_values("created_at").reset_index(drop=True)


def _lang_metrics(df: pd.DataFrame) -> dict[str, Any]:
    """How well are non-English complaints grouped WITH English ones (same problem, different language)?"""
    assigned = df[df.issue_id >= 0]
    if assigned.empty:
        return {}
    en_share = assigned.groupby("issue_id").lang.apply(lambda s: (s == "en").mean())
    non_en = assigned[assigned.lang != "en"]
    mixed_issue = non_en.issue_id.map(lambda i: 0.15 <= en_share.get(i, 0) <= 1.0)
    per_lang = {}
    for lang, d in df[df.lang != "en"].groupby("lang"):
        if len(d) < 20:
            continue
        per_lang[lang] = {"reviews": int(len(d)), "assigned": round(float((d.issue_id >= 0).mean()), 3),
                          "in_multilingual_issues": round(float(d.issue_id.map(
                              lambda i: i >= 0 and 0.15 <= en_share.get(i, 0) <= 1.0).mean()), 3)}
    return {
        "non_english_share": round(float((df.lang != "en").mean()), 3),
        "non_english_in_multilingual_issues": round(float(mixed_issue.mean()), 3) if len(non_en) else None,
        "language_only_issues": int(sum(1 for v in en_share.values if v < 0.15)),
        "per_language": per_lang,
    }


def understand(app_key: str, *, snapshot: str | None = None, llm: str = "auto", min_cluster_size: int | None = None,
               seed: int = 42, embedder=None, judge_k: int = 10, check_stability: bool = True,
               before: pd.Timestamp | None = None, recipe: dict | None = None) -> dict[str, Any]:
    from .. import recipe as recipes
    t0 = time.time()
    recipe = recipes.validate(recipe) if recipe is not None else recipes.load()
    df = load_complaints(app_key, snapshot, before)
    if len(df) < 50:
        raise ValueError(f"Only {len(df)} complaint reviews for '{app_key}' — need at least 50. Collect/clean more data.")
    with db.connect() as conn:
        app_row = conn.execute(select(db.apps.c.name).where(db.apps.c.app_key == app_key)).first()
    app_name = app_row.name if app_row else app_key

    emb = embedder or get_embedder()
    raw = embed_reviews(app_key, df.review_id.tolist(), df.text_clean.tolist(), emb)
    # Hinglish is written in Latin letters but behaves like its own language for the model
    vectors = clu.center_by_language(raw, df.lang.fillna("und").tolist())
    t_embed = time.time() - t0

    # grouping knobs come from config/recipe.yaml (tuned by the Phase 6 loop; defaults = hand-tuned values)
    res = clu.cluster(vectors, seed=seed, **recipes.cluster_kwargs(recipe, len(vectors), min_cluster_size))
    df["issue_id"], df["similarity"], df["how"] = res.labels, res.similarity, res.how
    ids = sorted(res.centroids)
    model = get_llm(llm)

    # translations for what humans/LLMs will read (if any were made in Phase 2)
    tr = get_translations(df.text_clean.tolist())

    def show(i: int) -> str:
        t = df.text_clean.iat[i]
        return f"{t}  [EN: {tr[t]}]" if t in tr and df.lang.iat[i] != "en" else t

    from .titles import app_words, tidy_titles
    name_words = app_words(app_name, app_key)
    kw = lab.keywords_per_cluster(df.text_norm.tolist(), res.labels, extra_stop=name_words)
    issues: dict[int, dict[str, Any]] = {}
    total = len(df)

    def label_one(c: int):
        members = np.where(res.labels == c)[0]
        reps = lab.representatives(vectors, members, res.centroids[c], k=12)
        rep_rows = [{"rating": (None if pd.isna(df.rating.iat[i]) else int(df.rating.iat[i])), "app_version": df.app_version.iat[i], "text": show(i)} for i in reps]
        lbl = lab.name_issue(model, app_name, kw.get(c, []), rep_rows)
        judge_idx = lab.random_members(members, reps, judge_k, seed + c)
        purity = lab.judge_purity(model, lbl, [show(i) for i in judge_idx])
        return c, members, reps, lbl, purity

    # LLM calls are independent per issue → run a few in parallel (LLM_CONCURRENCY, default 4)
    from concurrent.futures import ThreadPoolExecutor
    workers = max(1, int(os.environ.get("LLM_CONCURRENCY", "4"))) if model is not None else 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        labelled = list(pool.map(label_one, ids))

    from ..clean.quality import _content_tokens
    specific_words = df.text_norm.fillna("").map(lambda t: len(_content_tokens(t.split())))

    for c, members, reps, lbl, purity in labelled:
        d = df.iloc[members]
        # "worst app ever in my life" groups: mostly reviews with ≤1 specific word → general venting
        venting = float((specific_words.iloc[members] <= 1).mean())
        if venting >= 0.5:
            lbl.title = "General dissatisfaction (no specific problem)"
            lbl.category = "general"
        top_versions = d.app_version.value_counts().head(5)
        issues[c] = {
            "issue_id": c, "title": lbl.title, "symptom": lbl.symptom, "problem": lbl.problem,
            "user_need": lbl.user_need, "category": lbl.category, "single_issue": lbl.single_issue,
            "label_source": lbl.source, "size": int(len(members)), "share": round(len(members) / total, 4),
            "avg_rating": (round(float(d.rating.mean()), 2) if d.rating.notna().any() else None), "keywords": kw.get(c, []),
            "representative_ids": [df.review_id.iat[i] for i in reps],
            "examples": [show(i) for i in reps[:6]],
            "lang_mix": {k: round(v, 3) for k, v in d.lang.value_counts(normalize=True).head(5).items()},
            "first_seen": d.created_at.min().isoformat(), "last_seen": d.created_at.max().isoformat(),
            "top_versions": {str(k): int(v) for k, v in top_versions.items()},
            "coherence": purity, "mixed_topics": lbl.extra.get("mixed_topics", []),
            "helpful_votes": int(d.thumbs_up.fillna(0).sum()),
            "venting_share": round(venting, 3),
        }

    for c, t in tidy_titles(issues, name_words).items():      # readable, unique keyword titles (no LLM case)
        issues[c]["title"] = t
    groups, checked = find_root_causes(df, res.centroids, issues, model, app_name)
    for gi, g in enumerate(groups):
        for m in g["member_issue_ids"]:
            issues[m]["root_cause_id"] = gi

    # ---------------------------------------------------------------- metrics
    purities = [(v["coherence"], v["size"]) for v in issues.values() if v["coherence"] is not None]
    sizes = [int((res.labels == c).sum()) for c in ids]
    metrics: dict[str, Any] = {
        "app": app_key, "complaints": int(total), "issues": len(ids),
        "largest_issue_share": round(max(sizes) / total, 3) if sizes else None,
        "coverage": round(float((res.labels >= 0).mean()), 3),
        "assigned_directly": round(float((res.how == "cluster").mean()), 3),
        "rescued_to_nearest": round(float((res.how == "nearest").mean()), 3),
        "embedding": emb.name, "llm": model.name if model else None,
        "mean_purity": round(float(np.mean([p for p, _ in purities])), 3) if purities else None,
        "size_weighted_purity": round(float(np.average([p for p, _ in purities], weights=[w for _, w in purities])), 3) if purities else None,
        "mixed_issues_flagged": int(sum(1 for v in issues.values() if not v["single_issue"])),
        "root_cause_groups": len(groups), "root_cause_pairs_checked": len(checked),
        "language": _lang_metrics(df), "params": res.params,
        "seconds": {"embed": round(t_embed, 1)},
    }
    if len(vectors) <= 20000:
        from sklearn.metrics import silhouette_score
        m = res.labels >= 0
        if m.sum() > 50 and len(ids) > 1:
            idx = np.where(m)[0]
            if len(idx) > 4000:
                idx = np.array(random.Random(seed).sample(idx.tolist(), 4000))
            metrics["silhouette_cosine"] = round(float(silhouette_score(vectors[idx], res.labels[idx], metric="cosine")), 3)
    if check_stability:
        metrics["stability_ari"] = round(clu.stability(vectors, res, seed + 101), 3)
    metrics["seconds"]["total"] = round(time.time() - t0, 1)

    # ---------------------------------------------------------------- persist
    run_id = f"{app_key}-{db.utcnow():%Y%m%d%H%M%S}"
    with db.connect() as conn:
        conn.execute(db.understanding_runs.insert().values(
            run_id=run_id, app_key=app_key, created_at=db.utcnow(), snapshot_id=snapshot,
            params={"seed": seed, "min_cluster_size": res.params.get("min_cluster_size"), "llm": metrics["llm"],
                    "embedding": emb.name, "max_stars": MAX_STARS, "recipe_hash": recipes.recipe_hash(recipe)},
            metrics=json.loads(json.dumps(metrics, default=str)), status="ok"))
        db.upsert(conn, db.issues, [{
            "run_id": run_id, "issue_id": v["issue_id"], "app_key": app_key, "title": v["title"],
            "symptom": v["symptom"], "problem": v["problem"], "user_need": v["user_need"], "category": v["category"],
            "size": v["size"], "share": v["share"], "avg_rating": v["avg_rating"], "keywords": v["keywords"],
            "representative_ids": v["representative_ids"], "lang_mix": v["lang_mix"],
            "first_seen": pd.Timestamp(v["first_seen"]).to_pydatetime(), "last_seen": pd.Timestamp(v["last_seen"]).to_pydatetime(),
            "top_versions": v["top_versions"], "coherence": v["coherence"], "root_cause_id": v.get("root_cause_id"),
            "label_source": v["label_source"], "extra": {"single_issue": v["single_issue"], "mixed_topics": v["mixed_topics"],
                                                         "helpful_votes": v["helpful_votes"]},
        } for v in issues.values()], ["run_id", "issue_id"])
        db.upsert(conn, db.issue_assignments, [{
            "run_id": run_id, "review_id": r.review_id, "issue_id": int(r.issue_id), "similarity": float(r.similarity),
            "how": r.how} for r in df.itertuples()], ["run_id", "review_id"])
        if groups:
            db.upsert(conn, db.root_causes, [{
                "run_id": run_id, "root_cause_id": gi, "app_key": app_key, "title": g["title"],
                "explanation": g["explanation"], "member_issue_ids": g["member_issue_ids"],
                "evidence": json.loads(json.dumps(g["evidence"], default=str)), "confidence": g["confidence"],
                "status": g["status"]} for gi, g in enumerate(groups)], ["run_id", "root_cause_id"])

    out_dir = get_settings().outputs_dir / app_key
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"issues_{run_id}.json"
    payload = {"run_id": run_id, "app": app_key, "app_name": app_name, "metrics": metrics,
               "issues": sorted(issues.values(), key=lambda v: -v["size"]), "root_causes": groups,
               "root_cause_pairs_checked": checked}
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (out_dir / "issues_latest.json").write_text(json_path.read_text(encoding="utf-8"), encoding="utf-8")
    return {"run_id": run_id, "metrics": metrics, "json_path": str(json_path), "issues": issues, "root_causes": groups}
