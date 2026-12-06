"""Pydantic schemas for Phase 9 final PDF evaluation and before/after comparisons."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.job import JobAlignmentReport
from app.schemas.score import CanonicalCategoryKey, ResumeScoreReport

EVALUATION_DISCLAIMER = (
    "A higher rubric score reflects clearer writing, verified evidence, "
    "and ATS readability -- it does not guarantee interviews."
)


class FinalEvaluationRequest(BaseModel):
    """Request to evaluate a generated PDF export against canonical rubric and baseline."""

    export_id: str = Field(..., min_length=1, max_length=36)


class CategoryComparisonItem(BaseModel):
    """Before/after score delta for a single canonical category."""

    key: CanonicalCategoryKey
    name: str
    max_score: int
    original_score: int | None = None
    final_score: int
    delta: int | None = None
    original_reason: str | None = None
    final_reason: str
    final_evidence: list[str] = Field(default_factory=list)
    final_recommendations: list[str] = Field(default_factory=list)


class JDAlignmentComparison(BaseModel):
    """Optional before/after job description alignment delta."""

    job_description_id: str
    job_title: str
    company: str | None = None
    original_alignment_score: int | None = None
    final_alignment_score: int
    delta: int | None = None
    final_report: JobAlignmentReport


class PDFLayoutDiagnostics(BaseModel):
    """PDF formatting and extraction diagnostics kept separate from content quality."""

    export_id: str
    template_id: str
    page_size: str
    qa_status: str
    page_count: int
    extraction_method: str
    extracted_char_count: int
    word_recall_ratio: float | None = None
    fonts_embedded_ok: bool | None = None
    clipped_blocks_count: int = 0
    overlapping_blocks_count: int = 0
    sparse_last_page: bool = False
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class FinalEvaluationContext(BaseModel):
    """Persisted metadata embedded inside ResumeScore.full_report_json['evaluation_context']."""

    export_id: str
    original_score_id: str | None = None
    original_overall_score: int | None = None
    version_number: int | None = None
    category_comparisons: list[CategoryComparisonItem] = Field(default_factory=list)
    pdf_layout_diagnostics: PDFLayoutDiagnostics
    jd_alignment: JDAlignmentComparison | None = None


class FinalEvaluationItem(BaseModel):
    """Complete serialized Phase 9 final evaluation cycle result."""

    id: str
    project_id: str
    version_id: str | None
    version_number: int | None = None
    overall_score: int
    original_overall_score: int | None = None
    overall_delta: int | None = None
    category_comparisons: list[CategoryComparisonItem]
    final_report: ResumeScoreReport
    pdf_layout_diagnostics: PDFLayoutDiagnostics
    jd_alignment: JDAlignmentComparison | None = None
    disclaimer: str = EVALUATION_DISCLAIMER
    created_at: datetime


class FinalEvaluationListResponse(BaseModel):
    """Collection of all Phase 9 evaluation cycles for a project."""

    evaluations: list[FinalEvaluationItem]
    total: int
