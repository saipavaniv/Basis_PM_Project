"use client";

import { Check, ChevronLeft, FlaskConical, Gavel, Pencil, ShieldQuestion, Undo2, X, GitFork } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { BarList } from "@/components/charts/bars";
import { ShareChart, wilson } from "@/components/charts/trend";
import { ChallengePanel } from "@/components/project/challenge";
import { DecisionForm } from "@/components/project/decision-form";
import { Loadable } from "@/components/project/guard";
import { Growth, PriorityBar } from "@/components/project/issue-table";
import { ReviewMeta, ReviewText, WhyGauge } from "@/components/project/review";
import { Badge, TierBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { Panel, Stat } from "@/components/ui/page";
import { Segmented } from "@/components/ui/segmented";
import { LoadingRows } from "@/components/ui/skeleton";
import { Note } from "@/components/ui/states";
import { Tip } from "@/components/ui/tooltip";
import { api, useApi } from "@/lib/api";
import { date, fixed, langName, num, pct, pval, ratio, ver } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Inspection, IssueCard, Page, ReviewCard } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function InspectorPage() {
  const { key, id } = useParams<{ key: string; id: string }>();
  const r = useApi<Inspection>(`/api/projects/${key}/issues/${id}`);
  const issues = useApi<IssueCard[]>(`/api/projects/${key}/issues`);
  const titles = React.useMemo(() => Object.fromEntries((issues.data || []).map((i) => [i.issue_id, i.title])), [issues.data]);
  return (
    <Loadable data={r.data} error={r.error} retry={() => r.mutate()} rows={10}>
      {(d) => <Inspector app={key} d={d} titles={titles} issues={issues.data || []} reload={() => { r.mutate(); issues.mutate(); }} />}
    </Loadable>
  );
}

