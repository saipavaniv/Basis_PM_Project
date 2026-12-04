"use client";

import { cn } from "@/lib/utils";

export function Segmented<T extends string>({ value, onChange, options, className }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; className?: string }) {
  return (
    <div role="tablist" className={cn("inline-flex h-8 items-center rounded-md border border-line-strong bg-sunken p-0.5", className)}>
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "h-full rounded-[5px] px-2.5 text-xs font-medium text-muted transition-colors",
            value === o.value ? "bg-surface text-ink shadow-[0_1px_2px_rgb(16_24_40/0.08)]" : "hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
