import * as React from "react";
import { cn } from "@/lib/utils";
import type { Tier } from "@/lib/types";

export function Badge({ className, tone = "neutral", children }: { className?: string; tone?: "neutral" | "accent" | "good" | "warn" | "bad" | "outline"; children: React.ReactNode }) {
  const tones = {
    neutral: "bg-sunken text-ink-2",
    accent: "bg-accent-soft text-accent-ink",
    good: "bg-good-soft text-good",
    warn: "bg-warn-soft text-warn",
    bad: "bg-bad-soft text-bad",
    outline: "border border-line-strong text-ink-2",
  };
  return <span className={cn("inline-flex h-5 items-center gap-1 rounded px-1.5 text-2xs font-medium whitespace-nowrap", tones[tone], className)}>{children}</span>;
}

const TIER = { P0: "text-white bg-p0", P1: "text-white bg-p1", P2: "text-white bg-p2", P3: "text-ink-2 bg-sunken border border-line-strong" };
const TIER_HINT = {
  P0: "P0 — act now: high priority or a surging high-severity problem",
  P1: "P1 — plan next: significant priority or an active alert",
  P2: "P2 — monitor",
  P3: "P3 — low priority or not specific enough to act on",
};

export function TierBadge({ tier, className }: { tier: Tier; className?: string }) {
  return (
    <span title={TIER_HINT[tier]} className={cn("inline-flex h-[18px] w-7 shrink-0 items-center justify-center rounded-[3px] text-2xs font-semibold num", TIER[tier], className)}>
      {tier}
    </span>
  );
}
