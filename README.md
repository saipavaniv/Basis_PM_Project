# Basis

**A product-investigation workspace for PMs. It turns public app reviews into evidence-backed problems, tests your hypotheses against them, and grades its own predictions against what actually happened.**

Most review tools stop at "here are your themes". Basis treats every finding as a claim that needs evidence:

- **Denominators everywhere.** Each number is shown as a count out of a total (e.g. 506 of 3,737), with an interval.
- **Named tests.** Each claim names the statistical test behind it.
- **Verdicts on hypotheses.** You can test a hypothesis or challenge a finding and get a computed verdict, not an AI opinion.
- **Self-grading.** The whole analysis is re-run "as of" past weeks and scored on the weeks that followed: the Product Understanding Score.
- **Self-improvement.** A Karpathy-style autoresearch loop tunes the analysis. It keeps a change only if it wins on the same past data, then checks the gain on apps it never saw.

## What you can do

| Area | What it does |
|---|---|
| **Projects** | Four kinds of source: **app stores** (type an app name or store link, check the matched Google Play / App Store listings), **websites and communities** (subreddits via Reddit's API, Discourse forums, Hacker News, YouTube comments, RSS feeds, and review pages marked up with schema.org; robots.txt respected, sites whose terms forbid scraping refused with a pointer to their export, SSRF-guarded), **GitHub repositories** (issues and comments, versions picked up from the text), and **file uploads** (CSV, TSV or JSON of support tickets, NPS or survey answers, with a column mapping). Web sources can also be added next to an app's store reviews. Collection and analysis run in a separate process, so the workspace stays fast. |
| **Churn radar** | Reviews where people say they're leaving ("uninstalled", "switching to Zomato", "cancelled my subscription", "chhod diya"), with troubleshooting lookalikes ("uninstalled and reinstalled") excluded. Which problems drive them (lift, Fisher + FDR), which competitor they name, a problem → competitor flow diagram, the weekly trend, and a rough users/revenue-at-risk range. |
| **Root cause** | For any problem: a **fishbone diagram built from data** (release and platform, journey step, outside parties, what users describe, language, timing). Each factor passed Fisher's exact test with FDR control and is coloured by strength. Then a **5 Whys chain** where every step is a computation: change decomposition by segment, sub-themes by k-means, cause phrases after "because / after / kyunki", and an **"is it us or the world?"** difference-in-differences against the same problem in competitor projects. The chain stops where the evidence stops. A plain-English **bottom line** sits on top (what's happening, whose problem it is, where it started, what to do next, how long to wait after a fix), and a copy-ready engineering ticket at the side. |
| **Release watch** | Every new release is watched review by review with Wald's sequential probability ratio test, so a regression is flagged days after release instead of at month-end. The same test is replayed over every past release to show how many regressions it catches and how fast. |
| **Prioritise** | Impact sizing ("about 12K users affected, range 4K–34K") from complaints and an editable review-rate assumption, plus a RICE score (reach × impact × confidence ÷ effort) pre-filled from the evidence; the PM types the effort. CSV export. |
| **Strategy** | Competitor gap by journey step, complaints and praise side by side (where Swiggy users praise what Zomato users complain about), the same problems in both apps, and feature requests grouped into themes. |
| **Fix planner** | How many weeks of reviews after a fix you need to see a 20% drop, before claiming success (two-proportion power analysis). |
| **Ask** | A plain-language question ("why are refunds rising?") answered from the project's evidence, citing the problems it used. The AI may only reuse numbers that appear in the evidence; otherwise the evidence itself is shown. |
| **Reviews** | Shows the funnel from raw reviews to evidence, data coverage per store, and missing metadata (stated, never guessed). Includes an explorer with filters and multilingual **search by meaning**. Each review keeps its original text, the cleaned text and the translation separately. |
| **Issues → Evidence Inspector** | For each problem: share with 95% CI, trend and growth rate, change points, releases that made it worse or better, rating cost and rating sensitivity. Also shows distributions by rating, language and version, and its limitations. **Why each review was assigned** (similarity vs. the threshold vs. the runner-up problem), borderline members, and unassigned complaints that may belong. Editors can confirm reviews, move them, reject them, or create a custom category. Those labels become measured precision and agreement (ARI/NMI). |
| **Priority** | Transparent: reach × severity × momentum × confidence, each component visible. You can move the weights to see how the ranking changes. |
| **Hypotheses** | "OTP failures are the primary reason for negative reviews in the latest version" becomes an **editable test spec** (problem, population, comparison). Before testing, Basis checks the claim is **grounded**: how many complaints actually use its words, and whether the complaints nearest to it in meaning sit in the matched problem. A claim nobody makes can't come back "supported". The backend computes the test with an exact binomial, Fisher or Mann-Whitney test. You get a verdict (supported / partially supported / not supported / inconclusive) with counts, supporting and contradicting reviews, and limitations. Results are saved and reproducible. |
| **Challenge a finding** | "Is this OTP or network?" runs four checks: co-mention lift, distance in embedding space, weekly co-movement, and ratings. |
| **Compare** | Two versions (iOS and Android releases are kept apart: each release is only compared with earlier releases on the same store), two time windows, two languages, or two apps over the same calendar window (problems matched across apps by meaning). Rows are FDR-controlled. |
| **Forecast** | Next-4-week share per problem with split-conformal intervals, always next to that model's backtest track record on this app (MAE, RMSE, directional accuracy, interval coverage, alert precision/recall/F1). |
| **Decisions** | Problem → evidence (frozen at decision time) → decision → expected outcome → follow-ups → an outcome check (before/after, Fisher test, "not proof of cause"). |
| **Reports** | Pick, order and annotate sections, preview them, and export a PDF built from the same blocks. |
| **Lab** | Backtest components, the self-improving loop's history, the recipe it changed, and the hold-out final exam. |
| **Workspace** | Accounts, roles (owner / editor / viewer), invite links, **forgot password by email** (one-time, 30-minute, hashed reset links; any SMTP server, e.g. Gmail), an activity feed, ⌘K search across everything, and a status bar with API health, running jobs and the current recipe. |

