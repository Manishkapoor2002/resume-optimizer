# Resume Optimizer

A locally hosted, AI-powered Resume Analysis and Optimization Platform built with **FastAPI**, **React + TypeScript**, **SQLite**, **PyMuPDF**, **spaCy**, **WeasyPrint**, and the **Google Gemini API** (`google-genai`).

## Overview

Resume Optimizer transforms existing resumes (PDF, DOCX, TXT, Markdown, and scanned PDFs via OCR) into competitive, ATS-friendly resumes through an evidence-based workflow:

1. **Upload & Parse** — Extract resume sections into validated structured JSON with column-aware PDF parsing, OCR fallback, and manual editing.
2. **Analyze** — Combine deterministic checks, spaCy NLP, and Gemini reasoning (`gemini-3-flash-preview`) to identify strengths, weaknesses, and missing details.
3. **Score** — Evaluate the resume out of 100 across 9 canonical categories (`gemini-3.5-flash-lite`) from ATS Specialist, Technical Recruiter, and Hiring Manager perspectives.
4. **Interactive Feedback** — Answer targeted questions in small batches (`gemini-3-flash-preview`) and approve, modify, or reject improvement proposals without fabricating claims.
5. **Job Description Matching (Optional)** — Compare verified experience against a target job description (`gemini-3-flash-preview`) with a separate alignment score and unmentioned-skill confirmation gate.
6. **Rewrite & Edit** — Generate complete general or JD-tailored resumes (`gemini-3-flash-preview`) with bidirectional Markdown/JSON sync, single-section regeneration, version history, and an explicit approval gate.
7. **Design & Export PDF** — Render locally designed, offline-font PDFs (`Classic Professional`, `Modern Technical`, `Executive Professional`) in US Letter or A4 via Jinja2 + WeasyPrint with automated PyMuPDF quality checks and `.pdf`/`.md` downloads.
8. **Final Evaluation** — Re-score the actual generated `.pdf` artifact (`gemini-3-flash-preview`) using the identical Phase 4 rubric and compare original vs. final category and optional JD alignment deltas.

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
- [11-SECURITY-SPECIFICATION.md](docs/11-SECURITY-SPECIFICATION.md) — Authentication, tenant isolation, CSRF, quotas, upload hardening, headers, and CI/CD security spec

---

## 1. What You Need Before Starting (Prerequisites)

Ensure the following tools and system libraries are installed before setting up the project:

