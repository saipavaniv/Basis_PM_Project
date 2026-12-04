"use client";

import { Play, Wand2 } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { ReviewList } from "@/components/project/review";
import { Verdict } from "@/components/project/verdict";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Panel } from "@/components/ui/page";
import { ErrorState, Note } from "@/components/ui/states";
import { api, useApi } from "@/lib/api";
import { ago, date, fixed, num, pct, pval, ver } from "@/lib/format";
import type { CompareOptions, HypothesisResult, HypothesisRow, HypothesisSpec, IssueCard, Parsed, Population, Stat } from "@/lib/types";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "Login OTP failures are the primary reason for negative reviews in the latest version",
  "Payment failures increased in the last 4 weeks",
  "Users reporting app crashes give lower ratings",
  "Booking problems are more common in Hindi reviews than English",
];

export default function HypothesesPage() {
  return (
    <React.Suspense>
      <Console />
    </React.Suspense>
  );
}

function Console() {
  const { key } = useParams<{ key: string }>();
  const search = useSearchParams();
  const issues = useApi<IssueCard[]>(`/api/projects/${key}/issues`);
  const options = useApi<CompareOptions>(`/api/projects/${key}/compare/options`);
  const history = useApi<HypothesisRow[]>(`/api/projects/${key}/hypotheses`);
  const [text, setText] = React.useState(search.get("text") || "");
  const [parsed, setParsed] = React.useState<Parsed | null>(null);
  const [spec, setSpec] = React.useState<HypothesisSpec | null>(null);
  const [result, setResult] = React.useState<HypothesisResult | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState<"" | "parse" | "run">("");
  const [question, setQuestion] = React.useState("");

  React.useEffect(() => {
    const h = search.get("h");
    if (h) api.get<{ text: string; spec: HypothesisSpec; result: HypothesisResult }>(`/api/projects/${key}/hypotheses/${h}`).then((x) => {
      setText(x.text); setSpec(x.spec); setResult(x.result); setQuestion(x.result.question); setParsed(null);
    }).catch(setError);
  }, [search, key]);

  React.useEffect(() => {
    if (!spec || !spec.issue_ids.length) return;
    const t = setTimeout(() => {
      api.post<{ question: string }>(`/api/projects/${key}/hypotheses/describe`, spec).then((r) => setQuestion(r.question)).catch(() => {});
    }, 250);
    return () => clearTimeout(t);
  }, [spec, key]);

  async function parse() {
    setBusy("parse"); setError(null); setResult(null);
    try {
      const p = await api.post<Parsed>(`/api/projects/${key}/hypotheses/parse`, { text });
      const pre = search.get("issue");
      if (pre && !p.spec.issue_ids.length) p.spec.issue_ids = [Number(pre)];
      setParsed(p); setSpec(p.spec); setQuestion(p.describe);
    } catch (e) { setError(e); } finally { setBusy(""); }
  }

  async function run() {
    if (!spec) return;
    setBusy("run"); setError(null);
    try {
      const r = await api.post<HypothesisResult>(`/api/projects/${key}/hypotheses/run`, { text, spec, parser: parsed?.parser || "manual" });
      setResult(r);
      history.mutate();
    } catch (e) { setError(e); } finally { setBusy(""); }
  }

  return (
    <Loadable data={issues.data} error={issues.error}>
      {(iss) => (
        <div className="grid gap-5 px-6 py-5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <div className="min-w-0 space-y-5">
            <Panel title="State a hypothesis">
              <Textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="e.g. OTP verification failures are the primary reason for negative reviews in the latest version"
                className="min-h-16 text-base"
                onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) parse(); }}
              />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Button variant="primary" onClick={parse} loading={busy === "parse"} disabled={text.trim().length < 8}><Wand2 /> Turn into a test</Button>
                <span className="text-xs text-muted">Try:</span>
                {EXAMPLES.map((e) => (
                  <button key={e} className="max-w-64 truncate rounded border border-line px-2 py-0.5 text-xs text-ink-2 hover:border-line-strong hover:text-ink" onClick={() => setText(e)} title={e}>{e}</button>
                ))}
              </div>
            </Panel>

            {error ? <ErrorState error={error} /> : null}

            {spec && (
              <Panel title="The test" actions={<span className="text-xs text-muted">{parsed ? `parsed by ${parsed.parser}` : "saved spec"} · check and edit before running</span>}>
                <SpecEditor spec={spec} setSpec={setSpec} issues={iss} candidates={parsed?.candidates} options={options.data} />
                {parsed?.warnings.map((w) => <Note key={w} tone="warn" className="mt-3">{w}</Note>)}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                  <p className="text-sm"><span className="text-muted">Question tested:</span> <span className="font-medium">{question}</span></p>
                  <Button variant="primary" onClick={run} loading={busy === "run"} disabled={!spec.issue_ids.length}><Play /> Run test</Button>
                </div>
              </Panel>
            )}

            {result && <ResultView r={result} />}
          </div>

          <Panel title="Tested so far" bodyClassName="p-0">
            {!history.data ? null : history.data.length === 0 ? (
              <p className="px-4 py-4 text-xs text-muted">Results are saved here so anyone can reopen and re-check them.</p>
            ) : (
              <ul className="divide-y divide-line">
                {history.data.map((h) => (
                  <li key={h.id}>
                    <a href={`?h=${h.id}`} className="block px-4 py-2.5 hover:bg-canvas">
                      <Verdict v={h.verdict} size="sm" />
                      <p className="mt-1 line-clamp-2 text-xs text-ink">{h.text}</p>
                      <p className="mt-0.5 text-2xs text-muted">{h.user_name || "—"} · {ago(h.created_at)}</p>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      )}
    </Loadable>
  );
}

function SpecEditor({ spec, setSpec, issues, candidates, options }: { spec: HypothesisSpec; setSpec: (s: HypothesisSpec) => void; issues: IssueCard[]; candidates?: Parsed["candidates"]; options?: CompareOptions }) {
  const set = (patch: Partial<HypothesisSpec>) => setSpec({ ...spec, ...patch });
  const candidateIds = new Set((candidates || []).map((c) => c.issue_id));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Kind of claim">
          <Select
            value={spec.kind}
            onChange={(e) => {
              const kind = e.target.value as HypothesisSpec["kind"];
              set({ kind, direction: kind === "change" ? spec.direction || "up" : null, comparison: kind === "change" ? spec.comparison || { ...spec.population, versions: "previous" } : null });
            }}
          >
            <option value="primary_driver">It is the biggest problem</option>
            <option value="change">It went up or down</option>
            <option value="rating_impact">It lowers ratings</option>
          </Select>
        </Field>
        <Field label="Problem" className="sm:col-span-2" hint={spec.issue_query ? `Matched from “${spec.issue_query}”.` : undefined}>
          <Select value={spec.issue_ids[0] ?? ""} onChange={(e) => set({ issue_ids: e.target.value ? [Number(e.target.value)] : [] })}>
            <option value="">Choose a problem…</option>
            {candidates && candidates.length > 0 && (
              <optgroup label="Best matches for your wording">
                {candidates.map((c) => <option key={`c${c.issue_id}`} value={c.issue_id}>{c.title} (match {Math.round(c.score * 100)}%)</option>)}
              </optgroup>
            )}
            <optgroup label="All problems">
              {issues.filter((i) => !candidateIds.has(i.issue_id)).map((i) => <option key={i.issue_id} value={i.issue_id}>{i.tier} · {i.title}</option>)}
            </optgroup>
          </Select>
        </Field>
      </div>
      {spec.kind === "change" && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Direction claimed">
            <Select value={spec.direction || "up"} onChange={(e) => set({ direction: e.target.value as "up" | "down" })}>
              <option value="up">Higher in the scope</option>
              <option value="down">Lower in the scope</option>
            </Select>
          </Field>
          <Field label="Smallest change that matters" hint="Rate ratio; 1.2 = 20% higher.">
            <Input type="number" step={0.05} min={1} value={spec.min_effect} onChange={(e) => set({ min_effect: Number(e.target.value) })} />
          </Field>
        </div>
      )}
      <PopulationEditor label={spec.kind === "change" ? "Scope (group A)" : "Scope"} pop={spec.population} onChange={(population) => set({ population })} options={options} />
      {spec.kind === "change" && spec.comparison && (
        <PopulationEditor label="Compared with (group B)" pop={spec.comparison} onChange={(comparison) => set({ comparison })} options={options} comparison />
      )}
    </div>
  );
}

