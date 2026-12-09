import { AlertCircle, CheckCircle2, Circle } from "lucide-react";
import {
  WORKSPACE_SECTIONS,
  defaultSectionForStage,
  type WorkspaceSectionId,
} from "@/components/projects/workflowSections";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { WorkflowStage } from "@/types/api";

export type PhaseStatusMap = Partial<Record<WorkspaceSectionId, boolean>>;

interface WorkflowStepperProps {
  currentStage: WorkflowStage;
  isAnalysisStale?: boolean;
  isScoreStale?: boolean;
  hasDraftOnly?: boolean;
  rewriteBusy?: boolean;
  activeSection?: WorkspaceSectionId | "upload";
  hasDocument?: boolean;
  completedPhases?: PhaseStatusMap;
  onSelectSection?: (section: WorkspaceSectionId | "upload") => void;
}

export function WorkflowStepper({
  currentStage,
  isAnalysisStale = false,
  isScoreStale = false,
  hasDraftOnly = false,
  rewriteBusy = false,
  activeSection,
  hasDocument = false,
  completedPhases = {},
  onSelectSection,
}: WorkflowStepperProps) {
  const currentPhaseId = defaultSectionForStage(currentStage);
  const currentIndex = WORKSPACE_SECTIONS.findIndex((s) => s.id === currentPhaseId);
  const resolvedActive: WorkspaceSectionId =
    activeSection === "upload" || !activeSection ? currentPhaseId : activeSection;
  const activeIndex = WORKSPACE_SECTIONS.findIndex((s) => s.id === resolvedActive);

  return (
    <nav aria-label="Optimization workflow" className="glass-surface rounded-3xl p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h2 className="font-display text-sm font-semibold text-foreground">
            Resume Workflow
          </h2>
          <span className="glass-subtle rounded-full px-2.5 py-0.5 font-mono text-xs text-muted-foreground tabular-nums">
            Step {String(Math.max(activeIndex + 1, 1)).padStart(2, "0")}/
            {String(WORKSPACE_SECTIONS.length).padStart(2, "0")}
          </span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {isAnalysisStale ? <Badge variant="warning">Analysis Stale</Badge> : null}
          {isScoreStale ? <Badge variant="warning">Score Stale</Badge> : null}
          {hasDraftOnly ? <Badge variant="warning">Draft Needs Approval</Badge> : null}
        </div>
      </div>

      <ol className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-5 sm:overflow-visible sm:pb-0">
        {WORKSPACE_SECTIONS.map((phase, idx) => {
          const isCompleted = completedPhases[phase.id] ?? idx < currentIndex;
          const isCurrent = idx === currentIndex;
          const isViewing = resolvedActive === phase.id;
          const needsAttention =
            (phase.id === "audit" && (isAnalysisStale || isScoreStale)) ||
            (phase.id === "rewrite" && hasDraftOnly);
          const canNavigate = Boolean(
            onSelectSection &&
              (phase.id === "resume" || hasDocument) &&
              !(phase.id === "rewrite" && rewriteBusy)
          );

          const cardClasses = cn(
            "flex h-full min-w-[140px] w-full flex-col gap-1 rounded-2xl border p-3 text-left transition-[transform,background-color,border-color,box-shadow] duration-200 ease-apple-spring sm:min-w-0",
            isViewing &&
              "border-primary bg-primary/[0.12] text-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.65),0_6px_18px_-6px_hsl(var(--primary)/0.38)] ring-2 ring-primary/25 dark:bg-primary/20 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]",
            !isViewing &&
              isCompleted &&
              !needsAttention &&
              "border-emerald-500/25 bg-emerald-500/[0.07] text-emerald-800 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-300",
            !isViewing &&
              needsAttention &&
              "border-amber-500/35 bg-amber-500/[0.08] text-amber-900 dark:border-amber-400/30 dark:bg-amber-500/15 dark:text-amber-200",
            !isViewing &&
              !isCompleted &&
              !needsAttention &&
              isCurrent &&
              "border-primary/40 bg-primary/[0.06] text-primary dark:bg-primary/15",
            !isViewing &&
              !isCompleted &&
              !needsAttention &&
              !isCurrent &&
              "glass-subtle border-border/60 text-muted-foreground",
            canNavigate &&
              "cursor-pointer hover:-translate-y-0.5 hover:border-primary/45 active:scale-[0.98]"
          );

          const inner = (
            <>
              <div className="flex w-full items-center justify-between">
                <span className="font-mono text-[10px] font-semibold tabular-nums opacity-80">
                  {phase.stepNumber}
                </span>
                {needsAttention ? (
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
              </div>
              <span className="truncate text-xs font-semibold text-foreground">
                {phase.label}
              </span>
              <span className="truncate text-[11px] text-muted-foreground">{phase.subtitle}</span>
            </>
          );

          return (
            <li key={phase.id} className="shrink-0 snap-start sm:shrink">
              {canNavigate ? (
                <button
                  type="button"
                  onClick={() => onSelectSection?.(phase.id)}
                  aria-current={isViewing ? "step" : undefined}
                  aria-label={`Open ${phase.label} phase`}
                  className={cardClasses}
                >
                  {inner}
                </button>
              ) : (
                <div
                  aria-current={isViewing ? "step" : undefined}
                  className={cn(cardClasses, !hasDocument && phase.id !== "resume" && "opacity-55")}
                >
                  {inner}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
