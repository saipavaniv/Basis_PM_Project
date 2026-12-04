"""Phase 2 report: is the data clean, private and honest enough to analyse?"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import select

from .. import db
from ..clean.text import _PII_PATTERNS
from ..config import get_settings
from .common import check, fmt_int, md_table, write_report

LANG_NAMES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi", "ta": "Tamil", "te": "Telugu", "bn": "Bengali",
              "mr": "Marathi", "gu": "Gujarati", "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "ur": "Urdu",
              "or": "Odia", "und": "unknown"}


def build(path: Path | None = None) -> Path:
    with db.connect() as conn:
        c, r = db.clean_reviews.c, db.reviews.c
        df = pd.read_sql(select(c.review_id, c.app_key, c.text_clean, c.lang, c.script, c.lang_confidence,
                                c.word_count, c.is_low_info, c.is_spam, c.spam_reason, c.is_duplicate, c.dup_kind,
                                c.rating_text_mismatch, c.pii_masked, c.keep, r.rating, r.text, r.store)
                         .join(db.reviews, db.reviews.c.review_id == c.review_id), conn)
        n_raw = conn.execute(select(db.reviews.c.review_id)).fetchall()
    lines = ["# Phase 2 — Cleaning & language report", ""]
    if df.empty:
        lines.append("No cleaned reviews yet. Run `python -m basis clean`.")
        return write_report(path or get_settings().reports_dir / "phase2_cleaning.md", lines)

    lines += [f"Reviews cleaned: **{fmt_int(len(df))}** of {fmt_int(len(n_raw))} collected · kept for problem analysis: "
              f"**{fmt_int(df.keep.sum())} ({df.keep.mean():.0%})**", "",
              "Nothing is deleted. Flagged reviews still count for star-rating statistics; flags only decide what the "
              "issue finder (Phase 3) reads.", ""]

    # --- funnel
    lines += ["## What was set aside, and why", ""]
    empty = (df.text_clean.fillna("") == "")
    funnel = [
        ["empty (stars only, no text)", fmt_int(empty.sum()), f"{empty.mean():.1%}"],
        ["low information (\"good app\", \"worst\", 👍)", fmt_int((df.is_low_info & ~empty).sum()), f"{(df.is_low_info & ~empty).mean():.1%}"],
        ["spam / promotion / gibberish", fmt_int(df.is_spam.sum()), f"{df.is_spam.mean():.1%}"],
        ["duplicate — same author again", fmt_int((df.dup_kind == "same_author").sum()), f"{(df.dup_kind == 'same_author').mean():.1%}"],
        ["duplicate — copy-paste across accounts", fmt_int((df.dup_kind == "template").sum()), f"{(df.dup_kind == 'template').mean():.1%}"],
        ["**kept**", f"**{fmt_int(df.keep.sum())}**", f"**{df.keep.mean():.1%}**"],
        ["stars ≠ words (flagged, still kept)", fmt_int(df.rating_text_mismatch.sum()), f"{df.rating_text_mismatch.mean():.1%}"],
        ["personal data masked (phone, email, UPI id, card...)", fmt_int(df.pii_masked.sum()), f"{df.pii_masked.mean():.2%}"],
    ]
    lines += md_table(["category", "reviews", "share"], funnel)

    # --- per app
    lines += ["", "## Per app", ""]
    rows = []
    for app, d in df.groupby("app_key"):
        langs = d[d.keep].lang.value_counts(normalize=True)
        top = ", ".join(f"{LANG_NAMES.get(k, k)} {v:.0%}" for k, v in langs.head(3).items())
        rows.append([app, fmt_int(len(d)), f"{d.keep.mean():.0%}", f"{d.is_low_info.mean():.0%}", f"{d.is_spam.mean():.1%}",
                     f"{d.is_duplicate.mean():.1%}", f"{d[d.keep].rating.mean():.2f}", top])
    lines += md_table(["app", "reviews", "kept", "low-info", "spam", "dupes", "avg ★ (kept)", "languages (kept)"], rows)

    # --- languages
    kept = df[df.keep]
    lines += ["", "## Languages in kept reviews", "",
              "Detected per review: Indian scripts by Unicode block, Hinglish (Hindi in English letters) by a lexicon of "
              "~190 unambiguous romanised-Hindi words, everything else by the Lingua detector.", ""]
    lv = kept.lang.value_counts()
    lines += md_table(["language", "reviews", "share", "avg confidence"],
                      [[LANG_NAMES.get(k, k), fmt_int(v), f"{v / len(kept):.1%}",
                        f"{kept[kept.lang == k].lang_confidence.mean():.2f}"] for k, v in lv.head(12).items()])
    lines += ["", "**Examples per language** (kept reviews):", ""]
    for lang in [l for l in ["hinglish", "hi", "ta", "te", "bn", "mr", "kn", "ml", "gu"] if l in lv.index][:6]:
        ex = kept[kept.lang == lang].sample(min(2, int(lv[lang])), random_state=1)
        for t in ex.text_clean:
            lines.append(f"- *{LANG_NAMES.get(lang, lang)}* — {t[:160]}")
    lines.append("")

    # --- flag examples
    lines += ["## Examples of each flag (random)", ""]
    for label, mask in [("low information", df.is_low_info & ~empty), ("spam", df.is_spam),
                        ("copy-paste duplicate", df.dup_kind == "template"), ("stars ≠ words", df.rating_text_mismatch)]:
        ex = df[mask]
        if ex.empty:
            continue
        lines.append(f"**{label}**")
        for row in ex.sample(min(4, len(ex)), random_state=3).itertuples():
            extra = f" ({row.spam_reason})" if label == "spam" and row.spam_reason else ""
            lines.append(f"- {row.rating}★{extra} — {str(row.text_clean)[:150]}")
        lines.append("")

    # --- health checks
    leftover = 0
    for _, pat in _PII_PATTERNS:
        leftover += int(df.text_clean.fillna("").str.contains(pat).sum())
    phone_like = int(df.text_clean.fillna("").str.contains(re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")).sum())
    checks = [
        check("No personal-data patterns left in cleaned text", leftover == 0 and phone_like == 0,
              f"{leftover + phone_like} matches"),
        check("Kept share is plausible (30–90%)", 0.3 <= df.keep.mean() <= 0.9, f"{df.keep.mean():.0%}"),
        check("Unknown language < 5% of kept reviews", (kept.lang == "und").mean() < 0.05, f"{(kept.lang == 'und').mean():.1%}"),
        check("Every collected review was processed", len(df) == len(n_raw), f"{len(df)} / {len(n_raw)}"),
        check("Kept reviews skew negative (expected — problems live there)", kept.rating.mean() < df.rating.mean() + 0.01,
              f"kept avg {kept.rating.mean():.2f}★ vs all {df.rating.mean():.2f}★", warn_only=True),
    ]

    audit_path = get_settings().outputs_dir / "audit_cleaning.json"
    if audit_path.exists():
        a = json.loads(audit_path.read_text(encoding="utf-8"))["summary"]
        lines += ["## Independent audit (LLM judge, blind to our flags)", "",
                  f"Judge: `{a['judge']}` · {a['judged']} reviews ({a['sample_per_group']} random per group)", ""]
        lines += md_table(["measure", "value", "meaning"], [
            ["kept precision", f"{a['kept_precision']:.0%}", "of reviews we KEPT, share the judge also finds specific"],
            ["low-info precision", f"{a['low_info_precision']:.0%}", "of reviews we DROPPED as low-info, share the judge agrees are non-specific"],
            ["spam precision", f"{a['spam_precision']:.0%}" if a["spam_precision"] is not None else "—", "of reviews flagged spam, share the judge agrees are useless"],
        ])
        dis = a["examples_disagree"]
        if dis["dropped_but_specific"]:
            lines += ["", "Dropped as low-info but the judge thinks they are specific (rule misses to fix):", ""]
            lines += [f"- {t[:150]}" for t in dis["dropped_but_specific"]]
        if dis["kept_but_not_specific"]:
            lines += ["", "Kept but the judge thinks they are generic:", ""]
            lines += [f"- {t[:150]}" for t in dis["kept_but_not_specific"]]
        lines.append("")
        checks.append(check("Audit: kept precision ≥ 85%", (a["kept_precision"] or 0) >= 0.85, f"{a['kept_precision']:.0%}"))
        checks.append(check("Audit: low-info precision ≥ 85%", (a["low_info_precision"] or 0) >= 0.85,
                            f"{a['low_info_precision']:.0%}"))

    lines += ["## Health checks", ""] + md_table(["check", "result", "details"], checks)

    snaps = sorted(get_settings().snapshots_dir.glob("*/manifest.json"))
    if snaps:
        m = json.loads(snaps[-1].read_text(encoding="utf-8"))
        lines += ["", f"## Frozen snapshot: `{m['name']}`", "",
                  f"- rows: {fmt_int(m['rows'])} (kept {fmt_int(m['kept_rows'])})",
                  f"- as of **{m['as_of'][:10]}**, test window starts **{m['cutoff'][:10]}** ({m['test_days']} days)",
                  f"- hold-out (final exam) apps: {', '.join(m['holdout_apps'])}",
                  f"- files fingerprinted with SHA-256: {', '.join(m['files'])}", ""]
        lines += md_table(["app", "hold-out", "reviews", "train days", "test reviews", "backtest-ready"],
                          [[a["app_key"], "🔒" if a["holdout"] else "", fmt_int(a["reviews"]), a["train_days"],
                            fmt_int(a["test_reviews"]), "✅" if a["backtest_ready"] else "⚠️ short history"] for a in m["apps"]])

    passed = sum(1 for c in checks if c[1].startswith("✅"))
    lines.insert(2, f"**Health: {passed}/{len(checks)} checks passed**\n")
    return write_report(path or get_settings().reports_dir / "phase2_cleaning.md", lines)
