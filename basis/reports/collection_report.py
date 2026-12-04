"""Phase 1 report: what did we collect, and is it good enough to build on?"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import select

from .. import db
from ..config import get_settings
from .common import check, fmt_int, md_table, write_report

MIN_HISTORY_DAYS_FOR_BACKTEST = 90


def load_frames():
    with db.connect() as conn:
        apps = pd.read_sql(select(db.apps), conn)
        snaps = pd.read_sql(select(db.app_snapshots), conn)
        revs = pd.read_sql(select(db.reviews.c.review_id, db.reviews.c.app_key, db.reviews.c.store, db.reviews.c.rating,
                                  db.reviews.c.text, db.reviews.c.app_version, db.reviews.c.created_at,
                                  db.reviews.c.reply_text, db.reviews.c.thumbs_up), conn)
        runs = pd.read_sql(select(db.collection_runs), conn)
    if not revs.empty:
        revs["created_at"] = pd.to_datetime(revs["created_at"], utc=True, format="mixed")
    return apps, snaps, revs, runs


def build(path: Path | None = None) -> Path:
    apps, snaps, revs, runs = load_frames()
    latest = snaps.sort_values("fetched_at").groupby(["app_key", "store"]).tail(1).set_index(["app_key", "store"]) if not snaps.empty else pd.DataFrame()

    lines = ["# Phase 1 — Data collection report", ""]
    lines += [f"Apps in catalogue: **{len(apps)}** · reviews stored: **{fmt_int(len(revs))}** "
              f"(Google Play {fmt_int((revs.store == 'play').sum())}, App Store {fmt_int((revs.store == 'apple').sum())})", ""]

    rows, checks = [], []
    for a in apps.sort_values("app_key").itertuples():
        r = revs[revs.app_key == a.app_key]
        if r.empty:
            continue
        rp, ra = r[r.store == "play"], r[r.store == "apple"]
        span = (rp.created_at.max() - rp.created_at.min()) if len(rp) else timedelta(0)
        days = span.days if len(rp) else 0
        per_day = len(rp) / max(days, 1) if len(rp) else 0
        ver_cov = rp.app_version.notna().mean() if len(rp) else 0
        snap = latest.loc[(a.app_key, "play")] if (a.app_key, "play") in latest.index else None
        store_avg = snap["score"] if snap is not None else None
        sample_avg = rp.rating.mean() if len(rp) else None
        rows.append([
            a.app_key + (" 🔒" if a.holdout else ""),
            (snap["installs_label"] if snap is not None else "—") or "—",
            f"{store_avg:.2f}" if store_avg else "—",
            fmt_int(len(rp)), fmt_int(len(ra)),
            f"{rp.created_at.min():%Y-%m-%d} → {rp.created_at.max():%Y-%m-%d}" if len(rp) else "—",
            str(days), f"{per_day:,.0f}", f"{ver_cov:.0%}", str(rp.app_version.nunique()),
            f"{sample_avg:.2f}" if sample_avg else "—",
            f"{rp.reply_text.notna().mean():.0%}" if len(rp) else "—",
        ])
        checks.append((a.app_key, len(rp), len(ra), days, ver_cov, a.apple_id))

    lines += ["## Per-app summary", "",
              "🔒 = held-out \"final exam\" app. *Sample avg* is the average star rating of the reviews we collected; "
              "*store avg* is the overall Play rating. They differ on purpose: recent written reviews skew negative "
              "(this is the selection bias we must state in every finding).", ""]
    lines += md_table(["app", "installs (public bucket)", "store avg", "play reviews", "apple reviews", "play date range",
                       "days", "reviews/day", "has version", "versions", "sample avg", "dev replies"], rows)

    # --- health checks
    lines += ["", "## Health checks", ""]
    all_checks = []
    collected = [c for c in checks if c[1] > 0]
    not_yet = [c[0] for c in checks if c[1] == 0]
    all_checks.append(check("Apps collected so far have Google Play reviews", bool(collected),
                            f"{len(collected)} collected" + (f"; not collected yet: {', '.join(not_yet)}" if not_yet else ""),
                            warn_only=bool(collected)))
    checks = collected
    all_checks.append(check("Every app found on the App Store", all(c[5] for c in checks),
                            ", ".join(c[0] for c in checks if not c[5]) or "all good", warn_only=True))
    dup = revs.review_id.duplicated().sum()
    all_checks.append(check("No duplicate review ids", dup == 0, f"{dup} duplicates"))
    all_checks.append(check("Every review has a timestamp", revs.created_at.notna().all() if len(revs) else False,
                            f"{revs.created_at.isna().sum() if len(revs) else 0} missing"))
    low_ver = [c[0] for c in checks if c[1] and c[4] < 0.6]
    all_checks.append(check("App version known for ≥60% of Play reviews (needed for 'which release broke it')",
                            not low_ver, ", ".join(low_ver) or "all good", warn_only=True))
    short = [f"{c[0]} ({c[3]}d)" for c in checks if c[1] and c[3] < MIN_HISTORY_DAYS_FOR_BACKTEST]
    all_checks.append(check(f"≥{MIN_HISTORY_DAYS_FOR_BACKTEST} days of history per app (needed for the Phase 5 backtest)",
                            not short, ", ".join(short) or "all good", warn_only=True))
    empty_text = (revs.text.fillna("").str.strip() == "").mean() if len(revs) else 0
    all_checks.append(check("Reviews with text", empty_text < 0.05, f"{empty_text:.1%} empty", warn_only=True))
    if not runs.empty:
        bad = runs[runs.status.isin(["failed", "partial"])]
        all_checks.append(check("Collection runs finished cleanly", bad.empty,
                                "; ".join(f"{r.app_key}/{r.store}: {r.message}" for r in bad.itertuples()) or "all good",
                                warn_only=True))
    lines += md_table(["check", "result", "details"], all_checks)

    # --- rating distribution: collected vs store
    lines += ["", "## Rating mix: collected reviews vs whole store", "",
              "Share of 1★ in the reviews we collected vs in the store's full histogram. A big gap is normal — "
              "it tells us how unrepresentative written reviews are.", ""]
    mix = []
    for a in apps.sort_values("app_key").itertuples():
        rp = revs[(revs.app_key == a.app_key) & (revs.store == "play")]
        snap = latest.loc[(a.app_key, "play")] if (a.app_key, "play") in latest.index else None
        hist = snap["histogram"] if snap is not None else None
        if not len(rp) or not hist or not sum(h or 0 for h in hist):
            continue
        store_1 = (hist[0] or 0) / sum(h or 0 for h in hist)
        mix.append([a.app_key, f"{(rp.rating == 1).mean():.0%}", f"{store_1:.0%}", f"{(rp.rating >= 4).mean():.0%}"])
    lines += md_table(["app", "1★ in collected", "1★ in store", "4–5★ in collected"], mix)

    # --- samples (names never stored; text shown as-is)
    lines += ["", "## Sample reviews (newest, 1–2★)", ""]
    for a in apps.sort_values("app_key").head(6).itertuples():
        s = revs[(revs.app_key == a.app_key) & (revs.rating <= 2) & revs.text.notna()].sort_values("created_at").tail(3)
        if s.empty:
            continue
        lines.append(f"**{a.app_key}**")
        for r in s.itertuples():
            text = " ".join(str(r.text).split())[:220]
            ver = r.app_version if isinstance(r.app_version, str) and r.app_version else "?"
            lines.append(f"- {r.rating}★ · v{ver} · {r.created_at:%Y-%m-%d} — {text}")
        lines.append("")

    passed = sum(1 for c in all_checks if c[1].startswith("✅"))
    lines.insert(2, f"**Health: {passed}/{len(all_checks)} checks passed** (⚠️ = warning, not a blocker)\n")
    return write_report(path or get_settings().reports_dir / "phase1_collection.md", lines)
