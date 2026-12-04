# Phase 4 — Evidence report

Every number below comes from a named statistical test. **Priority** (0–100) = reach × severity × momentum × confidence (components shown in the API). **Growth** = multiplicative change of the issue's share per week (quasi-binomial regression, last weeks); **drag** = stars the average rating loses to the issue (bootstrap 95% CI). Alerts and version effects are Benjamini–Hochberg FDR-controlled.

## Overview

| App | Issues | Weeks | Alerts | Rising | Falling | With change pts | Regressions / tests | Claims | Tiers |
|---|---|---|---|---|---|---|---|---|---|
| digilocker | 48 | 100 | 1 | 1 | 1 | 29 | 14 / 1670 | 138 | P0:2, P1:1, P2:8, P3:37 |
| gpay | 40 | 28 | 7 | 8 | 9 | 29 | 2 / 1334 | 146 | P0:4, P1:12, P2:19, P3:5 |
| irctc | 40 | 16 | 5 | 2 | 9 | 26 | 34 / 1012 | 176 | P0:6, P1:10, P2:18, P3:6 |
| netflix | 46 | 16 | 0 | 0 | 1 | 4 | 1 / 1242 | 99 | P0:6, P1:12, P2:16, P3:12 |
| paytm | 51 | 28 | 0 | 0 | 3 | 22 | 11 / 1272 | 158 | P0:4, P1:7, P2:14, P3:26 |
| phonepe | 48 | 28 | 0 | 1 | 0 | 16 | 2 / 1624 | 124 | P0:1, P1:11, P2:21, P3:15 |
| swiggy | 29 | 28 | 0 | 0 | 0 | 7 | 10 / 1902 | 77 | P0:8, P1:16, P2:5 |
| zomato | 28 | 27 | 0 | 0 | 0 | 3 | 0 / 2812 | 59 | P0:11, P1:12, P2:5 |

## DigiLocker

Data up to 2026-11-26 · 100 complete weeks · 25,500 reviews · mean rating 3.621

**🚨 Alerts (rising right now):**

- certificate · driving · licence: 13.3% of recent complaints vs 2.6% normally (×5.11, q=0.000237)

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | certificate · driving · licence | 68 | 10.7% (7.3%–15.6%) | ×1.35 * | 0.031 (0.021–0.042) | 0.60 | 9.5.2 |
| 2 | P0 | marksheet · bihar · board | 61 | 10.7% (7.3%–15.6%) | ×1.00 | 0.059 (0.045–0.075) | 0.60 | — |
| 3 | P1 | aadhar · verify · number | 49 | 5.1% (2.9%–9.0%) | ×1.09 | 0.033 (0.022–0.044) | 0.83 | — |
| 4 | P2 | nahi · ho · raha | 44 | 5.6% (3.2%–9.5%) | ×0.98 | 0.058 (0.043–0.072) | 0.64 | — |
| 5 | P2 | pin · forgot · otp | 43 | 4.7% (2.6%–8.4%) | ×0.96 | 0.025 (0.016–0.035) | 0.83 | 9.4.0 |
| 6 | P2 | government · govt · indian | 38 | 3.7% (1.9%–7.2%) | ×1.09 | 0.018 (0.010–0.026) | 0.69 | — |
| 7 | P2 | documents · upload · fetch | 37 | 3.3% (1.6%–6.6%) | ×1.46 | 0.012 (0.006–0.019) | 0.68 | — |
| 8 | P2 | working · login · properly | 36 | 3.7% (1.9%–7.2%) | ×0.99 | 0.030 (0.020–0.041) | 0.69 | — |
| 9 | P2 | documents · fetching · able | 36 | 3.3% (1.6%–6.6%) | ×1.24 | 0.011 (0.005–0.018) | 0.64 | — |
| 10 | P2 | documents · frustrating · access | 36 | 3.3% (1.6%–6.6%) | ×1.06 | 0.015 (0.008–0.022) | 0.75 | 9.5.0 |
| 11 | P2 | documents · fetching · upload | 35 | 3.3% (1.6%–6.6%) | ×1.24 | 0.013 (0.007–0.021) | 0.61 | — |
| 12 | P3 | otp · login · resend | 25 | 1.4% (0.5%–4.0%) | ×1.64 | 0.007 (0.003–0.012) | 0.88 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **certificate · driving · licence**
  - 10.7% of complaints in the last 4 weeks are about this (23 of 214; 95% CI 7.3%–15.6%).
  - Share is growing ×1.35 per week over the last 8 weeks (95% CI ×1.05–×1.73, p=0.020).
  - Share jumped from 2.8% to 13.1% of complaints in the week of 2026-11-02 (×4.74, p=<0.001). It coincides with release 9.5.1.
  - Version 9.5.2: 8.4% of its reviews report this vs 0.9% on 4.4.0, 9.5.1 (×7.67, q=0.026).
  - Costs the average rating about 0.031★ (95% CI 0.021–0.042★) over the last 12 weeks: these reviewers give 1.50★ vs 3.33★ for everyone else.
