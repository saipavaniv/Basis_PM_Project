"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";
import { BarList } from "@/components/charts/bars";
import { Loadable } from "@/components/project/guard";
import { ReviewMeta, ReviewText } from "@/components/project/review";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { Panel } from "@/components/ui/page";
import { Segmented } from "@/components/ui/segmented";
import { LoadingRows } from "@/components/ui/skeleton";
import { ErrorState, Note } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { date, langName, num, pct } from "@/lib/format";
import type { Facets, IssueCard, Page, ReviewCard } from "@/lib/types";

export default function ReviewsPage() {
  const { key } = useParams<{ key: string }>();
  const facets = useApi<Facets>(`/api/projects/${key}/reviews/facets`);
  return (
    <Loadable data={facets.data} error={facets.error} retry={() => facets.mutate()}>
      {(f) => (
        <div className="grid gap-5 px-6 py-5 xl:grid-cols-[300px_minmax(0,1fr)]">
          <FacetColumn f={f} />
          <Explorer app={key} f={f} />
        </div>
      )}
    </Loadable>
  );
}

function FacetColumn({ f }: { f: Facets }) {
  if (!f.total) return <Note>No reviews collected yet.</Note>;
  const steps: [string, number, string][] = [
    ["Collected", f.funnel.collected, "every review downloaded from the stores"],
    ["Kept after cleaning", f.funnel.kept, "minus spam, duplicates and low-information reviews"],
    ["Specific complaints", f.funnel.complaints, "kept reviews rated 1–3★"],
    ["In a problem group", f.funnel.in_an_issue, "complaints assigned to an issue"],
  ];
  return (
    <div className="space-y-5">
      <Panel title="From reviews to evidence">
        <ol className="space-y-2.5">
          {steps.map(([label, n, hint], i) => (
            <li key={label}>
              <div className="flex items-baseline justify-between text-sm">
                <span>{label}</span>
                <span className="num font-medium">{num(n)}</span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-sunken">
                <div className="h-full rounded-full bg-accent" style={{ width: `${(100 * n) / f.funnel.collected}%`, opacity: 1 - i * 0.18 }} />
              </div>
              <p className="mt-0.5 text-2xs text-muted">{hint}</p>
            </li>
          ))}
        </ol>
      </Panel>
      <Panel title="Data coverage">
        <ul className="space-y-2 text-xs">
          {f.coverage.map((c) => (
            <li key={c.store}>
              <p className="font-medium text-ink">{c.store === "play" ? "Google Play" : "App Store"} · <span className="num">{num(c.reviews)}</span></p>
              <p className="text-muted">{date(c.first)} – {date(c.last)}</p>
            </li>
          ))}
        </ul>
        {f.coverage.some((c) => c.store === "apple") && (
          <p className="mt-2 text-2xs text-muted">Apple&apos;s public feed only exposes the newest ~500 reviews, so App Store history is short by design.</p>
        )}
      </Panel>
      <Panel title="Missing metadata">
        <dl className="space-y-1.5 text-xs">
          <div className="flex justify-between"><dt className="text-muted">No app version</dt><dd className="num">{num(f.missing.version)} <span className="text-faint">({pct(f.missing.version_share)})</span></dd></div>
          <div className="flex justify-between"><dt className="text-muted">Language undetermined</dt><dd className="num">{num(f.missing.language_undetermined)}</dd></div>
        </dl>
        <p className="mt-2 text-2xs text-muted">Reviews without a version are left out of version comparisons, never guessed.</p>
      </Panel>
      <Panel title="Languages">
        <BarList items={Object.entries(f.by_lang).slice(0, 8).map(([k, n]) => ({ label: langName(k), count: n }))} />
      </Panel>
      <Panel title="Ratings">
        <BarList tone="ink" items={[5, 4, 3, 2, 1].map((s) => ({ label: `${s}★`, count: f.by_rating[String(s)] || 0 }))} />
      </Panel>
      {f.ingestion.length > 0 && (
        <Panel title="Collection runs" bodyClassName="p-0">
          <ul className="divide-y divide-line text-xs">
            {f.ingestion.slice(0, 6).map((r) => (
              <li key={r.id} className="px-4 py-2">
                <p><span className="font-medium">{r.store === "play" ? "Google Play" : "App Store"}</span> · {date(r.started_at)} · <Badge tone={r.status === "ok" ? "good" : r.status === "partial" ? "warn" : "bad"}>{r.status}</Badge></p>
                <p className="num text-muted">{num(r.fetched)} fetched, {num(r.inserted)} new{r.message ? ` · ${r.message}` : ""}</p>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}

function Explorer({ app, f }: { app: string; f: Facets }) {
  const issues = useApi<IssueCard[]>(`/api/projects/${app}/issues`, undefined, { shouldRetryOnError: false });
  const titles = Object.fromEntries((issues.data || []).map((i) => [i.issue_id, i.title]));
  const [mode, setMode] = React.useState<"filter" | "meaning">("filter");
  const [q, setQ] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  const [rating, setRating] = React.useState("");
  const [lang, setLang] = React.useState("");
  const [store, setStore] = React.useState("");
  const [quality, setQuality] = React.useState("all");
  const [issue, setIssue] = React.useState("");
  const [missing, setMissing] = React.useState(false);
  const [sort, setSort] = React.useState("recent");
  const [offset, setOffset] = React.useState(0);
  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(q), 300);
    return () => clearTimeout(t);
  }, [q]);
  React.useEffect(() => setOffset(0), [debounced, rating, lang, store, quality, issue, missing, sort, mode]);

  const list = useApi<Page<ReviewCard>>(mode === "filter" ? `/api/projects/${app}/reviews` : null, {
    q: debounced || undefined, rating: rating ? [Number(rating)] : undefined, lang: lang ? [lang] : undefined, store: store || undefined,
    quality, issue_id: issue || undefined, missing: missing ? "version" : undefined, sort, limit: 25, offset,
  });
  const sem = useApi<{ mode: string; items: ReviewCard[] }>(mode === "meaning" && debounced.length >= 2 ? `/api/projects/${app}/search` : null, { q: debounced, k: 30 });
  const items = mode === "filter" ? list.data?.items : sem.data?.items;
  const error = mode === "filter" ? list.error : sem.error;

  return (
    <Panel
      title="Review explorer"
      actions={<Segmented value={mode} onChange={setMode} options={[{ value: "filter", label: "Filter" }, { value: "meaning", label: "Search by meaning" }]} />}
      bodyClassName="p-0"
    >
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={mode === "filter" ? "Contains text…" : "Describe a problem in any language, e.g. “refund nahi aaya”"}
          className="w-80"
        />
        {mode === "filter" && (
          <>
            <Select value={rating} onChange={(e) => setRating(e.target.value)} className="w-32" aria-label="Rating">
              <option value="">Any rating</option>
              {[1, 2, 3, 4, 5].map((s) => <option key={s} value={s}>{s}★</option>)}
            </Select>
            <Select value={lang} onChange={(e) => setLang(e.target.value)} className="w-36" aria-label="Language">
              <option value="">Any language</option>
              {Object.keys(f.by_lang).map((k) => <option key={k} value={k}>{langName(k)}</option>)}
            </Select>
            <Select value={store} onChange={(e) => setStore(e.target.value)} className="w-32" aria-label="Store">
              <option value="">Both stores</option>
              <option value="play">Google Play</option>
              <option value="apple">App Store</option>
            </Select>
            <Select value={quality} onChange={(e) => setQuality(e.target.value)} className="w-40" aria-label="Quality">
              <option value="all">All reviews</option>
              <option value="kept">Kept for analysis</option>
              <option value="low_info">Low information</option>
              <option value="spam">Spam</option>
              <option value="duplicate">Duplicates</option>
            </Select>
            {issues.data && (
              <Select value={issue} onChange={(e) => setIssue(e.target.value)} className="w-56" aria-label="Problem">
                <option value="">Any problem</option>
                {issues.data.map((i) => <option key={i.issue_id} value={i.issue_id}>{i.tier} · {i.title}</option>)}
              </Select>
            )}
            <label className="flex items-center gap-1.5 text-xs text-ink-2">
              <input type="checkbox" checked={missing} onChange={(e) => setMissing(e.target.checked)} className="accent-[var(--color-accent)]" /> No version
            </label>
            <Select value={sort} onChange={(e) => setSort(e.target.value)} className="ml-auto w-36" aria-label="Sort">
              <option value="recent">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="helpful">Most helpful</option>
              <option value="rating_low">Lowest rating</option>
              <option value="rating_high">Highest rating</option>
            </Select>
          </>
        )}
      </div>
      {mode === "meaning" && sem.data?.mode === "keyword" && (
        <Note tone="warn" className="m-4 mb-0">The embedding model isn&apos;t loaded on the server, so this fell back to a text match.</Note>
      )}
      {error ? <ErrorState error={error} className="m-4" /> : mode === "meaning" && debounced.length < 2 ? (
        <p className="px-4 py-6 text-sm text-muted">Searches the multilingual embeddings, so “paisa kat gaya” also finds “money deducted”.</p>
      ) : !items ? <LoadingRows rows={6} /> : items.length === 0 ? (
        <p className="px-4 py-6 text-sm text-muted">No reviews match.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((r) => (
            <li key={r.review_id} className="space-y-1.5 px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <ReviewMeta r={r} />
                {r.issue_id != null && r.issue_id >= 0 ? (
                  <Link href={`/p/${app}/issues/${r.issue_id}`} className="max-w-72 truncate text-xs text-accent hover:underline">
                    {r.issue_title || titles[r.issue_id] || `Problem #${r.issue_id}`}
                  </Link>
                ) : r.rating <= 3 && r.keep ? <span className="text-xs text-faint">not in a problem group</span> : null}
              </div>
              <ReviewText r={r} />
              {mode === "meaning" && r.similarity != null && <p className="num text-2xs text-faint">similarity {r.similarity.toFixed(3)}</p>}
            </li>
          ))}
        </ul>
      )}
      {mode === "filter" && list.data && list.data.total > 25 && (
        <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-muted">
          <span className="num">{offset + 1}–{Math.min(offset + 25, list.data.total)} of {num(list.data.total)}</span>
          <span className="flex gap-2">
            <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</Button>
            <Button size="sm" variant="ghost" disabled={offset + 25 >= list.data.total} onClick={() => setOffset(offset + 25)}>Next</Button>
          </span>
        </div>
      )}
    </Panel>
  );
}
