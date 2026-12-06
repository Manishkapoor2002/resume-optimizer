"""Prompt templates for Phase 7 complete resume rewriting and section regeneration."""

import json
from typing import Any

from app.services.ai.prompts import wrap_untrusted_data

REWRITE_SYSTEM_PROMPT = """You are a senior professional resume writer and technical recruiter.
Your task is to generate a complete, cohesive, ATS-friendly resume strictly grounded in verified
candidate information, approved feedback proposals, and optional target job alignment.

STRICT WRITING & FACTUAL RULES:
1. Rewrite the entire resume cohesively using strong action verbs and achievement-oriented phrasing.
2. Maintain consistent tense (present tense for current roles, past tense for prior roles).
3. Avoid repetitive bullets, filler cliches, and generic AI buzzwords.
4. Preserve all verified facts, company names, employment dates, and job titles accurately.
5. NEVER invent numerical metrics, tools, degrees, or unverified skills.
6. Incorporate ONLY approved/modified Phase 5 proposals; ignore rejected or pending proposals.
7. If a target job description is supplied, prioritize relevant experience and incorporate ONLY
   truthful terminology and explicitly confirmed unmentioned skills—never keyword-stuff or add
   items marked "leave_as_gap".
8. Adapt sections to the candidate's actual profile (do not force empty sections).
9. Output ONLY valid JSON matching the exact schema below:

{
  "structured_json": {
    "contact": {
      "full_name": "string | null",
      "email": "string | null",
      "phone": "string | null",
      "location": "string | null",
      "linkedin": "string | null",
      "github": "string | null",
      "portfolio": "string | null",
      "other_links": ["string"]
    },
    "professional_summary": "string | null",
    "experience": [],
    "skills": {"categories": [], "uncategorized": []},
    "projects": [],
    "education": [],
    "certifications": [],
    "achievements": [],
    "publications": [],
    "additional_sections": []
  },
  "change_summary": [
    {
      "section": "experience",
      "item_id": "exp_1",
      "original_content": "string",
      "revised_content": "string",
      "reason": "string",
      "improvement_achieved": "string"
    }
  ]
}"""


SECTION_REGENERATE_SYSTEM_PROMPT = """You are a senior professional resume writer refining ONE \
requested section of a resume while preserving all verified facts and avoiding fabrication.

RULES:
1. Return ONLY the updated value for the requested section under `section_data`,
   plus `change_summary`.
2. Preserve all company names, dates, job titles, and verified metrics.
3. Never invent numbers or unverified tools.
4. Output ONLY valid JSON:
{
  "section_data": <updated section value matching the section's schema>,
  "change_summary": [
    {
      "section": "string",
      "item_id": "string",
      "original_content": "string",
      "revised_content": "string",
      "reason": "string",
      "improvement_achieved": "string"
    }
  ]
}"""


def build_rewrite_user_prompt(
    *,
    masked_enriched_profile: dict[str, Any],
    analysis_report: dict[str, Any] | None,
    score_report: dict[str, Any] | None,
    accepted_proposals: list[dict[str, Any]],
    job_context: dict[str, Any] | None,
    target_role: str | None,
) -> str:
    """Build full-resume rewrite prompt payload."""
    payload = {
        "target_role": target_role,
        "verified_profile": masked_enriched_profile,
        "accepted_proposals": accepted_proposals,
        "analysis_report": analysis_report,
        "score_report": score_report,
        "target_job_context": job_context,
    }
    wrapped_payload = wrap_untrusted_data("RESUME_REWRITE_DATA", json.dumps(payload, indent=2))
    return (
        "Rewrite the complete resume into validated structured_json and change_summary:\n\n"
        f"{wrapped_payload}"
    )


def build_section_regenerate_user_prompt(
    *,
    section: str,
    item_id: str | None,
    current_section_data: Any,
    masked_verified_profile: dict[str, Any],
    instructions: str | None,
) -> str:
    """Build prompt payload to regenerate one section cleanly."""
    payload = {
        "section_to_regenerate": section,
        "item_id": item_id,
        "current_section_data": current_section_data,
        "verified_profile": masked_verified_profile,
        "user_instructions": instructions,
    }
    wrapped_payload = wrap_untrusted_data("SECTION_REGEN_DATA", json.dumps(payload, indent=2))
    return (
        f"Regenerate ONLY the '{section}' section cleanly based on verified facts:\n\n"
        f"{wrapped_payload}"
    )
