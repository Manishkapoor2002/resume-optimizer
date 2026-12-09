# Detailed Implementation Plan for Three Tasks

## 1. Project Architecture Overview

### Frontend Architecture
- **Framework**: React 18 + TypeScript (strict mode) + Vite
- **State Management**: React useState/useReducer + Context API (AuthContext, ThemeContext)
- **Routing**: React Router v6
- **UI Components**: Shadcn UI + Tailwind CSS + Lucide Icons
- **API Client**: Custom fetch wrapper in `frontend/src/lib/api.ts` with CSRF handling
- **Pages**: Dashboard, ProjectDetail (main workspace), Settings, AuthPage, ResetPasswordPage
- **Key Workspace Components** (in `ProjectDetail.tsx`):
  - Section 1 (Resume): `ParsedResumeEditor` + `ResumePreviewPane`
  - Section 2 (Audit): `AnalysisDashboard` + `ScoringDashboard`
  - Section 3 (Tailor): `FeedbackWorkspace` + `JobMatchingWorkspace`
  - Section 4 (Rewrite): `ResumeRewriteWorkspace`
  - Section 5 (Export): `ExportWorkspace` + `FinalEvaluationDashboard`
- **Workflow Navigation**: `WorkflowStepper` + `workflowSections.ts` (5 phases)

### Backend Architecture
- **Framework**: FastAPI (async) + Python 3.11+
- **Validation**: Pydantic v2
- **Database**: SQLAlchemy 2.x + Alembic + SQLite (WAL mode, FK enforcement)
- **AI Integration**: Centralized in `backend/app/services/ai/`:
  - `client.py` - `GeminiClient` (Google GenAI SDK v1beta)
  - `model_config.py` - `ModelRegistry` (task-based model resolution)
  - `router.py` - `AIRouter` (orchestration, retries, usage logging)
  - `prompts/` - Task-specific system/user prompts
- **Document Processing**: `backend/app/services/documents/` (extractor, parser, validator)
- **Storage**: `StorageService` managing local filesystem under `storage/`
- **API Routes**: Versioned under `/api/v1/` (projects, resumes, analysis, scoring, feedback, jobs, rewrite, exports, evaluation, settings)

### Database Models (Key for Tasks 1-2)
- `ResumeProject` - Top-level project, tracks `current_stage` (WorkflowStage enum)
- `ResumeDocument` - Uploaded resume, stores `parsed_json`, `enriched_profile_json`
- `ResumeVersion` - Phase 7 rewritten versions with `structured_json`, `markdown_content`, `approval_status` (draft/approved), `version_number`
- `GeneratedDocument` - Phase 8 PDF exports linked to `version_id`
- `ResumeAnalysis`, `ResumeScore`, `ResumeFeedback`, `JobDescription`, `AIUsageLog`

### AI Integration Architecture (Key for Task 3)
- All AI calls go through `AIRouter.generate_structured()`
- Task types: `EXTRACTION`, `ANALYSIS`, `SCORING`, `FEEDBACK`, `JD_MATCHING`, `REWRITE`, `EVALUATION`
- Model config per task via environment variables (`gemini_*_model`)
- Per-user encrypted API keys supported via `User.gemini_api_key_encrypted`
- Provider: Google Gemini only (OpenRouter-compatible endpoint)

---

## 2. Task-Wise Analysis

### Task 1: Fix Latest Draft Version Not Appearing in PDF Generation

