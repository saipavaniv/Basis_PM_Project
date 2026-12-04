"use client";

import { CornerDownLeft, MessageSquareText } from "lucide-react";
import Link from "next/link";
import * as React from "react";
import { TierBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Panel } from "@/components/ui/page";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";
import type { Tier } from "@/lib/types";

interface AskResult {
  question: string; answer: string; grounded: boolean | null; mode: "llm" | "evidence";
  issues: { issue_id: number; title: string; tier: Tier; share_recent: number; priority: number }[];
  examples: { review_id: string; text_clean: string | null; rating: number; created_at: string; issue_id: number | null }[];
}

const SUGGESTIONS = ["Why are people leaving 1-star reviews?", "What got worse after the latest release?", "What do people say about refunds?"];

/** Ask a question in plain words; the answer is built from this project's evidence and cites the problems it used. */
export function AskPanel({ app }: { app: string }) {
  const [q, setQ] = React.useState("");
  const [res, setRes] = React.useState<AskResult | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);
  async function ask(question: string) {
    if (question.trim().length < 3) return;
    setQ(question);
    setBusy(true);
    setError(null);
    try {
      setRes(await api.post<AskResult>(`/api/projects/${app}/ask`, { question }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel title="Ask about this project" actions={<span className="text-xs text-muted">Answers use only numbers from the evidence</span>}>
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex gap-2">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Why are delivery complaints rising?" className="flex-1" />
        <Button type="submit" variant="primary" loading={busy} disabled={q.trim().length < 3}><CornerDownLeft /> Ask</Button>
      </form>
      {!res && !busy && (
        <div className="mt-2 flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <button key={s} type="button" onClick={() => ask(s)} className="rounded-full border border-line px-2.5 py-1 text-xs text-ink-2 hover:border-accent hover:text-ink">{s}</button>
          ))}
        </div>
      )}
      {error ? <ErrorState error={error} className="mt-3" /> : null}
      {res && (
        <div className="mt-4 space-y-3">
          <div className="flex gap-2">
            <MessageSquareText className="mt-0.5 size-4 shrink-0 text-accent" />
            <div>
              <p className="text-sm leading-6">{res.answer}</p>
              <p className="mt-1 text-2xs text-muted">
                {res.mode === "llm" ? "Written by the AI assistant; every number was checked against the evidence." : "Assembled directly from the evidence (no AI, or the AI's draft used a number the evidence doesn't contain)."}
              </p>
            </div>
          </div>
          {res.issues.length > 0 && (
            <ul className="divide-y divide-line rounded-md border border-line">
              {res.issues.map((i) => (
                <li key={i.issue_id}>
                  <Link href={`/p/${app}/issues/${i.issue_id}`} className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-sunken">
                    <TierBadge tier={i.tier} />
                    <span className="min-w-0 flex-1 truncate">{i.title}</span>
                    <span className="num text-xs text-muted">{pct(i.share_recent, 1)} of recent complaints</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
