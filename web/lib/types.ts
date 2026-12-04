/** Shapes returned by the Basis API (see basis/api/app.py). */

export type Role = "owner" | "editor" | "viewer";
export interface User { user_id: number; email: string; name: string; role: Role; created_at: string; last_seen_at?: string | null }
export interface Session { token: string; user: User }

export interface Project {
  app_key: string; name: string; category: string | null; holdout: boolean; play_id: string | null; apple_id: string | null;
  icon: string | null; source?: "store" | "github" | "csv" | "web"; github?: { owner: string; repo: string } | null;
  web?: { kind: string; url: string; label: string | null }[];
  reviews: number; first_review: string | null; last_review: string | null; created_at: string | null;
  status: "analysed" | "collected" | "empty"; issues: number | null; alerts: number | null;
  tiers: Record<string, number> | null; as_of: string | null; top: { issue_id: number; title: string; priority: number; tier: Tier }[];
  score: { pus: number; split: string } | null; job: { job_id: string; status: string; progress: number; message: string } | null;
}

export type Tier = "P0" | "P1" | "P2" | "P3";

export interface Trend { slope: number; se: number; z: number; p: number; growth: number; growth_lo: number; growth_hi: number; weeks: number; window_weeks: number }
export interface ChangePoint { index: number; week: string; before: number; after: number; ratio: number; direction: "up" | "down"; p_value: number; releases_near: string[] }
export interface Claim { type: string; strength: string; text: string; test?: string; issue_id: number }
export interface PriorityParts { score: number; reach: number; severity: number; momentum: number; confidence: number; actionable: boolean }

export interface IssueCard {
  issue_id: number; title: string; auto_title?: string | null; category: string | null; tier: Tier; rank: number;
  priority: number; priority_parts: PriorityParts; share_recent: number; share_recent_ci: [number, number]; total: number;
  k_recent: number; n_recent: number; growth_per_week: number; trend_p: number; severity: number; drag: number | null;
  drag_ci: [number, number] | null; alert: boolean; spark: number[]; keywords: string[]; coherence: number | null;
  change_points: number; regressions: string[];
}

export interface Overview {
  app: string; app_name: string; as_of: string; weeks: string[];
  series: { total: number[]; complaints: number[]; complaint_rate: number[]; rating: (number | null)[] };
  change_points: ChangePoint[]; mean_rating: number; reviews_total: number; complaints_total: number;
  alerts: { issue_id: number; title: string; lift: number; q: number; k_recent: number; rate_recent: number; rate_base: number }[];
  top_issues: IssueCard[]; brief: { headline?: string; bullets?: string[]; watch?: string; grounded?: boolean } | null;
  summary: { issues: number; tiers: Record<string, number>; alerts: number; weeks: number; rising: number; falling: number;
    version_regressions: number; version_tests: number; releases: number; claims: number };
  versions: { timeline: Release[]; flagged: { version: string; ratio: number; complaint_rate: number; baseline_rate: number }[] };
  release_markers: { version: string; released: string }[]; run_id: string; evidence_id: string;
}

export interface Release { version: string; released: string; last_seen: string; reviews: number; complaints: number; mean_rating: number; complaint_rate: number }

export interface ReviewCard {
  review_id: string; app_key: string; store: "play" | "apple" | "github" | "csv"; rating: number; title: string | null; original_text: string | null;
  text_clean: string | null; translation: string | null; created_at: string; app_version: string | null; version_key: string | null;
  thumbs_up: number | null; reply_text: string | null; lang: string | null; script: string | null; lang_confidence: number | null;
  is_low_info: boolean | null; is_spam: boolean | null; is_duplicate: boolean | null; keep: boolean | null; pii_masked: boolean | null;
  missing: string[]; issue_id: number | null; assignment: { issue_id: number; similarity: number | null; how: string } | null;
  why: Why | null; label?: Label | null; moved_in?: boolean; similarity_to_issue?: number; threshold?: number;
  similarity?: number | null; issue_title?: string | null;
}
export interface Why { issue_id: number; similarity: number | null; threshold: number | null; nearest_issue: number; runner_up: number | null; runner_up_similarity: number | null; margin: number | null }
export interface Label { action: "confirm" | "move" | "reject"; target_issue_id: number | null; target_custom_id: number | null; note: string | null; created_at: string }

export interface Page<T> { total: number; limit: number; offset: number; items: T[] }

export interface Facets {
  total: number; by_store: Record<string, number>; by_rating: Record<string, number>; by_lang: Record<string, number>;
  versions: { version: string; reviews: number }[];
  funnel: { collected: number; cleaned: number; kept: number; complaints: number; in_an_issue: number };
  quality: Record<string, number>;
  missing: { version: number; version_share: number; language_undetermined: number };
  coverage: { store: string; first: string; last: string; reviews: number }[];
  ingestion: { id: number; store: string; started_at: string; finished_at: string | null; fetched: number; inserted: number; status: string; message: string | null }[];
}

