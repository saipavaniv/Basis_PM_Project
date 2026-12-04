import { AlertTriangle } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils";

export function Empty({ title, children, action, className }: { title: string; children?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-start gap-2 rounded-lg border border-dashed border-line-strong bg-surface px-5 py-6", className)}>
      <p className="text-base font-medium text-ink">{title}</p>
      {children && <div className="max-w-prose text-sm text-muted">{children}</div>}
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, retry, className }: { error: unknown; retry?: () => void; className?: string }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className={cn("flex items-start gap-3 rounded-lg border border-bad/25 bg-bad-soft px-4 py-3 text-sm text-bad", className)}>
      <AlertTriangle className="mt-0.5 size-4 shrink-0" />
      <div className="space-y-1">
        <p className="font-medium">{msg}</p>
        {retry && (
          <button onClick={retry} className="text-xs font-medium underline underline-offset-2">
            Try again
          </button>
        )}
      </div>
    </div>
  );
}

export function Note({ children, tone = "neutral", className }: { children: React.ReactNode; tone?: "neutral" | "warn"; className?: string }) {
  return (
    <div className={cn("rounded-md px-3 py-2 text-xs leading-5", tone === "warn" ? "bg-warn-soft text-warn" : "bg-sunken text-ink-2", className)}>
      {children}
    </div>
  );
}
