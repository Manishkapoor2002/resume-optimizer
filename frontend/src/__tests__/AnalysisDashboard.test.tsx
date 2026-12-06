import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AnalysisDashboard } from "@/components/analysis/AnalysisDashboard";
import type { ResumeAnalysis } from "@/types/api";

const sampleAnalysis: ResumeAnalysis = {
  id: "ana-1",
  project_id: "proj-1",
  document_id: "doc-1",
  model_used: "openai/gpt-4o-mini",
  is_stale: false,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
  deterministic_signals: {
    word_count: 420,
    section_completeness: {
      contact: true,
      summary: true,
      experience: true,
      skills: true,
      education: true,
    },
    total_bullets: 8,
    bullets_per_role: { exp_1: 4 },
    avg_bullet_word_length: 14.5,
    quantified_bullet_count: 3,
    quantified_bullet_ratio: 0.375,
    weak_verb_matches: [{ item_id: "exp_1", quote: "Worked on APIs", detail: "Weak phrase" }],
    first_person_pronouns: [],
    passive_voice_bullets: [],
    repeated_starter_verbs: {},
    near_duplicate_bullets: [],
    date_formats_detected: ["YYYY-MM"],
    date_format_consistent: true,
    detected_gaps: [],
    avg_sentence_complexity_words: 15,
    nlp_entities: ["FastAPI"],
    nlp_mode: "spacy_en_core_web_sm",
  },
  analysis: {
    candidate_profile: {
      headline: "Senior Backend Engineer",
      inferred_seniority: "senior",
      primary_domain: "Backend Engineering",
      positioning_summary: "Strong API delivery experience.",
    },
    experience_summary: {
      total_years_estimate: 5.0,
      career_progression_notes: "Steady progression.",
      detected_gaps: [],
    },
    technical_competencies: {
      core_skills: ["Python", "FastAPI"],
      supporting_tools: ["Docker"],
      skills_mentioned_in_experience_only: [],
      skills_listed_without_experience_evidence: ["Kubernetes"],
    },
    strengths: [
      {
        id: "str_1",
        section: "experience",
        item_id: "exp_1",
        quote: "Reduced p95 latency by 40%.",
        title: "Strong latency optimization",
        explanation: "Clear measurable impact.",
      },
    ],
    weaknesses: [
      {
        id: "weak_1",
        section: "experience",
        item_id: "exp_1",
        quote: "Worked on API development.",
        issue_type: "responsibility_not_achievement",
        severity: "high",
        problem: "Describes duty rather than outcome.",
        recommendation: "Specify API purpose and observed impact.",
      },
    ],
    missing_information: [
      {
        id: "miss_1",
        section: "experience",
        item_id: "exp_1",
        quote: "Worked on API development.",
        missing_detail: "Request volume and framework.",
        why_it_matters: "Clarifies engineering scale.",
      },
    ],
    improvement_opportunities: [
      {
        id: "opp_1",
        priority: "high",
        section: "experience",
        summary: "Rewrite duty bullets into outcome-driven statements.",
      },
    ],
  },
};

describe("AnalysisDashboard", () => {
  it("renders deterministic metrics, evidence-backed findings, and triggers re-run with target role", async () => {
    const user = userEvent.setup();
    const onRunAnalysis = vi.fn();

    render(
      <AnalysisDashboard
        analysis={sampleAnalysis}
        initialTargetRole="Backend Engineer"
        initialTargetSeniority="Senior"
        running={false}
        onRunAnalysis={onRunAnalysis}
      />
    );

    expect(screen.getByText("420")).toBeInTheDocument();
    expect(screen.getByText("38%")).toBeInTheDocument();
    expect(screen.getByText("Kubernetes")).toBeInTheDocument();
    expect(screen.getByText("Describes duty rather than outcome.")).toBeInTheDocument();
    expect(screen.getByText("Strong latency optimization")).toBeInTheDocument();

    const roleInput = screen.getByLabelText("Analysis Target Role");
    await user.clear(roleInput);
    await user.type(roleInput, "Staff Platform Engineer");
    await user.click(screen.getByRole("button", { name: /re-run analysis/i }));

    expect(onRunAnalysis).toHaveBeenCalledWith("Staff Platform Engineer", "Senior");
  });
});
