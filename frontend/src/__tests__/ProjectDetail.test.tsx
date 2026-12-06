import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError, apiClient } from "@/lib/api";
import { ProjectDetail } from "@/pages/ProjectDetail";
import type { Project, ResumeDocument } from "@/types/api";

const baseProject: Project = {
  id: "proj-1",
  title: "Platform Engineer",
  target_role: "Staff Engineer",
  target_seniority: "Staff",
  current_stage: "uploaded",
  is_analysis_stale: false,
  is_score_stale: false,
  privacy_acknowledged_at: null,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

const baseDoc: ResumeDocument = {
  id: "doc-1",
  project_id: "proj-1",
  original_filename: "resume.txt",
  mime_type: "text/plain",
  file_size_bytes: 512,
  extraction_method: "text",
  extracted_text: "Jane Doe\nStaff Engineer",
  parsed_json: {
    contact: {
      full_name: "Jane Doe",
      email: null,
      phone: null,
      location: null,
      linkedin: null,
      github: null,
      portfolio: null,
      other_links: [],
    },
    professional_summary: null,
    experience: [],
    skills: { categories: [], uncategorized: [] },
    projects: [],
    education: [],
    certifications: [],
    achievements: [],
    publications: [],
    additional_sections: [],
  },
  enriched_profile_json: null,
  extraction_status: "completed",
  processing_metadata: {
    page_count: 1,
    ocr_pages: [],
    page_sources: { "1": "text" },
    extraction_method: "text",
    warnings: [],
    char_count: 23,
    ai_normalized: false,
  },
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

describe("ProjectDetail", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows upload zone when no document is uploaded yet", async () => {
    vi.spyOn(apiClient, "getProject").mockResolvedValue({ ...baseProject, current_stage: "created" });
    vi.spyOn(apiClient, "getResume").mockRejectedValue(
      new ApiClientError(
        { code: "DOCUMENT_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getAnalysis").mockRejectedValue(
      new ApiClientError(
        { code: "ANALYSIS_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getScore").mockRejectedValue(
      new ApiClientError(
        { code: "SCORE_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getFeedback").mockRejectedValue(
      new ApiClientError(
        { code: "FEEDBACK_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "listJobs").mockResolvedValue({ jobs: [], total: 0 });
    vi.spyOn(apiClient, "listVersions").mockResolvedValue({ versions: [], total: 0 });
    vi.spyOn(apiClient, "listExportTemplates").mockResolvedValue({ templates: [] });
    vi.spyOn(apiClient, "listExports").mockResolvedValue({ exports: [], total: 0 });
    vi.spyOn(apiClient, "listFinalEvaluations").mockResolvedValue({ evaluations: [], total: 0 });

    render(
      <MemoryRouter initialEntries={["/projects/proj-1"]}>
        <Routes>
          <Route path="/projects/:projectId" element={<ProjectDetail />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText(/Drag and drop your resume here/i)).toBeInTheDocument();
  });

  it("prompts privacy modal before AI normalization when unacknowledged", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getProject")
      .mockResolvedValueOnce(baseProject)
      .mockResolvedValueOnce({
        ...baseProject,
        current_stage: "parsed",
        privacy_acknowledged_at: "2026-12-05T10:05:00Z",
      });
    vi.spyOn(apiClient, "getResume").mockResolvedValue(baseDoc);
    vi.spyOn(apiClient, "getAnalysis").mockRejectedValue(
      new ApiClientError(
        { code: "ANALYSIS_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getScore").mockRejectedValue(
      new ApiClientError(
        { code: "SCORE_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getFeedback").mockRejectedValue(
      new ApiClientError(
        { code: "FEEDBACK_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "listJobs").mockResolvedValue({ jobs: [], total: 0 });
    vi.spyOn(apiClient, "listVersions").mockResolvedValue({ versions: [], total: 0 });
    vi.spyOn(apiClient, "listExportTemplates").mockResolvedValue({ templates: [] });
    vi.spyOn(apiClient, "listExports").mockResolvedValue({ exports: [], total: 0 });
    vi.spyOn(apiClient, "listFinalEvaluations").mockResolvedValue({ evaluations: [], total: 0 });
    vi.spyOn(apiClient, "getResumeTextPreview").mockResolvedValue({
      preview_type: "text",
      filename: "resume.txt",
      mime_type: "text/plain",
      content: "Jane Doe\nStaff Engineer",
    });
    const ackSpy = vi.spyOn(apiClient, "acknowledgePrivacy").mockResolvedValue({
      ...baseProject,
      privacy_acknowledged_at: "2026-12-05T10:05:00Z",
    });
    const parseSpy = vi.spyOn(apiClient, "parseResume").mockResolvedValue({
      ...baseDoc,
      processing_metadata: { ...baseDoc.processing_metadata!, ai_normalized: true },
    });

    render(
      <MemoryRouter initialEntries={["/projects/proj-1"]}>
        <Routes>
          <Route path="/projects/:projectId" element={<ProjectDetail />} />
        </Routes>
      </MemoryRouter>
    );

    await user.click(await screen.findByRole("button", { name: /normalize with ai/i }));
    expect(await screen.findByText(/External AI Processing Disclosure/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /I Understand & Continue/i }));
    expect(ackSpy).toHaveBeenCalledWith("proj-1");
    expect(parseSpy).toHaveBeenCalledWith("proj-1", true);
  });

  it("renders one section at a time and navigates cleanly between sections", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getProject").mockResolvedValue({
      ...baseProject,
      current_stage: "parsed",
      privacy_acknowledged_at: "2026-12-05T10:05:00Z",
    });
    vi.spyOn(apiClient, "getResume").mockResolvedValue(baseDoc);
    vi.spyOn(apiClient, "getAnalysis").mockRejectedValue(
      new ApiClientError(
        { code: "ANALYSIS_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getScore").mockRejectedValue(
      new ApiClientError(
        { code: "SCORE_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "getFeedback").mockRejectedValue(
      new ApiClientError(
        { code: "FEEDBACK_NOT_FOUND", message: "None", retryable: false, details: {} },
        404
      )
    );
    vi.spyOn(apiClient, "listJobs").mockResolvedValue({ jobs: [], total: 0 });
    vi.spyOn(apiClient, "listVersions").mockResolvedValue({ versions: [], total: 0 });
    vi.spyOn(apiClient, "listExportTemplates").mockResolvedValue({ templates: [] });
    vi.spyOn(apiClient, "listExports").mockResolvedValue({ exports: [], total: 0 });
    vi.spyOn(apiClient, "listFinalEvaluations").mockResolvedValue({ evaluations: [], total: 0 });
    vi.spyOn(apiClient, "getResumeTextPreview").mockResolvedValue({
      preview_type: "text",
      filename: "resume.txt",
      mime_type: "text/plain",
      content: "Jane Doe\nStaff Engineer",
    });

    render(
      <MemoryRouter initialEntries={["/projects/proj-1"]}>
        <Routes>
          <Route path="/projects/:projectId" element={<ProjectDetail />} />
        </Routes>
      </MemoryRouter>
    );

    // Starts focused on Review & Parse; Analysis and Scoring are not mounted simultaneously
    expect(await screen.findByLabelText("Full Name")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Run Analysis$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Generate Critic Score/i })).not.toBeInTheDocument();

    // Advance via "Continue to Analysis" step action
    await user.click(screen.getByRole("button", { name: /Continue to Analysis/i }));
    expect(await screen.findByRole("button", { name: /^Run Analysis$/i })).toBeInTheDocument();
    expect(screen.queryByLabelText("Full Name")).not.toBeInTheDocument();

    // Switch via top section tab bar to Score
    await user.click(screen.getByRole("tab", { name: /Score/i }));
    expect(await screen.findByRole("button", { name: /Generate Critic Score/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Run Analysis$/i })).not.toBeInTheDocument();

    // Switch via WorkflowStepper directly back to Review & Parse
    await user.click(screen.getByRole("button", { name: /Open Parse section/i }));
    expect(await screen.findByLabelText("Full Name")).toBeInTheDocument();
  });
});
