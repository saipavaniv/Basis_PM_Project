"use client";

import * as React from "react";
import { heat, heatInk, HEAT_GRADIENT } from "@/lib/heat";
import { pct } from "@/lib/format";

export interface Factor {
  bone: string; label: string; detail: string; count: number; coverage: number; background: number;
  lift: number | null; p: number | null; q: number | null; strength: number; z?: number;
}
export interface Bone { name: string; factors: Factor[]; strength: number }

const W = 1040, H = 540, SPINE_Y = 270, HEAD_X = 826;
const BONE_X = [236, 446, 656];          // where bones meet the spine, left to right
const RISE = 196, LEAN = 150;            // bone height and how far it leans back
const CHIP_W = 150, CHIP_H = 36;

const short = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

function wrap(text: string, width: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    if ((cur + " " + w).trim().length > width) {
      if (cur) lines.push(cur);
      cur = w;
    } else cur = (cur + " " + w).trim();
  }
  if (cur) lines.push(cur);
  return lines.slice(0, 4);
}

/** Ishikawa diagram drawn from data: every chip is a factor that passed a significance test; colour = strength. */
export function Fishbone({ title, bones, selected, onSelect }: {
  title: string; bones: Bone[]; selected: Factor | null; onSelect: (f: Factor) => void;
}) {
  const placed = bones.slice(0, 6).map((b, i) => ({ b, top: i < 3, x: BONE_X[i % 3] }));
  const headLines = wrap(title, 22);
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Fishbone diagram for ${title}`} className="h-auto w-full">
        <defs>
          <marker id="fb-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0 0L10 5L0 10z" fill="var(--color-ink-2)" />
          </marker>
        </defs>
        {/* spine and head */}
        <line x1={24} y1={SPINE_Y} x2={HEAD_X - 6} y2={SPINE_Y} stroke="var(--color-ink-2)" strokeWidth={3} markerEnd="url(#fb-arrow)" />
        <g>
          <rect x={HEAD_X} y={SPINE_Y - 64} width={W - HEAD_X - 12} height={128} rx={12} fill={heat(0.85)} />
          <text x={HEAD_X + 16} y={SPINE_Y - 36} fontSize={11} fill="#ffffff" opacity={0.85}>THE PROBLEM</text>
          {headLines.map((l, i) => (
            <text key={i} x={HEAD_X + 16} y={SPINE_Y - 12 + i * 19} fontSize={15} fontWeight={600} fill="#ffffff">{l}</text>
          ))}
        </g>
        {placed.map(({ b, top, x }) => {
          const tipY = top ? SPINE_Y - RISE : SPINE_Y + RISE;
          const tipX = x - LEAN;
          const boneHeat = b.factors.length ? 0.25 + 0.75 * b.strength : 0;
          return (
            <g key={b.name}>
              <line x1={x} y1={SPINE_Y} x2={tipX} y2={tipY} stroke={b.factors.length ? heat(boneHeat) : "var(--color-line-strong)"}
                    strokeWidth={b.factors.length ? 2 + 6 * b.strength : 1.5} strokeLinecap="round" />
              <text x={tipX} y={top ? tipY - 14 : tipY + 24} textAnchor="middle" fontSize={13} fontWeight={600} fill="var(--color-ink)">{b.name}</text>
              {b.factors.length === 0 && (
                <text x={(x + tipX) / 2 + 14} y={(tipY + SPINE_Y) / 2} fontSize={11} fill="var(--color-faint)">nothing significant</text>
              )}
              {b.factors.slice(0, 4).map((f, i) => {
                const t = (i + 0.9) / 4.6;                       // spread along the bone, spine → tip
                const py = SPINE_Y + (tipY - SPINE_Y) * t;
                const px = x + (tipX - x) * t;
                const cx = px + 8, cy = py - CHIP_H / 2;           // chips sit to the right of their bone
                const sel = selected && selected.bone === f.bone && selected.label === f.label;
                return (
                  <g key={f.label} className="cursor-pointer" onClick={() => onSelect(f)}>
                    <line x1={px} y1={py} x2={cx} y2={py} stroke={heat(0.35 + f.strength * 0.6)} strokeWidth={1.5} />
                    <rect x={cx} y={cy} width={CHIP_W} height={CHIP_H} rx={7} fill={heat(0.12 + f.strength * 0.88)}
                          stroke={sel ? "var(--color-ink)" : "transparent"} strokeWidth={2} />
                    <text x={cx + 9} y={cy + 15} fontSize={11.5} fontWeight={600} fill={heatInk(0.12 + f.strength * 0.88)}>{short(f.label, 21)}</text>
                    <text x={cx + 9} y={cy + 29} fontSize={10.5} fill={heatInk(0.12 + f.strength * 0.88)} opacity={0.9}>
                      {f.lift ? `${f.lift.toFixed(1)}× · ${pct(f.coverage, 0)} of problem` : `${pct(f.coverage, 0)} of problem`}
                    </text>
                    <title>{`${f.label}: ${f.lift ? f.lift.toFixed(2) + "× more common than in other complaints, " : ""}${pct(f.coverage, 1)} of this problem's reviews`}</title>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-muted">
        <span>Weaker evidence</span>
        <span className="h-2.5 w-48 rounded-full" style={{ background: HEAT_GRADIENT }} />
        <span>Stronger evidence</span>
        <span className="ml-auto">Chip = factor that passed Fisher's test with FDR q &lt; 0.05 · thicker bone = stronger cause category · click a chip for details</span>
      </div>
    </div>
  );
}
