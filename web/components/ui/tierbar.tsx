import { cn } from "@/lib/utils";

const ORDER = ["P0", "P1", "P2", "P3"] as const;
const COLOR = { P0: "bg-p0", P1: "bg-p1", P2: "bg-p2", P3: "bg-p3" };

/** Problems per priority tier as one stacked bar. */
export function TierBar({ tiers, className }: { tiers: Record<string, number> | null; className?: string }) {
  if (!tiers) return <span className="text-xs text-faint">—</span>;
  const total = ORDER.reduce((s, t) => s + (tiers[t] || 0), 0) || 1;
  return (
    <div className={cn("flex items-center gap-2", className)} title={ORDER.map((t) => `${t}: ${tiers[t] || 0}`).join("  ")}>
      <div className="flex h-1.5 w-24 overflow-hidden rounded-full bg-sunken">
        {ORDER.map((t) => (tiers[t] ? <span key={t} className={COLOR[t]} style={{ width: `${(100 * tiers[t]) / total}%` }} /> : null))}
      </div>
      <span className="num whitespace-nowrap text-xs text-muted">
        {tiers.P0 || 0} P0 · {tiers.P1 || 0} P1
      </span>
    </div>
  );
}
