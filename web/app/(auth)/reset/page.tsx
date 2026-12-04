"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Session } from "@/lib/types";
import { AuthFrame } from "../auth-frame";

// The token travels in the URL fragment (#t=...), which browsers never send to any server or put in referrers.
export default function ResetPage() {
  const { signIn } = useSession();
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [who, setWho] = useState<string | null>(null);
  const [invalid, setInvalid] = useState<unknown>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = new URLSearchParams(window.location.hash.slice(1)).get("t");
    if (!t) {
      setInvalid(new Error("This page needs the link from your reset email."));
      return;
    }
    setToken(t);
    history.replaceState(null, "", window.location.pathname);   // keep the token out of history and screenshots
    api.post<{ email: string }>("/api/auth/reset/check", { token: t }).then((r) => setWho(r.email), setInvalid);
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      setError(new Error("The two passwords don't match."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const s = await api.post<Session>("/api/auth/reset", { token, password });
      await signIn(s.token);
      router.replace("/");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (invalid) {
    return (
      <AuthFrame title="This link doesn't work" subtitle="Reset links work once, for 30 minutes, and only the newest one you asked for.">
        <div className="space-y-4">
          <ErrorState error={invalid} />
          <Link href="/forgot" className="text-sm text-accent hover:underline">Send a new link</Link>
        </div>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame title="Set a new password" subtitle={who ? <>For <b className="text-ink">{who}</b>. You&apos;ll be signed out everywhere else.</> : "Checking your link…"}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="New password" hint="At least 10 characters. A few unrelated words works well.">
          <Input type="password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} autoFocus disabled={!who} />
        </Field>
        <Field label="Type it again">
          <Input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} disabled={!who} />
        </Field>
        {error ? <ErrorState error={error} /> : null}
        <Button variant="primary" size="lg" className="w-full" loading={busy} disabled={!who} type="submit">Save and sign in</Button>
      </form>
    </AuthFrame>
  );
}
