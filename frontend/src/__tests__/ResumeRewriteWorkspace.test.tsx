import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ResumeRewriteWorkspace } from "@/components/rewrite/ResumeRewriteWorkspace";
import type { JobDescription, ParsedResume, ResumeVersion } from "@/types/api";

const baseStructured: ParsedResume = {
  contact: {
    full_name: "Jane Doe",
    email: "jane@example.com",
    phone: "555-0100",
    location: "Austin, TX",
    linkedin: null,
    github: "github.com/janedoe",
    portfolio: null,
    other_links: [],
  },
  professional_summary: "Backend engineer specializing in distributed Python services.",
  experience: [
    {
      id: "exp-1",
      company: "Acme Corp",
      job_title: "Senior Engineer",
      start_date: "2022-01",
      end_date: "Present",
      is_current: true,
      location: "Remote",
      responsibilities: ["Built high-throughput API pipelines."],
      achievements: [],
      technologies: ["Python", "FastAPI"],
    },
  ],
  skills: {
    categories: [{ name: "Languages", items: ["Python", "SQL"] }],
    uncategorized: ["FastAPI", "PostgreSQL"],
  },
  projects: [
    {
      id: "proj-item-1",
      name: "Queue Engine",
      role: "Author",
      date_range: "2024",
      description: "Async worker dispatcher.",
      highlights: [],
      technologies: ["Python", "Redis"],
      url: null,
    },
  ],
  education: [
    {
      id: "edu-1",
      institution: "State University",
      degree: "B.S.",
      field_of_study: "Computer Science",
      start_date: "2016-09",
      end_date: "2020-05",
      gpa: null,
      highlights: [],
    },
  ],
  certifications: [
    {
      name: "AWS Solutions Architect",
      issuer: "Amazon",
      date: "2023",
      credential_id: null,
    },
  ],
  achievements: [],
  publications: [],
  additional_sections: [],
};

const sampleVersions: ResumeVersion[] = [
  {
    id: "ver-1",
    project_id: "proj-1",
    job_description_id: null,
    parent_version_id: null,
    version_number: 1,
    structured_json: baseStructured,
    markdown_content:
      "# Jane Doe\n\n## Professional Summary\n\nBackend engineer specializing in distributed Python services.",
    change_summary: [
      {
        section: "professional_summary",
        item_id: "summary",
        original_content: "Software engineer.",
        revised_content: "Backend engineer specializing in distributed Python services.",
        reason: "Focused summary on verified distributed Python impact.",
        improvement_achieved: "Stronger domain clarity",
      },
    ],
    approval_status: "draft",
    approved_at: null,
    created_at: "2026-04-01T00:00:00Z",
    updated_at: "2026-04-01T00:00:00Z",
  },
];

const sampleJobs: JobDescription[] = [
  {
    id: "job-1",
    project_id: "proj-1",
    title: "Staff Backend Engineer",
    company: "Example AI",
    raw_text: "Looking for Python and FastAPI expertise.",
    source_type: "paste",
    parsed_requirements: null,
    alignment_report: null,
    alignment_score: null,
    created_at: "2026-04-01T00:00:00Z",
    updated_at: "2026-04-01T00:00:00Z",
  },
];

describe("ResumeRewriteWorkspace", () => {
  it("renders versions, generates rewrites, edits markdown/structured fields, regenerates sections, restores, and approves", async () => {
    const onGenerateRewrite = vi.fn();
    const onSaveMarkdown = vi.fn().mockResolvedValue(undefined);
    const onSaveStructured = vi.fn().mockResolvedValue(undefined);
    const onRegenerateSection = vi.fn();
    const onRestoreVersion = vi.fn();
    const onApproveVersion = vi.fn();

    render(
      <ResumeRewriteWorkspace
        versions={sampleVersions}
        jobs={sampleJobs}
        busy={false}
        onGenerateRewrite={onGenerateRewrite}
        onSaveMarkdown={onSaveMarkdown}
        onSaveStructured={onSaveStructured}
        onRegenerateSection={onRegenerateSection}
        onRestoreVersion={onRestoreVersion}
        onApproveVersion={onApproveVersion}
      />
    );

    expect(
      screen.getByText(/Focused summary on verified distributed Python impact/i)
    ).toBeInTheDocument();

    const modeSelect = screen.getByLabelText("Target Resume Mode");
    fireEvent.change(modeSelect, { target: { value: "job-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Generate Rewritten Resume" }));
    expect(onGenerateRewrite).toHaveBeenCalledWith("job-1");

    const markdownTextarea = screen.getByLabelText("Editable Canonical Markdown");
    fireEvent.change(markdownTextarea, {
      target: { value: "# Jane Doe\n\n## Professional Summary\n\nUpdated backend summary." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Edits" }));
    await waitFor(() => {
      expect(onSaveMarkdown).toHaveBeenCalledWith(
        "ver-1",
        "# Jane Doe\n\n## Professional Summary\n\nUpdated backend summary."
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Structured Fields" }));
    const summaryInput = screen.getByLabelText("Professional Summary");
    fireEvent.change(summaryInput, {
      target: { value: "Principal backend engineer focused on Python reliability." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Edits" }));
    await waitFor(() => {
      expect(onSaveStructured).toHaveBeenCalledWith(
        "ver-1",
        expect.objectContaining({
          professional_summary: "Principal backend engineer focused on Python reliability.",
        })
      );
    });

    const sectionSelect = screen.getByLabelText("Section to regenerate");
    fireEvent.change(sectionSelect, { target: { value: "skills" } });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate Section" }));
    expect(onRegenerateSection).toHaveBeenCalledWith("ver-1", "skills");

    fireEvent.click(screen.getByRole("button", { name: "Restore as New Draft" }));
    expect(onRestoreVersion).toHaveBeenCalledWith("ver-1");

    fireEvent.click(screen.getByRole("button", { name: "Approve Resume for PDF Export" }));
    expect(onApproveVersion).toHaveBeenCalledWith("ver-1");
  });
});
