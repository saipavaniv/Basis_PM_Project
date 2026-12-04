"use client";

import { NewProjectProvider } from "@/components/shell/new-project";
import { Sidebar } from "@/components/shell/sidebar";
import { StatusBar } from "@/components/shell/statusbar";
import { Topbar } from "@/components/shell/topbar";
import { RequireSession } from "@/lib/session";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireSession>
      <NewProjectProvider>
        <div className="flex h-dvh flex-col">
          <Topbar />
          <div className="flex min-h-0 flex-1">
            <Sidebar />
            <main className="min-w-0 flex-1 overflow-y-auto scroll-thin">{children}</main>
          </div>
          <StatusBar />
        </div>
      </NewProjectProvider>
    </RequireSession>
  );
}