#### Current Workflow (Rewrite → Export)
```
1. User edits resume in ResumeRewriteWorkspace (Section 4)
   - Markdown or Structured mode
   - Calls handleSaveVersionMarkdown/handleSaveVersionStructured in ProjectDetail
   
2. handleSaveVersionMarkdown (ProjectDetail.tsx:563-580):
   - await apiClient.updateVersionContent(project.id, versionId, {mode, markdown_content})
   - setVersions(prev => prev.map(v => v.id === versionId ? updated : v))
   - setSaveMessage("Markdown edits synced...")
   
3. Backend: rewrite.py update_version_content (lines 263-294)
   - Updates version.structured_json, version.markdown_content
   - Resets approval_status = "draft", approved_at = None
   - db.commit(), db.refresh(version)
   - Returns ResumeVersionResponse.from_orm_record(version)
   
4. User clicks "Continue to Export" → openSection("export")
   
5. ExportWorkspace receives versions prop from ProjectDetail state
   - Computes approvedVersions = versions.filter(v => v.approval_status === "approved")
   - defaultVersionId = approvedVersions[0]?.id ?? versions[0]?.id
   - Dropdown shows ALL versions: versions.map(ver => <option value={ver.id}>v{ver.version_number} ({ver.approval_status})</option>)
   - Generate PDF button disabled unless isApproved (activeVersion?.approval_status === "approved")
```

#### Root Cause Analysis

**Primary Issue: Race Condition in State Propagation**
- `handleSaveVersionMarkdown` updates local `versions` state via `setVersions`
- React state updates are asynchronous and batched
- If user clicks "Continue to Export" immediately after "Save Edits" (before re-render completes), `ExportWorkspace` may receive stale `versions` prop
- The `saveMessage` with "Continue to Audit" button appears AFTER `setSaveMessage`, but user might click WorkflowStepper directly

**Secondary Issue: Version Selection Logic**
- `ExportWorkspace` defaults to `approvedVersions[0]?.id ?? versions[0]?.id`
- After saving edits, `approval_status` becomes "draft" (reset by backend)
- The newly saved draft won't be in `approvedVersions`, so it won't be auto-selected
- However, it SHOULD appear in the dropdown since dropdown uses `versions` (all versions)

**Tertiary Issue: Missing Optimistic Update for New Versions**
- When generating a NEW version (not editing existing), `executeRewriteGenerate` does `setVersions(prev => [created, ...prev])`
- But when EDITING, `handleSaveVersionMarkdown` uses `prev.map()` which should work
- Potential issue: If `updated` from API has different reference/structure, the map might not match

#### Files Involved
| File | Role |
|------|------|
| `frontend/src/pages/ProjectDetail.tsx` | Main workspace, state management, save handlers |
| `frontend/src/components/rewrite/ResumeRewriteWorkspace.tsx` | Edit UI, calls onSaveMarkdown/onSaveStructured |
| `frontend/src/components/export/ExportWorkspace.tsx` | Export UI, version selection, PDF generation |
| `frontend/src/lib/api.ts` | `updateVersionContent` API call |
| `backend/app/api/v1/routes/rewrite.py` | `update_version_content` endpoint (lines 263-294) |
| `backend/app/schemas/version.py` | `ResumeVersionResponse.from_orm_record` |
| `backend/app/db/models/version.py` | `ResumeVersion` ORM model |

#### Recommended Solution
1. **Add save completion guard**: Disable section navigation while `rewriteBusy` is true
2. **Ensure ExportWorkspace reacts to prop changes**: Verify `useEffect` dependencies include `versions`
3. **Add version refresh after save**: Optionally re-fetch versions from backend after save for consistency
4. **Fix version selection**: Auto-select the most recently modified version (by `updated_at`) if it's a draft
5. **Add visual indicator**: Show which version was last edited in the dropdown

#### Potential Side Effects & Regression Risks
- Navigation blocking could frustrate users if save hangs
- Re-fetching adds latency but ensures consistency
- Auto-selecting draft versions might confuse users expecting approved versions

#### Testing Scenarios
1. Edit version in Markdown mode → Save → Immediately click "Continue to Export" via WorkflowStepper
2. Edit version in Structured mode → Save → Click "Continue to Export" button in save message
3. Generate new version → Edit → Save → Navigate to Export
4. Multiple rapid saves → Navigate to Export
5. Verify dropdown shows all versions with correct approval status
6. Verify PDF generation uses correct version data

---

### Task 2: Add Full-Screen View and Editing to Section 2 (Parsing)

