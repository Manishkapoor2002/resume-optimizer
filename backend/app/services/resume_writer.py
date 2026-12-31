"""Complete resume rewriting and per-section regeneration service (Phase 7)."""

import json
from typing import Any

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import GeminiMalformedResponseError
from app.schemas.analysis import ResumeAnalysisReport
from app.schemas.document import (
    CertificationItem,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    ProjectItem,
    SkillsSection,
)
from app.schemas.feedback import ImprovementProposal
from app.schemas.job import JobAlignmentReport
from app.schemas.score import ResumeScoreReport
from app.schemas.version import ChangeSummaryItem, RegenerableSection, RewriteAIOutput
from app.services.ai.model_config import AITask
from app.services.ai.prompts.rewriting import (
    REWRITE_SYSTEM_PROMPT,
    SECTION_REGENERATE_SYSTEM_PROMPT,
    build_rewrite_user_prompt,
    build_section_regenerate_user_prompt,
)
from app.services.ai.router import AIRouter
from app.services.job_matcher import summarize_approved_proposals
from app.services.resume_analyzer import mask_parsed_resume_pii
from app.services.resume_formatting import normalize_resume_for_export
from app.services.resume_markdown import structured_to_markdown
from app.services.rewrite_validation import validate_rewrite_facts


class _RawSectionRegenerateOutput(BaseModel):
    section_data: Any
    change_summary: list[ChangeSummaryItem] = Field(default_factory=list)


def _build_job_context(
    *,
    job_title: str,
    company: str | None,
    raw_text: str,
    parsed_requirements: dict[str, Any] | None,
    match_results: dict[str, Any] | None,
) -> dict[str, Any]:
    confirmed_skills: list[dict[str, str]] = []
    alignment_summary: dict[str, Any] | None = None
    if match_results:
        report = JobAlignmentReport.model_validate(match_results)
        confirmed_skills = [
            {
                "requirement": c.requirement,
                "user_context": c.user_context or "",
            }
            for c in report.skill_confirmations
            if c.decision == "confirmed" and c.user_context
        ]
        alignment_summary = {
            "keyword_placement_suggestions": report.keyword_placement_suggestions,
            "experience_prioritization": report.experience_prioritization,
            "genuine_gaps_do_not_claim": report.genuine_gaps,
        }

    return {
        "job_title": job_title,
        "company": company,
        "parsed_requirements": parsed_requirements,
        "raw_description_excerpt": raw_text[:4000],
        "alignment_guidance": alignment_summary,
        "confirmed_unmentioned_skills": confirmed_skills,
    }


