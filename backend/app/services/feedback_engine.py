"""Interactive resume consultant service: questioning, profile enrichment, and proposals."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.schemas.analysis import ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.feedback import (
    FeedbackQuestion,
    ImprovementProposal,
    ProposalDecisionItem,
    ProposalsAndEnrichmentAIOutput,
    QuestionAnswerItem,
    QuestionBatchAIOutput,
)
from app.schemas.score import ResumeScoreReport
from app.services.ai.model_config import AITask
from app.services.ai.prompts.feedback import (
    FEEDBACK_PROPOSAL_SYSTEM_PROMPT,
    FEEDBACK_QUESTION_SYSTEM_PROMPT,
    build_proposal_user_prompt,
    build_question_user_prompt,
)
from app.services.ai.router import AIRouter
from app.services.resume_analyzer import mask_parsed_resume_pii


async def generate_question_batch(
    *,
    parsed_resume: ParsedResume,
    analysis_report: ResumeAnalysisReport | None,
    score_report: ResumeScoreReport | None,
    existing_questions: list[FeedbackQuestion],
    batch_number: int,
    target_role: str | None,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> list[FeedbackQuestion]:
    """Generate 3-5 contextual questions grounded in analysis and scoring feedback."""
    masked_parsed = mask_parsed_resume_pii(parsed_resume)
    batch_output, _ = await ai_router.generate_structured(
        task=AITask.FEEDBACK,
        system_prompt=FEEDBACK_QUESTION_SYSTEM_PROMPT,
        user_prompt=build_question_user_prompt(
            masked_parsed_resume=masked_parsed,
            analysis_report=analysis_report.model_dump() if analysis_report else None,
            score_report=score_report.model_dump() if score_report else None,
            existing_questions=[q.model_dump() for q in existing_questions],
            batch_number=batch_number,
            target_role=target_role,
        ),
        response_schema=QuestionBatchAIOutput,
        db=db,
        project_id=project_id,
    )

    start_index = len(existing_questions) + 1
    normalized: list[FeedbackQuestion] = []
    for idx, q in enumerate(batch_output.questions[:5]):
        normalized.append(
            FeedbackQuestion(
                id=f"q_{start_index + idx}",
                batch_number=batch_number,
                section=q.section,
                target_item_id=q.target_item_id or "general",
                quoted_statement=q.quoted_statement,
                question=q.question,
                why_it_matters=q.why_it_matters,
                answer=None,
                status="pending",
            )
        )
    return normalized


def apply_question_answers(
    existing_questions: list[FeedbackQuestion],
    answers: list[QuestionAnswerItem],
) -> list[FeedbackQuestion]:
    """Apply user answer, skip, or edit updates to persisted questions."""
    by_id = {q.id: q.model_copy() for q in existing_questions}
    for item in answers:
        target = by_id.get(item.id)
        if target is None:
            raise NotFoundError(
                f"Feedback question '{item.id}' was not found.",
                code="QUESTION_NOT_FOUND",
            )
        if item.status == "answered":
            cleaned = (item.answer or "").strip()
            if not cleaned:
                raise AppError(
                    code="EMPTY_ANSWER",
                    message=(
                        f"Answer for question '{item.id}' cannot be empty when marked answered."
                    ),
                    status_code=422,
                )
            target.answer = cleaned
            target.status = "answered"
        elif item.status == "skipped":
            target.answer = None
            target.status = "skipped"
        else:
            target.answer = item.answer.strip() if item.answer else None
            target.status = "pending"

    return [by_id[q.id] for q in existing_questions]


async def generate_proposals_and_enrich(
    *,
    original_parsed: ParsedResume,
    analysis_report: ResumeAnalysisReport | None,
    score_report: ResumeScoreReport | None,
    questions: list[FeedbackQuestion],
    target_role: str | None,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> tuple[ParsedResume, list[ImprovementProposal]]:
    """Enrich candidate profile from verified answers and generate improvement proposals."""
    masked_parsed = mask_parsed_resume_pii(original_parsed)
    ai_output, _ = await ai_router.generate_structured(
        task=AITask.FEEDBACK,
        system_prompt=FEEDBACK_PROPOSAL_SYSTEM_PROMPT,
        user_prompt=build_proposal_user_prompt(
            masked_parsed_resume=masked_parsed,
            analysis_report=analysis_report.model_dump() if analysis_report else None,
            score_report=score_report.model_dump() if score_report else None,
            questions=[q.model_dump() for q in questions],
            target_role=target_role,
        ),
        response_schema=ProposalsAndEnrichmentAIOutput,
        db=db,
        project_id=project_id,
    )

    # Restore real local contact PII onto enriched_profile (never overwrite with redaction markers)
    enriched = ai_output.enriched_profile.model_copy(
        update={"contact": original_parsed.contact.model_copy()}
    )

    proposals: list[ImprovementProposal] = []
    for idx, prop in enumerate(ai_output.proposals, start=1):
        proposals.append(
            ImprovementProposal(
                id=f"prop_{idx}",
                section=prop.section,
                target_item_id=prop.target_item_id or "general",
                original_content=prop.original_content,
                problem=prop.problem,
                recommended_content=prop.recommended_content,
                user_modified_content=None,
                required_information=prop.required_information,
                grounded_in_question_ids=prop.grounded_in_question_ids,
                priority=prop.priority,
                status="pending",
            )
        )
    return enriched, proposals


def apply_proposal_decisions(
    existing_proposals: list[ImprovementProposal],
    decisions: list[ProposalDecisionItem],
) -> list[ImprovementProposal]:
    """Update proposal approval, modification, or rejection decisions."""
    by_id = {p.id: p.model_copy() for p in existing_proposals}
    for decision in decisions:
        target = by_id.get(decision.id)
        if target is None:
            raise NotFoundError(
                f"Improvement proposal '{decision.id}' was not found.",
                code="PROPOSAL_NOT_FOUND",
            )
        target.status = decision.status
        if decision.status == "modified":
            target.user_modified_content = (decision.user_modified_content or "").strip()
        else:
            target.user_modified_content = None

    return [by_id[p.id] for p in existing_proposals]
