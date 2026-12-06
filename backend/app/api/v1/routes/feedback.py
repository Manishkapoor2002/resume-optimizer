"""Phase 5 interactive feedback, questioning, and proposal approval routes."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.db.database import get_db
from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import WorkflowStage
from app.db.models.document import ResumeDocument
from app.db.models.feedback import ResumeFeedback
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.schemas.analysis import ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.feedback import (
    FeedbackQuestion,
    GenerateQuestionsRequest,
    ImprovementProposal,
    ResumeFeedbackResponse,
    SubmitAnswersRequest,
    UpdateProposalsRequest,
)
from app.schemas.score import ResumeScoreReport
from app.services.ai.router import AIRouter
from app.services.feedback_engine import (
    apply_proposal_decisions,
    apply_question_answers,
    generate_proposals_and_enrich,
    generate_question_batch,
)
from app.services.locks import project_lock_manager

router = APIRouter(prefix="/projects/{project_id}/feedback", tags=["feedback"])


def get_ai_router() -> AIRouter:
    """FastAPI dependency returning the centralized AIRouter."""
    return AIRouter()


async def _get_project_or_404(project_id: str, db: AsyncSession) -> ResumeProject:
    project = (
        await db.execute(select(ResumeProject).where(ResumeProject.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' was not found.", code="PROJECT_NOT_FOUND")
    return project


async def _get_latest_document_or_404(project_id: str, db: AsyncSession) -> ResumeDocument:
    doc = (
        await db.execute(
            select(ResumeDocument)
            .where(ResumeDocument.project_id == project_id)
            .order_by(ResumeDocument.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError(
            "Upload and parse a resume before starting feedback.",
            code="DOCUMENT_NOT_FOUND",
        )
    return doc


async def _get_feedback_or_404(project_id: str, db: AsyncSession) -> ResumeFeedback:
    fb = (
        await db.execute(
            select(ResumeFeedback)
            .where(ResumeFeedback.project_id == project_id)
            .order_by(ResumeFeedback.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if fb is None:
        raise NotFoundError(
            "No feedback session exists for this project yet.",
            code="FEEDBACK_NOT_FOUND",
        )
    return fb


async def _load_analysis_and_score(
    project_id: str,
    db: AsyncSession,
) -> tuple[ResumeAnalysisReport | None, ResumeScoreReport | None]:
    analysis_row = (
        await db.execute(
            select(ResumeAnalysis)
            .where(ResumeAnalysis.project_id == project_id)
            .order_by(ResumeAnalysis.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    score_row = (
        await db.execute(
            select(ResumeScore)
            .where(
                ResumeScore.project_id == project_id,
                ResumeScore.evaluation_target == "original",
            )
            .order_by(ResumeScore.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    analysis_report = (
        ResumeAnalysisReport.model_validate(analysis_row.analysis_json)
        if analysis_row and analysis_row.analysis_json
        else None
    )
    score_report = (
        ResumeScoreReport.model_validate(score_row.full_report_json)
        if score_row and score_row.full_report_json
        else None
    )
    return analysis_report, score_report


@router.get("", response_model=ResumeFeedbackResponse)
async def get_feedback(
    project_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResumeFeedbackResponse:
    """Fetch persisted feedback questions, proposals, and enriched profile."""
    await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)
    fb = await _get_feedback_or_404(project_id, db)
    return ResumeFeedbackResponse.from_orm_record(
        fb,
        enriched_profile=doc.enriched_profile_json,
    )


@router.post("/questions", response_model=ResumeFeedbackResponse)
async def generate_questions(
    project_id: str,
    payload: GenerateQuestionsRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeFeedbackResponse:
    """Generate an initial or follow-up batch of 3-5 targeted questions."""
    project = await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure before generating feedback.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )
    if not doc.parsed_json:
        raise ConflictError("Resume must be parsed before feedback.", code="RESUME_NOT_PARSED")

    follow_up = payload.follow_up if payload is not None else False
    parsed_resume = ParsedResume.model_validate(doc.enriched_profile_json or doc.parsed_json)
    analysis_report, score_report = await _load_analysis_and_score(project.id, db)

    async with project_lock_manager.acquire(project_id, "feedback questioning"):
        existing_fb = (
            await db.execute(
                select(ResumeFeedback)
                .where(ResumeFeedback.project_id == project.id)
                .order_by(ResumeFeedback.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        existing_questions: list[FeedbackQuestion] = []
        batch_number = 1
        if existing_fb is not None and follow_up:
            existing_questions = [
                FeedbackQuestion.model_validate(q) for q in (existing_fb.questions_json or [])
            ]
            batch_number = existing_fb.current_batch + 1

        new_batch = await generate_question_batch(
            parsed_resume=parsed_resume,
            analysis_report=analysis_report,
            score_report=score_report,
            existing_questions=existing_questions,
            batch_number=batch_number,
            target_role=project.target_role,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        combined_questions = [*existing_questions, *new_batch]
        if existing_fb is None:
            fb = ResumeFeedback(
                project_id=project.id,
                questions_json=[q.model_dump() for q in combined_questions],
                proposals_json=[],
                current_batch=batch_number,
                status="questioning",
            )
            db.add(fb)
        else:
            existing_fb.questions_json = [q.model_dump() for q in combined_questions]
            existing_fb.current_batch = batch_number
            existing_fb.status = "questioning"
            fb = existing_fb

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
            WorkflowStage.ANALYZED,
            WorkflowStage.SCORED,
        ):
            project.current_stage = WorkflowStage.FEEDBACK

        await db.commit()
        await db.refresh(fb)
        return ResumeFeedbackResponse.from_orm_record(
            fb,
            enriched_profile=doc.enriched_profile_json,
        )


@router.put("/answers", response_model=ResumeFeedbackResponse)
async def submit_answers(
    project_id: str,
    payload: SubmitAnswersRequest,
    db: AsyncSession = Depends(get_db),
) -> ResumeFeedbackResponse:
    """Save candidate answers, skips, or answer edits."""
    await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)
    fb = await _get_feedback_or_404(project_id, db)

    existing_questions = [FeedbackQuestion.model_validate(q) for q in (fb.questions_json or [])]
    updated_questions = apply_question_answers(existing_questions, payload.answers)
    fb.questions_json = [q.model_dump() for q in updated_questions]

    await db.commit()
    await db.refresh(fb)
    return ResumeFeedbackResponse.from_orm_record(
        fb,
        enriched_profile=doc.enriched_profile_json,
    )


@router.post("/proposals", response_model=ResumeFeedbackResponse)
async def generate_proposals(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    ai_router: AIRouter = Depends(get_ai_router),
) -> ResumeFeedbackResponse:
    """Enrich candidate profile from verified answers and generate improvement proposals."""
    project = await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)

    if project.privacy_acknowledged_at is None:
        raise ConflictError(
            "Please review and acknowledge external AI data disclosure "
            "before generating proposals.",
            code="PRIVACY_NOT_ACKNOWLEDGED",
        )
    if not doc.parsed_json:
        raise ConflictError("Resume must be parsed before proposals.", code="RESUME_NOT_PARSED")

    original_parsed = ParsedResume.model_validate(doc.parsed_json)
    analysis_report, score_report = await _load_analysis_and_score(project.id, db)

    async with project_lock_manager.acquire(project_id, "feedback proposals"):
        fb = (
            await db.execute(
                select(ResumeFeedback)
                .where(ResumeFeedback.project_id == project.id)
                .order_by(ResumeFeedback.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        questions = (
            [FeedbackQuestion.model_validate(q) for q in (fb.questions_json or [])]
            if fb is not None
            else []
        )

        enriched_profile, proposals = await generate_proposals_and_enrich(
            original_parsed=original_parsed,
            analysis_report=analysis_report,
            score_report=score_report,
            questions=questions,
            target_role=project.target_role,
            ai_router=ai_router,
            db=db,
            project_id=project.id,
        )

        # Keep doc.parsed_json immutable; write updates to doc.enriched_profile_json
        doc.enriched_profile_json = enriched_profile.model_dump()

        if fb is None:
            fb = ResumeFeedback(
                project_id=project.id,
                questions_json=[],
                proposals_json=[p.model_dump() for p in proposals],
                current_batch=1,
                status="proposals_ready",
            )
            db.add(fb)
        else:
            fb.proposals_json = [p.model_dump() for p in proposals]
            fb.status = "proposals_ready"

        if project.current_stage in (
            WorkflowStage.CREATED,
            WorkflowStage.UPLOADED,
            WorkflowStage.PARSED,
            WorkflowStage.ANALYZED,
            WorkflowStage.SCORED,
        ):
            project.current_stage = WorkflowStage.FEEDBACK

        await db.commit()
        await db.refresh(fb)
        return ResumeFeedbackResponse.from_orm_record(
            fb,
            enriched_profile=doc.enriched_profile_json,
        )


@router.put("/proposals", response_model=ResumeFeedbackResponse)
async def update_proposal_decisions(
    project_id: str,
    payload: UpdateProposalsRequest,
    db: AsyncSession = Depends(get_db),
) -> ResumeFeedbackResponse:
    """Persist user approve, modify, or reject decisions on improvement proposals."""
    await _get_project_or_404(project_id, db)
    doc = await _get_latest_document_or_404(project_id, db)
    fb = await _get_feedback_or_404(project_id, db)

    existing_proposals = [ImprovementProposal.model_validate(p) for p in (fb.proposals_json or [])]
    updated_proposals = apply_proposal_decisions(existing_proposals, payload.decisions)
    fb.proposals_json = [p.model_dump() for p in updated_proposals]
    fb.status = (
        "completed" if all(p.status != "pending" for p in updated_proposals) else "in_review"
    )

    await db.commit()
    await db.refresh(fb)
    return ResumeFeedbackResponse.from_orm_record(
        fb,
        enriched_profile=doc.enriched_profile_json,
    )
