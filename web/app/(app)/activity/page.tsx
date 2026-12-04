"use client";

import Link from "next/link";
import { PageHeader, Panel } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { useApi } from "@/lib/api";
import { ago, date } from "@/lib/format";
import { useJobs } from "@/lib/hooks";
import type { ActivityItem } from "@/lib/types";

const KIND: Record<string, string> = {
  project: "Project", job_done: "Finished", job_failed: "Failed", hypothesis: "Hypothesis", challenge: "Challenge",
  decision: "Decision", label: "Audit", member: "People",
};

export default function ActivityPage() {
  const a = useApi<ActivityItem[]>("/api/activity", { limit: 150 });
  const { data: jobs } = useJobs();
  return (
    <div className="pb-10">
      <PageHeader title="Activity" description="Everything your team and the background jobs did, newest first." />
      <div className="grid items-start gap-5 px-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel bodyClassName="p-0">
          {!a.data ? <LoadingRows /> : a.data.length === 0 ? <p className="px-4 py-6 text-sm text-muted">Nothing has happened yet.</p> : (
            <ul className="divide-y divide-line">
              {a.data.map((x) => (
                <li key={x.id} className="grid grid-cols-[6rem_minmax(0,1fr)_auto] items-baseline gap-3 px-4 py-2.5 text-sm">
                  <span className={x.kind === "job_failed" ? "text-xs font-medium text-bad" : "text-xs text-muted"}>{KIND[x.kind] || x.kind}</span>
                  <span>
                    {x.message}
                    <span className="block text-xs text-muted">
                      {x.user_name || "System"}
                      {x.app_key && <> in <Link className="hover:text-ink" href={`/p/${x.app_key}`}>{x.app_key}</Link></>}
                    </span>
                  </span>
                  <span className="whitespace-nowrap text-xs text-muted" title={date(x.created_at)}>{ago(x.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Background jobs" bodyClassName="p-0">
          {!jobs ? <LoadingRows rows={3} /> : jobs.length === 0 ? <p className="px-4 py-4 text-xs text-muted">No jobs yet.</p> : (
            <ul className="divide-y divide-line">
              {jobs.map((j) => (
                <li key={j.job_id} className="px-4 py-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{j.kind}{typeof j.params?.app_key === "string" ? ` · ${j.params.app_key}` : ""}</span>
                    <span className={j.status === "failed" ? "text-bad" : j.status === "done" ? "text-good" : "text-accent"}>{j.status}{j.status === "running" ? ` ${Math.round(j.progress * 100)}%` : ""}</span>
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-muted">{j.message}</p>
                  <p className="text-faint">{ago(j.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
