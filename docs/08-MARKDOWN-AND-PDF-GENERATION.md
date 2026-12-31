# 08-MARKDOWN-AND-PDF-GENERATION.md — Phase 8: Resume Design and PDF Generation

## Objective

Convert an approved `ResumeVersion` into professionally designed, ATS-friendly, quality-checked PDF and Markdown downloads.

## Architecture

Keep content strictly independent of presentation:
- **Canonical content:** Synchronized `structured_json` from the approved `ResumeVersion` (Phase 7), with `markdown_content` always available for `.md` download.
- **HTML rendering:** `Jinja2` templates consuming `structured_json` (auto-escaping enabled to prevent HTML injection).
- **Styling:** Template CSS with `@page` print rules and locally bundled fonts.
- **PDF rendering:** `WeasyPrint` (`backend/app/services/pdf_generator.py`).

## Templates

Create three distinct templates under `backend/app/templates/pdf/`:

1. **Template 1: `classic_professional` (Classic Professional — Default ATS Export)**
   - Single-column layout, minimal styling, high contrast, traditional typography, strict standard headings.
2. **Template 2: `modern_technical` (Modern Technical)**
   - Clean single-column or structured skill-grid layout (HTML flow order kept logical for ATS parsing), modern typography, subtle accent rules, clear grouped technical skills.
3. **Template 3: `executive_professional` (Executive Professional)**
   - Refined typographic hierarchy, generous whitespace, strong executive summary framing, suitable for senior/leadership profiles.

## Design, Font & Pagination Guidelines

- **Bundled Local Fonts (`backend/app/assets/fonts/`):**
  - Bundle open-source fonts (`Inter`, `Lato`, and `Liberation Sans` as metric-compatible Arial/Calibri fallback) and reference them via local `@font-face` paths so rendering is 100% deterministic offline without external font requests.
- **Colors:** Charcoal (`#1F2937`), Navy (`#1E3A5F`), Black (`#111827`), Neutral Grey (`#4B5563`), subtle accents only.
- **Page Setup & Pagination:**
  - Support user-selectable **Page Size**: `Letter` (`8.5in x 11in`) or `A4` (`210mm x 297mm`).
  - Consistent margins (e.g., `0.55in–0.7in`), clear section headings, aligned right-justified dates, crisp bullet indentation.
  - CSS pagination rules: `break-after: avoid` on section headings and job headers; `break-inside: avoid` on individual role/project blocks (where height allows) to prevent awkward orphan headings.

## ATS Requirements

- All templates must preserve logical DOM reading order, selectable text, zero text-as-images, and zero decorative shapes/tables that scramble ATS text extraction.
- Provide a dedicated **ATS-Safe Mode** (or Template 1 `classic_professional` export) guaranteeing pure single-column linear flow with no multi-column CSS grids/tables.

## Automated PDF Quality Checks (`PDFQualityReport`)

Before finalizing and returning the PDF, inspect the generated binary with `PyMuPDF`:

1. **PDF Validity & Dimensions:** File opens cleanly, `page_count >= 1`, and page dimensions match selected `Letter` or `A4` within tolerance.
2. **Selectable Text & Content Completeness:** Extract text from all pages via `PyMuPDF` and compute normalized word recall against the source `structured_json` text (fail if recall `< 95%`; flag any missing section headings).
3. **Font Embedding Check:** Inspect `page.get_fonts()` to confirm expected bundled fonts are embedded cleanly.
4. **Layout & Overflow/Clipping Heuristics:**
   - Check text bounding boxes (`page.get_text("blocks")`) against configured page margins to detect clipped/out-of-bounds text.
   - Check bounding-box vertical/horizontal intersections across distinct text blocks to catch overlapping elements.
   - Warn if the last page has sparse overflow (e.g., `< 15%` vertical content on page 2, suggesting tightening to 1 page).
5. **Persist QA Report:** Store `qa_report_json` and `qa_status` (`passed | warn | failed`) on `GeneratedDocument`.

## Frontend

Provide:
- Template selector cards (`Classic Professional`, `Modern Technical`, `Executive Professional`).
- Page size selector (`US Letter` / `A4`) and ATS-Safe toggle.
- Instant HTML template preview (rendered safely in a sandboxed iframe) plus generated PDF preview.
- PDF generation progress indicator and PDF Quality Check summary badge (page count, text completeness %, warnings).
- Download buttons for both **PDF** (`.pdf`) and **Markdown** (`.md`), plus a **Regenerate** option.

## Acceptance Criteria

- All 3 templates render cleanly for both `Letter` and `A4`.
- Only `approved` `ResumeVersion` records can be exported (or user is prompted to approve first).
- Generated PDF passes `PDFQualityReport` checks (selectable text, >= 95% content recall, embedded fonts, zero out-of-bounds/overlapping blocks).
- Both `.pdf` and `.md` downloads work reliably via validated API endpoints.
- Generated files persist locally under `storage/projects/{project_id}/exports/`.

## Export consistency repair

New exports persist immutable `structured_snapshot` and `markdown_snapshot` fields. Downloads tied to an export use those snapshots; direct version downloads continue using current edits. Migration backfills existing exports from their linked versions, so it cannot recover edits overwritten before migration. Generation and edits share the project lock, including the approval check.