## Results on real data

These are from a run on 8 Indian apps (dev) plus 4 hold-out apps, ~25–50k reviews each:

- **Backtest:** PUS 50.7 (95% CI 44.5–55.4) across 20 walk-forward folds. Priority ranks predicted future rating damage with Spearman ρ = +0.66.
- **Self-improving loop:**
  - 25 experiments, 2 kept; dev PUS went from 50.7 to **56.2**.
  - Hold-out apps (never used in search): **+1.5, P(better) = 1.00**. The gain transfers.
  - The loop's main discovery was that a simple EWMA forecaster beats the gradient-boosted ensemble on short weekly histories.
- **Weak spot, shown in the product rather than hidden:** detecting problems before they rise is barely better than chance (AP 0.10 vs. a 0.07 base rate).

## Run it

You need Python 3.10+ and Node 20+.

```powershell
# backend
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                 # 137 tests, offline
python -m basis serve               # API on http://127.0.0.1:8000  (docs at /docs)

# frontend (second terminal)
cd web
npm install
npm run dev                         # http://localhost:3100 → create the owner account
```

Optional: `copy .env.example .env` and add an LLM key (a free Gemini key works; see the file). It is used only to name problems, parse hypotheses and write grounded briefs. **Every number is computed without it.** `python -m basis llm-check` makes one test call and tells you exactly what's wrong if it fails.

For the fastest pages, run the production build instead of the dev server: `npm run build` then `npm start`.

Upgrading from the project's former name: `python -m basis db merge data/hindsight.db` copies an older database into `data/basis.db` (once; safe to re-run).

Everything also runs from the command line, which is how data is collected and graded in bulk:

```powershell
python -m basis collect --app netflix --max-reviews 25000 --min-history-days 180
python -m basis clean
python -m basis understand --app netflix
python -m basis evidence --app netflix
python -m basis backtest                       # Product Understanding Score
python -m basis research init
python -m basis research run --experiments 25 --fast-only
python -m basis research final                 # hold-out exam
python -m basis report phase1 … phase6         # markdown reports
```

