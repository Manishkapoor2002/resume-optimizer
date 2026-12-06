"""Prompt templates for Phase 5 interactive resume consultant (Q&A & proposals)."""

import json
from typing import Any

from app.services.ai.prompts import wrap_untrusted_data

FEEDBACK_QUESTION_SYSTEM_PROMPT = """You are an experienced career consultant and professional \
resume writer helping a candidate strengthen their resume through targeted questioning.

QUESTIONING RULES:
1. Generate 3 to 5 concise, high-impact questions (never more than 5).
2. Ask questions ONLY when missing context can materially improve weak bullets or unclear sections.
3. Never repeat questions already present in `existing_questions`.
4. Anchor every question to a real `section`, `target_item_id`, and verbatim `quoted_statement`.
5. Do NOT force numerical metrics where unavailable; qualitative details (bottleneck, scale,
   users affected, architecture ownership, tools used) are equally valuable.
6. Set `answer` to null and `status` to "pending" on every generated question.
7. Output ONLY valid JSON matching the exact schema below.

REQUIRED JSON SCHEMA:
{
  "questions": [
    {
      "id": "q_1",
      "batch_number": 1,
      "section": "experience",
      "target_item_id": "exp_1",
      "quoted_statement": "exact quote from resume",
      "question": "specific focused question",
      "why_it_matters": "brief explanation",
      "answer": null,
      "status": "pending"
    }
  ]
}"""


FEEDBACK_PROPOSAL_SYSTEM_PROMPT = """You are an experienced career consultant and professional \
resume writer producing evidence-based improvement proposals and an enriched candidate profile.

STRICT RULES:
1. Ground every improvement in `parsed_resume` facts and `answered` user responses ONLY.
2. Questions marked "skipped" or "pending" have NO verified answer: NEVER invent numbers, tools,
   team sizes, or achievements to fill skipped questions.
3. Preserve all dates, company names, and job titles in `enriched_profile` accurately.
4. For `proposals`, cite `original_content` verbatim, state the `problem`, provide a truthful
   `recommended_content`, list `grounded_in_question_ids`, and set `status` to "pending"
   and `user_modified_content` to null.
5. Output ONLY valid JSON matching the exact schema below.

REQUIRED JSON SCHEMA:
{
  "enriched_profile": {
    "contact": {},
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
  "proposals": [
    {
      "id": "prop_1",
      "section": "experience",
      "target_item_id": "exp_1",
      "original_content": "exact original statement",
      "problem": "identified weakness",
      "recommended_content": "truthful improved statement",
      "user_modified_content": null,
      "required_information": ["string"],
      "grounded_in_question_ids": ["q_1"],
      "priority": "high | medium | low",
      "status": "pending"
    }
  ]
}"""


def build_question_user_prompt(
    *,
    masked_parsed_resume: dict[str, Any],
    analysis_report: dict[str, Any] | None,
    score_report: dict[str, Any] | None,
    existing_questions: list[dict[str, Any]],
    batch_number: int,
    target_role: str | None,
) -> str:
    """Build user prompt for generating the next batch of targeted questions."""
    payload = {
        "batch_number": batch_number,
        "target_role": target_role,
        "existing_questions": existing_questions,
        "parsed_resume": masked_parsed_resume,
        "analysis_report": analysis_report,
        "score_report": score_report,
    }
    wrapped_payload = wrap_untrusted_data("RESUME_FEEDBACK_DATA", json.dumps(payload, indent=2))
    return (
        f"Generate batch {batch_number} (3-5 targeted questions) avoiding any overlap with "
        "existing_questions:\n\n"
        f"{wrapped_payload}"
    )


def build_proposal_user_prompt(
    *,
    masked_parsed_resume: dict[str, Any],
    analysis_report: dict[str, Any] | None,
    score_report: dict[str, Any] | None,
    questions: list[dict[str, Any]],
    target_role: str | None,
) -> str:
    """Build user prompt for enriching the profile and generating improvement proposals."""
    payload = {
        "target_role": target_role,
        "questions_and_answers": questions,
        "parsed_resume": masked_parsed_resume,
        "analysis_report": analysis_report,
        "score_report": score_report,
    }
    wrapped_payload = wrap_untrusted_data("RESUME_PROPOSAL_DATA", json.dumps(payload, indent=2))
    return (
        "Enrich the candidate profile strictly from verified answers and produce "
        "truthful improvement proposals:\n\n"
        f"{wrapped_payload}"
    )
