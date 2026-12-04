"use client";

import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { pct, shortWeek } from "@/lib/format";

const AXIS = { fontSize: 11, fill: "var(--color-faint)" };

export interface Marker { at: string; label: string; tone?: "change" | "release" }

/** Weekly share with an optional 95% band, change points and release markers. */
export function ShareChart({ weeks, share, lo, hi, markers = [], height = 220, secondary, secondaryLabel, percent = true, sameAxis = false }: {
  weeks: string[]; share: (number | null)[]; lo?: number[]; hi?: number[]; markers?: Marker[]; height?: number;
  secondary?: (number | null)[]; secondaryLabel?: string; percent?: boolean; sameAxis?: boolean;
}) {
  const data = weeks.map((w, i) => ({
    w, v: share[i], band: lo && hi ? [lo[i], hi[i]] : undefined, s: secondary ? secondary[i] : undefined,
  }));
  const fmt = (x: number) => (percent ? pct(x, 0) : x.toFixed(2));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 8, right: secondary ? 8 : 12, bottom: 0, left: -8 }}>
        <CartesianGrid stroke="var(--color-line)" vertical={false} />
        <XAxis dataKey="w" tickFormatter={shortWeek} tick={AXIS} tickLine={false} axisLine={{ stroke: "var(--color-line)" }} minTickGap={28} />
        <YAxis yAxisId="l" tickFormatter={fmt} tick={AXIS} tickLine={false} axisLine={false} width={44} domain={[0, "auto"]} />
        {secondary && !sameAxis && <YAxis yAxisId="r" orientation="right" tick={AXIS} tickLine={false} axisLine={false} width={32} domain={[1, 5]} />}
        <Tooltip
          contentStyle={{ fontSize: 12, borderRadius: 6, border: "1px solid var(--color-line)", boxShadow: "var(--shadow-pop)" }}
          labelFormatter={(w) => `Week of ${shortWeek(String(w))}`}
          formatter={(value, name) => {
            if (name === "band" && Array.isArray(value)) return [`${pct(Number(value[0]))} – ${pct(Number(value[1]))}`, "95% CI"];
            if (name === "s") return sameAxis ? [pct(Number(value)), secondaryLabel || "comparison"] : [Number(value).toFixed(2) + "★", secondaryLabel || "rating"];
            return [percent ? pct(Number(value)) : Number(value).toFixed(3), "share"];
          }}
        />
        {lo && hi && <Area yAxisId="l" dataKey="band" stroke="none" fill="var(--color-accent)" fillOpacity={0.1} isAnimationActive={false} />}
        <Line yAxisId="l" dataKey="v" stroke="var(--color-accent)" strokeWidth={1.75} dot={false} isAnimationActive={false} connectNulls />
        {secondary && <Line yAxisId={sameAxis ? "l" : "r"} dataKey="s" stroke="var(--color-ink-2)" strokeWidth={1.25} strokeDasharray="3 3" dot={false} isAnimationActive={false} connectNulls />}
        {markers.map((m, i) => (
          <ReferenceLine
            key={i}
            yAxisId="l"
            x={nearestWeek(weeks, m.at)}
            stroke={m.tone === "release" ? "var(--color-line-strong)" : "var(--color-p0)"}
            strokeDasharray={m.tone === "release" ? "2 3" : undefined}
            label={{ value: m.label, position: "insideTopLeft", fontSize: 10, fill: m.tone === "release" ? "var(--color-faint)" : "var(--color-p0)" }}
          />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

function nearestWeek(weeks: string[], at: string) {
  const t = new Date(at).getTime();
  let best = weeks[0];
  let d = Infinity;
  for (const w of weeks) {
    const x = Math.abs(new Date(w).getTime() - t);
    if (x < d) {
      d = x;
      best = w;
    }
  }
  return best;
}

/** Wilson 95% interval (mirrors the backend) for drawing bands from weekly counts. */
export function wilson(k: number, n: number, z = 1.96): [number, number] {
  if (n <= 0) return [0, 0];
  const p = k / n;
  const den = 1 + (z * z) / n;
  const c = (p + (z * z) / (2 * n)) / den;
  const h = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / den;
  return [Math.max(0, c - h), Math.min(1, c + h)];
}
