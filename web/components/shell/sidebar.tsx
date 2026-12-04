"use client";

import { ChevronDown, ChevronRight, FlaskConical, History, Plus, Users } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import * as React from "react";
import { TierBadge } from "@/components/ui/badge";
import { Tip } from "@/components/ui/tooltip";
import { useApi } from "@/lib/api";
import { useProjects } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { IssueCard, Project } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ProjectIcon } from "./project-icon";
import { useNewProject } from "./new-project";

export function Sidebar() {
  const { data: projects, error } = useProjects();
  const { key } = useParams<{ key?: string }>();
  const [filter, setFilter] = React.useState("");
  const { open } = useNewProject();
  const { can } = useSession();
  const list = (projects || []).filter((p) => !filter || p.name.toLowerCase().includes(filter.toLowerCase()));

  return (
    <aside className="flex w-[248px] shrink-0 flex-col border-r border-line bg-surface">
      <div className="flex items-center gap-1.5 px-3 pb-2 pt-3">
        <input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter projects"
          aria-label="Filter projects"
          className="h-7 min-w-0 flex-1 rounded-md border border-line bg-canvas px-2 text-xs placeholder:text-faint focus:border-accent focus:outline-none"
        />
        {can("editor") && (
          <Tip content="New project">
            <button onClick={open} className="grid size-7 place-items-center rounded-md text-ink-2 hover:bg-sunken" aria-label="New project">
              <Plus className="size-4" />
            </button>
          </Tip>
        )}
      </div>
      <nav className="scroll-thin flex-1 overflow-y-auto px-2 pb-3" aria-label="Projects">
        <p className="px-2 pb-1 pt-2 text-2xs font-medium text-faint">Projects</p>
        {error && <p className="px-2 text-xs text-bad">Couldn&apos;t load projects.</p>}
        {!projects && !error && <div className="space-y-1 px-2">{[0, 1, 2].map((i) => <div key={i} className="h-7 animate-pulse rounded bg-sunken" />)}</div>}
        {projects && list.length === 0 && (
          <p className="px-2 py-2 text-xs text-muted">{filter ? "No project matches." : "No projects yet."}</p>
        )}
        {list.map((p) => (
          <ProjectNode key={p.app_key} p={p} active={p.app_key === key} />
        ))}
      </nav>
      <div className="border-t border-line p-2">
        <SideLink href="/activity" icon={<History />} label="Activity" />
        <SideLink href="/lab" icon={<FlaskConical />} label="Lab" hint="Backtests and the self-improving loop" />
        <SideLink href="/members" icon={<Users />} label="Members" />
      </div>
    </aside>
  );
}

function SideLink({ href, icon, label, hint }: { href: string; icon: React.ReactNode; label: string; hint?: string }) {
  const path = usePathname();
  const active = path.startsWith(href);
  return (
    <Link
      href={href}
      title={hint}
      className={cn(
        "flex h-7 items-center gap-2 rounded-md px-2 text-sm text-ink-2 hover:bg-sunken [&_svg]:size-3.5 [&_svg]:text-muted",
        active && "bg-sunken font-medium text-ink",
      )}
    >
      {icon}
      {label}
    </Link>
  );
}

function ProjectNode({ p, active }: { p: Project; active: boolean }) {
  const [open, setOpen] = React.useState(active);
  React.useEffect(() => {
    if (active) setOpen(true);
  }, [active]);
  const running = p.job && (p.job.status === "running" || p.job.status === "queued");
  return (
    <div>
      <div className={cn("group flex h-7 items-center rounded-md pr-1.5", active ? "bg-accent-soft" : "hover:bg-sunken")}>
        <button
          onClick={() => setOpen((o) => !o)}
          className="grid size-6 shrink-0 place-items-center text-faint hover:text-ink"
          aria-label={open ? `Collapse ${p.name}` : `Expand ${p.name}`}
          aria-expanded={open}
        >
          {open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        </button>
        <Link href={`/p/${p.app_key}`} className="flex min-w-0 flex-1 items-center gap-2">
          <ProjectIcon name={p.name} icon={p.icon} size={16} />
          <span className={cn("truncate text-sm", active ? "font-medium text-accent-ink" : "text-ink")}>{p.name}</span>
        </Link>
        {running ? (
          <span className="size-1.5 shrink-0 animate-pulse rounded-full bg-accent" title="Analysis running" />
        ) : p.alerts ? (
          <span className="num shrink-0 rounded bg-bad-soft px-1 text-2xs font-medium text-bad" title={`${p.alerts} active alerts`}>
            {p.alerts}
          </span>
        ) : null}
      </div>
      {open && <ProjectIssues p={p} />}
    </div>
  );
}

/** The project's highest-priority problems, listed like requests in a collection. */
function ProjectIssues({ p }: { p: Project }) {
  const { data } = useApi<IssueCard[]>(p.status === "analysed" ? `/api/projects/${p.app_key}/issues` : null);
  const { id } = useParams<{ id?: string }>();
  const path = usePathname();
  if (p.status !== "analysed") {
    return <p className="py-1 pl-8 pr-2 text-xs text-muted">{p.status === "empty" ? "No reviews yet" : "Not analysed yet"}</p>;
  }
  if (!data) return <div className="ml-8 mr-2 h-5 animate-pulse rounded bg-sunken" />;
  const top = data.slice(0, 8);
  return (
    <ul className="pb-1">
      {top.map((i) => {
        const active = path.includes(`/p/${p.app_key}/issues`) && id === String(i.issue_id);
        return (
          <li key={i.issue_id}>
            <Link
              href={`/p/${p.app_key}/issues/${i.issue_id}`}
              className={cn("flex h-7 items-center gap-2 rounded-md pl-8 pr-2 hover:bg-sunken", active && "bg-sunken")}
              title={i.title}
            >
              <TierBadge tier={i.tier} />
              <span className={cn("truncate text-xs", active ? "text-ink" : "text-ink-2")}>{i.title}</span>
            </Link>
          </li>
        );
      })}
      {data.length > top.length && (
        <li>
          <Link href={`/p/${p.app_key}/issues`} className="flex h-6 items-center pl-8 text-xs text-muted hover:text-ink">
            All {data.length} problems
          </Link>
        </li>
      )}
    </ul>
  );
}
