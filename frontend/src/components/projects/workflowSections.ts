import type { WorkflowStage } from "@/types/api";

export type WorkspaceSectionId =
  | "review"
  | "analysis"
  | "scoring"
  | "feedback"
  | "jobs"
  | "rewrite"
  | "export"
  | "evaluation";

export interface WorkspaceSectionDef {
  id: WorkspaceSectionId;
  label: string;
  stageKey: WorkflowStage;
  optional?: boolean;
  nextCta?: string;
}

export const WORKSPACE_SECTIONS: readonly WorkspaceSectionDef[] = [
  { id: "review", label: "Review & Parse", stageKey: "parsed", nextCta: "Continue to Analysis" },
  { id: "analysis", label: "Analysis", stageKey: "analyzed", nextCta: "Continue to Score" },
  { id: "scoring", label: "Score", stageKey: "scored", nextCta: "Continue to Feedback" },
  { id: "feedback", label: "Feedback", stageKey: "feedback", nextCta: "Continue to Job Match" },
  {
    id: "jobs",
    label: "Job Match",
    stageKey: "jd_matched",
    optional: true,
    nextCta: "Continue to Rewrite",
  },
  { id: "rewrite", label: "Rewrite", stageKey: "rewritten", nextCta: "Continue to Export PDF" },
  { id: "export", label: "Export PDF", stageKey: "exported", nextCta: "Continue to Final Eval" },
  { id: "evaluation", label: "Final Eval", stageKey: "evaluated" },
];

const STAGE_TO_SECTION: Partial<Record<WorkflowStage, WorkspaceSectionId>> = {
  uploaded: "review",
  parsed: "review",
  analyzed: "analysis",
  scored: "scoring",
  feedback: "feedback",
  jd_matched: "jobs",
  rewritten: "rewrite",
  exported: "export",
  evaluated: "evaluation",
};

export function sectionForStage(stage: WorkflowStage): WorkspaceSectionId | null {
  return STAGE_TO_SECTION[stage] ?? null;
}

export function defaultSectionForStage(stage: WorkflowStage): WorkspaceSectionId {
  return STAGE_TO_SECTION[stage] ?? "review";
}