async def rewrite_full_resume(
    *,
    verified_profile: ParsedResume,
    analysis_report: ResumeAnalysisReport | None,
    score_report: ResumeScoreReport | None,
    proposals: list[ImprovementProposal],
    include_pending_proposals: bool,
    job_context_source: dict[str, Any] | None,
    target_role: str | None,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> tuple[ParsedResume, str, list[ChangeSummaryItem]]:
    """Generate a cohesive rewritten resume in validated structured JSON + canonical Markdown."""
    accepted = summarize_approved_proposals(proposals)
    if include_pending_proposals:
        for prop in proposals:
            if prop.status == "pending":
                accepted.append(
                    {
                        "id": prop.id,
                        "section": prop.section,
                        "target_item_id": prop.target_item_id,
                        "original_content": prop.original_content,
                        "approved_content": prop.recommended_content,
                    }
                )

    job_ctx = _build_job_context(**job_context_source) if job_context_source else None
    masked_profile = mask_parsed_resume_pii(verified_profile)

    ai_output, _ = await ai_router.generate_structured(
        task=AITask.REWRITE,
        system_prompt=REWRITE_SYSTEM_PROMPT,
        user_prompt=build_rewrite_user_prompt(
            masked_enriched_profile=masked_profile,
            analysis_report=analysis_report.model_dump() if analysis_report else None,
            score_report=score_report.model_dump() if score_report else None,
            accepted_proposals=accepted,
            job_context=job_ctx,
            target_role=target_role,
        ),
        response_schema=RewriteAIOutput,
        db=db,
        project_id=project_id,
    )

    # Restore exact local contact PII and standardize ATS dates across JSON + Markdown
    rewritten_structured = normalize_resume_for_export(
        ai_output.structured_json.model_copy(
            update={"contact": verified_profile.contact.model_copy()}
        )
    )
    validate_rewrite_facts(
        verified_profile,
        rewritten_structured,
        [
            json.dumps(summarize_approved_proposals(proposals)),
            json.dumps(job_ctx.get("confirmed_unmentioned_skills", [])) if job_ctx else "",
        ],
    )
    markdown = structured_to_markdown(rewritten_structured)
    return rewritten_structured, markdown, ai_output.change_summary


async def regenerate_resume_section(
    *,
    current_structured: ParsedResume,
    verified_profile: ParsedResume,
    section: RegenerableSection,
    item_id: str | None,
    instructions: str | None,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> tuple[ParsedResume, str, list[ChangeSummaryItem]]:
    """Regenerate one resume section (or item) while keeping all other manual edits intact."""
    current_data = _extract_section_payload(current_structured, section, item_id)
    masked_profile = mask_parsed_resume_pii(verified_profile)

    raw_out, _ = await ai_router.generate_structured(
        task=AITask.REWRITE,
        system_prompt=SECTION_REGENERATE_SYSTEM_PROMPT,
        user_prompt=build_section_regenerate_user_prompt(
            section=section,
            item_id=item_id,
            current_section_data=current_data,
            masked_verified_profile=masked_profile,
            instructions=instructions,
        ),
        response_schema=_RawSectionRegenerateOutput,
        db=db,
        project_id=project_id,
    )

    merged = normalize_resume_for_export(
        _merge_section_payload(
            current_structured=current_structured,
            section=section,
            item_id=item_id,
            section_data=raw_out.section_data,
        )
    )
    validate_rewrite_facts(current_structured, merged, [verified_profile.model_dump_json()])
    markdown = structured_to_markdown(merged)
    return merged, markdown, raw_out.change_summary


def _extract_section_payload(
    structured: ParsedResume,
    section: RegenerableSection,
    item_id: str | None,
) -> Any:
    if item_id and section in {"experience", "projects"}:
        entries = structured.experience if section == "experience" else structured.projects
        match = next((item for item in entries if item.id == item_id), None)
        if match is not None:
            return match.model_dump()
    extractors: dict[RegenerableSection, Any] = {
        "professional_summary": structured.professional_summary,
        "skills": structured.skills.model_dump(),
        "experience": [e.model_dump() for e in structured.experience],
        "projects": [p.model_dump() for p in structured.projects],
        "education": [e.model_dump() for e in structured.education],
        "certifications": [c.model_dump() for c in structured.certifications],
        "achievements": list(structured.achievements),
    }
    return extractors[section]


_LIST_SECTION_TYPES: dict[str, Any] = {
    "experience": list[ExperienceItem],
    "projects": list[ProjectItem],
    "education": list[EducationItem],
    "certifications": list[CertificationItem],
    "achievements": list[str],
}


def _merge_section_payload(
    *,
    current_structured: ParsedResume,
    section: RegenerableSection,
    item_id: str | None,
    section_data: Any,
) -> ParsedResume:
    updated = current_structured.model_copy(deep=True)
    try:
        if section == "professional_summary":
            updated.professional_summary = (
                str(section_data).strip() if section_data is not None else None
            )
            return updated
        if section == "skills":
            updated.skills = SkillsSection.model_validate(section_data)
            return updated
        if item_id and isinstance(section_data, dict) and section in {"experience", "projects"}:
            _replace_single_item(updated, section, item_id, section_data)
            return updated
        validated_list = TypeAdapter(_LIST_SECTION_TYPES[section]).validate_python(section_data)
        setattr(updated, section, validated_list)
        return updated
    except ValidationError as exc:
        raise GeminiMalformedResponseError(
            f"AI returned invalid data for section '{section}': {exc.error_count()} errors."
        ) from exc


def _replace_single_item(
    updated: ParsedResume,
    section: str,
    item_id: str,
    section_data: dict[str, Any],
) -> None:
    if section == "experience":
        new_exp = ExperienceItem.model_validate(section_data)
        updated.experience = [new_exp if e.id == item_id else e for e in updated.experience]
    else:
        new_proj = ProjectItem.model_validate(section_data)
        updated.projects = [new_proj if p.id == item_id else p for p in updated.projects]
