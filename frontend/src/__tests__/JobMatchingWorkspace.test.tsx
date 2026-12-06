import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { JobMatchingWorkspace } from "@/components/jobs/JobMatchingWorkspace";
import type { JobDescription } from "@/types/api";

const sampleJob: JobDescription = {
  id: "job-1",
  project_id: "proj-1",
  title: "Senior Backend Engineer",
  company: "Acme AI",
  raw_text: "Looking for Python, FastAPI, PostgreSQL, Kubernetes experience.",
  source_type: "pasted",
  parsed_requirements: null,
  alignment_score: 82,
  created_at: "2026-12-06T10:00:00Z",
  updated_at: "2026-12-06T10:00:00Z",
  alignment_report: {
    overall_alignment_score: 82,
    categories: [
      {
        key: "required_skills",
        name: "Required Skills & Technologies",
        score: 36,
        max_score: 40,
        explanation: "Python and FastAPI verified.",
      },
      {
        key: "experience_fit",
        name: "Experience & Responsibilities Fit",
        score: 25,
        max_score: 30,
        explanation: "Microservices ownership matches.",
      },
      {
        key: "preferred_terminology",
        name: "Preferred Skills & Domain Terminology",
        score: 13,
        max_score: 20,
        explanation: "Kubernetes unmentioned.",
      },
      {
        key: "education_certifications",
        name: "Education & Certifications",
        score: 8,
        max_score: 10,
        explanation: "Meets degree criteria.",
      },
    ],
    requirement_matches: [
      {
        id: "req_1",
        requirement: "Python & FastAPI",
        category: "required_skills",
        importance: "required",
        status: "strong_match",
        evidence: ["exp_1: Built FastAPI APIs"],
        recommendation: null,
      },
      {
        id: "req_2",
        requirement: "Kubernetes",
        category: "preferred_terminology",
        importance: "preferred",
        status: "not_demonstrated",
        evidence: [],
        recommendation: "Confirm if used.",
      },
    ],
    keyword_placement_suggestions: [],
    experience_prioritization: [],
    genuine_gaps: ["Kubernetes"],
    skill_confirmations: [],
  },
};

describe("JobMatchingWorkspace", () => {
  it("submits pasted JD, displays alignment score, and saves unmentioned skill confirmations", async () => {
    const user = userEvent.setup();
    const onCreatePastedJob = vi.fn().mockResolvedValue(sampleJob);
    const onUploadJobFile = vi.fn().mockResolvedValue(null);
    const onAnalyzeJob = vi.fn();
    const onSaveConfirmations = vi.fn();
    const onDeleteJob = vi.fn();

    render(
      <JobMatchingWorkspace
        jobs={[sampleJob]}
        busy={false}
        onCreatePastedJob={onCreatePastedJob}
        onUploadJobFile={onUploadJobFile}
        onAnalyzeJob={onAnalyzeJob}
        onSaveConfirmations={onSaveConfirmations}
        onDeleteJob={onDeleteJob}
      />
    );

    expect(screen.getByText("82")).toBeInTheDocument();
    expect(screen.getByText("Python & FastAPI")).toBeInTheDocument();

    // Confirm unmentioned skill Kubernetes
    await user.click(screen.getByRole("button", { name: /I have this experience/i }));
    await user.type(
      screen.getByLabelText("Context for Kubernetes"),
      "Deployed FastAPI services on EKS."
    );
    await user.click(screen.getByRole("button", { name: /save confirmations/i }));

    expect(onSaveConfirmations).toHaveBeenCalledWith("job-1", [
      {
        requirement_id: "req_2",
        requirement: "Kubernetes",
        decision: "confirmed",
        user_context: "Deployed FastAPI services on EKS.",
      },
    ]);

    // Paste a new JD
    await user.type(
      screen.getByLabelText("Job Description Text"),
      "Senior Staff Platform Engineer building Python microservices."
    );
    await user.click(screen.getByRole("button", { name: /add pasted jd/i }));
    expect(onCreatePastedJob).toHaveBeenCalled();
  });
});