#### Current Parsing Section Architecture
```
ProjectDetail.tsx (activeSection === "resume")
  └── ParsedResumeEditor (frontend/src/components/resumes/ParsedResumeEditor.tsx)
        ├── State: draft (ParsedResume), dirty (boolean)
        ├── Props: initialData, aiNormalized, saving, parsingAi, onSave, onRunAiParse
        ├── Header: Title, AI Normalized badge, Unsaved Edits badge, [Normalize with AI] [Save Changes]
        ├── Sections: Contact, Professional Summary, Experience, Skills, Projects, Education, Certifications
        └── Each section: Inline editing with add/remove/update functions
```

#### Key Features to Preserve
- Local draft state with `dirty` tracking
- Synchronized `updateDraft` helper for all fields
- Add/remove items for arrays (experience, projects, education, certifications)
- AI normalization button (calls `onRunAiParse`)
- Save button (calls `onSave(draft)` → `handleSaveParsed` in ProjectDetail)
- Validation against `ParsedResume` schema on save

#### Recommended UI/UX Implementation

**Approach: Dialog/Modal with Full-Screen Mode**
- Add "Maximize" button (Lucide `Maximize2` icon) in header next to Save button
- When clicked, render editor content in a `Dialog` component with `max-w-full max-h-full` 
- Preserve ALL existing editing functionality (no duplication)
- Use existing `draft` state - no new state needed
- Handle unsaved changes on exit:
  - If `dirty` and user tries to close full-screen, show confirmation dialog
  - Options: "Save & Exit", "Discard & Exit", "Cancel"

**Component Structure Changes**
```tsx
// ParsedResumeEditor.tsx
const [isFullscreen, setIsFullscreen] = useState(false);

// Header adds:
<Button variant="outline" size="sm" onClick={() => setIsFullscreen(true)}>
  <Maximize2 className="h-3.5 w-3.5" />
</Button>

// Render:
{isFullscreen ? (
  <Dialog open={isFullscreen} onOpenChange={setIsFullscreen}>
    <DialogContent className="max-w-[95vw] max-h-[95vh] p-0">
      <DialogHeader className="sticky top-0 z-10 border-b p-4 bg-background">
        {/* Fullscreen header with close button */}
      </DialogHeader>
      <DialogContent className="overflow-auto p-4 h-[calc(100vh-120px)]">
        {/* Existing CardContent content */}
      </DialogContent>
    </DialogContent>
  </Dialog>
) : (
  <Card> {/* Existing inline Card */} </Card>
)}
```

**State Management & Save Flow**
- No changes to `draft`/`dirty` state management
- `onSave` still calls parent `handleSaveParsed` 
- Full-screen close handler:
  ```tsx
  const handleCloseFullscreen = () => {
    if (dirty) {
      // Show confirmation dialog
      setShowUnsavedConfirm(true);
    } else {
      setIsFullscreen(false);
    }
  };
  ```

**Responsive & Accessibility Considerations**
- Dialog uses `DialogContent` with `max-w-[95vw] max-h-[95vh]`
- Keyboard: `Esc` closes (with unsaved check), `Tab` navigation works
- Scroll: Content area scrolls independently, header stays sticky
- Mobile: Full-screen dialog effectively becomes bottom sheet on small screens
- Focus management: Return focus to maximize button on close

#### Files to Modify
| File | Changes |
|------|---------|
| `frontend/src/components/resumes/ParsedResumeEditor.tsx` | Add fullscreen state, Dialog wrapper, maximize button, unsaved confirmation |
| `frontend/src/components/ui/dialog.tsx` | May need to ensure Dialog supports full-screen sizing (Shadcn already does) |

#### Edge Cases & Risks
- **Unsaved changes on browser back/refresh**: Already handled by browser (user sees native confirmation)
- **AI normalization during full-screen**: Works identically, just more space
- **Large resumes**: Scrollable content area handles overflow
- **Nested modals**: Unsaved confirmation dialog stacks on full-screen dialog
- **State loss on full-screen toggle**: Using same `draft` state prevents this

