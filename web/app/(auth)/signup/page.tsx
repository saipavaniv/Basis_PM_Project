import Link from "next/link";
import { AuthFrame } from "../auth-frame";
import { SignupForm } from "./signup-form";

export default function SignupPage() {
  return (
    <AuthFrame title="Create your workspace" subtitle="The first account becomes the workspace owner. Everyone else joins with an invite link.">
      <SignupForm submitLabel="Create workspace" />
      <p className="mt-4 text-xs text-muted">
        Already have an account? <Link className="text-accent hover:underline" href="/login">Sign in</Link>
      </p>
    </AuthFrame>
  );
}
