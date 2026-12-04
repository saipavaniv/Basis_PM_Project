"use client";

import { ArrowDown, ArrowLeft, Check, ClipboardCopy, Globe2, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { Fishbone, type Bone, type Factor } from "@/components/project/fishbone";
import { Loadable } from "@/components/project/guard";
import { Button } from "@/components/ui/button";
import { Panel, Table, Td, Th } from "@/components/ui/page";
import { Segmented } from "@/components/ui/segmented";
import { useApi } from "@/lib/api";
import { date, num, pct } from "@/lib/format";
import { heat, heatInk, HEAT_GRADIENT } from "@/lib/heat";
import { cn } from "@/lib/utils";

type Status = "confirmed" | "weak" | "stopped" | "not_reached" | "not_applicable" | "needs_data";
interface Example { review_id: string; text: string; rating: number | null; date: string; version?: string | null }
interface Why { level: number; question: string; answer: string; status: Status; confidence: number; evidence: Record<string, unknown>; examples: Example[] }
interface Other { app_key: string; name: string; title: string | null; similarity: number; pre: number; post: number; change: number; did: number; did_p: number; p_rise: number }
interface RootCause {
  title: string; complaints: number; windows: { pre_start: string; pivot: string; end: string; text: string };
  fishbone: { bones: Bone[]; top: Factor[]; tested: number };
  whys: Why[];
  world: { verdict: "us" | "world" | "mixed" | "unknown" | "no_rise"; confidence: number; text: string; us: { pre: number; post: number; change: number }; others: Other[] };
  ticket: { title: string; markdown: string; confidence: string };
  bottom_line?: BottomLineT;
  method: string[];
}
interface BottomLineT {
  headline: string; rising: boolean; confidence: "High" | "Medium" | "Low";
  points: { label: string; status: Status; text: string }[]; next: string[];
}
interface FixPlan { share_now: number; complaints_per_week: number; weeks_needed: number | null; target_share: number; note: string; curve: { weeks: number; detectable_drop: number | null }[] }

const STATUS: Record<Status, { label: string; cls: string }> = {
  confirmed: { label: "Supported by data", cls: "bg-good-soft text-good" },
  weak: { label: "Weak evidence", cls: "bg-warn-soft text-warn" },
  stopped: { label: "Evidence stops here", cls: "bg-bad-soft text-bad" },
  not_reached: { label: "Not reached", cls: "bg-neutral-soft text-muted" },
  not_applicable: { label: "Not applicable", cls: "bg-neutral-soft text-muted" },
  needs_data: { label: "Needs a competitor project", cls: "bg-neutral-soft text-muted" },
};

export default function RootCausePage() {
  const { key, id } = useParams<{ key: string; id: string }>();
  const r = useApi<RootCause>(`/api/projects/${key}/issues/${id}/root-cause`, undefined, { shouldRetryOnError: false });
  return (
    <div className="space-y-5 px-6 py-5">
      <Link href={`/p/${key}/issues/${id}`} className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink">
        <ArrowLeft className="size-3.5" /> Back to the problem
      </Link>
      <Loadable data={r.data} error={r.error} retry={() => r.mutate()} loadingLabel="Running the root-cause analysis (10–30 seconds the first time)…">
        {(d) => <Body d={d} app={key} issue={Number(id)} />}
      </Loadable>
    </div>
  );
}

function Body({ d, app, issue }: { d: RootCause; app: string; issue: number }) {
  const [sel, setSel] = React.useState<Factor | null>(d.fishbone.top[0] || null);
  return (
    <>
      <div>
        <p className="text-xs text-muted">Root-cause analysis</p>
        <h1 className="text-xl font-semibold tracking-tight">{d.title}</h1>
        <p className="mt-0.5 max-w-3xl text-sm text-muted">
          {num(d.complaints)} complaints. Every factor and every “why” below is a statistical result, not an AI guess. Reviews narrow down where the cause lives; engineers confirm it in their logs.
        </p>
      </div>

      {d.bottom_line && <BottomLine b={d.bottom_line} app={app} issue={issue} />}

      <DepthStrip whys={d.whys} />

      <Panel title="Fishbone: what this problem is tied to" actions={<span className="text-xs text-muted">{d.fishbone.tested} candidate factors tested</span>}>
        <Fishbone title={d.title} bones={d.fishbone.bones} selected={sel} onSelect={setSel} />
        {sel && <FactorDetail f={sel} />}
      </Panel>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Panel title="5 Whys, one statistical step at a time" actions={<span className="text-xs text-muted">{d.windows.text}</span>}>
          <Ladder whys={d.whys} world={d.world} />
        </Panel>
        <div className="space-y-5">
          <Ticket t={d.ticket} />
          <FixPlanner app={app} issue={issue} />
        </div>
      </div>

      <details className="rounded-lg border border-line bg-surface px-4 py-3 text-xs text-muted">
        <summary className="cursor-pointer font-medium text-ink">How each step is computed</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4">{d.method.map((m) => <li key={m}>{m}</li>)}</ul>
      </details>
    </>
  );
}

const DOT: Record<Status, string> = {
  confirmed: "bg-good", weak: "bg-warn", stopped: "bg-faint", not_reached: "bg-faint", not_applicable: "bg-faint", needs_data: "bg-faint",
};
const SURE: Record<Status, string> = {
  confirmed: "solid", weak: "a lead, not proof", stopped: "nothing stood out", not_reached: "not checked",
  not_applicable: "not applicable", needs_data: "needs more data",
};

/** The conclusion first, in plain words. Built only from the results further down the page. */
function BottomLine({ b, app, issue }: { b: BottomLineT; app: string; issue: number }) {
  const fix = useApi<FixPlan>(`/api/projects/${app}/issues/${issue}/fix-plan`, { drop: "0.2" });
  return (
    <section aria-labelledby="bottom-line" className="overflow-hidden rounded-lg border border-line bg-surface">
      <div className="h-1" style={{ background: HEAT_GRADIENT }} />
      <div className="grid gap-6 p-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <h2 id="bottom-line" className="text-xs font-medium text-muted">Bottom line</h2>
          <p className="mt-1 max-w-3xl text-lg font-semibold leading-snug tracking-tight text-ink">{b.headline}.</p>
          <dl className="mt-4 space-y-3">
            {b.points.map((p) => (
              <div key={p.label} className="grid gap-x-4 gap-y-0.5 sm:grid-cols-[150px_minmax(0,1fr)]">
                <dt className="flex items-start gap-2 text-sm font-medium leading-6 text-ink">
                  <span className={cn("mt-2 size-2 shrink-0 rounded-full", DOT[p.status])} aria-hidden />
                  {p.label}
                </dt>
                <dd className="text-sm leading-6 text-ink-2">
                  {p.text} <span className="whitespace-nowrap text-xs text-muted">({SURE[p.status]})</span>
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="space-y-4 rounded-md bg-canvas p-4">
          <div>
            <p className="text-xs text-muted">How sure</p>
            <p className="text-base font-semibold">{b.confidence} confidence</p>
            <p className="text-xs text-muted">Reviews show where to look. Logs confirm the cause.</p>
          </div>
          <div>
            <p className="text-xs text-muted">Do next</p>
            <ol className="mt-1 list-decimal space-y-1 pl-4 text-sm leading-5 text-ink-2">
              {b.next.map((n) => <li key={n}>{n}.</li>)}
            </ol>
          </div>
          {fix.data && (
            <div>
              <p className="text-xs text-muted">After the fix ships</p>
              <p className="text-sm leading-5 text-ink-2">
                {fix.data.weeks_needed
                  ? <>Wait about <b className="text-ink">{fix.data.weeks_needed} weeks</b> before judging: that&apos;s how long a 20% drop takes to show up in reviews.</>
                  : <>A 20% drop won&apos;t show up clearly in reviews; track it in product metrics instead.</>}
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

/** One glance: how deep the evidence goes before it runs out. */
function DepthStrip({ whys }: { whys: Why[] }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <div className="mb-2 flex items-center justify-between text-xs text-muted">
        <span className="font-medium text-ink">How deep the evidence goes</span>
        <span className="flex items-center gap-2">weak <span className="h-2 w-28 rounded-full" style={{ background: HEAT_GRADIENT }} /> strong</span>
      </div>
      <div className="grid grid-cols-5 gap-1.5">
        {whys.map((w) => (
          <a key={w.level} href={`#why-${w.level}`} className="group rounded-md px-3 py-2.5 transition-transform hover:-translate-y-0.5"
             style={{ background: heat(w.confidence), color: heatInk(w.confidence) }}>
            <p className="text-2xs font-medium uppercase opacity-80">Why {w.level}</p>
            <p className="truncate text-sm font-semibold">{w.question}</p>
            <p className="text-2xs opacity-90">{STATUS[w.status].label} · {Math.round(w.confidence * 100)}%</p>
          </a>
        ))}
      </div>
    </div>
  );
}

function FactorDetail({ f }: { f: Factor }) {
  return (
    <div className="mt-4 grid gap-3 rounded-md border border-line bg-canvas p-3 text-sm sm:grid-cols-4">
      <div className="sm:col-span-1">
        <p className="text-xs text-muted">{f.bone}</p>
        <p className="font-semibold">{f.label}</p>
        {f.detail && <p className="text-xs text-muted">{f.detail}</p>}
      </div>
      <div><p className="text-xs text-muted">In this problem</p><p className="num font-semibold">{pct(f.coverage, 1)}</p><p className="text-xs text-muted">{num(f.count)} reviews</p></div>
      <div><p className="text-xs text-muted">In other complaints</p><p className="num font-semibold">{pct(f.background, 1)}</p>{f.lift && <p className="text-xs text-muted">{f.lift.toFixed(2)}× more common here</p>}</div>
      <div><p className="text-xs text-muted">Evidence</p><p className="num font-semibold">{f.q != null ? `FDR q ${f.q < 0.0001 ? "< 0.0001" : "= " + f.q.toFixed(4)}` : f.z != null ? `log-odds z = ${f.z.toFixed(1)}` : "—"}</p><p className="text-xs text-muted">strength {Math.round(f.strength * 100)} / 100</p></div>
    </div>
  );
}

function Ladder({ whys, world }: { whys: Why[]; world: RootCause["world"] }) {
  return (
    <ol className="space-y-0">
      {whys.map((w, i) => (
        <li key={w.level} id={`why-${w.level}`}>
          <WhyCard w={w} world={w.level === 5 ? world : null} />
          {i < whys.length - 1 && (
            <div className="flex items-center gap-2 py-1 pl-[22px] text-2xs text-faint">
              <ArrowDown className="size-3.5" /> why?
            </div>
          )}
        </li>
      ))}
    </ol>
  );
}

function WhyCard({ w, world }: { w: Why; world: RootCause["world"] | null }) {
  const [open, setOpen] = React.useState(false);
  const off = w.status === "not_reached";
  return (
    <div className={cn("flex overflow-hidden rounded-lg border border-line", off && "opacity-55")}>
      <div className="w-1.5 shrink-0" style={{ background: heat(w.confidence) }} />
      <div className="flex-1 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="num flex size-7 items-center justify-center rounded-full text-xs font-bold" style={{ background: heat(w.confidence), color: heatInk(w.confidence) }}>{w.level}</span>
          <p className="font-semibold">{w.question}</p>
          <span className={cn("ml-auto rounded px-1.5 py-0.5 text-2xs font-medium", STATUS[w.status].cls)}>{STATUS[w.status].label}</span>
        </div>
        {off ? (
          <p className="mt-2 text-sm leading-6 text-muted">Not checked: the evidence ran out at an earlier step, so going further would be guessing.</p>
        ) : (
          <>
            <p className="mt-2 text-sm leading-6 text-ink-2">{w.answer}</p>
            <Evidence w={w} />
          </>
        )}
        {world && world.others.length > 0 && <WorldTable world={world} />}
        {!off && w.examples.length > 0 && (
          <button type="button" onClick={() => setOpen((o) => !o)} className="mt-2 text-xs font-medium text-accent hover:underline">
            {open ? "Hide" : "Show"} {w.examples.length} example review{w.examples.length > 1 ? "s" : ""}
          </button>
        )}
        {open && (
          <ul className="mt-2 space-y-2">
            {w.examples.map((e) => (
              <li key={e.review_id} className="rounded-md bg-canvas p-2 text-xs leading-5">
                <span className="text-muted">{e.rating ? `${e.rating}★ · ` : ""}{date(e.date)}{e.version ? ` · v${e.version.replace("ios-", "iOS ")}` : ""}</span>
                <p className="text-ink-2">{e.text}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** Small charts under a step: segments (why 2), sub-themes (why 3), phrases (why 4). */
function Evidence({ w }: { w: Why }) {
  const ev = w.evidence as Record<string, unknown>;
  type Bar = { label: string; value: number; note: string };
  let bars: Bar[] = [];
  if (Array.isArray(ev.segments)) {
    const segs = ev.segments as { kind: string; value: string; label?: string; excess: number; rate: number; k: number; n: number }[];
    const tot = segs.reduce((a, s) => a + Math.max(s.excess, 0), 0) || 1;
    bars = segs.slice(0, 4).map((s) => ({ label: `${s.kind === "release" ? "Release " : "Language: "}${s.label || s.value}`, value: s.excess / tot, note: `${pct(s.excess / tot, 0)} of the rise · ${pct(s.rate, 1)} of its complaints` }));
  } else if (Array.isArray(ev.subthemes)) {
    const subs = ev.subthemes as { name: string; share: number; pre: number; post: number }[];
    bars = subs.slice(0, 5).map((s) => ({ label: s.name, value: s.share, note: `${pct(s.pre, 0)} → ${pct(s.post, 0)}` }));
  } else if (Array.isArray(ev.phrases)) {
    const ph = ev.phrases as { term: string; count: number; lift?: number }[];
    const mx = Math.max(...ph.map((p) => p.count), 1);
    bars = ph.slice(0, 5).map((p) => ({ label: `“${p.term}”`, value: p.count / mx, note: `${p.count} reviews${p.lift ? ` · ${p.lift.toFixed(1)}×` : ""}` }));
  }
  if (!bars.length) return null;
  return (
    <div className="mt-3 space-y-1.5">
      {bars.map((b) => (
        <div key={b.label} className="grid grid-cols-[minmax(0,180px)_1fr_auto] items-center gap-2 text-xs">
          <span className="truncate text-ink-2" title={b.label}>{b.label}</span>
          <span className="h-2 overflow-hidden rounded-full bg-sunken">
            <span className="block h-full rounded-full" style={{ width: `${Math.max(3, Math.min(100, b.value * 100))}%`, background: heat(0.35 + 0.6 * Math.min(1, b.value)) }} />
          </span>
          <span className="num text-muted">{b.note}</span>
        </div>
      ))}
    </div>
  );
}

function WorldTable({ world }: { world: RootCause["world"] }) {
  const icon = world.verdict === "us" ? <ShieldAlert className="size-3.5 text-bad" /> : <Globe2 className="size-3.5 text-accent" />;
  return (
    <div className="mt-3 rounded-md border border-line">
      <p className="flex items-center gap-1.5 border-b border-line px-3 py-1.5 text-xs font-medium">{icon} Same problem in other apps, same weeks</p>
      <Table>
        <thead><tr><Th>App</Th><Th align="right">Before</Th><Th align="right">After</Th><Th align="right">Change</Th><Th align="right">Diff-in-diff p</Th></tr></thead>
        <tbody>
          <tr className="bg-accent-soft/40"><Td className="font-medium">This app</Td><Td align="right">{pct(world.us.pre, 1)}</Td><Td align="right">{pct(world.us.post, 1)}</Td><Td align="right">{signed(world.us.change)}</Td><Td align="right">—</Td></tr>
          {world.others.map((o) => (
            <tr key={o.app_key}>
              <Td><span className="font-medium">{o.name}</span><span className="block truncate text-2xs text-muted" title={o.title || ""}>{o.title}</span></Td>
              <Td align="right">{pct(o.pre, 1)}</Td><Td align="right">{pct(o.post, 1)}</Td><Td align="right">{signed(o.change)}</Td>
              <Td align="right">{o.did_p < 0.001 ? "<0.001" : o.did_p.toFixed(3)}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

const signed = (x: number) => `${x >= 0 ? "+" : "−"}${(Math.abs(x) * 100).toFixed(1)} pts`;

function Ticket({ t }: { t: RootCause["ticket"] }) {
  const [copied, setCopied] = React.useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(`${t.title}\n\n${t.markdown}`);
      setCopied(true);
      toast.success("Ticket copied. Paste it into Jira, Linear or GitHub.");
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Couldn't copy. Select the text and copy it manually.");
    }
  }
  return (
    <Panel title="Engineering ticket" actions={<Button size="sm" onClick={copy}>{copied ? <Check /> : <ClipboardCopy />} Copy</Button>}>
      <p className="text-sm font-semibold">{t.title}</p>
      <p className="mb-2 text-xs text-muted">Confidence: {t.confidence}</p>
      <div className="max-h-[460px] space-y-1 overflow-auto rounded-md bg-canvas p-3 text-xs leading-5 text-ink-2">
        {t.markdown.split("\n").map((line, i) => {
          if (!line.trim()) return <div key={i} className="h-1.5" />;
          const bullet = line.startsWith("- ");
          const parts = (bullet ? line.slice(2) : line).split(/\*\*(.+?)\*\*/g);
          const body = parts.map((p, j) => (j % 2 ? <strong key={j} className="text-ink">{p}</strong> : p));
          return bullet ? <p key={i} className="flex gap-1.5 pl-1"><span className="text-faint">•</span><span>{body}</span></p> : <p key={i}>{body}</p>;
        })}
      </div>
    </Panel>
  );
}

function FixPlanner({ app, issue }: { app: string; issue: number }) {
  const [drop, setDrop] = React.useState("0.2");
  const r = useApi<FixPlan>(`/api/projects/${app}/issues/${issue}/fix-plan`, { drop });
  const p = r.data;
  return (
    <Panel title="After the fix: how long until you can tell?">
      <div className="mb-3 flex items-center gap-2 text-xs text-muted">
        Drop to detect
        <Segmented value={drop} onChange={setDrop} options={[{ value: "0.1", label: "10%" }, { value: "0.2", label: "20%" }, { value: "0.3", label: "30%" }, { value: "0.5", label: "50%" }]} />
      </div>
      {!p ? <p className="text-xs text-muted">Calculating…</p> : (
        <>
          <p className="num text-2xl font-semibold">{p.weeks_needed ? `${p.weeks_needed} week${p.weeks_needed > 1 ? "s" : ""}` : "Not detectable"}</p>
          <p className="mt-1 text-xs leading-5 text-muted">{p.note}</p>
          <div className="mt-3 grid grid-cols-4 gap-1.5 text-center">
            {p.curve.slice(0, 8).map((c) => (
              <div key={c.weeks} className="rounded-md bg-canvas px-1 py-1.5">
                <p className="text-2xs text-muted">{c.weeks} wk</p>
                <p className="num text-xs font-semibold">{c.detectable_drop == null ? "—" : `−${Math.round(c.detectable_drop * 100)}%`}</p>
              </div>
            ))}
          </div>
          <p className="mt-2 text-2xs text-faint">Smallest drop you could reliably see after each number of weeks (80% power). Log it in Decisions to check later.</p>
        </>
      )}
    </Panel>
  );
}

