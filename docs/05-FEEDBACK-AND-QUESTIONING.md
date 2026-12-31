> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 05-FEEDBACK-AND-QUESTIONING.md — Phase 5: Interactive Resume Consultant

## Objective

Turn resume analysis and scoring criticism into a structured, collaborative Q&A and proposal-approval workflow without fabricating achievements or metrics.

## Core Workflow

1. Read `ResumeAnalysisReport` (Phase 3) and `ResumeScoreReport` (Phase 4) alongside `ParsedResume`.
2. Identify high-value missing information that would materially strengthen weak bullets or unclear sections.
3. Generate targeted questions in small batches (`3–5` questions per batch).
4. Collect candidate responses (allow answering, skipping, editing, or requesting one follow-up batch).
5. Merge verified user answers into `enriched_profile_json` (keeping `original_parsed_json` untouched).
6. Generate concrete `ImprovementProposal` items grounded in original resume facts + verified answers (still works cleanly even if the user skips all questions).
7. Collect user decisions (`approved`, `rejected`, `modified`) on each proposal.

## AI Role & Rules (`OPENROUTER_FEEDBACK_MODEL`)

Act as an experienced career consultant and professional resume writer:
- Ask questions **only** when additional information can materially improve the resume.
- Ask relevant questions in small batches (`3–5` max per round); avoid repeating already answered questions.
- Allow users to skip any question and correct previously submitted answers.
- Track unanswered/skipped questions explicitly so Phase 7 never invents facts for them.
- Do not force numerical metrics where unavailable—qualitative context (scale, scope, users served, latency/reliability improvement, architecture ownership) is valid.

## Canonical Schemas

### 1. Feedback Question Schema (`FeedbackQuestion`)

```json
{
  "id": "q_1",
  "batch_number": 1,
  "section": "experience",
  "target_item_id": "exp_1",
  "quoted_statement": "Improved application performance.",
  "question": "What specific bottleneck did you address, which technologies did you use, and how was the improvement observed or measured?",
  "why_it_matters": "Turns a generic claim into verifiable technical impact.",
  "answer": "string | null",
  "status": "pending | answered | skipped"
}
```

### 2. Improvement Proposal Schema (`ImprovementProposal`)

```json
{
  "id": "prop_1",
  "section": "experience",
  "target_item_id": "exp_1",
  "original_content": "Improved application performance.",
  "problem": "Generic claim without technical context, personal contribution, or outcome.",
  "recommended_content": "Reduced API p95 response latency by optimizing PostgreSQL indexes and adding Redis query caching for high-traffic endpoints.",
  "user_modified_content": "string | null",
  "required_information": ["Specific bottleneck", "Technologies used"],
  "grounded_in_question_ids": ["q_1"],
  "priority": "high | medium | low",
  "status": "pending | approved | rejected | modified"
}
```

Rules for proposal statuses:
- `pending`: not yet reviewed by user (cannot be silently auto-approved).
- `approved`: `recommended_content` will be used in Phase 7.
- `modified`: `user_modified_content` (required when `status == "modified"`) will be used in Phase 7.
- `rejected`: excluded from Phase 7 rewriting.

## User Interface

Build an interactive consultation workspace displaying:
- **Step A — Guided Q&A:** Current batch of questions showing the exact resume bullet/section they refer to, answer input, `Skip` button, `Save & Generate Proposals` button, and optional `Ask Follow-up Questions` button.
- **Step B — Proposal Review:** Side-by-side comparison (`Original` vs. `Recommended` with inline edit box for `Modify`), `Approve` / `Modify` / `Reject` controls, priority badges, and summary counter (`X approved, Y modified, Z rejected, W pending`).
- **Updated Profile Preview:** Collapsible view of `enriched_profile_json` showing verified facts added via Q&A.

## Persistence

Store all question batches, user answers/skips, `enriched_profile_json`, and proposal decisions in `ResumeFeedback` and `ResumeDocument` so users can resume seamlessly after reload.

## Acceptance Criteria

- Questions are contextual and anchored to real `section` + `target_item_id` entries.
- User answers, skips, and edits persist across reloads.
- `original_parsed_json` remains untouched; verified additions live in `enriched_profile_json`.
- Proposals can be approved, modified (with custom text), or rejected individually.
- Rejected proposals are excluded from rewriting; no achievements or numbers are fabricated.
- Workflow succeeds even if the user skips optional questions.