- **marksheet · bihar · board**
  - 10.7% of complaints in the last 4 weeks are about this (23 of 214; 95% CI 7.3%–15.6%).
  - Share dropped from 13.9% to 4.7% of complaints in the week of 2026-09-07 (×0.34, p=<0.001).
  - Share jumped from 4.7% to 12.3% of complaints in the week of 2026-10-05 (×2.62, p=<0.001). It coincides with release 9.5.0, 4.4.0.
  - Costs the average rating about 0.059★ (95% CI 0.045–0.075★) over the last 12 weeks: these reviewers give 1.50★ vs 3.35★ for everyone else.
- **aadhar · verify · number**
  - 5.1% of complaints in the last 4 weeks are about this (11 of 214; 95% CI 2.9%–9.0%).
  - Share jumped from 1.1% to 4.5% of complaints in the week of 2025-02-03 (×4.05, p=<0.001). It coincides with release 8.1.9, 8.2.0, 8.1.8, 8.1.3, 7.4.5, 8.1.0, 8.0.9, 7.4.0, 8.2.1.
  - Costs the average rating about 0.033★ (95% CI 0.022–0.044★) over the last 12 weeks: these reviewers give 1.11★ vs 3.33★ for everyone else.

**Releases with significantly more complaints than the two before:** 9.0.6 (×1.79), 9.2.5 (×1.42), 9.2.9 (×1.35), 9.3.0 (×1.27), 9.4.2 (×1.37), 4.4.0 (×2.50)

**App-wide complaint-rate shifts:** 2025-01-20 down 100.0%→27.1% (release 8.1.9, 8.2.0, 8.1.8, 8.1.3, 7.4.5, 8.1.0); 2025-06-16 up 27.1%→41.1% (release 9.0.5, 9.0.6); 2025-07-07 down 41.1%→25.5% (release 9.0.7); 2026-04-06 up 25.5%→33.2% (release 9.2.9)

## Google Pay

Data up to 2026-11-26 · 28 complete weeks · 73,123 reviews · mean rating 4.404

**🚨 Alerts (rising right now):**

- rewards · cash back · cashback: 18.7% of recent complaints vs 7.0% normally (×2.64, q=2.07e-18)
- secure · online · happy: 7.0% of recent complaints vs 2.4% normally (×2.93, q=1.26e-07)
- milta · cashback · reward: 3.5% of recent complaints vs 0.8% normally (×4.25, q=6.14e-06)
- password · finger · print: 1.7% of recent complaints vs 0.2% normally (×6.91, q=0.000303)
- work reword · humara deaf · sarvice favourite: 1.1% of recent complaints vs 0.1% normally (×10.64, q=0.00163)
- slow · network · late: 2.3% of recent complaints vs 0.8% normally (×2.73, q=0.01)
- accessibility · suspicious · off: 1.4% of recent complaints vs 0.4% normally (×3.46, q=0.0241)

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | rewards · cash back · cashback | 83 | 16.8% (15.1%–18.6%) | ×1.29 * | 0.019 (0.017–0.021) | 0.65 | 358.0 |
| 2 | P0 | secure · online · happy | 64 | 6.1% (5.1%–7.4%) | ×1.24 * | 0.006 (0.005–0.007) | 0.60 | — |
| 3 | P0 | ho · bhi · raha | 62 | 11.5% (10.1%–13.1%) | ×0.97 | 0.019 (0.017–0.021) | 0.70 | — |
| 4 | P1 | milta · cashback · reward | 58 | 2.9% (2.2%–3.8%) | ×1.62 * | 0.003 (0.002–0.004) | 0.64 | — |
| 5 | P1 | payment · send · received | 56 | 2.5% (1.9%–3.4%) | ×1.05 | 0.004 (0.003–0.005) | 0.92 | — |
| 6 | P1 | transaction · showing · transition | 55 | 2.0% (1.5%–2.8%) | ×1.26 * | 0.002 (0.002–0.003) | 0.83 | — |
| 7 | P1 | slow · network · late | 54 | 2.1% (1.5%–2.9%) | ×1.33 * | 0.003 (0.002–0.003) | 0.72 | — |
| 8 | P1 | working · properly · emergency | 54 | 2.7% (2.0%–3.6%) | ×1.15 | 0.004 (0.003–0.005) | 0.73 | — |
| 9 | P1 | extra · charges · platform | 50 | 1.5% (1.0%–2.1%) | ×1.22 | 0.002 (0.001–0.002) | 0.82 | — |
| 10 | P0 | accessibility · suspicious · off | 49 | 1.2% (0.8%–1.9%) | ×1.49 * | 0.001 (0.001–0.002) | 0.85 | — |
| 11 | P1 | password · finger · print | 49 | 1.4% (0.9%–2.1%) | ×1.58 * | 0.001 (0.001–0.002) | 0.73 | — |
| 12 | P1 | qr · camera · scan | 47 | 2.2% (1.6%–3.0%) | ×0.99 | 0.003 (0.002–0.004) | 0.76 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **rewards · cash back · cashback**
  - 16.8% of complaints in the last 4 weeks are about this (287 of 1710; 95% CI 15.1%–18.6%).
  - Share is growing ×1.29 per week over the last 8 weeks (95% CI ×1.17–×1.42, p=<0.001).
  - Share jumped from 6.7% to 17.6% of complaints in the week of 2026-11-02 (×2.62, p=<0.001). It coincides with release 354.1.3, 355.1.2, 355.1.4, 355.1.5, 356.1.4.
  - Version 358.0: 4.8% of its reviews report this vs 0.8% on 356.1.6, 356.0 (×6.44, q=0.024).
  - Costs the average rating about 0.019★ (95% CI 0.017–0.021★) over the last 12 weeks: these reviewers give 1.63★ vs 4.52★ for everyone else.
