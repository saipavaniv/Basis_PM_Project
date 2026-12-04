# Phase 6 — Self-improving loop

**Best PUS 56.21** (experiment #16) vs baseline 50.72 → **+5.49** on the dev apps after 25 experiments (baseline: 1, discard: 23, keep: 2).

Best-so-far: `▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁██████████`

A change is kept only if it beats the current best on the same folds by ≥ 0.25 PUS with paired-bootstrap P(better) ≥ 0.8 and passes the sanity gates (Karpathy-style keep/discard).

## Final exam (hold-out apps the loop never saw)

Apps: groww, rapido, umang, zepto

| Recipe | Dev PUS | Hold-out PUS (95% CI) |
|---|---|---|
| baseline #0 | 50.72 | 54.16 (52.2–57.9) |
| best #16 | 56.21 | 55.64 (53.3–59.7) |

Hold-out Δ **+1.48** (P(better) 1.00) → **generalises**

## What changed (best vs baseline)

| Knob | Baseline | Best |
|---|---|---|
| forecast.model | "ensemble" | "ewma" |
| forecast.hgb_max_iter | 150 | 100 |
| forecast.hgb_l2 | 1.0 | 3.0 |
| forecast.features | ["lag1", "mean4", "mean8", "ewma", "slope8", "volume", "age", "rating", "severity", "zero_frac"] | ["lag1", "mean4", "ewma", "slope8", "volume", "age", "rating", "severity", "zero_frac"] |

## Lab notebook

| # | Status | PUS | Δ vs best | P(better) | Proposer | Idea |
|---|---|---|---|---|---|---|
| 0 | baseline | 50.72 | +0.00 | — | human | baseline: hand-tuned recipe |
| 1 | discard | 50.56 | -0.16 | 0.04 | mutate | forecast.hgb_learning_rate: 0.05 → 0.09; priority.w_momentum: 0.3 → 0.4 |
| 2 | keep | 50.89 | +0.17 | 0.93 | mutate | forecast.hgb_l2: 1.0 → 3.0; forecast.features: ["lag1", "mean4", "mean8", "ewma", "slope8", "volume", "age", " |
| 3 | discard | 50.89 | +0.00 | 0.00 | mutate | evidence.alert_min_reviews: 8 → 3 |
| 4 | discard | 44.78 | -6.11 | 0.00 | mutate | forecast.features: ["lag1", "mean4", "ewma", "slope8", "volume", "age", "rating", "severity", "zero_frac"] → [ |
| 5 | discard | 50.74 | -0.15 | 0.00 | mutate | evidence.alert_recent_weeks: 2 → 3 |
| 6 | discard | 50.77 | -0.11 | 0.01 | mutate | priority.w_severity: 0.3 → 0.5 |
| 7 | discard | 50.60 | -0.29 | 0.01 | mutate | evidence.alert_fdr: 0.05 → 0.09; forecast.ewma_alpha: 0.4 → 0.5 |
| 8 | discard | 50.78 | -0.11 | 0.35 | mutate | forecast.ewma_alpha: 0.4 → 0.6; evidence.trend_weeks: 8 → 4 |
| 9 | discard | 49.47 | -1.41 | 0.00 | mutate | forecast.shrink_to_naive: 0.3 → 0.1 |
| 10 | discard | 50.90 | +0.02 | 0.63 | mutate | forecast.hgb_l2: 3.0 → 2.0 |
| 11 | discard | 50.85 | -0.04 | 0.00 | mutate | evidence.alert_baseline_weeks: 8 → 10 |
| 12 | discard | 42.63 | -8.25 | 0.00 | mutate | forecast.model: ensemble → glm; priority.w_reach: 0.4 → 0.3 |
| 13 | discard | 48.78 | -2.11 | 0.00 | mutate | forecast.interval_scale: 1.0 → 0.8 |
| 14 | discard | 50.72 | -0.16 | 0.00 | mutate | priority.w_reach: 0.4 → 0.3 |
| 15 | discard | 50.89 | +0.00 | 0.56 | mutate | priority.w_severity: 0.3 → 0.25; evidence.alert_min_reviews: 8 → 6 |
| 16 | keep | 56.21 | +5.32 | 1.00 | mutate | forecast.hgb_max_iter: 150 → 100; forecast.model: ensemble → ewma |
| 17 | discard | 55.82 | -0.39 | 0.33 | mutate | forecast.interval_scale: 1.0 → 1.4; forecast.hgb_l2: 3.0 → 5.0 |
| 18 | discard | 56.10 | -0.10 | 0.08 | mutate | forecast.hgb_l2: 3.0 → 5.0; forecast.shrink_to_naive: 0.3 → 0.4 |
| 19 | discard | 56.21 | +0.00 | 0.00 | mutate | forecast.glm_damping: 0.5 → 0.6 |
| 20 | discard | 56.08 | -0.12 | 0.00 | mutate | evidence.alert_baseline_weeks: 8 → 10 |
| 21 | discard | 56.21 | +0.00 | 0.00 | mutate | forecast.hgb_learning_rate: 0.05 → 0.01 |
| 22 | discard | 56.21 | +0.00 | 0.00 | mutate | forecast.hgb_max_depth: 3 → 4 |
| 23 | discard | 56.06 | -0.14 | 0.23 | mutate | evidence.alert_baseline_weeks: 8 → 6; evidence.alert_min_lift: 1.5 → 1.3 |
| 24 | discard | 56.23 | +0.02 | 0.60 | mutate | evidence.alert_fdr: 0.05 → 0.03 |
| 25 | discard | 56.21 | +0.00 | 0.00 | mutate | forecast.hgb_l2: 3.0 → 2.5 |

_Generated 2026-11-27 23:11 UTC by Hindsight._
