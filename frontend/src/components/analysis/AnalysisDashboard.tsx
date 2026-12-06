import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Lightbulb,
  Play,
  Sparkles,
  Wrench,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { ResumeAnalysis } from "@/types/api";

interface AnalysisDashboardProps {
  analysis: ResumeAnalysis | null;
  initialTargetRole: string | null;
  initialTargetSeniority: string | null;
  running: boolean;
  onRunAnalysis: (targetRole: string | null, targetSeniority: string | null) => void;
}

export function AnalysisDashboard({
  analysis,
  initialTargetRole,
  initialTargetSeniority,
  running,
  onRunAnalysis,
}: AnalysisDashboardProps) {
  const [targetRole, setTargetRole] = React.useState(initialTargetRole ?? "");
  const [targetSeniority, setTargetSeniority] = React.useState(initialTargetSeniority ?? "");

  React.useEffect(() => {
    setTargetRole(initialTargetRole ?? "");
    setTargetSeniority(initialTargetSeniority ?? "");
  }, [initialTargetRole, initialTargetSeniority]);

  const handleRun = (e: React.FormEvent) => {
    e.preventDefault();
    onRunAnalysis(targetRole.trim() || null, targetSeniority.trim() || null);
  };

  const signals = analysis?.deterministic_signals;
  const report = analysis?.analysis;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" />
                Intelligent Resume Analysis
              </CardTitle>
              <CardDescription className="mt-1">
                Combines deterministic formatting/NLP rules with Senior Resume Analyst reasoning.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              {analysis?.is_stale ? <Badge variant="warning">Stale — Re-run Recommended</Badge> : null}
              {analysis?.model_used ? (
                <Badge variant="outline" className="font-mono text-[11px]">
                  {analysis.model_used}
                </Badge>
              ) : null}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleRun} className="grid gap-3 sm:grid-cols-3">
            <Input
              aria-label="Analysis Target Role"
              placeholder="Target Role (optional, e.g. Backend Engineer)"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
            />
            <Input
              aria-label="Analysis Target Seniority"
              placeholder="Target Seniority (optional, e.g. Senior)"
              value={targetSeniority}
              onChange={(e) => setTargetSeniority(e.target.value)}
            />
            <Button type="submit" disabled={running}>
              <Play className="h-4 w-4" />
              {running ? "Analyzing..." : analysis ? "Re-run Analysis" : "Run Analysis"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {analysis && signals && report ? (
        <>
          {/* Deterministic Metrics Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-muted-foreground">Word Count</p>
                <p className="mt-1 text-2xl font-bold">{signals.word_count}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-muted-foreground">Quantified Bullets</p>
                <p className="mt-1 text-2xl font-bold">
                  {Math.round(signals.quantified_bullet_ratio * 100)}%
                </p>
                <p className="text-xs text-muted-foreground">
                  {signals.quantified_bullet_count}/{signals.total_bullets} bullets
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-muted-foreground">Weak Verb Phrases</p>
                <p className="mt-1 text-2xl font-bold">{signals.weak_verb_matches.length}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-muted-foreground">Date Consistency</p>
                <div className="mt-1.5">
                  <Badge variant={signals.date_format_consistent ? "success" : "warning"}>
                    {signals.date_format_consistent ? "Consistent" : "Mixed Formats"}
                  </Badge>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-muted-foreground">NLP Engine</p>
                <p className="mt-1 text-sm font-semibold">
                  {signals.nlp_mode === "spacy_en_core_web_sm" ? "spaCy Full" : "Regex Fallback"}
                </p>
                <p className="text-xs text-muted-foreground">
                  {signals.passive_voice_bullets.length} passive bullets
                </p>
              </CardContent>
            </Card>
          </div>

          {/* Candidate Overview & Competencies */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-base">Candidate Overview</CardTitle>
                  <Badge variant="secondary" className="capitalize">
                    {report.candidate_profile.inferred_seniority.replace("_", " ")}
                  </Badge>
                </div>
                <CardDescription>{report.candidate_profile.headline}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <p>{report.candidate_profile.positioning_summary}</p>
                <div className="glass-subtle rounded-2xl p-3.5 text-xs">
                  <p className="font-semibold text-foreground">
                    Experience (~{report.experience_summary.total_years_estimate} yrs •{" "}
                    {report.candidate_profile.primary_domain})
                  </p>
                  <p className="mt-1 text-muted-foreground">
                    {report.experience_summary.career_progression_notes}
                  </p>
                </div>
                {report.experience_summary.detected_gaps.length > 0 ? (
                  <div className="space-y-1.5">
                    <p className="text-xs font-semibold text-amber-800 dark:text-amber-300">
                      Detected Timeline Gaps
                    </p>
                    {report.experience_summary.detected_gaps.map((gap, i) => (
                      <p
                        key={i}
                        className="rounded-xl border border-amber-500/25 bg-amber-500/[0.1] p-2.5 text-xs text-amber-900 backdrop-blur-sm dark:border-amber-400/25 dark:bg-amber-400/10 dark:text-amber-200"
                      >
                        {gap.from_date} → {gap.to_date} ({gap.duration_months} mo): {gap.note}
                      </p>
                    ))}
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Wrench className="h-4 w-4 text-primary" />
                  Technical Competencies
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div>
                  <p className="mb-1.5 font-semibold text-foreground">Core Skills</p>
                  <div className="flex flex-wrap gap-1.5">
                    {report.technical_competencies.core_skills.map((s) => (
                      <Badge key={s} variant="secondary">
                        {s}
                      </Badge>
                    ))}
                  </div>
                </div>
                {report.technical_competencies.skills_listed_without_experience_evidence.length >
                0 ? (
                  <div>
                    <p className="mb-1.5 font-semibold text-amber-800 dark:text-amber-300">
                      Listed Without Experience Evidence
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {report.technical_competencies.skills_listed_without_experience_evidence.map(
                        (s) => (
                          <Badge key={s} variant="warning">
                            {s}
                          </Badge>
                        )
                      )}
                    </div>
                  </div>
                ) : null}
                {report.technical_competencies.skills_mentioned_in_experience_only.length > 0 ? (
                  <div>
                    <p className="mb-1.5 font-semibold text-foreground">
                      Used in Experience (Missing from Skills List)
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {report.technical_competencies.skills_mentioned_in_experience_only.map(
                        (s) => (
                          <Badge key={s} variant="outline">
                            {s}
                          </Badge>
                        )
                      )}
                    </div>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          </div>

          {/* Strengths & Weaknesses */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Strengths ({report.strengths.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {report.strengths.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.07] p-3.5 backdrop-blur-sm dark:border-emerald-400/20 dark:bg-emerald-500/[0.1]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-semibold text-foreground">{item.title}</p>
                      <Badge variant="outline" className="text-[10px]">
                        {item.section} • {item.item_id}
                      </Badge>
                    </div>
                    <blockquote className="mt-1.5 border-l-2 border-emerald-400 pl-2 text-xs italic text-muted-foreground">
                      “{item.quote}”
                    </blockquote>
                    <p className="mt-1.5 text-xs text-foreground">{item.explanation}</p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                  Evidence-Based Weaknesses ({report.weaknesses.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {report.weaknesses.map((w) => (
                  <div key={w.id} className="glass-subtle rounded-2xl p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge
                        variant={
                          w.severity === "high"
                            ? "destructive"
                            : w.severity === "medium"
                              ? "warning"
                              : "secondary"
                        }
                        className="uppercase"
                      >
                        {w.severity} • {w.issue_type.replace(/_/g, " ")}
                      </Badge>
                      <span className="text-[11px] text-muted-foreground">
                        {w.section} • {w.item_id}
                      </span>
                    </div>
                    <blockquote className="mt-2 border-l-2 border-amber-400 pl-2 text-xs italic text-muted-foreground">
                      “{w.quote}”
                    </blockquote>
                    <p className="mt-1.5 text-xs font-medium text-foreground">{w.problem}</p>
                    <p className="mt-1 text-xs text-primary">
                      <strong>Recommendation:</strong> {w.recommendation}
                    </p>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          {/* Missing Information & Improvement Opportunities */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <HelpCircle className="h-4 w-4 text-primary" />
                  Missing Information ({report.missing_information.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {report.missing_information.map((m) => (
                  <div key={m.id} className="glass-subtle rounded-2xl p-3.5">
                    <p className="font-semibold text-foreground">{m.missing_detail}</p>
                    {m.quote ? (
                      <p className="mt-1 italic text-muted-foreground">Ref: “{m.quote}”</p>
                    ) : null}
                    <p className="mt-1 text-muted-foreground">{m.why_it_matters}</p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Lightbulb className="h-4 w-4 text-primary" />
                  Improvement Recommendations ({report.improvement_opportunities.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {report.improvement_opportunities.map((opp) => (
                  <div key={opp.id} className="flex items-start justify-between gap-3 rounded-md border p-3">
                    <div>
                      <p className="font-medium text-foreground">{opp.summary}</p>
                      <p className="mt-0.5 text-muted-foreground">Section: {opp.section}</p>
                    </div>
                    <Badge
                      variant={opp.priority === "high" ? "destructive" : "secondary"}
                      className="uppercase"
                    >
                      {opp.priority}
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
