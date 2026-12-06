"""Job description requirement extraction and alignment matching service (Phase 6 & 9)."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.schemas.document import ParsedResume
from app.schemas.feedback import ImprovementProposal
from app.schemas.job import (
    JobAlignmentReport,
    ParsedJobDescription,
    RequirementMatch,
    UnmentionedSkillConfirmation,
)
from app.services.ai.model_config import AITask
from app.services.ai.prompts.job_matching import (
    JD_EXTRACTION_SYSTEM_PROMPT,
    JD_MATCHING_SYSTEM_PROMPT,
    build_jd_extraction_prompt,
    build_jd_matching_prompt,
)
from app.services.ai.router import AIRouter
from app.services.resume_analyzer import mask_parsed_resume_pii


async def extract_jd_requirements(
    *,
    raw_text: str,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> ParsedJobDescription:
    """Extract structured job requirements from raw JD text using OpenRouter."""
    parsed_jd, _ = await ai_router.generate_structured(
        task=AITask.JD_MATCHING,
        system_prompt=JD_EXTRACTION_SYSTEM_PROMPT,
        user_prompt=build_jd_extraction_prompt(raw_text),
        response_schema=ParsedJobDescription,
        db=db,
        project_id=project_id,
    )
    return parsed_jd


def summarize_approved_proposals(proposals: list[ImprovementProposal]) -> list[dict[str, Any]]:
    """Return effective approved or modified proposal payloads for downstream matching/rewriting."""
    accepted: list[dict[str, Any]] = []
    for prop in proposals:
        if prop.status == "approved":
            accepted.append(
                {
                    "id": prop.id,
                    "section": prop.section,
                    "target_item_id": prop.target_item_id,
                    "original_content": prop.original_content,
                    "approved_content": prop.recommended_content,
                }
            )
        elif prop.status == "modified" and prop.user_modified_content:
            accepted.append(
                {
                    "id": prop.id,
                    "section": prop.section,
                    "target_item_id": prop.target_item_id,
                    "original_content": prop.original_content,
                    "approved_content": prop.user_modified_content,
                }
            )
    return accepted


async def match_resume_to_jd(
    *,
    verified_profile: ParsedResume,
    proposals: list[ImprovementProposal],
    parsed_jd: ParsedJobDescription,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> JobAlignmentReport:
    """Compare verified candidate profile against extracted JD requirements."""
    masked_profile = mask_parsed_resume_pii(verified_profile)
    approved = summarize_approved_proposals(proposals)

    report, _ = await ai_router.generate_structured(
        task=AITask.JD_MATCHING,
        system_prompt=JD_MATCHING_SYSTEM_PROMPT,
        user_prompt=build_jd_matching_prompt(
            masked_verified_profile=masked_profile,
            approved_proposals=approved,
            parsed_jd=parsed_jd.model_dump(),
        ),
        response_schema=JobAlignmentReport,
        db=db,
        project_id=project_id,
    )

    normalized_matches: list[RequirementMatch] = []
    for idx, req in enumerate(report.requirement_matches, start=1):
        normalized_matches.append(req.model_copy(update={"id": req.id or f"req_{idx}"}))

    return report.model_copy(
        update={
            "requirement_matches": normalized_matches,
            "skill_confirmations": [],
        }
    )


def apply_skill_confirmations(
    report: JobAlignmentReport,
    confirmations: list[UnmentionedSkillConfirmation],
) -> JobAlignmentReport:
    """Persist user confirmations or leave-as-gap choices for unmentioned JD requirements."""
    known_ids = {req.id for req in report.requirement_matches}
    for conf in confirmations:
        if conf.requirement_id not in known_ids:
            raise NotFoundError(
                f"Requirement '{conf.requirement_id}' was not found in alignment report.",
                code="REQUIREMENT_NOT_FOUND",
            )
    return report.model_copy(update={"skill_confirmations": confirmations})
