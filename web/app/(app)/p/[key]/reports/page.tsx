"use client";

import { ArrowDown, ArrowUp, Download, RefreshCw, Save } from "lucide-react";
import { useParams } from "next/navigation";
import * as React from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { Loadable } from "@/components/project/guard";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { Panel } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/states";
import { api, downloadBlob, useApi } from "@/lib/api";
import { ago, date, pct } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Block, BuiltReport } from "@/lib/types";
import { cn } from "@/lib/utils";

interface SectionState { key: string; title: string; on: boolean; note: string }

export default function ReportsPage() {
  const { key } = useParams<{ key: string }>();
  const meta = useApi<{ sections: { key: string; title: string }[]; default: string[] }>(`/api/projects/${key}/reports/sections`);
  return <Loadable data={meta.data} error={meta.error}>{(m) => <Builder app={key} meta={m} />}</Loadable>;
}

function Builder({ app, meta }: { app: string; meta: { sections: { key: string; title: string }[]; default: string[] } }) {
  const { can } = useSession();
  const initial = (): SectionState[] => {
    const on = meta.default;
    const ordered = [...on.map((k) => meta.sections.find((s) => s.key === k)!), ...meta.sections.filter((s) => !on.includes(s.key))];
    return ordered.map((s) => ({ key: s.key, title: s.title, on: on.includes(s.key), note: "" }));
  };
  const [title, setTitle] = React.useState("Product problems report");
  const [sections, setSections] = React.useState<SectionState[]>(initial);
  const [savedId, setSavedId] = React.useState<number | null>(null);
  const [preview, setPreview] = React.useState<BuiltReport | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState<"" | "preview" | "pdf" | "save">("");
  const saved = useApi<{ id: number; title: string; sections: { key: string; note?: string }[]; updated_at: string }[]>(`/api/projects/${app}/reports`);

  const body = () => ({ title, sections: sections.filter((s) => s.on).map((s) => ({ key: s.key, note: s.note || null })) });
  const move = (i: number, d: -1 | 1) => setSections((s) => {
    const n = [...s]; const j = i + d; if (j < 0 || j >= n.length) return s; [n[i], n[j]] = [n[j], n[i]]; return n;
  });
  const patch = (i: number, p: Partial<SectionState>) => setSections((s) => s.map((x, j) => (j === i ? { ...x, ...p } : x)));

  async function refresh() {
    setBusy("preview"); setError(null);
    try { setPreview(await api.post<BuiltReport>(`/api/projects/${app}/reports/preview`, body())); } catch (e) { setError(e); } finally { setBusy(""); }
  }
  async function pdf() {
    setBusy("pdf");
    try {
      const blob = await api.post<Blob>(`/api/projects/${app}/reports/pdf`, body());
      await downloadBlob(blob, `${title.replace(/[^\w-]+/g, "-").slice(0, 60) || "report"}.pdf`);
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); } finally { setBusy(""); }
  }
  async function save() {
    setBusy("save");
    try {
      const r = await api.post<{ id: number }>(`/api/projects/${app}/reports`, body(), savedId ? { rid: savedId } : undefined);
      setSavedId(r.id); saved.mutate(); toast.success("Report saved.");
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); } finally { setBusy(""); }
  }
  function load(r: { id: number; title: string; sections: { key: string; note?: string }[] }) {
    setSavedId(r.id); setTitle(r.title);
    const inR = r.sections.map((s) => s.key);
    setSections([
      ...r.sections.map((s) => ({ key: s.key, title: meta.sections.find((m) => m.key === s.key)?.title || s.key, on: true, note: s.note || "" })),
      ...meta.sections.filter((m) => !inR.includes(m.key)).map((m) => ({ key: m.key, title: m.title, on: false, note: "" })),
    ]);
    setPreview(null);
  }

  React.useEffect(() => { refresh(); /* first preview */ }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="grid gap-5 px-6 py-5 xl:grid-cols-[380px_minmax(0,1fr)]">
      <div className="space-y-5">
        <Panel title="Contents" actions={<span className="text-xs text-muted">{sections.filter((s) => s.on).length} sections</span>} bodyClassName="p-0">
          <div className="border-b border-line px-4 py-3"><Input value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Report title" /></div>
          <ul className="divide-y divide-line">
            {sections.map((s, i) => (
              <li key={s.key} className={cn("px-4 py-2.5", !s.on && "bg-canvas")}>
                <div className="flex items-center gap-2">
                  <input type="checkbox" checked={s.on} onChange={(e) => patch(i, { on: e.target.checked })} className="accent-[var(--color-accent)]" aria-label={`Include ${s.title}`} />
                  <span className={cn("flex-1 text-sm", !s.on && "text-muted")}>{s.title}</span>
                  <button onClick={() => move(i, -1)} disabled={i === 0} className="rounded p-1 text-faint hover:bg-sunken hover:text-ink disabled:opacity-30" aria-label="Move up"><ArrowUp className="size-3.5" /></button>
                  <button onClick={() => move(i, 1)} disabled={i === sections.length - 1} className="rounded p-1 text-faint hover:bg-sunken hover:text-ink disabled:opacity-30" aria-label="Move down"><ArrowDown className="size-3.5" /></button>
                </div>
                {s.on && (
                  <Textarea value={s.note} onChange={(e) => patch(i, { note: e.target.value })} placeholder="Add your own observation (optional)" className="mt-2 min-h-10 text-xs" />
                )}
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2 border-t border-line px-4 py-3">
            <Button onClick={refresh} loading={busy === "preview"}><RefreshCw /> Update preview</Button>
            <Button variant="primary" onClick={pdf} loading={busy === "pdf"}><Download /> Export PDF</Button>
            {can("editor") && <Button variant="ghost" onClick={save} loading={busy === "save"}><Save /> {savedId ? "Save changes" : "Save"}</Button>}
          </div>
        </Panel>
        {saved.data && saved.data.length > 0 && (
          <Panel title="Saved reports" bodyClassName="p-0">
            <ul className="divide-y divide-line">
              {saved.data.map((r) => (
                <li key={r.id}>
                  <button onClick={() => load(r)} className={cn("block w-full px-4 py-2 text-left hover:bg-canvas", savedId === r.id && "bg-accent-soft/50")}>
                    <p className="text-sm">{r.title}</p>
                    <p className="text-xs text-muted">{r.sections.length} sections · updated {ago(r.updated_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </div>

      <div className="min-w-0">
        {error ? <ErrorState error={error} /> : !preview ? <Panel><LoadingRows rows={10} /></Panel> : <Paper r={preview} />}
      </div>
    </div>
  );
}

/** Same blocks as the PDF, laid out as a page. */
function Paper({ r }: { r: BuiltReport }) {
  return (
    <article className="mx-auto max-w-[820px] rounded-lg border border-line bg-surface px-10 py-9 shadow-[0_1px_2px_rgb(16_24_40/0.04)]">
      <h1 className="text-2xl font-semibold tracking-tight">{r.title}</h1>
      <p className="mt-1 text-xs text-muted">Data up to {date(r.as_of)} · generated {date(r.generated_at)}</p>
      {r.sections.map((s) => (
        <section key={s.key} className="mt-8">
          <h2 className="border-b border-line pb-1.5 text-base font-semibold">{s.title}</h2>
          {s.note && <p className="mt-3 border-l-2 border-accent bg-accent-soft/40 px-3 py-2 text-sm">{s.note}</p>}
          <div className="mt-3 space-y-4">{s.blocks.map((b, i) => <BlockView key={i} b={b} />)}</div>
        </section>
      ))}
    </article>
  );
}

function BlockView({ b }: { b: Block }) {
  switch (b.type) {
    case "text":
      return <p className="text-sm leading-relaxed">{b.text}</p>;
    case "kv":
      return (
        <dl className="grid grid-cols-[minmax(0,14rem)_1fr] gap-x-4 gap-y-1.5 text-sm">
          {b.items.map(([k, v]) => <React.Fragment key={k}><dt className="text-muted">{k}</dt><dd className="num">{v}</dd></React.Fragment>)}
        </dl>
      );
    case "list":
      return (
        <div>
          {b.title && <p className="mb-1 text-sm font-medium">{b.title}</p>}
          <ul className="list-disc space-y-1 pl-5 text-sm">{b.items.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      );
    case "table":
      return (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr>{b.columns.map((c) => <th key={c} className="border-b-2 border-ink py-1.5 pr-3 text-left font-semibold">{c}</th>)}</tr></thead>
            <tbody>{b.rows.map((row, i) => <tr key={i}>{row.map((c, j) => <td key={j} className="num border-b border-line py-1.5 pr-3 align-top">{c}</td>)}</tr>)}</tbody>
          </table>
          {b.caption && <p className="mt-1 text-2xs text-muted">{b.caption}</p>}
        </div>
      );
    case "line": {
      const data = b.x.map((x, i) => ({ x, v: b.series[0]?.values[i] }));
      return (
        <div>
          {b.title && <p className="mb-1 text-xs text-muted">{b.title}</p>}
          <ResponsiveContainer width="100%" height={160}>
            <LineChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
              <CartesianGrid stroke="var(--color-line)" vertical={false} />
              <XAxis dataKey="x" tickFormatter={(x) => date(String(x), false)} tick={{ fontSize: 10, fill: "var(--color-faint)" }} minTickGap={30} />
              <YAxis tickFormatter={(v) => (b.percent ? pct(v, 0) : String(v))} tick={{ fontSize: 10, fill: "var(--color-faint)" }} width={40} />
              <Line dataKey="v" stroke="var(--color-accent)" dot={false} strokeWidth={1.6} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      );
    }
  }
}
