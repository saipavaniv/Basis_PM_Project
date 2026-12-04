"use client";

import { Check, CircleDot, FileUp, GitBranch, Search, Star } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { mutate } from "swr";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { ErrorState, Note } from "@/components/ui/states";
import { api } from "@/lib/api";
import { fixed, num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ProjectIcon } from "./project-icon";

interface Listing { id: string; title: string | null; developer: string | null; icon: string | null; score: number | null; ratings: number | null; installs?: string | null; genre: string | null; version: string | null; confidence: number; url?: string | null }
interface Repo { owner: string; repo: string; full_name: string; description: string | null; stars: number | null; open_issues: number | null; language: string | null; icon: string | null; url: string; has_issues: boolean; authenticated: boolean }
interface FileInfo { columns: string[]; rows: number; sample: Record<string, string>[]; mapping: Record<"text" | "rating" | "date" | "version" | "title" | "id", string | null> }
type Source = "store" | "github" | "web" | "csv";
export interface WebPreview { kind: string; url: string; label: string; notes: string[]; sample: { text: string; date: string | null; rating: number | null; url: string | null }[] }
export const WEB_KIND: Record<string, string> = {
  reddit: "Reddit", hackernews: "Hacker News", youtube: "YouTube comments", discourse: "Forum", feed: "RSS feed", page: "Web page",
};

interface PreviewResult {
  github?: Repo | null;
  query: string; kind: string; name: string | null; play_id: string | null; apple_id: string | null; website: string | null;
  play: Listing | null; apple: Listing | null; notes: string[]; suggested_key: string; exists: string | null;
  alternatives: { store: string; id: string; title: string; developer: string | null; score: number }[];
}

const Ctx = React.createContext<{ open: () => void }>({ open: () => {} });
export const useNewProject = () => React.useContext(Ctx);

export function NewProjectProvider({ children }: { children: React.ReactNode }) {
  const [isOpen, setOpen] = React.useState(false);
  return (
    <Ctx.Provider value={{ open: () => setOpen(true) }}>
      {children}
      <Dialog open={isOpen} onOpenChange={setOpen}>
        {isOpen && <NewProjectDialog onDone={() => setOpen(false)} />}
      </Dialog>
    </Ctx.Provider>
  );
}

function NewProjectDialog({ onDone }: { onDone: () => void }) {
  const [source, setSource] = React.useState<Source>("store");
  const description = {
    store: "Basis finds the app's store listings, collects public reviews and analyses them.",
    github: "Analyse a public repository's issues and comments: what users and contributors keep running into.",
    web: "Collect from communities and the open web: subreddits, forums, Hacker News, YouTube comments, RSS feeds and review pages.",
    csv: "Bring feedback you already have: support tickets, NPS or survey answers, interview notes. CSV, TSV or JSON.",
  }[source];
  return (
    <DialogContent title="New project" description={description} wide>
      <Segmented<Source>
        className="mb-4"
        value={source}
        onChange={setSource}
        options={[{ value: "store", label: "App stores" }, { value: "web", label: "Website or community" }, { value: "github", label: "GitHub" }, { value: "csv", label: "Upload a file" }]}
      />
      {source === "store" ? <StoreForm onDone={onDone} /> : source === "github" ? <GitHubForm onDone={onDone} />
        : source === "web" ? <WebForm onDone={onDone} /> : <FileForm onDone={onDone} />}
    </DialogContent>
  );
}

function useCreate(onDone: () => void) {
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);
  async function create(body: Record<string, unknown>, name: string, what: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ app_key: string; job_id?: string }>("/api/projects", body);
      await mutate((k) => Array.isArray(k) && (k[0] === "/api/projects" || k[0] === "/api/jobs"));
      toast.success(`Created ${name}. ${what}`);
      onDone();
      router.push(`/p/${res.app_key}`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return { create, busy, error, setError };
}