#### Testing Scenarios
1. Open full-screen → Edit multiple sections → Save → Close full-screen → Verify changes persist
2. Open full-screen → Edit → Close without saving → Confirmation appears → Discard → Verify no changes
3. Open full-screen → Edit → Close without saving → Confirmation appears → Save & Exit → Verify saved
4. Open full-screen → Run AI Normalize → Verify loading state and result
5. Toggle full-screen multiple times → Verify draft state preserved
6. Resize browser in full-screen → Verify layout adapts
7. Keyboard navigation (Tab, Esc) in full-screen mode

---

### Task 3: Integrate NVIDIA Nemotron 3 Ultra as Additional AI Provider

#### Current Gemini Integration Analysis

**Configuration** (`backend/app/core/config.py:85-99`):
```python
gemini_api_key: str = ""
gemini_timeout_seconds: int = 60
gemini_max_retries: int = 3
gemini_default_model: str = "gemini-3.5-flash-lite"
gemini_extraction_model: str = "gemini-3.5-flash-lite"
gemini_jd_matching_model: str = "gemini-3-flash-preview"
gemini_analysis_model: str = "gemini-3-flash-preview"
gemini_scoring_model: str = "gemini-3.5-flash-lite"
gemini_evaluation_model: str = "gemini-3-flash-preview"
gemini_feedback_model: str = "gemini-3-flash-preview"
gemini_rewrite_model: str = "gemini-3-flash-preview"
```

**Client** (`backend/app/services/ai/client.py`):
- `GeminiClient` class using `google.genai` SDK
- `complete()` method with `model`, `system_prompt`, `user_prompt`, `temperature`, `max_tokens`, `expect_json`, `response_schema`
- Handles retries, thinking_config, response_schema fallback
- Error mapping for Gemini-specific errors

**Model Registry** (`backend/app/services/ai/model_config.py`):
- `AITask` enum: EXTRACTION, ANALYSIS, SCORING, FEEDBACK, JD_MATCHING, REWRITE, EVALUATION
- `ModelRegistry.get_task_config(task)` resolves model, temperature, max_tokens per task
- Falls back to `gemini_default_model` if task-specific not set

**Router** (`backend/app/services/ai/router.py`):
- `AIRouter` orchestrates all AI calls
- `_resolve_client_for_call()` - supports per-user encrypted API keys
- `generate_structured()` - main entry point with validation, repair, fallback, usage logging
- `test_connection()` - health check

**Prompts** (`backend/app/services/ai/prompts/`):
- Task-specific system prompts (extraction, analysis, scoring, feedback, job_matching, rewrite, evaluation)
- `UNTRUSTED_DATA_DEFENSE_RULE` for injection protection

#### NVIDIA Nemotron 3 Ultra Research

**Availability & Access** (as of 2024-2025):
- **Model**: `nvidia/nemotron-3-ultra` (550B parameters, 55B active)
- **Provider**: NVIDIA NIM (NVIDIA Inference Microservices) or NVIDIA API
- **Endpoints**:
  - NVIDIA API: `https://integrate.api.nvidia.com/v1` (OpenAI-compatible)
  - Self-hosted NIM: Requires GPU infrastructure
  - Third-party: May be available via OpenRouter, Together.ai, etc.
- **Authentication**: NVIDIA API key (Bearer token)
- **Format**: OpenAI-compatible chat completions API
- **Context Window**: 4,096 tokens (base), up to 128K with NIM
- **Pricing**: NVIDIA API - pay-per-token; NIM - infrastructure cost

**Compatibility Assessment**:
| Aspect | Gemini | Nemotron 3 Ultra | Compatible? |
|--------|--------|------------------|-------------|
| API Format | Google GenAI SDK | OpenAI-compatible | ⚠️ Different SDK |
| JSON Mode | `response_mime_type="application/json"` + `response_schema` | `response_format={"type": "json_object"}` | ✅ Similar |
| Structured Output | Pydantic schema via SDK | JSON Schema via `response_format` | ⚠️ Different approach |
| Function Calling | Supported | Supported | ✅ |
| Streaming | Supported | Supported | ✅ |
| System Prompt | `system_instruction` | `messages[0].role="system"` | ✅ Equivalent |
| Temperature | 0.0-2.0 | 0.0-2.0 | ✅ |
| Max Tokens | Per model | Per model | ✅ |