- **secure · online · happy**
  - 6.1% of complaints in the last 4 weeks are about this (105 of 1710; 95% CI 5.1%–7.4%).
  - Share is growing ×1.24 per week over the last 8 weeks (95% CI ×1.10–×1.40, p=<0.001).
  - Share jumped from 1.9% to 6.1% of complaints in the week of 2026-10-26 (×3.15, p=<0.001). It coincides with release 353.1.2, 354.1.3, 355.1.2.
  - Costs the average rating about 0.006★ (95% CI 0.005–0.007★) over the last 12 weeks: these reviewers give 2.17★ vs 4.51★ for everyone else.
  - ALERT: 7.0% of recent complaints vs 2.3% normally (×2.93, q=<0.001; 92 complaints).
- **ho · bhi · raha**
  - 11.5% of complaints in the last 4 weeks are about this (197 of 1710; 95% CI 10.1%–13.1%).
  - Share jumped from 5.3% to 9.1% of complaints in the week of 2026-06-08 (×1.72, p=0.001). It coincides with release 333.1.1, 334.1.2, 335.1.2.
  - Share jumped from 9.1% to 12.2% of complaints in the week of 2026-07-27 (×1.34, p=0.007). It coincides with release 340.1.2, 341.1.1, 342.1.1.
  - Costs the average rating about 0.019★ (95% CI 0.017–0.021★) over the last 12 weeks: these reviewers give 1.48★ vs 4.52★ for everyone else.

**Releases with significantly more complaints than the two before:** 173.1.4 (×3.57), 348.1.2 (×1.38), 349.1.1 (×1.53), 350.1.2 (×1.56), 356.0 (×3.08), 358.0 (×3.80)

**App-wide complaint-rate shifts:** 2026-10-26 down 18.7%→3.7% (release 353.1.2, 354.1.3, 355.1.2)

## IRCTC Rail Connect

Data up to 2026-11-26 · 16 complete weeks · 48,900 reviews · mean rating 3.543

**🚨 Alerts (rising right now):**

- tatkal · ticket · booking: 16.7% of recent complaints vs 11.0% normally (×1.51, q=1.59e-09)
- white · screen · logo: 4.4% of recent complaints vs 1.8% normally (×2.40, q=1.73e-08)
- oneplus · android · opening: 2.8% of recent complaints vs 1.2% normally (×2.42, q=1.05e-05)
- logo · open · working: 7.5% of recent complaints vs 4.8% normally (×1.57, q=3.34e-05)
- working · open · properly: 3.8% of recent complaints vs 2.2% normally (×1.75, q=0.000563)

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | tatkal · ticket · booking | 80 | 13.5% (12.5%–14.7%) | ×1.07 | 0.087 (0.083–0.092) | 0.81 | 4.3.18, 4.3.20 |
| 2 | P0 | logo · open · working | 70 | 7.7% (6.9%–8.6%) | ×1.16 * | 0.032 (0.029–0.035) | 0.72 | 4.3.20, 4.3.21 |
| 3 | P0 | white · screen · logo | 67 | 5.1% (4.5%–5.9%) | ×1.38 | 0.013 (0.011–0.015) | 0.82 | 4.3.20, 4.3.19 |
| 4 | P0 | working · open · properly | 62 | 4.3% (3.7%–5.0%) | ×1.16 | 0.015 (0.013–0.017) | 0.77 | 4.3.20, 4.3.19 |
| 5 | P0 | oneplus · android · opening | 62 | 3.3% (2.7%–3.9%) | ×1.40 * | 0.008 (0.007–0.010) | 0.79 | 4.3.19, 4.3.20 |
| 6 | P0 | ticket · nahi · ho | 61 | 7.5% (6.7%–8.4%) | ×1.00 | 0.056 (0.052–0.060) | 0.66 | 4.3.15, 4.3.13 |
| 7 | P1 | days · last · working | 58 | 2.6% (2.1%–3.1%) | ×1.31 | 0.008 (0.006–0.009) | 0.77 | 4.3.19, 4.3.20 |
| 8 | P1 | update · working · opening | 57 | 2.2% (1.8%–2.8%) | ×1.26 | 0.008 (0.007–0.009) | 0.79 | 4.3.19, 4.3.20 |
| 9 | P1 | opening · tried · working | 56 | 2.4% (1.9%–2.9%) | ×1.11 | 0.008 (0.006–0.009) | 0.80 | 4.3.19, 4.3.20 |
| 10 | P1 | phone · device · opening | 56 | 2.0% (1.6%–2.5%) | ×1.15 | 0.007 (0.005–0.008) | 0.79 | 4.3.19, 4.3.21 |
| 11 | P1 | playstore · disgusting · need | 55 | 3.5% (3.0%–4.1%) | ×1.04 | 0.027 (0.024–0.029) | 0.66 | 4.3.20 |
| 12 | P1 | working · properly · open | 54 | 1.9% (1.5%–2.4%) | ×1.08 | 0.009 (0.008–0.011) | 0.73 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **tatkal · ticket · booking**
  - 13.5% of complaints in the last 4 weeks are about this (506 of 3737; 95% CI 12.5%–14.7%).
  - Version 4.3.18: 5.0% of its reviews report this vs 2.5% on 4.3.16, 4.3.17 (×2.02, q=<0.001).
  - Version 4.3.20: 6.4% of its reviews report this vs 4.2% on 4.3.18, 4.3.19 (×1.53, q=<0.001).
  - Version 4.3.11 reduced it: 1.5% of reviews vs 4.3% before (×0.36, q=0.030).
  - Costs the average rating about 0.087★ (95% CI 0.083–0.092★) over the last 12 weeks: these reviewers give 1.20★ vs 3.56★ for everyone else.
