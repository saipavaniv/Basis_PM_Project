"use client";

import { Copy, Trash2 } from "lucide-react";
import * as React from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader, Panel, Table, Td, Th } from "@/components/ui/page";
import { LoadingRows } from "@/components/ui/skeleton";
import { api, useApi } from "@/lib/api";
import { ago, date } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Role, User } from "@/lib/types";

interface Workspace { name: string; members: User[]; invites: { code: string; role: Role; expires_at: string; created_at: string }[] }

export default function MembersPage() {
  const { user, can, refresh, signIn, signOut } = useSession();
  const ws = useApi<Workspace>("/api/workspace");
  const [role, setRole] = React.useState<Role>("editor");
  const [name, setName] = React.useState("");
  React.useEffect(() => { if (ws.data) setName(ws.data.name); }, [ws.data]);
  const link = (code: string) => `${window.location.origin}/join/${code}`;

  async function invite() {
    try {
      const inv = await api.post<{ code: string }>("/api/workspace/invites", { role });
      await navigator.clipboard?.writeText(link(inv.code)).catch(() => {});
      toast.success("Invite link created and copied. It works once and expires in 7 days.");
      ws.mutate();
    } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  }
  async function act(fn: () => Promise<unknown>, ok: string) {
    try { await fn(); toast.success(ok); ws.mutate(); } catch (e) { toast.error(e instanceof Error ? e.message : String(e)); }
  }

  return (
    <div className="pb-10">
      <PageHeader title="Members" description="Owners manage people and settings. Editors run analyses, label reviews, test hypotheses and record decisions. Viewers can read everything." />
      <div className="space-y-5 px-6">
        {can("owner") && (
          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Invite someone">
              <div className="flex items-end gap-2">
                <Field label="Role" className="w-36">
                  <Select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                    <option value="editor">Editor</option>
                    <option value="viewer">Viewer</option>
                  </Select>
                </Field>
                <Button variant="primary" onClick={invite}>Create invite link</Button>
              </div>
              <p className="mt-2 text-xs text-muted">Send the link yourself — Basis doesn&apos;t send email.</p>
            </Panel>
            <Panel title="Workspace name">
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); act(() => api.patch("/api/workspace", { name }).then(refresh), "Workspace renamed."); }}>
                <Input value={name} onChange={(e) => setName(e.target.value)} />
                <Button type="submit">Save</Button>
              </form>
            </Panel>
          </div>
        )}
        <SecurityPanel signIn={signIn} signOut={signOut} />
        <Panel title="People" bodyClassName="p-0">
          {!ws.data ? <LoadingRows rows={3} /> : (
            <Table>
              <thead><tr><Th>Name</Th><Th>Email</Th><Th>Role</Th><Th>Joined</Th><Th>Last active</Th><Th /></tr></thead>
              <tbody>
                {ws.data.members.map((m) => (
                  <tr key={m.user_id}>
                    <Td className="font-medium">{m.name}{m.user_id === user?.user_id && <span className="ml-1.5 text-xs font-normal text-muted">(you)</span>}</Td>
                    <Td className="text-xs text-muted">{m.email}</Td>
                    <Td>
                      {can("owner") && m.user_id !== user?.user_id ? (
                        <Select value={m.role} onChange={(e) => act(() => api.patch(`/api/workspace/members/${m.user_id}`, { role: e.target.value }), "Role updated.")} className="h-7 w-28 text-xs">
                          <option value="owner">Owner</option><option value="editor">Editor</option><option value="viewer">Viewer</option>
                        </Select>
                      ) : <Badge tone={m.role === "owner" ? "accent" : "neutral"}>{m.role}</Badge>}
                    </Td>
                    <Td className="text-xs">{date(m.created_at)}</Td>
                    <Td className="text-xs text-muted">{ago(m.last_seen_at)}</Td>
                    <Td align="right">
                      {can("owner") && m.user_id !== user?.user_id && (
                        <Button size="icon" variant="ghost" aria-label={`Remove ${m.name}`} onClick={() => { if (window.confirm(`Remove ${m.name} from the workspace?`)) act(() => api.del(`/api/workspace/members/${m.user_id}`), "Member removed."); }}>
                          <Trash2 />
                        </Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>
        {can("owner") && ws.data && ws.data.invites.length > 0 && (
          <Panel title="Open invites" bodyClassName="p-0">
            <Table>
              <thead><tr><Th>Role</Th><Th>Created</Th><Th>Expires</Th><Th /></tr></thead>
              <tbody>
                {ws.data.invites.map((i) => (
                  <tr key={i.code}>
                    <Td><Badge>{i.role}</Badge></Td>
                    <Td className="text-xs">{ago(i.created_at)}</Td>
                    <Td className="text-xs">{date(i.expires_at)}</Td>
                    <Td align="right">
                      <span className="flex justify-end gap-1">
                        <Button size="sm" variant="ghost" onClick={() => navigator.clipboard?.writeText(link(i.code)).then(() => toast.success("Link copied."))}><Copy /> Copy link</Button>
                        <Button size="sm" variant="ghost" onClick={() => act(() => api.del(`/api/workspace/invites/${i.code}`), "Invite revoked.")}>Revoke</Button>
                      </span>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Panel>
        )}
      </div>
    </div>
  );
}


/** Your own account: change password (signs out other devices) or sign out everywhere. */
function SecurityPanel({ signIn, signOut }: { signIn: (t: string) => Promise<void>; signOut: () => void }) {
  const [current, setCurrent] = React.useState("");
  const [next, setNext] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  async function change(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.post<{ token: string }>("/api/auth/password", { current, new: next });
      await signIn(r.token);
      setCurrent(""); setNext("");
      toast.success("Password changed. Other devices were signed out.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  async function everywhere() {
    try {
      await api.post("/api/auth/logout-all", {});
      toast.success("Signed out of every device.");
      signOut();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : String(err));
    }
  }
  return (
    <Panel title="Your account security">
      <form onSubmit={change} className="flex flex-wrap items-end gap-2">
        <Field label="Current password" hint="To confirm it's you." className="w-56">
          <Input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password" hint="At least 10 characters." className="w-56">
          <Input type="password" autoComplete="new-password" required minLength={10} value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Button type="submit" loading={busy}>Change password</Button>
        <span className="flex-1" />
        <Button type="button" variant="secondary" onClick={everywhere}>Sign out of all devices</Button>
      </form>
    </Panel>
  );
}