export interface Inspection {
  issue_id: number; title: string; auto_title: string | null; category: string | null; share_recent: number;
  share_recent_ci: [number, number]; k_recent: number; n_recent: number; share_all: number; total: number; trend: Trend & { mann_kendall: { tau: number; p: number } };
  change_points: ChangePoint[]; severity: number; severity_text: number;
  impact: { drag: number; drag_ci: [number, number]; reviews: number; issue_mean: number | null; rest_mean: number | null; window_weeks: number } | null;
  sensitivity: { stars_per_pp: number; ci: [number, number]; weeks: number } | null; priority: PriorityParts;
  series: { count: number[]; share: number[] }; versions: { regressions: VersionEffect[]; fixes: VersionEffect[] };
  alert: { fired: boolean; lift: number; q: number; rate_recent: number; rate_base: number; k_recent: number } | null;
  tier: Tier; rank: number; keywords: string[]; coherence: number | null; claims: Claim[]; symptom: string | null;
  problem: string | null; user_need: string | null; weeks: string[]; weekly_complaints?: number[];
  denominators: { issue_reviews: number; complaints: number; reviews: number; recent_window_weeks: number };
  distributions: { rating: Record<string, number>; language: { lang: string; count: number }[]; store: Record<string, number>;
    version: { version: string; count: number; share_of_issue: number; rate_in_version: number }[]; version_missing: number };
  assignment: { threshold: number | null; ambiguous: ReviewCard[]; nearby_unassigned: ReviewCard[]; explained: boolean };
  examples: ReviewCard[]; labels: LabelQuality | null; limitations: string[]; run_id: string;
}
export interface VersionEffect { version: string; baseline: string[]; issue_id: number; k: number; n: number; rate: number; base_rate: number; lift: number; ci: [number, number]; q_up: number; q_down: number }
export interface LabelQuality { inspected: number; correct: number; moved: number; rejected: number; precision: number; ci: [number, number] }

export interface HypothesisSpec {
  kind: "primary_driver" | "change" | "rating_impact"; direction: "up" | "down" | null; issue_ids: number[]; issue_query: string;
  population: Population; comparison: Population | null; min_effect: number;
}
export interface Population {
  rating_max: number | null; rating_min: number | null; versions: string[] | "latest" | "previous" | null; last_weeks: number | null;
  langs: string[] | null; stores: string[] | null; window_before?: number | null; langs_not?: string[] | null; since?: string | null; until?: string | null;
}
export interface Candidate { issue_id: number; title: string; score: number; keyword_overlap: number; semantic: number | null; keywords: string[] }
export interface Parsed { text: string; spec: HypothesisSpec; candidates: Candidate[]; parser: string; warnings: string[]; describe: string }
export interface Stat { label: string; value: number | number[] | null; fraction?: [number, number | null]; detail?: string }
export interface HypothesisResult {
  id?: number; verdict: string; headline: string; stats: Stat[]; test: { name: string; p_value: number; statistic: string | number; p_opposite?: number } | null;
  breakdown?: { issue_id: number; title: string; count?: number; share_of_specific?: number; share_of_scope?: number; is_target?: boolean; rank?: number }[];
  supporting: ReviewCard[]; contradicting: ReviewCard[]; contradicting_label?: string | null; limitations: string[]; spec: HypothesisSpec;
  question: string; population: { text: string; reviews: number; from?: string; to?: string; versions?: string[] }; comparison?: { text: string; reviews: number };
  run_id: string; data_as_of: string;
}
export interface HypothesisRow { id: number; text: string; verdict: string; spec: HypothesisSpec; created_at: string; user_name: string | null; parser: string }

export interface ChallengeResult {
  issue_id: number; issue_title: string; alternative: string; verdict: string; headline: string;
  alternative_issue: { issue_id: number; title: string } | null; alternative_candidates: Candidate[]; lexicon: string[];
  checks: { name: string; value: number | { mentioning: number; not_mentioning: number } | null; fraction?: [number, number]; detail: string; p_value?: number; test?: string }[];
  timing: { spearman: number; weeks: number; series: { issue: number[]; alternative: number[] }; weeks_index: string[] } | null;
  evidence_for_alternative: ReviewCard[]; evidence_for_original: ReviewCard[]; limitations: string[];
}

export interface CompareRow {
  a: { issue_id: number | null; title: string | null; count: number; rate: number; ci: [number, number] };
  b: { issue_id: number | null; title: string | null; count: number; rate: number; ci: [number, number] };
  diff: number; ratio: number | null; p: number; q: number; status: string; match_similarity?: number | null;
}
export interface Coverage { label: string; app?: string; reviews: number; complaints: number; in_issues: number; from: string | null; to: string | null; mean_rating: number | null; version_missing: number | null; languages: Record<string, number> }
export interface CompareResult { mode: string; a: Coverage; b: Coverage; rows: CompareRow[]; summary: Record<string, number>; notes: string[] }
export interface CompareOptions { versions: { version: string; store?: string; released: string; reviews: number }[]; languages: { lang: string; name: string; reviews: number }[]; range: [string, string] }

