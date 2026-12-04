/** Tiny inline trend line for tables (pure SVG, no axes). */
export function Spark({ values, width = 80, height = 20, className }: { values: number[]; width?: number; height?: number; className?: string }) {
  if (!values || values.length < 2) return <span className="text-xs text-faint">—</span>;
  const max = Math.max(...values, 1e-9);
  const step = width / (values.length - 1);
  const pts = values.map((v, i) => `${(i * step).toFixed(1)},${(height - 2 - (v / max) * (height - 4)).toFixed(1)}`).join(" ");
  const last = values[values.length - 1];
  return (
    <svg width={width} height={height} className={className} aria-hidden>
      <polyline points={pts} fill="none" stroke="var(--color-accent)" strokeWidth="1.25" strokeLinejoin="round" />
      <circle cx={width} cy={height - 2 - (last / max) * (height - 4)} r="1.75" fill="var(--color-accent)" />
    </svg>
  );
}
