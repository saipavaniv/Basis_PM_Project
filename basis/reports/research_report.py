"""Phase 6 report: what did the self-improving loop discover, and does it hold on unseen apps?"""
from __future__ import annotations

import json
from pathlib import Path

from .. import recipe as recipes
from ..config import get_settings
from ..research.loop import best_experiment, history
from .common import md_escape, md_table, write_report

BARS = "▁▂▃▄▅▆▇█"


def _spark(vals: list[float]) -> str:
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 1.0)          # at least 1 PUS point, so tiny wiggles don't look dramatic
    return "".join(BARS[int((v - lo) / span * (len(BARS) - 1))] for v in vals)


def build(path: Path | None = None) -> Path:
    hist = history()
    lines = ["# Phase 6 — Self-improving loop", ""]
    if not hist:
        lines.append("No experiments yet. Run `python -m basis research init` then `research run`.")
        return write_report(path or get_settings().reports_dir / "phase6_research.md", lines)
    base = next(h for h in hist if h["status"] == "baseline")
    best = best_experiment()
    scored = [h for h in hist if h["pus"] is not None]
    running, cur = [], base["pus"]
    for h in scored:
        if h["status"] in ("baseline", "keep"):
            cur = h["pus"]
        running.append(cur)
    counts: dict[str, int] = {}
    for h in hist:
        counts[h["status"]] = counts.get(h["status"], 0) + 1
    lines += [f"**Best PUS {best['pus']:.2f}** (experiment #{best['exp_id']}) vs baseline {base['pus']:.2f} → "
              f"**{best['pus'] - base['pus']:+.2f}** on the dev apps after {len(hist) - 1} experiments "
              f"({', '.join(f'{k}: {v}' for k, v in sorted(counts.items()))}).", "",
              f"Best-so-far: `{_spark(running)}`", "",
              "A change is kept only if it beats the current best on the same folds by ≥ 0.25 PUS with paired-bootstrap "
              "P(better) ≥ 0.8 and passes the sanity gates (Karpathy-style keep/discard).", ""]
    final_p = get_settings().research_dir / "final.json"
    if final_p.exists():
        f = json.loads(final_p.read_text(encoding="utf-8"))
        lines += ["## Final exam (hold-out apps the loop never saw)", "",
                  f"Apps: {', '.join(f['holdout_apps'])}", "",
                  *md_table(["Recipe", "Dev PUS", "Hold-out PUS (95% CI)"], [
                      [f"baseline #{f['baseline']['exp_id']}", f"{f['baseline']['dev_pus']:.2f}",
                       f"{f['baseline']['pus']:.2f} ({f['baseline']['ci'][0]:.1f}–{f['baseline']['ci'][1]:.1f})"],
                      [f"best #{f['best']['exp_id']}", f"{f['best']['dev_pus']:.2f}",
                       f"{f['best']['pus']:.2f} ({f['best']['ci'][0]:.1f}–{f['best']['ci'][1]:.1f})"]]),
                  "", f"Hold-out Δ **{f['delta']:+.2f}** (P(better) {f['p_improve']:.2f}) → **{f['verdict']}**", ""]
    lines += ["## What changed (best vs baseline)", ""]
    d = recipes.diff(base["recipe"], best["recipe"])
    lines += md_table(["Knob", "Baseline", "Best"], [[k, json.dumps(a), json.dumps(b)] for k, (a, b) in d.items()]) \
        if d else ["(no change kept yet)"]
    lines += ["", "## Lab notebook", ""]
    rows = [[h["exp_id"], h["status"], "—" if h["pus"] is None else f"{h['pus']:.2f}",
             "—" if h["delta"] is None else f"{h['delta']:+.2f}",
             "—" if h["p_improve"] is None else f"{h['p_improve']:.2f}", h["proposer"],
             md_escape(h["description"] or "")[:110]] for h in hist[-60:]]
    lines += md_table(["#", "Status", "PUS", "Δ vs best", "P(better)", "Proposer", "Idea"], rows)
    return write_report(path or get_settings().reports_dir / "phase6_research.md", lines)