**Key Differences to Handle**:
1. **SDK**: Need OpenAI-compatible client (httpx + OpenAI SDK or custom)
2. **Structured Output**: Use `response_format={"type": "json_schema", "json_schema": {...}}` 
3. **Error Codes**: Different error code mappings
4. **Model Names**: `nvidia/nemotron-3-ultra` vs `gemini-*`
5. **Authentication**: Different API key format/validation

#### Recommended Integration Architecture

**Provider Abstraction Layer**:
```
backend/app/services/ai/
├── providers/
│   ├── __init__.py
│   ├── base.py          # Abstract base class AIProvider
│   ├── gemini.py        # GeminiProvider (wraps existing GeminiClient)
│   └── nemotron.py      # NemotronProvider (new)
├── provider_registry.py # Maps provider_name -> provider instance
├── model_config.py      # Extended to support provider per task
├── router.py            # Updated to use provider_registry
└── client.py            # Deprecated or refactored
```

**Base Provider Interface**:
```python
class AIProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        expect_json: bool,
        response_schema: type[BaseModel] | None,
    ) -> AICompletionResult: ...
    
    @abstractmethod
    async def test_connection(self, model: str) -> AICompletionResult: ...
    
    @property
    @abstractmethod
    def provider_name(self) -> str: ...
```

**Configuration Extension** (`config.py`):
```python
# Provider selection
ai_default_provider: Literal["gemini", "nemotron"] = "gemini"

# Nemotron settings
nemotron_api_key: str = ""
nemotron_base_url: str = "https://integrate.api.nvidia.com/v1"
nemotron_timeout_seconds: int = 60
nemotron_max_retries: int = 3
nemotron_default_model: str = "nvidia/nemotron-3-ultra"
nemotron_extraction_model: str = ""
nemotron_analysis_model: str = ""
# ... per-task models (blank = fallback to default)
```

**Model Registry Extension**:
```python
@dataclass(frozen=True)
class TaskConfig:
    task: AITask
    provider: str  # "gemini" | "nemotron"
    model: str
    temperature: float
    is_override: bool
    max_tokens: int

class ModelRegistry:
    def get_task_config(self, task: AITask) -> TaskConfig:
        provider = self._settings.ai_default_provider
        # Or per-task provider override
        provider = getattr(self._settings, f"{provider}_{task.value}_provider", provider)
        # Resolve model from provider-specific settings
```

**Router Changes**:
- `_resolve_client_for_call()` → `_resolve_provider_for_call(task, db, user_id, project_id)`
- Provider instances cached in `ProviderRegistry`
- Per-user API keys supported for both providers

#### Frontend Changes
- Settings page: Add provider selection dropdown (Gemini vs Nemotron)
- Model registry display: Show active provider per task
- API key management: Separate fields for Gemini key and Nemotron key

#### Files to Create/Modify
| File | Change Type |
|------|-------------|
| `backend/app/core/config.py` | Add Nemotron settings, provider selection |
| `backend/app/services/ai/providers/base.py` | New: Abstract provider interface |
| `backend/app/services/ai/providers/gemini.py` | New: Refactored Gemini provider |
| `backend/app/services/ai/providers/nemotron.py` | New: Nemotron provider implementation |
| `backend/app/services/ai/provider_registry.py` | New: Provider registry |
| `backend/app/services/ai/model_config.py` | Modify: Add provider to TaskConfig |
| `backend/app/services/ai/router.py` | Modify: Use provider registry |
| `backend/app/services/ai/client.py` | Deprecate/Refactor |
| `backend/app/db/models/user.py` | Add `nemotron_api_key_encrypted` field |
| `backend/app/api/v1/routes/settings.py` | Add Nemotron key management endpoints |
| `frontend/src/pages/Settings.tsx` | Add provider selection, Nemotron key input |
| `frontend/src/types/api.ts` | Add Nemotron types |
| `alembic/versions/xxx_add_nemotron_key.py` | Migration for new column |