function PopulationEditor({ label, pop, onChange, options, comparison }: { label: string; pop: Population; onChange: (p: Population) => void; options?: CompareOptions; comparison?: boolean }) {
  const set = (patch: Partial<Population>) => onChange({ ...pop, ...patch });
  const versionValue = Array.isArray(pop.versions) ? `v:${pop.versions[0]}` : pop.versions || "";
  const rating = pop.rating_max ? `max${pop.rating_max}` : pop.rating_min ? `min${pop.rating_min}` : "";
  const window = pop.window_before ? `before${pop.window_before}` : pop.last_weeks ? `last${pop.last_weeks}` : "";
  return (
    <fieldset className="rounded-md border border-line px-3 pb-3 pt-1">
      <legend className="px-1 text-xs font-medium text-ink-2">{label}</legend>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field label="Reviews">
          <Select value={rating} onChange={(e) => {
            const v = e.target.value;
            set({ rating_max: v.startsWith("max") ? Number(v.slice(3)) : null, rating_min: v.startsWith("min") ? Number(v.slice(3)) : null });
          }}>
            <option value="">All ratings</option>
            <option value="max1">1★ only</option>
            <option value="max2">Negative (1–2★)</option>
            <option value="max3">Complaints (1–3★)</option>
            <option value="min4">Positive (4–5★)</option>
          </Select>
        </Field>
        <Field label="App version">
          <Select value={versionValue} onChange={(e) => {
            const v = e.target.value;
            set({ versions: v === "" ? null : v.startsWith("v:") ? [v.slice(2)] : (v as "latest" | "previous") });
          }}>
            <option value="">Any version</option>
            <option value="latest">Latest version</option>
            <option value="previous">The two before the latest</option>
            {options?.versions.map((v) => <option key={v.version} value={`v:${v.version}`}>{ver(v.version)} ({num(v.reviews)})</option>)}
          </Select>
        </Field>
        <Field label="Time window">
          <Select value={window} onChange={(e) => {
            const v = e.target.value;
            set({ last_weeks: v.startsWith("last") ? Number(v.slice(4)) : null, window_before: v.startsWith("before") ? Number(v.slice(6)) : null });
          }}>
            <option value="">All time</option>
            {[2, 4, 8, 12].map((w) => <option key={`l${w}`} value={`last${w}`}>Last {w} weeks</option>)}
            {comparison && [2, 4, 8, 12].map((w) => <option key={`b${w}`} value={`before${w}`}>The {w} weeks before that</option>)}
          </Select>
        </Field>
        <Field label="Language">
          <Select value={pop.langs?.[0] ? `in:${pop.langs[0]}` : pop.langs_not?.[0] ? `not:${pop.langs_not[0]}` : ""} onChange={(e) => {
            const v = e.target.value;
            set({ langs: v.startsWith("in:") ? [v.slice(3)] : null, langs_not: v.startsWith("not:") ? [v.slice(4)] : null });
          }}>
            <option value="">Any language</option>
            {options?.languages.map((l) => <option key={l.lang} value={`in:${l.lang}`}>{l.name}</option>)}
            {options?.languages.map((l) => <option key={`n${l.lang}`} value={`not:${l.lang}`}>Not {l.name}</option>)}
          </Select>
        </Field>
      </div>
    </fieldset>
  );
}

