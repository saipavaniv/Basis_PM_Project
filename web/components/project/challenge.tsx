"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState, Note } from "@/components/ui/states";
import { ShareChart } from "@/components/charts/trend";
import { api } from "@/lib/api";
import { fixed, pct, pval } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { ChallengeResult } from "@/lib/types";
import { ReviewList } from "./review";
import { Verdict } from "./verdict";

export function ChallengePanel({ app, issueId, title }: { app: string; issueId: number; title: string }) {
  const { can } = useSession();
  const [alt, setAlt] = React.useState("");
  const [res, setRes] = React.useState<ChallengeResult | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setRes(await api.post<ChallengeResult>(`/api/projects/${app}/challenges`, { issue_id: issueId, alternative: alt, save: can("editor") }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={run} className="flex items-end gap-2">
        <Field label={`Could “${title}” be explained by something else?`} className="flex-1">
          <Input value={alt} onChange={(e) => setAlt(e.target.value)} placeholder="e.g. network connectivity, payment gateway, old Android phones" autoFocus />
        </Field>
        <Button type="submit" variant="primary" loading={busy} disabled={alt.trim().length < 3}>Investigate</Button>
      </form>
      {error ? <ErrorState error={error} /> : null}
      {res && (
        <div className="space-y-4 animate-in">
          <div className="flex items-start gap-3">
            <Verdict v={res.verdict} />
            <p className="text-sm">{res.headline}</p>
          </div>
          {res.alternative_issue && (
            <p className="text-xs text-muted">Compared against the closest existing problem: <span className="text-ink">{res.alternative_issue.title}</span>. Words searched: {res.lexicon.slice(0, 12).join(", ")}.</p>
          )}
          <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2">
            {res.checks.map((c) => (
              <div key={c.name} className="bg-surface px-3 py-2.5">
                <p className="text-xs text-muted">{c.name}</p>
                <p className="num mt-0.5 text-base font-semibold">
                  {c.value == null ? "—" : typeof c.value === "number"
                    ? (c.name.startsWith("Moves") ? `ρ = ${fixed(c.value)}` : pct(c.value))
                    : `${fixed(c.value.mentioning)}★ vs ${fixed(c.value.not_mentioning)}★`}
                  {c.fraction && <span className="ml-1.5 text-xs font-normal text-muted">{c.fraction[0]}/{c.fraction[1]}</span>}
                </p>
                <p className="text-xs text-muted">{c.detail}{c.p_value != null && ` · ${pval(c.p_value)}`}</p>
              </div>
            ))}
          </div>
          {res.timing && (
            <div>
              <p className="mb-1 text-xs text-muted">Weekly share: this problem (line) vs the alternative (dashed)</p>
              <ShareChart weeks={res.timing.weeks_index} share={res.timing.series.issue} secondary={res.timing.series.alternative} secondaryLabel="alternative" sameAxis percent height={160} />
            </div>
          )}
          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-medium text-ink-2">Reviews that mention the alternative</p>
              <ReviewList items={res.evidence_for_alternative} empty="None of this problem's reviews mention it." />
            </div>
            <div>
              <p className="mb-2 text-xs font-medium text-ink-2">Reviews that don&apos;t</p>
              <ReviewList items={res.evidence_for_original} />
            </div>
          </div>
          <Note>{res.limitations.join(" ")}</Note>
        </div>
      )}
    </div>
  );
}
