import { VERDICT_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";

const TONE: Record<string, string> = {
  supported: "border-good text-good bg-good-soft",
  holds: "border-good text-good bg-good-soft",
  partially_supported: "border-warn text-warn bg-warn-soft",
  partly_explained: "border-warn text-warn bg-warn-soft",
  not_supported: "border-bad text-bad bg-bad-soft",
  alternative_more_likely: "border-bad text-bad bg-bad-soft",
  inconclusive: "border-p2 text-p2 bg-neutral-soft",
  as_expected: "border-good text-good bg-good-soft",
  opposite: "border-bad text-bad bg-bad-soft",
  no_clear_change: "border-p2 text-p2 bg-neutral-soft",
  too_early: "border-p2 text-p2 bg-neutral-soft",
};

/** A verdict reads like a stamp on a case file: bordered, unambiguous, always in words. */
export function Verdict({ v, size = "md", className }: { v: string; size?: "sm" | "md"; className?: string }) {
  const label = VERDICT_LABEL[v] || v.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  return (
    <span className={cn("inline-flex shrink-0 items-center whitespace-nowrap rounded border font-semibold", size === "sm" ? "h-5 px-1.5 text-2xs" : "h-7 px-2.5 text-sm", TONE[v] || TONE.inconclusive, className)}>
      {label}
    </span>
  );
}
