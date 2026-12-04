"use client";

import * as React from "react";
import type { Project } from "@/lib/types";

export const ProjectCtx = React.createContext<{ project: Project; reload: () => void } | null>(null);

export function useProject() {
  const v = React.useContext(ProjectCtx);
  if (!v) throw new Error("useProject outside a project page");
  return v;
}