function GitHubForm({ onDone }: { onDone: () => void }) {
  const [query, setQuery] = React.useState("");
  const [repo, setRepo] = React.useState<PreviewResult | null>(null);
  const [finding, setFinding] = React.useState(false);
  const [name, setName] = React.useState("");
  const [maxItems, setMaxItems] = React.useState(3000);
  const [history, setHistory] = React.useState(365);
  const { create, busy, error, setError } = useCreate(onDone);

  async function find(e: React.FormEvent) {
    e.preventDefault();
    setFinding(true);
    setError(null);
    setRepo(null);
    try {
      const p = await api.post<PreviewResult>("/api/projects/preview", { query: query.includes("github") ? query : `https://github.com/${query.trim()}` });
      if (!p.github) throw new Error("That doesn't look like a GitHub repository. Paste a link like https://github.com/owner/repo.");
      setRepo(p);
      setName(p.github.full_name);
    } catch (err) {
      setError(err);
    } finally {
      setFinding(false);
    }
  }
  const g = repo?.github;
  return (
    <>
      <form onSubmit={find} className="flex items-end gap-2">
        <Field label="Repository link or owner/name" className="flex-1">
          <Input autoFocus value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. https://github.com/excalidraw/excalidraw or excalidraw/excalidraw" />
        </Field>
        <Button type="submit" loading={finding} disabled={query.trim().length < 3}><Search /> Find repository</Button>
      </form>
      {error ? <ErrorState error={error} className="mt-4" /> : null}
      {g && repo && (
        <div className="mt-5 space-y-4 animate-in">
          <div className="flex gap-3 rounded-lg border border-accent bg-accent-soft/40 px-3 py-3">
            <ProjectIcon name={g.full_name} icon={g.icon} size={40} />
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{g.full_name}</p>
              {g.description && <p className="line-clamp-2 text-xs text-muted">{g.description}</p>}
              <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-ink-2">
                {g.stars != null && <span className="num inline-flex items-center gap-1"><Star className="size-3" />{num(g.stars)}</span>}
                {g.open_issues != null && <span className="num inline-flex items-center gap-1"><CircleDot className="size-3" />{num(g.open_issues)} open issues and PRs</span>}
                {g.language && <span className="inline-flex items-center gap-1"><GitBranch className="size-3" />{g.language}</span>}
              </div>
            </div>
          </div>
          {repo.notes.length > 0 && <Note tone="warn">{repo.notes.join(" ")}</Note>}
          {repo.exists && <Note tone="warn">This repository already has a project: “{repo.exists}”.</Note>}
          {!g.authenticated && (
            <Note>Without a GitHub token, GitHub allows 60 requests an hour (about 3,000 issues). Add <code>GITHUB_TOKEN=…</code> to <code>.env</code> for 5,000 an hour.</Note>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Project name" className="sm:col-span-3"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Maximum issues" hint="Plus their comments.">
              <Select value={maxItems} onChange={(e) => setMaxItems(Number(e.target.value))}>
                {[1000, 3000, 5000, 10000].map((n) => <option key={n} value={n}>{num(n)}</option>)}
              </Select>
            </Field>
            <Field label="History to aim for">
              <Select value={history} onChange={(e) => setHistory(Number(e.target.value))}>
                {[[180, "6 months"], [365, "1 year"], [730, "2 years"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </Field>
            <div className="flex items-end">
              <Button variant="primary" className="w-full" loading={busy} disabled={!name.trim() || !!repo.exists}
                onClick={() => create({ name, source: "github", key: repo.suggested_key, github: { owner: g.owner, repo: g.repo }, icon: g.icon, country: "us",
                  start: { max_reviews: Math.max(maxItems, 500), min_history_days: history } }, name, "Collecting issues in the background.")}>
                Create and analyse
              </Button>
            </div>
          </div>
          <p className="text-xs text-muted">Issues have no star ratings, so Basis ranks problems by how many people raise them, reactions and growth. Versions mentioned in an issue (e.g. “v2.3.1”) are picked up for release comparisons.</p>
        </div>
      )}
    </>
  );
}

/** Check a link, show what Basis would collect from it, and add it to the list. Shared with project settings. */
export function WebLinkChecker({ onAdd, busy: outerBusy, addLabel = "Add this source" }: { onAdd: (p: WebPreview) => void | Promise<void>; busy?: boolean; addLabel?: string }) {
  const [url, setUrl] = React.useState("");
  const [p, setP] = React.useState<WebPreview | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);
  async function check(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setP(null);
    try {
      setP(await api.post<WebPreview>("/api/projects/web-preview", { url }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-3">
      <form onSubmit={check} className="flex items-end gap-2">
        <Field label="Link" className="flex-1">
          <Input autoFocus value={url} onChange={(e) => setUrl(e.target.value)} placeholder="e.g. reddit.com/r/swiggy, community.notion.so, a reviews page or an RSS feed" />
        </Field>
        <Button type="submit" loading={busy} disabled={url.trim().length < 4}><Search /> Check link</Button>
      </form>
      {error ? <ErrorState error={error} /> : null}
      {p && (
        <div className="space-y-3 rounded-lg border border-accent bg-accent-soft/30 p-3 animate-in">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent">{WEB_KIND[p.kind] || p.kind}</Badge>
            <p className="min-w-0 flex-1 truncate font-medium">{p.label}</p>
            <Button size="sm" variant="primary" loading={outerBusy} onClick={async () => { await onAdd(p); setP(null); setUrl(""); }}><Check /> {addLabel}</Button>
          </div>
          <div>
            <p className="mb-1 text-xs text-muted">What Basis found ({p.sample.length} shown)</p>
            <ul className="space-y-1.5">
              {p.sample.slice(0, 4).map((x, i) => (
                <li key={i} className="rounded-md bg-surface px-2.5 py-1.5 text-xs leading-5 text-ink-2">
                  <span className="text-muted">{x.rating ? `${x.rating}★ · ` : ""}{x.date ? new Date(x.date).toLocaleDateString() : "no date"} · </span>
                  {x.text.length > 220 ? x.text.slice(0, 220) + "…" : x.text}
                </li>
              ))}
            </ul>
          </div>
          {p.notes.length > 0 && <Note tone="warn">{p.notes.join(" ")}</Note>}
        </div>
      )}
    </div>
  );
}

function WebForm({ onDone }: { onDone: () => void }) {
  const [links, setLinks] = React.useState<WebPreview[]>([]);
  const [name, setName] = React.useState("");
  const [maxItems, setMaxItems] = React.useState(3000);
  const { create, busy, error } = useCreate(onDone);
  return (
    <div className="space-y-4">
      <WebLinkChecker onAdd={(p) => {
        if (links.some((l) => l.url === p.url)) return;
        setLinks((l) => [...l, p]);
        if (!name) setName(p.label.replace(/^r\//, "").replace(/ (forum|reviews?)$/i, ""));
      }} />
      {links.length > 0 && (
        <div className="space-y-3">
          <div>
            <p className="mb-1 text-xs font-medium text-ink-2">Sources in this project</p>
            <ul className="divide-y divide-line rounded-md border border-line">
              {links.map((l) => (
                <li key={l.url} className="flex items-center gap-2 px-3 py-2 text-sm">
                  <Badge>{WEB_KIND[l.kind] || l.kind}</Badge>
                  <span className="min-w-0 flex-1 truncate">{l.label}</span>
                  <button className="text-xs text-muted hover:text-bad" onClick={() => setLinks((x) => x.filter((y) => y.url !== l.url))}>Remove</button>
                </li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-muted">Add more links to combine them, e.g. a subreddit and the company&apos;s community forum.</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Project name" className="sm:col-span-2"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Maximum items per source">
              <Select value={maxItems} onChange={(e) => setMaxItems(Number(e.target.value))}>
                {[1000, 3000, 5000, 10000].map((n) => <option key={n} value={n}>{num(n)}</option>)}
              </Select>
            </Field>
          </div>
          {error ? <ErrorState error={error} /> : null}
          <Button variant="primary" loading={busy} disabled={!name.trim()}
            onClick={() => create({ name, source: "web", web: links.map((l) => ({ url: l.url })), country: "us",
              start: { max_reviews: Math.max(maxItems, 500), min_history_days: 365 } }, name, "Collecting in the background.")}>
            Create and analyse
          </Button>
        </div>
      )}
      <p className="text-xs text-muted">
        Basis only collects where sites allow it: official APIs, open forums, feeds, and pages whose robots.txt permits bots. Sites that forbid scraping (Trustpilot, G2, Amazon…) are refused with a pointer to their official export, which you can upload as a file.
      </p>
    </div>
  );
}

const MAPPING_FIELDS: { key: keyof FileInfo["mapping"]; label: string; required?: boolean; hint: string }[] = [
  { key: "text", label: "Feedback text", required: true, hint: "What the person wrote." },
  { key: "date", label: "Date", hint: "Needed for trends and forecasts." },
  { key: "rating", label: "Rating or score", hint: "Stars, 0–10 NPS or 0–100; mapped to 1–5." },
  { key: "title", label: "Title or subject", hint: "Optional." },
  { key: "version", label: "App or product version", hint: "Optional; enables release comparisons." },
  { key: "id", label: "Unique id", hint: "Optional; re-uploads won't duplicate rows." },
];

function FileForm({ onDone }: { onDone: () => void }) {
  const [file, setFile] = React.useState<{ name: string; content: string } | null>(null);
  const [info, setInfo] = React.useState<FileInfo | null>(null);
  const [mapping, setMapping] = React.useState<FileInfo["mapping"] | null>(null);
  const [name, setName] = React.useState("");
  const [reading, setReading] = React.useState(false);
  const { create, busy, error, setError } = useCreate(onDone);

  async function pick(f: File | undefined) {
    if (!f) return;
    setError(null);
    setInfo(null);
    if (f.size > 50 * 1024 * 1024) { setError(new Error("Files up to 50 MB are supported. Split larger exports.")); return; }
    setReading(true);
    try {
      const content = await f.text();
      const i = await api.post<FileInfo>("/api/projects/inspect-file", { filename: f.name, content });
      setFile({ name: f.name, content });
      setInfo(i);
      setMapping(i.mapping);
      setName(f.name.replace(/\.(csv|tsv|json|txt)$/i, "").replace(/[_-]+/g, " "));
    } catch (err) {
      setError(err);
    } finally {
      setReading(false);
    }
  }
  return (
    <>
      <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-line-strong px-4 py-5 text-sm hover:border-accent">
        <FileUp className="size-5 text-muted" />
        <span className="flex-1">
          <span className="font-medium">{file ? file.name : "Choose a CSV, TSV or JSON file"}</span>
          <span className="block text-xs text-muted">{info ? `${num(info.rows)} rows · ${info.columns.length} columns` : "One row per piece of feedback. Nothing leaves this computer except to your Basis server."}</span>
        </span>
        <input type="file" accept=".csv,.tsv,.json,.txt,text/csv,application/json" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
        <span className="inline-flex h-7 items-center rounded-md border border-line-strong bg-surface px-2.5 text-xs font-medium">{reading ? "Reading…" : "Browse"}</span>
      </label>
      {error ? <ErrorState error={error} className="mt-4" /> : null}
      {info && mapping && file && (
        <div className="mt-5 space-y-4 animate-in">
          <p className="text-xs text-muted">Check which column is which. Basis guessed from the column names.</p>
          <div className="grid gap-3 sm:grid-cols-3">
            {MAPPING_FIELDS.map((m) => (
              <Field key={m.key} label={m.label} hint={m.hint}>
                <Select value={mapping[m.key] ?? ""} onChange={(e) => setMapping({ ...mapping, [m.key]: e.target.value || null })}>
                  {!m.required && <option value="">Not in this file</option>}
                  {info.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                </Select>
              </Field>
            ))}
          </div>
          {mapping.text && (
            <div className="overflow-hidden rounded-md border border-line">
              <table className="w-full table-fixed text-xs">
                <thead className="bg-sunken text-left text-muted"><tr><th className="w-2/3 px-3 py-1.5 font-medium">Feedback text</th><th className="px-3 py-1.5 font-medium">Date</th><th className="w-20 px-3 py-1.5 font-medium">Rating</th></tr></thead>
                <tbody>
                  {info.sample.slice(0, 3).map((r, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="truncate px-3 py-1.5">{r[mapping.text as string]}</td>
                      <td className="truncate px-3 py-1.5 text-muted">{mapping.date ? r[mapping.date] : "—"}</td>
                      <td className="px-3 py-1.5 text-muted">{mapping.rating ? r[mapping.rating] : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!mapping.date && <Note tone="warn">Without dates every row counts as today, so trends, release comparisons and forecasts won&apos;t be meaningful.</Note>}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Project name" className="sm:col-span-2"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <div className="flex items-end">
              <Button variant="primary" className="w-full" loading={busy} disabled={!name.trim() || !mapping.text}
                onClick={() => create({ name, source: "csv", upload: { filename: file.name, content: file.content, mapping },
                  start: { max_reviews: 150000, min_history_days: 0 } }, name, "Importing and analysing in the background.")}>
                Create and analyse
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function StoreForm({ onDone }: { onDone: () => void }) {
  const router = useRouter();
  const [query, setQuery] = React.useState("");
  const [country, setCountry] = React.useState("in");
  const [preview, setPreview] = React.useState<PreviewResult | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const [name, setName] = React.useState("");
  const [usePlay, setUsePlay] = React.useState(true);
  const [useApple, setUseApple] = React.useState(true);
  const [maxReviews, setMaxReviews] = React.useState(20000);
  const [history, setHistory] = React.useState(120);

  async function find(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setPreview(null);
    try {
      const p = await api.post<PreviewResult>("/api/projects/preview", { query, country });
      if (p.github) throw new Error("That's a GitHub repository. Use the “GitHub repository” tab.");
      setPreview(p);
      setName(p.play?.title || p.apple?.title || p.name || query);
      setUsePlay(!!p.play);
      setUseApple(!!p.apple);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function create() {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ app_key: string; job_id?: string }>("/api/projects", {
        name,
        key: preview.suggested_key,
        play_id: usePlay ? preview.play_id : null,
        apple_id: useApple ? preview.apple_id : null,
        country,
        website: preview.website,
        icon: preview.play?.icon || preview.apple?.icon,
        start: { max_reviews: maxReviews, min_history_days: history },
      });
      await mutate((k) => Array.isArray(k) && (k[0] === "/api/projects" || k[0] === "/api/jobs"));
      toast.success(`Created ${name}. Collecting reviews in the background.`);
      onDone();
      router.push(`/p/${res.app_key}`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form onSubmit={find} className="flex items-end gap-2">
        <Field label="App name, store link or company website" className="flex-1">
          <Input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. Swiggy, https://play.google.com/store/apps/details?id=…, zomato.com"
          />
        </Field>
        <Field label="Store country" className="w-28">
          <Select value={country} onChange={(e) => setCountry(e.target.value)}>
            {[["in", "India"], ["us", "United States"], ["gb", "United Kingdom"], ["sg", "Singapore"], ["ae", "UAE"], ["au", "Australia"]].map(([v, l]) => (
              <option key={v} value={v}>{l}</option>
            ))}
          </Select>
        </Field>
        <Button type="submit" loading={busy && !preview} disabled={query.trim().length < 2}>
          <Search /> Find app
        </Button>
      </form>

      {error ? <ErrorState error={error} className="mt-4" /> : null}

      {preview && (
        <div className="mt-5 space-y-4 animate-in">
          <p className="text-xs text-muted">Check these are the right listings before collecting.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <ListingCard store="Google Play" listing={preview.play} checked={usePlay} onToggle={setUsePlay} />
            <ListingCard store="App Store" listing={preview.apple} checked={useApple} onToggle={setUseApple} />
          </div>
          {preview.notes.length > 0 && <Note tone="warn">{preview.notes.join(" ")}</Note>}
          {preview.exists && <Note tone="warn">This app already has a project: “{preview.exists}”.</Note>}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Project name" className="sm:col-span-3">
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Maximum reviews" hint="Collection stops here. ~20k takes 10–15 min.">
              <Select value={maxReviews} onChange={(e) => setMaxReviews(Number(e.target.value))}>
                {[5000, 10000, 20000, 40000, 80000].map((n) => <option key={n} value={n}>{num(n)}</option>)}
              </Select>
            </Field>
            <Field label="History to aim for" hint="Busy apps hit the maximum first.">
              <Select value={history} onChange={(e) => setHistory(Number(e.target.value))}>
                {[[90, "3 months"], [120, "4 months"], [180, "6 months"], [365, "1 year"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </Field>
            <div className="flex items-end">
              <Button variant="primary" className="w-full" onClick={create} loading={busy} disabled={!name.trim() || (!usePlay && !useApple) || !!preview.exists}>
                Create and analyse
              </Button>
            </div>
          </div>
          <p className="text-xs text-muted">
            Collection runs in the background: roughly 1 minute per 1,500 reviews, then a few minutes of analysis. Google Play provides deep history;
            the App Store feed only exposes the newest ~500 reviews.
          </p>
        </div>
      )}
    </>
  );
}

function ListingCard({ store, listing, checked, onToggle }: { store: string; listing: Listing | null; checked: boolean; onToggle: (v: boolean) => void }) {
  if (!listing) {
    return (
      <div className="rounded-lg border border-dashed border-line-strong px-3 py-3 text-xs text-muted">
        <p className="font-medium text-ink-2">{store}</p>
        <p className="mt-1">No confident match found.</p>
      </div>
    );
  }
  return (
    <button
      type="button"
      onClick={() => onToggle(!checked)}
      className={cn("flex gap-3 rounded-lg border px-3 py-3 text-left transition-colors", checked ? "border-accent bg-accent-soft/40" : "border-line-strong opacity-70")}
      aria-pressed={checked}
    >
      <ProjectIcon name={listing.title || "?"} icon={listing.icon} size={40} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted">{store}</span>
          <span className={cn("grid size-4 place-items-center rounded border", checked ? "border-accent bg-accent text-white" : "border-line-strong")}>
            {checked && <Check className="size-3" />}
          </span>
        </div>
        <p className="truncate font-medium">{listing.title}</p>
        <p className="truncate text-xs text-muted">{listing.developer}</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-2">
          {listing.score != null && (
            <span className="num inline-flex items-center gap-0.5"><Star className="size-3 fill-current text-warn" />{fixed(listing.score, 1)}</span>
          )}
          {listing.ratings != null && <span className="num text-muted">{num(listing.ratings)} ratings</span>}
          {listing.installs && <span className="text-muted">{listing.installs}</span>}
          <Badge tone={listing.confidence >= 0.8 ? "good" : "warn"}>match {Math.round(listing.confidence * 100)}%</Badge>
        </div>
      </div>
    </button>
  );
}
