> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 07-RESUME-REWRITING.md — Phase 7: Complete Resume Rewriting

## Objective

Generate a complete, cohesive, ATS-friendly professional resume grounded strictly in verified candidate facts, approved feedback proposals, and optional target job alignment.

## Inputs

- Original `extracted_text` and immutable `original_parsed_json`.
- `enriched_profile_json` (verified candidate answers from Phase 5).
- `ResumeAnalysisReport` (Phase 3) and `ResumeScoreReport` (Phase 4).
- Approved and user-modified `ImprovementProposal` items (Phase 5; `rejected` and unreviewed `pending` proposals excluded unless explicitly included by the user).
- Optional `JobDescription` + `JobAlignmentReport` + user-confirmed `"not_demonstrated"` details (Phase 6).

## AI Role & Writing Principles (`OPENROUTER_REWRITE_MODEL`, `temperature=0.3`)

Act as a senior professional resume writer and technical recruiter:
- Achievement-oriented writing with strong action verbs.
- Concise, impact-clear statements and crisp technical language.
- Consistent tense (present for current role, past for prior roles).
- No repetitive bullets, filler clichés, or generic AI buzzwords.
- Truthful keyword placement and appropriate section ordering.

## Resume Structure & Rewriting Rules

Adapt sections to the candidate's actual background (do not force empty or irrelevant sections):
- Contact Information (re-attached locally if PII was masked in AI prompt).
- Professional Summary.
- Technical Skills (grouped cleanly).
- Professional Experience.
- Projects.
- Education.
- Certifications / Achievements / Publications (only when present).

Strict factual preservation rules:
- Rewrite the entire resume cohesively, not just isolated sentences.
- Preserve all verified facts, company names, employment dates, and job titles (unless user-corrected in Phase 2/5).
- Never invent numerical metrics, tools, degrees, or unverified skills.
- Maintain formatting and terminology consistency across all sections.

## Canonical Content & Markdown Synchronization Contract

To guarantee **zero loss of user edits** between Phase 7 editing and Phase 8 PDF generation:
1. **Generate `structured_json` first:** OpenRouter returns a validated `ParsedResume`-compatible JSON structure (`structured_json`) plus `change_summary[]`.
2. **Deterministic Markdown rendering:** The backend deterministically renders `markdown_content` from `structured_json` using a strict canonical Markdown format (`# Full Name`, `## Professional Summary`, `## Experience`, `### Title — Company`, etc.).
3. **Synchronized Editing:** The Phase 7 frontend supports both:
   - **Structured Section Editor** (edit summary, bullets, skills, reordering directly -> updates `structured_json` and re-renders `markdown_content` cleanly), and
   - **Direct Markdown Editor** with live preview -> on save, a deterministic backend `markdown_to_structured` parser + Pydantic validator updates `structured_json` in lockstep (returning exact line/heading validation errors if required section markers are broken, without discarding unsaved editor text).
4. **Canonical Source for Phase 8:** Phase 8 Jinja2 PDF templates always render from the synchronized `structured_json` of the approved `ResumeVersion`, ensuring every user edit appears in both exported `.md` and `.pdf` outputs.

## Version & Diff Schema (`ResumeVersion`)

```json
{
  "id": "ver_1",
  "project_id": "proj_1",
  "version_number": 1,
  "job_description_id": "string | null",
  "parent_version_id": "string | null",
  "structured_json": {},
  "markdown_content": "string",
  "change_summary": [
    {
      "section": "experience",
      "item_id": "exp_1",
      "original_content": "Worked on API development.",
      "revised_content": "Architected FastAPI microservices handling...",
      "reason": "Replaced passive duty phrasing with verified architecture contribution.",
      "improvement_achieved": "Clearer ownership and technical specificity."
    }
  ],
  "approval_status": "draft | approved",
  "approved_at": "datetime | null"
}
```

## Editor & Regeneration Features

- **Mode selector:** Generate `General Resume` or `Tailored Resume for <Job Title>`.
- **Live Markdown preview** alongside structured/Markdown editor.
- **Per-section regeneration:** Allow regenerating a single section (e.g., `professional_summary` or one `experience` role) while preserving all other sections and manual edits, creating a new `ResumeVersion` with `parent_version_id`.
- **Version history:** View, compare, and restore any prior `ResumeVersion`.
- **Approval gate:** Explicit **"Approve Resume for PDF Export"** action sets `approval_status = "approved"`. Any subsequent edit to `structured_json` or `markdown_content` resets `approval_status` to `"draft"` until re-approved.
- **Change Summary panel:** Displays original vs. revised content, reason for change, and improvement achieved.

## Acceptance Criteria

- Complete resume is generated in both validated `structured_json` and canonical `markdown_content`.
- User edits in either structured or Markdown mode stay synchronized and persist across reloads.
- Per-section regeneration preserves untouched sections.
- Version history and restoration work accurately.
- All rewritten claims trace back to verified candidate information or approved proposals.
- Explicit approval is enforced before PDF export, and edits reset approval status cleanly.

## Factual validation repair

Before saving AI rewrites or section regenerations, validate protected employment, education, certification, project and publication identity fields. Reject unsupported structured skills and numeric tokens with `REWRITE_UNVERIFIED_FACTS`. Approved proposal evidence and confirmed job skills may support additional skills/metrics. This guard supplements review; it cannot establish semantic truth of arbitrary prose. Restoration is serialized with generation, and database uniqueness enforces `(project_id, version_number)`.
