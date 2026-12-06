import * as React from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Award,
  BarChart3,
  Briefcase,
  CheckCircle2,
  FileEdit,
  LayoutTemplate,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { FinalEvaluationItem, GeneratedDocument } from "@/types/api";

interface FinalEvaluationDashboardProps {
  exportsList: GeneratedDocument[];
  evaluations: FinalEvaluationItem[];
  busy: boolean;
  onRunEvaluation: (exportId: string) => void;
  onReturnToRewriting: () => void;
  onAdjustTemplate: () => void;
}

function formatDelta(delta: number | null): string {
  if (delta === null) return "N/A";
  if (delta > 0) return `+${delta}`;
  return String(delta);
}

export function FinalEvaluationDashboard({
  exportsList,
  evaluations,
  busy,
  onRunEvaluation,
  onReturnToRewriting,
  onAdjustTemplate,
}: FinalEvaluationDashboardProps) {
  const [selectedExportId, setSelectedExportId] = React.useState<string>(
    exportsList[0]?.id ?? ""
  );
  const [selectedEvalId, setSelectedEvalId] = React.useState<string | null>(
    evaluations[0]?.id ?? null
  );

  React.useEffect(() => {
    if (exportsList.length === 0) {
      setSelectedExportId("");
      return;
    }
    if (!selectedExportId || !exportsList.some((e) => e.id === selectedExportId)) {
      setSelectedExportId(exportsList[0].id);
    }
  }, [exportsList, selectedExportId]);

  React.useEffect(() => {
    if (evaluations.length === 0) {
      setSelectedEvalId(null);
      return;
    }
    if (!selectedEvalId || !evaluations.some((ev) => ev.id === selectedEvalId)) {
      setSelectedEvalId(evaluations[0].id);
    }
  }, [evaluations, selectedEvalId]);

  const activeEval = evaluations.find((ev) => ev.id === selectedEvalId) ?? evaluations[0] ?? null;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Award className="h-4 w-4 text-primary" />
              Final PDF Evaluation & Before/After Comparison
            </CardTitle>
            <CardDescription className="mt-1">
              Extract text from the generated PDF artifact and re-score it using the exact same
              100-point rubric to measure verified improvements.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {exportsList.length > 0 ? (
              <select
                aria-label="Exported PDF to evaluate"
                value={selectedExportId}
                onChange={(e) => setSelectedExportId(e.target.value)}
                className="glass-field h-10 rounded-xl px-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary/20"
              >
                {exportsList.map((exp, idx) => (
                  <option key={exp.id} value={exp.id}>
                    Export #{exportsList.length - idx} ({exp.template_id.replace(/_/g, " ")},{" "}
                    {exp.page_size.toUpperCase()})
                  </option>
                ))}
              </select>
            ) : null}
            <Button
              size="sm"
              disabled={busy || !selectedExportId}
              onClick={() => selectedExportId && onRunEvaluation(selectedExportId)}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy ? "Evaluating PDF..." : "Run Final Evaluation"}
            </Button>
          </div>
        </CardHeader>

        {exportsList.length === 0 ? (
          <CardContent>
            <p className="rounded-md border border-dashed p-4 text-xs text-muted-foreground">
              Generate an approved PDF export above before running final evaluation.
            </p>
          </CardContent>
        ) : evaluations.length > 0 ? (
          <CardContent className="flex flex-wrap items-center gap-2 border-t pt-4">
            <span className="text-xs font-medium text-muted-foreground">Evaluation Cycles:</span>
            {evaluations.map((ev, idx) => (
              <button
                key={ev.id}
                type="button"
                onClick={() => setSelectedEvalId(ev.id)}
                className={cn(
                  "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs transition-colors",
                  activeEval?.id === ev.id
                    ? "border-primary/60 bg-primary/10 font-medium text-primary"
                    : "glass-subtle text-muted-foreground hover:text-foreground"
                )}
              >
                <span>Cycle #{evaluations.length - idx}</span>
                <Badge variant="outline" className="text-[10px]">
                  {ev.overall_score}/100
                </Badge>
              </button>
            ))}
          </CardContent>
        ) : null}
      </Card>

      {activeEval ? (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Overall Score Comparison</CardDescription>
                <CardTitle className="flex items-baseline gap-2 text-2xl">
                  <span>{activeEval.overall_score}/100</span>
                  {activeEval.overall_delta !== null ? (
                    <Badge
                      variant={
                        activeEval.overall_delta > 0
                          ? "success"
                          : activeEval.overall_delta < 0
                            ? "warning"
                            : "secondary"
                      }
                      className="text-xs"
                    >
                      {formatDelta(activeEval.overall_delta)} vs Original (
                      {activeEval.original_overall_score}/100)
                    </Badge>
                  ) : null}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                {activeEval.version_number ? `Evaluated from Draft v${activeEval.version_number}` : ""}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center gap-1.5">
                  <Briefcase className="h-3.5 w-3.5" />
                  Job-Specific Alignment Delta
                </CardDescription>
                <CardTitle className="text-2xl">
                  {activeEval.jd_alignment ? (
                    <div className="flex items-baseline gap-2">
                      <span>{activeEval.jd_alignment.final_alignment_score}/100</span>
                      {activeEval.jd_alignment.delta !== null ? (
                        <Badge
                          variant={activeEval.jd_alignment.delta >= 0 ? "success" : "warning"}
                        >
                          {formatDelta(activeEval.jd_alignment.delta)} vs{" "}
                          {activeEval.jd_alignment.original_alignment_score}/100
                        </Badge>
                      ) : null}
                    </div>
                  ) : (
                    <span className="text-sm font-normal text-muted-foreground">
                      General Resume (No JD Linked)
                    </span>
                  )}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                {activeEval.jd_alignment
                  ? `${activeEval.jd_alignment.job_title}${
                      activeEval.jd_alignment.company ? ` @ ${activeEval.jd_alignment.company}` : ""
                    }`
                  : "Optional JD alignment delta computes automatically when evaluating a JD-tailored version."}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>PDF Layout & Extraction Health</CardDescription>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Badge
                    variant={
                      activeEval.pdf_layout_diagnostics.qa_status === "passed"
                        ? "success"
                        : activeEval.pdf_layout_diagnostics.qa_status === "warn"
                          ? "warning"
                          : "destructive"
                    }
                    className="uppercase"
                  >
                    {activeEval.pdf_layout_diagnostics.qa_status}
                  </Badge>
                  <span className="text-xs font-normal text-muted-foreground">
                    {activeEval.pdf_layout_diagnostics.page_count} page(s) •{" "}
                    {activeEval.pdf_layout_diagnostics.extracted_char_count} chars extracted
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 text-xs text-muted-foreground">
                <p>
                  Template: {activeEval.pdf_layout_diagnostics.template_id.replace(/_/g, " ")} (
                  {activeEval.pdf_layout_diagnostics.page_size.toUpperCase()})
                </p>
                <p>
                  Clipped blocks: {activeEval.pdf_layout_diagnostics.clipped_blocks_count} •
                  Overlaps: {activeEval.pdf_layout_diagnostics.overlapping_blocks_count}
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <BarChart3 className="h-4 w-4 text-primary" />
                Category-by-Category Comparison (Original vs Final PDF)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-3">
                {activeEval.category_comparisons.map((cat) => {
                  const origPct =
                    cat.original_score !== null ? (cat.original_score / cat.max_score) * 100 : 0;
                  const finalPct = (cat.final_score / cat.max_score) * 100;
                  return (
                    <div key={cat.key} className="space-y-1.5 rounded-md border p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-foreground">{cat.name}</span>
                        <div className="flex items-center gap-2">
                          <span className="text-muted-foreground">
                            Orig: {cat.original_score ?? "—"} / {cat.max_score}
                          </span>
                          <span className="font-semibold text-foreground">
                            Final: {cat.final_score} / {cat.max_score}
                          </span>
                          {cat.delta !== null ? (
                            <Badge
                              variant={
                                cat.delta > 0 ? "success" : cat.delta < 0 ? "warning" : "secondary"
                              }
                            >
                              {formatDelta(cat.delta)}
                            </Badge>
                          ) : null}
                        </div>
                      </div>
                      <div className="space-y-1.5">
                        {cat.original_score !== null ? (
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary/80">
                            <div
                              className="h-full rounded-full bg-slate-400 transition-[width] duration-500 ease-apple-spring"
                              style={{ width: `${origPct}%` }}
                            />
                          </div>
                        ) : null}
                        <div className="h-2 w-full overflow-hidden rounded-full bg-secondary/90">
                          <div
                            className="h-full rounded-full bg-primary transition-[width] duration-500 ease-apple-spring"
                            style={{ width: `${finalPct}%` }}
                          />
                        </div>
                      </div>
                      <p className="text-muted-foreground">{cat.final_reason}</p>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Remaining Content Feedback & Recommendations
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {activeEval.final_report.strengths.length > 0 ? (
                  <div>
                    <p className="mb-1 font-semibold text-emerald-800">Verified Strengths</p>
                    <ul className="space-y-1 pl-4 text-muted-foreground">
                      {activeEval.final_report.strengths.map((s, idx) => (
                        <li key={idx} className="list-disc">
                          {s}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {activeEval.final_report.critical_weaknesses.length > 0 ? (
                  <div>
                    <p className="mb-1 font-semibold text-amber-800">Remaining Weaknesses</p>
                    <ul className="space-y-1 pl-4 text-muted-foreground">
                      {activeEval.final_report.critical_weaknesses.map((w, idx) => (
                        <li key={idx} className="list-disc">
                          {w}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {activeEval.final_report.priority_improvements.length > 0 ? (
                  <div>
                    <p className="mb-1 font-semibold text-foreground">Next Content Actions</p>
                    <ul className="space-y-1 pl-4 text-muted-foreground">
                      {activeEval.final_report.priority_improvements.map((imp, idx) => (
                        <li key={idx} className="list-disc">
                          <span className="font-medium uppercase">[{imp.priority}]</span>{" "}
                          {imp.action}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  PDF Layout & Formatting Diagnostics (Separate from Content)
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex flex-wrap gap-2">
                  <Badge variant="outline">
                    Method: {activeEval.pdf_layout_diagnostics.extraction_method}
                  </Badge>
                  {activeEval.pdf_layout_diagnostics.word_recall_ratio !== null ? (
                    <Badge variant="outline">
                      Recall: {(activeEval.pdf_layout_diagnostics.word_recall_ratio * 100).toFixed(1)}%
                    </Badge>
                  ) : null}
                  <Badge variant="outline">
                    Sparse Last Page:{" "}
                    {activeEval.pdf_layout_diagnostics.sparse_last_page ? "Yes" : "No"}
                  </Badge>
                </div>

                {activeEval.pdf_layout_diagnostics.warnings.length === 0 &&
                activeEval.pdf_layout_diagnostics.errors.length === 0 ? (
                  <p className="flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    No PDF layout, clipping, or extraction defects detected.
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {activeEval.pdf_layout_diagnostics.warnings.map((w, idx) => (
                      <p key={idx} className="flex items-start gap-1.5 text-amber-800 dark:text-amber-300">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
                        <span>{w}</span>
                      </p>
                    ))}
                    {activeEval.pdf_layout_diagnostics.errors.map((err, idx) => (
                      <p key={idx} className="text-destructive">
                        {err}
                      </p>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2 border-t pt-3">
                  <Button size="sm" variant="outline" onClick={onReturnToRewriting}>
                    <FileEdit className="h-3.5 w-3.5" />
                    Return to Rewriting (Phase 7)
                    <ArrowUpRight className="h-3 w-3" />
                  </Button>
                  <Button size="sm" variant="outline" onClick={onAdjustTemplate}>
                    <LayoutTemplate className="h-3.5 w-3.5" />
                    Adjust PDF Template (Phase 8)
                    <ArrowUpRight className="h-3 w-3" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>

          <p
            role="note"
            className="glass-subtle rounded-2xl px-4 py-3 text-xs leading-relaxed text-muted-foreground"
          >
            <strong>Note:</strong> {activeEval.disclaimer}
          </p>
        </>
      ) : null}
    </div>
  );
}
