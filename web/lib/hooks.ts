"use client";

import * as React from "react";
import { useApi } from "./api";
import type { Job, Project } from "./types";

export function useProjects() {
  return useApi<Project[]>("/api/projects", undefined, { refreshInterval: 20000 });
}

export function useJobs() {
  const [fast, setFast] = React.useState(false);
  const r = useApi<Job[]>("/api/jobs", { limit: 20 }, { refreshInterval: fast ? 2000 : 15000 });
  const running = (r.data || []).filter((j) => j.status === "running" || j.status === "queued");
  React.useEffect(() => setFast(running.length > 0), [running.length]);
  return { ...r, running };
}

/** Keyboard shortcut helper: mod+k etc. */
export function useHotkey(key: string, handler: () => void, mod = true) {
  React.useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === key && (!mod || e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        handler();
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [key, handler, mod]);
}
