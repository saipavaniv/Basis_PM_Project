"use client";

import { Play } from "lucide-react";
import * as React from "react";
import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { mutate } from "swr";
import { Verdict } from "@/components/project/verdict";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/input";
import { PageHeader, Panel, Stat, Table, Td, Th } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { Note } from "@/components/ui/states";
import { api, useApi } from "@/lib/api";
import { ago, fixed, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Backtest, Experiment, ResearchState } from "@/lib/types";

const STATUS_TONE: Record<string, "good" | "neutral" | "bad" | "warn" | "accent"> = { keep: "good", baseline: "accent", discard: "neutral", invalid: "warn", crash: "bad" };
const PARTS: Record<string, string> = {
  coverage: "Coverage of next month", forecast: "Forecast skill", rising: "Rising-problem detection", priority: "Priority predicts rating damage", calibration: "Interval calibration",
};

export default function LabPage() {
  const research = useApi<ResearchState>("/api/lab/research");
  const dev = useApi<Backtest>("/api/lab/backtest/dev");
  const { can } = useSession();
  return (
    <div className="pb-10">
      <PageHeader
        title="Lab"
        description="Basis grades itself: it rebuilds its analysis as of past weeks, predicts the next four, and is scored on what really happened. The self-improving loop changes one setting at a time and keeps only changes that beat the current best on the same data."
      />
      <div className="space-y-5 px-6">
        {can("editor") && <Launch />}
        {!research.data ? <Panel><LoadingRows /></Panel> : <Research r={research.data} />}
        {dev.data ? <BacktestView b={dev.data} /> : dev.error ? <Note>No backtest has been run yet. Start one above, or run <code>python -m basis backtest</code>.</Note> : null}
      </div>
    </div>
  );
}

function Launch() {
  const [n, setN] = React.useState(10);
  const [busy, setBusy] = React.useState("");
  async function start(kind: "backtest" | "research") {
    setBusy(kind);
    try {
      await api.post(`/api/lab/${kind}`, kind === "backtest" ? { split: "dev" } : { experiments: n, fast_only: true });
      toast.success(kind === "backtest" ? "Backtest started." : `Research loop started: ${n} experiments.`);
      mutate((k) => Array.isArray(k) && k[0] === "/api/jobs");
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); } finally { setBusy(""); }
  }
  return (
    <Panel title="Run">
      <div className="flex flex-wrap items-end gap-3">
        <Button onClick={() => start("backtest")} loading={busy === "backtest"}><Play /> Re-run backtest</Button>
        <span className="h-8 w-px bg-line" />
        <Field label="Experiments" className="w-28">
          <Select value={n} onChange={(e) => setN(Number(e.target.value))}>{[5, 10, 25, 50].map((x) => <option key={x} value={x}>{x}</option>)}</Select>
        </Field>
        <Button variant="primary" onClick={() => start("research")} loading={busy === "research"}><Play /> Run the self-improving loop</Button>
        <p className="max-w-md text-xs text-muted">Runs in the background (about 1–2 minutes per experiment). Only fast settings are explored here; re-clustering experiments run from the command line.</p>
      </div>
    </Panel>
  );
}

