import { AlertCircle, CheckCircle2, Circle } from "lucide-react";
import {
  sectionForStage,
  type WorkspaceSectionId,
} from "@/components/projects/workflowSections";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { WorkflowStage } from "@/types/api";

interface StageDefinition {
  key: WorkflowStage;
  label: string;
  optional?: boolean;
}

const WORKFLOW_STAGES: StageDefinition[] = [
  { key: "created", label: "Project" },
  { key: "uploaded", label: "Upload" },
  { key: "parsed", label: "Parse" },
  { key: "analyzed", label: "Analyze" },
  { key: "scored", label: "Score" },
  { key: "feedback", label: "Feedback" },
  { key: "jd_matched", label: "JD Match", optional: true },
  { key: "rewritten", label: "Rewrite" },
  { key: "exported", label: "Export PDF" },
  { key: "evaluated", label: "Final Eval" },
];

interface WorkflowStepperProps {
  currentStage: WorkflowStage;
  isAnalysisStale?: boolean;
  isScoreStale?: boolean;
  activeSection?: WorkspaceSectionId | "upload";
  hasDocument?: boolean;
  onSelectSection?: (section: WorkspaceSectionId | "upload") => void;
}

export function WorkflowStepper({
  currentStage,
  isAnalysisStale = false,
  isScoreStale = false,
  activeSection,
  hasDocument = false,
  onSelectSection,
}: WorkflowStepperProps) {
  const currentIndex = WORKFLOW_STAGES.findIndex((stage) => stage.key === currentStage);

  const targetForStage = (stageKey: WorkflowStage): WorkspaceSectionId | "upload" | null => {
    if (!onSelectSection || !hasDocument) return null;
    if (stageKey === "uploaded") return "upload";
    if (stageKey === "created") return null;
    return sectionForStage(stageKey);
  };

  return (
    <div aria-label="Workflow progress" className="glass-surface rounded-3xl p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <h2 className="font-display text-sm font-semibold text-foreground">
            Optimization Workflow
          </h2>
          <span className="glass-subtle rounded-full px-2.5 py-0.5 font-mono text-xs text-muted-foreground tabular-nums">
            {String(Math.max(currentIndex + 1, 1)).padStart(2, "0")}/{WORKFLOW_STAGES.length}
          </span>
        </div>
        <div className="flex gap-2">
          {isAnalysisStale ? <Badge variant="warning">Analysis Stale</Badge> : null}
          {isScoreStale ? <Badge variant="warning">Score Stale</Badge> : null}
        </div>
      </div>

      <ol className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-5 sm:overflow-visible sm:pb-0 lg:grid-cols-10">
        {WORKFLOW_STAGES.map((stage, idx) => {
          const isCompleted = idx < currentIndex;
          const isCurrent = idx === currentIndex;
          const isStale =
            (stage.key === "analyzed" && isAnalysisStale) ||
            (stage.key === "scored" && isScoreStale);
          const targetSection = targetForStage(stage.key);
          const isViewing = targetSection !== null && activeSection === targetSection;

          const cardClasses = cn(
            "flex h-full w-full flex-col gap-1.5 rounded-2xl border p-2.5 text-left text-xs transition-[transform,background-color,border-color,box-shadow] duration-200 ease-apple-spring",
            isViewing &&
              "border-primary bg-primary/[0.12] font-medium text-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.65),0_6px_18px_-6px_hsl(var(--primary)/0.4)] ring-2 ring-primary/25 dark:bg-primary/20 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]",
            !isViewing &&
              isCurrent &&
              "border-primary/45 bg-primary/[0.08] font-medium text-primary dark:bg-primary/15",
            !isViewing &&
              isCompleted &&
              "border-emerald-500/25 bg-emerald-500/[0.08] text-emerald-800 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-300",
            !isViewing &&
              !isCurrent &&
              !isCompleted &&
              "glass-subtle border-border/60 text-muted-foreground",
            targetSection !== null &&
              "cursor-pointer hover:-translate-y-0.5 hover:border-primary/45 active:scale-[0.98]"
          );

          const inner = (
            <>
              <div className="flex w-full items-center justify-between">
                {isStale ? (
                  <AlertCircle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                ) : isCompleted ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <Circle
                    className={cn(
                      "h-3.5 w-3.5",
                      (isCurrent || isViewing) && "fill-primary text-primary"
                    )}
                  />
                )}
                <span className="font-mono text-[10px] tabular-nums opacity-75">
                  {String(idx + 1).padStart(2, "0")}
                </span>
              </div>
              <span className="w-full truncate">{stage.label}</span>
              {stage.optional ? (
                <span className="text-[10px] font-normal opacity-75">Optional</span>
              ) : null}
            </>
          );

          return (
            <li key={stage.key} className="flex min-w-[112px] shrink-0 snap-start sm:min-w-0">
              {targetSection ? (
                <button
                  type="button"
                  onClick={() => onSelectSection?.(targetSection)}
                  aria-current={isViewing ? "step" : undefined}
                  aria-label={`Open ${stage.label} section`}
                  className={cardClasses}
                >
                  {inner}
                </button>
              ) : (
                <div className={cardClasses}>{inner}</div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
