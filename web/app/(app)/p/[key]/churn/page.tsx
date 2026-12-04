"use client";

import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { Input } from "@/components/ui/input";
import { Panel, Stat, Table, Td, Th } from "@/components/ui/page";
import { Segmented } from "@/components/ui/segmented";
import { Note } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { date, num, pct } from "@/lib/format";
import { heat, heatInk, HEAT_GRADIENT } from "@/lib/heat";
import { cn } from "@/lib/utils";

interface Example { review_id: string; text: string; rating: number | null; date: string }
interface Problem {
  issue_id: number; title: string; reviews: number; leave: number; rate: number; lift: number; drives: number;
  p: number; q: number; significant: boolean; strength: number; destinations: { name: string; count: number }[]; examples: Example[];
}
interface Destination { name: string; count: number; share_of_leavers: number; because: { title: string; count: number }[]; examples: Example[] }
interface Radar {
  enough: boolean; note?: string; weeks: number; start: string; end: string; reviews: number; leave: number; share: number; share_ci: [number, number];
  named_destination: number; change: { earlier: number | null; recent: number | null; p: number };
  trend: { week: string; share: number; k: number; n: number; ci: [number, number] }[];
  problems: Problem[]; destinations: Destination[]; flows: { from: number; to: string; count: number }[];
  flow_problems: { issue_id: number; title: string; leave: number; strength: number }[]; top_share: number;
  at_risk: { users_per_quarter: { low: number; mid: number; high: number }; revenue_per_quarter: { low: number; mid: number; high: number } | null; arpu: number | null; assumption: string };
  method: string[];
}

const COMPETITOR = "rgb(14,107,102)";
const SILENT = "rgb(176,183,195)";
const OTHER = "rgb(110,160,156)";

export default function ChurnPage() {
  const { key } = useParams<{ key: string }>();
  const [weeks, setWeeks] = React.useState("12");
  const [arpu, setArpu] = React.useState("");
  const [arpuQ, setArpuQ] = React.useState("");
  React.useEffect(() => {
    const t = setTimeout(() => setArpuQ(arpu), 500);
    return () => clearTimeout(t);
  }, [arpu]);
  const r = useApi<Radar>(`/api/projects/${key}/churn`, { weeks, arpu: arpuQ || undefined }, { keepPreviousData: true });
  return (
    <div className="space-y-5 px-6 py-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Churn radar</h2>
          <p className="max-w-2xl text-sm text-muted">Reviews where people say they are leaving: which problems push them out, and which apps they say they are going to.</p>
        </div>
        <div className="flex items-end gap-3">
          <label className="text-xs text-muted">
            <span className="mb-1 block">Revenue per user per quarter (₹, optional)</span>
            <Input className="w-40" inputMode="decimal" value={arpu} onChange={(e) => setArpu(e.target.value.replace(/[^\d.]/g, ""))} placeholder="e.g. 450" />
          </label>
          <Segmented value={weeks} onChange={setWeeks} options={[{ value: "8", label: "8 wk" }, { value: "12", label: "12 wk" }, { value: "26", label: "26 wk" }]} />
        </div>
      </div>
      <Loadable data={r.data} error={r.error} retry={() => r.mutate()} loadingLabel="Reading every review for leave intent…">
        {(d) => (d.enough ? <Body d={d} app={key} /> : <Note>{d.note}</Note>)}
      </Loadable>
    </div>
  );
}

