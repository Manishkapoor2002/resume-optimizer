"""Phase 9 final PDF evaluation service reusing Phase 2, 3, 4, 6, and 8 engines."""

import asyncio
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.security import safe_resolve_within
from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import WorkflowStage
from app.db.models.generated import GeneratedDocument
from app.db.models.job import JobDescription
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.db.models.version import ResumeVersion
from app.schemas.analysis import ResumeAnalysisReport
from app.schemas.document import ParsedResume
from app.schemas.evaluation import (
    CategoryComparisonItem,
    FinalEvaluationContext,
    FinalEvaluationItem,
    JDAlignmentComparison,
    PDFLayoutDiagnostics,
)
from app.schemas.export import PDFQualityReport
from app.schemas.job import ParsedJobDescription
from app.schemas.score import ResumeScoreReport
from app.services.ai.model_config import AITask
from app.services.ai.router import AIRouter
from app.services.documents.extractor import ExtractionResult, extract_document_text
from app.services.job_matcher import match_resume_to_jd
from app.services.pdf_qa import compute_word_recall
from app.services.resume_analyzer import compute_deterministic_signals
from app.services.resume_scoring import score_resume
from app.services.storage import StorageService

_STAGE_ORDER = [
    WorkflowStage.CREATED.value,
    WorkflowStage.UPLOADED.value,
    WorkflowStage.PARSED.value,
    WorkflowStage.ANALYZED.value,
    WorkflowStage.SCORED.value,
    WorkflowStage.FEEDBACK.value,
    WorkflowStage.JD_MATCHED.value,
    WorkflowStage.REWRITTEN.value,
    WorkflowStage.EXPORTED.value,
    WorkflowStage.EVALUATED.value,
]


def _build_layout_diagnostics(
    export_record: GeneratedDocument,
    extraction: ExtractionResult,
) -> PDFLayoutDiagnostics:
    qa = (
        PDFQualityReport.model_validate(export_record.qa_report_json)
        if export_record.qa_report_json
        else None
    )
    return PDFLayoutDiagnostics(
        export_id=export_record.id,
        template_id=export_record.template_id,
        page_size=export_record.page_size,
        qa_status=export_record.qa_status,
        page_count=qa.page_count if qa else extraction.metadata.page_count,
        extraction_method=extraction.metadata.extraction_method,
        extracted_char_count=extraction.metadata.char_count,
        word_recall_ratio=qa.word_recall_ratio if qa else None,
        fonts_embedded_ok=qa.fonts_embedded_ok if qa else None,
        clipped_blocks_count=qa.clipped_blocks_count if qa else 0,
        overlapping_blocks_count=qa.overlapping_blocks_count if qa else 0,
        sparse_last_page=qa.sparse_last_page if qa else False,
        warnings=list(qa.warnings) if qa else list(extraction.metadata.warnings),
        errors=list(qa.errors) if qa else [],
    )


def _build_category_comparisons(
    original_report: ResumeScoreReport | None,
    final_report: ResumeScoreReport,
) -> list[CategoryComparisonItem]:
    orig_map = {c.key: c for c in original_report.categories} if original_report else {}
    comparisons: list[CategoryComparisonItem] = []
    for final_cat in final_report.categories:
        orig_cat = orig_map.get(final_cat.key)
        orig_score = orig_cat.score if orig_cat else None
        delta = (final_cat.score - orig_score) if orig_score is not None else None
        comparisons.append(
            CategoryComparisonItem(
                key=final_cat.key,
                name=final_cat.name,
                max_score=final_cat.max_score,
                original_score=orig_score,
                final_score=final_cat.score,
                delta=delta,
                original_reason=orig_cat.reason if orig_cat else None,
                final_reason=final_cat.reason,
                final_evidence=list(final_cat.evidence),
                final_recommendations=list(final_cat.recommendations),
            )
        )
    return comparisons


def to_final_evaluation_item(record: ResumeScore) -> FinalEvaluationItem:
    """Serialize a persisted ResumeScore ('final') row into FinalEvaluationItem."""
    full_json: dict[str, Any] = dict(record.full_report_json or {})
    final_report = ResumeScoreReport.model_validate(full_json)
    ctx_raw = full_json.get("evaluation_context")
    if ctx_raw:
        ctx = FinalEvaluationContext.model_validate(ctx_raw)
        comparisons = ctx.category_comparisons
        orig_overall = ctx.original_overall_score
        layout_diag = ctx.pdf_layout_diagnostics
        jd_align = ctx.jd_alignment
        version_number = ctx.version_number
    else:
        comparisons = _build_category_comparisons(None, final_report)
        orig_overall = None
        layout_diag = PDFLayoutDiagnostics(
            export_id="unknown",
            template_id="classic_professional",
            page_size="letter",
            qa_status="passed",
            page_count=1,
            extraction_method="pymupdf",
            extracted_char_count=0,
        )
        jd_align = None
        version_number = None

    overall_delta = (record.overall_score - orig_overall) if orig_overall is not None else None
    return FinalEvaluationItem(
        id=record.id,
        project_id=record.project_id,
        version_id=record.version_id,
        version_number=version_number,
        overall_score=record.overall_score,
        original_overall_score=orig_overall,
        overall_delta=overall_delta,
        category_comparisons=comparisons,
        final_report=final_report,
        pdf_layout_diagnostics=layout_diag,
        jd_alignment=jd_align,
        created_at=record.created_at,
    )


