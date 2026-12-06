# Resume Optimizer

A locally hosted, AI-powered Resume Analysis and Optimization Platform built with **FastAPI**, **React + TypeScript**, **SQLite**, **PyMuPDF**, **spaCy**, **WeasyPrint**, and the **Google Gemini API** (`google-genai`).

## Overview

Resume Optimizer transforms existing resumes (PDF, DOCX, TXT, Markdown, and scanned PDFs via OCR) into competitive, ATS-friendly resumes through a transparent, evidence-based workflow:

1. **Upload & Parse** — Extract resume sections into validated structured JSON with column-aware PDF parsing, OCR fallback, and manual editing.
2. **Analyze** — Combine deterministic rules, spaCy NLP, and Gemini deep reasoning (`gemini-4-hydrogen`) to identify strengths, weaknesses, and missing details.
3. **Score** — Evaluate the resume out of 100 across 9 canonical categories (`gemini-decision-1`) from ATS Specialist, Technical Recruiter, and Hiring Manager perspectives.
4. **Interactive Feedback** — Answer targeted questions in small batches (`gemini-3.8-flash`) and approve, modify, or reject improvement proposals without fabricating claims.
5. **Job Description Matching (Optional)** — Compare verified experience against a target job description (`gemini-3.8-flash`) with a separate alignment score and unmentioned-skill confirmation gate.
6. **Rewrite & Edit** — Generate complete general or JD-tailored resumes (`gemini-4-hydrogen`) with bidirectional Markdown/JSON sync, single-section regeneration, version history, and an explicit approval gate.
7. **Design & Export PDF** — Render locally designed, offline-font PDFs (`Classic Professional`, `Modern Technical`, `Executive Professional`) in US Letter or A4 via Jinja2 + WeasyPrint with automated PyMuPDF quality checks and `.pdf`/`.md` downloads.
8. **Final Evaluation** — Re-score the actual generated `.pdf` artifact (`gemini-4-hydrogen`) using the identical Phase 4 rubric and compare original vs. final category and optional JD alignment deltas.

## Documentation

All product requirements, architecture conventions, and phase specifications live in `docs/`:

- [00-PROJECT-OVERVIEW.md](docs/00-PROJECT-OVERVIEW.md) — Product requirements, user journey, and MVP scope
- [01-ARCHITECTURE-AND-SETUP.md](docs/01-ARCHITECTURE-AND-SETUP.md) — Project foundation, database, API conventions, and centralized AI client
- [02-RESUME-UPLOAD-AND-PARSING.md](docs/02-RESUME-UPLOAD-AND-PARSING.md) — Document ingestion, OCR, and structured extraction
- [03-RESUME-ANALYSIS.md](docs/03-RESUME-ANALYSIS.md) — Rule-based, NLP, and AI resume analysis
- [04-RESUME-CRITIC-AND-SCORING.md](docs/04-RESUME-CRITIC-AND-SCORING.md) — 100-point scoring rubric and reviewer perspectives
- [05-FEEDBACK-AND-QUESTIONING.md](docs/05-FEEDBACK-AND-QUESTIONING.md) — Interactive questioning and improvement proposals
- [06-JOB-DESCRIPTION-MATCHING.md](docs/06-JOB-DESCRIPTION-MATCHING.md) — Target job description matching and alignment scoring
- [07-RESUME-REWRITING.md](docs/07-RESUME-REWRITING.md) — Full resume rewriting, Markdown/JSON sync, and versioning
- [08-MARKDOWN-AND-PDF-GENERATION.md](docs/08-MARKDOWN-AND-PDF-GENERATION.md) — Templates, bundled fonts, WeasyPrint rendering, and PDF QA
- [09-FINAL-EVALUATION.md](docs/09-FINAL-EVALUATION.md) — Before/after evaluation on generated PDFs
- [10-TESTING-AND-RELEASE.md](docs/10-TESTING-AND-RELEASE.md) — Pytest, Vitest, Playwright E2E, security, and release checklist

## Prerequisites

- **Python** `3.11+` (`3.12` tested)
- **Node.js** `20+` and `npm`
- **Google Chrome / Chromium** (for Playwright E2E checks)
- **System Dependencies:**
  - `tesseract-ocr` (for scanned PDF OCR fallback)
  - WeasyPrint native libraries (`libpango-1.0-0`, `libpangocairo-1.0-0`, `libcairo2`, `libgdk-pixbuf-2.0-0`, `libffi-dev`)
  - spaCy English model (`en_core_web_sm`)
- **Google Gemini API Key** configured via `GEMINI_API_KEY` in backend `.env` (strictly backend-only; never exposed to frontend)