function Body({ d, app }: { d: Radar; app: string }) {
  const up = d.change.recent != null && d.change.earlier != null && d.change.recent > d.change.earlier;
  const sig = d.change.p < 0.05;
  const risk = d.at_risk.users_per_quarter;
  const money = d.at_risk.revenue_per_quarter;
  const top = d.problems.filter((p) => p.significant);
  return (
    <>
      <section className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="h-1" style={{ background: HEAT_GRADIENT }} />
        <div className="p-5">
          <p className="text-xs font-medium text-muted">Bottom line</p>
          <p className="mt-1 max-w-4xl text-lg font-semibold leading-snug tracking-tight">
            {pct(d.share, 1)} of reviews in the last {d.weeks} weeks say the person is leaving
            {top.length > 0 && <>. <span className="text-ink">{top.slice(0, 2).map((p) => `“${p.title}”`).join(" and ")}</span> {top.length > 1 ? "drive" : "drives"} {pct(top.slice(0, 2).reduce((a, p) => a + p.drives, 0), 0)} of them</>}
            {d.destinations[0] && <>, and the app they name most is <span style={{ color: COMPETITOR }}>{d.destinations[0].name}</span></>}.
          </p>
          <div className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            <Stat label="Say they're leaving" value={num(d.leave)} sub={`${pct(d.share, 1)} of ${num(d.reviews)} reviews (95% CI ${pct(d.share_ci[0], 1)}–${pct(d.share_ci[1], 1)})`} />
            <Stat label="Trend, recent vs earlier half"
              value={<span className={cn("inline-flex items-center gap-1", sig && up ? "text-bad" : sig ? "text-good" : "")}>
                {sig ? (up ? <ArrowUpRight className="size-5" /> : <ArrowDownRight className="size-5" />) : <Minus className="size-5" />}
                {pct(d.change.earlier, 1)} → {pct(d.change.recent, 1)}
              </span>}
              sub={sig ? `a real ${up ? "rise" : "fall"} (Fisher p ${d.change.p < 0.001 ? "< 0.001" : "= " + d.change.p.toFixed(3)})` : "no significant change"} />
            <Stat label="Name where they're going" value={num(d.named_destination)} sub={`${pct(d.named_destination / d.leave, 0)} of leavers name another app`} />
            <Stat label={money ? "Revenue at risk per quarter" : "Users at risk per quarter"}
              value={money ? `₹${compact(money.mid)}` : `~${compact(risk.mid)}`}
              sub={money ? `range ₹${compact(money.low)}–₹${compact(money.high)} · rough` : `range ${compact(risk.low)}–${compact(risk.high)} · rough, assumes ${d.at_risk.assumption}`} />
          </div>
        </div>
      </section>

      <Panel title="Where leavers come from and where they go" actions={<span className="text-xs text-muted">band width = number of reviews · colour = how strongly the problem drives leaving</span>}>
        <Flow d={d} app={app} />
      </Panel>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel title="Problems that make people leave" bodyClassName="p-0">
          <ProblemTable rows={d.problems} app={app} />
        </Panel>
        <div className="space-y-5">
          <Panel title="Leave intent by week"><TrendChart t={d.trend} /></Panel>
          <Panel title="Where they say they're going" bodyClassName="p-0">
            {d.destinations.length === 0 ? <p className="p-4 text-sm text-muted">Nobody named another app.</p> : (
              <ul className="divide-y divide-line">
                {d.destinations.map((x) => (
                  <li key={x.name} className="px-4 py-3">
                    <div className="flex items-baseline justify-between gap-2">
                      <p className="font-medium" style={{ color: COMPETITOR }}>{x.name}</p>
                      <p className="num text-sm">{num(x.count)} <span className="text-xs text-muted">· {x.share_of_leavers < 0.01 ? "<1%" : pct(x.share_of_leavers, 0)} of leavers</span></p>
                    </div>
                    {x.because.length > 0 && <p className="mt-0.5 text-xs text-muted">mostly over {x.because.slice(0, 2).map((b) => `“${b.title}”`).join(", ")}</p>}
                    {x.examples[0] && <p className="mt-1.5 line-clamp-2 text-xs leading-5 text-ink-2">“{x.examples[0].text}”</p>}
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>

      <details className="rounded-lg border border-line bg-surface px-4 py-3 text-xs text-muted">
        <summary className="cursor-pointer font-medium text-ink">How this is computed</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4">{d.method.map((m) => <li key={m}>{m}</li>)}</ul>
      </details>
    </>
  );
}

function compact(x: number) {
  if (x >= 1e7) return (x / 1e7).toFixed(1) + " Cr";
  if (x >= 1e5) return (x / 1e5).toFixed(1) + " L";
  if (x >= 1e3) return (x / 1e3).toFixed(1) + "k";
  return Math.round(x).toString();
}

/** Problems on the left, the apps leavers name on the right; bands carry the gradient from cause to destination. */
function Flow({ d, app }: { d: Radar; app: string }) {
  const [mode, setMode] = React.useState<"all" | "named">("all");
  const [hover, setHover] = React.useState<string | null>(null);
  const flows = d.flows.filter((f) => mode === "all" || f.to !== "Doesn't say");
  const left = d.flow_problems.map((p) => ({ ...p, total: flows.filter((f) => f.from === p.issue_id).reduce((a, f) => a + f.count, 0) })).filter((p) => p.total > 0);
  const order = (n: string) => (n === "Doesn't say" ? 2 : n === "Other apps" ? 1 : 0);
  const rightNames = Array.from(new Set(flows.map((f) => f.to))).sort((a, b) => order(a) - order(b));
  const right = rightNames.map((n) => ({ name: n, total: flows.filter((f) => f.to === n).reduce((a, f) => a + f.count, 0) }));
  if (!left.length) return <p className="text-sm text-muted">Too few leavers name another app to draw this. Switch to “Everyone who's leaving”.</p>;
  const W = 1000, PAD = 12, GAP = 10;
  const total = left.reduce((a, p) => a + p.total, 0);
  const H = Math.max(260, Math.min(560, 60 + Math.max(left.length, right.length) * 56));
  const scale = (H - PAD * 2 - GAP * (Math.max(left.length, right.length) - 1)) / total;
  const X1 = 300, X2 = 700, NW = 14;
  let y = PAD;
  const L = left.map((p) => { const h = Math.max(3, p.total * scale); const n = { ...p, y, h }; y += h + GAP; return n; });
  const rTotalH = right.reduce((a, r) => a + Math.max(3, r.total * scale), 0) + GAP * (right.length - 1);
  y = (H - rTotalH) / 2;
  const R = right.map((r) => { const h = Math.max(3, r.total * scale); const n = { ...r, y, h }; y += h + GAP; return n; });
  // labels never overlap: each sits at its node's middle, pushed down if the one above is too close
  const spread = <T extends { y: number; h: number }>(nodes: T[]) => {
    let last = -Infinity;
    return nodes.map((n) => { const ly = Math.max(n.y + n.h / 2, last + 32); last = ly; return { ...n, ly }; });
  };
  const LL = spread(L), RR = spread(R);
  const outY = Object.fromEntries(L.map((n) => [n.issue_id, n.y]));
  const inY = Object.fromEntries(R.map((n) => [n.name, n.y]));
  const bands = flows
    .filter((f) => L.some((n) => n.issue_id === f.from))
    .sort((a, b) => rightNames.indexOf(a.to) - rightNames.indexOf(b.to))
    .map((f) => {
      const h = Math.max(1.5, f.count * scale);
      const y0 = outY[f.from]; outY[f.from] += h;
      const y1 = inY[f.to]; inY[f.to] += h;
      const src = L.find((n) => n.issue_id === f.from)!;
      return { ...f, h, y0, y1, strength: src.strength };
    });
  const mx = (X1 + NW + X2) / 2;
  return (
    <div>
      <Segmented className="mb-3" value={mode} onChange={setMode} options={[{ value: "all", label: "Everyone who's leaving" }, { value: "named", label: "Only those who name an app" }]} />
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Flow from problems to the apps leavers name">
        <defs>
          {bands.map((b, i) => (
            <linearGradient key={i} id={`g${i}`} x1="0" x2="1" y1="0" y2="0">
              <stop offset="0%" stopColor={heat(Math.max(0.25, b.strength))} />
              <stop offset="100%" stopColor={b.to === "Doesn't say" ? SILENT : b.to === "Other apps" ? OTHER : COMPETITOR} />
            </linearGradient>
          ))}
        </defs>
        {bands.map((b, i) => {
          const key = `${b.from}>${b.to}`;
          const dim = hover && !hover.split("|").some((h) => key.includes(h));
          return (
            <path key={key} fill={`url(#g${i})`} opacity={dim ? 0.12 : 0.62}
              d={`M${X1 + NW},${b.y0} C${mx},${b.y0} ${mx},${b.y1} ${X2},${b.y1} L${X2},${b.y1 + b.h} C${mx},${b.y1 + b.h} ${mx},${b.y0 + b.h} ${X1 + NW},${b.y0 + b.h} Z`}>
              <title>{`${b.count} reviews: “${L.find((n) => n.issue_id === b.from)?.title}” → ${b.to}`}</title>
            </path>
          );
        })}
        {LL.map((n) => (
          <g key={n.issue_id} onMouseEnter={() => setHover(`${n.issue_id}>`)} onMouseLeave={() => setHover(null)} className="cursor-pointer">
            <rect x={X1} y={n.y} width={NW} height={n.h} rx={2} fill={heat(Math.max(0.25, n.strength))} />
            {Math.abs(n.ly - (n.y + n.h / 2)) > 2 && <path d={`M${X1 - 6},${n.ly} L${X1},${n.y + n.h / 2}`} stroke="#c3c8d0" fill="none" />}
            <a href={`/p/${app}/issues/${n.issue_id}/root-cause`}>
              <text x={X1 - 10} y={n.ly - 6} textAnchor="end" dominantBaseline="middle" className="fill-ink text-[13px] font-medium">{trim(n.title, 34)}</text>
              <text x={X1 - 10} y={n.ly + 9} textAnchor="end" dominantBaseline="middle" className="fill-muted text-[11px]">{n.total} leaving</text>
            </a>
          </g>
        ))}
        {RR.map((n) => {
          const col = n.name === "Doesn't say" ? SILENT : n.name === "Other apps" ? OTHER : COMPETITOR;
          return (
            <g key={n.name} onMouseEnter={() => setHover(`>${n.name}`)} onMouseLeave={() => setHover(null)}>
              <rect x={X2} y={n.y} width={NW} height={n.h} rx={2} fill={col} />
              {Math.abs(n.ly - (n.y + n.h / 2)) > 2 && <path d={`M${X2 + NW},${n.y + n.h / 2} L${X2 + NW + 6},${n.ly}`} stroke="#c3c8d0" fill="none" />}
              <text x={X2 + NW + 10} y={n.ly - 6} dominantBaseline="middle" className="text-[13px] font-medium" fill={n.name === "Doesn't say" ? "#6b7280" : col}>{n.name === "Doesn't say" ? "Don't name an app" : n.name}</text>
              <text x={X2 + NW + 10} y={n.ly + 9} dominantBaseline="middle" className="fill-muted text-[11px]">{n.total} review{n.total === 1 ? "" : "s"}</text>
            </g>
          );
        })}
      </svg>
      <p className="mt-1 text-xs text-muted">The problems shown cover {pct(d.top_share, 0)} of everyone who says they&apos;re leaving. Hover a problem or an app to follow its flows; click a problem for its root cause.</p>
    </div>
  );
}

function trim(s: string, n: number) {
  return s.length > n ? s.slice(0, n - 1) + "…" : s;
}

function ProblemTable({ rows, app }: { rows: Problem[]; app: string }) {
  const [open, setOpen] = React.useState<number | null>(null);
  return (
    <Table>
      <thead>
        <tr><Th>Problem</Th><Th align="right">Leaving</Th><Th align="right">Of its reviews</Th><Th align="right">vs. others</Th><Th align="right">Share of all leavers</Th><Th>Going to</Th></tr>
      </thead>
      <tbody>
        {rows.map((p) => (
          <React.Fragment key={p.issue_id}>
            <tr className={cn("cursor-pointer hover:bg-canvas", !p.significant && "text-muted")} onClick={() => setOpen(open === p.issue_id ? null : p.issue_id)}>
              <Td>
                <div className="flex items-center gap-2">
                  <span className="size-2.5 shrink-0 rounded-sm" style={{ background: p.significant ? heat(Math.max(0.25, p.strength)) : "#e5e7eb" }} />
                  <span className={cn("font-medium", p.significant && "text-ink")}>{p.title}</span>
                </div>
              </Td>
              <Td align="right" className="num">{num(p.leave)}</Td>
              <Td align="right" className="num">{pct(p.rate, 1)}</Td>
              <Td align="right" className="num">
                <span className="rounded px-1.5 py-0.5 text-xs font-medium" style={p.significant ? { background: heat(Math.min(1, Math.log2(p.lift) / 3)), color: heatInk(Math.min(1, Math.log2(p.lift) / 3)) } : undefined}>{p.lift.toFixed(1)}×</span>
              </Td>
              <Td align="right" className="num">{pct(p.drives, 0)}</Td>
              <Td className="text-xs">{p.destinations.length ? p.destinations.slice(0, 2).map((x) => `${x.name} (${x.count})`).join(", ") : <span className="text-faint">not named</span>}</Td>
            </tr>
            {open === p.issue_id && (
              <tr>
                <td colSpan={6} className="bg-canvas px-4 py-3">
                  <p className="mb-2 text-xs text-muted">
                    {p.significant ? `Significant: FDR q ${p.q < 0.0001 ? "< 0.0001" : "= " + p.q.toFixed(4)}.` : "Not significant after correcting for testing every problem."}{" "}
                    <Link href={`/p/${app}/issues/${p.issue_id}/root-cause`} className="text-accent hover:underline">Find its root cause</Link>
                  </p>
                  <ul className="space-y-1.5">
                    {p.examples.map((e) => (
                      <li key={e.review_id} className="rounded-md bg-surface p-2 text-xs leading-5 text-ink-2">
                        <span className="text-muted">{e.rating ? `${e.rating}★ · ` : ""}{date(e.date)} · </span>{e.text}
                      </li>
                    ))}
                  </ul>
                </td>
              </tr>
            )}
          </React.Fragment>
        ))}
      </tbody>
    </Table>
  );
}

function TrendChart({ t }: { t: Radar["trend"] }) {
  if (t.length < 3) return <p className="text-sm text-muted">Not enough weeks yet.</p>;
  const W = 340, H = 120, P = 6;
  const max = Math.max(...t.map((x) => x.ci[1])) * 1.1 || 0.01;
  const x = (i: number) => P + (i / (t.length - 1)) * (W - 2 * P);
  const y = (v: number) => H - P - (v / max) * (H - 2 * P);
  const band = t.map((p, i) => `${x(i)},${y(p.ci[1])}`).join(" ") + " " + [...t].reverse().map((p, i) => `${x(t.length - 1 - i)},${y(p.ci[0])}`).join(" ");
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Weekly share of reviews with leave intent">
        <polygon points={band} fill={heat(0.3)} opacity={0.6} />
        <polyline points={t.map((p, i) => `${x(i)},${y(p.share)}`).join(" ")} fill="none" stroke={heat(0.85)} strokeWidth={2} />
        {t.map((p, i) => <circle key={p.week} cx={x(i)} cy={y(p.share)} r={2.5} fill={heat(0.85)}><title>{`${date(p.week)}: ${pct(p.share, 1)} (${p.k} of ${p.n})`}</title></circle>)}
      </svg>
      <div className="mt-1 flex justify-between text-2xs text-muted"><span>{date(t[0].week)}</span><span>shaded = 95% interval</span><span>{date(t[t.length - 1].week)}</span></div>
    </div>
  );
}
