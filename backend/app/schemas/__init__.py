"""Pydantic schemas for API requests and responses."""

from app.schemas.analysis import (
    DeterministicSignals,
    ResumeAnalysisReport,
    ResumeAnalysisResponse,
    ResumeAnalysisRunRequest,
)
from app.schemas.common import ErrorDetail, ErrorResponse
from app.schemas.document import (
    ParsedResume,
    ProcessingMetadata,
    ResumeDocumentResponse,
    ResumeParsedUpdateRequest,
    ResumeParseRequest,
)
from app.schemas.evaluation import (
    CategoryComparisonItem,
    FinalEvaluationItem,
    FinalEvaluationListResponse,
    FinalEvaluationRequest,
    JDAlignmentComparison,
    PDFLayoutDiagnostics,
)
from app.schemas.export import (
    ExportPreviewRequest,
    ExportPreviewResponse,
    GeneratedDocumentListResponse,
    GeneratedDocumentResponse,
    GenerateExportRequest,
    PageSize,
    PDFQualityReport,
    QAStatus,
    TemplateId,
    TemplateInfo,
    TemplateListResponse,
)
from app.schemas.feedback import (
    FeedbackQuestion,
    GenerateQuestionsRequest,
    ImprovementProposal,
    ResumeFeedbackResponse,
    SubmitAnswersRequest,
    UpdateProposalsRequest,
)
from app.schemas.health import HealthResponse, OpenRouterStatus, SystemCapabilities
from app.schemas.job import (
    ConfirmUnmentionedSkillsRequest,
    JobAlignmentReport,
    JobDescriptionListResponse,
    JobDescriptionResponse,
    JobPasteRequest,
    ParsedJobDescription,
)
from app.schemas.project import (
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)
from app.schemas.score import (
    CategoryScore,
    ResumeScoreReport,
    ResumeScoreResponse,
)
from app.schemas.settings import (
    ModelRegistryResponse,
    OpenRouterTestRequest,
    OpenRouterTestResponse,
    TaskModelInfo,
)
from app.schemas.usage import AIUsageLogResponse
from app.schemas.version import (
    ChangeSummaryItem,
    GenerateRewriteRequest,
    RegenerateSectionRequest,
    ResumeVersionListResponse,
    ResumeVersionResponse,
    UpdateVersionContentRequest,
)

__all__ = [
    "AIUsageLogResponse",
    "CategoryComparisonItem",
    "CategoryScore",
    "ChangeSummaryItem",
    "ConfirmUnmentionedSkillsRequest",
    "DeterministicSignals",
    "ErrorDetail",
    "ErrorResponse",
    "ExportPreviewRequest",
    "ExportPreviewResponse",
    "FeedbackQuestion",
    "FinalEvaluationItem",
    "FinalEvaluationListResponse",
    "FinalEvaluationRequest",
    "GenerateExportRequest",
    "GenerateQuestionsRequest",
    "GenerateRewriteRequest",
    "GeneratedDocumentListResponse",
    "GeneratedDocumentResponse",
    "HealthResponse",
    "ImprovementProposal",
    "JDAlignmentComparison",
    "JobAlignmentReport",
    "JobDescriptionListResponse",
    "JobDescriptionResponse",
    "JobPasteRequest",
    "ModelRegistryResponse",
    "OpenRouterStatus",
    "OpenRouterTestRequest",
    "OpenRouterTestResponse",
    "PDFLayoutDiagnostics",
    "PDFQualityReport",
    "PageSize",
    "ParsedJobDescription",
    "ParsedResume",
    "ProcessingMetadata",
    "ProjectCreate",
    "ProjectListResponse",
    "ProjectResponse",
    "ProjectUpdate",
    "QAStatus",
    "RegenerateSectionRequest",
    "ResumeAnalysisReport",
    "ResumeAnalysisResponse",
    "ResumeAnalysisRunRequest",
    "ResumeDocumentResponse",
    "ResumeFeedbackResponse",
    "ResumeParseRequest",
    "ResumeParsedUpdateRequest",
    "ResumeScoreReport",
    "ResumeScoreResponse",
    "ResumeVersionListResponse",
    "ResumeVersionResponse",
    "SubmitAnswersRequest",
    "SystemCapabilities",
    "TaskModelInfo",
    "TemplateId",
    "TemplateInfo",
    "TemplateListResponse",
    "UpdateProposalsRequest",
    "UpdateVersionContentRequest",
]
