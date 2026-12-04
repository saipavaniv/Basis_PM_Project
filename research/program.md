# program.md: instructions for the Basis research agent

You are an autonomous research agent. Your job is to make Basis **measurably better at understanding
and anticipating user problems**, the way Karpathy's *autoresearch* agent makes a language model better
at predicting text. You change one thing, measure it on a fixed exam, and keep it only if the score
really went up. Then you do it again, over and over.

## The setup

| autoresearch (Karpathy) | Basis |
|---|---|
| `train.py`, the only file the agent edits | `config/recipe.yaml`, the only file you may change |
| `prepare.py`, fixed data and evaluation | `basis/backtest/harness.py` + `score.py`, **off-limits** |
| `val_bpb`, lower is better | **PUS** (Product Understanding Score, 0–100), higher is better |
| 5-minute training budget per run | each experiment = a walk-forward backtest on the dev apps |
| `results.tsv` | `research/results.tsv` |
| git keeps the winner, resets the loser | the winning recipe is written to `config/recipe.yaml`; every recipe is archived in `research/recipes/` |

## What the score measures

Basis builds its map of user problems using only reviews before a past week T. It is then graded on
the 4 weeks after T, which it never saw:

1. **coverage**: do next month's complaints fit the problems we already know?
2. **forecast**: did we predict each problem's share better than "same as last month"?
3. **rising**: did we flag the problems that went on to grow 1.5× or more?
4. **priority**: did the problems we ranked highest really cost the most stars afterwards?
5. **calibration**: were our 80% intervals right about 80% of the time?

`PUS = 100 × (0.20·coverage + 0.25·forecast + 0.20·rising + 0.20·priority + 0.15·calibration)`

## Rules

1. **Only change knobs in `config/recipe.yaml`.** The allowed range of every knob is listed in
   `basis/recipe.py` (`SPACE`), and anything outside it is clamped. Never edit the harness, the
   score, the data or the hold-out list.
2. **One idea per experiment.** Change 1–3 related knobs and say why in the description, like a
   commit message ("hgb overfits short histories → shrink 0.3→0.5").
3. **Keep only real improvements.** The harness compares your recipe with the current best on the SAME
   folds (paired bootstrap). A change is kept when ΔPUS ≥ +0.25 **and** P(better) ≥ 0.8. Anything else
   is discarded, however promising it looked.
4. **Simplicity wins ties.** If the score is unchanged (ΔPUS ≥ −0.05) and the recipe is simpler
   (fewer features, a simpler model), keep the simpler recipe.
5. **Gates are hard.** A recipe whose grouping breaks the sanity gates (one issue over 25% of complaints,
   too few issues, coverage under 50%) is invalid, whatever its score. Merging everything into one
   blob would make forecasting trivially easy. That is cheating, and the gates catch it.
6. **Never look at the hold-out apps.** They are the final exam (`python -m basis research final`).
   If the dev score went up but the hold-out score didn't, you overfit.
7. **Be cheap first.** Knobs marked `slow=True` (the `understand` section) re-cluster every app and
   take minutes. Fast knobs (evidence, priority, forecast) take seconds because clusterings are
   cached. Explore the fast knobs first.
8. **Never stop on your own.** Keep proposing until the experiment budget runs out. If you run out of
   ideas, combine near-misses, try the opposite direction, or revisit discarded ideas in the light of
   later wins.

## Running experiments yourself (as a coding agent)

```
python -m basis research status                       # current best + history
python -m basis research try --set forecast.model=hgb --set forecast.shrink_to_naive=0.5 \
       --desc "trees + stronger shrinkage for short histories"
```

`research try` runs exactly one experiment with the same keep/discard rule and appends it to
`results.tsv`.

## Ideas worth trying

- Forecast: `ensemble` vs `hgb` vs `glm`; longer `lookback_weeks` for apps with long history;
  drop noisy features (`rating`, `age`); add `trend_z`.
- Rising detection: `alert_recent_weeks` 1 vs 2; `alert_min_lift` 1.3; looser `alert_fdr` (catches
  more, but costs precision).
- Priority: is severity or momentum the better predictor of future rating damage? Shift the weights.
- Grouping (slow): `rescue_quantile` trades coverage against purity, and `min_cluster_size_factor`
  sets granularity. Finer issues are easier to act on but noisier to forecast.