- **logo · open · working**
  - 7.7% of complaints in the last 4 weeks are about this (287 of 3737; 95% CI 6.9%–8.6%).
  - Share is growing ×1.16 per week over the last 8 weeks (95% CI ×1.00–×1.34, p=0.047).
  - Share jumped from 3.1% to 7.7% of complaints in the week of 2026-10-26 (×2.48, p=<0.001). It coincides with release 4.3.18, 4.3.19.
  - Version 4.3.20: 4.2% of its reviews report this vs 1.1% on 4.3.18, 4.3.19 (×3.95, q=<0.001).
  - Version 4.3.21: 7.2% of its reviews report this vs 3.0% on 4.3.19, 4.3.20 (×2.44, q=<0.001).
- **white · screen · logo**
  - 5.1% of complaints in the last 4 weeks are about this (192 of 3737; 95% CI 4.5%–5.9%).
  - Share jumped from 0.1% to 5.1% of complaints in the week of 2026-10-26 (×39.01, p=<0.001). It coincides with release 4.3.18, 4.3.19.
  - Version 4.3.20: 2.5% of its reviews report this vs 0.6% on 4.3.18, 4.3.19 (×4.35, q=<0.001).
  - Version 4.3.19: 1.1% of its reviews report this vs 0.1% on 4.3.17, 4.3.18 (×11.20, q=<0.001).
  - Version 4.3.23 reduced it: 0.2% of reviews vs 2.9% before (×0.13, q=0.005).

**Releases with significantly more complaints than the two before:** 4.3.13 (×1.33), 4.3.14 (×1.35), 4.3.18 (×1.16), 4.3.19 (×1.29), 4.3.20 (×1.65), 4.3.21 (×1.46)

**App-wide complaint-rate shifts:** 2026-08-24 up 20.9%→33.1% (release 4.3.13, 4.3.14); 2026-09-21 down 33.1%→22.2% (release 4.3.16); 2026-11-02 up 22.2%→41.9% (release 4.3.19, 4.3.20)

## Netflix

Data up to 2026-11-26 · 16 complete weeks · 36,300 reviews · mean rating 4.18

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | chromebook · watch · open | 78 | 5.1% (4.1%–6.4%) | ×1.08 | 0.020 (0.017–0.022) | 0.69 | — |
| 2 | P0 | payment · refund · plan | 74 | 3.6% (2.8%–4.8%) | ×1.03 | 0.019 (0.017–0.022) | 0.92 | — |
| 3 | P0 | ads · movies · shows | 73 | 5.1% (4.1%–6.4%) | ×1.00 | 0.025 (0.022–0.028) | 0.73 | — |
| 4 | P0 | hindi · language · english | 69 | 5.0% (4.0%–6.4%) | ×1.01 | 0.020 (0.017–0.022) | 0.57 | — |
| 5 | P0 | loading · phone · screen | 66 | 3.0% (2.3%–4.1%) | ×1.08 | 0.011 (0.009–0.013) | 0.70 | — |
| 6 | P0 | movies · available · series | 61 | 3.1% (2.3%–4.2%) | ×1.06 | 0.012 (0.010–0.014) | 0.53 | — |
| 7 | P1 | expensive · price · high | 60 | 3.7% (2.8%–4.9%) | ×0.96 | 0.021 (0.018–0.024) | 0.61 | — |
| 8 | P1 | ads · adverts · minutes | 55 | 1.8% (1.2%–2.6%) | ×1.11 | 0.007 (0.006–0.009) | 0.73 | — |
| 9 | P1 | movies · new · old | 53 | 2.2% (1.6%–3.2%) | ×1.07 | 0.006 (0.005–0.007) | 0.49 | — |
| 10 | P1 | working · open · phone | 53 | 1.9% (1.3%–2.7%) | ×1.06 | 0.008 (0.006–0.010) | 0.67 | — |
| 11 | P1 | login · sign · account | 52 | 1.8% (1.2%–2.6%) | ×0.98 | 0.009 (0.007–0.011) | 0.83 | — |
| 12 | P1 | movies · series · shows | 52 | 2.2% (1.6%–3.2%) | ×1.03 | 0.009 (0.007–0.011) | 0.55 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **chromebook · watch · open**
  - 5.1% of complaints in the last 4 weeks are about this (69 of 1347; 95% CI 4.1%–6.4%).
  - Share jumped from 3.4% to 5.2% of complaints in the week of 2026-10-19 (×1.52, p=0.001). It coincides with release 9.87.1, 9.88.0.
  - Costs the average rating about 0.020★ (95% CI 0.017–0.022★) over the last 12 weeks: these reviewers give 1.44★ vs 4.23★ for everyone else.