Docker: `docker compose up --build` gives you the API on :8000 and the app on :3100. Add `--profile postgres` to run on PostgreSQL. Migrations: `alembic upgrade head` (new database) or `alembic stamp head` (existing local database).


## Put it online for free

Website on Vercel, backend on your own computer through a free Cloudflare tunnel, with a one-click read-only demo account for visitors. See **[DEPLOY.md](DEPLOY.md)**; going online after setup is a double-click on `go-public.bat`.

## Security

Built to be safe to run on a laptop or a small shared server:

- **Sign-in:** scrypt password hashing, HMAC-signed sessions (7 days) that are revoked on password change, role change, removal or "sign out of all devices". Passwords need 10+ characters and common ones are refused.
- **Brute force:** 5 wrong passwords for an account (or 20 from one address) in 15 minutes locks sign-in for 15 minutes. Unknown emails take the same time to check, so emails can't be discovered.
- **Exposure:** API and web app listen on 127.0.0.1 only. The owner account can only be created from the machine itself. API docs are off unless `BASIS_DOCS=1`.
- **Requests:** tokens only in the `Authorization` header (never in URLs or logs), body size limits (1 MB; 64 MB for uploads), per-user rate limits on AI and statistics endpoints, no stack traces in responses.
- **Browser:** Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`, `no-referrer`, `no-store` on API responses.
- **Secrets:** keys live only in `.env`; `.env`, the database, uploads and `data/.secret_key` are git-ignored. `llm-check` never prints keys.

## How it works

```mermaid
flowchart LR
  A[App link] --> B[Collect<br/>Play + App Store, resumable]
  B --> C[Clean<br/>PII masking · language & Hinglish · spam/dupes/low-info]
  C --> D[Understand<br/>multilingual-e5 → language centring → UMAP → HDBSCAN<br/>merge/split/rescue → c-TF-IDF names]
  D --> E[Evidence<br/>quasi-binomial trends · PELT change points · release effects<br/>Fisher + BH-FDR · bootstrap rating drag · priority · claims]
  E --> W[Workspace: inspector · hypotheses · challenge · compare · forecast · decisions · reports]
  D -. as of past week T .-> F[Backtest<br/>predict T→T+4w, grade on reality → PUS]
  E -. same code .-> F
  F --> G[Autoresearch<br/>propose → backtest → keep only paired-bootstrap wins]
  G -- better config/recipe.yaml --> D & E
