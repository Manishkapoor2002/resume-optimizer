"""Pydantic schemas for Phase 8 resume design templates, PDF generation, and QA."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TemplateId = Literal[
    "classic_professional",
    "modern_technical",
    "executive_professional",
    "software_engineer",
    "tech_lead",
    "product_manager",
    "data_analyst",
    "fresher_entry",
    "experienced_pro",
]
SectionKey = Literal[
    "summary",
    "experience",
    "projects",
    "education",
    "skills",
    "certifications",
    "achievements",
    "publications",
]
DEFAULT_SECTION_ORDER: tuple[SectionKey, ...] = (
    "summary",
    "experience",
    "projects",
    "education",
    "skills",
    "certifications",
    "achievements",
    "publications",
)
PageSize = Literal["letter", "a4"]
QAStatus = Literal["passed", "warn", "failed"]


class TemplateInfo(BaseModel):
    """Metadata describing a resume PDF design template."""

    id: TemplateId
    name: str
    description: str
    ats_safe_default: bool = True
    recommended_for: str


class TemplateListResponse(BaseModel):
    """Response containing all built-in PDF resume templates."""

    templates: list[TemplateInfo]


class ExportPreviewRequest(BaseModel):
    """Request to render an HTML preview for a rewritten resume version."""

    version_id: str = Field(..., min_length=1, max_length=36)
    template_id: TemplateId = "classic_professional"
    page_size: PageSize = "letter"
    ats_mode: bool = True
    section_order: list[SectionKey] | None = Field(default=None, max_length=12)


class ExportPreviewResponse(BaseModel):
    """HTML preview payload suitable for sandboxed iframe rendering."""

    html_content: str
    plain_text_preview: str = ""
    template_id: TemplateId
    page_size: PageSize
    ats_mode: bool


class GenerateExportRequest(BaseModel):
    """Request to render and persist an approved resume version as a PDF."""

    version_id: str = Field(..., min_length=1, max_length=36)
    template_id: TemplateId = "classic_professional"
    page_size: PageSize = "letter"
    ats_mode: bool = True
    section_order: list[SectionKey] | None = Field(default=None, max_length=12)


class PDFQualityReport(BaseModel):
    """Automated PyMuPDF quality assurance inspection results for a generated PDF."""

    page_count: int
    page_size_expected: PageSize
    page_dimensions_ok: bool
    selectable_text: bool
    word_recall_ratio: float = Field(..., ge=0.0, le=1.0)
    missing_headings: list[str] = Field(default_factory=list)
    embedded_fonts: list[str] = Field(default_factory=list)
    fonts_embedded_ok: bool
    clipped_blocks_count: int = Field(default=0, ge=0)
    overlapping_blocks_count: int = Field(default=0, ge=0)
    sparse_last_page: bool = False
    last_page_fill_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class GeneratedDocumentResponse(BaseModel):
    """Serialized GeneratedDocument record returned by export endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version_id: str
    template_id: str
    page_size: str
    ats_mode: bool
    qa_status: str
    qa_report: PDFQualityReport | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(cls, record: Any) -> "GeneratedDocumentResponse":
        qa = (
            PDFQualityReport.model_validate(record.qa_report_json)
            if record.qa_report_json
            else None
        )
        return cls(
            id=record.id,
            project_id=record.project_id,
            version_id=record.version_id,
            template_id=record.template_id,
            page_size=record.page_size,
            ats_mode=record.ats_mode,
            qa_status=record.qa_status,
            qa_report=qa,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class GeneratedDocumentListResponse(BaseModel):
    """Collection of persisted PDF exports for a project."""

    exports: list[GeneratedDocumentResponse]
    total: int
