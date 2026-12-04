"use client";

import { usePathname, useRouter } from "next/navigation";
import * as React from "react";
import { api, getToken, setToken } from "./api";
import type { User } from "./types";

interface SessionValue {
  user: User | null;
  workspace: string;
  ready: boolean;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
  refresh: () => Promise<void>;
  can: (role: "editor" | "owner") => boolean;
}

const Ctx = React.createContext<SessionValue | null>(null);
const RANK = { viewer: 0, editor: 1, owner: 2 } as const;

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<User | null>(null);
  const [workspace, setWorkspace] = React.useState("Workspace");
  const [ready, setReady] = React.useState(false);

  const refresh = React.useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setReady(true);
      return;
    }
    try {
      const me = await api.get<{ user: User; workspace: string }>("/api/auth/me");
      setUser(me.user);
      setWorkspace(me.workspace);
    } catch {
      setUser(null);
    } finally {
      setReady(true);
    }
  }, []);

  React.useEffect(() => {
    refresh();
    const on = () => refresh();
    window.addEventListener("basis:auth", on);
    return () => window.removeEventListener("basis:auth", on);
  }, [refresh]);

  const value: SessionValue = {
    user,
    workspace,
    ready,
    signIn: async (token) => {
      setToken(token);
      await refresh();
    },
    signOut: () => {
      setToken(null);
      setUser(null);
    },
    refresh,
    can: (role) => !!user && RANK[user.role] >= RANK[role],
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession() {
  const v = React.useContext(Ctx);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}

/** Sends signed-out visitors to /login (or /signup when the workspace has no owner yet). */
export function RequireSession({ children }: { children: React.ReactNode }) {
  const { user, ready } = useSession();
  const router = useRouter();
  const path = usePathname();
  React.useEffect(() => {
    if (!ready || user) return;
    api
      .get<{ needs_setup: boolean }>("/api/health")
      .then((h) => router.replace(h.needs_setup ? "/signup" : `/login?next=${encodeURIComponent(path)}`))
      .catch(() => router.replace(`/login?next=${encodeURIComponent(path)}`));
  }, [ready, user, router, path]);
  if (!ready || !user) {
    return <div className="grid h-dvh place-items-center text-sm text-muted">Loading workspace…</div>;
  }
  return <>{children}</>;
}