```

1. **Collect.** Google Play gives deep history; Apple's public feed only the newest ~500 reviews. Collection saves every page with a resume token and has hard network deadlines.
2. **Clean.** Personal data is masked (Indian phone formats, UPI, Aadhaar, PAN, cards, emails). Language is detected by script, a Hinglish lexicon, then Lingua. Spam, duplicates and low-information reviews are *flagged*, never deleted. Snapshots are SHA-256-fingerprinted.
3. **Understand.**
   - 1–3★ specific complaints are embedded with `intfloat/multilingual-e5-base`, so "OTP नहीं आ रहा" and "OTP not coming" sit together.
   - Vectors are centred per language so problems group across languages, not by language.
   - UMAP and HDBSCAN find the problems. Conservative merge, oversized split and threshold-based rescue tidy the groups.
   - Representatives are chosen by MMR and names come from c-TF-IDF. With a key, an LLM names each problem in three layers (symptom / problem / user need) and a blind purity judge checks it.

   This is the same architecture as BERTopic, implemented directly, with controls BERTopic lacks (language centring, deterministic UMAP, merge/split gates).
4. **Evidence.**
   - Growth: quasi-binomial logistic regression (over-dispersion corrected) plus Mann–Kendall.
   - Change points: exact PELT with an over-dispersion-aware binomial cost and likelihood-ratio tests.
   - Release attribution: release dates inferred from review onset, Fisher exact tests for every version × problem, Benjamini–Hochberg across all tests.
   - Rating drag: multinomial bootstrap.
   - Sensitivity: OLS with HC3 robust errors.
   - Alerts: FDR-controlled surges.
   - Claims are produced by templates from these numbers. An optional LLM brief is rejected if it contains any number not in the claims.
5. **Backtest (fixed harness).**
   - For the last three 4-week windows of each app, the whole analysis is rebuilt from data before the cutoff only: re-clustering, language centring fitted on the past, future complaints assigned to past problems.
   - Forecasts come from EWMA, a damped GLM, or gradient-boosted trees with Poisson loss trained on the app's own rolling origins, with split-conformal intervals.
   - **PUS** = 100 × (0.20 coverage + 0.25 forecast skill + 0.20 rising-problem AP + 0.20 priority→future-rating-damage ρ + 0.15 calibration). It has a fold bootstrap CI and sanity gates against "one giant cluster" gaming.
6. **Autoresearch** ([Karpathy's pattern](https://github.com/karpathy/autoresearch)):
   - `config/recipe.yaml` is the only editable file. The harness and score are off-limits.
   - Proposers: an LLM that reads `research/program.md` and the lab notebook, adaptive local search, or Optuna TPE.
   - Keep rule: ΔPUS ≥ 0.25 with paired-bootstrap P(better) ≥ 0.8 on the same folds, plus the sanity gates. Ties go to the simpler recipe.
   - Everything is logged to `research/results.tsv` (and to MLflow if `MLFLOW_TRACKING_URI` is set).
   - Hold-out apps are only used by `research final`.

## Evaluation

| Component | How it's measured |
|---|---|
| Problem assignment | Precision per problem from human audits (Wilson CI), micro/macro. Recall is not claimed without exhaustive labels. |
| Grouping | Run-to-run stability (ARI), agreement with human groups (ARI, NMI), LLM purity judge, sanity gates |
| Emerging-problem detection | Alert precision, recall and F1, plus average precision vs. base rate, on walk-forward folds |
| Forecasting | MAE, RMSE and directional accuracy vs. a naive baseline; interval coverage (calibration) |
| Prioritisation | Spearman ρ and NDCG@10 between priority before T and rating damage after T |
| Hypothesis tests | Exact tests with stated populations and denominators; reproducible from the saved spec and analysis run |
| Autoresearch | Paired-bootstrap improvement on dev, regression check on hold-out apps, full experiment log |
| Backend | Per-route p50/p95 latency at `/api/system/latency`; `Server-Timing` header on every response |

## Engineering decisions

- **SQLite locally, PostgreSQL in deployment** (SQLAlchemy Core and Alembic). **No pgvector yet:** each project holds ≤ ~50k vectors, and searching them in memory takes milliseconds.
- **No Redis/Celery.** It isn't justified on one machine. A thread pool with job state stored in the database and live progress over SSE is enough.
- **LLMs interpret, never compute.** They name problems, help parse hypotheses into an editable spec, and rephrase claims (grounding-checked). All statistics come from the backend.
- **Human labels don't silently rewrite statistics.** They change review lists and are measured as accuracy, so every number stays reproducible from an analysis run.

## Project layout

```
basis/
  collect/  clean/  understand/      Phases 1–3: data → problems
  evidence/                          statistics, release effects, priority, claims
  backtest/                          fixed harness, forecasting, PUS scoring
  research/                          proposers + keep/discard loop
  workbench/                         inspector, hypotheses, challenge, compare, forecast, decisions, reports
  api/                               FastAPI app, auth deps, background jobs
  auth.py  recipe.py  db.py  cli.py
web/                                 Next.js 15 · TypeScript · Tailwind v4 · Radix (shadcn-style) · Recharts · SWR
config/recipe.yaml                   the one file the loop edits
research/program.md                  instructions for the research agent; results.tsv = lab notebook
migrations/                          Alembic
tests/                               137 offline tests (synthetic apps with planted regressions)
```

## Limitations

- Reviewers are self-selected and over-represent strong opinions; rates describe reviewers, not all users.
- App Store history is capped at ~500 reviews per country; version and language are sometimes missing (stated, never guessed).
- Release effects, alerts and comparisons are FDR-controlled **associations**, not causal effects. Rating drag is an upper bound.
- Collecting reviews at scale sits in a grey area of store terms. Collect modestly and don't republish raw review text.
