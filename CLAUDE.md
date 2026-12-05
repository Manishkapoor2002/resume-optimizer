# Resume Optimizer — Project Instructions

## 1. Project Mission

Build a locally hosted, AI-powered Resume Analysis and Optimization Platform.

The platform must:
- Parse existing resumes (`PDF`, `DOCX`, `TXT`, `MD`, and scanned PDFs via OCR).
- Analyze resume quality using deterministic rules, NLP, and AI.
- Critically evaluate and score resumes out of 100.
- Collect missing information through intelligent questioning.
- Optimize resumes for optional target job descriptions without fabricating claims.
- Rewrite complete resumes with version history and edit preservation.
- Generate professionally designed, ATS-friendly PDFs.
- Compare original and improved PDF resumes using an identical scoring rubric.

## 2. Mandatory Development Rules

- Read this file before starting any development task.
- Read the relevant documentation in `docs/` before implementing a feature.
- Follow the documented architecture and canonical JSON schemas.
- Never implement multiple development phases simultaneously unless explicitly requested.
- Never skip acceptance criteria.
- Never mark incomplete features as completed.
- Never use mock data in production functionality.
- Write modular, reusable, maintainable code.
- Use type hints in Python (strict Pydantic v2 validation) and strict TypeScript (`strict: true`).
- Validate all API inputs and AI outputs server-side.
- Write tests alongside implementations.
- Do not overwrite existing working functionality without justification.
- Update documentation when architecture or implementation changes.
- Ask questions only when a decision genuinely blocks implementation.

## 3. Technology Stack

### Frontend
- **Build tool:** Vite
- **Framework:** React + TypeScript (`strict: true`)
- **Styling & UI:** Tailwind CSS, Shadcn UI, Lucide Icons
- **Testing:** Vitest, React Testing Library, Playwright (E2E)

### Backend
- **Runtime:** Python 3.11+
- **Framework:** FastAPI (async routes for I/O and AI requests)
- **Validation:** Pydantic v2
- **Database:** SQLAlchemy 2.x + Alembic (versioned migrations) + SQLite (`WAL` mode and `PRAGMA foreign_keys=ON`)
- **Testing:** Pytest, `httpx.AsyncClient`

### AI Integration
- OpenRouter API (`https://openrouter.ai/api/v1`)
- OpenAI-compatible async SDK (`AsyncOpenAI`)
- Configurable AI models per task
- Structured JSON responses validated server-side

### Document Processing & NLP
- `PyMuPDF` (`fitz`) — PDF text extraction, column-aware block ordering, page rasterization, and PDF QA checks
- `python-docx` — DOCX text extraction
- `pytesseract` + `tesseract-ocr` — OCR for scanned PDFs (`eng` default)
- `spaCy` (`en_core_web_sm` pinned model, with graceful fallback error if missing)
- `Jinja2` — HTML template rendering
- `WeasyPrint` — HTML/CSS to PDF generation using locally bundled fonts

## 4. OpenRouter Integration Rules

All AI operations must use OpenRouter.

- **Base URL:** `https://openrouter.ai/api/v1`
- **API key:**
  - Store in backend environment variables (`.env`, loaded via `pydantic-settings`).
  - Never expose in frontend code or API responses.
  - Never commit secrets to Git.
  - Never print API keys or full Authorization headers in logs.

### Environment Variables

```env
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_SITE_URL=http://localhost:5173
OPENROUTER_APP_NAME=Resume Optimizer
OPENROUTER_TIMEOUT_SECONDS=60
OPENROUTER_MAX_RETRIES=3

OPENROUTER_DEFAULT_MODEL=
OPENROUTER_EXTRACTION_MODEL=
OPENROUTER_ANALYSIS_MODEL=
OPENROUTER_SCORING_MODEL=
OPENROUTER_FEEDBACK_MODEL=
OPENROUTER_JD_MATCHING_MODEL=
OPENROUTER_REWRITE_MODEL=
OPENROUTER_EVALUATION_MODEL=
```

