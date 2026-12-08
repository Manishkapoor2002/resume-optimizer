import type { WorkflowStage } from "@/types/api";

export type WorkspaceSectionId = "resume" | "audit" | "tailor" | "rewrite" | "export";

export type AuditSubTab = "analysis" | "scoring";
export type TailorSubTab = "feedback" | "jobs";

export interface WorkspaceSectionDef {
  id: WorkspaceSectionId;
  stepNumber: string;
  label: string;
  subtitle: string;
  nextCta?: string;
}

export const WORKSPACE_SECTIONS: readonly WorkspaceSectionDef[] = [
  {
    id: "resume",
    stepNumber: "01",
    label: "Resume",
    subtitle: "Upload & edit profile",
    nextCta: "Continue to Audit",
  },
  {
    id: "audit",
    stepNumber: "02",
    label: "Audit",
    subtitle: "Analysis & ATS score",
    nextCta: "Continue to Tailor",
  },
  {
    id: "tailor",
    stepNumber: "03",
    label: "Tailor",
    subtitle: "Feedback & optional JD",
    nextCta: "Continue to Rewrite",
  },
  {
    id: "rewrite",
    stepNumber: "04",
    label: "Rewrite",
    subtitle: "Edit & approve draft",
    nextCta: "Continue to Export",
  },
  {
    id: "export",
    stepNumber: "05",
    label: "Export",
    subtitle: "Templates, PDF & QA",
  },
];

const STAGE_TO_SECTION: Partial<Record<WorkflowStage, WorkspaceSectionId>> = {
  created: "resume",
  uploaded: "resume",
  parsed: "resume",
  analyzed: "audit",
  scored: "audit",
  feedback: "tailor",
  jd_matched: "tailor",
  rewritten: "rewrite",
  exported: "export",
  evaluated: "export",
};

export function sectionForStage(stage: WorkflowStage): WorkspaceSectionId | null {
  return STAGE_TO_SECTION[stage] ?? null;
}

export function defaultSectionForStage(stage: WorkflowStage): WorkspaceSectionId {
  return STAGE_TO_SECTION[stage] ?? "resume";
}
