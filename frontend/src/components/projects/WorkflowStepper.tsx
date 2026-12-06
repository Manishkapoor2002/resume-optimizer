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
    <div aria-label="Workflow progress" className="rounded-xl border border-border/85 bg-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <h2 className="font-display text-sm font-semibold text-foreground">
            Optimization Workflow
          </h2>
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            {String(Math.max(currentIndex + 1, 1)).padStart(2, "0")}/{WORKFLOW_STAGES.length}
          </span>
        </div>
        <div className="flex gap-2">
          {isAnalysisStale ? <Badge variant="warning">Analysis Stale</Badge> : null}
          {isScoreStale ? <Badge variant="warning">Score Stale</Badge> : null}
        </div>
      </div>

      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5 lg:grid-cols-10">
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
                "flex flex-col gap-1.5 rounded-lg border p-2.5 text-xs transition-colors",
                isCurrent && "border-primary bg-primary/10 font-medium text-primary",
                isCompleted &&
                  "border-emerald-200 bg-emerald-50/70 text-emerald-800 dark:border-emerald-800/70 dark:bg-emerald-950/40 dark:text-emerald-300",
                !isCurrent && !isCompleted && "border-border/70 bg-muted/40 text-muted-foreground"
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