function Inspector({ app, d, titles, issues, reload }: { app: string; d: Inspection; titles: Record<number, string>; issues: IssueCard[]; reload: () => void }) {
  const { can } = useSession();
  const [dialog, setDialog] = React.useState<null | "challenge" | "decision">(null);
  const weekly = d.weekly_complaints ?? [];
  const band = d.series.count.map((k, i) => wilson(k, weekly[i] ?? 0));
  const markers = d.change_points.map((c) => ({ at: c.week, label: `${c.direction === "up" ? "▲" : "▼"} ${ratio(c.ratio)}${c.releases_near.length ? ` · ${c.releases_near[0]}` : ""}` }));
  const prefill = encodeURIComponent(`${d.title} increased in the latest version`);

  return (
    <div className="px-6 py-5">
      <Link href={`/p/${app}/issues`} className="mb-3 inline-flex items-center gap-1 text-xs text-muted hover:text-ink">
        <ChevronLeft className="size-3.5" /> All problems
      </Link>
      <div className="flex flex-wrap items-start gap-3">
        <TierBadge tier={d.tier} className="mt-1.5" />
        <div className="min-w-0 flex-1">
          <IssueTitle app={app} d={d} onSaved={reload} />
          <p className="mt-0.5 text-xs text-muted">
            Rank {d.rank} of {issues.length || "…"} · keywords: {d.keywords.slice(0, 6).join(", ")}
            {d.category && d.category !== "other" && <> · area: {d.category}</>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href={`/p/${app}/issues/${d.issue_id}/root-cause`} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-accent bg-accent-soft px-3 text-sm font-medium text-accent-ink hover:bg-accent-soft/70">
            <GitFork className="size-3.5 rotate-90" /> Find the root cause
          </Link>
          <Button onClick={() => setDialog("challenge")}><ShieldQuestion /> Challenge this finding</Button>
          <Link href={`/p/${app}/hypotheses?text=${prefill}&issue=${d.issue_id}`} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line-strong bg-surface px-3 text-sm font-medium hover:bg-sunken">
            <FlaskConical className="size-3.5" /> Test a hypothesis
          </Link>
          {can("editor") && <Button variant="primary" onClick={() => setDialog("decision")}><Gavel /> Record a decision</Button>}
        </div>
      </div>

      {(d.symptom || d.problem || d.user_need) && (
        <div className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
          {d.symptom && <p><span className="text-xs text-muted">What users see</span><br />{d.symptom}</p>}
          {d.problem && <p><span className="text-xs text-muted">Likely problem</span><br />{d.problem}</p>}
          {d.user_need && <p><span className="text-xs text-muted">User need (hypothesis)</span><br />{d.user_need}</p>}
        </div>
      )}

      <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 rounded-lg border border-line bg-surface px-5 py-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Share of complaints, last 4 weeks" value={pct(d.share_recent)} sub={<><span className="num">{num(d.k_recent)} / {num(d.n_recent)}</span> · 95% CI {pct(d.share_recent_ci[0])}–{pct(d.share_recent_ci[1])}</>} />
        <Stat label="All reviews about it" value={num(d.denominators.issue_reviews)} sub={`of ${num(d.denominators.complaints)} complaints, ${num(d.denominators.reviews)} reviews`} />
        <div>
          <p className="text-xs text-muted">Growth per week</p>
          <p className="mt-0.5 text-lg font-semibold"><Growth g={d.trend.growth} p={d.trend.p} /></p>
          <p className="text-xs text-muted">last {d.trend.window_weeks} weeks · {pval(d.trend.p)}</p>
        </div>
        <Stat label="Rating cost" value={d.impact ? `${fixed(d.impact.drag, 3)}★` : "—"} sub={d.impact ? `95% CI ${fixed(d.impact.drag_ci[0], 3)}–${fixed(d.impact.drag_ci[1], 3)} · ${fixed(d.impact.issue_mean)}★ vs ${fixed(d.impact.rest_mean)}★` : "not enough recent reviews"} />
        <div>
          <p className="text-xs text-muted">Priority</p>
          <div className="mt-1.5"><PriorityBar p={d.priority} /></div>
          <p className="mt-1 text-xs text-muted">severity {fixed(d.severity)} · confidence {fixed(d.priority.confidence)}</p>
        </div>
        <div>
          <p className="text-xs text-muted">Assignment accuracy</p>
          {d.labels ? (
            <>
              <p className="num mt-0.5 text-lg font-semibold">{pct(d.labels.precision, 0)}</p>
              <p className="text-xs text-muted">{d.labels.correct} / {d.labels.inspected} audited correct · CI {pct(d.labels.ci[0], 0)}–{pct(d.labels.ci[1], 0)}</p>
            </>
          ) : (
            <>
              <p className="mt-0.5 text-lg font-semibold text-faint">Not audited</p>
              <p className="text-xs text-muted">Confirm or correct reviews below to measure it.</p>
            </>
          )}
        </div>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-5">
          <Panel title="Weekly share of complaints" actions={<span className="text-xs text-muted">band = 95% interval · markers = significant shifts</span>}>
            <ShareChart weeks={d.weeks} share={d.series.share} lo={band.map((b) => b[0])} hi={band.map((b) => b[1])} markers={markers} />
          </Panel>

          <Panel title="Evidence" bodyClassName="p-0">
            <ul className="divide-y divide-line">
              {d.claims.map((c, i) => (
                <li key={i} className="flex items-start justify-between gap-4 px-4 py-2.5">
                  <p className={cn("text-sm", c.type === "alert" && "font-medium text-bad")}>{c.text}</p>
                  <span className="shrink-0 text-2xs text-faint" title={c.test}>{c.strength}</span>
                </li>
              ))}
            </ul>
          </Panel>

          <ReviewsPanel app={app} d={d} titles={titles} issues={issues} onLabelled={reload} />

          {d.assignment.explained && (
            <div className="grid gap-5 lg:grid-cols-2">
              <Panel title="Borderline assignments" actions={<Tip content="Reviews almost as close to another problem. Check these first when auditing."><span className="text-xs text-muted">why?</span></Tip>}>
                <CompactReviews items={d.assignment.ambiguous} titles={titles} empty="No borderline reviews — every member is clearly closer to this problem." />
              </Panel>
              <Panel title="May belong here" actions={<span className="text-xs text-muted">unassigned complaints nearest this problem</span>}>
                <CompactReviews items={d.assignment.nearby_unassigned} titles={titles} empty="None." showSim />
              </Panel>
            </div>
          )}
        </div>

        <div className="space-y-5">
          <Panel title="Ratings">
            <BarList items={(["1", "2", "3"] as const).map((s) => ({ label: `${s}★`, count: d.distributions.rating[s] || 0 }))} />
          </Panel>
          <Panel title="Languages">
            <BarList items={d.distributions.language.slice(0, 6).map((l) => ({ label: langName(l.lang), count: l.count }))} />
          </Panel>
          <Panel title="App versions">
            <BarList
              tone="ink"
              items={d.distributions.version.slice(0, 8).map((v) => ({ label: ver(v.version), count: v.count, hint: `${pct(v.rate_in_version)} of that version's complaints` }))}
            />
            {d.distributions.version_missing > 0 && (
              <p className="mt-2 text-xs text-muted">{num(d.distributions.version_missing)} reviews didn&apos;t report a version.</p>
            )}
          </Panel>
          <Panel title="Release effects">
            {d.versions.regressions.length + d.versions.fixes.length === 0 ? (
              <p className="text-xs text-muted">No release changed this problem significantly (after false-discovery control).</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {d.versions.regressions.map((r) => (
                  <li key={`r${r.version}`}><Badge tone="bad">worse</Badge> <span className="font-medium">{ver(r.version)}</span>: {pct(r.rate)} of its reviews vs {pct(r.base_rate)} on {r.baseline.map(ver).join(", ")} ({ratio(r.lift)}, q {r.q_up < 0.001 ? "< 0.001" : `= ${r.q_up.toFixed(3)}`})</li>
                ))}
                {d.versions.fixes.map((r) => (
                  <li key={`f${r.version}`}><Badge tone="good">better</Badge> <span className="font-medium">{ver(r.version)}</span>: {pct(r.rate)} vs {pct(r.base_rate)} before ({ratio(r.lift)})</li>
                ))}
              </ul>
            )}
          </Panel>
          {d.sensitivity && (
            <Panel title="Rating sensitivity">
              <p className="text-sm">Each extra percentage point of complaints about this moves the weekly average rating by <span className="num font-medium">{fixed(d.sensitivity.stars_per_pp, 3)}★</span>.</p>
              <p className="mt-1 text-xs text-muted">95% CI {fixed(d.sensitivity.ci[0], 3)} to {fixed(d.sensitivity.ci[1], 3)} · OLS with robust errors over {d.sensitivity.weeks} weeks, controlling for time.</p>
            </Panel>
          )}
          <Panel title="Limitations">
            <ul className="list-disc space-y-1.5 pl-4 text-xs text-ink-2">{d.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
          </Panel>
        </div>
      </div>

      <Dialog open={dialog === "challenge"} onOpenChange={(o) => setDialog(o ? "challenge" : null)}>
        {dialog === "challenge" && (
          <DialogContent wide title="Challenge this finding" description="Tests an alternative explanation against the reviews: co-mentions, meaning, timing and ratings.">
            <ChallengePanel app={app} issueId={d.issue_id} title={d.title} />
          </DialogContent>
        )}
      </Dialog>
      <Dialog open={dialog === "decision"} onOpenChange={(o) => setDialog(o ? "decision" : null)}>
        {dialog === "decision" && (
          <DialogContent wide title="Record a decision" description={`About: ${d.title}`}>
            <DecisionForm app={app} issueId={d.issue_id} onSaved={() => setDialog(null)} />
          </DialogContent>
        )}
      </Dialog>
    </div>
  );
}

function IssueTitle({ app, d, onSaved }: { app: string; d: Inspection; onSaved: () => void }) {
  const { can } = useSession();
  const [editing, setEditing] = React.useState(false);
  const [name, setName] = React.useState(d.title);
  async function save() {
    try {
      await api.put(`/api/projects/${app}/issues/${d.issue_id}/name`, { name });
      setEditing(false);
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }
  if (editing) {
    return (
      <form onSubmit={(e) => { e.preventDefault(); save(); }} className="flex max-w-xl items-center gap-2">
        <Input value={name} onChange={(e) => setName(e.target.value)} autoFocus className="h-9 text-base" />
        <Button type="submit" size="sm" variant="primary">Save</Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
      </form>
    );
  }
  return (
    <div className="group flex items-center gap-2">
      <h1 className="text-xl font-semibold tracking-tight">{d.title}</h1>
      {can("editor") && (
        <button onClick={() => setEditing(true)} className="rounded p-1 text-faint opacity-0 hover:bg-sunken hover:text-ink group-hover:opacity-100 focus:opacity-100" aria-label="Rename problem">
          <Pencil className="size-3.5" />
        </button>
      )}
      {d.auto_title && <span className="text-xs text-faint">(auto: {d.auto_title})</span>}
    </div>
  );
}

function CompactReviews({ items, titles, empty, showSim }: { items: ReviewCard[]; titles: Record<number, string>; empty: string; showSim?: boolean }) {
  if (!items.length) return <p className="text-xs text-muted">{empty}</p>;
  return (
    <ul className="space-y-3">
      {items.slice(0, 6).map((r) => (
        <li key={r.review_id} className="space-y-1">
          <div className="flex items-center justify-between gap-2">
            <ReviewMeta r={r} />
            {showSim && r.similarity_to_issue != null ? (
              <span className="num shrink-0 text-2xs text-muted" title="Similarity to this problem / its threshold">{fixed(r.similarity_to_issue, 2)} / {fixed(r.threshold, 2)}</span>
            ) : <WhyGauge r={r} titles={titles} />}
          </div>
          <p className="line-clamp-2 text-sm">{r.original_text || r.text_clean}</p>
          {!showSim && r.why?.runner_up != null && <p className="text-2xs text-muted">Also close to: {titles[r.why.runner_up] || `#${r.why.runner_up}`}</p>}
        </li>
      ))}
    </ul>
  );
}

function ReviewsPanel({ app, d, titles, issues, onLabelled }: { app: string; d: Inspection; titles: Record<number, string>; issues: IssueCard[]; onLabelled: () => void }) {
  const { can } = useSession();
  const [sort, setSort] = React.useState<"typical" | "atypical" | "recent" | "helpful">("typical");
  const [rating, setRating] = React.useState("");
  const [lang, setLang] = React.useState("");
  const [q, setQ] = React.useState("");
  const [offset, setOffset] = React.useState(0);
  const [selected, setSelected] = React.useState<Set<string>>(new Set());
  const [target, setTarget] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const page = useApi<Page<ReviewCard> & { corrections: { moved_out: number; moved_in: number } }>(
    `/api/projects/${app}/issues/${d.issue_id}/reviews`, { sort, rating: rating || undefined, lang: lang || undefined, q: q || undefined, limit: 20, offset },
  );
  const custom = useApi<{ id: number; name: string; reviews: number }[]>(`/api/projects/${app}/custom-issues`);
  const toggle = (id: string) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  async function label(action: "confirm" | "move" | "reject", ids = [...selected]) {
    if (!ids.length) return;
    let body: Record<string, unknown> = { review_ids: ids, action };
    if (action === "move") {
      if (!target) return toast.error("Choose where to move the reviews.");
      if (target === "__new") {
        const name = window.prompt("Name for the new problem category");
        if (!name) return;
        const c = await api.post<{ id: number }>(`/api/projects/${app}/custom-issues`, { name });
        body = { ...body, target_custom_id: c.id };
        custom.mutate();
      } else if (target.startsWith("c:")) body = { ...body, target_custom_id: Number(target.slice(2)) };
      else body = { ...body, target_issue_id: Number(target) };
    }
    setBusy(true);
    try {
      const res = await api.post<{ saved: number }>(`/api/projects/${app}/issues/${d.issue_id}/labels`, body);
      toast.success(`${res.saved} review${res.saved === 1 ? "" : "s"} ${action === "confirm" ? "confirmed" : action === "move" ? "moved" : "marked as not this problem"}.`);
      setSelected(new Set());
      page.mutate();
      onLabelled();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function undo(id: string) {
    await api.del(`/api/projects/${app}/labels/${encodeURIComponent(id)}`);
    page.mutate();
    onLabelled();
  }

  const items = page.data?.items || [];
  return (
    <Panel
      title={page.data ? `Supporting reviews (${num(page.data.total)})` : "Supporting reviews"}
      actions={<Segmented value={sort} onChange={(v) => { setSort(v); setOffset(0); }} options={[{ value: "typical", label: "Most typical" }, { value: "atypical", label: "Least typical" }, { value: "recent", label: "Recent" }, { value: "helpful", label: "Most helpful" }]} />}
      bodyClassName="p-0"
    >
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2">
        <Input value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} placeholder="Search within these reviews" className="h-7 w-56 text-xs" />
        <Select value={rating} onChange={(e) => { setRating(e.target.value); setOffset(0); }} className="h-7 w-24 text-xs" aria-label="Rating">
          <option value="">All ratings</option>
          {[1, 2, 3].map((s) => <option key={s} value={s}>{s}★</option>)}
        </Select>
        <Select value={lang} onChange={(e) => { setLang(e.target.value); setOffset(0); }} className="h-7 w-32 text-xs" aria-label="Language">
          <option value="">All languages</option>
          {d.distributions.language.map((l) => <option key={l.lang} value={l.lang}>{langName(l.lang)}</option>)}
        </Select>
        {page.data && (page.data.corrections.moved_in + page.data.corrections.moved_out > 0) && (
          <span className="text-xs text-muted">Your corrections: {page.data.corrections.moved_out} moved out, {page.data.corrections.moved_in} moved in</span>
        )}
      </div>

      {can("editor") && selected.size > 0 && (
        <div className="sticky top-[104px] z-10 flex flex-wrap items-center gap-2 border-b border-line bg-accent-soft px-4 py-2 text-xs">
          <span className="font-medium text-accent-ink">{selected.size} selected</span>
          <Button size="sm" variant="secondary" onClick={() => label("confirm")} loading={busy}><Check /> Belongs here</Button>
          <Button size="sm" variant="secondary" onClick={() => label("reject")} loading={busy}><X /> Not this problem</Button>
          <span className="text-muted">or move to</span>
          <Select value={target} onChange={(e) => setTarget(e.target.value)} className="h-7 w-64 text-xs" aria-label="Move to">
            <option value="">Choose a problem…</option>
            <optgroup label="Problems found">
              {issues.filter((i) => i.issue_id !== d.issue_id).map((i) => <option key={i.issue_id} value={i.issue_id}>{i.tier} · {i.title}</option>)}
            </optgroup>
            <optgroup label="Your categories">
              {(custom.data || []).map((c) => <option key={c.id} value={`c:${c.id}`}>{c.name}</option>)}
              <option value="__new">+ New category…</option>
            </optgroup>
          </Select>
          <Button size="sm" variant="primary" onClick={() => label("move")} loading={busy} disabled={!target}>Move</Button>
          <button className="ml-auto text-muted hover:text-ink" onClick={() => setSelected(new Set())}>Clear</button>
        </div>
      )}

      {!page.data ? <LoadingRows rows={5} /> : items.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">No reviews match these filters.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((r) => (
            <li key={r.review_id} className={cn("flex gap-3 px-4 py-3", selected.has(r.review_id) && "bg-accent-soft/50")}>
              {can("editor") && (
                <input type="checkbox" className="mt-1 size-3.5 accent-[var(--color-accent)]" checked={selected.has(r.review_id)} onChange={() => toggle(r.review_id)} aria-label="Select review" />
              )}
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex items-center justify-between gap-3">
                  <ReviewMeta r={r} />
                  <span className="flex items-center gap-2">
                    {r.moved_in && <Badge tone="accent">moved here by you</Badge>}
                    {r.label && !r.moved_in && (
                      <span className="flex items-center gap-1">
                        <Badge tone={r.label.action === "confirm" ? "good" : "warn"}>{r.label.action === "confirm" ? "confirmed" : r.label.action === "move" ? "moved" : "rejected"}</Badge>
                        {can("editor") && <button onClick={() => undo(r.review_id)} className="text-faint hover:text-ink" title="Undo"><Undo2 className="size-3" /></button>}
                      </span>
                    )}
                    <WhyGauge r={r} titles={titles} />
                  </span>
                </div>
                <ReviewText r={r} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {page.data && page.data.total > 20 && (
        <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-muted">
          <span className="num">{offset + 1}–{Math.min(offset + 20, page.data.total)} of {num(page.data.total)}</span>
          <span className="flex gap-2">
            <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
            <Button size="sm" variant="ghost" disabled={offset + 20 >= page.data.total} onClick={() => setOffset(offset + 20)}>Next</Button>
          </span>
        </div>
      )}
      <p className="border-t border-line px-4 py-2 text-2xs text-muted">
        The dot shows how close each review is to this problem (vertical tick = joining threshold, grey dot = next-closest problem). Your labels change these lists and
        are measured as accuracy; the statistics above always use the automatic assignment so they stay reproducible.
      </p>
    </Panel>
  );
}