#### Implementation Complexity: HIGH
- New provider abstraction: ~3-4 days
- Nemotron provider implementation: ~2-3 days
- Configuration & routing changes: ~1-2 days
- Database migration & user settings: ~1 day
- Frontend settings integration: ~1 day
- Testing & validation: ~2 days
- **Total: ~10-12 days**

#### Cost, Performance, Scalability Considerations
- **Cost**: Nemotron via NVIDIA API ~$0.0008/1K input, $0.0032/1K output (est.) vs Gemini Flash-Lite cheaper
- **Performance**: Nemotron 3 Ultra higher quality but slower; consider for REWRITE/EVALUATION tasks
- **Scalability**: NIM self-hosted offers throughput scaling; API has rate limits
- **Fallback**: Keep Gemini as default/fallback; allow per-task provider override

#### Risks & Fallback Strategy
1. **API Incompatibility**: Nemotron may not support all Gemini features (thinking_config, etc.) → Implement feature detection
2. **Rate Limits**: Different quotas → Implement provider-specific retry handling
3. **Quality Variance**: Nemotron may behave differently on prompts → Task-specific prompt tuning needed
4. **Availability**: NVIDIA API may have downtime → Graceful fallback to Gemini
5. **Migration**: Existing users must not break → Default provider stays Gemini, opt-in for Nemotron

**Fallback Strategy**:
- Default provider: Gemini (unchanged)
- Per-task provider override via config
- If primary provider fails with retryable error, try fallback provider
- Health check endpoint tests both providers

---

## 3. Implementation Breakdown

### Task 1: Fix Draft/PDF Version Sync (Est. 3-4 days)

| Step | Description | Files |
|------|-------------|-------|
| 1.1 | Add `rewriteBusy` guard to prevent navigation during save | `ProjectDetail.tsx`, `WorkflowStepper.tsx` |
| 1.2 | Ensure `ExportWorkspace` `useEffect` properly reacts to `versions` prop changes | `ExportWorkspace.tsx` |
| 1.3 | Auto-select most recently updated version in Export dropdown | `ExportWorkspace.tsx` |
| 1.4 | Add "last edited" indicator in version dropdown | `ExportWorkspace.tsx`, `ResumeRewriteWorkspace.tsx` |
| 1.5 | Optional: Re-fetch versions from backend after save for consistency | `ProjectDetail.tsx`, `api.ts` |
| 1.6 | Write integration tests for save→navigate flow | `ProjectDetail.test.tsx`, `ExportWorkspace.test.tsx` |
| 1.7 | Manual E2E testing: edit→save→export flow | - |

### Task 2: Parsing Full-Screen Editor (Est. 2-3 days)

| Step | Description | Files |
|------|-------------|-------|
| 2.1 | Add `isFullscreen` state and `Maximize2` button to `ParsedResumeEditor` header | `ParsedResumeEditor.tsx` |
| 2.2 | Wrap editor content in `Dialog` component for full-screen mode | `ParsedResumeEditor.tsx` |
| 2.3 | Implement unsaved changes confirmation on full-screen close | `ParsedResumeEditor.tsx` |
| 2.4 | Ensure sticky header in full-screen mode for save/AI buttons | `ParsedResumeEditor.tsx` |
| 2.5 | Add keyboard handling (Esc to close with confirmation) | `ParsedResumeEditor.tsx` |
| 2.6 | Test responsive behavior on mobile/desktop | - |
| 2.7 | Write unit tests for full-screen toggle and unsaved handling | `ParsedResumeEditor.test.tsx` |

### Task 3: Nemotron AI Provider Integration (Est. 10-12 days)

