import { cn } from "@/lib/utils";

/** Store icon when we have one, otherwise a monogram tile. */
export function ProjectIcon({ name, icon, size = 20, className }: { name: string; icon?: string | null; size?: number; className?: string }) {
  if (icon) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={icon} alt="" width={size} height={size} className={cn("shrink-0 rounded-[5px] border border-line", className)} />;
  }
  const letters = name.replace(/[^A-Za-z0-9 ]/g, "").split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  return (
    <span
      style={{ width: size, height: size, fontSize: size * 0.42 }}
      className={cn("inline-grid shrink-0 place-items-center rounded-[5px] bg-ink-2 font-semibold text-white", className)}
      aria-hidden
    >
      {letters}
    </span>
  );
}