## Google Gemini API Configuration & Task Routing

Configure `.env` (or `backend/.env`) from `.env.example`:

- `GEMINI_API_KEY`: Your Google Gemini API key (leave empty when running offline deterministic/mocked tests)
- `GEMINI_DEFAULT_MODEL`: Default fallback model (`gemini-3.5-flash-lite`)

| Task | Env Variable | Default Model | Default Temperature | Purpose |
| :--- | :--- | :--- | :---: | :--- |
| **Extraction** | `GEMINI_EXTRACTION_MODEL` | `gemini-3.5-flash-lite` | `0.0` | Fast Resume/JD parsing with `response_mime_type="application/json"` & `response_schema` |
| **JD Matching** | `GEMINI_JD_MATCHING_MODEL` | `gemini-3.8-flash` | `0.2` | Analytical comparison between verified profile & JD requirements |
| **Analysis** | `GEMINI_ANALYSIS_MODEL` | `gemini-4-hydrogen` | `1.0` | Deep profile synthesis, red-flag detection & domain alignment |
| **Scoring** | `GEMINI_SCORING_MODEL` | `gemini-decision-1` | `0.0` | High-limit rubric scoring (`0–100`) across 9 categories |
| **Evaluation** | `GEMINI_EVALUATION_MODEL` | `gemini-4-hydrogen` | `1.0` | Final PDF re-evaluation & conflicting-signal synthesis |
| **Feedback** | `GEMINI_FEEDBACK_MODEL` | `gemini-3.8-flash` | `0.2` | Targeted missing-context questions & structured proposals |
| **Rewrite** | `GEMINI_REWRITE_MODEL` | `gemini-4-hydrogen` | `1.0` | Tailored resume rewriting with strict no-fabrication `system_instruction` |

## Privacy & Local Storage Disclosure

- Original uploaded resumes, parsed structures, rewritten versions, evaluations, and generated PDFs stay on local disk (`storage/`, `data/`) and SQLite.
- `storage/` is never mounted as a static web directory; file downloads use UUID-scoped API routes with filename sanitization and path-traversal protection.
- Raw resume binaries are **never** uploaded to Google Gemini; only required extracted text is transmitted after an explicit user privacy acknowledgment, with contact PII (`email`, `phone`) masked by default and restored locally.
- Deleting a project removes all SQLite records (via cascade delete) and purges `storage/projects/{project_id}/`.

## Local Development Setup

1. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Set GEMINI_API_KEY and optional model overrides in .env
   ```

2. **Backend (FastAPI + SQLite + Alembic):**
   ```bash
   cd backend
   uv venv --python 3.12 .venv
   uv pip install --python .venv/bin/python -e ".[dev]"
   uv pip install --python .venv/bin/python https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
   .venv/bin/alembic upgrade head
   .venv/bin/uvicorn app.main:app --reload --port 8000
   ```

3. **Frontend (Vite + React + TypeScript):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open `http://localhost:5173`.

## Automated Testing & Verification

```bash
# 1. Backend unit, API integration, security & performance suite + static checks
cd backend
.venv/bin/pytest
.venv/bin/mypy app
.venv/bin/ruff check app tests

# Optional live Gemini API smoke test (skipped by default):
RUN_LIVE_AI_TESTS=1 GEMINI_API_KEY="AIza..." .venv/bin/pytest -m integration

# 2. Frontend unit tests, TypeScript build & ESLint
cd frontend
npm test
npm run build
npm run lint

# 3. Full 13-step Playwright E2E browser suite (deterministic mocked Gemini router)
cd frontend
npm run test:e2e
```

## Troubleshooting

- **Pydantic Settings `SettingsError: error parsing value for field "cors_origins"`:**
  Use comma-separated origins in `.env` (for example `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`); avoid inline shell comments without quoting.
- **Tesseract OCR notice (`Tesseract OCR binary not detected`):**
  Install `tesseract-ocr` (`sudo apt-get install tesseract-ocr`) if you need OCR for image-only/scanned PDFs; selectable-text PDF, DOCX, TXT, and MD uploads continue working without Tesseract.
- **WeasyPrint font or library errors:**
  Install native Pango/Cairo packages (`libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf-2.0-0`). Font assets (`Inter`, `Lato`, `Liberation Sans`, `Liberation Serif`) are already bundled locally under `backend/app/assets/fonts/`.
- **Gemini `429` quota/rate limits or `401`/`403` auth errors:**
  The centralized `GeminiClient` + `AIRouter` automatically retries transient `429`/`503` errors with exponential backoff and surfaces actionable structured error banners in the UI. Verify `GEMINI_API_KEY` via **Settings & AI -> Test Gemini Connection**.
