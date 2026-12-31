# Audit repair plan

1. Preserve exported structured content and Markdown as immutable snapshots; retain existing editing APIs. Migrate existing exports from linked versions, documenting that previously overwritten historical content cannot be reconstructed.
2. Evaluate exported content consistently with the documented Phase 9 contract. Verify extracted PDF completeness; do not silently replace the canonical schema with a lossy deterministic parser.
3. Keep project deletion retryable when filesystem cleanup fails and serialize deletion against long-running project operations.
4. Serialize restores and enforce unique project/version numbers in SQLite, with a migration handling existing duplicates.
5. Exclude stale original scores from evaluation comparisons and stale context from rewriting.
6. Validate factual identifiers and numerical claims in AI rewrites against verified input, with regression coverage and explicit limitations for semantic claims.
7. Resolve provider documentation conflict with the user before changing the provider contract.

Validation: targeted regression tests, backend suite, frontend suite/build, migration upgrade checks, diff review. Merge into the original dev branch and push only after required checks pass. Preserve the existing untracked AGENTS.md.

## Implementation notes

Export snapshots are backfilled from the linked version at migration time. Content overwritten before this repair cannot be recovered automatically. Final evaluation uses the snapshot and requires at least 95% source-word recall in the actual PDF, preserving the Phase 9 contract. This threshold remains a completeness heuristic, not proof that every claim appears correctly.

Deletion removes files before committing database deletion; cleanup failures preserve the project so deletion can be retried. A database failure after cleanup can leave a project whose files have been removed, but retrying deletion remains possible. Locks are process-local; database uniqueness protects version numbering across workers, but cross-process operation serialization remains a limitation.

The factual guard rejects changed protected identities, new numeric tokens and unsupported structured skills. It does not prove semantic equivalence of rewritten prose; users must continue reviewing drafts. Approved proposal evidence and confirmed job skills are accepted. The test rewrite fixture now explicitly verifies the facts formerly invented by its mock response.

Provider decision: preserve Gemini/Nemotron, with the approved contract documented in PROVIDER-CONTRACT.md.

## Verification

- Backend full suite: 87 passed, 1 live-provider test deselected.
- Frontend: 32 passed across 18 files; production build passed.
- Alembic: complete upgrade chain passed against a fresh temporary SQLite database.
- Added regressions: frozen Markdown/DOCX after edits, stale-score exclusion, retryable deletion, duplicate version rejection, incomplete PDF rejection, and unsupported rewrite facts.
- Existing browser test had obsolete phase/template selectors; updated to the current five-phase UI and explicit AI normalization of the fixture.
- No live provider requests were used for validation.
- Updated Playwright full workflow: 1 passed (20.3s), covering export, evaluation, downloads, and deletion.
