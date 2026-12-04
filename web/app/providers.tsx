"use client";

import { Toaster } from "sonner";
import { SWRConfig } from "swr";
import { TipProvider } from "@/components/ui/tooltip";
import { SessionProvider } from "@/lib/session";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <SWRConfig value={{ shouldRetryOnError: false, keepPreviousData: true }}>
      <SessionProvider>
        <TipProvider>
          {children}
          <Toaster position="bottom-right" toastOptions={{ className: "!text-sm !rounded-md !border-line" }} />
        </TipProvider>
      </SessionProvider>
    </SWRConfig>
  );
}
