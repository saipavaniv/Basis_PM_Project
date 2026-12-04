"use client";

import { RotateCcw, SlidersHorizontal } from "lucide-react";
import { useParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { IssueTable } from "@/components/project/issue-table";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Panel } from "@/components/ui/page";
import { Note } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import type { IssueCard, Tier } from "@/lib/types";

interface Weights { reach: number; severity: number; momentum: number }

export default function IssuesPage() {
  const { key } = useParams<{ key: string }>();
  const r = useApi<IssueCard[]>(`/api/projects/${key}/issues`);
  const recipe = useApi<{ recipe: { priority: { w_reach: number; w_severity: number; w_momentum: number } } }>("/api/lab/recipe");
  const base: Weights | null = recipe.data
    ? { reach: recipe.data.recipe.priority.w_reach, severity: recipe.data.recipe.priority.w_severity, momentum: recipe.data.recipe.priority.w_momentum }
    : null;
  const [w, setW] = React.useState<Weights | null>(null);
  const [q, setQ] = React.useState("");
  const [tier, setTier] = React.useState<"" | Tier>("");
  const [sort, setSort] = React.useState<"priority" | "share" | "growth" | "drag">("priority");
  const [showWeights, setShowWeights] = React.useState(false);
  const weights = w ?? base;

  return (
    <Loadable data={r.data} error={r.error} retry={() => r.mutate()}>
      {(issues) => {
        const scores: Record<number, number> = {};
        for (const i of issues) {
          const p = i.priority_parts;
          if (weights) {
            const tot = weights.reach + weights.severity + weights.momentum || 1;
            const b = (weights.reach * p.reach + weights.severity * p.severity + weights.momentum * p.momentum) / tot;
            scores[i.issue_id] = 100 * Math.sqrt(Math.max(p.confidence, 0)) * b * (p.actionable ? 1 : 0.5);
          } else scores[i.issue_id] = p.score;
        }
        const changed = !!w && !!base && (w.reach !== base.reach || w.severity !== base.severity || w.momentum !== base.momentum);
        const list = issues
          .filter((i) => !tier || i.tier === tier)
          .filter((i) => !q || i.title.toLowerCase().includes(q.toLowerCase()) || i.keywords.some((k) => k.toLowerCase().includes(q.toLowerCase())))
          .sort((a, b) =>
            sort === "priority" ? scores[b.issue_id] - scores[a.issue_id]
              : sort === "share" ? b.share_recent - a.share_recent
              : sort === "growth" ? b.growth_per_week - a.growth_per_week
              : (b.drag ?? 0) - (a.drag ?? 0));
        return (
          <div className="space-y-4 px-6 py-5">
            <div className="flex flex-wrap items-center gap-2">
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by title or keyword" className="w-64" />
              <Select value={tier} onChange={(e) => setTier(e.target.value as "" | Tier)} className="w-32" aria-label="Tier">
                <option value="">All tiers</option>
                {(["P0", "P1", "P2", "P3"] as const).map((t) => <option key={t} value={t}>{t}</option>)}
              </Select>
              <Select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="w-48" aria-label="Sort">
                <option value="priority">Sort by priority</option>
                <option value="share">Sort by share of complaints</option>
                <option value="growth">Sort by growth</option>
                <option value="drag">Sort by rating cost</option>
              </Select>
              <span className="flex-1" />
              <Button variant={showWeights ? "primary" : "secondary"} onClick={() => setShowWeights((s) => !s)}>
                <SlidersHorizontal /> Priority assumptions
              </Button>
            </div>

            {showWeights && weights && (
              <Panel
                title="How priority is calculated"
                actions={changed && <Button size="sm" variant="ghost" onClick={() => setW(null)}><RotateCcw /> Reset to the tested weights</Button>}
              >
                <p className="mb-3 max-w-3xl text-xs text-muted">
                  Priority = 100 × √confidence × weighted average of reach, severity and momentum; vague complaints are halved.
                  Move the weights to see how the ranking changes. These changes are only on your screen — the saved recipe was
                  tuned and validated by the backtest in the Lab.
                </p>
                <div className="grid gap-5 sm:grid-cols-3">
                  {([
                    ["reach", "Reach", "How many people report it (share of recent complaints)"],
                    ["severity", "Severity", "Money and access problems > crashes > slowness; plus how low they rate"],
                    ["momentum", "Momentum", "Statistically rising problems score higher"],
                  ] as const).map(([k, label, hint]) => (
                    <label key={k} className="block">
                      <span className="flex items-center justify-between text-xs font-medium">
                        {label} <span className="num text-muted">{weights[k].toFixed(2)}</span>
                      </span>
                      <input
                        type="range" min={0} max={1} step={0.05} value={weights[k]}
                        onChange={(e) => setW({ ...weights, [k]: Number(e.target.value) })}
                        className="mt-1.5 w-full accent-[var(--color-accent)]"
                      />
                      <span className="text-2xs text-muted">{hint}</span>
                    </label>
                  ))}
                </div>
                {changed && <Note tone="warn" className="mt-3">Showing your weights. Tiers (P0–P3) still reflect the saved recipe.</Note>}
              </Panel>
            )}

            <Panel title={`${list.length} problem${list.length === 1 ? "" : "s"}`} bodyClassName="p-0">
              <IssueTable app={key} issues={list} scores={changed ? scores : undefined} />
            </Panel>
          </div>
        );
      }}
    </Loadable>
  );
}
