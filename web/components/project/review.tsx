"use client";

import { Languages } from "lucide-react";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Tip } from "@/components/ui/tooltip";
import { date, fixed, langName, ver } from "@/lib/format";
import type { ReviewCard } from "@/lib/types";
import { cn } from "@/lib/utils";

export function Stars({ n }: { n: number }) {
  return (
    <span className={cn("num text-xs font-medium", n <= 2 ? "text-bad" : n === 3 ? "text-warn" : "text-good")} aria-label={`${n} stars`}>
      {n}★
    </span>
  );
}

/** Where a review sits between its issue's threshold and the runner-up issue. */
export function WhyGauge({ r, titles }: { r: ReviewCard; titles?: Record<number, string> }) {
  const w = r.why;
  if (!w || w.similarity == null) return null;
  const lo = 0.1;
  const hi = 0.9;
  const pos = (x: number) => `${Math.min(100, Math.max(0, ((x - lo) / (hi - lo)) * 100))}%`;
  const runner = w.runner_up != null ? titles?.[w.runner_up] ?? `#${w.runner_up}` : null;
  return (
    <Tip
      content={
        <div className="space-y-0.5">
          <p>Similarity to this problem: {fixed(w.similarity, 3)} (joins when ≥ {fixed(w.threshold, 3)})</p>
          {runner && <p>Next closest: {runner} at {fixed(w.runner_up_similarity, 3)}</p>}
          <p>{w.margin != null && w.margin < 0.02 ? "Borderline — almost as close to another problem." : "Clearly closer to this problem than any other."}</p>
        </div>
      }
    >
      <span className="relative inline-block h-3 w-20 shrink-0" aria-label="Why assigned">
        <span className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-line-strong" />
        {w.threshold != null && <span className="absolute top-0 h-3 w-px bg-ink-2" style={{ left: pos(w.threshold) }} />}
        {w.runner_up_similarity != null && <span className="absolute top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-faint" style={{ left: pos(w.runner_up_similarity) }} />}
        <span className={cn("absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full", w.margin != null && w.margin < 0.02 ? "bg-warn" : "bg-accent")} style={{ left: pos(w.similarity) }} />
      </span>
    </Tip>
  );
}

export function ReviewMeta({ r }: { r: ReviewCard }) {
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
      {r.rating ? <Stars n={r.rating} /> : <span className="text-faint">no rating</span>}
      <span>{date(r.created_at)}</span>
      {r.store === "github" ? (
        <a className="hover:text-ink hover:underline" target="_blank" rel="noreferrer" href={`https://github.com/${r.review_id.slice(7).replace("#", "/issues/").replace(/\/c\d+$/, "")}`}>
          GitHub {r.review_id.split("#")[1]?.includes("/c") ? "comment" : "issue"} #{r.review_id.split("#")[1]?.split("/")[0]}
        </a>
      ) : (
        <span>{r.store === "play" ? "Google Play" : r.store === "apple" ? "App Store" : "Uploaded file"}</span>
      )}
      {r.store !== "play" && r.store !== "apple" && !r.app_version ? null : r.app_version ? <span>{r.version_key ? (r.version_key.startsWith("ios-") ? ver(r.version_key) : `v${r.version_key}`) : `v${r.app_version}`}</span> : <span className="text-faint" title="The store didn't provide an app version">version not provided</span>}
      <span>{langName(r.lang)}{r.lang && r.lang !== "und" && r.lang_confidence != null && r.lang_confidence < 0.6 ? " (uncertain)" : ""}</span>
      {r.thumbs_up ? <span>{r.thumbs_up} found helpful</span> : null}
      {r.is_duplicate && <Badge tone="warn">duplicate</Badge>}
      {r.is_spam && <Badge tone="bad">spam</Badge>}
      {r.is_low_info && <Badge>low information</Badge>}
      {r.pii_masked && <Tip content="Phone numbers, emails or IDs were masked before analysis"><span><Badge>personal data masked</Badge></span></Tip>}
    </span>
  );
}

/** One review with its original text kept separate from the cleaned text and any translation. */
export function ReviewText({ r, clamp = true }: { r: ReviewCard; clamp?: boolean }) {
  const [showTr, setShowTr] = React.useState(false);
  const [expanded, setExpanded] = React.useState(!clamp);
  const original = r.original_text || r.text_clean || "";
  return (
    <div className="space-y-1">
      {r.title && <p className="text-sm font-medium">{r.title}</p>}
      <p className={cn("whitespace-pre-line text-sm leading-relaxed text-ink", !expanded && "line-clamp-3")} lang={r.lang && r.lang !== "hinglish" ? r.lang : undefined}>
        {original}
      </p>
      <div className="flex flex-wrap gap-3 text-xs">
        {clamp && original.length > 220 && (
          <button className="text-muted hover:text-ink" onClick={() => setExpanded((e) => !e)}>{expanded ? "Show less" : "Show all"}</button>
        )}
        {r.translation && (
          <button className="inline-flex items-center gap-1 text-accent hover:underline" onClick={() => setShowTr((s) => !s)}>
            <Languages className="size-3" /> {showTr ? "Hide translation" : "Show English translation"}
          </button>
        )}
      </div>
      {showTr && r.translation && (
        <p className="rounded bg-sunken px-2.5 py-1.5 text-sm text-ink-2">
          <span className="mr-1 text-2xs text-muted">Machine translation:</span>
          {r.translation}
        </p>
      )}
      {r.reply_text && (
        <p className="border-l-2 border-line-strong pl-2.5 text-xs text-muted">
          <span className="font-medium text-ink-2">Developer reply:</span> {r.reply_text}
        </p>
      )}
    </div>
  );
}

export function ReviewList({ items, empty, titles }: { items: ReviewCard[]; empty?: string; titles?: Record<number, string> }) {
  if (!items.length) return <p className="text-sm text-muted">{empty || "No reviews."}</p>;
  return (
    <ul className="divide-y divide-line">
      {items.map((r) => (
        <li key={r.review_id} className="space-y-1.5 py-3 first:pt-0 last:pb-0">
          <div className="flex items-center justify-between gap-3">
            <ReviewMeta r={r} />
            <WhyGauge r={r} titles={titles} />
          </div>
          <ReviewText r={r} />
        </li>
      ))}
    </ul>
  );
}
