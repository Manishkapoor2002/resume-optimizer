> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 09-FINAL-EVALUATION.md — Phase 9: Final Resume Quality Assurance

## Objective

Re-evaluate the actual generated final PDF resume using the exact same Phase 4 scoring engine and rubric used for the original resume, enabling a transparent, evidence-based before/after comparison.

## Inputs

- Original `ResumeScore` (Phase 4).
- Approved `ResumeVersion` (`structured_json` and `markdown_content`).
- Generated final `GeneratedDocument` (`.pdf` file + `qa_report_json` from Phase 8).
- Optional linked `JobDescription` and baseline `JobAlignmentReport` (Phase 6).

## Evaluation Pipeline

1. **Extract from the actual generated PDF:** Run Phase 2's `PyMuPDF` layout-aware text extractor on the generated `.pdf` file (`GeneratedDocument.pdf_path`) so ATS parsing, reading order, and text completeness of the final artifact are genuinely verified.
2. **Run Phase 4 scoring engine (`OPENROUTER_EVALUATION_MODEL` or `OPENROUTER_SCORING_MODEL`, `temperature=0.0`):**
   - Pass the PDF-extracted text + `ResumeVersion.structured_json` + deterministic checks through the exact same 9-category rubric and weights (`04-RESUME-CRITIC-AND-SCORING.md`).
   - Never change weights or inflate scores automatically.
3. **Run optional Phase 6 JD alignment re-evaluation:**
   - If the `ResumeVersion` is linked to a `JobDescription`, re-run the Phase 6 alignment scorer against the final resume to compute original vs. final JD alignment delta.
4. **Separate PDF layout issues from content issues:**
   - Surface Phase 8 `PDFQualityReport` layout/pagination findings in a dedicated `pdf_layout_diagnostics` section so formatting defects are clearly distinguished from resume content weaknesses.

## Canonical Comparison Table

All keys and weights match [04-RESUME-CRITIC-AND-SCORING.md](04-RESUME-CRITIC-AND-SCORING.md) identically:

| Canonical Key | Category | Original | Final | Delta |
| :--- | :--- | :---: | :---: | :---: |
| `ats_compatibility` | ATS Compatibility | `/15` | `/15` | `+/-` |
| `professional_summary` | Professional Summary | `/10` | `/10` | `+/-` |
| `work_experience` | Work Experience | `/20` | `/20` | `+/-` |
| `technical_skills` | Technical Skills | `/10` | `/10` | `+/-` |
| `achievements_impact` | Achievements and Impact | `/15` | `/15` | `+/-` |
| `formatting_readability` | Formatting and Readability | `/10` | `/10` | `+/-` |
| `grammar_language` | Grammar and Language | `/5` | `/5` | `+/-` |
| `career_progression` | Career Progression | `/10` | `/10` | `+/-` |
| `overall_competitiveness` | Overall Competitiveness | `/5` | `/5` | `+/-` |
| **Total** | **Overall Score** | **`/100`** | **`/100`** | **`+/-`** |

## Results Dashboard

Display:
- Original score vs. Final score and net score delta (`final - original`).
- Category-by-category comparison chart and delta table with explanations.
- Optional Job-Specific Alignment delta (original alignment vs. final alignment), if applicable.
- Remaining content weaknesses & outstanding recommendations.
- Separate PDF layout/formatting diagnostics panel (from Phase 8 QA + PyMuPDF extraction check).
- Explicit disclaimer: a higher rubric score reflects clearer writing, evidence, and ATS readability—it does not guarantee interviews.
- Evaluation iteration selector if the user has run multiple rewrite -> export -> evaluation cycles.

## Additional Improvement Cycle

If critical weaknesses or PDF layout issues remain:
- Highlight remaining issues and explain their impact.
- Offer **"Return to Rewriting (Phase 7)"** or **"Adjust PDF Template (Phase 8)"** buttons.
- Preserve prior `ResumeScore` (`evaluation_target="final"`) records linked to their `version_id` so multi-round progress can be inspected.

## Acceptance Criteria

- Original and final evaluations use identical canonical category keys, weights, and server-side sum validation.
- Final evaluation reads and checks the actual generated `.pdf` artifact.
- Score differences (`final - original`) are mathematically exact.
- PDF formatting diagnostics are separated from content issues.
- Optional JD alignment delta is computed when a JD is linked.
- Final evaluations persist in SQLite and support multi-cycle re-entry back to Phase 7/8.

## Evaluation consistency repair

Use the export's frozen structured snapshot instead of a subsequently edited version. Extract the actual PDF and reject evaluation with `EXPORT_CONTENT_INCOMPLETE` when source-word recall is below 95%. Only non-stale original scores can be comparison baselines; otherwise return a final score without an original score or delta. The existing rubric and weights remain unchanged.
