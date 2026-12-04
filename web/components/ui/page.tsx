import * as React from "react";
import { cn } from "@/lib/utils";

export function PageHeader({ title, description, actions, className }: { title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-3 px-6 pb-4 pt-5", className)}>
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-0.5 max-w-3xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, actions, children, className, bodyClassName, id }: { title?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string; bodyClassName?: string; id?: string }) {
  return (
    <section id={id} className={cn("rounded-lg border border-line bg-surface", className)}>
      {(title || actions) && (
        <header className="flex min-h-10 items-center justify-between gap-3 border-b border-line px-4 py-2">
          {title && <h2 className="text-sm font-semibold text-ink">{title}</h2>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

/** A number with its denominator — the house style for every proportion. */
export function Fraction({ k, n, className }: { k: number; n: number | null | undefined; className?: string }) {
  return (
    <span className={cn("num text-xs text-muted", className)}>
      {k.toLocaleString("en-IN")}
      {n != null && <> / {n.toLocaleString("en-IN")}</>}
    </span>
  );
}

export function Stat({ label, value, sub, className }: { label: string; value: React.ReactNode; sub?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("min-w-0", className)}>
      <p className="text-xs text-muted">{label}</p>
      <p className="num mt-0.5 text-lg font-semibold tracking-tight text-ink">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
  );
}

export function Table({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-x-auto", className)}>
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  );
}
export const Th = ({ children, className, align }: { children?: React.ReactNode; className?: string; align?: "right" | "left" }) => (
  <th className={cn("h-8 whitespace-nowrap border-b border-line px-3 text-xs font-medium text-muted", align === "right" ? "text-right" : "text-left", className)}>{children}</th>
);
export const Td = ({ children, className, align, title }: { children?: React.ReactNode; className?: string; align?: "right" | "left"; title?: string }) => (
  <td title={title} className={cn("border-b border-line px-3 py-2 align-top", align === "right" && "num text-right", className)}>{children}</td>
);