| Step | Description | Files |
|------|-------------|-------|
| 3.1 | Research & verify Nemotron 3 Ultra API access, pricing, limits | - |
| 3.2 | Create `AIProvider` abstract base class | `backend/app/services/ai/providers/base.py` |
| 3.3 | Refactor `GeminiClient` → `GeminiProvider` implementing base | `backend/app/services/ai/providers/gemini.py` |
| 3.4 | Implement `NemotronProvider` with OpenAI-compatible client | `backend/app/services/ai/providers/nemotron.py` |
| 3.5 | Create `ProviderRegistry` for provider management | `backend/app/services/ai/provider_registry.py` |
| 3.6 | Extend `TaskConfig` with `provider` field | `backend/app/services/ai/model_config.py` |
| 3.7 | Update `ModelRegistry` to resolve provider per task | `backend/app/services/ai/model_config.py` |
| 3.8 | Update `AIRouter` to use `ProviderRegistry` | `backend/app/services/ai/router.py` |
| 3.9 | Add Nemotron settings to `config.py` | `backend/app/core/config.py` |
| 3.10 | Add `nemotron_api_key_encrypted` to User model + migration | `backend/app/db/models/user.py`, alembic |
| 3.11 | Add Nemotron key management endpoints | `backend/app/api/v1/routes/settings.py` |
| 3.12 | Update frontend Settings page for provider selection | `frontend/src/pages/Settings.tsx` |
| 3.13 | Update frontend types for Nemotron | `frontend/src/types/api.ts` |
| 3.14 | Integration testing: run all AI tasks with Nemotron | - |
| 3.15 | Performance/quality comparison testing | - |

---

## 4. Git Branch Strategy

| Task | Branch Name | Base Branch |
|------|-------------|-------------|
| Task 1 – Draft/PDF Version Bug | `feature/fix-draft-pdf-version-sync` | `dev` |
| Task 2 – Parsing Full-Screen Editing | `feature/parsing-fullscreen-editor` | `dev` |
| Task 3 – Nemotron AI Integration | `feature/nemotron-ai-provider` | `dev` |

**Current State**: On `dev` branch, clean working tree, latest commit `575d781`

**Workflow**:
1. `git checkout dev && git pull origin dev`
2. For each task: `git checkout -b <branch-name> dev`
3. Implement, test, commit
4. Do NOT merge to `dev` without explicit approval
5. Each task independent - no cross-branch dependencies

---

## 5. Testing Strategy

### Task 1 Testing
| Level | Tests |
|-------|-------|
| Unit | `handleSaveVersionMarkdown` state update logic, `ExportWorkspace` version filtering |
| Integration | Save version → navigate to Export → verify version appears in dropdown |
| E2E | Playwright: Edit markdown → Save → Click Continue to Export → Verify PDF generates with edits |
| Regression | Existing version list, regenerate section, restore version, approve version flows |

### Task 2 Testing
| Level | Tests |
|-------|-------|
| Unit | Full-screen toggle, unsaved confirmation logic, draft state preservation |
| Integration | Full-screen edit → Save → Close → Verify parent state updated |
| E2E | Playwright: Open parsing → Maximize → Edit multiple sections → Save → Minimize → Navigate away → Reload → Verify |
| Edge Cases | Esc key, browser back, AI normalize in full-screen, mobile viewport |

### Task 3 Testing
| Level | Tests |
|-------|-------|
| Unit | `NemotronProvider.complete()`, `ProviderRegistry.get_provider()`, `ModelRegistry` provider resolution |
| Integration | Each AI task (extraction, analysis, scoring, feedback, jd_matching, rewrite, evaluation) with Nemotron |
| Config | Provider switching, per-task override, fallback behavior |
| E2E | Settings: Add Nemotron key → Select provider → Run analysis → Verify Nemotron used |
| Performance | Latency comparison, token usage tracking, error rates |
| Quality | Output quality comparison (manual review of same prompts) |

---

## 6. Effort Estimation

| Task | Development | Testing | Total | Risk Buffer |
|------|-------------|---------|-------|-------------|
| Task 1: Draft/PDF Version Sync | 2 days | 1 day | 3 days | +1 day |
| Task 2: Parsing Full-Screen Editor | 1.5 days | 0.5 days | 2 days | +0.5 days |
| Task 3: Nemotron AI Integration | 8 days | 3 days | 11 days | +3 days |
| **Total** | **11.5 days** | **4.5 days** | **16 days** | **+4.5 days** |

