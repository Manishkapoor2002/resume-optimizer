> Provider contract update (2026-12-31): Gemini and NVIDIA Nemotron are supported through the centralized AI router. References below to OpenRouter and OPENROUTER_* describe the original design and are superseded by [the current provider contract](PROVIDER-CONTRACT.md).

# 06-JOB-DESCRIPTION-MATCHING.md — Phase 6: Job Description Matching

## Objective

Allow users to optimize their resume against one or more specific target job descriptions while keeping the general resume version strictly separate and preserving factual accuracy.

This stage is **optional**.

## Input & Branching Model

- **Input methods:**
  - Paste job description text directly.
  - Upload a job description document (`PDF`, `DOCX`, `TXT`, `MD`, max 10 MB) reusing Phase 2 document text extractors.
- **Branching model:**
  - A `ResumeProject` can hold **0..N** `JobDescription` records (`id`, `title`, `company`, `raw_text`, `source_type`).
  - Rewriting in Phase 7 creates either a **General** `ResumeVersion` (`job_description_id = null`) or a **Job-Specific** `ResumeVersion` (`job_description_id = <jd.id>`), keeping general and tailored resumes completely independent.

## Requirement Extraction & Matching

### 1. Extracted JD Schema (`ParsedJobDescription`)

Extract via `OPENROUTER_JD_MATCHING_MODEL` (`temperature=0.0`):
- `job_title`, `company`, `seniority_level`
- `required_skills` (`["string"]`)
- `preferred_skills` (`["string"]`)
- `technologies` (`["string"]`)
- `experience_requirements` (`["string"]`)
- `responsibilities` (`["string"]`)
- `industry_terminology` (`["string"]`)
- `education_certifications` (`["string"]`)

### 2. Matching Engine

Compare the extracted JD against the candidate's verified profile (`enriched_profile_json` + approved Phase 5 proposals).

Classify every requirement into one of four statuses:
- `strong_match`: Clearly demonstrated with direct evidence in verified profile.
- `partial_match`: Related experience or adjacent technology exists, but wording/depth can be clarified truthfully.
- `not_demonstrated`: Not mentioned in the resume, so it may either be absent or simply omitted.
- `explicitly_missing`: Clearly lacks a required credential, years threshold, or core domain background.

### 3. Job-Specific Alignment Score (`JobAlignmentReport`)

Create a separate **Job Alignment Score (0–100)** measuring documented alignment with the supplied JD (never predicting interview probability):

| Alignment Category | Weight |
| :--- | :---: |
| Required Skills & Technologies | 40 |
| Experience & Responsibilities Fit | 30 |
| Preferred Skills & Domain Terminology | 20 |
| Education & Certifications | 10 |
| **Total** | **100** |

Server-side Pydantic validation enforces `overall_alignment_score == sum(category.score)`.

```json
{
  "overall_alignment_score": 74,
  "categories": [
    {
      "key": "required_skills",
      "name": "Required Skills & Technologies",
      "score": 32,
      "max_score": 40,
      "explanation": "string"
    }
  ],
  "requirement_matches": [
    {
      "id": "req_1",
      "requirement": "FastAPI & async Python",
      "category": "required_skills",
      "importance": "required | preferred",
      "status": "strong_match | partial_match | not_demonstrated | explicitly_missing",
      "evidence": ["exp_1: Built async REST APIs with FastAPI"],
      "recommendation": "string | null"
    }
  ],
  "keyword_placement_suggestions": ["string"],
  "experience_prioritization": ["string"],
  "genuine_gaps": ["string"]
}
```

### 4. Unmentioned Skill Confirmation (Pre-Rewrite Check)

For requirements classified as `not_demonstrated`, allow the user in the UI to optionally confirm:
- *"I have this experience — here is where/how I used it"* (recorded into the JD context for Phase 7 without modifying the original resume), **or**
- *"Leave as gap"* (strictly excluded from Phase 7 rewriting).

## Important Rules

- Never add unverified skills.
- Never claim experience or seniority the candidate does not have.
- Do not keyword-stuff.
- Preserve factual accuracy.
- Keep the general resume version separate from job-specific versions.

## Acceptance Criteria

- Job descriptions can be pasted or uploaded (`PDF`, `DOCX`, `TXT`, `MD`).
- JD requirements are extracted and validated against `ParsedJobDescription`.
- Matching results classify requirements with explicit evidence citations.
- Alignment score is separate from the Phase 4 general resume score and sums accurately.
- Unmentioned skills can be confirmed or left as gaps before rewriting.
- Original and general resume records remain unchanged.
