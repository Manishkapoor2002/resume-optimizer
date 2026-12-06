import { AlertCircle, CheckCircle2, Circle } from "lucide-react";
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
}

export function WorkflowStepper({
  currentStage,
  isAnalysisStale = false,
  isScoreStale = false,
}: WorkflowStepperProps) {
  const currentIndex = WORKFLOW_STAGES.findIndex((stage) => stage.key === currentStage);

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

      <ol className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 lg:grid-cols-10">
        {WORKFLOW_STAGES.map((stage, idx) => {
          const isCompleted = idx < currentIndex;
          const isCurrent = idx === currentIndex;
          const isStale =
            (stage.key === "analyzed" && isAnalysisStale) ||
            (stage.key === "scored" && isScoreStale);

          return (
            <li
              key={stage.key}
              className={cn(
                "flex flex-col gap-1.5 rounded-2xl border p-2.5 text-xs transition-[transform,background-color,border-color,box-shadow] duration-200 ease-apple-spring",
                isCurrent &&
                  "border-primary/50 bg-primary/[0.1] font-medium text-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.6),0_4px_14px_-6px_hsl(var(--primary)/0.35)] ring-2 ring-primary/15 dark:bg-primary/20 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]",
                isCompleted &&
                  "border-emerald-500/25 bg-emerald-500/[0.08] text-emerald-800 dark:border-emerald-400/25 dark:bg-emerald-500/15 dark:text-emerald-300",
                !isCurrent &&
                  !isCompleted &&
                  "glass-subtle border-border/60 text-muted-foreground"
              )}
            >
              <div className="flex items-center justify-between">
                {isStale ? (
                  <AlertCircle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                ) : isCompleted ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <Circle className={cn("h-3.5 w-3.5", isCurrent && "fill-primary text-primary")} />
                )}
                <span className="font-mono text-[10px] tabular-nums opacity-75">
                  {String(idx + 1).padStart(2, "0")}
                </span>
              </div>
              <span className="truncate">{stage.label}</span>
              {stage.optional ? (
                <span className="text-[10px] font-normal opacity-75">Optional</span>
              ) : null}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
