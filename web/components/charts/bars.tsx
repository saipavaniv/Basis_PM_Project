import { pct } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Labelled horizontal bars with counts — for distributions where the denominator matters. */
export function BarList({ items, total, className, tone = "accent" }: { items: { label: React.ReactNode; count: number; hint?: string }[]; total?: number; className?: string; tone?: "accent" | "ink" }) {
  const t = total ?? items.reduce((s, i) => s + i.count, 0);
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <ul className={cn("space-y-1.5", className)}>
      {items.map((i, idx) => (
        <li key={idx} className="grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-2 text-xs" title={i.hint}>
          <span className="truncate text-ink-2">{i.label}</span>
          <span className="h-1.5 overflow-hidden rounded-full bg-sunken">
            <span className={cn("block h-full rounded-full", tone === "accent" ? "bg-accent" : "bg-ink-2")} style={{ width: `${(100 * i.count) / max}%` }} />
          </span>
          <span className="num w-20 text-right text-muted">
            {i.count.toLocaleString("en-IN")} <span className="text-faint">{pct(t ? i.count / t : 0, 0)}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