- **payment · refund · plan**
  - 3.6% of complaints in the last 4 weeks are about this (49 of 1347; 95% CI 2.8%–4.8%).
  - Costs the average rating about 0.019★ (95% CI 0.017–0.022★) over the last 12 weeks: these reviewers give 1.15★ vs 4.23★ for everyone else.
- **ads · movies · shows**
  - 5.1% of complaints in the last 4 weeks are about this (69 of 1347; 95% CI 4.1%–6.4%).
  - Costs the average rating about 0.025★ (95% CI 0.022–0.028★) over the last 12 weeks: these reviewers give 1.43★ vs 4.24★ for everyone else.

**Releases with significantly more complaints than the two before:** 9.82.0 (×1.31), 9.88.0 (×1.39)

**App-wide complaint-rate shifts:** 2026-09-14 down 20.0%→16.6% (release 9.82.0, 9.83.0); 2026-10-26 up 16.6%→19.4% (release 9.88.0, 9.89.0, 9.90.0)

## Paytm

Data up to 2026-11-26 · 28 complete weeks · 65,703 reviews · mean rating 4.471

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | cashback · coins · gold | 80 | 7.9% (6.0%–10.4%) | ×1.06 | 0.013 (0.011–0.016) | 0.88 | — |
| 2 | P0 | cashback · offers · cash back | 68 | 5.6% (4.0%–7.7%) | ×1.07 | 0.010 (0.008–0.012) | 0.79 | — |
| 3 | P0 | bus · flight · booked | 67 | 4.7% (3.3%–6.8%) | ×1.07 | 0.008 (0.006–0.010) | 0.90 | — |
| 4 | P0 | login · 24 · hours | 65 | 4.7% (3.3%–6.8%) | ×1.06 | 0.007 (0.006–0.009) | 0.87 | — |
| 5 | P1 | sound · split · payment | 51 | 2.5% (1.5%–4.1%) | ×1.13 | 0.004 (0.003–0.005) | 0.82 | — |
| 6 | P1 | payment · cashback · charges | 49 | 3.4% (2.2%–5.2%) | ×0.93 | 0.009 (0.007–0.011) | 0.76 | — |
| 7 | P1 | working · open · रहा | 49 | 2.7% (1.7%–4.3%) | ×1.05 | 0.007 (0.005–0.009) | 0.75 | 10.84.5 |
| 8 | P1 | slow · improve · late | 47 | 2.5% (1.5%–4.1%) | ×1.15 | 0.005 (0.003–0.006) | 0.65 | — |
| 9 | P1 | cash back · cashback · platform fees | 46 | 3.0% (1.9%–4.8%) | ×0.98 | 0.007 (0.005–0.008) | 0.67 | — |
| 10 | P1 | working · open · phone | 46 | 2.4% (1.4%–3.9%) | ×1.07 | 0.009 (0.007–0.011) | 0.77 | 10.84.5 |
| 11 | P1 | number · account · blocked | 46 | 2.0% (1.2%–3.5%) | ×1.10 | 0.004 (0.003–0.005) | 0.88 | — |
| 12 | P2 | support · customer · ai | 42 | 2.2% (1.3%–3.7%) | ×1.00 | 0.004 (0.003–0.006) | 0.75 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **cashback · coins · gold**
  - 7.9% of complaints in the last 4 weeks are about this (47 of 592; 95% CI 6.0%–10.4%).
  - Share dropped from 5.8% to 2.7% of complaints in the week of 2026-09-07 (×0.46, p=<0.001). It coincides with release 10.84.5.
  - Share jumped from 2.7% to 7.5% of complaints in the week of 2026-09-28 (×2.80, p=<0.001). It coincides with release 10.85.3, 10.85.5.
  - Costs the average rating about 0.013★ (95% CI 0.011–0.016★) over the last 12 weeks: these reviewers give 1.09★ vs 4.58★ for everyone else.
- **cashback · offers · cash back**
  - 5.6% of complaints in the last 4 weeks are about this (33 of 592; 95% CI 4.0%–7.7%).
  - Costs the average rating about 0.010★ (95% CI 0.008–0.012★) over the last 12 weeks: these reviewers give 1.17★ vs 4.57★ for everyone else.
- **bus · flight · booked**
  - 4.7% of complaints in the last 4 weeks are about this (28 of 592; 95% CI 3.3%–6.8%).
  - Share jumped from 2.2% to 5.0% of complaints in the week of 2026-10-12 (×2.27, p=<0.001). It coincides with release 10.85.5, 10.86.0.
  - Version 10.86.9 reduced it: 0.1% of reviews vs 4.1% before (×0.04, q=<0.001).
  - Costs the average rating about 0.008★ (95% CI 0.006–0.010★) over the last 12 weeks: these reviewers give 1.03★ vs 4.57★ for everyone else.

**Releases with significantly more complaints than the two before:** 10.86.0 (×3.71), 10.86.2 (×3.25), 10.86.7 (×4.10), 10.86.8 (×3.67), 10.87.0 (×6.59), 10.87.1 (×5.32)

**App-wide complaint-rate shifts:** 2026-09-21 down 11.2%→5.7% (release 10.85.3)

