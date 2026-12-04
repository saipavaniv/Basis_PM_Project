/**
 * Typed client for the Basis API. Every request carries the session token; a 401 signs the user out.
 * SWR hooks are thin wrappers so every screen shares the same cache and loading/error behaviour.
 */
"use client";

import useSWR, { type SWRConfiguration } from "swr";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "basis.token";

/*
 * Hosted on Vercel with the API on the owner's computer behind a Cloudflare quick tunnel, the API's address
 * changes whenever the tunnel restarts. The start script publishes the current address to a small JSON file
 * (NEXT_PUBLIC_BACKEND_DISCOVERY); the app reads it, caches it for 10 minutes and re-reads it if the API stops
 * answering. Without that setting, NEXT_PUBLIC_API_URL is used as before.
 */
const DISCOVERY = process.env.NEXT_PUBLIC_BACKEND_DISCOVERY || "";
const DISCOVERY_KEY = "basis.api-url";
let discovered: { url: string | null; at: number } | null = null;

export class BackendOffline extends Error {}

async function discover(force = false): Promise<string> {
  const now = Date.now();
  if (!force && discovered && now - discovered.at < 10 * 60_000 && discovered.url) return discovered.url;
  if (!force && !discovered) {
    try {
      const c = JSON.parse(sessionStorage.getItem(DISCOVERY_KEY) || "null");
      if (c?.url && now - c.at < 10 * 60_000) {
        discovered = c;
        return c.url;
      }
    } catch { /* storage blocked */ }
  }
  let info: { url?: string | null; online?: boolean } | null = null;
  for (const src of DISCOVERY.split(",").map((x) => x.trim()).filter(Boolean)) {
    try {
      const r = await fetch(src + (src.includes("?") ? "&" : "?") + "t=" + Math.floor(now / 60_000), {
        headers: src.includes("api.github.com") ? { Accept: "application/vnd.github.raw+json" } : {},
        cache: "no-store",
      });
      if (r.ok) {
        info = await r.json();
        break;
      }
    } catch { /* try the next source */ }
  }
  if (!info?.url || info.online === false) {
    discovered = { url: null, at: now };
    throw new BackendOffline("Basis is offline right now. Its backend runs on its creator's computer, which is switched off or asleep. Try again a little later.");
  }
  discovered = { url: info.url.replace(/\/$/, ""), at: now };
  try { sessionStorage.setItem(DISCOVERY_KEY, JSON.stringify(discovered)); } catch { /* fine */ }
  return discovered.url!;
}

/** Base URL of the API: fixed, or discovered at runtime when hosted with a tunnel. */
export async function apiBase(force = false): Promise<string> {
  return DISCOVERY ? discover(force) : API_URL;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* private mode: the session lasts for this tab only */
  }
  window.dispatchEvent(new Event("basis:auth"));
}

type Query = Record<string, string | number | boolean | null | undefined | (string | number)[]>;

export function url(path: string, query?: Query, base: string = API_URL) {
  const u = new URL(base + path);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v === null || v === undefined || v === "") continue;
      if (Array.isArray(v)) v.forEach((x) => u.searchParams.append(k, String(x)));
      else u.searchParams.set(k, String(v));
    }
  }
  return u.toString();
}

async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response | null = null;
  const init = { method, headers, body: body === undefined ? undefined : JSON.stringify(body) };
  for (let attempt = 0; attempt < 2 && !res; attempt++) {
    let base: string;
    try {
      base = await apiBase(attempt > 0);
    } catch (e) {
      throw new ApiError(0, (e as Error).message);
    }
    try {
      res = await fetch(url(path, query, base), init);
    } catch {
      if (!DISCOVERY || attempt > 0) {
        throw new ApiError(0, DISCOVERY
          ? "Basis is offline right now. Its backend runs on its creator's computer, which is switched off or asleep. Try again a little later."
          : `Can't reach the Basis API at ${API_URL}. Start it with: python -m basis serve`);
      }
      // the tunnel may have restarted with a new address: look it up again and retry once
    }
  }
  res = res!;
  if (DISCOVERY && (res.status === 530 || res.status === 502 || res.status === 1033)) {
    discovered = null;
    throw new ApiError(0, "Basis is offline right now. Its backend runs on its creator's computer, which is switched off or asleep. Try again a little later.");
  }
  if (res.status === 401 && token) setToken(null);
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    if (ct.includes("json")) {
      const j = await res.json().catch(() => null);
      if (j?.detail) msg = typeof j.detail === "string" ? j.detail : j.detail.map((d: { msg: string; loc?: string[] }) =>
        `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
    }
    throw new ApiError(res.status, msg);
  }
  if (ct.includes("application/pdf") || ct.includes("text/csv")) return (await res.blob()) as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown, query?: Query) => request<T>("POST", path, body ?? {}, query),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  del: <T>(path: string, query?: Query) => request<T>("DELETE", path, undefined, query),
};

/** SWR hook. Pass null to skip. Key includes the query so filters refetch. */
export function useApi<T>(path: string | null, query?: Query, config?: SWRConfiguration<T>) {
  const key = path ? [path, JSON.stringify(query ?? {})] : null;
  return useSWR<T>(key, () => api.get<T>(path as string, query), { revalidateOnFocus: false, ...config });
}

export async function downloadBlob(blob: Blob, filename: string) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