function Research({ r }: { r: ResearchState }) {
  const exps = r.experiments.filter((e) => e.pus != null);
  if (!r.experiments.length) {
    return <Note>No experiments yet. Run <code>python -m basis research init</code>, then <code>research run</code>, or start the loop above.</Note>;
  }
  let best = -Infinity;
  const data = exps.map((e) => {
    if (e.status === "baseline" || e.status === "keep") best = e.pus!;
    return { x: e.exp_id, pus: e.pus, best, kept: e.status === "keep" || e.status === "baseline" ? e.pus : null };
  });
  const base = r.experiments.find((e) => e.status === "baseline");
  const kept = r.experiments.filter((e) => e.status === "keep").length;
  return (
    <>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel title="Self-improving loop" actions={<span className="text-xs text-muted">{r.experiments.length - 1} experiments · {kept} kept</span>}>
          <div className="mb-4 grid grid-cols-3 gap-6">
            <Stat label="Baseline (hand-tuned)" value={fixed(base?.pus, 2)} />
            <Stat label="Best so far" value={r.best ? fixed(r.best.pus, 2) : "—"} sub={r.best ? `experiment #${r.best.exp_id}` : undefined} />
            <Stat label="Improvement on practice apps" value={r.best && base ? `${r.best.pus - base.pus! >= 0 ? "+" : ""}${fixed(r.best.pus - base.pus!, 2)}` : "—"} sub="PUS points" />
          </div>
          <ResponsiveContainer width="100%" height={220}>
            <ComposedChart data={data} margin={{ top: 6, right: 8, bottom: 0, left: -10 }}>
              <CartesianGrid stroke="var(--color-line)" vertical={false} />
              <XAxis dataKey="x" tick={{ fontSize: 11, fill: "var(--color-faint)" }} tickLine={false} label={{ value: "experiment", position: "insideBottomRight", offset: -2, fontSize: 10, fill: "var(--color-faint)" }} />
              <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11, fill: "var(--color-faint)" }} tickLine={false} axisLine={false} width={40} />
              <Tooltip contentStyle={{ fontSize: 12 }} formatter={(v, n) => [fixed(Number(v), 2), n === "best" ? "best so far" : n === "pus" ? "this experiment" : "kept"]} labelFormatter={(x) => `Experiment #${x}`} />
              <Line type="stepAfter" dataKey="best" stroke="var(--color-accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
              <Scatter dataKey="pus" fill="var(--color-p3)" isAnimationActive={false} />
              <Scatter dataKey="kept" fill="var(--color-accent)" isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
          <p className="mt-2 text-xs text-muted">Grey dots are discarded experiments. A change is kept only when it beats the best on the same past windows by ≥ 0.25 points with paired-bootstrap probability ≥ 0.8, and passes the sanity gates.</p>
        </Panel>
        <Panel title="Final exam on unseen apps">
          {!r.final ? (
            <Note>Not run yet. The hold-out apps are never used while searching; <code>python -m basis research final</code> checks whether the gain carries over.</Note>
          ) : (
            <div className="space-y-3">
              <Verdict v={r.final.verdict.startsWith("generalises") ? "supported" : r.final.verdict.startsWith("no experiments") ? "inconclusive" : "not_supported"} />
              <p className="text-sm">{r.final.verdict.startsWith("generalises") ? "The improvement found on the practice apps also holds on apps the loop never saw." : r.final.verdict}</p>
              <Table>
                <thead><tr><Th>Recipe</Th><Th align="right">Practice</Th><Th align="right">Unseen</Th></tr></thead>
                <tbody>
                  <tr><Td>Baseline #{r.final.baseline.exp_id}</Td><Td align="right">{fixed(r.final.baseline.dev_pus)}</Td><Td align="right">{fixed(r.final.baseline.pus)}</Td></tr>
                  <tr><Td>Best #{r.final.best.exp_id}</Td><Td align="right">{fixed(r.final.best.dev_pus)}</Td><Td align="right">{fixed(r.final.best.pus)}</Td></tr>
                </tbody>
              </Table>
              <p className="num text-xs text-muted">Unseen-app change {r.final.delta >= 0 ? "+" : ""}{fixed(r.final.delta)} PUS, P(better) {fixed(r.final.p_improve)} · apps: {r.final.holdout_apps.join(", ")}</p>
            </div>
          )}
        </Panel>
      </div>
      <RecipeDiff r={r} />
      <Panel title="Lab notebook" bodyClassName="p-0">
        <Table>
          <thead><tr><Th>#</Th><Th>Result</Th><Th align="right">PUS</Th><Th align="right">Δ vs best</Th><Th align="right">P(better)</Th><Th>Idea</Th><Th>Proposed by</Th><Th align="right">Time</Th></tr></thead>
          <tbody>
            {[...r.experiments].reverse().map((e: Experiment) => (
              <tr key={e.exp_id}>
                <Td className="num text-xs text-muted">{e.exp_id}</Td>
                <Td><Badge tone={STATUS_TONE[e.status] || "neutral"}>{e.status}</Badge></Td>
                <Td align="right">{fixed(e.pus)}</Td>
                <Td align="right"><span className={e.delta && e.delta > 0 ? "text-good" : e.delta && e.delta < 0 ? "text-bad" : ""}>{e.delta == null ? "—" : `${e.delta > 0 ? "+" : ""}${fixed(e.delta)}`}</span></Td>
                <Td align="right">{e.p_improve == null ? "—" : fixed(e.p_improve)}</Td>
                <Td className="max-w-[28rem]"><span className="line-clamp-2 text-xs">{e.description}</span></Td>
                <Td className="text-xs text-muted">{e.proposer}</Td>
                <Td align="right"><span className="text-xs text-muted">{e.seconds ? `${Math.round(e.seconds)} s` : ""} {ago(e.created_at)}</span></Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Panel>
    </>
  );
}

function RecipeDiff({ r }: { r: ResearchState }) {
  const recipe = useApi<{ space: Record<string, { slow: boolean; doc: string }> }>("/api/lab/recipe");
  if (!r.baseline || !recipe.data) return null;
  const baseRecipe = r.baseline.recipe;
  const rows = Object.entries(r.current_recipe).flatMap(([sec, knobs]) =>
    Object.entries(knobs as Record<string, unknown>).map(([k, v]) => ({ path: `${sec}.${k}`, v })),
  ).filter((x) => recipe.data!.space[x.path]);
  const changed = rows.filter((x) => {
    const [sec, k] = x.path.split(".");
    const b = baseRecipe?.[sec]?.[k];
    return b !== undefined && JSON.stringify(b) !== JSON.stringify(x.v);
  });
  return (
    <Panel title="Current recipe" actions={<span className="text-xs text-muted">config/recipe.yaml — the only file the loop may change</span>}>
      {changed.length > 0 && <p className="mb-3 text-sm">The loop changed {changed.length} setting{changed.length === 1 ? "" : "s"} from the hand-tuned baseline: {changed.map((c) => <code key={c.path} className="mx-0.5 rounded bg-sunken px-1 text-xs">{c.path}</code>)}</p>}
      <div className="grid gap-x-8 gap-y-1 text-xs sm:grid-cols-2 xl:grid-cols-3">
        {rows.map((x) => (
          <div key={x.path} className="flex items-baseline justify-between gap-3 border-b border-line py-1">
            <span className="text-muted">{x.path}{recipe.data!.space[x.path].slow && <span className="ml-1 text-faint">(re-clusters)</span>}</span>
            <span className="num truncate font-medium text-ink">{Array.isArray(x.v) ? `${(x.v as unknown[]).length} features` : String(x.v)}</span>
          </div>
        ))}
      </div>
    </Panel>
  );
}

function BacktestView({ b }: { b: Backtest }) {
  const m = b.metrics;
  return (
    <div className="grid gap-5 xl:grid-cols-2">
      <Panel title={`Latest backtest · PUS ${b.pus.toFixed(1)} (95% CI ${b.ci[0].toFixed(1)}–${b.ci[1].toFixed(1)})`}>
        <ul className="space-y-2">
          {Object.entries(b.components.parts).map(([k, v]) => (
            <li key={k} className="grid grid-cols-[minmax(0,14rem)_1fr_3rem] items-center gap-3 text-sm">
              <span className="text-ink-2">{PARTS[k] || k}</span>
              <span className="h-1.5 overflow-hidden rounded-full bg-sunken"><span className="block h-full rounded-full bg-accent" style={{ width: `${v * 100}%` }} /></span>
              <span className="num text-right text-xs">{fixed(v)}</span>
            </li>
          ))}
        </ul>
        {m && (
          <div className="mt-4 grid grid-cols-2 gap-4 border-t border-line pt-4 md:grid-cols-4">
            <Stat label="MAE (naive)" value={fixed(m.mae, 4)} sub={fixed(m.mae_naive, 4)} />
            <Stat label="RMSE (naive)" value={fixed(m.rmse, 4)} sub={fixed(m.rmse_naive, 4)} />
            <Stat label="Direction right" value={pct(m.directional_accuracy, 0)} />
            <Stat label="Alert precision / recall" value={`${pct(m.emerging.precision, 0)} / ${pct(m.emerging.recall, 0)}`} sub={`F1 ${fixed(m.emerging.f1)}`} />
          </div>
        )}
        <p className="mt-3 text-xs text-muted">{b.components.raw.folds} past windows across {b.apps.length} apps · gates passed on {pct(b.components.gate_pass_rate, 0)} of windows.</p>
      </Panel>
      <Panel title="By app" bodyClassName="p-0">
        <Table>
          <thead><tr><Th>App</Th><Th align="right">PUS</Th><Th align="right">Coverage</Th><Th align="right">Forecast skill</Th><Th align="right">Priority ρ</Th><Th align="right">Intervals</Th></tr></thead>
          <tbody>
            {Object.entries(b.per_app).map(([app, v]) => (
              <tr key={app}>
                <Td>{app}</Td>
                <Td align="right">{v.pus.toFixed(1)}</Td>
                <Td align="right">{pct(v.raw.coverage_future as number, 0)}</Td>
                <Td align="right"><span className={(v.raw.forecast_skill as number) >= 0 ? "text-good" : "text-bad"}>{pct(v.raw.forecast_skill as number, 1)}</span></Td>
                <Td align="right">{fixed(v.raw.priority_spearman as number)}</Td>
                <Td align="right">{pct(v.raw.interval_coverage as number, 0)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Panel>
    </div>
  );
}