async def evaluate_final_export(
    *,
    project: ResumeProject,
    export_record: GeneratedDocument,
    version: ResumeVersion,
    original_score_record: ResumeScore | None,
    linked_job: JobDescription | None,
    analysis_record: ResumeAnalysis | None,
    storage: StorageService,
    ai_router: AIRouter,
    db: AsyncSession,
) -> FinalEvaluationItem:
    """Extract text from generated PDF, re-score via Phase 4 engine, and persist delta."""
    exports_dir = storage.get_exports_dir(project.id)
    safe_pdf_path = safe_resolve_within(exports_dir, Path(export_record.pdf_path).name)
    if not safe_pdf_path.exists():
        raise NotFoundError(
            "Generated PDF artifact was not found on disk.",
            code="EXPORT_FILE_MISSING",
        )

    extraction = await asyncio.to_thread(extract_document_text, safe_pdf_path, ".pdf")
    version_parsed = ParsedResume.model_validate(
        export_record.structured_snapshot or version.structured_json
    )
    if compute_word_recall(version_parsed, extraction.text) < 0.95:
        raise ConflictError(
            "PDF content is incomplete. Regenerate the export before evaluation.",
            code="EXPORT_CONTENT_INCOMPLETE",
        )
    signals = compute_deterministic_signals(version_parsed, extraction.text)

    analysis_report = (
        ResumeAnalysisReport.model_validate(analysis_record.analysis_json)
        if analysis_record and analysis_record.analysis_json
        else None
    )

    final_report, _model_used = await score_resume(
        parsed=version_parsed,
        extracted_text=extraction.text,
        signals=signals,
        analysis_report=analysis_report,
        target_role=project.target_role,
        target_seniority=project.target_seniority,
        page_count=extraction.metadata.page_count,
        extraction_method=extraction.metadata.extraction_method,
        task=AITask.EVALUATION,
        ai_router=ai_router,
        db=db,
        project_id=project.id,
    )

    original_report = (
        ResumeScoreReport.model_validate(original_score_record.full_report_json)
        if original_score_record
        else None
    )
    comparisons = _build_category_comparisons(original_report, final_report)
    layout_diag = _build_layout_diagnostics(export_record, extraction)

    jd_comparison = await _evaluate_optional_jd_alignment(
        linked_job=linked_job,
        version_parsed=version_parsed,
        ai_router=ai_router,
        db=db,
        project_id=project.id,
    )

    eval_context = FinalEvaluationContext(
        export_id=export_record.id,
        original_score_id=original_score_record.id if original_score_record else None,
        original_overall_score=(
            original_score_record.overall_score if original_score_record else None
        ),
        version_number=version.version_number,
        category_comparisons=comparisons,
        pdf_layout_diagnostics=layout_diag,
        jd_alignment=jd_comparison,
    )
    full_payload = final_report.model_dump(mode="json")
    full_payload["evaluation_context"] = eval_context.model_dump(mode="json")

    final_record = ResumeScore(
        project_id=project.id,
        version_id=version.id,
        evaluation_target="final",
        overall_score=final_report.overall_score,
        categories_json=[c.model_dump(mode="json") for c in final_report.categories],
        reviewer_perspectives_json=final_report.reviewer_perspectives.model_dump(mode="json"),
        full_report_json=full_payload,
        is_stale=False,
    )
    db.add(final_record)
    _advance_stage(project, WorkflowStage.EVALUATED)
    await db.commit()
    await db.refresh(final_record)
    return to_final_evaluation_item(final_record)


async def _evaluate_optional_jd_alignment(
    *,
    linked_job: JobDescription | None,
    version_parsed: ParsedResume,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> JDAlignmentComparison | None:
    if linked_job is None or not linked_job.parsed_requirements_json:
        return None
    parsed_jd = ParsedJobDescription.model_validate(linked_job.parsed_requirements_json)
    final_jd_report = await match_resume_to_jd(
        verified_profile=version_parsed,
        proposals=[],
        parsed_jd=parsed_jd,
        ai_router=ai_router,
        db=db,
        project_id=project_id,
    )
    orig_jd_score = linked_job.alignment_score
    final_jd_score = final_jd_report.overall_alignment_score
    delta = (final_jd_score - orig_jd_score) if orig_jd_score is not None else None
    return JDAlignmentComparison(
        job_description_id=linked_job.id,
        job_title=linked_job.title,
        company=linked_job.company,
        original_alignment_score=orig_jd_score,
        final_alignment_score=final_jd_score,
        delta=delta,
        final_report=final_jd_report,
    )


def _advance_stage(project: ResumeProject, target: WorkflowStage) -> None:
    try:
        current_idx = _STAGE_ORDER.index(str(project.current_stage))
    except ValueError:
        current_idx = 0
    if current_idx < _STAGE_ORDER.index(target.value):
        project.current_stage = target
