import * as React from "react";
import { Award, CheckCircle2, ClipboardCheck, ShieldAlert, TrendingUp, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { CategoryScore, ResumeScore } from "@/types/api";

interface ScoringDashboardProps {
  score: ResumeScore | null;
  running: boolean;
  onRunScoring: () => void;
}

type ReviewerTab = "ats_specialist" | "technical_recruiter" | "hiring_manager";

const REVIEWER_TABS: { key: ReviewerTab; label: string }[] = [
  { key: "ats_specialist", label: "ATS Specialist" },
  { key: "technical_recruiter", label: "Technical Recruiter" },
  { key: "hiring_manager", label: "Hiring Manager" },
];

function getScoreBand(total: number): { label: string; variant: "success" | "warning" | "destructive" } {
  if (total >= 80) return { label: "Competitive", variant: "success" };
  if (total >= 60) return { label: "Solid Foundation", variant: "warning" };
  return { label: "Needs Major Work", variant: "destructive" };
}

export function ScoringDashboard({ score, running, onRunScoring }: ScoringDashboardProps) {
  const [selectedCategoryKey, setSelectedCategoryKey] = React.useState<string>("ats_compatibility");
  const [activeReviewer, setActiveReviewer] = React.useState<ReviewerTab>("ats_specialist");

  const report = score?.report;
  const selectedCategory: CategoryScore | undefined = React.useMemo(() => {
    if (!report?.categories.length) return undefined;
    return (
      report.categories.find((c) => c.key === selectedCategoryKey) ?? report.categories[0]
    );
  }, [report, selectedCategoryKey]);

  const band = report ? getScoreBand(report.overall_score) : null;
  const activePerspective = report?.reviewer_perspectives[activeReviewer];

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
          {/* Overall Score + Category Breakdown Bar Chart */}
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
                  className="relative flex h-36 w-36 items-center justify-center rounded-full border-8 border-primary/15 bg-card"
                >
                  <div className="text-center">
                    <span className="text-4xl font-bold text-foreground">
                      {report.overall_score}
                    </span>
                    <span className="block text-xs text-muted-foreground">/ 100</span>
                  </div>
                </div>
                {band ? (
                  <Badge variant={band.variant} className="mt-4">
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
                        "w-full rounded-md border p-2.5 text-left transition-colors",
                        isSelected ? "border-primary bg-primary/5" : "hover:bg-muted/40"
                      )}
                    >
                      <div className="flex items-center justify-between text-xs font-medium">
                        <span>{cat.name}</span>
                        <span className="font-mono">
                          {cat.score} / {cat.max_score} ({pct}%)
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-secondary">
                        <div
                          className="h-full bg-primary transition-all"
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
                  <p className="text-sm text-foreground">{selectedCategory.reason}</p>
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
                <div className="mt-2 flex flex-wrap gap-1.5" role="tablist">
                  {REVIEWER_TABS.map((tab) => (
                    <Button
                      key={tab.key}
                      type="button"
                      role="tab"
                      aria-selected={activeReviewer === tab.key}
                      size="sm"
                      variant={activeReviewer === tab.key ? "default" : "outline"}
                      onClick={() => setActiveReviewer(tab.key)}
                    >
                      {tab.label}
                    </Button>
                  ))}
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {activePerspective ? (
                  <>
                    <p className="text-sm text-foreground">{activePerspective.summary}</p>
                    <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
                      {activePerspective.top_findings.map((finding, idx) => (
                        <li key={idx}>{finding}</li>
                      ))}
                    </ul>
                  </>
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
                  <p className="flex items-center gap-1 font-semibold text-emerald-700">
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
                    className="flex items-start justify-between gap-3 rounded-md border p-3"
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
