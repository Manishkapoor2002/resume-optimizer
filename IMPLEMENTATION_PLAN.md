# Phase 1 Implementation Plan

## Project Structure to Create

```
frontend/
├── index.html
├── package.json
├── tsconfig.json
├── tsconfig.node.json
├── vite.config.ts
├── tailwind.config.js
├── postcss.config.js
├── .eslintrc.cjs
├── .prettierrc
├── public/
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── index.css
    ├── vite-env.d.ts
    ├── components/
    │   ├── ui/ (shadcn components)
    │   ├── layout/
    │   ├── projects/
    │   └── common/
    ├── hooks/
    ├── lib/
    │   ├── api.ts
    │   └── utils.ts
    ├── types/
    ├── pages/
    │   ├── Dashboard.tsx
    │   ├── ProjectDetail.tsx
    │   └── Settings.tsx
    └── contexts/

backend/
├── pyproject.toml
├── alembic.ini
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
├── tests/
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_config.py
│   └── test_ai_client.py
├── app/
│   ├── main.py
│   ├── api/
│   │   └── v1/
│   │       ├── router.py
│   │       └── routes/
│   │           ├── health.py
│   │           ├── projects.py
│   │           ├── resumes.py
│   │           ├── analysis.py
│   │           ├── scoring.py
│   │           ├── feedback.py
│   │           ├── jobs.py
│   │           ├── rewrite.py
│   │           ├── export.py
│   │           ├── evaluation.py
│   │           └── settings.py
│   ├── assets/
│   │   └── fonts/
│   ├── templates/
│   │   └── pdf/
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── errors.py
│   │   └── logging.py
│   ├── db/
│   │   ├── database.py
│   │   └── models/
│   │       ├── __init__.py
│   │       ├── base.py
│   │       ├── project.py
│   │       ├── document.py
│   │       ├── analysis.py
│   │       ├── score.py
│   │       ├── feedback.py
│   │       ├── job.py
│   │       ├── version.py
│   │       ├── generated.py
│   │       └── usage.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── health.py
│   │   ├── project.py
│   │   ├── document.py
│   │   ├── analysis.py
│   │   ├── score.py
│   │   ├── feedback.py
│   │   ├── job.py
│   │   ├── version.py
│   │   ├── generated.py
│   │   └── usage.py
│   ├── services/
│   │   ├── storage.py
│   │   ├── documents/
│   │   └── ai/
│   │       ├── __init__.py
│   │       ├── client.py
│   │       ├── model_config.py
│   │       ├── router.py
│   │       ├── response_parser.py
│   │       ├── retry_handler.py
│   │       └── prompts/
│   └── utils/
│       └── __init__.py
├── storage/
└── .env.example

docs/ (already exists)
```

## Implementation Order

### Backend First
1. Create backend directory structure
2. Create pyproject.toml with dependencies
3. Create core configuration (config.py, security.py, errors.py, logging.py)
4. Create database setup (database.py, models)
5. Create Alembic setup (alembic.ini, env.py, initial migration)
5. Create Pydantic schemas
6. Create API routes (health, projects, settings)
7. Create AI services (client, model_config, router, response_parser, retry_handler)
8. Create storage service
9. Create main.py with FastAPI app
10. Write backend tests
11. Run backend tests

### Frontend Second
1. Create frontend directory structure with Vite + React + TypeScript
2. Configure Tailwind CSS, Shadcn UI, ESLint, Prettier
3. Create API client with types
4. Create UI components (layout, project dashboard, workflow stepper)
5. Create pages (Dashboard, ProjectDetail, Settings)
6. Create health status banner
7. Create privacy disclosure modal
8. Write frontend tests
9. Run frontend tests

### Integration
1. Test end-to-end (backend + frontend)
2. Verify health endpoint works
3. Verify OpenRouter test endpoint works
4. Verify database migrations work

## Acceptance Criteria Checklist

- [ ] Frontend builds and starts successfully (`npm run dev` / `npm run build`)
- [ ] Backend starts successfully (`uvicorn app.main:app`) and `/api/v1/health` reports accurate system capabilities
- [ ] SQLite database initializes via Alembic migrations with foreign keys enforced
- [ ] OpenRouter connection test endpoint works and fails cleanly on invalid credentials
- [ ] Model configuration registry resolves task-specific and default models
- [ ] API errors conform to the standard error envelope
- [ ] API key is never exposed to the browser or logs
- [ ] Initial backend (Pytest) and frontend (Vitest) automated tests pass