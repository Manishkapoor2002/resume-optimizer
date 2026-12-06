import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ResumeUploadZone } from "@/components/resumes/ResumeUploadZone";
import { apiClient } from "@/lib/api";
import type { ResumeDocument } from "@/types/api";

const sampleDoc: ResumeDocument = {
  id: "doc-1",
  project_id: "proj-1",
  original_filename: "resume.pdf",
  mime_type: "application/pdf",
  file_size_bytes: 2048,
  extraction_method: "pymupdf",
  extracted_text: "Jane Doe",
  parsed_json: null,
  enriched_profile_json: null,
  extraction_status: "completed",
  processing_metadata: {
    page_count: 1,
    ocr_pages: [],
    page_sources: { "1": "text" },
    extraction_method: "pymupdf",
    warnings: [],
    char_count: 8,
  },
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

describe("ResumeUploadZone", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("rejects unsupported file extensions client-side", async () => {
    const user = userEvent.setup({ applyAccept: false });
    const onUploaded = vi.fn();

    render(<ResumeUploadZone projectId="proj-1" onUploaded={onUploaded} />);

    const input = screen.getByLabelText(/choose resume file/i);
    const badFile = new File(["binary"], "malware.exe", { type: "application/octet-stream" });
    await user.upload(input, badFile);

    expect(await screen.findByText(/Unsupported file type/i)).toBeInTheDocument();
    expect(onUploaded).not.toHaveBeenCalled();
  });

  it("uploads valid PDF and calls onUploaded", async () => {
    const user = userEvent.setup();
    const onUploaded = vi.fn();
    vi.spyOn(apiClient, "uploadResume").mockResolvedValue(sampleDoc);

    render(<ResumeUploadZone projectId="proj-1" onUploaded={onUploaded} />);

    const input = screen.getByLabelText(/choose resume file/i);
    const pdfFile = new File(["%PDF-1.4\nhello"], "resume.pdf", { type: "application/pdf" });
    await user.upload(input, pdfFile);

    expect(onUploaded).toHaveBeenCalledWith(sampleDoc);
  });
});
