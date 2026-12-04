"use client";

import { Globe2, Plus } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";
import { WEB_KIND, WebLinkChecker, type WebPreview } from "@/components/shell/new-project";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import { Note } from "@/components/ui/states";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";

/** Where a project's feedback comes from, and adding communities, forums or pages next to its store reviews. */
export function SourcesButton({ project, reload }: { project: Project; reload: () => void }) {
  const [busy, setBusy] = React.useState(false);
  const web = project.web || [];
  async function add(p: WebPreview) {
    setBusy(true);
    try {
      await api.post(`/api/projects/${project.app_key}/sources`, { url: p.url });
      toast.success(`Added ${p.label}. Re-analyse to include it.`);
      reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  async function remove(url: string) {
    try {
      await api.del(`/api/projects/${project.app_key}/sources`, { url });
      reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err));
    }
  }
  const fixed = [
    project.play_id && "Google Play reviews",
    project.apple_id && "App Store reviews",
    project.github && `GitHub issues (${project.github.owner}/${project.github.repo})`,
    project.source === "csv" && "Uploaded files",
  ].filter(Boolean) as string[];
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="secondary"><Globe2 /> Sources{web.length ? ` (${fixed.length + web.length})` : ""}</Button>
      </DialogTrigger>
      <DialogContent title="Where this project's feedback comes from" description="Add a subreddit, a community forum, an RSS feed or a reviews page next to the store reviews. Everything is analysed together." wide>
        <ul className="mb-4 divide-y divide-line rounded-md border border-line">
          {fixed.map((f) => (
            <li key={f} className="flex items-center gap-2 px-3 py-2 text-sm"><Badge tone="outline">built in</Badge>{f}</li>
          ))}
          {web.map((w) => (
            <li key={w.url} className="flex items-center gap-2 px-3 py-2 text-sm">
              <Badge>{WEB_KIND[w.kind] || w.kind}</Badge>
              <a href={w.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate hover:underline">{w.label || w.url}</a>
              <button className="text-xs text-muted hover:text-bad" onClick={() => remove(w.url)}>Remove</button>
            </li>
          ))}
        </ul>
        <p className="mb-2 flex items-center gap-1.5 text-sm font-medium"><Plus className="size-4" /> Add a source</p>
        <WebLinkChecker onAdd={add} busy={busy} addLabel="Add to project" />
        <Note className="mt-3">New sources are collected the next time you run “Update and re-analyse”.</Note>
      </DialogContent>
    </Dialog>
  );
}
