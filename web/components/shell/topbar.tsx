"use client";

import * as Popover from "@radix-ui/react-popover";
import { Command } from "cmdk";
import { Bell, ChevronDown, FlaskConical, FolderOpen, LogOut, Plus, Search, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import { TierBadge } from "@/components/ui/badge";
import { Dialog } from "@/components/ui/dialog";
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from "@/components/ui/menu";
import { api, useApi } from "@/lib/api";
import { ago, VERDICT_LABEL } from "@/lib/format";
import { useHotkey } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { ActivityItem, Tier } from "@/lib/types";
import * as D from "@radix-ui/react-dialog";
import { useNewProject } from "./new-project";
import { Wordmark } from "./wordmark";

export function Topbar() {
  const { user, workspace, signOut, can } = useSession();
  const router = useRouter();
  const [paletteOpen, setPaletteOpen] = React.useState(false);
  const openPalette = React.useCallback(() => setPaletteOpen(true), []);
  useHotkey("k", openPalette);
  const { open: newProject } = useNewProject();

  return (
    <header className="flex h-11 shrink-0 items-center gap-3 border-b border-line bg-surface px-3">
      <Link href="/" className="flex items-center" aria-label="Basis home">
        <Wordmark />
      </Link>
      <span className="h-4 w-px bg-line" aria-hidden />
      <Menu>
        <MenuTrigger className="flex h-7 items-center gap-1 rounded-md px-2 text-sm text-ink-2 hover:bg-sunken">
          <span className="max-w-52 truncate">{workspace}</span>
          <ChevronDown className="size-3.5 text-muted" />
        </MenuTrigger>
        <MenuContent align="start">
          <MenuLabel>Workspace</MenuLabel>
          <MenuItem onSelect={() => router.push("/")}><FolderOpen /> Projects</MenuItem>
          {can("editor") && <MenuItem onSelect={newProject}><Plus /> New project</MenuItem>}
          <MenuItem onSelect={() => router.push("/lab")}><FlaskConical /> Lab</MenuItem>
          <MenuItem onSelect={() => router.push("/members")}><Users /> Members and invites</MenuItem>
        </MenuContent>
      </Menu>

      <div className="flex flex-1 justify-center">
        <button
          onClick={openPalette}
          className="flex h-7 w-full max-w-md items-center gap-2 rounded-md border border-line bg-canvas px-2.5 text-xs text-faint hover:border-line-strong"
        >
          <Search className="size-3.5" />
          <span className="flex-1 text-left">Search projects, problems, hypotheses…</span>
          <kbd className="rounded border border-line bg-surface px-1 font-sans text-2xs text-muted">Ctrl K</kbd>
        </button>
      </div>

      {can("owner") && (
        <Link href="/members" className="h-7 rounded-md border border-line-strong px-2.5 text-xs font-medium leading-7 text-ink hover:bg-sunken">
          Invite
        </Link>
      )}
      <Notifications />
      <Menu>
        <MenuTrigger className="grid size-7 place-items-center rounded-full bg-accent text-2xs font-semibold text-white" aria-label="Account">
          {user?.name.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase()}
        </MenuTrigger>
        <MenuContent>
          <div className="px-2 py-1.5">
            <p className="text-sm font-medium">{user?.name}</p>
            <p className="text-xs text-muted">{user?.email} · {user?.role}</p>
          </div>
          <MenuSeparator />
          <MenuItem onSelect={() => { signOut(); router.replace("/login"); }}><LogOut /> Sign out</MenuItem>
        </MenuContent>
      </Menu>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </header>
  );
}

function Notifications() {
  const { user } = useSession();
  const { data } = useApi<ActivityItem[]>("/api/activity", { limit: 25 }, { refreshInterval: 30000 });
  const [seen, setSeen] = React.useState<number>(() => {
    if (typeof window === "undefined") return 0;
    return Number(window.localStorage.getItem("basis.seen") || 0);
  });
  const fresh = (data || []).filter((a) => a.id > seen && a.user_id !== user?.user_id);
  return (
    <Popover.Root onOpenChange={(o) => {
      if (o && data?.length) {
        setSeen(data[0].id);
        try { window.localStorage.setItem("basis.seen", String(data[0].id)); } catch { /* ignore */ }
      }
    }}>
      <Popover.Trigger className="relative grid size-7 place-items-center rounded-md text-ink-2 hover:bg-sunken" aria-label="Notifications">
        <Bell className="size-4" />
        {fresh.length > 0 && <span className="absolute right-1 top-1 size-1.5 rounded-full bg-p0" />}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} className="z-50 w-96 rounded-lg border border-line bg-surface shadow-pop data-[state=open]:animate-in">
          <div className="flex items-center justify-between border-b border-line px-3 py-2">
            <p className="text-sm font-medium">Activity</p>
            <Link href="/activity" className="text-xs text-accent hover:underline">See all</Link>
          </div>
          <ul className="scroll-thin max-h-96 overflow-y-auto py-1">
            {(data || []).slice(0, 12).map((a) => (
              <li key={a.id} className="px-3 py-2 text-xs">
                <p className="text-ink">{a.message}</p>
                <p className="mt-0.5 text-muted">{a.user_name || "System"} · {a.app_key || "workspace"} · {ago(a.created_at)}</p>
              </li>
            ))}
            {data && data.length === 0 && <li className="px-3 py-4 text-xs text-muted">Nothing yet. Activity appears here as your team works.</li>}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

interface SearchResult {
  projects: { app_key: string; name: string; status: string }[];
  issues: { app_key: string; issue_id: number; title: string; tier: Tier; priority: number }[];
  hypotheses: { id: number; app_key: string; text: string; verdict: string }[];
  decisions: { id: number; app_key: string; decision: string; status: string }[];
}

function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter();
  const [q, setQ] = React.useState("");
  const [res, setRes] = React.useState<SearchResult | null>(null);
  React.useEffect(() => {
    if (q.trim().length < 2) {
      setRes(null);
      return;
    }
    const t = setTimeout(() => {
      api.get<SearchResult>("/api/search", { q }).then(setRes).catch(() => setRes(null));
    }, 160);
    return () => clearTimeout(t);
  }, [q]);
  const go = (href: string) => {
    onOpenChange(false);
    setQ("");
    router.push(href);
  };
  const item = "flex h-8 cursor-pointer items-center gap-2 rounded px-2 text-sm data-[selected=true]:bg-sunken";
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 bg-ink/20" />
        <D.Content className="fixed left-1/2 top-[14vh] z-50 w-[calc(100vw-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-lg border border-line bg-surface shadow-pop">
          <D.Title className="sr-only">Search</D.Title>
          <Command shouldFilter={false} label="Search">
            <div className="flex items-center gap-2 border-b border-line px-3">
              <Search className="size-4 text-faint" />
              <Command.Input value={q} onValueChange={setQ} placeholder="Search projects, problems, hypotheses, decisions" className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-faint" />
            </div>
            <Command.List className="scroll-thin max-h-96 overflow-y-auto p-1.5">
              {q.trim().length < 2 && (
                <Command.Group heading="Go to" className="text-2xs text-faint [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                  <Command.Item className={item} onSelect={() => go("/")}>Projects</Command.Item>
                  <Command.Item className={item} onSelect={() => go("/lab")}>Lab</Command.Item>
                  <Command.Item className={item} onSelect={() => go("/activity")}>Activity</Command.Item>
                  <Command.Item className={item} onSelect={() => go("/members")}>Members</Command.Item>
                </Command.Group>
              )}
              {res && (
                <>
                  <Command.Empty className="px-2 py-6 text-center text-sm text-muted">No matches for “{q}”.</Command.Empty>
                  {res.projects.length > 0 && (
                    <Command.Group heading="Projects" className="text-2xs text-faint [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                      {res.projects.map((p) => <Command.Item key={p.app_key} className={item} onSelect={() => go(`/p/${p.app_key}`)}>{p.name}</Command.Item>)}
                    </Command.Group>
                  )}
                  {res.issues.length > 0 && (
                    <Command.Group heading="Problems" className="text-2xs text-faint [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                      {res.issues.map((i) => (
                        <Command.Item key={`${i.app_key}-${i.issue_id}`} className={item} onSelect={() => go(`/p/${i.app_key}/issues/${i.issue_id}`)}>
                          <TierBadge tier={i.tier} />
                          <span className="truncate text-ink">{i.title}</span>
                          <span className="ml-auto text-xs text-muted">{i.app_key}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {res.hypotheses.length > 0 && (
                    <Command.Group heading="Hypotheses" className="text-2xs text-faint [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                      {res.hypotheses.map((h) => (
                        <Command.Item key={h.id} className={item} onSelect={() => go(`/p/${h.app_key}/hypotheses?h=${h.id}`)}>
                          <span className="truncate text-ink">{h.text}</span>
                          <span className="ml-auto shrink-0 text-xs text-muted">{VERDICT_LABEL[h.verdict] || h.verdict}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                  {res.decisions.length > 0 && (
                    <Command.Group heading="Decisions" className="text-2xs text-faint [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                      {res.decisions.map((d) => (
                        <Command.Item key={d.id} className={item} onSelect={() => go(`/p/${d.app_key}/decisions?d=${d.id}`)}>
                          <span className="truncate text-ink">{d.decision}</span>
                        </Command.Item>
                      ))}
                    </Command.Group>
                  )}
                </>
              )}
            </Command.List>
          </Command>
        </D.Content>
      </D.Portal>
    </Dialog>
  );
}
