> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 01-ARCHITECTURE-AND-SETUP.md — Phase 1: Project Foundation

## Objective

Create the frontend, backend, database, Alembic migrations, API conventions, configuration, and centralized OpenRouter integration ready for end-to-end development.

## Tasks

### 1. Project Initialization

Create the repository layout:

```text
frontend/
backend/
docs/
storage/
tests/
└── e2e/
.env.example
docker-compose.yml (optional/recommended for reproducible Tesseract + WeasyPrint runtime)
```

Initialize:
- **Frontend:** Vite + React + TypeScript (`strict: true`) + Tailwind CSS + Shadcn UI + Lucide Icons + Vitest/RTL.
- **Backend:** Python 3.11+ + FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic + Pytest.

### 2. Backend Architecture

Create:

```text
backend/
├── alembic/
├── alembic.ini
├── pyproject.toml (or requirements.txt)
├── tests/
└── app/
    ├── main.py
    ├── api/
    │   └── v1/
    │       ├── router.py
    │       └── routes/
    │           ├── health.py
    │           ├── projects.py
    │           ├── resumes.py
    │           ├── analysis.py
    │           ├── scoring.py
    │           ├── feedback.py
    │           ├── jobs.py
    │           ├── rewrite.py
    │           ├── export.py
    │           ├── evaluation.py
    │           └── settings.py
    ├── assets/
    │   └── fonts/
    ├── templates/
    │   └── pdf/
    ├── core/
    │   ├── config.py
    │   ├── security.py
    │   ├── errors.py
    │   └── logging.py
    ├── db/
    │   ├── database.py
    │   └── models/
    ├── schemas/
    ├── services/
    │   ├── storage.py
    │   ├── documents/
    │   └── ai/
    │       ├── client.py
    │       ├── model_config.py
    │       ├── router.py
    │       ├── response_parser.py
    │       ├── retry_handler.py
    │       └── prompts/
    └── utils/
```

### 3. API Conventions & Error Handling

- Prefix all endpoints with `/api/v1`.
- Configure CORS for the local frontend origin (`http://localhost:5173`) and configure a Vite dev proxy for `/api` -> `http://localhost:8000`.
- Never mount `storage/` as an unguarded static directory; serve previews and downloads through validated `/api/v1/...` routes.
- Return consistent JSON errors across all endpoints:

```json
{
  "error": {
    "code": "OPENROUTER_RATE_LIMITED",
    "message": "AI provider rate limit exceeded. Please retry shortly.",
    "retryable": true,
    "details": {}
  }
}
```

- Provide a system capability & health endpoint `GET /api/v1/health` returning:
  - Database connectivity status.
  - OpenRouter configuration status (boolean `api_key_configured`, active model registry—**never** the raw API key).
  - System runtime capabilities: `tesseract_available`, `weasyprint_available`, `spacy_model_loaded`.

### 4. OpenRouter Client

Implement a centralized async OpenRouter client using `AsyncOpenAI` (`openai` SDK).

Requirements:
- Configure `base_url` (`https://openrouter.ai/api/v1`) and attribution headers (`HTTP-Referer`, `X-Title`).
- Load API key securely from backend environment variables via `pydantic-settings`.
- Support task-specific model names, system/user messages, configurable temperature, `max_tokens`, and request timeouts.
- Support structured JSON output with graceful fallback when a model does not support `response_format={"type": "json_object"}`.
- Implement exponential backoff retry handling in `retry_handler.py` for transient `429` rate limits and `5xx` errors; fail fast on `401`/`403` invalid API key or `404` invalid model.
- After retries or repair attempts are exhausted for a task-specific model's transient `5xx` error, rate-limit/daily-quota `429`, `404` unavailable model, timeout, or malformed structured output, retry the task once with the configured default model when it differs; surface the sanitized provider error if fallback also fails.
- Handle malformed JSON responses with repair/validation errors.
- Track token usage (`prompt_tokens`, `completion_tokens`, `total_tokens`, `model`, `task_type`) in `AIUsageLog`.
- Provide `POST /api/v1/settings/test-openrouter` to test connectivity cleanly.

### 5. Model Configuration

