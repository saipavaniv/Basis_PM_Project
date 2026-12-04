"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { ProjectIcon } from "@/components/shell/project-icon";
import { useNewProject } from "@/components/shell/new-project";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PageHeader, Panel, Table, Td, Th } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { Empty, ErrorState } from "@/components/ui/states";
import { TierBar } from "@/components/ui/tierbar";
import { useApi } from "@/lib/api";
import { ago, date, num } from "@/lib/format";
import { useProjects } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { ActivityItem, Project } from "@/lib/types";

export default function WorkspaceHome() {
  const { data, error, mutate } = useProjects();
  const { open } = useNewProject();
  const { can, workspace } = useSession();
  const activity = useApi<ActivityItem[]>("/api/activity", { limit: 15 });

  return (
    <div className="pb-10">
      <PageHeader
        title={workspace}
        description="Each project is one app: its reviews, the problems found in them, and the decisions your team makes."
        actions={can("editor") && <Button variant="primary" onClick={open}><Plus /> New project</Button>}
      />
      <div className="grid items-start gap-5 px-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel title="Projects" bodyClassName="p-0">
          {error ? <ErrorState error={error} retry={() => mutate()} className="m-4" /> : !data ? <LoadingRows /> : data.length === 0 ? (
            <Empty
              className="m-4"
              title="No projects yet"
              action={can("editor") && <Button variant="primary" onClick={open}><Plus /> Create the first project</Button>}
            >
              Type an app name or paste a store link. Basis collects its public reviews, groups complaints into problems and
              measures each one.
            </Empty>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Project</Th>
                  <Th>Data</Th>
                  <Th>Problems by priority</Th>
                  <Th align="right">Alerts</Th>
                  <Th>Most urgent</Th>
                  <Th align="right">Backtest</Th>
                </tr>
              </thead>
              <tbody>
                {data.map((p) => <ProjectRow key={p.app_key} p={p} />)}
              </tbody>
            </Table>
          )}
        </Panel>
        <Panel title="Recent activity" actions={<Link href="/activity" className="text-xs text-accent hover:underline">All activity</Link>} bodyClassName="p-0">
          {!activity.data ? <LoadingRows rows={4} /> : activity.data.length === 0 ? (
            <p className="px-4 py-4 text-xs text-muted">Nothing yet. Hypotheses, decisions and finished analyses show up here.</p>
          ) : (
            <ul className="divide-y divide-line">
              {activity.data.map((a) => (
                <li key={a.id} className="px-4 py-2.5 text-xs">
                  <p className="text-ink">{a.message}</p>
                  <p className="mt-0.5 text-muted">{a.user_name || "System"} · {ago(a.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}

function ProjectRow({ p }: { p: Project }) {
  const running = p.job && (p.job.status === "running" || p.job.status === "queued");
  return (
    <tr className="hover:bg-canvas">
      <Td>
        <Link href={`/p/${p.app_key}`} className="flex items-center gap-2.5">
          <ProjectIcon name={p.name} icon={p.icon} size={28} />
          <span className="min-w-0">
            <span className="block truncate font-medium text-ink">{p.name}</span>
            <span className="block text-xs text-muted">
              {p.source === "github" ? "GitHub issues" : p.source === "csv" ? "Uploaded feedback" : [p.play_id && "Google Play", p.apple_id && "App Store"].filter(Boolean).join(" + ")}
              {p.holdout && <Badge tone="outline" className="ml-1.5">hold-out</Badge>}
            </span>
          </span>
        </Link>
      </Td>
      <Td>
        {running ? (
          <span className="text-xs text-accent">{p.job?.message || "Analysis running…"}</span>
        ) : (
          <span className="text-xs">
            <span className="num text-ink">{num(p.reviews)}</span> <span className="text-muted">reviews</span>
            {p.first_review && <span className="block whitespace-nowrap text-muted">{date(p.first_review, false)} – {date(p.last_review)}</span>}
          </span>
        )}
      </Td>
      <Td>{p.status === "analysed" ? <TierBar tiers={p.tiers} /> : <span className="text-xs text-muted">{p.status === "empty" ? "No reviews yet" : "Not analysed yet"}</span>}</Td>
      <Td align="right">{p.alerts ? <span className="font-medium text-bad">{p.alerts}</span> : <span className="text-faint">0</span>}</Td>
      <Td className="max-w-72">
        {p.top[0] ? (
          <Link href={`/p/${p.app_key}/issues/${p.top[0].issue_id}`} className="line-clamp-1 text-xs text-ink-2 hover:text-accent">
            {p.top[0].title}
          </Link>
        ) : <span className="text-xs text-faint">—</span>}
      </Td>
      <Td align="right">
        {p.score ? <span title={`Product Understanding Score on the ${p.score.split} backtest`} className="text-xs">PUS {p.score.pus.toFixed(1)}</span> : <span className="text-xs text-faint">—</span>}
      </Td>
    </tr>
  );
}
