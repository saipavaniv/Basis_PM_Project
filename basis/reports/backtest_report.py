"""Phase 5 report: how well does Basis anticipate the future it never saw?"""
from __future__ import annotations

from pathlib import Path

from ..backtest.harness import HARNESS
from ..backtest.runner import load_latest
from ..config import get_settings
from .common import check, md_table, write_report

EXPLAIN = {
    "coverage": "share of next month's complaints that fit an issue we already knew",
    "forecast": "0.5 + skill vs naive 'same as last 4 weeks' (0.5 = no better than naive)",
    "rising": "average precision for issues that grew ≥1.5×, above the base rate (0 = random)",
    "priority": "(Spearman + 1)/2 between priority before T and stars lost after T",
    "calibration": "how close our 80% intervals were to 80% coverage",
}


def _f(x, d=2) -> str:
    return "—" if x is None else f"{x:.{d}f}"


def build(path: Path | None = None) -> Path:
    lines = ["# Phase 5 — Backtest report (Product Understanding Score)", ""]
    found = False
    for split in ("dev", "holdout"):
        bt = load_latest(split)
        if not bt:
            continue
        found = True
        c = bt["components"]
        raw = c["raw"]
        lines += [f"## {split} apps — PUS **{bt['pus']:.1f}** / 100 (95% CI {bt['ci'][0]:.1f}–{bt['ci'][1]:.1f})", "",
                  f"Walk-forward: {raw['folds']} folds (last {HARNESS['folds']} × {HARNESS['horizon_weeks']}-week futures "
                  f"per app), {raw['issues_scored']} issue forecasts. Recipe `{bt['recipe_hash']}`. "
                  f"Apps: {', '.join(bt['apps'])}.", ""]
        if bt.get("skipped"):
            lines += ["Skipped: " + "; ".join(f"{k} ({v})" for k, v in bt["skipped"].items()), ""]
        w = HARNESS["weights"]
        rows = [[k, f"{w[k]:.2f}", f"{c['parts'][k]:.3f}", f"{100 * w[k] * c['parts'][k]:.1f}", EXPLAIN[k]] for k in w]
        lines += md_table(["Part", "Weight", "Score 0–1", "Points", "Meaning"], rows)
        lines += ["", f"Raw: forecast skill **{raw['forecast_skill']:+.1%}** vs naive · rising AP {_f(raw['rising_ap'])} "
                  f"(base rate {raw['rising_base_rate']:.1%}) · priority Spearman {raw['priority_spearman']:+.2f} · "
                  f"80% intervals covered {raw['interval_coverage']:.0%} · future coverage {raw['coverage_future']:.0%}", ""]
        prow = [[a, f"{v['pus']:.1f}", f"{v['raw']['coverage_future']:.0%}", f"{v['raw']['forecast_skill']:+.1%}",
                 _f(v["raw"]["rising_ap"]), f"{v['raw']['priority_spearman']:+.2f}", f"{v['raw']['interval_coverage']:.0%}",
                 "✅" if v["valid"] else "❌"] for a, v in bt["per_app"].items()]
        lines += ["### Per app", ""]
        lines += md_table(["App", "PUS", "Future coverage", "Forecast skill", "Rising AP", "Priority ρ",
                           "Interval cover", "Gates"], prow)
        frow = [[f["fold"], f["issues_scored"], f["future_complaints"], f"{f['coverage_future']:.0%}",
                 f"{f['tae_model']:.3f} / {f['tae_naive']:.3f}", f.get("rising", 0), f.get("alerts", 0),
                 _f(f.get("alert_precision")), _f(f.get("spearman")),
                 f"{f['gates']['issues']} issues, max {f['gates']['largest_share']:.0%}"] for f in bt["folds"]]
        lines += ["", "### Folds", ""]
        lines += md_table(["Fold (app@cutoff)", "Issues", "Future complaints", "Coverage", "Error model / naive",
                           "Rising", "Alerts", "Alert precision", "Priority ρ", "Gates"], frow)
        lines += ["", "### Checks", ""]
        lines += md_table(["Check", "Result", "Details"], [
            check("forecasts beat the naive baseline", raw["forecast_skill"] > 0, f"skill {raw['forecast_skill']:+.1%}"),
            check("rising detection better than random", raw["rising_ap"] is not None
                  and raw["rising_ap"] > raw["rising_base_rate"], f"AP {_f(raw['rising_ap'])} vs {raw['rising_base_rate']:.2f}",
                  warn_only=True),
            check("priority predicts future rating damage", raw["priority_spearman"] > 0.2,
                  f"ρ = {raw['priority_spearman']:+.2f}"),
            check("80% intervals are calibrated (±10 pts)", abs(raw["interval_coverage"] - 0.8) <= 0.10,
                  f"{raw['interval_coverage']:.0%}", warn_only=True),
            check("today's issue map explains ≥ 60% of next month", raw["coverage_future"] >= 0.6,
                  f"{raw['coverage_future']:.0%}"),
            check("grouping sanity gates pass on ≥ 80% of folds", c["valid"], f"{c['gate_pass_rate']:.0%}"),
        ])
        lines.append("")
    if not found:
        lines.append("No backtest yet. Run `python -m basis backtest`.")
    return write_report(path or get_settings().reports_dir / "phase5_backtest.md", lines)
