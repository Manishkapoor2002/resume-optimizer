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
    <div aria-label="Workflow progress" className="rounded-lg border bg-card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-foreground">Optimization Workflow</h2>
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
                "flex flex-col gap-1 rounded-md border p-2 text-xs",
                isCurrent && "border-primary bg-primary/5 font-medium text-primary",
                isCompleted && "border-emerald-200 bg-emerald-50/70 text-emerald-800",
                !isCurrent && !isCompleted && "border-border bg-muted/40 text-muted-foreground"
              )}
            >
              <div className="flex items-center justify-between">
                {isStale ? (
                  <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
                ) : isCompleted ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                ) : (
                  <Circle className={cn("h-3.5 w-3.5", isCurrent && "fill-primary text-primary")} />
                )}
                <span className="text-[10px] opacity-70">{idx + 1}</span>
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
