"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ReferenceLine } from "recharts";
import { Spark } from "@/components/charts/spark";
import { Loadable } from "@/components/project/guard";
import { Badge, TierBadge } from "@/components/ui/badge";
import { Panel, Stat, Table, Td, Th } from "@/components/ui/page";
import { Note } from "@/components/ui/states";
import { Tip } from "@/components/ui/tooltip";
import { useApi } from "@/lib/api";
import { date, fixed, pct, ratio } from "@/lib/format";
import type { Forecast } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function ForecastPage() {
  const { key } = useParams<{ key: string }>();
  const r = useApi<Forecast>(`/api/projects/${key}/forecast`);
  return <Loadable data={r.data} error={r.error} retry={() => r.mutate()}>{(f) => <Body f={f} app={key} />}</Loadable>;
}

function Body({ f, app }: { f: Forecast; app: string }) {
  const tr = f.track_record;
  const m = tr?.metrics;
  const maxHi = Math.max(...f.rows.map((r) => r.hi), 0.001);
  return (
    <div className="space-y-5 px-6 py-5">
      <Panel title="Track record on this app" actions={tr && <span className="text-xs text-muted">walk-forward backtest · {tr.folds.length} past {tr.folds.length === 1 ? "window" : "windows"} · {tr.split} set</span>}>
        {!tr || !m ? (
          <Note>No backtest includes this project yet. Run the backtest from the Lab to measure how well forecasts did here before trusting them.</Note>
        ) : (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
            <div className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-3">
              <Stat label="Mean absolute error" value={fixed(m.mae, 4)} sub={<span className={m.mae <= m.mae_naive ? "text-good" : "text-bad"}>naive baseline {fixed(m.mae_naive, 4)}</span>} />
              <Stat label="RMSE" value={fixed(m.rmse, 4)} sub={<span className={m.rmse <= m.rmse_naive ? "text-good" : "text-bad"}>naive baseline {fixed(m.rmse_naive, 4)}</span>} />
              <Stat label="Direction right" value={pct(m.directional_accuracy, 0)} sub="when a problem's share really moved" />
              <Stat label="80% intervals covered" value={pct(m.interval_coverage, 0)} sub="should be close to 80%" />
              <Stat label="Emerging-problem alerts" value={m.emerging.precision == null ? "—" : `${pct(m.emerging.precision, 0)} precise`} sub={`recall ${pct(m.emerging.recall, 0)} · F1 ${fixed(m.emerging.f1)} · ${m.emerging.rising} problems really rose`} />
              <Stat label="Forecasts scored" value={m.n} sub={tr.per_app ? `PUS ${tr.per_app.pus.toFixed(1)} on this app` : undefined} />
            </div>
            <div>
              <p className="mb-1 text-xs text-muted">Predicted vs actual share, past windows</p>
              <ResponsiveContainer width="100%" height={200}>
                <ScatterChart margin={{ top: 6, right: 8, bottom: 0, left: -12 }}>
                  <CartesianGrid stroke="var(--color-line)" />
                  <XAxis type="number" dataKey="pred" name="predicted" tickFormatter={(x) => pct(x, 0)} tick={{ fontSize: 10, fill: "var(--color-faint)" }} />
                  <YAxis type="number" dataKey="y" name="actual" tickFormatter={(x) => pct(x, 0)} tick={{ fontSize: 10, fill: "var(--color-faint)" }} />
                  <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="var(--color-line-strong)" ifOverflow="hidden" />
                  <Tooltip formatter={(v) => pct(Number(v))} contentStyle={{ fontSize: 12 }} />
                  <Scatter data={tr.points} fill="var(--color-accent)" fillOpacity={0.55} isAnimationActive={false} />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </Panel>

      <Panel title={`Next ${f.horizon_weeks} weeks`} actions={<span className="text-xs text-muted">model: {f.model} · recipe {f.recipe_hash.slice(0, 7)}</span>} bodyClassName="p-0">
        <Table>
          <thead>
            <tr>
              <Th>Problem</Th>
              <Th>Last 16 weeks</Th>
              <Th align="right">Last 8 weeks</Th>
              <Th className="w-64">Forecast with {Math.round(f.interval * 100)}% interval</Th>
              <Th align="right">Change</Th>
              <Th>Signal</Th>
            </tr>
          </thead>
          <tbody>
            {f.rows.map((r) => (
              <tr key={r.issue_id} className="hover:bg-canvas">
                <Td className="max-w-[22rem]">
                  <Link href={`/p/${app}/issues/${r.issue_id}`} className="flex items-center gap-2 hover:text-accent">
                    {r.tier && <TierBadge tier={r.tier} />}<span className="line-clamp-1">{r.title}</span>
                  </Link>
                </Td>
                <Td><Spark values={r.history} width={96} /></Td>
                <Td align="right">{pct(r.last8)}</Td>
                <Td>
                  <Tip content={`Forecast ${pct(r.pred)} · interval ${pct(r.lo)}–${pct(r.hi)} · last 8 weeks ${pct(r.last8)}`}>
                    <span className="relative block h-3 w-56">
                      <span className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-accent/20" style={{ left: `${(100 * r.lo) / maxHi}%`, width: `${(100 * (r.hi - r.lo)) / maxHi}%` }} />
                      <span className="absolute top-0 h-3 w-px bg-ink-2" style={{ left: `${(100 * r.last8) / maxHi}%` }} />
                      <span className="absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent" style={{ left: `${(100 * r.pred) / maxHi}%` }} />
                    </span>
                  </Tip>
                </Td>
                <Td align="right"><span className={cn(r.flag === "rising" && "font-medium text-bad", r.flag === "falling" && "font-medium text-good")}>{ratio(r.change)}</span></Td>
                <Td>
                  <span className="flex gap-1">
                    {r.flag === "rising" && <Badge tone="bad">likely to rise</Badge>}
                    {r.flag === "falling" && <Badge tone="good">likely to fall</Badge>}
                    {r.alert && <Badge tone="bad">alert</Badge>}
                  </span>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
        <p className="border-t border-line px-4 py-2 text-2xs text-muted">Dot = forecast, band = interval, tick = last 8 weeks. “Likely to rise” requires the whole interval to sit above the recent level. {f.notes.join(" ")}</p>
      </Panel>

      {tr && (
        <Panel title="Past windows" bodyClassName="p-0">
          <Table>
            <thead><tr><Th>Window</Th><Th align="right">Problems</Th><Th align="right">Error, model</Th><Th align="right">Error, naive</Th><Th align="right">Interval hits</Th><Th align="right">Really rose</Th><Th align="right">Alerts</Th></tr></thead>
            <tbody>
              {tr.folds.map((fo) => (
                <tr key={fo.fold}>
                  <Td>{date(fo.cutoff)} → {date(fo.end)}</Td>
                  <Td align="right">{fo.issues_scored}</Td>
                  <Td align="right"><span className={fo.tae_model <= fo.tae_naive ? "text-good" : "text-bad"}>{fixed(fo.tae_model, 3)}</span></Td>
                  <Td align="right">{fixed(fo.tae_naive, 3)}</Td>
                  <Td align="right">{fo.interval_hits}/{fo.interval_n}</Td>
                  <Td align="right">{fo.rising}</Td>
                  <Td align="right">{fo.alerts}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Panel>
      )}
    </div>
  );
}