**Note**: Task 3 effort assumes Nemotron API access is available and compatible. If significant API differences discovered, effort may increase.

---

## 7. Dependencies and Blockers

### Task 1
- **Dependencies**: None (pure bug fix)
- **Blockers**: None

### Task 2
- **Dependencies**: None (UI enhancement)
- **Blockers**: None

### Task 3
- **Dependencies**:
  - NVIDIA Nemotron 3 Ultra API access (API key, endpoint verification)
  - Confirmation of OpenAI-compatible endpoint availability
  - Pricing approval for production usage
- **Blockers**:
  - If Nemotron not available via OpenAI-compatible API, significant rework needed
  - If context window too small for resume tasks (4K base), may need NIM deployment
  - Team expertise with OpenAI SDK vs Google GenAI SDK

---

## 8. Execution Order Recommendation

### Recommended Order: **Task 1 → Task 2 → Task 3**

**Rationale**:
1. **Task 1 (Bug Fix)**: Highest priority - affects core user workflow (rewrite → export). Fixing this unblocks users and prevents data loss perception. Low risk, quick win.

2. **Task 2 (UX Enhancement)**: Independent of Tasks 1 & 3. Improves parsing UX significantly. Can be done in parallel with Task 1 if resources allow, but sequential is safer.

3. **Task 3 (Major Feature)**: Largest effort, highest risk, external dependencies (Nemotron API access). Should be done last after stabilizing core workflow. Requires research phase first.

**Alternative**: Task 1 and Task 2 can be done in parallel by different developers since they touch different components (rewrite/export vs parsing).

---

## Appendix: Key Code References for Task 1 Root Cause

### Frontend State Flow (ProjectDetail.tsx)
```typescript
// Line 75: versions state
const [versions, setVersions] = React.useState<ResumeVersion[]>([]);

// Line 563-580: handleSaveVersionMarkdown
const handleSaveVersionMarkdown = async (versionId: string, markdown: string) => {
  const updated = await apiClient.updateVersionContent(project.id, versionId, {...});
  setVersions((prev) => prev.map((v) => (v.id === versionId ? updated : v)));
  setSaveMessage("Markdown edits synced...");
};

// Line 1088-1100: ExportWorkspace receives versions prop
<ExportWorkspace
  versions={versions}
  ...
/>
```

### ExportWorkspace Version Selection (ExportWorkspace.tsx:126-164)
```typescript
const approvedVersions = React.useMemo(
  () => versions.filter((v) => v.approval_status === "approved"),
  [versions]
);

const defaultVersionId = approvedVersions[0]?.id ?? versions[0]?.id ?? "";
const [selectedVersionId, setSelectedVersionId] = React.useState<string>(defaultVersionId);

React.useEffect(() => {
  if (!selectedVersionId || !versions.some((v) => v.id === selectedVersionId)) {
    setSelectedVersionId(approvedVersions[0]?.id ?? versions[0].id);
  }
}, [versions, approvedVersions, selectedVersionId]);

const activeVersion = versions.find((v) => v.id === selectedVersionId) ?? null;
const isApproved = activeVersion?.approval_status === "approved";
```

### Backend Update Endpoint (rewrite.py:263-294)
```python
@router.put("/{version_id}", response_model=ResumeVersionResponse)
async def update_version_content(...):
    version = await _get_version_or_404(...)
    # ... sync logic ...
    version.structured_json = synced_structured.model_dump()
    version.markdown_content = synced_markdown
    version.approval_status = "draft"
    version.approved_at = None
    await db.commit()
    await db.refresh(version)
    return ResumeVersionResponse.from_orm_record(version)
```

**Critical Observation**: The backend correctly resets `approval_status` to "draft" on edit. The frontend correctly updates local state. The issue is likely **timing** - if user navigates before React processes the state update, ExportWorkspace receives stale `versions` prop.

**Fix Priority**: 
1. Prevent navigation during `rewriteBusy` (immediate)
2. Ensure `ExportWorkspace` `useEffect` has correct deps (verify)
3. Auto-select latest-edited version as fallback (UX improvement)