## PhonePe

Data up to 2026-11-26 · 28 complete weeks · 99,701 reviews · mean rating 4.416

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | ho · raha · nahi | 68 | 11.6% (9.7%–13.8%) | ×0.94 | 0.039 (0.035–0.042) | 0.71 | — |
| 2 | P1 | ads · many · advertisement | 58 | 3.8% (2.8%–5.2%) | ×1.14 * | 0.006 (0.004–0.007) | 0.61 | — |
| 3 | P1 | open · update · working | 58 | 4.4% (3.3%–5.9%) | ×1.01 | 0.011 (0.009–0.013) | 0.75 | 26.9.25 |
| 4 | P1 | payment · full · better | 57 | 4.4% (3.3%–5.9%) | ×1.05 | 0.008 (0.006–0.009) | 0.60 | — |
| 5 | P1 | cashback · cash back · rewards | 56 | 4.1% (3.0%–5.6%) | ×1.07 | 0.007 (0.006–0.009) | 0.64 | — |
| 6 | P1 | founder · frod · payment | 54 | 4.0% (2.9%–5.5%) | ×0.97 | 0.012 (0.010–0.014) | 0.76 | — |
| 7 | P1 | working · opening · phone | 50 | 2.6% (1.8%–3.9%) | ×1.04 | 0.006 (0.004–0.007) | 0.75 | — |
| 8 | P1 | support · customer · account | 49 | 2.3% (1.5%–3.5%) | ×0.99 | 0.007 (0.006–0.009) | 0.90 | — |
| 9 | P1 | upi · charges · payment | 48 | 1.8% (1.1%–2.9%) | ×1.09 | 0.005 (0.003–0.006) | 0.88 | — |
| 10 | P1 | balance · payment · account | 47 | 1.7% (1.0%–2.7%) | ×1.16 | 0.003 (0.002–0.003) | 0.84 | — |
| 11 | P1 | account · days · bank | 45 | 1.5% (0.9%–2.5%) | ×1.11 | 0.003 (0.002–0.004) | 0.94 | — |
| 12 | P1 | customer · support · care | 45 | 1.8% (1.1%–2.9%) | ×1.07 | 0.004 (0.003–0.006) | 0.80 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **ho · raha · nahi**
  - 11.6% of complaints in the last 4 weeks are about this (110 of 946; 95% CI 9.7%–13.8%).
  - Share jumped from 12.1% to 17.1% of complaints in the week of 2026-08-31 (×1.41, p=<0.001). It coincides with release 26.7.31, 26.8.14.
  - Share dropped from 17.1% to 10.2% of complaints in the week of 2026-11-02 (×0.60, p=<0.001). It coincides with release 26.10.9, 26.1009.5, 26.1023.0, 26.10.23.
  - Costs the average rating about 0.039★ (95% CI 0.035–0.042★) over the last 12 weeks: these reviewers give 1.33★ vs 4.43★ for everyone else.
- **ads · many · advertisement**
  - 3.8% of complaints in the last 4 weeks are about this (36 of 946; 95% CI 2.8%–5.2%).
  - Share is growing ×1.14 per week over the last 8 weeks (95% CI ×1.02–×1.28, p=0.026).
  - Costs the average rating about 0.006★ (95% CI 0.004–0.007★) over the last 12 weeks: these reviewers give 1.61★ vs 4.40★ for everyone else.
- **open · update · working**
  - 4.4% of complaints in the last 4 weeks are about this (42 of 946; 95% CI 3.3%–5.9%).
  - Share jumped from 2.6% to 6.8% of complaints in the week of 2026-10-12 (×2.59, p=<0.001). It coincides with release 26.9.25.
  - Version 26.9.25: 1.3% of its reviews report this vs 0.2% on 26.8.28, 26.9.11 (×8.13, q=<0.001).
  - Version 26.10.9 reduced it: 0.1% of reviews vs 0.6% before (×0.26, q=0.024).
  - Costs the average rating about 0.011★ (95% CI 0.009–0.013★) over the last 12 weeks: these reviewers give 1.31★ vs 4.40★ for everyone else.

**Releases with significantly more complaints than the two before:** 26.7.31 (×1.69), 26.1023.4 (×3.14), 26.1023.9 (×2.36)

## Swiggy

