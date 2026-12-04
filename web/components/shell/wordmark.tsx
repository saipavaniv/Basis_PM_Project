import { cn } from "@/lib/utils";

/** The mark is a short baseline under a block: a claim resting on its evidence. */
export function Wordmark({ className, compact }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight text-ink", className)}>
      <svg viewBox="0 0 16 16" className="size-4" aria-hidden>
        <rect x="3" y="2" width="10" height="8" rx="1.5" fill="var(--color-accent)" />
        <rect x="1" y="12" width="14" height="2" rx="1" fill="var(--color-ink)" />
      </svg>
      {!compact && <span className="text-[15px]">Basis</span>}
    </span>
  );
}