### Centralized AI Service

Never instantiate separate AI clients inside individual business services. Use a centralized AI service:

```text
backend/app/services/ai/
├── client.py
├── model_config.py
├── router.py
├── response_parser.py
├── retry_handler.py
└── prompts/
```

The AI service must support:
- Task-based configurable models with fallback to `OPENROUTER_DEFAULT_MODEL`.
- Async execution (`AsyncOpenAI`) with configurable request timeouts.
- Exponential backoff retry policies for transient rate limits (429) and 5xx provider errors.
- Token usage tracking persisted per call (`prompt_tokens`, `completion_tokens`, `total_tokens`, `model`, `task_type`).
- Server-side JSON extraction and Pydantic schema validation (stripping markdown fences if returned).
- Clear, sanitized provider error reporting without leaking keys.
- Task-appropriate generation parameters (e.g., `temperature=0.0` for extraction/scoring/evaluation, higher controlled temperature for rewriting).
- Graceful handling when a chosen model does not support `response_format={"type": "json_object"}` (fallback to prompt-enforced JSON + server-side parser/repair retry).

## 5. Development Workflow

For each development stage:
1. Read the corresponding documentation in `docs/`.
2. Inspect the existing project.
3. Identify reusable components and shared schemas.
4. Prepare an implementation plan.
5. Implement the backend (including Alembic migrations if models change).
6. Implement the frontend.
7. Integrate and verify end-to-end functionality.
8. Write and execute automated tests.
9. Fix errors and verify all acceptance criteria.
10. Update documentation if contracts changed.

## 6. Architecture Rules

Separate responsibilities into:
- API routes (`backend/app/api/v1/routes/`)
- Business services (`backend/app/services/`)
- AI services (`backend/app/services/ai/`)
- Data models (`backend/app/db/models/`)
- Pydantic schemas (`backend/app/schemas/`)
- Document processing (`backend/app/services/documents/`)
- Storage management (`backend/app/services/storage.py`)
- Frontend components & API client (`frontend/src/`)

Additional rules:
- Keep AI prompting separate from business logic.
- Use FastAPI dependency injection for DB sessions and services.
- Use versioned Alembic database migrations when schema changes require them.
- Protect long-running AI/OCR/PDF endpoints against duplicate submissions (idempotency / job status locking per project).

## 7. Security & Privacy Rules

- Resume files and generated PDFs must remain locally stored under `storage/`.
- Do not transmit original binary files directly to OpenRouter.
- Extract only the necessary resume text for AI requests; mask or omit sensitive contact PII (`email`, `phone`, `street_address`) when running analysis/scoring/JD-matching prompts and re-attach locally when needed.
- Clearly disclose in the UI before the user triggers AI processing that extracted text is sent to OpenRouter.
- Provide full project deletion that removes both database rows and local files on disk.
- Sanitize filenames, enforce UUID storage prefixes, validate file extensions and magic bytes, and cap file size at 10 MB.
- Never mount `storage/` as an unguarded static directory; serve previews/downloads through validated API endpoints.
- Never trust AI-generated content without Pydantic validation.
- Never fabricate qualifications, dates, job titles, skills, or numerical metrics.

## 8. Completion Reporting

After each stage, report:
- Features implemented.
- Files created or modified.
- Tests executed and exact test results.
- Known limitations.
- Acceptance criteria status.
- Recommended next stage.

Do not begin the next stage automatically; wait for explicit user approval.

## 9. Source of Truth

The files in `docs/` define the product requirements and canonical schemas.

If implementation conflicts with documented requirements:
1. Identify the conflict.
2. Explain the impact.
3. Recommend a solution.
4. Wait for approval if the change affects architecture or product behavior.

Build a working, production-quality application rather than a collection of disconnected prototypes.
