"use client";

import Link from "next/link";
import { useApi } from "@/lib/api";
import { useJobs } from "@/lib/hooks";
import type { ResearchState } from "@/lib/types";
import { cn } from "@/lib/utils";

export function StatusBar() {
  const health = useApi<{ ok: boolean; version: string; llm: string | null; llm_reason?: string | null; apps: number; reviews: number }>("/api/health", undefined, { refreshInterval: 30000 });
  const { running } = useJobs();
  const research = useApi<ResearchState>("/api/lab/research", undefined, { refreshInterval: 60000 });
  const ok = !health.error && health.data?.ok;
  const job = running[0];
  const best = research.data?.best;
  return (
    <footer className="flex h-6 shrink-0 items-center gap-4 border-t border-line bg-surface px-3 text-2xs text-muted">
      <span className="flex items-center gap-1.5">
        <span className={cn("size-1.5 rounded-full", ok ? "bg-good" : health.data || health.error ? "bg-bad" : "bg-faint")} />
        {ok ? "API connected" : health.error ? "API unreachable — run: python -m basis serve" : "Connecting…"}
      </span>
      {health.data && (
        <span className="num">{health.data.apps} projects · {health.data.reviews.toLocaleString("en-IN")} reviews</span>
      )}
      {health.data && (
        <span title={health.data.llm_reason ?? undefined}>
          {health.data.llm ? `AI assist: ${health.data.llm}` : `AI assist off${health.data.llm_reason ? ` (${health.data.llm_reason})` : ""}. Every number is still computed`}
        </span>
      )}
      <span className="flex-1" />
      {job && (
        <span className="flex items-center gap-2">
          <span className="relative h-1 w-24 overflow-hidden rounded bg-sunken">
            <span className="absolute inset-y-0 left-0 bg-accent transition-[width]" style={{ width: `${Math.max(4, job.progress * 100)}%` }} />
          </span>
          <span className="max-w-80 truncate">{job.message}</span>
          {running.length > 1 && <span>+{running.length - 1} more</span>}
        </span>
      )}
      {best && (
        <Link href="/lab" className="num hover:text-ink">
          Recipe #{best.exp_id} · PUS {best.pus.toFixed(1)}
        </Link>
      )}
    </footer>
  );
}
