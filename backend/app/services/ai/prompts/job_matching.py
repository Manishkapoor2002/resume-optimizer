"""Prompt templates for Phase 6 JD requirement extraction and resume alignment matching."""

import json
from typing import Any

from app.services.ai.prompts import wrap_untrusted_data

JD_EXTRACTION_SYSTEM_PROMPT = """You are a precise technical recruiter parsing a job description.
Extract structured requirements verbatim without inventing skills or assumptions.
Strictly separate must-have qualifications (`required_skills`) from nice-to-have bonuses
(`preferred_skills`), and capture exact tools, seniority signals, and domain terminology.
Output ONLY valid JSON matching the exact schema below:

{
  "job_title": "string",
  "company": "string | null",
  "seniority_level": "string | null",
  "required_skills": ["string"],
  "preferred_skills": ["string"],
  "technologies": ["string"],
  "experience_requirements": ["string"],
  "responsibilities": ["string"],
  "industry_terminology": ["string"],
  "education_certifications": ["string"]
}"""


JD_MATCHING_SYSTEM_PROMPT = """You are an evidence-based Job Alignment Analyst comparing a \
candidate's verified resume profile against a target job description.

STRICT RULES:
1. NEVER add unverified skills or claim experience/seniority the candidate does not possess.
2. Do NOT recommend keyword-stuffing; recommend mirroring 8-20 exact hard skills, tools, job
   titles, and qualifications verbatim (preferring exact posting terms over synonyms, and including
   both the spelled-out term and acronym once where helpful, e.g., Search Engine Optimization
   (SEO)) strictly grounded in verified experience.
3. Classify every key requirement into exactly one of:
   - "strong_match": directly demonstrated with evidence in verified profile/approved proposals.
   - "partial_match": related experience or adjacent tech exists and can be clarified truthfully.
   - "not_demonstrated": not mentioned in resume (might be absent or omitted by the candidate).
   - "explicitly_missing": clearly lacks a required credential, years threshold, or domain.
4. Score the 4 Job Alignment categories within their exact ceilings:
   - required_skills ("Required Skills & Technologies"): score in [0..40]
   - experience_fit ("Experience & Responsibilities Fit"): score in [0..30]
   - preferred_terminology ("Preferred Skills & Domain Terminology"): score in [0..20]
   - education_certifications ("Education & Certifications"): score in [0..10]
5. Use `experience_prioritization` to provide a concrete tailoring strategy: rank which verified
   experiences and projects to emphasize in the top third of the resume, and note truthful
   transferable framing for `partial_match` requirements. Flag genuine qualification gaps or
   posting risk/scope mismatches transparently inside `genuine_gaps`.
6. The alignment score measures documented alignment ONLY, never interview probability.
7. Output ONLY valid JSON matching the exact schema below:

{
  "overall_alignment_score": 74,
  "categories": [
    {
      "key": "required_skills | experience_fit | preferred_terminology | education_certifications",
      "name": "string",
      "score": 32,
      "max_score": 40,
      "explanation": "string"
    }
  ],
  "requirement_matches": [
    {
      "id": "req_1",
      "requirement": "string",
      "category": "required_skills | experience_fit | preferred_terminology | "
      "education_certifications",
      "importance": "required | preferred",
      "status": "strong_match | partial_match | not_demonstrated | explicitly_missing",
      "evidence": ["exp_1: exact verified evidence"],
      "recommendation": "string | null"
    }
  ],
  "keyword_placement_suggestions": ["string"],
  "experience_prioritization": ["string"],
  "genuine_gaps": ["string"],
  "skill_confirmations": []
}"""


def build_jd_extraction_prompt(raw_text: str) -> str:
    """Build user prompt for extracting structured JD requirements inside data tags."""
    return (
        "Extract structured requirements from this job description:\n\n"
        f"{wrap_untrusted_data('job_description', raw_text)}"
    )


def build_jd_matching_prompt(
    *,
    masked_verified_profile: dict[str, Any],
    approved_proposals: list[dict[str, Any]],
    parsed_jd: dict[str, Any],
) -> str:
    """Build user prompt for evidence-based JD matching."""
    payload = {
        "parsed_job_description": parsed_jd,
        "verified_candidate_profile": masked_verified_profile,
        "approved_feedback_improvements": approved_proposals,
    }
    return (
        "Compare the candidate's verified profile against the job description and return "
        "the alignment report JSON:\n\n"
        f"{json.dumps(payload, indent=2)}"
    )
