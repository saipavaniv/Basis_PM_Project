"use client";

import { useParams } from "next/navigation";
import { ErrorState } from "@/components/ui/states";
import { useApi } from "@/lib/api";
import { AuthFrame } from "../../auth-frame";
import { SignupForm } from "../../signup/signup-form";

export default function JoinPage() {
  const { code } = useParams<{ code: string }>();
  const { data, error } = useApi<{ role: string; workspace: string }>(`/api/invites/${code}`);
  return (
    <AuthFrame
      title={data ? `Join ${data.workspace}` : "Join a workspace"}
      subtitle={data ? `You've been invited as ${data.role === "editor" ? "an editor" : "a viewer"}.` : undefined}
    >
      {error ? <ErrorState error={error} /> : <SignupForm invite={code} submitLabel="Join workspace" />}
    </AuthFrame>
  );
}
