"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { Loadable } from "@/components/project/guard";
import { TierBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { Panel, Table, Td, Th } from "@/components/ui/page";
import { api, downloadBlob, useApi } from "@/lib/api";
import { num } from "@/lib/format";
import { heat, heatInk } from "@/lib/heat";
import { useSession } from "@/lib/session";
import type { Tier } from "@/lib/types";

interface Row {
  issue_id: number; title: string; tier: Tier; complaints: number; affected: { low: number; mid: number; high: number };
  reach_quarter: number; impact: number; impact_label: string; confidence: number; confidence_why: string;
  effort: number | null; rice: number | null; rating_drag: number | null; rank: number;
}
interface Prio { assumptions: { rate_low: number; rate_high: number; weeks: number }; rows: Row[]; notes: string[] }

const k = (x: number) => (x >= 1e6 ? `${(x / 1e6).toFixed(1)}M` : x >= 1e3 ? `${(x / 1e3).toFixed(x >= 1e4 ? 0 : 1)}K` : String(Math.round(x)));

export default function PrioritisePage() {
  const { key } = useParams<{ key: string }>();
  const [q, setQ] = React.useState({ rate_low: "0.5", rate_high: "3", weeks: "4" });
  const [applied, setApplied] = React.useState(q);
  const query = { rate_low: Number(applied.rate_low) / 100, rate_high: Number(applied.rate_high) / 100, weeks: applied.weeks };
  const r = useApi<Prio>(`/api/projects/${key}/prioritise`, query, { keepPreviousData: true });
  async function exportCsv() {
    try {
      const blob = await api.get<Blob>(`/api/projects/${key}/prioritise.csv`, query);
      downloadBlob(blob, `${key}-priorities.csv`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }
  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="Sizing assumptions" actions={<Button size="sm" onClick={exportCsv}><Download /> Export CSV</Button>}>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setApplied(q); }}>
          <Field label="Users who write a review (low %)" className="w-56"><Input type="number" step="0.1" min="0.1" max="50" value={q.rate_low} onChange={(e) => setQ({ ...q, rate_low: e.target.value })} /></Field>
          <Field label="Users who write a review (high %)" className="w-56"><Input type="number" step="0.1" min="0.1" max="50" value={q.rate_high} onChange={(e) => setQ({ ...q, rate_high: e.target.value })} /></Field>
          <Field label="Period" className="w-36">
            <Select value={q.weeks} onChange={(e) => setQ({ ...q, weeks: e.target.value })}>
              {["2", "4", "8", "12"].map((w) => <option key={w} value={w}>last {w} weeks</option>)}
            </Select>
          </Field>
          <Button type="submit" variant="primary">Recalculate</Button>
        </form>
        <p className="mt-3 max-w-3xl text-xs leading-5 text-muted">
          Most unhappy users never write a review. Industry rules of thumb put it at roughly 1 in 30 to 1 in 200, so the range above is the main assumption. Change it if you have better numbers (support tickets per user, survey response rates).
        </p>
      </Panel>
      <Loadable data={r.data} error={r.error} retry={() => r.mutate()}>{(p) => <PrioTable p={p} app={key} reload={() => r.mutate()} />}</Loadable>
    </div>
  );
}

function PrioTable({ p, app, reload }: { p: Prio; app: string; reload: () => void }) {
  const { can } = useSession();
  const maxHigh = Math.max(...p.rows.map((r) => r.affected.high), 1);
  const maxRice = Math.max(...p.rows.map((r) => r.rice || 0), 1);
  async function save(issue: number, value: string) {
    try {
      await api.put(`/api/projects/${app}/prioritise/effort`, { [issue]: value === "" ? null : Number(value) });
      reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }
  return (
    <Panel title="Impact sizing and RICE" bodyClassName="p-0" actions={<span className="text-xs text-muted">RICE = reach × impact × confidence ÷ effort</span>}>
      <Table>
        <thead>
          <tr><Th>#</Th><Th>Problem</Th><Th>Users likely affected ({p.assumptions.weeks} weeks)</Th><Th align="right">Reach / quarter</Th><Th align="right">Impact</Th><Th align="right">Confidence</Th><Th align="right">Effort (person-weeks)</Th><Th align="right">RICE</Th></tr>
        </thead>
        <tbody>
          {p.rows.map((r) => (
            <tr key={r.issue_id}>
              <Td className="num text-muted">{r.rank}</Td>
              <Td className="max-w-[280px]">
                <div className="flex items-center gap-2">
                  <TierBadge tier={r.tier} />
                  <Link href={`/p/${app}/issues/${r.issue_id}`} className="truncate font-medium hover:underline" title={r.title}>{r.title}</Link>
                </div>
                <p className="text-2xs text-muted">{num(r.complaints)} complaints{r.rating_drag ? ` · costs ${r.rating_drag.toFixed(3)}★ of average rating` : ""}</p>
              </Td>
              <Td className="min-w-[220px]">
                <div className="relative h-2 rounded-full bg-sunken">
                  <span className="absolute h-2 rounded-full" style={{ left: `${(r.affected.low / maxHigh) * 100}%`, width: `${Math.max(1, ((r.affected.high - r.affected.low) / maxHigh) * 100)}%`, background: heat(0.45) }} />
                  <span className="absolute -top-0.5 h-3 w-0.5 rounded bg-ink" style={{ left: `${(r.affected.mid / maxHigh) * 100}%` }} />
                </div>
                <p className="num mt-1 text-xs text-muted">{k(r.affected.low)}–{k(r.affected.high)} <span className="text-ink">(~{k(r.affected.mid)})</span></p>
              </Td>
              <Td align="right">{k(r.reach_quarter)}</Td>
              <Td align="right" title={r.impact_label}>{r.impact} <span className="text-2xs text-muted">{r.impact_label}</span></Td>
              <Td align="right" title={r.confidence_why}>{Math.round(r.confidence * 100)}%</Td>
              <Td align="right">
                {can("editor") ? (
                  <input type="number" min="0.5" step="0.5" defaultValue={r.effort ?? ""} placeholder="enter"
                         onBlur={(e) => { if (String(r.effort ?? "") !== e.target.value) save(r.issue_id, e.target.value); }}
                         className="num h-7 w-20 rounded border border-line-strong bg-surface px-2 text-right text-sm focus:border-accent focus:outline-none" />
                ) : (r.effort ?? "—")}
              </Td>
              <Td align="right">
                {r.rice == null ? <span className="text-xs text-faint">needs effort</span> : (
                  <span className="num rounded px-1.5 py-0.5 text-xs font-semibold" style={{ background: heat(0.2 + 0.8 * (r.rice / maxRice)), color: heatInk(0.2 + 0.8 * (r.rice / maxRice)) }}>{k(r.rice)}</span>
                )}
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
      <div className="space-y-1 border-t border-line px-4 py-3 text-xs text-muted">{p.notes.map((n) => <p key={n}>{n}</p>)}</div>
    </Panel>
  );
}
