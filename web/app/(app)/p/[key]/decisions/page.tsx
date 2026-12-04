"use client";

import { Activity, Plus } from "lucide-react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { DecisionForm } from "@/components/project/decision-form";
import { Loadable } from "@/components/project/guard";
import { Verdict } from "@/components/project/verdict";
import { Badge, TierBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Select, Textarea } from "@/components/ui/input";
import { Panel, Table, Td, Th } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { Empty } from "@/components/ui/states";
import { api, useApi } from "@/lib/api";
import { ago, date, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Decision, DecisionStatus, IssueCard } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS: Record<DecisionStatus, { label: string; tone: "neutral" | "accent" | "good" | "warn" }> = {
  proposed: { label: "Proposed", tone: "neutral" },
  in_progress: { label: "In progress", tone: "accent" },
  shipped: { label: "Shipped", tone: "good" },
  abandoned: { label: "Abandoned", tone: "warn" },
};

export default function DecisionsPage() {
  return (
    <React.Suspense>
      <Ledger />
    </React.Suspense>
  );
}

function Ledger() {
  const { key } = useParams<{ key: string }>();
  const router = useRouter();
  const selected = useSearchParams().get("d");
  const { can } = useSession();
  const list = useApi<Decision[]>(`/api/projects/${key}/decisions`);
  const issues = useApi<IssueCard[]>(`/api/projects/${key}/issues`);
  const [creating, setCreating] = React.useState(false);
  const select = (id: number | null) => router.replace(id ? `?d=${id}` : "?", { scroll: false });

  return (
    <Loadable data={list.data} error={list.error} retry={() => list.mutate()}>
      {(rows) => (
        <div className="space-y-4 px-6 py-5">
          <div className="flex items-center justify-between gap-3">
            <p className="max-w-3xl text-sm text-muted">
              What the team decided, why, and what happened after. Evidence is frozen at decision time, and outcome checks report what changed
              afterwards — without claiming the decision caused it.
            </p>
            {can("editor") && <Button variant="primary" onClick={() => setCreating(true)}><Plus /> Record a decision</Button>}
          </div>
          {rows.length === 0 ? (
            <Empty title="No decisions recorded yet" action={can("editor") && <Button variant="primary" onClick={() => setCreating(true)}><Plus /> Record the first decision</Button>}>
              Open a problem and choose “Record a decision”, or start here. Each entry keeps the evidence you had when you decided.
            </Empty>
          ) : (
            <div className={cn("grid items-start gap-5", selected && "xl:grid-cols-[minmax(0,1fr)_440px]")}>
              <Panel bodyClassName="p-0">
                <Table>
                  <thead>
                    <tr><Th>Decided</Th><Th>Problem</Th><Th>Decision</Th><Th>Status</Th><Th>Owner</Th><Th>Check after</Th></tr>
                  </thead>
                  <tbody>
                    {rows.map((d) => (
                      <tr key={d.id} onClick={() => select(d.id)} className={cn("cursor-pointer hover:bg-canvas", String(d.id) === selected && "bg-accent-soft/50")}>
                        <Td className="whitespace-nowrap text-xs">{date(d.decided_at)}</Td>
                        <Td className="max-w-56"><span className="flex items-center gap-1.5">{d.tier && <TierBadge tier={d.tier} />}<span className="line-clamp-1 text-xs">{d.issue_title || "—"}</span></span></Td>
                        <Td className="max-w-80"><span className="line-clamp-2">{d.decision}</span></Td>
                        <Td><Badge tone={STATUS[d.status].tone}>{STATUS[d.status].label}</Badge></Td>
                        <Td className="text-xs">{d.owner || "—"}</Td>
                        <Td className="whitespace-nowrap text-xs">{d.review_after ? date(d.review_after) : "—"}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </Panel>
              {selected && <DecisionDetail app={key} id={Number(selected)} onChange={() => list.mutate()} onClose={() => select(null)} />}
            </div>
          )}
          <Dialog open={creating} onOpenChange={setCreating}>
            {creating && (
              <DialogContent wide title="Record a decision">
                <DecisionForm app={key} issues={issues.data} onSaved={(d) => { setCreating(false); list.mutate(); select(d.id); }} />
              </DialogContent>
            )}
          </Dialog>
        </div>
      )}
    </Loadable>
  );
}

function DecisionDetail({ app, id, onChange, onClose }: { app: string; id: number; onChange: () => void; onClose: () => void }) {
  const { can } = useSession();
  const r = useApi<Decision>(`/api/projects/${app}/decisions/${id}`);
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  if (!r.data) return <Panel><LoadingRows rows={5} /></Panel>;
  const d = r.data;

  async function patch(body: Partial<Decision>) {
    try {
      await api.patch(`/api/projects/${app}/decisions/${id}`, body);
      r.mutate(); onChange();
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  }
  async function addNote(kind: "follow_up" | "outcome") {
    if (!note.trim()) return;
    await api.post(`/api/projects/${app}/decisions/${id}/notes`, { kind, text: note });
    setNote(""); r.mutate();
  }
  async function check() {
    setBusy(true);
    try {
      await api.post(`/api/projects/${app}/decisions/${id}/check`);
      r.mutate();
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }

  return (
    <Panel
      title={`Decision #${d.id}`}
      actions={<button onClick={onClose} className="text-xs text-muted hover:text-ink">Close</button>}
      className="self-start xl:sticky xl:top-[110px]"
    >
      <p className="font-medium">{d.decision}</p>
      <dl className="mt-3 space-y-2 text-sm">
        {d.rationale && <div><dt className="text-xs text-muted">Why</dt><dd>{d.rationale}</dd></div>}
        {d.intervention && <div><dt className="text-xs text-muted">Intervention</dt><dd>{d.intervention}</dd></div>}
        {d.expected_outcome && <div><dt className="text-xs text-muted">Expected outcome</dt><dd>{d.expected_outcome} <span className="text-xs text-muted">(complaints should go {d.expected_direction})</span></dd></div>}
      </dl>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {can("editor") ? (
          <Select value={d.status} onChange={(e) => patch({ status: e.target.value as DecisionStatus })} className="h-7 w-36 text-xs" aria-label="Status">
            {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </Select>
        ) : <Badge tone={STATUS[d.status].tone}>{STATUS[d.status].label}</Badge>}
        {can("editor") && d.issue_id != null && <Button size="sm" onClick={check} loading={busy}><Activity /> Check what happened since</Button>}
      </div>

      {d.evidence && (
        <div className="mt-4 rounded-md bg-sunken px-3 py-2.5">
          <p className="text-xs font-medium text-ink-2">Evidence when decided · {date(d.evidence.as_of)}</p>
          <p className="mt-1 text-xs text-muted">{d.issue_title}: {pct(d.evidence.share_recent)} of complaints ({d.evidence.k_recent}/{d.evidence.n_recent}), priority {Math.round(d.evidence.priority.score)}</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-ink-2">{d.evidence.claims.slice(0, 5).map((c, i) => <li key={i}>{c.text}</li>)}</ul>
        </div>
      )}

      <div className="mt-4">
        <p className="text-xs font-medium text-ink-2">Timeline</p>
        <ol className="mt-2 space-y-3 border-l border-line pl-3">
          <li className="text-xs"><p className="text-ink">Decision recorded</p><p className="text-muted">{date(d.decided_at)}{d.owner ? ` · owner ${d.owner}` : ""}</p></li>
          {(d.notes || []).map((n) => (
            <li key={n.id} className="text-xs">
              {n.kind === "check" && n.data && typeof n.data.status === "string" ? <Verdict v={n.data.status as string} size="sm" className="mb-1" /> : null}
              <p className="text-ink">{n.text}</p>
              <p className="text-muted">{n.kind === "follow_up" ? "Follow-up" : n.kind === "outcome" ? "Outcome" : "Automatic check"} · {n.user_name || "—"} · {ago(n.created_at)}</p>
            </li>
          ))}
        </ol>
      </div>
      {can("editor") && (
        <div className="mt-4 space-y-2">
          <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a follow-up observation or the actual outcome" className="min-h-14" />
          <div className="flex justify-end gap-2">
            <Button size="sm" onClick={() => addNote("follow_up")} disabled={!note.trim()}>Add follow-up</Button>
            <Button size="sm" variant="primary" onClick={() => addNote("outcome")} disabled={!note.trim()}>Record outcome</Button>
          </div>
        </div>
      )}
    </Panel>
  );
}
