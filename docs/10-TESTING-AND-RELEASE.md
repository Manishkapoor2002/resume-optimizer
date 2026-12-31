> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 10-TESTING-AND-RELEASE.md — Phase 10: Testing, Security, and Release

## Objective

Validate the entire application end-to-end—backend, frontend, AI integration, PDF pipeline, security, reliability, and documentation—before declaring the MVP complete.

## 1. Backend Testing (`Pytest` + `httpx.AsyncClient`)

Run unit and API integration tests under `backend/tests/` using mocked OpenRouter responses (`dependency_overrides` / mock AI router):
- File upload validation (valid types, oversized > 10 MB, invalid extension, magic-byte spoofing).
- Document parsing: text PDF, multi-column PDF, DOCX, TXT, MD, and scanned PDF via Tesseract OCR.
- `ParsedResume` extraction validation and PII masking before OpenRouter requests.
- OpenRouter centralized client: model routing, retry handler (`429`/`5xx`), timeout handling, JSON fence stripping, and token usage persistence (`AIUsageLog`).
- Deterministic analysis + scoring math (`overall_score == sum(9 categories)`).
- Feedback Q&A persistence, `enriched_profile_json` updates, and proposal approval/modification/rejection.
- Job description upload/paste parsing and alignment scoring.
- Resume rewriting, Markdown <-> `structured_json` synchronization, version history, and approval gate enforcement.
- Jinja2 + WeasyPrint PDF generation across all 3 templates (`Letter` and `A4`) and `PDFQualityReport` verification.
- Final PDF evaluation and project deletion (verifying both DB cascade and `storage/` cleanup).

**Test fixtures:** Generate or store deterministic sample files (`text.pdf`, `multicolumn.pdf`, `scanned.pdf`, `sample.docx`, `sample.txt`, `sample.md`, `corrupt.pdf`, `empty.txt`) in `backend/tests/fixtures/`.

**Live OpenRouter integration tests:** Isolate live API tests under `@pytest.mark.integration` and skip by default unless `RUN_LIVE_AI_TESTS=1` and `OPENROUTER_API_KEY` are explicitly set.

## 2. Frontend Testing (`Vitest` + `React Testing Library`)

Test components and state flows under `frontend/src/__tests__/`:
- Dashboard & project creation/deletion flows.
- Upload dropzone & file validation feedback.
- Workflow stepper navigation & stale-state indicators.
- Parsed resume editor, Analysis dashboard, and Scoring breakdown charts.
- Interactive Feedback Q&A + proposal approval/modification controls.
- JD matching view.
- Synchronized Markdown/structured editor & approval button state.
- Template selector, preview iframe, and download triggers.
- Error notifications and retry actions.

## 3. End-to-End Browser Testing (`Playwright`)

Automate the full 13-step user journey under `tests/e2e/` against a running FastAPI backend (with deterministic mocked OpenRouter responses) and Vite frontend:
1. Create project + acknowledge privacy notice.
2. Upload resume.
3. Inspect/edit parsed content.
4. Run analysis.
5. Generate critic score.
6. Answer/skip feedback questions.
7. Approve/modify improvement proposals.
8. Add optional job description and run matching.
9. Generate rewritten resume.
10. Edit content/Markdown and approve resume.
11. Select template and generate PDF (verify QA pass).
12. Re-evaluate final generated PDF and inspect score comparison.
13. Download `.pdf` and `.md` outputs, then test project deletion.

## 4. Security Testing

Verify via automated tests and checklist:
- `OPENROUTER_API_KEY` is never returned by any API endpoint, bundled into frontend assets, or printed in logs.
- Uploaded files are validated by extension, magic bytes, and 10 MB size limit.
- Filenames are sanitized and stored under UUID prefixes (`storage/projects/{id}/...`) with path-traversal protection (`..` rejected).
- `storage/` is never exposed directly as an unauthenticated static mount.
- Project deletion removes all SQLite records and local directories on disk.
- External AI requests never transmit binary files and mask contact PII where configured.
- Jinja2 HTML templates escape user/AI strings to prevent HTML/CSS injection into WeasyPrint.

## 5. Reliability & Failure-Mode Testing

Verify clean error codes (`{error: {code, message, retryable}}`) and UI recovery/retry options for:
- Invalid OpenRouter API key (`401`/`403`).
- Rate limits (`429` with retry backoff).
- Network failure / provider `503` / model unavailable (`404`).
- Malformed JSON returned by AI.
- Request timeout.
- Empty resume, corrupted PDF, password-protected PDF.
- Tesseract OCR unavailable or failing.
- WeasyPrint PDF rendering failure or Markdown sync validation error.

## 6. Performance Targets

Evaluate and document measured baselines without sacrificing accuracy:
- Non-AI API endpoints (CRUD, saves, downloads): `< 500 ms` p95.
- Text PDF/DOCX extraction (non-OCR): `< 2 s` for typical 1–3 page resumes.
- WeasyPrint PDF generation + PyMuPDF QA checks: `< 4 s`.
- UI remains responsive (loading indicators, locked duplicate submissions) during AI operations.

## 7. Documentation

Complete `README.md` (and verify alignment with `docs/`):
- Prerequisites (Python, Node, Tesseract, WeasyPrint OS libs, spaCy model) and single-command local setup or `docker-compose.yml`.
- OpenRouter configuration guide and supported model env vars.
- Local development and test execution commands (`pytest`, `vitest`, `playwright`).
- Troubleshooting guide (WeasyPrint/Tesseract/OpenRouter common issues).
- Privacy & data-handling disclosure.

## 8. Final Release Checklist

- [ ] All development phases (1–10) complete.
- [ ] All Pytest, Vitest, and Playwright E2E tests pass.
- [ ] Live OpenRouter smoke test verified (when key provided).
- [ ] API keys remain strictly backend-only and absent from logs.
- [ ] All resume formats (`PDF`, `DOCX`, `TXT`, `MD`, scanned PDF OCR) work.
- [ ] Resume analysis and 9-category scoring work consistently.
- [ ] Interactive feedback Q&A and proposal workflow work.
- [ ] Optional JD matching works without fabricating skills.
- [ ] Rewriting, Markdown/JSON sync, versioning, and approval gate work.
- [ ] All 3 PDF templates (`Letter`/`A4`), PDF QA checks, and `.pdf`/`.md` downloads work.
- [ ] Final evaluation re-scores the actual generated PDF accurately.
- [ ] Project persistence and full deletion work cleanly.
- [ ] `README.md` and `docs/` are complete and accurate.

## Final Instruction

Do not declare the application production-ready merely because the frontend renders. Every core feature must be implemented, integrated end-to-end, and verified with passing automated tests. Provide a final implementation report with completed features, known limitations, exact test commands/results, and local deployment instructions.
