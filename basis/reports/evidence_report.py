"""Phase 4 report: what should the PM act on, and what is the statistical evidence?"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import get_settings
from .common import check, md_escape, md_table, write_report


def _pct(x, d=1) -> str:
    return "—" if x is None else f"{100 * x:.{d}f}%"


def build(path: Path | None = None) -> Path:
    files = sorted(get_settings().outputs_dir.glob("*/evidence_latest.json"))
    lines = ["# Phase 4 — Evidence report", ""]
    if not files:
        lines.append("No evidence yet. Run `python -m basis evidence --app <key>` after `understand`.")
        return write_report(path or get_settings().reports_dir / "phase4_evidence.md", lines)
    lines += ["Every number below comes from a named statistical test. **Priority** (0–100) = reach × severity × "
              "momentum × confidence (components shown in the API). **Growth** = multiplicative change of the issue's "
              "share per week (quasi-binomial regression, last weeks); **drag** = stars the average rating loses to the "
              "issue (bootstrap 95% CI). Alerts and version effects are Benjamini–Hochberg FDR-controlled.", ""]
    overview, checks = [], []
    for f in files:
        ev = json.loads(f.read_text(encoding="utf-8"))
        s = ev["summary"]
        overview.append([ev["app"], s["issues"], s["weeks"], s["alerts"], s["rising"], s["falling"],
                         s["with_change_points"], f"{s['version_regressions']} / {s['version_tests']}", s["claims"],
                         ", ".join(f"{k}:{v}" for k, v in sorted(s["tiers"].items()))])
        checks.append((ev["app"], ev))
    lines += ["## Overview", ""]
    lines += md_table(["App", "Issues", "Weeks", "Alerts", "Rising", "Falling", "With change pts",
                       "Regressions / tests", "Claims", "Tiers"], overview)
    lines.append("")

    for f in files:
        ev = json.loads(f.read_text(encoding="utf-8"))
        lines += [f"## {ev.get('app_name', ev['app'])}", "",
                  f"Data up to {ev['as_of'][:10]} · {len(ev['weeks'])} complete weeks · "
                  f"{ev['app_level']['reviews_total']:,} reviews · mean rating {ev['app_level']['mean_rating']}", ""]
        if ev.get("brief") and ev["brief"].get("grounded"):
            b = ev["brief"]
            lines += [f"> **{md_escape(b.get('headline', ''))}**", ">"]
            lines += [f"> - {md_escape(x)}" for x in b.get("bullets", [])]
            lines += [f"> \n> Watch: {md_escape(b.get('watch', ''))}", ""]
        if ev["alerts"]:
            lines += ["**🚨 Alerts (rising right now):**", ""]
            lines += [f"- {md_escape(a['title'])}: {_pct(a['rate_recent'])} of recent complaints vs {_pct(a['rate_base'])} "
                      f"normally (×{a['lift']:.2f}, q={a['q']:.3g})" for a in ev["alerts"]]
            lines.append("")
        rows = []
        for i in ev["ranking"][:12]:
            v = ev["issues"][str(i)]
            tr, im = v["trend"], v.get("impact") or {}
            lo, hi = v["share_recent_ci"]
            rows.append([v["rank"], v["tier"], md_escape(v["title"])[:60], f"{v['priority']['score']:.0f}",
                         f"{_pct(v['share_recent'])} ({_pct(lo)}–{_pct(hi)})",
                         f"×{tr['growth']:.2f}" + (" *" if tr["p"] < 0.05 else ""),
                         "—" if not im else f"{im['drag']:.3f} ({im['drag_ci'][0]:.3f}–{im['drag_ci'][1]:.3f})",
                         f"{v['severity']:.2f}", ", ".join(r["version"] for r in v["versions"]["regressions"][:2]) or "—"])
        lines += md_table(["#", "Tier", "Issue", "Priority", "Share last 4 wk (95% CI)", "Growth/wk",
                           "Rating drag ★ (95% CI)", "Severity", "Regressed in"], rows)
        lines += ["", "\\* statistically significant trend (p < 0.05)", "", "**Evidence for the top 3:**", ""]
        for i in ev["ranking"][:3]:
            v = ev["issues"][str(i)]
            lines.append(f"- **{md_escape(v['title'])}**")
            lines += [f"  - {md_escape(c['text'])}" for c in v["claims"][:5]]
        flagged = [q for q in ev["versions"]["version_quality"] if q.get("flag")]
        if flagged:
            lines += ["", "**Releases with significantly more complaints than the two before:** " +
                      ", ".join(f"{q['version']} (×{q['ratio']:.2f})" for q in flagged[-6:])]
        if ev["app_level"]["change_points"]:
            lines += ["", "**App-wide complaint-rate shifts:** " + "; ".join(
                f"{c['week'][:10]} {c['direction']} {_pct(c['before'])}→{_pct(c['after'])}"
                + (f" (release {', '.join(c['releases_near'])})" if c["releases_near"] else "")
                for c in ev["app_level"]["change_points"][-5:])]
        lines.append("")

    lines += ["## Checks", ""]
    rows = []
    for app, ev in checks:
        s = ev["summary"]
        general_alerts = [a for a in ev["alerts"] if ev["issues"][str(a["issue_id"])]["title"].startswith("General")]
        rows += [check(f"{app}: ≥ 8 weeks of history for trends", s["weeks"] >= 8, f"{s['weeks']} weeks"),
                 check(f"{app}: every issue has evidence claims", all(v["claims"] for v in ev["issues"].values()),
                       f"{s['claims']} claims"),
                 check(f"{app}: release dates inferred", s["releases"] >= 2, f"{s['releases']} versions", warn_only=True),
                 check(f"{app}: no alerts on 'general dissatisfaction'", not general_alerts),
                 check(f"{app}: alert volume plausible (≤ 20% of issues)", s["alerts"] <= max(2, 0.2 * s["issues"]),
                       f"{s['alerts']} of {s['issues']}", warn_only=True)]
    lines += md_table(["Check", "Result", "Details"], rows)
    return write_report(path or get_settings().reports_dir / "phase4_evidence.md", lines)
