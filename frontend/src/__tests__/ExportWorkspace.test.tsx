import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExportWorkspace } from "@/components/export/ExportWorkspace";
import type {
  GeneratedDocument,
  ParsedResume,
  ResumeVersion,
  TemplateInfo,
} from "@/types/api";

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
  professional_summary: "Backend engineer.",
  experience: [],
  skills: { categories: [], uncategorized: ["Python"] },
  projects: [],
  education: [],
  certifications: [],
  achievements: [],
  publications: [],
  additional_sections: [],
};

const templates: TemplateInfo[] = [
  {
    id: "classic_professional",
    name: "Classic Professional",
    description: "Traditional single-column layout.",
    ats_safe_default: true,
    recommended_for: "General ATS",
  },
  {
    id: "modern_technical",
    name: "Modern Technical",
    description: "Clean Inter layout.",
    ats_safe_default: true,
    recommended_for: "Engineering",
  },
  {
    id: "executive_professional",
    name: "Executive Professional",
    description: "Refined leadership layout.",
    ats_safe_default: true,
    recommended_for: "Leadership",
  },
];

describe("ExportWorkspace", () => {
  it("disables PDF export for draft versions and triggers preview/generate/download for approved versions", () => {
    const onPreviewHtml = vi.fn();
    const onGeneratePdf = vi.fn();
    const onApproveVersion = vi.fn();
    const onGoToRewrite = vi.fn();

    const draftVersion: ResumeVersion = {
      id: "ver-draft",
      project_id: "proj-1",
      version_number: 1,
      job_description_id: null,
      parent_version_id: null,
      structured_json: baseStructured,
      markdown_content: "# Jane Doe\n\n## Professional Summary\n\nBackend engineer.",
      change_summary: [],
      approval_status: "draft",
      approved_at: null,
      created_at: "2026-12-06T00:00:00Z",
      updated_at: "2026-12-06T00:00:00Z",
    };

    const { rerender } = render(
      <ExportWorkspace
        projectId="proj-1"
        versions={[draftVersion]}
        templates={templates}
        exportsList={[]}
        busy={false}
        previewHtml={null}
        onPreviewHtml={onPreviewHtml}
        onGeneratePdf={onGeneratePdf}
        onApproveVersion={onApproveVersion}
        onGoToRewrite={onGoToRewrite}
      />
    );

    expect(screen.getByRole("button", { name: "Generate PDF" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Approve v1 Now" }));
    expect(onApproveVersion).toHaveBeenCalledWith("ver-draft");
    fireEvent.click(screen.getByRole("button", { name: "Edit in Rewrite" }));
    expect(onGoToRewrite).toHaveBeenCalled();

    const approvedVersion: ResumeVersion = {
      ...draftVersion,
      id: "ver-approved",
      version_number: 2,
      approval_status: "approved",
      approved_at: "2026-12-06T01:00:00Z",
    };

    const generatedDoc: GeneratedDocument = {
      id: "exp-1",
      project_id: "proj-1",
      version_id: "ver-approved",
      template_id: "modern_technical",
      page_size: "a4",
      ats_mode: false,
      qa_status: "passed",
      qa_report: {
        page_count: 1,
        page_size_expected: "a4",
        page_dimensions_ok: true,
        selectable_text: true,
        word_recall_ratio: 1,
        missing_headings: [],
        embedded_fonts: ["Inter", "Inter-Bold"],
        fonts_embedded_ok: true,
        clipped_blocks_count: 0,
        overlapping_blocks_count: 0,
        sparse_last_page: false,
        last_page_fill_ratio: 1,
        warnings: [],
        errors: [],
      },
      created_at: "2026-12-06T01:05:00Z",
      updated_at: "2026-12-06T01:05:00Z",
    };

    rerender(
      <ExportWorkspace
        projectId="proj-1"
        versions={[approvedVersion]}
        templates={templates}
        exportsList={[generatedDoc]}
        busy={false}
        previewHtml="<html><body><h1>Jane Doe</h1></body></html>"
        onPreviewHtml={onPreviewHtml}
        onGeneratePdf={onGeneratePdf}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Modern Technical/i }));
    expect(onPreviewHtml).toHaveBeenCalledWith({
      versionId: "ver-approved",
      templateId: "modern_technical",
      pageSize: "letter",
      atsMode: true,
      sectionOrder: [
        "summary",
        "experience",
        "projects",
        "education",
        "skills",
        "certifications",
        "achievements",
        "publications",
      ],
    });

    fireEvent.change(screen.getByLabelText("Page Size"), { target: { value: "a4" } });
    fireEvent.click(screen.getByLabelText("ATS-Safe Mode"));

    const regenButtons = screen.getAllByRole("button", { name: "Regenerate PDF" });
    fireEvent.click(regenButtons[0]);
    expect(onGeneratePdf).toHaveBeenCalledWith({
      versionId: "ver-approved",
      templateId: "modern_technical",
      pageSize: "a4",
      atsMode: false,
      sectionOrder: [
        "summary",
        "experience",
        "projects",
        "education",
        "skills",
        "certifications",
        "achievements",
        "publications",
      ],
    });

    expect(screen.getByText(/QA: passed/i)).toBeInTheDocument();
    expect(screen.getByText(/Text Recall: 100\.0%/i)).toBeInTheDocument();
    expect(screen.getByTitle("HTML Template Preview")).toBeInTheDocument();
    expect(screen.getByTitle("Generated PDF Preview")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download PDF" })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/exports/exp-1/pdf?download=true"
    );
    expect(screen.getByRole("link", { name: "Download .docx" })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/exports/exp-1/docx"
    );
    expect(screen.getByRole("link", { name: "Download DOCX" })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/exports/versions/ver-approved/docx?template_id=modern_technical&page_size=a4"
    );
    expect(screen.getByRole("link", { name: "Download .md" })).toHaveAttribute(
      "href",
      "/api/v1/projects/proj-1/exports/exp-1/markdown"
    );

    fireEvent.click(screen.getByRole("button", { name: /View Full Screen/i }));
    expect(screen.getByTitle("Generated PDF Preview (Full Screen)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Exit Full Screen/i }));
    expect(screen.queryByTitle("Generated PDF Preview (Full Screen)")).not.toBeInTheDocument();
  });

  it("supports section reordering and toggling ATS plain-text preview", () => {
    const onPreviewHtml = vi.fn();
    const onGeneratePdf = vi.fn();

    const approvedVersion: ResumeVersion = {
      id: "ver-approved",
      project_id: "proj-1",
      version_number: 1,
      job_description_id: null,
      parent_version_id: null,
      structured_json: baseStructured,
      markdown_content: "# Jane Doe",
      change_summary: [],
      approval_status: "approved",
      approved_at: "2026-12-06T01:00:00Z",
      created_at: "2026-12-06T00:00:00Z",
      updated_at: "2026-12-06T00:00:00Z",
    };

    render(
      <ExportWorkspace
        projectId="proj-1"
        versions={[approvedVersion]}
        templates={templates}
        exportsList={[]}
        busy={false}
        previewHtml="<html><body><h1>Jane Doe</h1></body></html>"
        previewPlainText={"JANE DOE\nSUMMARY\nBackend engineer."}
        onPreviewHtml={onPreviewHtml}
        onGeneratePdf={onGeneratePdf}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "Move Skills up" }));
    expect(onPreviewHtml).toHaveBeenCalledWith({
      versionId: "ver-approved",
      templateId: "classic_professional",
      pageSize: "letter",
      atsMode: true,
      sectionOrder: [
        "summary",
        "experience",
        "projects",
        "skills",
        "education",
        "certifications",
        "achievements",
        "publications",
      ],
    });

    expect(screen.getByTitle("HTML Template Preview")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "ATS Text" }));
    expect(screen.getByText(/JANE DOE/)).toBeInTheDocument();
    expect(screen.queryByTitle("HTML Template Preview")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Visual" }));
    expect(screen.getByTitle("HTML Template Preview")).toBeInTheDocument();
  });
});
