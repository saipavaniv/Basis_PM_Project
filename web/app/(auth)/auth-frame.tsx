import { Wordmark } from "@/components/shell/wordmark";

export function AuthFrame({ title, subtitle, children }: { title: string; subtitle?: React.ReactNode; children: React.ReactNode }) {
  return (
    <main className="min-h-dvh bg-canvas">
      <div className="mx-auto flex min-h-dvh max-w-[1100px] flex-col px-6 py-6">
        <Wordmark />
        <div className="flex flex-1 items-center">
          <div className="w-full max-w-sm">
            <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
            <div className="mt-6">{children}</div>
          </div>
        </div>
        <p className="text-xs text-faint">Reviews in, decisions out — with the evidence attached.</p>
      </div>
    </main>
  );
}
