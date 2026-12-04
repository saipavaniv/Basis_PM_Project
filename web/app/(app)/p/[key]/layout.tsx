"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { ProjectCtx } from "@/components/project/context";
import { AnalyzeButton } from "@/components/project/guard";
import { SourcesButton } from "@/components/project/sources";
import { ProjectIcon } from "@/components/shell/project-icon";
import { Badge } from "@/components/ui/badge";
import { LoadingRows } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { date, num } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Project } from "@/lib/types";
import { cn } from "@/lib/utils";

const TABS = [
  ["", "Overview"],
  ["reviews", "Reviews"],
  ["issues", "Issues"],
  ["hypotheses", "Hypotheses"],
  ["compare", "Compare"],
  ["releases", "Releases"],
  ["forecast", "Forecast"],
  ["prioritise", "Prioritise"],
  ["churn", "Churn"],
  ["strategy", "Strategy"],
  ["decisions", "Decisions"],
  ["reports", "Reports"],
  ["experiments", "Experiments"],
] as const;

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  const { key } = useParams<{ key: string }>();
  const path = usePathname();
  const { can } = useSession();
  const { data, error, mutate } = useApi<Project>(`/api/projects/${key}`, undefined, {
    refreshInterval: (d) => (d?.job && (d.job.status === "running" || d.job.status === "queued") ? 3000 : 0),
  });
  if (error) return <ErrorState error={error} className="m-6" />;
  if (!data) return <LoadingRows />;
  const base = `/p/${key}`;
  const running = data.job && (data.job.status === "running" || data.job.status === "queued");
  return (
    <ProjectCtx.Provider value={{ project: data, reload: () => mutate() }}>
      <div className="sticky top-0 z-20 border-b border-line bg-surface">
        <div className="flex flex-wrap items-center gap-3 px-6 pt-4">
          <ProjectIcon name={data.name} icon={data.icon} size={32} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-lg font-semibold tracking-tight">{data.name}</h1>
              {data.holdout && <Badge tone="outline" >hold-out app</Badge>}
            </div>
            <p className="text-xs text-muted">
              <span className="num">{num(data.reviews)}</span> {data.source === "github" ? "issues and comments" : data.source === "csv" ? "rows of feedback" : data.source === "web" ? "posts and comments" : "reviews"}
              {data.first_review && <> from {date(data.first_review)} to {date(data.last_review)}</>}
              {data.as_of && <> · analysed up to {date(data.as_of)}</>}
              {data.play_id && (
                <a className="ml-2 inline-flex items-center gap-0.5 hover:text-ink" target="_blank" rel="noreferrer"
                   href={`https://play.google.com/store/apps/details?id=${data.play_id}`}>Google Play <ExternalLink className="size-3" /></a>
              )}
              {data.github && (
                <a className="ml-2 inline-flex items-center gap-0.5 hover:text-ink" target="_blank" rel="noreferrer"
                   href={`https://github.com/${data.github.owner}/${data.github.repo}/issues`}>GitHub issues <ExternalLink className="size-3" /></a>
              )}
              {data.apple_id && (
                <a className="ml-2 inline-flex items-center gap-0.5 hover:text-ink" target="_blank" rel="noreferrer"
                   href={`https://apps.apple.com/app/id${data.apple_id}`}>App Store <ExternalLink className="size-3" /></a>
              )}
            </p>
          </div>
          {running ? (
            <div className="flex items-center gap-2 text-xs text-ink-2">
              <span className="relative h-1.5 w-36 overflow-hidden rounded bg-sunken">
                <span className="absolute inset-y-0 left-0 bg-accent transition-[width]" style={{ width: `${Math.max(3, (data.job?.progress || 0) * 100)}%` }} />
              </span>
              <span className="max-w-72 truncate">{data.job?.message}</span>
            </div>
          ) : (
            can("editor") && (
              <div className="flex items-center gap-2">
                <SourcesButton project={data} reload={() => mutate()} />
                {data.reviews > 0 && <AnalyzeButton variant="secondary" />}
              </div>
            )
          )}
        </div>
        <nav className="scroll-thin mt-3 flex gap-1 overflow-x-auto px-4" aria-label="Project sections">
          {TABS.map(([slug, label]) => {
            const href = slug ? `${base}/${slug}` : base;
            const active = slug ? path.startsWith(href) : path === base;
            return (
              <Link
                key={slug}
                href={href}
                className={cn(
                  "relative whitespace-nowrap px-2.5 pb-2.5 pt-1 text-sm transition-colors",
                  active ? "font-medium text-ink after:absolute after:inset-x-2 after:bottom-0 after:h-0.5 after:rounded after:bg-accent" : "text-muted hover:text-ink",
                )}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
      {children}
    </ProjectCtx.Provider>
  );
}
