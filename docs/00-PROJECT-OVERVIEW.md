> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 00-PROJECT-OVERVIEW.md — Resume Optimizer Product Requirements

## Objective

Build a locally hosted resume intelligence platform that transforms existing resumes into competitive, ATS-friendly professional resumes without fabricating qualifications or metrics.

## Core User Journey

1. Create a resume project (optionally specifying a target role/seniority) and upload an existing resume.
2. Parse and review extracted structured resume content (edit/correct any extraction mistakes).
3. Run resume analysis (rule-based + NLP + AI).
4. Receive a critical evaluation and 100-point score.
5. Answer targeted questions about missing context and approve, reject, or modify improvement proposals.
6. Optionally provide one or more target job descriptions to create job-tailored alignment analyses and resume branches (keeping the general resume separate).
7. Generate a completely rewritten resume, inspect change summaries, and edit/approve content.
8. Select a template and export Markdown and validated, ATS-friendly PDFs.
9. Re-evaluate the generated PDF with the identical scoring rubric and compare original vs. final scores (with the option to iterate back to rewriting).

## Product Principles

- Accuracy over exaggerated claims.
- Recruiter-focused writing.
- ATS-friendly formatting.
- Evidence-based resume improvements.
- Interactive user feedback.
- Local document storage.
- Configurable OpenRouter models.
- Transparent evaluation methodology.

## User Types & Scope Boundaries

- **Initial release:** Single-user local application (authentication is not required for the MVP).
- **Language scope (MVP):** English-language resumes and job descriptions (matching `en_core_web_sm` and Tesseract `eng` defaults).
- **Upload limits:** Maximum 10 MB per uploaded resume or job description file.
- **Runtime environment:** Local Python + Node.js (or Docker Compose) with native OS dependencies for Tesseract OCR and WeasyPrint.

## Core Modules & Phase Mapping

| Module | Responsibility | Spec Document |
| :--- | :--- | :--- |
| Foundation & AI Router | App skeleton, SQLite DB, OpenRouter client, model registry | [01-ARCHITECTURE-AND-SETUP.md](01-ARCHITECTURE-AND-SETUP.md) |
| Resume Manager & Parser | Upload, validate, store, OCR, and extract structured resume JSON | [02-RESUME-UPLOAD-AND-PARSING.md](02-RESUME-UPLOAD-AND-PARSING.md) |
| Resume Analyzer | Identify strengths, weaknesses, and missing context | [03-RESUME-ANALYSIS.md](03-RESUME-ANALYSIS.md) |
| Resume Critic | Score resume quality out of 100 across 9 categories | [04-RESUME-CRITIC-AND-SCORING.md](04-RESUME-CRITIC-AND-SCORING.md) |
| Feedback Engine | Ask targeted questions, collect answers, manage proposals | [05-FEEDBACK-AND-QUESTIONING.md](05-FEEDBACK-AND-QUESTIONING.md) |
| Job Matcher | Compare verified profile against target job descriptions | [06-JOB-DESCRIPTION-MATCHING.md](06-JOB-DESCRIPTION-MATCHING.md) |
| Resume Writer | Rewrite complete resume with versioning and Markdown/JSON sync | [07-RESUME-REWRITING.md](07-RESUME-REWRITING.md) |
| PDF Generator | Render Jinja2/WeasyPrint PDFs with bundled fonts and QA checks | [08-MARKDOWN-AND-PDF-GENERATION.md](08-MARKDOWN-AND-PDF-GENERATION.md) |
| Evaluation Engine | Re-evaluate final PDF and compare original vs. final scores | [09-FINAL-EVALUATION.md](09-FINAL-EVALUATION.md) |
| QA & Release | Unit, integration, Playwright E2E, security, and docs | [10-TESTING-AND-RELEASE.md](10-TESTING-AND-RELEASE.md) |

## Functional Requirements

- Support `PDF`, `DOCX`, `TXT`, and `Markdown` uploads.
- Support scanned PDFs through Tesseract OCR.
- Preserve the original uploaded resume immutably.
- Maintain version history for rewritten resumes and evaluations.
- Allow users to edit extracted data and rewritten resume content.
- Allow users to approve, reject, or modify improvement suggestions.
- Support separating a general resume version from job-specific tailored versions.
- Support multiple PDF templates (`Classic Professional`, `Modern Technical`, `Executive Professional`).
- Allow full project deletion (database records + local files).
- Persist workflow progress across page reloads and restarts.

## Non-Functional Requirements

- Modular architecture with strict separation of routes, business services, AI services, and document processors.
- Local-first document processing and storage.
- Secure API key management (backend-only environment variables).
- Configurable AI models per workflow task.
- Graceful error recovery, retries, and stale-state handling.
- Automated unit, integration, and end-to-end testing.
- Responsive interface with clear loading and progress states.

## MVP Success Criteria

A user must be able to upload a resume, inspect/edit parsed data, receive an analysis and score, answer feedback questions, optionally match against a job description, generate and edit an improved resume, download its validated PDF and Markdown, and compare original vs. final PDF scores—with all operations working reliably end-to-end.
