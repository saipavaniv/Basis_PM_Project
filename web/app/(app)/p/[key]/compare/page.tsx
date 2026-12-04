"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { Loadable } from "@/components/project/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { Panel, Table, Td, Th } from "@/components/ui/page";
import { Segmented } from "@/components/ui/segmented";
import { ErrorState, Note } from "@/components/ui/states";
import { api, useApi } from "@/lib/api";
import { ver, date, fixed, langName, num, pct } from "@/lib/format";
import { useProjects } from "@/lib/hooks";
import type { CompareOptions, CompareResult, CompareRow, Coverage } from "@/lib/types";
import { cn } from "@/lib/utils";

type Mode = "versions" | "periods" | "languages" | "apps";
const STATUS: Record<string, { label: string; tone: "bad" | "good" | "warn" | "neutral" | "accent" }> = {
  higher_in_b: { label: "higher in B", tone: "bad" },
  emerging: { label: "new in B", tone: "bad" },
  lower_in_b: { label: "lower in B", tone: "good" },
  disappeared: { label: "gone in B", tone: "good" },
  similar: { label: "no clear difference", tone: "neutral" },
  only_a: { label: "only in A", tone: "accent" },
  only_b: { label: "only in B", tone: "warn" },
};

export default function ComparePage() {
  const { key } = useParams<{ key: string }>();
  const opts = useApi<CompareOptions>(`/api/projects/${key}/compare/options`);
  return <Loadable data={opts.data} error={opts.error}>{(o) => <Lab app={key} o={o} />}</Loadable>;
}