export interface ForecastRow { issue_id: number; title: string; tier: Tier; pred: number; lo: number; hi: number; naive: number; last8: number; change: number; alert: boolean; trend_p: number; growth: number; history: number[]; flag: "rising" | "falling" | null }
export interface ClassicMetrics { n: number; mae: number; mae_naive: number; rmse: number; rmse_naive: number; directional_accuracy: number | null; interval_coverage: number; interval_width: number; emerging: { rising: number; alerts: number; true_positives: number; precision: number | null; recall: number | null; f1: number | null } }
export interface Forecast {
  app: string; horizon_weeks: number; interval: number; model: string; recipe_hash: string; weeks: string[]; rows: ForecastRow[]; notes: string[];
  track_record: { split: string; per_app: { pus: number; raw: Record<string, number | null> } | null; metrics: ClassicMetrics;
    folds: { fold: string; cutoff: string; end: string; issues_scored: number; coverage_future: number; tae_model: number; tae_naive: number; interval_hits: number; interval_n: number; spearman: number | null; rising: number; alerts: number }[];
    points: { fold: string; issue_id: number; y: number; pred: number; naive: number; lo: number; hi: number }[] } | null;
}

export interface Decision {
  id: number; app_key: string; issue_id: number | null; issue_title: string | null; decision: string; rationale: string | null;
  intervention: string | null; expected_outcome: string | null; expected_direction: "down" | "up" | "none"; status: DecisionStatus;
  owner: string | null; decided_at: string; review_after: string | null; priority: number | null; tier: Tier | null;
  evidence?: { claims: Claim[]; share_recent: number; k_recent: number; n_recent: number; as_of: string; priority: PriorityParts } | null;
  notes?: { id: number; kind: string; text: string; created_at: string; user_name: string | null; data: Record<string, unknown> | null }[];
  updated_at: string;
}
export type DecisionStatus = "proposed" | "in_progress" | "shipped" | "abandoned";

export type Block =
  | { type: "text"; text: string }
  | { type: "kv"; items: [string, string][] }
  | { type: "table"; columns: string[]; rows: string[][]; caption?: string }
  | { type: "list"; title?: string; items: string[] }
  | { type: "line"; title?: string; x: string[]; series: { name: string; values: (number | null)[] }[]; percent?: boolean };
export interface BuiltReport { title: string; app: string; app_name: string; as_of: string; generated_at: string; sections: { key: string; title: string; note: string; blocks: Block[] }[] }

export interface Job { job_id: string; kind: string; status: "queued" | "running" | "done" | "failed"; progress: number; message: string; params: Record<string, unknown>; created_at: string; finished_at: string | null; log?: { t: number; msg: string }[]; result?: unknown; error?: string | null }
export interface ActivityItem { id: number; created_at: string; user_id: number | null; user_name: string | null; app_key: string | null; kind: string; message: string; ref: Record<string, unknown> | null }

export interface Experiment { exp_id: number; parent_id: number | null; status: string; pus: number | null; ci_low: number | null; ci_high: number | null; delta: number | null; p_improve: number | null; proposer: string; description: string; changes: Record<string, unknown>; seconds: number | null; created_at: string }
export interface ResearchState {
  experiments: Experiment[]; best: { exp_id: number; pus: number; recipe: Record<string, Record<string, unknown>> } | null;
  baseline: { exp_id: number; pus: number; recipe: Record<string, Record<string, unknown>> } | null;
  current_recipe: Record<string, Record<string, unknown>>;
  final: { baseline: { exp_id: number; pus: number; ci: [number, number]; dev_pus: number }; best: { exp_id: number; pus: number; ci: [number, number]; dev_pus: number }; holdout_apps: string[]; delta: number; p_improve: number; dev_delta: number; verdict: string } | null;
}
export interface Backtest {
  split: string; apps: string[]; pus: number; ci: [number, number]; recipe_hash: string; skipped: Record<string, string>;
  components: { pus: number; parts: Record<string, number>; raw: Record<string, number | null>; gate_pass_rate: number; valid: boolean };
  per_app: Record<string, { pus: number; parts: Record<string, number>; raw: Record<string, number | null>; valid: boolean }>;
  metrics: ClassicMetrics; folds: { fold: string; app: string; cutoff: string; issues_scored: number; future_complaints: number; coverage_future: number; tae_model: number; tae_naive: number; spearman: number | null; rising: number; alerts: number; gates: { passed: boolean; issues: number; largest_share: number } }[];
}
