"use client";

import { BellRing, CheckCircle2, Eye } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { Panel, Stat, Table, Td, Th } from "@/components/ui/page";
import { Note } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { date, num, pct, ver } from "@/lib/format";
import { heat, heatInk } from "@/lib/heat";
import { cn } from "@/lib/utils";

interface Watched { issue_id: number; title: string | null; status: "alarm" | "cleared" | "watching"; day: number | null; reviews_at_decision: number | null; baseline: number; share: number; ratio: number | null; k: number; n: number; regressed_at_end: boolean }
interface Release { version: string; store: string; released: string; last_seen: string; complaints: number; baseline_versions: string[]; days_observed: number; problems?: Watched[]; alarms: Watched[] }
interface Watch {
  as_of: string; theta: number; alpha: number; beta: number; recent: Release[]; history: Release[];
  backtest: { releases: number; regressions: number; caught: number; missed: number; recall: number; median_days: number | null; p75_days: number | null; alarms: number; unconfirmed_alarms: number } | null;
  notes: string[];
}

export default function ReleasesPage() {
  const { key } = useParams<{ key: string }>();
  const r = useApi<Watch>(`/api/projects/${key}/release-watch`);
  return <Loadable data={r.data} error={r.error} retry={() => r.mutate()}>{(w) => <Body w={w} app={key} />}</Loadable>;
}

