import * as React from "react";
import { Award, CheckCircle2, ClipboardCheck, ShieldAlert, TrendingUp, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { cn } from "@/lib/utils";
import type { CategoryScore, ResumeScore } from "@/types/api";

interface ScoringDashboardProps {
  score: ResumeScore | null;
  running: boolean;
  onRunScoring: () => void;
}

type ReviewerTab = "ats_specialist" | "technical_recruiter" | "hiring_manager";

const REVIEWER_TABS: { value: ReviewerTab; label: string }[] = [
  { value: "ats_specialist", label: "ATS Specialist" },
  { value: "technical_recruiter", label: "Technical Recruiter" },
  { value: "hiring_manager", label: "Hiring Manager" },
];

const RING_RADIUS = 62;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS;

function getScoreBand(total: number): {
  label: string;
  variant: "success" | "warning" | "destructive";
  ringClass: string;
} {
  if (total >= 80) {
    return {
      label: "Competitive",
      variant: "success",
      ringClass: "text-emerald-500 dark:text-emerald-400",
    };
  }
  if (total >= 60) {
    return {
      label: "Solid Foundation",
      variant: "warning",
      ringClass: "text-amber-500 dark:text-amber-400",
    };
  }
  return {
    label: "Needs Major Work",
    variant: "destructive",
    ringClass: "text-destructive",
  };
}

export function ScoringDashboard({ score, running, onRunScoring }: ScoringDashboardProps) {
  const [selectedCategoryKey, setSelectedCategoryKey] = React.useState<string>("ats_compatibility");
  const [activeReviewer, setActiveReviewer] = React.useState<ReviewerTab>("ats_specialist");

  const report = score?.report;
  const selectedCategory: CategoryScore | undefined = React.useMemo(() => {
    if (!report?.categories.length) return undefined;
    return report.categories.find((c) => c.key === selectedCategoryKey) ?? report.categories[0];
  }, [report, selectedCategoryKey]);

  const band = report ? getScoreBand(report.overall_score) : null;
  const activePerspective = report?.reviewer_perspectives[activeReviewer];
  const clampedScore = report ? Math.max(0, Math.min(100, report.overall_score)) : 0;
  const dashOffset = RING_CIRCUMFERENCE * (1 - clampedScore / 100);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Award className="h-4 w-4 text-primary" />
              Resume Critic & 100-Point Score
            </CardTitle>
            <CardDescription className="mt-1">
              Hybrid deterministic + multi-persona critique across 9 weighted categories.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            {score?.is_stale ? <Badge variant="warning">Stale — Re-score Recommended</Badge> : null}
            <Button onClick={onRunScoring} disabled={running}>
              <ClipboardCheck className="h-4 w-4" />
              {running ? "Scoring..." : score ? "Re-run Critic Score" : "Generate Critic Score"}
            </Button>
          </div>
        </CardHeader>
      </Card>

      {score && report ? (
        <>
          {/* Overall Apple Radial Ring Gauge + Category Breakdown */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="flex flex-col justify-between">
              <CardHeader>
                <CardTitle className="text-base">Overall Resume Score</CardTitle>
                <CardDescription>Sum of all 9 canonical rubric categories</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col items-center justify-center py-6">
                <div
                  role="progressbar"
                  aria-label="Overall resume score"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={report.overall_score}
                  className="glass-subtle relative flex h-40 w-40 items-center justify-center rounded-full"
                >
                  <svg
                    viewBox="0 0 144 144"
                    aria-hidden="true"
                    className="h-full w-full -rotate-90"
                  >
                    <circle
                      cx="72"
                      cy="72"
                      r={RING_RADIUS}
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="10"
                      className="text-foreground/[0.08]"
                    />
                    <circle
                      cx="72"
                      cy="72"
                      r={RING_RADIUS}
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="10"
                      strokeLinecap="round"
                      strokeDasharray={RING_CIRCUMFERENCE}
                      strokeDashoffset={dashOffset}
                      className={cn(
                        "transition-[stroke-dashoffset] duration-700 ease-apple-spring",
                        band?.ringClass ?? "text-primary"
                      )}
                    />
                  </svg>
                  <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                    <span className="font-mono text-4xl font-bold tabular-nums text-foreground">
                      {report.overall_score}
                    </span>
                    <span className="text-xs font-medium text-muted-foreground">/ 100</span>
                  </div>
                </div>
                {band ? (
                  <Badge variant={band.variant} className="mt-5">
                    {band.label}
                  </Badge>
                ) : null}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-base">Category Breakdown</CardTitle>
                <CardDescription>
                  Click any category to inspect deterministic vs. AI evidence and recommendations.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {report.categories.map((cat) => {
                  const pct = Math.round((cat.score / cat.max_score) * 100);
                  const isSelected = selectedCategory?.key === cat.key;
                  return (
                    <button
                      key={cat.key}
                      type="button"
                      onClick={() => setSelectedCategoryKey(cat.key)}
                      className={cn(
                        "w-full rounded-2xl border p-3 text-left transition-[transform,background-color,border-color,box-shadow] duration-200 ease-apple-spring active:scale-[0.995]",
                        isSelected
                          ? "border-primary/50 bg-primary/[0.08] shadow-[inset_0_1px_0_rgba(255,255,255,0.55)] dark:bg-primary/15 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                          : "glass-subtle border-border/60 hover:border-primary/30 hover:bg-white/75 dark:hover:bg-white/[0.08]"
                      )}
                    >
                      <div className="flex items-center justify-between text-xs font-medium">
                        <span className="text-foreground">{cat.name}</span>
                        <span className="font-mono tabular-nums text-muted-foreground">
                          {cat.score} / {cat.max_score} ({pct}%)
                        </span>
                      </div>
                      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-secondary/90">
                        <div
                          className="h-full rounded-full bg-primary transition-[width] duration-500 ease-apple-spring"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </button>
                  );
                })}
              </CardContent>
            </Card>
          </div>

          {/* Selected Category Inspector & Reviewer Perspectives */}
          <div className="grid gap-6 lg:grid-cols-2">
            {selectedCategory ? (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-base">{selectedCategory.name}</CardTitle>
                    <div className="flex gap-1.5">
                      {selectedCategory.deterministic_score > 0 ? (
                        <Badge variant="outline">
                          Deterministic: {selectedCategory.deterministic_score}
                        </Badge>
                      ) : null}
                      <Badge variant="secondary">AI: {selectedCategory.ai_score}</Badge>
                      <Badge>
                        {selectedCategory.score} / {selectedCategory.max_score}
                      </Badge>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <p className="text-sm leading-relaxed text-foreground">{selectedCategory.reason}</p>
                  {selectedCategory.evidence.length > 0 ? (
                    <div>
                      <p className="font-semibold text-foreground">Evidence</p>
                      <ul className="mt-1 list-disc space-y-1 pl-4 text-muted-foreground">
                        {selectedCategory.evidence.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {selectedCategory.recommendations.length > 0 ? (
                    <div>
                      <p className="font-semibold text-primary">Recommendations</p>
                      <ul className="mt-1 list-disc space-y-1 pl-4 text-foreground">
                        {selectedCategory.recommendations.map((rec, idx) => (
                          <li key={idx}>{rec}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Users className="h-4 w-4 text-primary" />
                  Reviewer Perspectives
                </CardTitle>
                <div className="pt-2">
                  <SegmentedControl
                    options={REVIEWER_TABS}
                    value={activeReviewer}
                    onChange={setActiveReviewer}
                    ariaLabel="Reviewer perspectives"
                    asTabs
                  />
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {activePerspective ? (
                  <div key={activeReviewer} className="space-y-2.5 motion-safe:animate-fade-up">
                    <p className="text-sm leading-relaxed text-foreground">
                      {activePerspective.summary}
                    </p>
                    <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
                      {activePerspective.top_findings.map((finding, idx) => (
                        <li key={idx}>{finding}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          </div>

          {/* Weaknesses, Concerns, Strengths & Priority Improvements */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ShieldAlert className="h-4 w-4 text-destructive" />
                  Critical Weaknesses & Recruiter Concerns
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div>
                  <p className="font-semibold text-foreground">Critical Weaknesses</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-muted-foreground">
                    {report.critical_weaknesses.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold text-foreground">Recruiter Concerns</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-muted-foreground">
                    {report.recruiter_concerns.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Key Strengths
                  </p>
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-muted-foreground">
                    {report.strengths.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <TrendingUp className="h-4 w-4 text-primary" />
                  Priority Improvements
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {report.priority_improvements.map((imp, idx) => (
                  <div
                    key={idx}
                    className="glass-subtle flex items-start justify-between gap-3 rounded-2xl p-3.5"
                  >
                    <div>
                      <p className="font-medium text-foreground">{imp.action}</p>
                      <p className="mt-0.5 text-muted-foreground">
                        Category: {imp.category_key.replace(/_/g, " ")}
                      </p>
                    </div>
                    <Badge
                      variant={imp.priority === "high" ? "destructive" : "secondary"}
                      className="uppercase"
                    >
                      {imp.priority}
                    </Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