function StatCell({ s }: { s: Stat }) {
  let v: React.ReactNode = "—";
  if (Array.isArray(s.value)) v = s.value.join(" / ");
  else if (typeof s.value === "number") {
    if (/rate|share/i.test(s.label) && s.value <= 1) v = pct(s.value);
    else if (/ratio/i.test(s.label)) v = `×${fixed(s.value)}`;
    else if (/mean rating|difference/i.test(s.label)) v = fixed(s.value);
    else if (/effect/i.test(s.label)) v = fixed(s.value);
    else v = Number.isInteger(s.value) ? num(s.value) : fixed(s.value);
  }
  return (
    <div className="bg-surface px-3 py-2.5">
      <p className="text-xs text-muted">{s.label}</p>
      <p className="num mt-0.5 text-base font-semibold">
        {v}
        {s.fraction && s.fraction[1] != null && <span className="ml-1.5 text-xs font-normal text-muted">{num(s.fraction[0])} / {num(s.fraction[1])}</span>}
        {s.fraction && s.fraction[1] == null && <span className="ml-1.5 text-xs font-normal text-muted">n = {num(s.fraction[0])}</span>}
      </p>
      {s.detail && <p className="text-xs text-muted">{s.detail}</p>}
    </div>
  );
}

function ResultView({ r }: { r: HypothesisResult }) {
  const maxShare = Math.max(...(r.breakdown || []).map((b) => b.share_of_specific || 0), 0.0001);
  return (
    <Panel title="Result" actions={<span className="text-xs text-muted">computed from {num(r.population.reviews)} reviews · data to {date(r.data_as_of)}</span>}>
      <div className="flex flex-wrap items-start gap-3">
        <Verdict v={r.verdict} />
        <div className="min-w-0 flex-1">
          <p className="font-medium">{r.headline}</p>
          <p className="mt-0.5 text-xs text-muted">{r.question}</p>
        </div>
      </div>
      <div className="mt-4 grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
        {r.stats.map((s) => <StatCell key={s.label} s={s} />)}
        {r.test && (
          <div className="bg-surface px-3 py-2.5">
            <p className="text-xs text-muted">Statistical test</p>
            <p className="num mt-0.5 text-base font-semibold">{pval(r.test.p_value)}</p>
            <p className="text-xs text-muted">{r.test.name} · {String(r.test.statistic)}</p>
          </div>
        )}
      </div>

      {r.spec.kind === "primary_driver" && r.breakdown && (
        <div className="mt-5">
          <p className="mb-2 text-xs font-medium text-ink-2">Share of problem-describing reviews in scope</p>
          <ul className="space-y-1">
            {r.breakdown.map((b) => (
              <li key={b.issue_id} className="grid grid-cols-[2rem_minmax(0,16rem)_1fr_4rem] items-center gap-2 text-xs">
                <span className="num text-faint">#{b.rank}</span>
                <span className={cn("truncate", b.is_target ? "font-semibold text-ink" : "text-ink-2")}>{b.title}</span>
                <span className="h-2 overflow-hidden rounded-sm bg-sunken">
                  <span className={cn("block h-full", b.is_target ? "bg-accent" : "bg-line-strong")} style={{ width: `${(100 * (b.share_of_specific || 0)) / maxShare}%` }} />
                </span>
                <span className="num text-right text-muted">{pct(b.share_of_specific)} <span className="text-faint">({b.count})</span></span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-5 grid gap-6 lg:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-medium text-ink-2">Supporting reviews</p>
          <ReviewList items={r.supporting} empty="No matching reviews in scope." />
        </div>
        <div>
          <p className="mb-2 text-xs font-medium text-ink-2">{r.contradicting_label || "Contradicting reviews"}</p>
          <ReviewList items={r.contradicting} empty="None found." />
        </div>
      </div>

      <div className="mt-5 grid gap-3 border-t border-line pt-4 text-xs lg:grid-cols-2">
        <div>
          <p className="font-medium text-ink-2">Filters used</p>
          <p className="mt-1 text-muted">Scope: {r.population.text} ({num(r.population.reviews)} reviews{r.population.from ? `, ${date(r.population.from)} – ${date(r.population.to)}` : ""})</p>
          {r.comparison && <p className="text-muted">Compared with: {r.comparison.text} ({num(r.comparison.reviews)} reviews)</p>}
          <p className="text-muted">Analysis run {r.run_id}</p>
        </div>
        <div>
          <p className="font-medium text-ink-2">Confidence and limitations</p>
          <ul className="mt-1 list-disc space-y-1 pl-4 text-muted">{r.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      </div>
    </Panel>
  );
}

