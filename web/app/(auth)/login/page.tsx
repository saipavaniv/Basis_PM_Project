"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState, Note } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Session } from "@/lib/types";
import { AuthFrame } from "../auth-frame";

function LoginForm() {
  const { signIn } = useSession();
  const router = useRouter();
  const next = useSearchParams().get("next") || "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const [offline, setOffline] = useState<string | null>(null);
  useEffect(() => {
    api.get("/api/health").then(() => setOffline(null), (e) => {
      if (e instanceof ApiError && e.status === 0) setOffline(e.message);
    });
  }, []);
  const demo = process.env.NEXT_PUBLIC_DEMO_EMAIL && process.env.NEXT_PUBLIC_DEMO_PASSWORD
    ? { email: process.env.NEXT_PUBLIC_DEMO_EMAIL, password: process.env.NEXT_PUBLIC_DEMO_PASSWORD } : null;

  async function submit(e: React.FormEvent | null, creds = { email, password }) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await api.post<Session>("/api/auth/login", creds);
      await signIn(s.token);
      router.replace(next.startsWith("/") ? next : "/");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {offline && <Note tone="warn">{offline}</Note>}
      {demo && !offline && (
        <div className="space-y-3 rounded-lg border border-accent/40 bg-accent-soft/40 p-4">
          <p className="text-sm text-ink-2">Here to look around? The demo account is read-only and already has apps analysed.</p>
          <Button type="button" variant="primary" size="lg" className="w-full" loading={busy} onClick={() => submit(null, demo)}>
            Explore the demo
          </Button>
        </div>
      )}
      <Field label="Email">
        <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
      </Field>
      <Field label="Password" hint={<Link className="text-accent hover:underline" href="/forgot">Forgot password?</Link>}>
        <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      {error ? <ErrorState error={error} /> : null}
      <Button variant="primary" size="lg" className="w-full" loading={busy} type="submit">
        Sign in
      </Button>
      <p className="text-xs text-muted">
        Setting up a new workspace? <Link className="text-accent hover:underline" href="/signup">Create the owner account</Link>
      </p>
    </form>
  );
}

export default function LoginPage() {
  return (
    <AuthFrame title="Sign in to Basis" subtitle="Use the account your workspace owner invited.">
      <Suspense>
        <LoginForm />
      </Suspense>
    </AuthFrame>
  );
}
