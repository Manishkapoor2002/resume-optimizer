import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ScoringDashboard } from "@/components/scoring/ScoringDashboard";
import type { ResumeScore } from "@/types/api";

const sampleScore: ResumeScore = {
  id: "score-1",
  project_id: "proj-1",
  version_id: null,
  evaluation_target: "original",
  overall_score: 74,
  is_stale: true,
  created_at: "2026-12-06T10:00:00Z",
  updated_at: "2026-12-06T10:00:00Z",
  report: {
    overall_score: 74,
    max_possible_score: 100,
    categories: [
      {
        key: "ats_compatibility",
        name: "ATS Compatibility",
        score: 13,
        max_score: 15,
        deterministic_score: 7,
        ai_score: 6,
        reason: "Clean ATS headings and selectable text.",
        evidence: ["All core ATS sections detected."],
        recommendations: ["Group technical skills by domain."],
      },
      {
        key: "professional_summary",
        name: "Professional Summary",
        score: 7,
        max_score: 10,
        deterministic_score: 0,
        ai_score: 7,
        reason: "Concise positioning.",
        evidence: ["Mentions backend domain."],
        recommendations: ["Add years of experience."],
      },
      {
        key: "work_experience",
        name: "Work Experience",
        score: 15,
        max_score: 20,
        deterministic_score: 0,
        ai_score: 15,
        reason: "Strong role ownership.",
        evidence: ["Led API redesign."],
        recommendations: ["Clarify team scope."],
      },
      {
        key: "technical_skills",
        name: "Technical Skills",
        score: 8,
        max_score: 10,
        deterministic_score: 0,
        ai_score: 8,
        reason: "Relevant backend stack.",
        evidence: ["Python, FastAPI, PostgreSQL"],
        recommendations: ["Remove unused tools."],
      },
      {
        key: "achievements_impact",
        name: "Achievements and Impact",
        score: 10,
        max_score: 15,
        deterministic_score: 0,
        ai_score: 10,
        reason: "Some quantified bullets; several generic statements remain.",
        evidence: ["45% p95 latency reduction"],
        recommendations: ["Quantify API development bullet."],
      },
      {
        key: "formatting_readability",
        name: "Formatting and Readability",
        score: 8,
        max_score: 10,
        deterministic_score: 5,
        ai_score: 3,
        reason: "Readable layout.",
        evidence: ["Consistent date format."],
        recommendations: ["Keep bullets concise."],
      },
      {
        key: "grammar_language",
        name: "Grammar and Language",
        score: 4,
        max_score: 5,
        deterministic_score: 2,
        ai_score: 2,
        reason: "Strong verbs overall.",
        evidence: ["Zero first-person pronouns."],
        recommendations: ["Avoid passive phrasing."],
      },
      {
        key: "career_progression",
        name: "Career Progression",
        score: 6,
        max_score: 10,
        deterministic_score: 0,
        ai_score: 6,
        reason: "Steady growth.",
        evidence: ["Engineer to Senior Engineer"],
        recommendations: ["Highlight mentorship."],
      },
      {
        key: "overall_competitiveness",
        name: "Overall Competitiveness",
        score: 3,
        max_score: 5,
        deterministic_score: 0,
        ai_score: 3,
        reason: "Solid candidate for mid/senior backend roles.",
        evidence: ["Production FastAPI experience"],
        recommendations: ["Add architecture scale details."],
      },
    ],
    reviewer_perspectives: {
      ats_specialist: {
        summary: "ATS parses cleanly.",
        top_findings: ["Standard headings found."],
      },
      technical_recruiter: {
        summary: "Good Python depth.",
        top_findings: ["Backend stack matches market demand."],
      },
      hiring_manager: {
        summary: "Strong ownership; needs sharper impact metrics.",
        top_findings: ["Clarify API throughput."],
      },
    },
    strengths: ["45% p95 latency reduction."],
    critical_weaknesses: ["Generic bullet on API development."],
    recruiter_concerns: ["Older role lacks scale context."],
    priority_improvements: [
      {
        priority: "high",
        category_key: "achievements_impact",
        action: "Replace duty-focused bullets with verified outcomes.",
      },
    ],
  },
};

describe("ScoringDashboard", () => {
  it("displays overall score, category inspection, reviewer tabs, and re-score button", async () => {
    const user = userEvent.setup();
    const onRunScoring = vi.fn();

    render(<ScoringDashboard score={sampleScore} running={false} onRunScoring={onRunScoring} />);

    expect(screen.getByRole("progressbar", { name: /overall resume score/i })).toHaveAttribute(
      "aria-valuenow",
      "74"
    );
    expect(screen.getByText(/Stale — Re-score Recommended/i)).toBeInTheDocument();
    expect(screen.getByText("Clean ATS headings and selectable text.")).toBeInTheDocument();

    // Inspect another category
    await user.click(screen.getByRole("button", { name: /Achievements and Impact/i }));
    expect(
      screen.getByText("Some quantified bullets; several generic statements remain.")
    ).toBeInTheDocument();

    // Switch reviewer perspective tab
    await user.click(screen.getByRole("tab", { name: "Hiring Manager" }));
    expect(screen.getByText("Strong ownership; needs sharper impact metrics.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /re-run critic score/i }));
    expect(onRunScoring).toHaveBeenCalledTimes(1);
  });
});
