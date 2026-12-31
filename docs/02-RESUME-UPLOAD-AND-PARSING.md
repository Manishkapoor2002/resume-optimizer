> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 02-RESUME-UPLOAD-AND-PARSING.md — Phase 2: Resume Upload and Extraction

## Objective

Build a robust, secure document ingestion pipeline that extracts resume text from supported formats and normalizes it into a validated canonical JSON schema.

## Supported Formats

- `PDF` (`.pdf` — text-based and scanned image PDFs)
- `DOCX` (`.docx`)
- `TXT` (`.txt`)
- `Markdown` (`.md`)

## Implementation

### 1. Upload Interface & Validation

Create a drag-and-drop upload interface with:
- File selection and drag-and-drop zone.
- Client-side and server-side file type validation:
  - Extension allowlist: `.pdf`, `.docx`, `.txt`, `.md`.
  - Server-side MIME / magic-byte verification (reject renamed binaries or invalid archives; enforce safe XML zip limits on `.docx`).
- File size validation: max **10 MB**.
- Upload progress indicator and structured upload error handling.
- Safe resume preview after upload:
  - `PDF`: authenticated stream rendered in browser PDF viewer / `pdf.js`.
  - `DOCX`: extracted structured text preview.
  - `TXT` / `MD`: escaped plain text / sanitized Markdown preview.

### 2. Document Text Extraction

Keep raw text extraction completely independent of the AI layer:
- **PDF (`PyMuPDF`):**
  - Extract text using layout/block-aware ordering (`page.get_text("blocks")` sorted for reading order across single- and multi-column resumes).
  - **OCR Trigger Heuristic:** If a PDF page yields fewer than `50` alphanumeric characters of embedded text (or is image-only), render that page at `300 DPI` via PyMuPDF and run `pytesseract` (`lang="eng"`). Record per-page extraction source (`text` vs. `ocr`) in `processing_metadata`.
  - If Tesseract is unavailable when OCR is required, return a clear actionable error (`OCR_UNAVAILABLE`) rather than silently storing empty text.
- **DOCX (`python-docx`):**
  - Extract paragraphs and table cell text in logical order (ignoring duplicate header/footer artifacts unless containing contact info).
- **TXT / Markdown:**
  - Read UTF-8 text (with `chardet`/`utf-8-sig` fallback).

### 3. Canonical Resume Structure (Pydantic Schema)

Normalize extracted content into the canonical `ParsedResume` schema (used across Phases 2–8):

```json
{
  "contact": {
    "full_name": "string | null",
    "email": "string | null",
    "phone": "string | null",
    "location": "string | null",
    "linkedin": "string | null",
    "github": "string | null",
    "portfolio": "string | null",
    "other_links": ["string"]
  },
  "professional_summary": "string | null",
  "experience": [
    {
      "id": "exp_1",
      "company": "string | null",
      "job_title": "string | null",
      "start_date": "string | null",
      "end_date": "string | null",
      "is_current": false,
      "location": "string | null",
      "responsibilities": ["string"],
      "achievements": ["string"],
      "technologies": ["string"]
    }
  ],
  "skills": {
    "categories": [
      {
        "name": "string",
        "items": ["string"]
      }
    ],
    "uncategorized": ["string"]
  },
  "projects": [
    {
      "id": "proj_1",
      "name": "string",
      "role": "string | null",
      "date_range": "string | null",
      "description": "string | null",
      "highlights": ["string"],
      "technologies": ["string"],
      "url": "string | null"
    }
  ],
  "education": [
    {
      "id": "edu_1",
      "institution": "string",
      "degree": "string | null",
      "field_of_study": "string | null",
      "start_date": "string | null",
      "end_date": "string | null",
      "gpa": "string | null",
      "highlights": ["string"]
    }
  ],
  "certifications": [
    {
      "name": "string",
      "issuer": "string | null",
      "date": "string | null",
      "credential_id": "string | null"
    }
  ],
  "achievements": ["string"],
  "publications": [
    {
      "title": "string",
      "venue": "string | null",
      "date": "string | null",
      "url": "string | null"
    }
  ],
  "additional_sections": [
    {
      "title": "string",
      "items": ["string"]
    }
  ]
}
```

### 4. AI-Assisted Structured Normalization

Use deterministic parsing first for basic metadata/sections, and route extracted text through OpenRouter (`OPENROUTER_EXTRACTION_MODEL`, `temperature=0.0`) when normalizing arbitrary resume layouts into `ParsedResume`.

AI extraction rules:
- Send **only extracted text** (never upload binary files to OpenRouter).
- Preserve original facts verbatim; never rewrite or embellish wording during extraction.
- Do not invent missing fields; use `null` or `[]` for unavailable information.
- Preserve exact dates, numbers, and metrics.
- Validate the response against `ParsedResume` with Pydantic.

### 5. Local Data Persistence

Store locally per project (`storage/projects/{project_id}/original/{uuid}_{sanitized_filename}`):
- Original binary/text file (immutable—never overwritten).
- Raw `extracted_text`.
- `parsed_json` (validated `ParsedResume`).
- `enriched_profile_json` (initially cloned from `parsed_json` once reviewed/confirmed).
- `extraction_status` (`pending | extracting | completed | failed`).
- `processing_metadata` (`page_count`, `ocr_pages`, `extraction_method`, `warnings`, `char_count`).

### 6. User Review & Editing

Allow the user to inspect side-by-side (original preview vs. structured form) and correct extracted fields before proceeding to analysis:
- Add, edit, or delete entries in experience, skills, projects, education, and certifications.
- Validate edits against `ParsedResume` on save.
- If the user edits extracted content *after* analysis or scoring has already run, mark downstream `ResumeAnalysis` and `ResumeScore` records as `is_stale = true` and prompt re-analysis.

## Acceptance Criteria

- All supported formats (`PDF`, `DOCX`, `TXT`, `MD`) can be uploaded, validated, and stored safely.
- Oversized (> 10 MB), invalid-extension, or magic-byte-mismatched files are rejected with clear errors.
- Multi-column PDFs preserve logical reading order.
- Scanned PDFs trigger OCR automatically and extract text when Tesseract is installed.
- Corrupted PDFs and empty resumes fail gracefully with actionable recovery messages.
- Structured output passes `ParsedResume` Pydantic validation.
- Original files remain untouched on disk.
- User can inspect and edit extracted information, and edits persist across reloads.