function Lab({ app, o }: { app: string; o: CompareOptions }) {
  const projects = useProjects();
  const [mode, setMode] = React.useState<Mode>("versions");
  const [initA, initB] = defaultPair(o.versions);
  const [a, setA] = React.useState(initA);
  const [b, setB] = React.useState(initB);
  const sameVersion = mode === "versions" && !!a && a === b;
  const end = o.range[1].slice(0, 10);
  const minus = (days: number) => new Date(new Date(end).getTime() - days * 864e5).toISOString().slice(0, 10);
  const [pa, setPa] = React.useState<[string, string]>([minus(56), minus(28)]);
  const [pb, setPb] = React.useState<[string, string]>([minus(28), end]);
  const [la, setLa] = React.useState(o.languages[0]?.lang || "en");
  const [lb, setLb] = React.useState(o.languages[1]?.lang || "hinglish");
  const [other, setOther] = React.useState("");
  const [weeks, setWeeks] = React.useState(12);
  const [scope, setScope] = React.useState<"complaints" | "all">("complaints");
  const [res, setRes] = React.useState<CompareResult | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const [show, setShow] = React.useState<"changed" | "all">("changed");
  const others = (projects.data || []).filter((p) => p.app_key !== app && p.status === "analysed");

  async function run() {
    setBusy(true); setError(null);
    try {
      const body = mode === "versions" ? { mode, a, b } : mode === "periods" ? { mode, a: pa, b: pb } : mode === "languages" ? { mode, a: la, b: lb } : { mode, a: app, b: other, weeks };
      setRes(await api.post<CompareResult>(`/api/projects/${app}/compare`, { ...body, scope }));
    } catch (e) { setError(e); } finally { setBusy(false); }
  }

  const rows = (res?.rows || []).filter((r) => show === "all" || r.status !== "similar");
  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="Compare two groups of reviews">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Compare">
            <Segmented value={mode} onChange={(m) => { setMode(m); setRes(null); }} options={[
              { value: "versions", label: "Versions" }, { value: "periods", label: "Time periods" }, { value: "languages", label: "Languages" }, { value: "apps", label: "Another app" },
            ]} />
          </Field>
          {mode === "versions" && (
            <>
              <Field label="A" className="w-60"><VersionSelect o={o} value={a} onChange={setA} /></Field>
              <Field label="B" className="w-60"><VersionSelect o={o} value={b} onChange={setB} /></Field>
            </>
          )}
          {mode === "periods" && (
            <>
              <Field label="A from / to"><span className="flex gap-1"><Input type="date" value={pa[0]} onChange={(e) => setPa([e.target.value, pa[1]])} className="w-36" /><Input type="date" value={pa[1]} onChange={(e) => setPa([pa[0], e.target.value])} className="w-36" /></span></Field>
              <Field label="B from / to"><span className="flex gap-1"><Input type="date" value={pb[0]} onChange={(e) => setPb([e.target.value, pb[1]])} className="w-36" /><Input type="date" value={pb[1]} onChange={(e) => setPb([pb[0], e.target.value])} className="w-36" /></span></Field>
            </>
          )}
          {mode === "languages" && (
            <>
              <Field label="A" className="w-40"><Select value={la} onChange={(e) => setLa(e.target.value)}>{o.languages.map((l) => <option key={l.lang} value={l.lang}>{l.name} ({num(l.reviews)})</option>)}</Select></Field>
              <Field label="B" className="w-40"><Select value={lb} onChange={(e) => setLb(e.target.value)}>{o.languages.map((l) => <option key={l.lang} value={l.lang}>{l.name} ({num(l.reviews)})</option>)}</Select></Field>
            </>
          )}
          {mode === "apps" && (
            <>
              <Field label="B" className="w-52">
                <Select value={other} onChange={(e) => setOther(e.target.value)}>
                  <option value="">Choose a project…</option>
                  {others.map((p) => <option key={p.app_key} value={p.app_key}>{p.name}</option>)}
                </Select>
              </Field>
              <Field label="Same window, last" className="w-32">
                <Select value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>{[4, 8, 12, 26].map((w) => <option key={w} value={w}>{w} weeks</option>)}</Select>
              </Field>
            </>
          )}
          <Field label="Reviews" className="w-44">
            <Select value={scope} onChange={(e) => setScope(e.target.value as "complaints" | "all")}>
              <option value="complaints">Complaints (1–3★)</option>
              <option value="all">All reviews</option>
            </Select>
          </Field>
          <Button variant="primary" onClick={run} loading={busy} disabled={(mode === "apps" && !other) || sameVersion || (mode === "versions" && o.versions.length < 2)}>Compare</Button>
          {sameVersion && <span className="text-xs text-warn">A and B are the same release. Pick two different versions.</span>}
          {mode === "versions" && o.versions.length < 2 && <span className="text-xs text-muted">Needs at least two releases with 30+ reviews each.</span>}
        </div>
      </Panel>

      {error ? <ErrorState error={error} /> : null}

      {res && (
        <>
          <div className="grid gap-5 md:grid-cols-2">
            <CoverageCard side="A" c={res.a} />
            <CoverageCard side="B" c={res.b} />
          </div>
          {res.notes.length > 0 && <Note>{res.notes.join(" ")}</Note>}
          <Panel
            title="Problem by problem"
            actions={
              <span className="flex items-center gap-3">
                <span className="hidden gap-1.5 text-xs text-muted md:flex">
                  {Object.entries(res.summary).map(([k, v]) => <Badge key={k} tone={STATUS[k]?.tone || "neutral"}>{v} {STATUS[k]?.label || k}</Badge>)}
                </span>
                <Segmented value={show} onChange={setShow} options={[{ value: "changed", label: "Differences" }, { value: "all", label: "All" }]} />
              </span>
            }
            bodyClassName="p-0"
          >
            {rows.length === 0 ? <p className="px-4 py-6 text-sm text-muted">No significant differences after false-discovery control.</p> : (
              <Table>
                <thead>
                  <tr>
                    <Th>Problem</Th>
                    <Th align="right">A</Th>
                    <Th align="right">B</Th>
                    <Th className="w-56">Difference (B − A)</Th>
                    <Th align="right">q</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody>{rows.map((r, i) => <Row key={i} r={r} app={app} other={res.mode === "apps" ? res.b.app ?? app : app} maxDiff={Math.max(...rows.map((x) => Math.abs(x.diff)), 0.001)} />)}</tbody>
              </Table>
            )}
            <p className="border-t border-line px-4 py-2 text-2xs text-muted">Rates are each problem&apos;s share of the group&apos;s {res.mode === "apps" ? "reviews in the shared window" : "reviews"}. q = two-sided Fisher exact p-value adjusted for testing every row (Benjamini–Hochberg).</p>
          </Panel>
        </>
      )}
    </div>
  );
}

type Ver = CompareOptions["versions"][number];
const storeOf = (v: Ver) => v.store || (v.version.startsWith("ios-") ? "apple" : "play");

/** B = newest release of the store with the most reviews, A = the release before it on the same store. */
function defaultPair(versions: Ver[]): [string, string] {
  if (versions.length === 0) return ["", ""];
  const totals: Record<string, number> = {};
  versions.forEach((v) => { totals[storeOf(v)] = (totals[storeOf(v)] || 0) + v.reviews; });
  const main = Object.entries(totals).sort((x, y) => y[1] - x[1])[0][0];
  const same = versions.filter((v) => storeOf(v) === main);           // newest first
  const b = same[0]?.version || versions[0].version;
  const a = same[1]?.version || versions.find((v) => v.version !== b)?.version || "";
  return [a, b];
}

