"use client";

import { Lightbulb, TrendingUp } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { Select } from "@/components/ui/input";
import { Panel, Table, Td, Th } from "@/components/ui/page";
import { Note } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { date, num, pct } from "@/lib/format";
import { diverge, divergeInk, heat, heatInk } from "@/lib/heat";
import { cn } from "@/lib/utils";

interface Ex { review_id: string; text: string; rating: number | null; date: string }
interface Cell { a: number; b: number; ka: number; kb: number; q: number }
interface Step { step: string; complaints: Cell; praise: Cell; verdict: string; label: string; score: number; their_praise?: Ex[]; your_complaints?: Ex[] }
interface Gap {
  a: { name: string; reviews: number; complaints: number; praise: number; mean_rating: number };
  b: { name: string; reviews: number; complaints: number; praise: number; mean_rating: number };
  window: { start: string; end: string }; steps: Step[]; notes: string[];
  problems: { a: { issue_id: number; title: string; share: number }; b: { issue_id: number; title: string; share: number }; ratio: number; q: number }[];
}
interface Theme { theme: number; name: string; count: number; share_of_requests: number; mean_rating: number | null; recent_share: number; earlier_share: number; rising: boolean; examples: Ex[] }
interface Requests { requests: number; reviews: number; share: number; weeks: number; themes: Theme[]; notes: string[] }

export default function StrategyPage() {
  const { key } = useParams<{ key: string }>();
  const comp = useApi<{ app_key: string; name: string; shared_problems: number; same_category: boolean; comparable?: boolean }[]>(`/api/projects/${key}/strategy/competitors`);
  const others = comp.data || [];
  const [other, setOther] = React.useState<string>("");
  React.useEffect(() => { if (!other && others.length) setOther(others[0].app_key); }, [other, others]);
  const gap = useApi<Gap>(other ? `/api/projects/${key}/strategy/gap` : null, { other }, { shouldRetryOnError: false });
  const req = useApi<Requests>(`/api/projects/${key}/strategy/requests`);
  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="Competitor gap: where they win, where you win" actions={
        <div className="w-80">
          <Select value={other} onChange={(e) => setOther(e.target.value)}>
            {others.length === 0 && <option value="">Add a competitor project first</option>}
            {others.map((p) => <option key={p.app_key} value={p.app_key}>Compare with {p.name}{p.comparable === false ? " (dates don't overlap)" : p.shared_problems ? ` (${p.shared_problems} shared problems)` : ""}</option>)}
          </Select>
        </div>
      }>
        {!other ? <Note>Create a project for a competitor (for example Swiggy for Zomato) to compare complaints and praise step by step.</Note> : (
          <Loadable data={gap.data} error={gap.error} retry={() => gap.mutate()} rows={5}>{(g) => <GapView g={g} app={key} />}</Loadable>
        )}
      </Panel>
      <Panel title="What users ask for" actions={<span className="text-xs text-muted">feature requests, kept apart from bug reports</span>}>
        <Loadable data={req.data} error={req.error} retry={() => req.mutate()} rows={4}>{(r) => <RequestsView r={r} />}</Loadable>
      </Panel>
    </div>
  );
}