### Software Runtimes
- **Python 3.11+** (`3.12` tested) and [`uv`](https://docs.astral.sh/uv/) (or standard `python3 -m venv` + `pip`)
- **Node.js 20+** and **npm**
- **Google Gemini API Key** (`GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/)) — required for AI parsing, analysis, scoring, feedback, JD matching, rewriting, and final evaluation
- **Google Chrome / Chromium** (optional; used for running Playwright browser E2E tests)

### OS Native Dependencies

Install the native libraries required for **WeasyPrint** PDF rendering and (optionally) **Tesseract** scanned-PDF OCR:

#### Linux (Ubuntu / Debian)
```bash
sudo apt-get update
sudo apt-get install -y \
  tesseract-ocr \
  libpango-1.0-0 \
  libpangocairo-1.0-0 \
  libcairo2 \
  libgdk-pixbuf-2.0-0 \
  libffi-dev
```

#### macOS (Homebrew)
```bash
brew install pango cairo gdk-pixbuf libffi tesseract
```
*(Both `./run.sh` and `python3 run.py` automatically configure `DYLD_FALLBACK_LIBRARY_PATH` so WeasyPrint finds Homebrew libraries on Apple Silicon and Intel Macs.)*

#### Windows 10 / 11
1. **WeasyPrint (PDF export):** Install the **GTK3 Runtime** for Windows (`GTK for Windows Runtime Environment Installer` from [tschoonj/GTK-for-Windows-Runtime-Environment-Installer](https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases)), or via MSYS2 (`mingw-w64-x86_64-pango`). Ensure its `bin` folder is on your `PATH`.
2. **Tesseract OCR (optional, for scanned PDFs):** Install via winget (`winget install UB-Mannheim.TesseractOCR`) or the [UB-Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki). Default installs under `C:\Program Files\Tesseract-OCR\tesseract.exe` are detected automatically.

- **`libpango-*` / `libcairo2` / `libgdk-pixbuf-*` / `libffi-dev`:** Required by WeasyPrint to generate PDFs. Font assets (`Inter`, `Lato`, `Liberation Sans`, `Liberation Serif`) are already bundled locally under `backend/app/assets/fonts/`.
- **`tesseract-ocr`:** Optional unless uploading scanned/image-only PDFs; selectable-text PDF, DOCX, TXT, and MD files work without it.

---

## 2. How to Set Configurations (`.env`)

Configuration is loaded automatically from `.env` at the repository root (or `backend/.env`) using Pydantic Settings.

Create your local `.env` file from the template:

```bash
cp .env.example .env
```

Open `.env` and configure the following variables:

### Required AI Secret
```env
GEMINI_API_KEY="AIza..."
```
> Keep `GEMINI_API_KEY` strictly in `.env` on the backend. It is never exposed to the browser, API responses, or logs.

### Server, Security, Auth, CORS, Database & Storage
| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Runtime mode (`development`, `test`, `production`); enables fail-closed checks & disables `/docs` in production |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | FastAPI listen address & port |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | Strict explicit origin allowlist (`*` is rejected at startup) |
| `AUTH_SECRET_KEY` | *(required in prod)* | HS256 JWT/CSRF signing secret (`>= 32` random chars required when `APP_ENV=production`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Short-lived session token lifetime |
| `AI_DAILY_USER_QUOTA` | `100` | Per-user 24-hour AI call cap (`RATE_LIMIT_*` controls burst windows) |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/resume_optimizer.db` | Local SQLite database path |
| `STORAGE_PATH` | `./storage` | Local directory for uploads and generated PDFs |
| `MAX_FILE_SIZE_MB` | `10` | Maximum allowed resume/JD upload size in MB (`12 MB` total HTTP body limit) |

### Google Gemini Task Models & Temperatures
Any blank task variable falls back to `GEMINI_DEFAULT_MODEL` (`gemini-3.5-flash-lite`), and `AI_THINKING_LEVEL` defaults to `LOW` (`MINIMAL`/`LOW`/`MEDIUM`/`HIGH`) so Gemini reasoning models stay well within token and latency budgets:

| Task | Model Env Variable | Default Model | Temp Variable | Default Temp | Purpose |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Extraction** | `GEMINI_EXTRACTION_MODEL` | `gemini-3.5-flash-lite` | `AI_TEMPERATURE_EXTRACTION` | `0.0` | Fast Resume/JD parsing (`response_mime_type="application/json"` + `response_schema`) |
| **JD Matching** | `GEMINI_JD_MATCHING_MODEL` | `gemini-3-flash-preview` | `AI_TEMPERATURE_JD_MATCHING` | `0.2` | Analytical comparison between verified profile & JD requirements |
| **Analysis** | `GEMINI_ANALYSIS_MODEL` | `gemini-3-flash-preview` | `AI_TEMPERATURE_ANALYSIS` | `1.0` | Deep profile synthesis, red-flag detection & domain alignment |
| **Scoring** | `GEMINI_SCORING_MODEL` | `gemini-3.5-flash-lite` | `AI_TEMPERATURE_SCORING` | `0.0` | High-limit rubric scoring (`0–100`) across 9 categories |
| **Evaluation** | `GEMINI_EVALUATION_MODEL` | `gemini-3-flash-preview` | `AI_TEMPERATURE_EVALUATION` | `1.0` | Final PDF re-evaluation & conflicting-signal synthesis |
| **Feedback** | `GEMINI_FEEDBACK_MODEL` | `gemini-3-flash-preview` | `AI_TEMPERATURE_FEEDBACK` | `0.2` | Targeted missing-context questions & structured proposals |
| **Rewrite** | `GEMINI_REWRITE_MODEL` | `gemini-3-flash-preview` | `AI_TEMPERATURE_REWRITE` | `1.0` | Tailored resume rewriting with strict no-fabrication `system_instruction` |

---

## 3. First-Time Setup (One-Time Installation)

### Backend Setup
From the repository root:

#### Linux / macOS
```bash
cd backend

# 1. Create Python 3.12 virtual environment and install backend + dev dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# 2. Install spaCy English NLP model
uv pip install --python .venv/bin/python \
  https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl

# 3. Run Alembic migrations to initialize the SQLite database
.venv/bin/alembic upgrade head
```

*(Without `uv`, you can use `python3 -m venv .venv`, `.venv/bin/pip install -e ".[dev]"`, and `.venv/bin/pip install <spacy-wheel-url>`.)*

#### Windows (PowerShell)
```powershell
cd backend

# 1. Create Python 3.12 virtual environment and install backend + dev dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"

# 2. Install spaCy English NLP model
uv pip install --python .venv\Scripts\python.exe `
  https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl

# 3. Run Alembic migrations to initialize the SQLite database
.venv\Scripts\alembic.exe upgrade head
```

*(Without `uv`, you can use `py -3 -m venv .venv`, `.venv\Scripts\pip.exe install -e ".[dev]"`, and `.venv\Scripts\pip.exe install <spacy-wheel-url>`.)*

### Frontend Setup
From the repository root:

```bash
cd frontend
npm install
```

---

## 4. How to Run the Application

### Option A — One-Command Launcher (Recommended)
From the repository root, run the cross-platform launcher (runs Alembic migrations, starts the FastAPI backend, waits for health, and launches Vite):

- **All platforms (Windows / macOS / Linux):**
  ```bash
  python run.py
  ```
- **Windows PowerShell:**
  ```powershell
  .\run.ps1
  ```
- **Linux / macOS (Bash):**
  ```bash
  ./run.sh
  ```

- Pass `--no-reload`, `--skip-migrate`, `--backend-port <port>`, or `--frontend-port <port>` as needed (`python run.py --help` or `./run.sh --help` for options; PowerShell uses `-NoReload`, `-SkipMigrate`, `-BackendPort`, `-FrontendPort`).
- Press `Ctrl+C` to cleanly stop both servers.

### Option B — Manual Two-Terminal Launch
Run the backend API server and the Vite React frontend in two separate terminals from the repository root:

### Terminal 1 — Start Backend (Port `8000`)
```bash
# Linux / macOS:
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

# Windows PowerShell:
cd backend; .venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- API root: `http://127.0.0.1:8000/api/v1`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Health check endpoint: `http://127.0.0.1:8000/api/v1/health`

### Terminal 2 — Start Frontend (Port `5173`)
```bash
cd frontend
npm run dev
```
- Application UI: `http://localhost:5173`
- Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000` (configurable via `VITE_API_PROXY_TARGET`).

### Verify Startup
1. Open `http://localhost:5173` in your browser.
2. Create an account (minimum 10-character password) or sign in on the login screen.
3. Navigate to **Settings & AI** (`/settings`) in the sidebar.
4. Confirm **SQLite Database**, **SQLite Foreign Keys**, **WeasyPrint PDF Engine**, and **spaCy NLP Model** show **Ready**.
5. Click **Test Gemini Connection** to confirm your `GEMINI_API_KEY` and model configuration respond cleanly.

---

## 5. Privacy & Local Storage Disclosure

- Original uploaded resumes, parsed structures, rewritten versions, evaluations, and generated PDFs stay on local disk (`storage/`, `data/`) and SQLite.
- `storage/` is never mounted as a static web directory; file downloads use UUID-scoped API routes with filename sanitization and path-traversal protection.
- Raw resume binaries are **never** uploaded to Google Gemini; only required extracted text is transmitted after an explicit user privacy acknowledgment, with contact PII (`email`, `phone`) masked by default and restored locally.
- Deleting a project removes all SQLite records (via cascade delete) and purges `storage/projects/{project_id}/`.

---

## 6. Automated Testing & Verification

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

---

## 7. Troubleshooting

- **Pydantic Settings `SettingsError: error parsing value for field "cors_origins"`:**
  Use comma-separated origins in `.env` (for example `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`); avoid inline shell comments on the same line without quotes.
- **Database table missing (`no such table: resume_projects`):**
  Run `cd backend && .venv/bin/alembic upgrade head` before launching Uvicorn.
- **Tesseract OCR notice (`Tesseract OCR binary not detected`):**
  Install Tesseract (`sudo apt-get install tesseract-ocr` on Ubuntu/Debian, `brew install tesseract` on macOS, or `winget install UB-Mannheim.TesseractOCR` on Windows) if you need OCR for image-only/scanned PDFs; selectable-text PDF, DOCX, TXT, and MD uploads continue working without Tesseract.
- **WeasyPrint font or library errors:**
  - **Linux:** `sudo apt-get install libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf-2.0-0 libffi-dev`
  - **macOS:** `brew install pango cairo gdk-pixbuf libffi` (and launch with `python3 run.py` or `./run.sh` so `DYLD_FALLBACK_LIBRARY_PATH` includes `/opt/homebrew/lib:/usr/local/lib`)
  - **Windows:** Install the GTK3 Runtime for Windows and verify its `bin` folder is on `PATH`.
  Font assets (`Inter`, `Lato`, `Liberation Sans`, `Liberation Serif`) are already bundled locally under `backend/app/assets/fonts/`.
- **Gemini `429` quota/rate limits or `401`/`403` auth errors:**
  The centralized `GeminiClient` + `AIRouter` automatically retries transient `429`/`503` errors with exponential backoff and surfaces actionable structured error banners in the UI. Verify `GEMINI_API_KEY` in `.env` and test via **Settings & AI -> Test Gemini Connection**.
