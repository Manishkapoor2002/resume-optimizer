> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 04-RESUME-CRITIC-AND-SCORING.md — Phase 4: Resume Critic and Scoring Engine

## Objective

Build a critical, mathematically consistent resume evaluation engine that scores resumes out of 100 across 9 standardized categories and 3 reviewer perspectives.

## Canonical Scoring Framework

Use these exact canonical category keys, display names, and weights across **both** Phase 4 and Phase 9:

| Canonical Key | Display Name | Weight | Primary Evaluator Focus |
| :--- | :--- | :---: | :--- |
| `ats_compatibility` | ATS Compatibility | 15 | Deterministic structure/parsing + ATS Specialist |
| `professional_summary` | Professional Summary | 10 | Technical Recruiter + Hiring Manager |
| `work_experience` | Work Experience | 20 | Technical Recruiter + Hiring Manager |
| `technical_skills` | Technical Skills | 10 | ATS Specialist + Technical Recruiter |
| `achievements_impact` | Achievements and Impact | 15 | Hiring Manager |
| `formatting_readability` | Formatting and Readability | 10 | Deterministic layout/length + ATS Specialist |
| `grammar_language` | Grammar and Language | 5 | Deterministic grammar/pronouns + Reviewer |
| `career_progression` | Career Progression | 10 | Technical Recruiter |
| `overall_competitiveness` | Overall Competitiveness | 5 | Hiring Manager |
| **Total** | | **100** | |

## Implementation

### 1. Hybrid Scoring Engine (`backend/app/services/resume_scoring.py`)

Combine deterministic sub-scores and AI assessments with `temperature=0.0` for high reproducibility:
- **Deterministic checks** evaluate objective criteria and supply bounded sub-scores + hard flags into the scoring context:
  - *ATS Compatibility (deterministic portion, 7/15 pts):* standard section headings present, selectable text extracted cleanly, contact details present, zero parsing failure artifacts.
  - *Formatting and Readability (deterministic portion, 5/10 pts):* length within 1–2 pages (or 350–1,000 words for non-PDF uploads), consistent date formats, balanced bullet lengths (no walls of text > 4 lines per bullet).
  - *Grammar and Language (deterministic portion, 2/5 pts):* zero first-person pronouns, consistent verb tense markers, absence of placeholder text.
- **Plain-text/DOCX vs. PDF parity rule:** When scoring an original `.txt`/`.md`/`.docx` upload that lacks page geometry, evaluate `formatting_readability` on structural readability (heading hierarchy, bullet structure, word density, date consistency) so Phase 9 comparisons against the generated PDF remain fair and transparent.
- **AI assessment (`OPENROUTER_SCORING_MODEL`, `temperature=0.0`):** Evaluates content quality, impact, role relevance, and remaining rubric points using explicit band anchors (`0–25%` poor, `26–50%` weak, `51–75%` solid, `76–100%` exceptional).
- **Double-counting prevention:** Instruct the critic to penalize each specific issue primarily in its owning category (e.g., passive bullet verbs in `grammar_language` or `achievements_impact`, not across 4 categories at once).
- **Server-side math enforcement:** Never trust LLM arithmetic. Clamp each category score to `[0, max_score]` and compute `overall_score = sum(category.score for category in categories)` programmatically in Pydantic.

### 2. Three Reviewer Perspectives

Every evaluation must include explicit insights from three personas:
1. **ATS Specialist:** Document parsing, section structure, keyword clarity, formatting, readability.
2. **Technical Recruiter:** Technical competencies, experience depth, projects, role relevance, career progression.
3. **Hiring Manager:** Business impact, ownership, leadership, problem-solving, measurable accomplishments.

### 3. Canonical Scoring Output (`ResumeScoreReport`)

```json
{
  "overall_score": 72,
  "max_possible_score": 100,
  "categories": [
    {
      "key": "ats_compatibility",
      "name": "ATS Compatibility",
      "score": 12,
      "max_score": 15,
      "deterministic_score": 7,
      "ai_score": 5,
      "reason": "Clear headings and selectable text, but skills lack standard grouping.",
      "evidence": ["Experience section uses non-standard heading 'Where I Worked'"],
      "recommendations": ["Rename 'Where I Worked' to 'Professional Experience'"]
    }
  ],
  "reviewer_perspectives": {
    "ats_specialist": {
      "summary": "string",
      "top_findings": ["string"]
    },
    "technical_recruiter": {
      "summary": "string",
      "top_findings": ["string"]
    },
    "hiring_manager": {
      "summary": "string",
      "top_findings": ["string"]
    }
  },
  "strengths": ["string"],
  "critical_weaknesses": ["string"],
  "recruiter_concerns": ["string"],
  "priority_improvements": [
    {
      "priority": "high | medium | low",
      "category_key": "achievements_impact",
      "action": "string"
    }
  ]
}
```

### 4. Scoring Rules

- `overall_score` must be an integer (or 1-decimal consistently) between `0` and `100`.
- Every category score must satisfy `0 <= score <= max_score`, and `len(categories) == 9` covering all 9 canonical keys.
- `overall_score` must strictly equal the sum of the 9 category scores.
- Missing evidence must not be treated as proof of missing experience.
- Do not inflate scores.
- Use identical weights and rubric criteria for original (Phase 4) and rewritten PDF (Phase 9) resumes.

### 5. Frontend

Display:
- Overall score gauge/badge.
- Category-wise breakdown bar chart & table (showing deterministic vs. AI reasoning, evidence, and recommendations per category).
- Tabbed or card-based Reviewer Perspectives (`ATS Specialist`, `Technical Recruiter`, `Hiring Manager`).
- Critical weaknesses, recruiter concerns, and priority improvements list.
- Accessible charts and visual progress indicators with clear stale-score warning if earlier resume data changed.

## Acceptance Criteria

- Scores pass `ResumeScoreReport` Pydantic validation and are mathematically consistent (`overall_score == sum(categories)`).
- All 9 canonical categories and 3 reviewer perspectives are returned and persisted.
- Scoring explanations reference actual evidence.
- Results are reproducible within reasonable model variation (`temperature=0.0`).
- Identical rubric weights apply across all versions.
- User can inspect individual scoring categories and reviewer feedback.