function Body({ w, app }: { w: Watch; app: string }) {
  const bt = w.backtest;
  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="Release watch" actions={<span className="text-xs text-muted">sequential test after every review · tuned to a {w.theta}× rise</span>}>
        <p className="max-w-3xl text-sm text-ink-2">
          Each new release is watched review by review. As soon as a problem's share is convincingly higher than in the two releases before it, Basis raises an alarm, usually days after release instead of at month-end. The test can be checked after every review without inflating false alarms (Wald's sequential probability ratio test).
        </p>
        {bt ? (
          <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            <Stat label="Regressions caught early" value={`${bt.caught} of ${bt.regressions}`} sub={`${pct(bt.recall, 0)} of what a full-release test finds`} />
            <Stat label="Typical alarm" value={bt.median_days == null ? "—" : `day ${bt.median_days}`} sub={bt.p75_days != null ? `3 in 4 by day ${bt.p75_days}` : undefined} />
            <Stat label="Releases replayed" value={num(bt.releases)} sub="every past release, review by review" />
            <Stat label="Unconfirmed alarms" value={num(bt.unconfirmed_alarms)} sub={`of ${bt.alarms} alarms; worth a look, not proof`} />
          </div>
        ) : (
          <Note className="mt-3">{w.notes[1] || "No past regressions to replay yet."}</Note>
        )}
      </Panel>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        {w.recent.length === 0 && <Note>No release in the last 45 days has enough complaints yet.</Note>}
        {w.recent.map((r) => <ReleaseCard key={r.version} r={r} app={app} />)}
      </div>

      <Panel title="Every release" bodyClassName="p-0">
        <Table>
          <thead><tr><Th>Version</Th><Th>Store</Th><Th>Released</Th><Th align="right">Complaints</Th><Th>Compared with</Th><Th>Alarms</Th></tr></thead>
          <tbody>
            {w.history.map((r) => (
              <tr key={r.version}>
                <Td className="font-medium">{ver(r.version)}</Td>
                <Td className="text-muted">{r.store === "apple" ? "App Store" : "Google Play"}</Td>
                <Td>{date(r.released, false)}</Td>
                <Td align="right">{num(r.complaints)}</Td>
                <Td className="text-xs text-muted">{r.baseline_versions.map(ver).join(", ")}</Td>
                <Td>
                  {r.alarms.length === 0 ? <span className="text-xs text-muted">none</span> : (
                    <div className="flex flex-wrap gap-1">
                      {r.alarms.slice(0, 3).map((a) => (
                        <Link key={a.issue_id} href={`/p/${app}/issues/${a.issue_id}`} className="rounded px-1.5 py-0.5 text-2xs font-medium"
                              style={{ background: heat(sev(a.ratio)), color: heatInk(sev(a.ratio)) }} title={a.title || ""}>
                          day {a.day} · {(a.title || "").slice(0, 26)}
                        </Link>
                      ))}
                      {r.alarms.length > 3 && <span className="text-2xs text-muted">+{r.alarms.length - 3}</span>}
                    </div>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Panel>
      <p className="text-xs text-muted">{w.notes[0]}</p>
    </div>
  );
}

const sev = (ratio: number | null) => Math.min(1, Math.max(0.3, ((ratio || 1) - 1) / 2 + 0.3));

function ReleaseCard({ r, app }: { r: Release; app: string }) {
  const probs = r.problems || [];
  const cleared = probs.filter((p) => p.status === "cleared").length;
  const watching = probs.filter((p) => p.status === "watching").length;
  const [open, setOpen] = React.useState(false);
  return (
    <section className={cn("rounded-lg border bg-surface", r.alarms.length ? "border-bad/40" : "border-line")}>
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <div>
          <p className="font-semibold">{ver(r.version)} <span className="text-xs font-normal text-muted">· {r.store === "apple" ? "App Store" : "Google Play"}</span></p>
          <p className="text-xs text-muted">released {date(r.released, false)} · {r.days_observed} days of reviews · {num(r.complaints)} complaints</p>
        </div>
        {r.alarms.length ? (
          <span className="inline-flex items-center gap-1 rounded-md bg-bad-soft px-2 py-1 text-xs font-medium text-bad"><BellRing className="size-3.5" /> {r.alarms.length} alarm{r.alarms.length > 1 ? "s" : ""}</span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-md bg-good-soft px-2 py-1 text-xs font-medium text-good"><CheckCircle2 className="size-3.5" /> No regression</span>
        )}
      </header>
      <div className="space-y-2 p-4">
        {r.alarms.map((a) => (
          <Link key={a.issue_id} href={`/p/${app}/issues/${a.issue_id}/root-cause`} className="flex items-center gap-3 rounded-md p-2 hover:bg-canvas">
            <span className="num flex h-10 w-14 shrink-0 flex-col items-center justify-center rounded-md text-xs font-semibold" style={{ background: heat(sev(a.ratio)), color: heatInk(sev(a.ratio)) }}>
              <span className="text-2xs font-normal opacity-90">day</span>{a.day}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium">{a.title}</span>
              <span className="text-xs text-muted">{pct(a.baseline, 1)} → {pct(a.share, 1)} of complaints ({a.ratio ? `${a.ratio.toFixed(1)}×` : ""}) · flagged after {a.reviews_at_decision} reviews</span>
            </span>
            <span className="text-2xs text-accent">root cause →</span>
          </Link>
        ))}
        <p className="flex items-center gap-1.5 text-xs text-muted"><Eye className="size-3.5" /> {probs.length} problems watched · {cleared} cleared · {watching} still collecting evidence</p>
        <button type="button" onClick={() => setOpen((o) => !o)} className="text-xs font-medium text-accent hover:underline">{open ? "Hide" : "Show"} every problem</button>
        {open && (
          <Table>
            <thead><tr><Th>Problem</Th><Th align="right">Before</Th><Th align="right">This release</Th><Th>Status</Th></tr></thead>
            <tbody>
              {probs.sort((a, b) => (b.ratio || 0) - (a.ratio || 0)).map((p) => (
                <tr key={p.issue_id}>
                  <Td className="max-w-[240px] truncate" title={p.title || ""}>{p.title}</Td>
                  <Td align="right">{pct(p.baseline, 1)}</Td>
                  <Td align="right">{pct(p.share, 1)}</Td>
                  <Td className="text-xs">{p.status === "alarm" ? <span className="text-bad">alarm, day {p.day}</span> : p.status === "cleared" ? <span className="text-good">cleared, day {p.day}</span> : <span className="text-muted">watching</span>}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
    </section>
  );
}
