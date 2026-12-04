# Phase 5 — Backtest report (Product Understanding Score)

## dev apps — PUS **50.7** / 100 (95% CI 44.5–55.4)

Walk-forward: 20 folds (last 3 × 4-week futures per app), 907 issue forecasts. Recipe `800fc2f58c8e`. Apps: digilocker, gpay, irctc, netflix, paytm, phonepe, swiggy, zomato.

| Part | Weight | Score 0–1 | Points | Meaning |
|---|---|---|---|---|
| coverage | 0.20 | 0.590 | 11.8 | share of next month's complaints that fit an issue we already knew |
| forecast | 0.25 | 0.322 | 8.1 | 0.5 + skill vs naive 'same as last 4 weeks' (0.5 = no better than naive) |
| rising | 0.20 | 0.032 | 0.6 | average precision for issues that grew ≥1.5×, above the base rate (0 = random) |
| priority | 0.20 | 0.831 | 16.6 | (Spearman + 1)/2 between priority before T and stars lost after T |
| calibration | 0.15 | 0.907 | 13.6 | how close our 80% intervals were to 80% coverage |

Raw: forecast skill **-17.8%** vs naive · rising AP 0.10 (base rate 7.3%) · priority Spearman +0.66 · 80% intervals covered 73% · future coverage 59%

### Per app

| App | PUS | Future coverage | Forecast skill | Rising AP | Priority ρ | Interval cover | Gates |
|---|---|---|---|---|---|---|---|
| digilocker | 43.1 | 58% | -44.7% | 0.14 | +0.49 | 78% | ✅ |
| gpay | 45.5 | 54% | -27.3% | 0.09 | +0.62 | 68% | ✅ |
| irctc | 51.5 | 62% | +2.7% | 0.24 | +0.44 | 47% | ✅ |
| netflix | 56.3 | 61% | -6.2% | — | +0.87 | 77% | ✅ |
| paytm | 58.0 | 56% | -1.3% | 0.24 | +0.71 | 83% | ✅ |
| phonepe | 53.5 | 60% | -9.6% | 0.12 | +0.68 | 75% | ✅ |
| swiggy | 55.6 | 64% | -3.6% | 0.01 | +0.81 | 71% | ❌ |
| zomato | 54.1 | 60% | +0.9% | — | +0.70 | 66% | ❌ |

### Folds

| Fold (app@cutoff) | Issues | Future complaints | Coverage | Error model / naive | Rising | Alerts | Alert precision | Priority ρ | Gates |
|---|---|---|---|---|---|---|---|---|---|
| digilocker@2026-10-26 | 32 | 214 | 56% | 0.536 / 0.491 | 5 | 0 | — | 0.60 | 32 issues, max 7% |
| digilocker@2026-09-28 | 52 | 239 | 55% | 1.227 / 0.536 | 1 | 4 | 0.00 | 0.49 | 52 issues, max 11% |
| digilocker@2026-08-31 | 56 | 404 | 63% | 0.646 / 0.638 | 10 | 0 | — | 0.44 | 56 issues, max 4% |
| gpay@2026-10-26 | 48 | 1710 | 62% | 0.585 / 0.527 | 7 | 1 | 0.00 | 0.46 | 48 issues, max 9% |
| gpay@2026-09-28 | 57 | 670 | 50% | 0.620 / 0.366 | 3 | 0 | — | 0.72 | 57 issues, max 6% |
| gpay@2026-08-31 | 44 | 626 | 50% | 0.475 / 0.426 | 3 | 0 | — | 0.66 | 44 issues, max 6% |
| irctc@2026-10-26 | 43 | 3737 | 62% | 0.496 / 0.509 | 5 | 2 | 0.50 | 0.44 | 43 issues, max 11% |
| netflix@2026-10-26 | 44 | 1347 | 61% | 0.269 / 0.254 | 0 | 0 | — | 0.87 | 44 issues, max 11% |
| paytm@2026-10-26 | 49 | 592 | 57% | 0.292 / 0.312 | 6 | 1 | 1.00 | 0.77 | 49 issues, max 10% |
| paytm@2026-09-28 | 52 | 657 | 61% | 0.458 / 0.435 | 7 | 1 | 0.00 | 0.57 | 52 issues, max 10% |
| paytm@2026-08-31 | 48 | 1200 | 51% | 0.447 / 0.435 | 4 | 0 | — | 0.81 | 48 issues, max 8% |
| phonepe@2026-10-26 | 51 | 946 | 63% | 0.267 / 0.248 | 7 | 2 | 0.00 | 0.70 | 51 issues, max 6% |
| phonepe@2026-09-28 | 51 | 1135 | 62% | 0.428 / 0.383 | 6 | 2 | 0.00 | 0.56 | 51 issues, max 6% |
| phonepe@2026-08-31 | 52 | 1202 | 55% | 0.319 / 0.294 | 1 | 0 | — | 0.77 | 52 issues, max 12% |
| swiggy@2026-10-26 | 39 | 2849 | 64% | 0.164 / 0.154 | 0 | 0 | — | 0.85 | 39 issues, max 5% |
| swiggy@2026-09-28 | 31 | 2926 | 64% | 0.151 / 0.144 | 0 | 0 | — | 0.81 | 31 issues, max 5% |
| swiggy@2026-08-31 | 39 | 3353 | 63% | 0.180 / 0.181 | 1 | 0 | — | 0.76 | 39 issues, max 18% |
| zomato@2026-10-26 | 41 | 2833 | 60% | 0.216 / 0.217 | 0 | 0 | — | 0.68 | 41 issues, max 8% |
| zomato@2026-09-28 | 47 | 3185 | 62% | 0.166 / 0.169 | 0 | 0 | — | 0.79 | 47 issues, max 6% |
| zomato@2026-08-31 | 31 | 3594 | 59% | 0.163 / 0.164 | 0 | 0 | — | 0.59 | 31 issues, max 6% |

### Checks

| Check | Result | Details |
|---|---|---|
| forecasts beat the naive baseline | ❌ fail | skill -17.8% |
| rising detection better than random | ✅ pass | AP 0.10 vs 0.07 |
| priority predicts future rating damage | ✅ pass | ρ = +0.66 |
| 80% intervals are calibrated (±10 pts) | ✅ pass | 73% |
| today's issue map explains ≥ 60% of next month | ❌ fail | 59% |
| grouping sanity gates pass on ≥ 80% of folds | ✅ pass | 80% |


_Generated 2026-11-27 22:21 UTC by Hindsight._
