"use client";

import { Play } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";
import { mutate } from "swr";
import { Button } from "@/components/ui/button";
import { LoadingRows } from "@/components/ui/skeleton";
import { Empty, ErrorState } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useProject } from "./context";

/** Standard loading / not-analysed / error handling for project pages. */
export function Loadable<T>({ data, error, retry, rows, loadingLabel, children }: { data: T | undefined; error: unknown; retry?: () => void; rows?: number; loadingLabel?: string; children: (d: T) => React.ReactNode }) {
  if (error) {
    if (error instanceof ApiError && error.status === 409) return <NotAnalysed />;
    return <ErrorState error={error} retry={retry} className="m-6" />;
  }
  if (data === undefined) return loadingLabel ? (
    <div><p className="px-6 pt-4 text-xs text-muted">{loadingLabel}</p><LoadingRows rows={rows ?? 8} /></div>
  ) : <LoadingRows rows={rows ?? 8} />;
  return <>{children(data)}</>;
}

export function NotAnalysed() {
  const { project } = useProject();
  const { can } = useSession();
  const running = project.job && (project.job.status === "running" || project.job.status === "queued");
  return (
    <Empty
      className="m-6"
      title={running ? "Analysis in progress" : project.reviews ? "Reviews collected, not analysed yet" : "No reviews collected yet"}
      action={!running && can("editor") && <AnalyzeButton full={!project.reviews} />}
    >
      {running
        ? `${project.job?.message || "Working…"} This page fills in when it finishes.`
        : "Run the analysis to group complaints into problems, measure trends and test what changed between releases."}
    </Empty>
  );
}

export function AnalyzeButton({ full, variant = "primary" }: { full?: boolean; variant?: "primary" | "secondary" }) {
  const { project, reload } = useProject();
  const [busy, setBusy] = React.useState(false);
  async function run() {
    setBusy(true);
    try {
      await api.post(`/api/projects/${project.app_key}/analyze`, {
        steps: full ? ["collect", "clean", "understand", "evidence"] : project.reviews ? ["collect", "clean", "understand", "evidence"] : undefined,
      });
      toast.success("Analysis started. You can keep working — progress shows in the status bar.");
      reload();
      mutate((k) => Array.isArray(k) && k[0] === "/api/jobs");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Button variant={variant} onClick={run} loading={busy}>
      <Play /> {project.reviews ? "Update and re-analyse" : "Collect and analyse"}
    </Button>
  );
}
