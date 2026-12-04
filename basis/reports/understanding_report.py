"""Phase 3 report: what are users' problems, and how much can we trust the grouping?"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import get_settings
from .common import check, fmt_int, md_escape, md_table, write_report

LANG = {"en": "EN", "hinglish": "Hinglish", "hi": "HI", "ta": "TA", "te": "TE", "bn": "BN", "mr": "MR", "kn": "KN",
        "ml": "ML", "gu": "GU", "und": "?"}


def _pct(x) -> str:
    return "—" if x is None else f"{x:.0%}"


def build(path: Path | None = None) -> Path:
    files = sorted(get_settings().outputs_dir.glob("*/issues_latest.json"))
    lines = ["# Phase 3 — Understanding report", ""]
    if not files:
        lines.append("No runs yet. Run `python -m basis understand --app <key>`.")
        return write_report(path or get_settings().reports_dir / "phase3_understanding.md", lines)

    runs = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    lines += ["How to read this: complaints (1–3★ kept reviews) are grouped into issues automatically. "
              "**Purity** = share of randomly drawn members that a blind judge agrees belong to the issue. "
              "**Coverage** = share of complaints placed in some issue. **Stability** = agreement between two runs "
              "with different random seeds (adjusted Rand index; 1 = identical). Root causes are only claimed with "
              "evidence; anything without timing/release evidence is labelled *hypothesis*.", ""]

    rows, all_checks = [], []
    for r in runs:
        m = r["metrics"]
        lm = m.get("language") or {}
        rows.append([r["app"], fmt_int(m["complaints"]), m["issues"], _pct(m["coverage"]), _pct(m.get("mean_purity")),
                     _pct(m.get("size_weighted_purity")), "—" if m.get("stability_ari") is None else f"{m['stability_ari']:.2f}",
                     _pct(lm.get("non_english_share")), _pct(lm.get("non_english_in_multilingual_issues")),
                     m["root_cause_groups"], m["embedding"].split(":")[-1].split("/")[-1]])
        all_checks.append((r["app"], m))
    lines += ["## Quality overview", ""]
    lines += md_table(["app", "complaints", "issues", "coverage", "purity", "purity (weighted)", "stability",
                       "non-English", "non-EN grouped with EN", "root causes", "embedding"], rows)

    checks = []
    for app, m in all_checks:
        expected = max(5, min(25, m["complaints"] // 400))   # a floor against collapse, not a target
        checks.append(check(f"{app}: enough distinct issues (≥ {expected} for {m['complaints']:,} complaints)",
                            m["issues"] >= expected, f"{m['issues']} issues"))
        big = m.get("largest_issue_share")
        if big is not None:
            checks.append(check(f"{app}: no issue swallows > 25% of complaints", big <= 0.25, f"largest {big:.0%}"))
        if not m.get("llm"):
            checks.append(check(f"{app}: issues named by an LLM (keywords only otherwise; purity not measured)",
                                False, "add an API key in .env for names + purity", warn_only=True))
        if m.get("mean_purity") is not None:
            checks.append(check(f"{app}: size-weighted purity ≥ 80%", m["size_weighted_purity"] >= 0.8,
                                _pct(m["size_weighted_purity"])))
        checks.append(check(f"{app}: coverage ≥ 50%", m["coverage"] >= 0.5, _pct(m["coverage"]), warn_only=True))
        if m.get("stability_ari") is not None:
            checks.append(check(f"{app}: stability (ARI) ≥ 0.5", m["stability_ari"] >= 0.5, f"{m['stability_ari']:.2f}",
                                warn_only=True))
        ml = (m.get("language") or {}).get("non_english_in_multilingual_issues")
        if ml is not None:
            checks.append(check(f"{app}: ≥ 60% of non-English complaints grouped with English ones", ml >= 0.6, _pct(ml),
                                warn_only=True))
    lines += ["", "## Health checks", ""] + md_table(["check", "result", "details"], checks)

    for r in runs:
        m = r["metrics"]
        lines += ["", f"## {r['app_name']} — top issues", "",
                  f"{fmt_int(m['complaints'])} complaints · {m['issues']} issues · labels by `{m.get('llm') or 'keywords only'}`", ""]
        top = r["issues"][:12]
        lines += md_table(["#", "issue", "category", "size", "share", "avg ★", "purity", "languages", "peak versions"],
                          [[i + 1, v["title"], v["category"], fmt_int(v["size"]), f"{v['share']:.1%}", v["avg_rating"],
                            _pct(v["coherence"]),
                            ", ".join(f"{LANG.get(k, k)} {p:.0%}" for k, p in list(v["lang_mix"].items())[:3]),
                            ", ".join(list(v["top_versions"])[:2])] for i, v in enumerate(top)])
        lines.append("")
        for i, v in enumerate(r["issues"][:6]):
            lines += [f"**{i + 1}. {md_escape(v['title'])}** — {v['symptom']}",
                      f"- *Likely problem:* {v['problem']}",
                      f"- *User need (hypothesis to verify):* {v['user_need']}",
                      f"- *Keywords:* {', '.join(v['keywords'][:6])}"]
            if not v.get("single_issue", True) and v.get("mixed_topics"):
                lines.append(f"- ⚠️ *Judge says this mixes:* {'; '.join(v['mixed_topics'][:4])}")
            for q in v["examples"][:3]:
                lines.append(f"  > {md_escape(q[:220])}")
            lines.append("")
        if r["root_causes"]:
            lines += [f"### {r['app_name']} — possible shared root causes", ""]
            for g in r["root_causes"][:6]:
                titles = [next(v["title"] for v in r["issues"] if v["issue_id"] == mid) for mid in g["member_issue_ids"]]
                ev = g["evidence"][0] if g["evidence"] else {}
                evtxt = [f"meaning {ev.get('semantic')}"]
                if ev.get("temporal") is not None:
                    evtxt.append(f"move together r={ev['temporal']:+.2f} ({ev.get('weeks')} weeks)")
                if ev.get("shared_spike_versions"):
                    evtxt.append(f"same spike versions: {', '.join(ev['shared_spike_versions'][:3])}")
                badge = "✅ supported" if g["status"] == "supported" else "🔍 hypothesis"
                lines += [f"- **{md_escape(g['title'])}** ({badge}) — links: {'; '.join(titles)}",
                          f"  - evidence: {', '.join(evtxt)}", f"  - {g['explanation'][:300]}"]
            lines.append("")

    passed = sum(1 for c in checks if c[1].startswith("✅"))
    lines.insert(2, f"**Health: {passed}/{len(checks)} checks passed** (⚠️ = warning)\n")
    return write_report(path or get_settings().reports_dir / "phase3_understanding.md", lines)
