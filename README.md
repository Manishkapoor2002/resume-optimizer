# Resume Optimizer

A locally hosted, AI-powered Resume Analysis and Optimization Platform built with **FastAPI**, **React + TypeScript**, **SQLite**, **WeasyPrint**, and **OpenRouter**.

## Overview

Resume Optimizer transforms existing resumes (PDF, DOCX, TXT, Markdown, and scanned PDFs via OCR) into competitive, ATS-friendly resumes through a structured, evidence-based workflow:

1. **Upload & Parse** — Extract resume sections into validated structured JSON with manual review/editing.
2. **Analyze** — Combine deterministic rules, spaCy NLP, and OpenRouter reasoning to identify strengths, weaknesses, and missing details.
3. **Score** — Evaluate the resume out of 100 across 9 weighted categories from ATS Specialist, Technical Recruiter, and Hiring Manager perspectives.
4. **Interactive Feedback** — Answer targeted questions in small batches and approve, reject, or modify improvement proposals without fabricating claims.
5. **Job Description Matching (Optional)** — Compare verified experience against a target job description with a separate alignment score.
6. **Rewrite & Edit** — Generate a complete rewritten resume with live editing, section regeneration, change tracking, and version history.
7. **Export PDF** — Render professionally styled, ATS-friendly PDFs using Jinja2 + WeasyPrint with automated PDF quality checks.
8. **Final Evaluation** — Re-score the generated PDF using the exact same rubric to verify improvements.

## Documentation

All product requirements, architecture rules, and phase specifications live in `docs/`:

- [00-PROJECT-OVERVIEW.md](docs/00-PROJECT-OVERVIEW.md) — Product requirements, user journey, and MVP scope
- [01-ARCHITECTURE-AND-SETUP.md](docs/01-ARCHITECTURE-AND-SETUP.md) — Project foundation, database, API conventions, and OpenRouter client
- [02-RESUME-UPLOAD-AND-PARSING.md](docs/02-RESUME-UPLOAD-AND-PARSING.md) — Document ingestion, OCR, and structured extraction
- [03-RESUME-ANALYSIS.md](docs/03-RESUME-ANALYSIS.md) — Rule-based, NLP, and AI resume analysis
- [04-RESUME-CRITIC-AND-SCORING.md](docs/04-RESUME-CRITIC-AND-SCORING.md) — 100-point scoring rubric and reviewer perspectives
- [05-FEEDBACK-AND-QUESTIONING.md](docs/05-FEEDBACK-AND-QUESTIONING.md) — Interactive questioning and improvement proposals
- [06-JOB-DESCRIPTION-MATCHING.md](docs/06-JOB-DESCRIPTION-MATCHING.md) — Target job description matching and alignment scoring
- [07-RESUME-REWRITING.md](docs/07-RESUME-REWRITING.md) — Full resume rewriting, Markdown/JSON sync, and versioning
- [08-MARKDOWN-AND-PDF-GENERATION.md](docs/08-MARKDOWN-AND-PDF-GENERATION.md) — Templates, bundled fonts, WeasyPrint rendering, and PDF QA
- [09-FINAL-EVALUATION.md](docs/09-FINAL-EVALUATION.md) — Before/after evaluation on generated PDFs
- [10-TESTING-AND-RELEASE.md](docs/10-TESTING-AND-RELEASE.md) — Pytest, Vitest, Playwright E2E, security, and release checklist

## Prerequisites (Planned Setup)

- **Python** 3.11+
- **Node.js** 20+
- **System Dependencies:**
  - `tesseract-ocr` (for scanned PDF OCR)
  - WeasyPrint native libraries (`libpango-1.0-0`, `libpangocairo-1.0-0`, `libcairo2`, `libgdk-pixbuf-2.0-0`, `libffi-dev`)
  - spaCy English model (`en_core_web_sm`)
- **OpenRouter API Key** (configured via backend `.env`; never exposed to the frontend)

## Privacy & Local Storage

- Original resumes, parsed data, versions, and generated PDFs are stored locally on disk and in SQLite.
- Raw resume files are **never** uploaded to OpenRouter; only necessary extracted text (with configurable PII contact-field masking) is sent for AI analysis, scoring, questioning, JD matching, and rewriting.
- Users can delete any project and all associated local files at any time.

> *Installation, local development commands, and troubleshooting instructions will be finalized alongside Phase 1 and Phase 10 implementation.*
