import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FinalEvaluationDashboard } from "@/components/evaluation/FinalEvaluationDashboard";
import type { FinalEvaluationItem, GeneratedDocument } from "@/types/api";

const sampleExport: GeneratedDocument = {
  id: "exp-1",
  project_id: "proj-1",
  version_id: "ver-1",
  template_id: "classic_professional",
  page_size: "letter",
  ats_mode: true,
  qa_status: "passed",
  qa_report: null,
  created_at: "2026-12-06T01:00:00Z",
  updated_at: "2026-12-06T01:00:00Z",
};

const sampleEval: FinalEvaluationItem = {
  id: "eval-1",
  project_id: "proj-1",
  version_id: "ver-1",
  version_number: 2,
  overall_score: 89,
  original_overall_score: 68,
  overall_delta: 21,
  category_comparisons: [
    {
      key: "ats_compatibility",
      name: "ATS Compatibility",
      max_score: 15,
      original_score: 10,
      final_score: 15,
      delta: 5,
      original_reason: "Basic headers.",
      final_reason: "Complete linear ATS headers extracted from PDF.",
      final_evidence: ["All core ATS sections detected."],
      final_recommendations: [],
    },
  ],
  final_report: {
    overall_score: 89,
    max_possible_score: 100,
    categories: [],
    reviewer_perspectives: {
      ats_specialist: { summary: "Clean extraction.", top_findings: [] },
      technical_recruiter: { summary: "Clear impact.", top_findings: [] },
      hiring_manager: { summary: "Strong ownership.", top_findings: [] },
    },
    strengths: ["Clear quantified latency improvements."],
    critical_weaknesses: ["Consider tightening one verbose project bullet."],
    recruiter_concerns: [],
    priority_improvements: [],
  },
  pdf_layout_diagnostics: {
    export_id: "exp-1",
    template_id: "classic_professional",
    page_size: "letter",
    qa_status: "passed",
    page_count: 1,
    extraction_method: "pymupdf",
    extracted_char_count: 1450,
    word_recall_ratio: 1,
    fonts_embedded_ok: true,
    clipped_blocks_count: 0,
    overlapping_blocks_count: 0,
    sparse_last_page: false,
    warnings: [],
    errors: [],
  },
  jd_alignment: {
    job_description_id: "job-1",
    job_title: "Staff Backend Engineer",
    company: "Example AI",
    original_alignment_score: 62,
    final_alignment_score: 88,
    delta: 26,
    final_report: {
      overall_alignment_score: 88,
      categories: [],
      requirement_matches: [],
      keyword_placement_suggestions: [],
      experience_prioritization: [],
      genuine_gaps: [],
      skill_confirmations: [],
    },
  },
  disclaimer:
    "A higher rubric score reflects clearer writing, verified evidence, and ATS readability -- it does not guarantee interviews.",
  created_at: "2026-12-06T02:00:00Z",
};

describe("FinalEvaluationDashboard", () => {
  it("renders score deltas, JD alignment delta, separate PDF layout diagnostics, and cycle callbacks", () => {
    const onRunEvaluation = vi.fn();
    const onReturnToRewriting = vi.fn();
    const onAdjustTemplate = vi.fn();

    render(
      <FinalEvaluationDashboard
        exportsList={[sampleExport]}
        evaluations={[sampleEval]}
        busy={false}
        onRunEvaluation={onRunEvaluation}
        onReturnToRewriting={onReturnToRewriting}
        onAdjustTemplate={onAdjustTemplate}
      />
    );

    expect(screen.getByText("+21 vs Original (68/100)")).toBeInTheDocument();
    expect(screen.getByText("+26 vs 62/100")).toBeInTheDocument();
    expect(screen.getByText(/1450 chars extracted/i)).toBeInTheDocument();
    expect(screen.getByText(/Recall: 100\.0%/i)).toBeInTheDocument();
    expect(screen.getByText(/does not guarantee interviews/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Run Final Evaluation" }));
    expect(onRunEvaluation).toHaveBeenCalledWith("exp-1");

    fireEvent.click(screen.getByRole("button", { name: /Return to Rewriting/i }));
    expect(onReturnToRewriting).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Adjust PDF Template/i }));
    expect(onAdjustTemplate).toHaveBeenCalledTimes(1);
  });
});
