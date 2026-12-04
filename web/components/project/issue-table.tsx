"use client";

import Link from "next/link";
import { Spark } from "@/components/charts/spark";
import { Badge, TierBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/page";
import { Tip } from "@/components/ui/tooltip";
import { fixed, pct, ratio } from "@/lib/format";
import type { IssueCard, PriorityParts } from "@/lib/types";
import { cn } from "@/lib/utils";

export function PriorityBar({ p, score }: { p: PriorityParts; score?: number }) {
  return (
    <Tip
      content={
        <div className="space-y-0.5">
          <p className="font-medium">Priority {Math.round(score ?? p.score)} / 100</p>
          <p>Reach {fixed(p.reach)} · Severity {fixed(p.severity)} · Momentum {fixed(p.momentum)}</p>
          <p>Confidence {fixed(p.confidence)}{!p.actionable && " · halved: not specific enough to act on"}</p>
        </div>
      }
    >
      <span className="flex items-center gap-2">
        <span className="h-1.5 w-14 overflow-hidden rounded-full bg-sunken">
          <span className="block h-full rounded-full bg-ink-2" style={{ width: `${Math.min(100, score ?? p.score)}%` }} />
        </span>
        <span className="num w-6 text-right text-xs font-medium">{Math.round(score ?? p.score)}</span>
      </span>
    </Tip>
  );
}

export function Growth({ g, p }: { g: number; p: number }) {
  const sig = p < 0.05;
  const up = g > 1;
  return (
    <Tip content={sig ? `Statistically significant ${up ? "rise" : "fall"} (p = ${p.toFixed(3)})` : `Not statistically significant (p = ${p.toFixed(2)})`}>
      <span className={cn("num text-xs", sig ? (up ? "font-medium text-bad" : "font-medium text-good") : "text-muted")}>
        {ratio(g)}
        {sig && (up ? " ▲" : " ▼")}
      </span>
    </Tip>
  );
}

export function IssueTable({ app, issues, scores }: { app: string; issues: IssueCard[]; scores?: Record<number, number> }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th className="w-8">#</Th>
          <Th>Problem</Th>
          <Th>Priority</Th>
          <Th align="right">Share, last 4 weeks</Th>
          <Th align="right">Growth / week</Th>
          <Th align="right">Rating cost</Th>
          <Th>16-week trend</Th>
          <Th>Signals</Th>
        </tr>
      </thead>
      <tbody>
        {issues.map((i, idx) => (
          <tr key={i.issue_id} className="group hover:bg-canvas">
            <Td className="num text-xs text-muted">{scores ? idx + 1 : i.rank}</Td>
            <Td className="max-w-[26rem]">
              <Link href={`/p/${app}/issues/${i.issue_id}`} className="flex items-start gap-2">
                <TierBadge tier={i.tier} className="mt-px" />
                <span className="min-w-0">
                  <span className="line-clamp-1 font-medium text-ink group-hover:text-accent">{i.title}</span>
                  {i.auto_title && <span className="line-clamp-1 text-xs text-faint">auto: {i.auto_title}</span>}
                </span>
              </Link>
            </Td>
            <Td><PriorityBar p={i.priority_parts} score={scores?.[i.issue_id]} /></Td>
            <Td align="right">
              <Tip content={`95% CI ${pct(i.share_recent_ci[0])} – ${pct(i.share_recent_ci[1])}`}>
                <span>
                  <span className="text-ink">{pct(i.share_recent)}</span>
                  <span className="ml-1.5 text-xs text-faint">{i.k_recent}/{i.n_recent}</span>
                </span>
              </Tip>
            </Td>
            <Td align="right"><Growth g={i.growth_per_week} p={i.trend_p} /></Td>
            <Td align="right">
              {i.drag != null ? (
                <Tip content={i.drag_ci ? `Stars the average rating loses to this problem. 95% CI ${fixed(i.drag_ci[0], 3)}–${fixed(i.drag_ci[1], 3)}★` : undefined}>
                  <span className="text-xs">{fixed(i.drag, 3)}★</span>
                </Tip>
              ) : <span className="text-faint">—</span>}
            </Td>
            <Td><Spark values={i.spark} /></Td>
            <Td>
              <span className="flex flex-wrap gap-1">
                {i.alert && <Badge tone="bad">alert</Badge>}
                {i.regressions.length > 0 && <Badge tone="warn" >worse in {i.regressions[0]}</Badge>}
                {i.change_points > 0 && !i.alert && <Badge>shift</Badge>}
              </span>
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
