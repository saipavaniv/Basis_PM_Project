"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ShareChart } from "@/components/charts/trend";
import { AskPanel } from "@/components/project/ask";
import { Loadable } from "@/components/project/guard";
import { IssueTable } from "@/components/project/issue-table";
import { Panel, Stat } from "@/components/ui/page";
import { TierBar } from "@/components/ui/tierbar";
import { useApi } from "@/lib/api";
import { date, fixed, num, pct, ratio, ver } from "@/lib/format";
import type { Overview } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function OverviewPage() {
  const { key } = useParams<{ key: string }>();
  const r = useApi<Overview>(`/api/projects/${key}/overview`);
  return <Loadable {...r} retry={() => r.mutate()}>{(o) => <OverviewBody o={o} k={key} />}</Loadable>;
}

function OverviewBody({ o, k }: { o: Overview; k: string }) {
  const s = o.series;
  const n = s.total.length;
  const last4 = (a: number[]) => a.slice(-4).reduce((x, y) => x + y, 0);
  const prev4 = (a: number[]) => a.slice(-8, -4).reduce((x, y) => x + y, 0);
  const rateNow = last4(s.complaints) / Math.max(1, last4(s.total));
  const ratePrev = prev4(s.complaints) / Math.max(1, prev4(s.total));
  const markers = o.change_points.map((c) => ({ at: c.week, label: c.direction === "up" ? "▲ shift" : "▼ shift" }));

  return (
    <div className="space-y-5 px-6 py-5">
      <div className="grid grid-cols-2 gap-x-6 gap-y-4 rounded-lg border border-line bg-surface px-5 py-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Reviews analysed" value={num(o.reviews_total)} sub={`${num(o.complaints_total)} specific complaints`} />
        <Stat
          label="Complaint rate, last 4 weeks"
          value={pct(rateNow)}
          sub={<span className={cn(rateNow > ratePrev ? "text-bad" : "text-good")}>{rateNow >= ratePrev ? "up" : "down"} from {pct(ratePrev)} the 4 weeks before</span>}
        />
        {o.mean_rating == null ? (
          <Stat label="Average rating in data" value="—" sub="this source has no star ratings" />
        ) : (
          <Stat label="Average rating in data" value={`${fixed(o.mean_rating)}★`} sub={`over ${o.weeks.length} complete weeks`} />
        )}
        <div>
          <p className="text-xs text-muted">Problems found</p>
          <p className="num mt-0.5 text-lg font-semibold">{o.summary.issues}</p>
          <TierBar tiers={o.summary.tiers} className="mt-1" />
        </div>
        <Stat label="Active alerts" value={<span className={o.alerts.length ? "text-bad" : ""}>{o.alerts.length}</span>} sub="surges that pass false-discovery control" />
        <Stat label="Releases tracked" value={o.summary.releases} sub={`${o.summary.version_regressions} problem regressions found`} />
      </div>

      <AskPanel app={k} />

      {o.brief?.grounded && o.brief.headline && (
        <Panel title="Brief" actions={<span className="text-xs text-muted">AI-written from the claims below; every number was checked against them</span>}>
          <p className="font-medium">{o.brief.headline}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-2">{o.brief.bullets?.map((b, i) => <li key={i}>{b}</li>)}</ul>
          {o.brief.watch && <p className="mt-2 text-xs text-muted">Watch next: {o.brief.watch}</p>}
        </Panel>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel
          title="Share of reviews that are complaints"
          actions={<span className="flex items-center gap-3 text-xs text-muted"><Legend color="bg-accent" label="complaint rate" /><Legend dashed label="average rating (right)" /></span>}
        >
          <ShareChart weeks={o.weeks} share={s.complaint_rate} secondary={s.rating} secondaryLabel="rating" markers={markers} height={240} />
          {o.change_points.length > 0 && (
            <p className="mt-2 text-xs text-muted">
              Marked weeks are statistically significant shifts (PELT, p &lt; 0.01):{" "}
              {o.change_points.map((c) => `${date(c.week, false)} ${pct(c.before)}→${pct(c.after)}${c.releases_near.length ? ` near ${c.releases_near.join(", ")}` : ""}`).join("; ")}.
            </p>
          )}
        </Panel>
        <Panel title={`Alerts (${o.alerts.length})`} bodyClassName="p-0">
          {o.alerts.length === 0 ? (
            <p className="px-4 py-4 text-sm text-muted">No problem is surging right now. Alerts fire when the last 2 weeks are significantly above the 8 weeks before (Benjamini–Hochberg q &lt; 0.05).</p>
          ) : (
            <ul className="divide-y divide-line">
              {o.alerts.map((a) => (
                <li key={a.issue_id}>
                  <Link href={`/p/${k}/issues/${a.issue_id}`} className="block px-4 py-3 hover:bg-canvas">
                    <p className="line-clamp-1 text-sm font-medium">{a.title}</p>
                    <p className="num mt-0.5 text-xs text-muted">
                      <span className="font-medium text-bad">{pct(a.rate_recent)}</span> of recent complaints vs {pct(a.rate_base)} normally · {ratio(a.lift)} · {a.k_recent} reviews
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <Panel title="Priorities" actions={<Link href={`/p/${k}/issues`} className="text-xs text-accent hover:underline">All {o.summary.issues} problems</Link>} bodyClassName="p-0">
        <IssueTable app={k} issues={o.top_issues} />
      </Panel>

      <Panel title="Releases" bodyClassName="p-0">
        <div className="scroll-thin flex gap-px overflow-x-auto bg-line">
          {o.versions.timeline.slice(-12).map((v) => {
            const flagged = o.versions.flagged.find((f) => f.version === v.version);
            return (
              <div key={v.version} className="min-w-32 flex-1 bg-surface px-3 py-2.5">
                <p className="text-xs font-medium">{ver(v.version)}</p>
                <p className="text-2xs text-muted">{date(v.released, false)} · {num(v.reviews)} reviews</p>
                <p className={cn("num mt-1 text-sm", flagged ? "font-medium text-bad" : "text-ink-2")} title={flagged ? `Significantly more complaints than the two releases before (${ratio(flagged.ratio)})` : undefined}>
                  {pct(v.complaint_rate)} <span className="text-2xs font-normal text-muted">complaints</span>
                </p>
              </div>
            );
          })}
        </div>
        <p className="border-t border-line px-4 py-2 text-xs text-muted">Release dates are inferred from when each version's reviews start appearing. Red = significantly more complaints than the two releases before.</p>
      </Panel>
    </div>
  );
}

function Legend({ color, label, dashed }: { color?: string; label: string; dashed?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {dashed ? <span className="w-3 border-t border-dashed border-ink-2" /> : <span className={cn("h-0.5 w-3 rounded", color)} />}
      {label}
    </span>
  );
}
