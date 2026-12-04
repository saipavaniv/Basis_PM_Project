"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { Session } from "@/lib/types";

export function SignupForm({ invite, submitLabel }: { invite?: string; submitLabel: string }) {
  const { signIn } = useSession();
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await api.post<Session>("/api/auth/signup", { name, email, password, invite });
      await signIn(s.token);
      router.replace("/");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label="Your name">
        <Input required autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} autoFocus />
      </Field>
      <Field label="Work email">
        <Input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="Password" hint="At least 10 characters. A short phrase of unrelated words is strong and easy to remember.">
        <Input type="password" required minLength={10} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      {error ? <ErrorState error={error} /> : null}
      <Button variant="primary" size="lg" className="w-full" loading={busy} type="submit">
        {submitLabel}
      </Button>
    </form>
  );
}
