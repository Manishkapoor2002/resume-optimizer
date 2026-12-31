> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 03-RESUME-ANALYSIS.md — Phase 3: Intelligent Resume Analysis

## Objective

Analyze the reviewed/extracted resume using deterministic document rules, spaCy NLP signals, and OpenRouter reasoning to produce structured, evidence-backed findings.

## Analysis Dimensions

- Professional positioning.
- Career progression.
- Experience relevance (informed by optional `target_role` and `target_seniority`).
- Technical skill coverage.
- Achievement quality (accomplishments vs. duties).
- Quantifiable impact.
- Grammar, tense, and language clarity.
- Content clarity and conciseness.
- ATS readability.
- Missing information.

## Implementation

### 1. Build Analysis Service

Create `backend/app/services/resume_analyzer.py` combining:
1. **Rule-based deterministic checks:**
   - Section completeness (contact info, summary, experience, skills, education).
   - Word count, bullet count per role, and average bullet length.
   - Repeated/near-duplicate bullets or overused starter verbs.
   - Weak action verb detection (e.g., *"worked on"*, *"helped with"*, *"responsible for"*).
   - First-person pronoun check (`I`, `me`, `my`).
   - Date format consistency check across experience/education entries (e.g., `MM/YYYY` vs. `Month YYYY`).
   - Chronological ordering and unexplained employment gap detection (> 3 months).
   - Quantified bullet ratio (bullets containing numbers, percentages, currency, or scale metrics).
2. **NLP-based analysis (`spaCy` `en_core_web_sm`):**
   - Sentence/clause complexity and passive voice detection.
   - Noun/verb POS tagging for strong action-verb verification.
   - Named entity and skill/technology surface extraction.
3. **OpenRouter-powered reasoning (`OPENROUTER_ANALYSIS_MODEL`, `temperature=0.2`):**
   - Pass PII-masked `ParsedResume`, extracted text, deterministic/NLP signals, and optional `target_role` / `target_seniority` (editable on `ResumeProject` before running analysis).

### 2. Specialized AI Prompt

- **Role:** Senior Resume Analyst.
- **Inputs:**
  - PII-masked `ParsedResume` JSON.
  - PII-masked `extracted_text`.
  - `deterministic_signals` JSON (from steps 1–2 above).
  - Optional `target_role` and `target_seniority`.
- **Analysis Rules:**
  - Do not confuse responsibilities with achievements.
  - Identify generic descriptions and missing technical context.
  - Detect weak action verbs, repeated content, and vague metrics.
  - Distinguish missing information (e.g., unstated scale/metrics) from actual resume weaknesses.
  - Never invent candidate information or fabricate metrics.

### 3. Evidence-Based Output Schema (`ResumeAnalysisReport`)

Every finding must reference an actual resume section, item identifier, and verbatim quote:

```json
{
  "candidate_profile": {
    "headline": "string",
    "inferred_seniority": "junior | mid | senior | staff_plus | executive",
    "primary_domain": "string",
    "positioning_summary": "string"
  },
  "experience_summary": {
    "total_years_estimate": 5.5,
    "career_progression_notes": "string",
    "detected_gaps": [
      {
        "from_date": "string",
        "to_date": "string",
        "duration_months": 6,
        "note": "string"
      }
    ]
  },
  "technical_competencies": {
    "core_skills": ["string"],
    "supporting_tools": ["string"],
    "skills_mentioned_in_experience_only": ["string"],
    "skills_listed_without_experience_evidence": ["string"]
  },
  "strengths": [
    {
      "id": "str_1",
      "section": "experience",
      "item_id": "exp_1",
      "quote": "string",
      "title": "string",
      "explanation": "string"
    }
  ],
  "weaknesses": [
    {
      "id": "weak_1",
      "section": "experience",
      "item_id": "exp_1",
      "quote": "Worked on API development.",
      "issue_type": "responsibility_not_achievement | weak_verb | vague_metric | repetition | grammar | ats_formatting | date_inconsistency",
      "severity": "high | medium | low",
      "problem": "Experience bullet describes a responsibility rather than an outcome.",
      "recommendation": "Explain the API's purpose, your individual contribution, and measurable impact if available."
    }
  ],
  "missing_information": [
    {
      "id": "miss_1",
      "section": "experience",
      "item_id": "exp_1",
      "quote": "string | null",
      "missing_detail": "string",
      "why_it_matters": "string"
    }
  ],
  "improvement_opportunities": [
    {
      "id": "opp_1",
      "priority": "high | medium | low",
      "section": "string",
      "summary": "string"
    }
  ]
}
```

### 4. Frontend

Create an Analysis Dashboard containing:
- Optional `Target Role` / `Seniority` input bar with re-run button.
- Candidate overview & career progression summary (including detected gaps/date inconsistencies).
- Deterministic metrics strip (word count, quantified bullet %, weak verbs count).
- Technical competencies breakdown (highlighting skills listed without usage evidence and vice versa).
- Strengths, Weaknesses (grouped by severity with clickable links/highlights to the quoted resume statement), Missing Information, and Improvement Recommendations.

## Acceptance Criteria

- Analysis works with OpenRouter and persists both `deterministic_signals_json` and `analysis_json`.
- Structured output passes `ResumeAnalysisReport` Pydantic validation.
- Every weakness/strength references an actual resume section/item and quote.
- No invented candidate information or fabricated metrics.
- User can set/update target role and inspect/re-run analysis results.