Create a model registry (`model_config.py`) where each AI task resolves its model independently with fallback to `OPENROUTER_DEFAULT_MODEL`:
- `extraction` (`OPENROUTER_EXTRACTION_MODEL`)
- `analysis` (`OPENROUTER_ANALYSIS_MODEL`)
- `scoring` (`OPENROUTER_SCORING_MODEL`)
- `feedback` (`OPENROUTER_FEEDBACK_MODEL`)
- `jd_matching` (`OPENROUTER_JD_MATCHING_MODEL`)
- `rewrite` (`OPENROUTER_REWRITE_MODEL`)
- `evaluation` (`OPENROUTER_EVALUATION_MODEL`)

Do not hardcode model names anywhere in business services or routes.

### 6. Database Schema & State Management

Configure SQLite with `WAL` mode and `PRAGMA foreign_keys=ON`. Manage schema versions with Alembic.

Core entities (all with `id`, `created_at`, `updated_at`, and cascading deletes on project deletion):
- **`ResumeProject`**: `title`, `target_role`, `target_seniority`, `current_stage` (workflow enum), `is_analysis_stale`, `is_score_stale`, `privacy_acknowledged_at`.
- **`ResumeDocument`**: `project_id` (FK), `original_filename`, `stored_path`, `mime_type`, `file_size_bytes`, `extraction_method` (`pymupdf|ocr|docx|text`), `extracted_text`, `parsed_json`, `enriched_profile_json`, `extraction_status`, `processing_metadata`.
- **`ResumeAnalysis`**: `project_id` (FK), `document_id` (FK), `deterministic_signals_json`, `analysis_json`, `model_used`, `is_stale`.
- **`ResumeScore`**: `project_id` (FK), `version_id` (nullable FK for final evals), `evaluation_target` (`original|final`), `overall_score`, `categories_json`, `reviewer_perspectives_json`, `full_report_json`, `is_stale`.
- **`ResumeFeedback`**: `project_id` (FK), `questions_json`, `proposals_json`, `current_batch`, `status`.
- **`JobDescription`**: `project_id` (FK), `title`, `company`, `raw_text`, `source_type` (`pasted|uploaded`), `parsed_requirements_json`, `match_results_json`, `alignment_score`.
- **`ResumeVersion`**: `project_id` (FK), `job_description_id` (nullable FK; `null` = general resume), `parent_version_id` (nullable FK), `version_number`, `structured_json`, `markdown_content`, `change_summary_json`, `approval_status` (`draft|approved`), `approved_at`.
- **`GeneratedDocument`**: `project_id` (FK), `version_id` (FK), `template_id`, `page_size` (`letter|a4`), `ats_mode`, `pdf_path`, `qa_report_json`, `qa_status` (`passed|warn|failed`).
- **`AIUsageLog`**: `project_id` (nullable FK), `task_type`, `model`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`, `success`, `error_code`.

**Workflow stage enum (`current_stage`):**
`created` -> `uploaded` -> `parsed` -> `analyzed` -> `scored` -> `feedback` -> `jd_matched` (optional) -> `rewritten` -> `exported` -> `evaluated`

**Stale-state & concurrency rules:**
- Guard long-running project mutations (`parse`, `analyze`, `score`, `rewrite`, `export`, `evaluate`) with a per-project operation lock to prevent duplicate concurrent AI runs.
- Editing earlier artifacts (e.g., `parsed_json` or `enriched_profile_json`) marks downstream analysis/scores as `is_stale = true` without deleting historical records.

### 7. Frontend Foundation

Build:
- Dashboard (project list, create project, delete project with confirmation).
- Sidebar & responsive layout.
- Project navigation & `WorkflowStepper` progress component (reflecting `current_stage` and stale indicators).
- System status banner (surfacing `/api/v1/health` warnings if OpenRouter key, Tesseract, or WeasyPrint is missing).
- Privacy disclosure modal/notice before the first AI operation on a project.
- Reusable loading indicators, toast/banner error notifications with retry actions, and typed API client.

### 8. Configuration

Create `.env.example` matching all environment variables defined in `CLAUDE.md`. Never commit `.env`.

## Acceptance Criteria

- Frontend builds and starts successfully (`npm run dev` / `npm run build`).
- Backend starts successfully (`uvicorn app.main:app`) and `/api/v1/health` reports accurate system capabilities.
- SQLite database initializes via Alembic migrations with foreign keys enforced.
- OpenRouter connection test endpoint works and fails cleanly on invalid credentials.
- Model configuration registry resolves task-specific and default models.
- API errors conform to the standard error envelope.
- API key is never exposed to the browser or logs.
- Initial backend (Pytest) and frontend (Vitest) automated tests pass.

## Deliverables

A working, tested application foundation ready for resume ingestion.
