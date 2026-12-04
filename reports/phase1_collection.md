# Phase 1 — Data collection report

**Health: 8/8 checks passed** (⚠️ = warning, not a blocker)

Apps in catalogue: **22** · reviews stored: **344,600** (Google Play 340,600, App Store 4,000)

## Per-app summary

🔒 = held-out "final exam" app. *Sample avg* is the average star rating of the reviews we collected; *store avg* is the overall Play rating. They differ on purpose: recent written reviews skew negative (this is the selection bias we must state in every finding).

| app | installs (public bucket) | store avg | play reviews | apple reviews | play date range | days | reviews/day | has version | versions | sample avg | dev replies |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digilocker | 100,000,000+ | 4.21 | 25,000 | 500 | 2025-01-22 → 2026-11-26 | 673 | 37 | 79% | 113 | 3.66 | 47% |
| gpay | 1,000,000,000+ | 4.64 | 61,000 | 500 | 2026-08-28 → 2026-11-26 | 90 | 678 | 98% | 386 | 4.50 | 3% |
| irctc | 100,000,000+ | 3.67 | 48,400 | 500 | 2026-07-29 → 2026-11-26 | 120 | 403 | 84% | 134 | 3.56 | 2% |
| netflix | 1,000,000,000+ | 4.69 | 35,800 | 500 | 2026-07-29 → 2026-11-26 | 120 | 298 | 81% | 379 | 4.18 | 0% |
| paytm | 500,000,000+ | 4.70 | 34,400 | 500 | 2026-08-28 → 2026-11-26 | 90 | 382 | 90% | 165 | 4.56 | 96% |
| phonepe | 1,000,000,000+ | 4.43 | 43,200 | 500 | 2026-08-28 → 2026-11-26 | 90 | 480 | 82% | 163 | 4.40 | 25% |
| swiggy | 100,000,000+ | 4.51 | 35,800 | 500 | 2026-08-28 → 2026-11-26 | 90 | 398 | 90% | 205 | 3.64 | 100% |
| zomato | 100,000,000+ | 4.57 | 57,000 | 500 | 2026-08-28 → 2026-11-26 | 90 | 633 | 91% | 281 | 3.96 | 15% |

## Health checks

| check | result | details |
|---|---|---|
| Apps collected so far have Google Play reviews | ✅ pass | 8 collected |
| Every app found on the App Store | ✅ pass | all good |
| No duplicate review ids | ✅ pass | 0 duplicates |
| Every review has a timestamp | ✅ pass | 0 missing |
| App version known for ≥60% of Play reviews (needed for 'which release broke it') | ✅ pass | all good |
| ≥90 days of history per app (needed for the Phase 5 backtest) | ✅ pass | all good |
| Reviews with text | ✅ pass | 0.0% empty |
| Collection runs finished cleanly | ✅ pass | all good |

## Rating mix: collected reviews vs whole store

Share of 1★ in the reviews we collected vs in the store's full histogram. A big gap is normal — it tells us how unrepresentative written reviews are.

| app | 1★ in collected | 1★ in store | 4–5★ in collected |
|---|---|---|---|
| digilocker | 26% | 11% | 65% |
| gpay | 6% | 4% | 88% |
| irctc | 29% | 26% | 63% |
| netflix | 13% | 3% | 79% |
| paytm | 8% | 4% | 89% |
| phonepe | 9% | 7% | 85% |
| swiggy | 28% | 5% | 65% |
| zomato | 19% | 4% | 74% |

## Sample reviews (newest, 1–2★)

**digilocker**
- 1★ · v9.5.0 · 2026-11-26 — Not fatching any document, even I entered all details correctly....
- 1★ · v? · 2026-11-26 — storage is very less and ui ux not friendly with user
- 1★ · v? · 2026-11-26 — fully error olny come not good


_Generated 2026-11-27 19:39 UTC by Hindsight._
