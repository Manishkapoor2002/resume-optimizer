import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ResumePreviewPane } from "@/components/resumes/ResumePreviewPane";
import type { ResumeDocument } from "@/types/api";

const pdfDocument: ResumeDocument = {
  id: "doc-pdf",
  project_id: "proj-1",
  original_filename: "alex_resume.pdf",
  mime_type: "application/pdf",
  file_size_bytes: 24576,
  extraction_method: "pymupdf",
  extracted_text: "Alex Rivera",
  parsed_json: null,
  enriched_profile_json: null,
  extraction_status: "completed",
  processing_metadata: {
    page_count: 1,
    ocr_pages: [],
    page_sources: { "1": "text" },
    extraction_method: "pymupdf",
    warnings: [],
    char_count: 11,
  },
  created_at: "2026-12-07T00:00:00Z",
  updated_at: "2026-12-07T00:00:00Z",
};

describe("ResumePreviewPane", () => {
  it("opens and closes full-screen PDF viewer for uploaded PDF resumes", () => {
    render(<ResumePreviewPane projectId="proj-1" document={pdfDocument} />);

    expect(screen.getByTitle("Uploaded Resume PDF Preview")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /View Full Screen/i }));
    expect(screen.getByTitle("alex_resume.pdf (Full Screen)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Exit Full Screen/i }));
    expect(screen.queryByTitle("alex_resume.pdf (Full Screen)")).not.toBeInTheDocument();
  });
});