Data up to 2026-11-26 · 28 complete weeks · 88,906 reviews · mean rating 3.579

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | delivery · late · order | 74 | 7.8% (6.8%–8.8%) | ×1.04 | 0.044 (0.041–0.048) | 0.64 | 8.9.2 |
| 2 | P0 | order · food · customer | 71 | 4.2% (3.5%–5.0%) | ×1.04 | 0.025 (0.022–0.028) | 0.87 | 9.0.0, 8.9.2 |
| 3 | P0 | zomato · order · delivery | 70 | 5.2% (4.4%–6.1%) | ×1.04 | 0.033 (0.030–0.036) | 0.76 | 8.9.2 |
| 4 | P0 | order · delivery · food | 70 | 4.7% (4.0%–5.5%) | ×1.02 | 0.030 (0.027–0.033) | 0.82 | 8.9.2 |
| 5 | P0 | customer · support · delivery | 68 | 6.3% (5.5%–7.3%) | ×1.01 | 0.043 (0.040–0.047) | 0.64 | 9.0.0 |
| 6 | P0 | high · charges · price | 63 | 5.1% (4.4%–6.0%) | ×0.98 | 0.029 (0.027–0.032) | 0.73 | — |
| 7 | P0 | customer · support · care | 61 | 2.9% (2.4%–3.6%) | ×1.05 | 0.020 (0.017–0.022) | 0.69 | — |
| 8 | P0 | order · delivery · food | 61 | 2.2% (1.8%–2.9%) | ×1.06 | 0.013 (0.011–0.015) | 0.79 | 8.9.2 |
| 9 | P1 | login · order · many | 57 | 2.5% (1.9%–3.1%) | ×1.02 | 0.014 (0.012–0.016) | 0.71 | — |
| 10 | P1 | order · delivery · hour | 56 | 2.2% (1.7%–2.8%) | ×1.03 | 0.015 (0.013–0.017) | 0.67 | 9.0.0 |
| 11 | P1 | order · bhi · nhi | 56 | 2.5% (2.0%–3.1%) | ×0.97 | 0.018 (0.016–0.021) | 0.78 | — |
| 12 | P1 | instamart · order · customer | 55 | 1.8% (1.3%–2.3%) | ×1.04 | 0.010 (0.009–0.012) | 0.77 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **delivery · late · order**
  - 7.8% of complaints in the last 4 weeks are about this (221 of 2849; 95% CI 6.8%–8.8%).
  - Version 8.9.2: 7.2% of its reviews report this vs 1.9% on 4.120.1, 4.120.3 (×3.92, q=<0.001).
  - Costs the average rating about 0.044★ (95% CI 0.041–0.048★) over the last 12 weeks: these reviewers give 1.28★ vs 3.66★ for everyone else.
- **order · food · customer**
  - 4.2% of complaints in the last 4 weeks are about this (119 of 2849; 95% CI 3.5%–5.0%).
  - Version 9.0.0: 6.5% of its reviews report this vs 0.9% on 4.121.2, 4.122.0 (×7.63, q=0.001).
  - Version 8.9.2: 4.0% of its reviews report this vs 0.8% on 4.120.1, 4.120.3 (×5.00, q=0.002).
  - Costs the average rating about 0.025★ (95% CI 0.022–0.028★) over the last 12 weeks: these reviewers give 1.06★ vs 3.64★ for everyone else.
- **zomato · order · delivery**
  - 5.2% of complaints in the last 4 weeks are about this (148 of 2849; 95% CI 4.4%–6.1%).
  - Version 8.9.2: 6.6% of its reviews report this vs 1.0% on 4.120.1, 4.120.3 (×6.55, q=<0.001).
  - Costs the average rating about 0.033★ (95% CI 0.030–0.036★) over the last 12 weeks: these reviewers give 1.07★ vs 3.65★ for everyone else.

**Releases with significantly more complaints than the two before:** 4.92.0 (×2.03), 4.82.1 (×2.01), 8.9.2 (×3.34), 9.0.0 (×3.75)

## Zomato

Data up to 2026-11-26 · 27 complete weeks · 150,516 reviews · mean rating 4.006

| # | Tier | Issue | Priority | Share last 4 wk (95% CI) | Growth/wk | Rating drag ★ (95% CI) | Severity | Regressed in |
|---|---|---|---|---|---|---|---|---|
| 1 | P0 | order · delivery · food | 80 | 6.3% (5.4%–7.2%) | ×1.03 | 0.030 (0.027–0.033) | 0.82 | — |
| 2 | P0 | order · delivery · customer | 72 | 4.9% (4.2%–5.8%) | ×1.00 | 0.026 (0.024–0.028) | 0.84 | — |
| 3 | P0 | delivery · late · order | 69 | 5.1% (4.3%–6.0%) | ×1.01 | 0.022 (0.020–0.024) | 0.66 | — |
| 4 | P0 | customer · support · care | 67 | 4.7% (3.9%–5.5%) | ×1.01 | 0.027 (0.025–0.029) | 0.65 | — |
| 5 | P0 | charges · platform · price | 65 | 4.2% (3.5%–5.0%) | ×0.98 | 0.020 (0.018–0.022) | 0.77 | — |
| 6 | P0 | charges · restaurant · delivery | 64 | 1.8% (1.4%–2.4%) | ×1.07 | 0.008 (0.006–0.009) | 0.93 | — |
| 7 | P0 | order · delivered · delivery | 64 | 3.7% (3.1%–4.5%) | ×1.01 | 0.018 (0.017–0.021) | 0.66 | — |
| 8 | P0 | food · ordered · support | 64 | 2.5% (2.0%–3.1%) | ×1.02 | 0.014 (0.012–0.016) | 0.85 | — |
| 9 | P0 | customer · support · food | 62 | 3.1% (2.5%–3.8%) | ×1.03 | 0.014 (0.013–0.016) | 0.69 | — |
| 10 | P0 | ordered · biryani · chicken | 61 | 2.4% (1.9%–3.0%) | ×1.04 | 0.011 (0.009–0.012) | 0.70 | — |
| 11 | P0 | order · bhi · nhi | 60 | 3.0% (2.4%–3.7%) | ×0.97 | 0.016 (0.014–0.018) | 0.79 | — |
| 12 | P1 | cash delivery · cod · delivery available | 60 | 3.4% (2.8%–4.1%) | ×0.98 | 0.016 (0.015–0.018) | 0.69 | — |