function GapView({ g, app }: { g: Gap; app: string }) {
  const [open, setOpen] = React.useState<string | null>(g.steps.find((s) => s.their_praise)?.step || null);
  const top = g.steps.filter((s) => s.verdict === "their_strength" || s.verdict === "they_lead");
  const mine = g.steps.filter((s) => s.verdict === "your_strength" || s.verdict === "you_lead");
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-2">
        {g.a.name} ({g.a.mean_rating.toFixed(2)}★, {num(g.a.reviews)} reviews) vs {g.b.name} ({g.b.mean_rating.toFixed(2)}★, {num(g.b.reviews)} reviews), same weeks: {date(g.window.start, false)} – {date(g.window.end, false)}.
        {top.length > 0 && <> <span className="font-medium">{g.b.name} is ahead on {top.map((s) => s.step.toLowerCase()).join(", ")}.</span></>}
        {mine.length > 0 && <> {g.a.name} is ahead on {mine.map((s) => s.step.toLowerCase()).join(", ")}.</>}
      </p>
      <Table>
        <thead>
          <tr>
            <Th>Journey step</Th>
            <Th align="right">Your complaints</Th><Th align="right">Their complaints</Th>
            <Th align="right">Your praise</Th><Th align="right">Their praise</Th>
            <Th>Verdict</Th>
          </tr>
        </thead>
        <tbody>
          {g.steps.map((s) => {
            const t = s.score / 1.2;
            const cBad = s.complaints.q < 0.05;
            const pBad = s.praise.q < 0.05;
            return (
              <React.Fragment key={s.step}>
                <tr className={cn(s.their_praise && "cursor-pointer hover:bg-canvas")} onClick={() => s.their_praise && setOpen(open === s.step ? null : s.step)}>
                  <Td className="font-medium">{s.step}</Td>
                  <Td align="right" className={cn(cBad && s.complaints.a > s.complaints.b && "font-semibold text-bad")}>{pct(s.complaints.a, 1)}</Td>
                  <Td align="right" className={cn(cBad && s.complaints.b > s.complaints.a && "font-semibold text-bad")}>{pct(s.complaints.b, 1)}</Td>
                  <Td align="right" className={cn(pBad && s.praise.a > s.praise.b && "font-semibold text-good")}>{pct(s.praise.a, 1)}</Td>
                  <Td align="right" className={cn(pBad && s.praise.b > s.praise.a && "font-semibold text-good")}>{pct(s.praise.b, 1)}</Td>
                  <Td>
                    <span className="whitespace-nowrap rounded px-2 py-0.5 text-xs font-medium" style={{ background: diverge(t), color: divergeInk(t) }}>{s.label}</span>
                  </Td>
                </tr>
                {open === s.step && s.their_praise && (
                  <tr>
                    <td colSpan={6} className="border-b border-line bg-canvas px-3 py-3">
                      <div className="grid gap-4 md:grid-cols-2">
                        <Quotes title={`What ${g.b.name} users praise`} items={s.their_praise} tone="good" />
                        <Quotes title={`What ${g.a.name} users complain about`} items={s.your_complaints || []} tone="bad" />
                      </div>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </Table>
      <div className="flex items-center gap-3 text-xs text-muted">
        <span>You lead</span>
        <span className="h-2.5 w-40 rounded-full" style={{ background: `linear-gradient(90deg, ${diverge(-1)}, ${diverge(0)}, ${diverge(1)})` }} />
        <span>They lead</span>
        <span className="ml-auto">Bold = significant difference (FDR q &lt; 0.05). Click a row where they lead to read the reviews.</span>
      </div>
      {g.problems.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold">Same problem, both apps</p>
          <Table>
            <thead><tr><Th>{g.a.name}</Th><Th align="right">Share</Th><Th>{g.b.name}</Th><Th align="right">Share</Th><Th align="right">You vs them</Th></tr></thead>
            <tbody>
              {g.problems.slice(0, 8).map((m) => {
                const t = Math.max(-1, Math.min(1, Math.log(m.ratio) / 1.4));
                return (
                  <tr key={m.a.issue_id}>
                    <Td><Link href={`/p/${app}/issues/${m.a.issue_id}`} className="hover:underline">{m.a.title}</Link></Td>
                    <Td align="right">{pct(m.a.share, 1)}</Td>
                    <Td className="text-muted">{m.b.title}</Td>
                    <Td align="right">{pct(m.b.share, 1)}</Td>
                    <Td align="right"><span className="num rounded px-1.5 py-0.5 text-xs font-medium" style={{ background: m.q < 0.05 ? diverge(t) : "transparent", color: m.q < 0.05 ? divergeInk(t) : undefined }}>{m.ratio.toFixed(2)}×{m.q >= 0.05 ? " (n.s.)" : ""}</span></Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        </div>
      )}
      <div className="space-y-1 text-xs text-muted">{g.notes.map((n) => <p key={n}>{n}</p>)}</div>
    </div>
  );
}

function Quotes({ title, items, tone }: { title: string; items: Ex[]; tone: "good" | "bad" }) {
  return (
    <div>
      <p className={cn("mb-1.5 text-xs font-semibold", tone === "good" ? "text-good" : "text-bad")}>{title}</p>
      <ul className="space-y-2">
        {items.map((e) => (
          <li key={e.review_id} className="rounded-md bg-surface p-2 text-xs leading-5">
            <span className="text-muted">{e.rating ? `${e.rating}★ · ` : ""}{date(e.date)}</span>
            <p className="text-ink-2">{e.text}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function RequestsView({ r }: { r: Requests }) {
  const [open, setOpen] = React.useState<number | null>(null);
  if (!r.themes.length) return <Note>{r.notes[0]}</Note>;
  const max = Math.max(...r.themes.map((t) => t.count), 1);
  return (
    <div className="space-y-3">
      <p className="text-sm text-ink-2">
        <Lightbulb className="mr-1 inline size-4 text-accent" />
        {num(r.requests)} of {num(r.reviews)} reviews in the last {r.weeks} weeks ({pct(r.share, 1)}) ask for something. Grouped into {r.themes.length} themes:
      </p>
      <ul className="divide-y divide-line rounded-md border border-line">
        {r.themes.map((t) => (
          <li key={t.theme}>
            <button type="button" onClick={() => setOpen(open === t.theme ? null : t.theme)} className="grid w-full grid-cols-[minmax(0,260px)_1fr_auto] items-center gap-3 px-3 py-2.5 text-left hover:bg-canvas">
              <span className="truncate text-sm font-medium" title={t.name}>{t.name}</span>
              <span className="h-2.5 overflow-hidden rounded-full bg-sunken">
                <span className="block h-full rounded-full" style={{ width: `${(t.count / max) * 100}%`, background: heat(0.3 + 0.6 * (t.count / max)) }} />
              </span>
              <span className="flex items-center gap-2 text-xs text-muted">
                <span className="num">{num(t.count)}</span>
                {t.rising && <span className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-medium" style={{ background: heat(0.7), color: heatInk(0.7) }}><TrendingUp className="size-3" /> rising</span>}
                {t.mean_rating != null && <span>{t.mean_rating.toFixed(1)}★</span>}
              </span>
            </button>
            {open === t.theme && (
              <ul className="space-y-2 bg-canvas px-3 pb-3 pt-1">
                {t.examples.map((e) => (
                  <li key={e.review_id} className="rounded-md bg-surface p-2 text-xs leading-5">
                    <span className="text-muted">{e.rating ? `${e.rating}★ · ` : ""}{date(e.date)}</span>
                    <p className="text-ink-2">{e.text}</p>
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">{r.notes[0]}</p>
    </div>
  );
}
