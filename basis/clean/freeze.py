"""Freeze an immutable dataset snapshot.

Why freeze? Phases 5–6 compare experiments. If the data changed between two
experiments, a "better score" could just mean "different data". A snapshot is
written once, fingerprinted (SHA-256) and never overwritten.

The snapshot also fixes the evaluation design up front, before any model work:
  * time split  — everything after `cutoff` is the future the system must predict;
  * hold-out    — apps marked `holdout` in apps.yaml are the final exam and are
                  never shown to the self-improving loop.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select

from .. import db
from ..config import get_settings


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def freeze(name: str, test_days: int = 30, min_train_days: int = 60) -> dict[str, Any]:
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Snapshot name may only contain letters, digits, '-' and '_'")
    out_dir = get_settings().snapshots_dir / name
    if out_dir.exists():
        raise ValueError(f"Snapshot '{name}' already exists — snapshots are immutable. Pick a new name.")

    with db.connect() as conn:
        r, c = db.reviews.c, db.clean_reviews.c
        df = pd.read_sql(
            select(r.review_id, r.app_key, r.store, r.rating, r.created_at, r.app_version, r.thumbs_up,
                   r.reply_text.isnot(None).label("has_reply"), c.text_clean, c.text_norm, c.lang, c.script,
                   c.lang_confidence, c.word_count, c.is_low_info, c.is_spam, c.spam_reason, c.is_duplicate, c.dup_kind,
                   c.rating_text_mismatch, c.pii_masked, c.keep)
            .join(db.clean_reviews, db.clean_reviews.c.review_id == r.review_id), conn)
        apps = pd.read_sql(select(db.apps.c.app_key, db.apps.c.name, db.apps.c.category, db.apps.c.play_id,
                                  db.apps.c.apple_id, db.apps.c.country, db.apps.c.holdout), conn)
        snaps = pd.read_sql(select(db.app_snapshots).order_by(db.app_snapshots.c.fetched_at), conn)
    if df.empty:
        raise ValueError("No cleaned reviews. Run `python -m basis clean` first.")
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True, format="mixed")

    # Global "as of": the last moment ALL apps were collected up to (so no app looks quiet just because it was
    # collected earlier), floored to the day. The final `test_days` before it are the future to predict.
    play = df[df.store == "play"]
    newest_per_app = play.groupby("app_key").created_at.max()
    as_of = newest_per_app.min().floor("D")
    cutoff = as_of - timedelta(days=test_days)
    df = df[df.created_at < as_of]          # drop the partial last day
    df["split"] = (df.created_at >= cutoff).map({True: "test", False: "train"})

    per_app = []
    for a in apps.itertuples():
        d = df[(df.app_key == a.app_key) & (df.store == "play")]
        if d.empty:
            continue
        train_days = (cutoff - d.created_at.min()).days
        per_app.append({
            "app_key": a.app_key, "holdout": bool(a.holdout), "reviews": int(len(d)), "kept": int(d.keep.sum()),
            "first": d.created_at.min().isoformat(), "last": d.created_at.max().isoformat(),
            "train_days": int(train_days), "test_reviews": int((d.split == "test").sum()),
            "backtest_ready": bool(train_days >= min_train_days),
        })

    out_dir.mkdir(parents=True)
    files = {
        "reviews.parquet": df,
        "apps.parquet": apps,
        "store_snapshots.parquet": snaps.drop(columns=["raw"]).assign(
            histogram=snaps.histogram.map(lambda h: json.dumps(h) if h is not None else None)),
    }
    hashes = {}
    for fname, frame in files.items():
        path = out_dir / fname
        frame.to_parquet(path, index=False)
        hashes[fname] = _sha256(path)

    llm_cutoff = os.environ.get("LLM_KNOWLEDGE_CUTOFF")
    leakage = None
    if llm_cutoff:
        lc = pd.Timestamp(llm_cutoff, tz="UTC")
        leakage = {"llm_knowledge_cutoff": llm_cutoff,
                   "test_window_after_llm_cutoff": bool(cutoff >= lc),
                   "share_of_reviews_after_llm_cutoff": round(float((df.created_at >= lc).mean()), 4)}

    manifest = {
        "name": name, "created_at": db.utcnow().isoformat(), "rows": int(len(df)), "kept_rows": int(df.keep.sum()),
        "as_of": as_of.isoformat(), "cutoff": cutoff.isoformat(), "test_days": test_days,
        "holdout_apps": sorted(apps[apps.holdout].app_key.tolist()),
        "dev_apps": sorted(apps[~apps.holdout].app_key.tolist()),
        "apps": per_app, "files": hashes, "llm_leakage_check": leakage,
        "notes": [
            "Time split: train = before cutoff, test = cutoff..as_of. Phase 5 predictions may only use train data.",
            "Hold-out apps are never shown to the Phase 6 self-improving loop.",
            "App Store reviews are included but capped at Apple's newest 500 per app; Play provides history.",
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_snapshot(name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    d = get_settings().snapshots_dir / name
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    for fname, expected in manifest["files"].items():
        if _sha256(d / fname) != expected:
            raise ValueError(f"Snapshot '{name}' file {fname} was modified (hash mismatch). Snapshots are immutable.")
    df = pd.read_parquet(d / "reviews.parquet")
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
    return df, manifest