function VersionSelect({ o, value, onChange }: { o: CompareOptions; value: string; onChange: (v: string) => void }) {
  const groups: [string, Ver[]][] = [["play", []], ["apple", []]];
  o.versions.forEach((v) => (storeOf(v) === "apple" ? groups[1][1] : groups[0][1]).push(v));
  const label = (v: Ver) => `${ver(v.version)} · ${date(v.released, false)} (${num(v.reviews)})`;
  const filled = groups.filter(([, vs]) => vs.length);
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)}>
      {filled.length > 1
        ? filled.map(([st, vs]) => (
            <optgroup key={st} label={st === "apple" ? "App Store (iOS)" : "Google Play (Android)"}>
              {vs.map((v) => <option key={v.version} value={v.version}>{label(v)}</option>)}
            </optgroup>
          ))
        : o.versions.map((v) => <option key={v.version} value={v.version}>{label(v)}</option>)}
    </Select>
  );
}

function CoverageCard({ side, c }: { side: string; c: Coverage }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-4 py-3">
      <p className="text-xs text-muted">Group {side}</p>
      <p className="truncate font-semibold">{c.label}</p>
      <dl className="mt-2 grid grid-cols-3 gap-2 text-xs">
        <div><dt className="text-muted">Reviews</dt><dd className="num text-sm font-medium">{num(c.reviews)}</dd></div>
        <div><dt className="text-muted">In a problem</dt><dd className="num text-sm font-medium">{num(c.in_issues)}</dd></div>
        <div><dt className="text-muted">Mean rating</dt><dd className="num text-sm font-medium">{fixed(c.mean_rating)}★</dd></div>
      </dl>
      <p className="mt-2 text-xs text-muted">
        {date(c.from)} – {date(c.to)} · no version: {pct(c.version_missing, 0)} · {Object.entries(c.languages).slice(0, 3).map(([k, v]) => `${langName(k)} ${num(v)}`).join(", ")}
      </p>
    </div>
  );
}

function Row({ r, app, other, maxDiff }: { r: CompareRow; app: string; other: string; maxDiff: number }) {
  const w = (Math.abs(r.diff) / maxDiff) * 50;
  const st = STATUS[r.status] || { label: r.status, tone: "neutral" as const };
  const title = r.a.title || r.b.title;
  return (
    <tr className="hover:bg-canvas">
      <Td className="max-w-[24rem]">
        {r.a.issue_id != null ? <Link className="line-clamp-1 hover:text-accent" href={`/p/${app}/issues/${r.a.issue_id}`}>{r.a.title}</Link>
          : <Link className="line-clamp-1 hover:text-accent" href={`/p/${other}/issues/${r.b.issue_id}`}>{title}</Link>}
        {r.a.title && r.b.title && r.a.title !== r.b.title && <span className="line-clamp-1 text-xs text-muted">matched with: {r.b.title}{r.match_similarity ? ` (similarity ${fixed(r.match_similarity)})` : ""}</span>}
      </Td>
      <Td align="right"><span>{pct(r.a.rate)}</span> <span className="text-xs text-faint">{r.a.count}</span></Td>
      <Td align="right"><span>{pct(r.b.rate)}</span> <span className="text-xs text-faint">{r.b.count}</span></Td>
      <Td>
        <span className="flex items-center gap-2">
          <span className="relative h-2 w-32 rounded-sm bg-sunken">
            <span className="absolute inset-y-0 left-1/2 w-px bg-line-strong" />
            <span className={cn("absolute inset-y-0", r.diff > 0 ? "left-1/2 bg-bad/70" : "right-1/2 bg-good/70")} style={{ width: `${w}%` }} />
          </span>
          <span className="num text-xs">{r.diff > 0 ? "+" : ""}{(r.diff * 100).toFixed(1)} pts</span>
        </span>
      </Td>
      <Td align="right"><span className={cn("text-xs", r.q < 0.05 ? "font-medium" : "text-muted")}>{r.q < 0.001 ? "< 0.001" : r.q.toFixed(3)}</span></Td>
      <Td><Badge tone={st.tone}>{st.label}</Badge></Td>
    </tr>
  );
}