\* statistically significant trend (p < 0.05)

**Evidence for the top 3:**

- **order · delivery · food**
  - 6.3% of complaints in the last 4 weeks are about this (178 of 2833; 95% CI 5.4%–7.2%).
  - Costs the average rating about 0.030★ (95% CI 0.027–0.033★) over the last 12 weeks: these reviewers give 1.03★ vs 4.00★ for everyone else.
- **order · delivery · customer**
  - 4.9% of complaints in the last 4 weeks are about this (140 of 2833; 95% CI 4.2%–5.8%).
  - Costs the average rating about 0.026★ (95% CI 0.024–0.028★) over the last 12 weeks: these reviewers give 1.05★ vs 4.00★ for everyone else.
- **delivery · late · order**
  - 5.1% of complaints in the last 4 weeks are about this (144 of 2833; 95% CI 4.3%–6.0%).
  - Costs the average rating about 0.022★ (95% CI 0.020–0.024★) over the last 12 weeks: these reviewers give 1.41★ vs 3.99★ for everyone else.

**Releases with significantly more complaints than the two before:** 18.7.3 (×2.31), 19.8.0 (×1.16), 19.9.7 (×1.20), 27.8.1 (×2.79)

**App-wide complaint-rate shifts:** 2026-06-08 up 13.7%→17.5% (release 19.0.7, 19.6.6, 19.6.7, 19.6.8, 19.6.9, 19.7.0); 2026-08-03 up 17.5%→19.0% (release 19.7.9, 19.8.0); 2026-10-12 down 19.0%→17.0% (release 19.9.2, 19.9.3, 19.9.4, 19.9.5, 19.9.6)

## Checks

| Check | Result | Details |
|---|---|---|
| digilocker: ≥ 8 weeks of history for trends | ✅ pass | 100 weeks |
| digilocker: every issue has evidence claims | ✅ pass | 138 claims |
| digilocker: release dates inferred | ✅ pass | 40 versions |
| digilocker: no alerts on 'general dissatisfaction' | ✅ pass |  |
| digilocker: alert volume plausible (≤ 20% of issues) | ✅ pass | 1 of 48 |
| gpay: ≥ 8 weeks of history for trends | ✅ pass | 28 weeks |
| gpay: every issue has evidence claims | ✅ pass | 146 claims |
| gpay: release dates inferred | ✅ pass | 58 versions |
| gpay: no alerts on 'general dissatisfaction' | ✅ pass |  |
| gpay: alert volume plausible (≤ 20% of issues) | ✅ pass | 7 of 40 |
| irctc: ≥ 8 weeks of history for trends | ✅ pass | 16 weeks |
| irctc: every issue has evidence claims | ✅ pass | 176 claims |
| irctc: release dates inferred | ✅ pass | 19 versions |
| irctc: no alerts on 'general dissatisfaction' | ✅ pass |  |
| irctc: alert volume plausible (≤ 20% of issues) | ✅ pass | 5 of 40 |
| netflix: ≥ 8 weeks of history for trends | ✅ pass | 16 weeks |
| netflix: every issue has evidence claims | ✅ pass | 99 claims |
| netflix: release dates inferred | ✅ pass | 40 versions |
| netflix: no alerts on 'general dissatisfaction' | ✅ pass |  |
| netflix: alert volume plausible (≤ 20% of issues) | ✅ pass | 0 of 46 |
| paytm: ≥ 8 weeks of history for trends | ✅ pass | 28 weeks |
| paytm: every issue has evidence claims | ✅ pass | 158 claims |
| paytm: release dates inferred | ✅ pass | 48 versions |
| paytm: no alerts on 'general dissatisfaction' | ✅ pass |  |
| paytm: alert volume plausible (≤ 20% of issues) | ✅ pass | 0 of 51 |
| phonepe: ≥ 8 weeks of history for trends | ✅ pass | 28 weeks |
| phonepe: every issue has evidence claims | ✅ pass | 124 claims |
| phonepe: release dates inferred | ✅ pass | 51 versions |
| phonepe: no alerts on 'general dissatisfaction' | ✅ pass |  |
| phonepe: alert volume plausible (≤ 20% of issues) | ✅ pass | 0 of 48 |
| swiggy: ≥ 8 weeks of history for trends | ✅ pass | 28 weeks |
| swiggy: every issue has evidence claims | ✅ pass | 77 claims |
| swiggy: release dates inferred | ✅ pass | 50 versions |
| swiggy: no alerts on 'general dissatisfaction' | ✅ pass |  |
| swiggy: alert volume plausible (≤ 20% of issues) | ✅ pass | 0 of 29 |
| zomato: ≥ 8 weeks of history for trends | ✅ pass | 27 weeks |
| zomato: every issue has evidence claims | ✅ pass | 59 claims |
| zomato: release dates inferred | ✅ pass | 71 versions |
| zomato: no alerts on 'general dissatisfaction' | ✅ pass |  |
| zomato: alert volume plausible (≤ 20% of issues) | ✅ pass | 0 of 28 |

_Generated 2026-11-27 22:04 UTC by Hindsight._
