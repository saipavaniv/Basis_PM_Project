"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState, Note } from "@/components/ui/states";
import { api } from "@/lib/api";
import { AuthFrame } from "../auth-frame";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState<{ email_configured: boolean } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setSent(await api.post<{ ok: boolean; email_configured: boolean }>("/api/auth/forgot", { email }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <AuthFrame title="Check your email" subtitle={<>If <b className="text-ink">{email}</b> has a Basis account, a link to set a new password is on its way. It works once, for 30 minutes.</>}>
        <div className="space-y-4">
          {!sent.email_configured && (
            <Note tone="warn">
              Email isn&apos;t set up on this Basis server yet, so nothing was sent. The link is in the server&apos;s terminal and in <code>data/outbox</code>. To send real emails, add the SMTP settings to <code>.env</code>.
            </Note>
          )}
          <p className="text-xs text-muted">
            Nothing arrived after a few minutes? Check spam, or <button className="text-accent hover:underline" onClick={() => setSent(null)}>try again</button>.
          </p>
          <Link href="/login" className="text-sm text-accent hover:underline">Back to sign in</Link>
        </div>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame title="Reset your password" subtitle="Enter the email you sign in with and we'll send you a link to set a new password.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email">
          <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
        </Field>
        {error ? <ErrorState error={error} /> : null}
        <Button variant="primary" size="lg" className="w-full" loading={busy} type="submit">Send reset link</Button>
        <p className="text-xs text-muted">
          Remembered it? <Link className="text-accent hover:underline" href="/login">Sign in</Link>
        </p>
      </form>
    </AuthFrame>
  );
}
