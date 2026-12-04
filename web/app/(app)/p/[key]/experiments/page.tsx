"use client";

import { FlaskConical } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Panel, Stat, Table, Td, Th } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { Note } from "@/components/ui/states";
import { api, ApiError, useApi } from "@/lib/api";
import { useJobs } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { date, fixed, pct } from "@/lib/format";
import type { Backtest } from "@/lib/types";

interface Quality {
  per_issue: Record<string, { inspected: number; correct: number; precision: number; ci: [number, number] }>;
  overall: { inspected: number; correct: number; micro_precision: number; macro_precision: number; issues_audited: number; ci: [number, number] } | null;
  agreement: { reviews: number; ari: number | null; nmi: number | null; human_groups?: number; note?: string } | null;
}

const PARTS: Record<string, string> = {
  coverage: "Next month's complaints that fit known problems",
  forecast: "Forecast skill vs “same as last month”",
  rising: "Catching problems before they grow",
  priority: "Top priorities really cost the most stars",
  calibration: "Uncertainty ranges are honest",
};

export default function ProjectExperiments() {
  const { key } = useParams<{ key: string }>();
  const res = useApi<Backtest>(`/api/projects/${key}/backtest`, undefined, { shouldRetryOnError: false });
  const q = useApi<Quality>(`/api/projects/${key}/quality`);
  const { can } = useSession();
  const { running } = useJobs();
  const job = running.find((j) => j.kind === "project_backtest" && j.params?.app_key === key);
  const wasRunning = React.useRef(false);
  React.useEffect(() => {
    if (job) wasRunning.current = true;
    else if (wasRunning.current) { wasRunning.current = false; res.mutate(); }
  }, [job, res]);
  const notFound = res.error instanceof ApiError && res.error.status === 404;
  const bt = res.data;
  const mine = bt?.per_app?.[key];
  const folds = bt?.folds.filter((f) => f.app === key) || [];
  const skipped = bt?.skipped?.[key];
  const [busy, setBusy] = React.useState(false);
  async function runBacktest() {
    setBusy(true);
    try {
      await api.post(`/api/projects/${key}/backtest`, {});
      toast.success("Backtest started. It rebuilds the analysis at past dates; expect a few minutes.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  const runButton = can("editor") && (
    <Button variant="secondary" size="sm" onClick={runBacktest} loading={busy || !!job} disabled={!!job}>
      <FlaskConical /> {job ? "Backtesting…" : mine ? "Re-run backtest" : "Backtest this project"}
    </Button>
  );

  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="How well Basis understands this app" actions={<div className="flex items-center gap-3">{runButton}<Link href="/lab" className="text-xs text-accent hover:underline">Open the Lab</Link></div>}>
        {job ? (
          <Note>{job.message || "Backtesting…"}</Note>
        ) : !bt && !res.error ? <LoadingRows rows={3} /> : !mine ? (
          <Note>
            {skipped
              ? `The last backtest couldn't score this project: ${skipped}. A backtest needs about 15 weeks of reviews (10 to learn from, 4 to grade on); collect a longer history and re-run.`
              : notFound || !bt
                ? "This project hasn't been backtested yet. A backtest rebuilds the analysis as it would have looked a few weeks ago, then grades it on what customers actually complained about next. It takes a few minutes."
                : "This project isn't in the latest backtest."}
          </Note>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
            <div>
              <Stat label="Product Understanding Score" value={<span className="text-2xl">{mine.pus.toFixed(1)}</span>} sub={`out of 100 · ${folds.length} past window${folds.length === 1 ? "" : "s"}`} />
              {bt?.split === "project" ? (
                <p className="mt-2 text-xs text-muted">95% CI {bt.ci[0].toFixed(1)}–{bt.ci[1].toFixed(1)} from this project&apos;s own backtest.</p>
              ) : (
                <p className="mt-2 text-xs text-muted">From the workspace {bt?.split} backtest, average {bt?.pus?.toFixed(1)} (95% CI {bt?.ci[0].toFixed(1)}–{bt?.ci[1].toFixed(1)}).</p>
              )}
            </div>
            <ul className="space-y-2">
              {Object.entries(mine.parts).map(([k, v]) => (
                <li key={k} className="grid grid-cols-[minmax(0,16rem)_1fr_3rem] items-center gap-3 text-sm">
                  <span className="text-ink-2">{PARTS[k] || k}</span>
                  <span className="h-1.5 overflow-hidden rounded-full bg-sunken"><span className="block h-full rounded-full bg-accent" style={{ width: `${v * 100}%` }} /></span>
                  <span className="num text-right text-xs">{fixed(v)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Panel>

      {folds.length > 0 && (
        <Panel title="Past windows" bodyClassName="p-0">
          <Table>
            <thead><tr><Th>Cut-off</Th><Th align="right">Problems</Th><Th align="right">Future complaints</Th><Th align="right">Explained by known problems</Th><Th align="right">Forecast error vs naive</Th><Th align="right">Priority ρ</Th><Th>Sanity gates</Th></tr></thead>
            <tbody>
              {folds.map((f) => (
                <tr key={f.fold}>
                  <Td>{date(f.cutoff)}</Td>
                  <Td align="right">{f.issues_scored}</Td>
                  <Td align="right">{f.future_complaints}</Td>
                  <Td align="right">{pct(f.coverage_future, 0)}</Td>
                  <Td align="right"><span className={f.tae_model <= f.tae_naive ? "text-good" : "text-bad"}>{fixed(f.tae_model, 3)}</span> / {fixed(f.tae_naive, 3)}</Td>
                  <Td align="right">{f.spearman == null ? "—" : fixed(f.spearman)}</Td>
                  <Td>{f.gates.passed ? <span className="text-xs text-good">passed</span> : <span className="text-xs text-bad">failed (largest {pct(f.gates.largest_share, 0)})</span>}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Panel>
      )}

      <Panel title="Human audit of problem assignments">
        {!q.data ? <LoadingRows rows={2} /> : !q.data.overall ? (
          <Note>No reviews audited yet. In any problem, select reviews and mark them “belongs here”, “not this problem” or move them. Basis turns those labels into measured precision and agreement.</Note>
        ) : (
          <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
            <Stat label="Reviews audited" value={q.data.overall.inspected} sub={`${q.data.overall.issues_audited} problems`} />
            <Stat label="Precision (micro)" value={pct(q.data.overall.micro_precision, 0)} sub={`95% CI ${pct(q.data.overall.ci[0], 0)}–${pct(q.data.overall.ci[1], 0)}`} />
            <Stat label="Precision (macro)" value={pct(q.data.overall.macro_precision, 0)} sub="average over audited problems" />
            <Stat label="Agreement with your groups" value={q.data.agreement?.ari == null ? "—" : `ARI ${fixed(q.data.agreement.ari)}`} sub={q.data.agreement?.ari == null ? q.data.agreement?.note : `NMI ${fixed(q.data.agreement.nmi)} over ${q.data.agreement.reviews} reviews`} />
          </div>
        )}
        <p className="mt-3 text-xs text-muted">Recall can&apos;t be measured honestly without labelling every review, so it isn&apos;t shown.</p>
      </Panel>
    </div>
  );
}
