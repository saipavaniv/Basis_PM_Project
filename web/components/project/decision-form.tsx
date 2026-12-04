"use client";

import * as React from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import type { Decision, IssueCard } from "@/lib/types";

export function DecisionForm({ app, issues, issueId, onSaved }: { app: string; issues?: IssueCard[]; issueId?: number; onSaved: (d: Decision) => void }) {
  const today = new Date().toISOString().slice(0, 10);
  const [form, setForm] = React.useState({
    issue_id: issueId != null ? String(issueId) : "", decision: "", rationale: "", intervention: "", expected_outcome: "",
    expected_direction: "down", status: "proposed", owner: "", decided_at: today, review_after: "",
  });
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const d = await api.post<Decision>(`/api/projects/${app}/decisions`, {
        ...form, issue_id: form.issue_id === "" ? null : Number(form.issue_id), review_after: form.review_after || null,
      });
      toast.success("Decision recorded with the current evidence attached.");
      onSaved(d);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid gap-3 sm:grid-cols-2">
      {issues && (
        <Field label="Problem" className="sm:col-span-2" hint="Its evidence is frozen into the ledger as of today.">
          <Select value={form.issue_id} onChange={set("issue_id")}>
            <option value="">Not tied to a specific problem</option>
            {issues.map((i) => <option key={i.issue_id} value={i.issue_id}>{i.tier} · {i.title}</option>)}
          </Select>
        </Field>
      )}
      <Field label="Decision" className="sm:col-span-2">
        <Textarea required value={form.decision} onChange={set("decision")} placeholder="What will the team do?" className="min-h-16" />
      </Field>
      <Field label="Why" className="sm:col-span-2">
        <Textarea value={form.rationale} onChange={set("rationale")} placeholder="The reasoning, in a sentence or two" className="min-h-14" />
      </Field>
      <Field label="Intervention">
        <Input value={form.intervention} onChange={set("intervention")} placeholder="e.g. retry with idempotency key" />
      </Field>
      <Field label="Expected outcome">
        <Input value={form.expected_outcome} onChange={set("expected_outcome")} placeholder="e.g. fewer double-charge complaints" />
      </Field>
      <Field label="Expected change in complaints">
        <Select value={form.expected_direction} onChange={set("expected_direction")}>
          <option value="down">Should go down</option>
          <option value="up">Should go up</option>
          <option value="none">No change expected</option>
        </Select>
      </Field>
      <Field label="Status">
        <Select value={form.status} onChange={set("status")}>
          <option value="proposed">Proposed</option>
          <option value="in_progress">In progress</option>
          <option value="shipped">Shipped</option>
          <option value="abandoned">Abandoned</option>
        </Select>
      </Field>
      <Field label="Owner"><Input value={form.owner} onChange={set("owner")} placeholder="Name or team" /></Field>
      <Field label="Decided on"><Input type="date" value={form.decided_at} onChange={set("decided_at")} /></Field>
      <Field label="Check the outcome after" hint="Optional reminder date."><Input type="date" value={form.review_after} onChange={set("review_after")} /></Field>
      {error ? <ErrorState error={error} className="sm:col-span-2" /> : null}
      <div className="flex justify-end sm:col-span-2">
        <Button type="submit" variant="primary" loading={busy}>Record decision</Button>
      </div>
    </form>
  );
}
