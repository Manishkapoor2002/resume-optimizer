"""Export all SQLAlchemy ORM models so Alembic metadata includes every table."""

from app.db.models.analysis import ResumeAnalysis
from app.db.models.base import Base, WorkflowStage
from app.db.models.document import ResumeDocument
from app.db.models.feedback import ResumeFeedback
from app.db.models.generated import GeneratedDocument
from app.db.models.job import JobDescription
from app.db.models.project import ResumeProject
from app.db.models.score import ResumeScore
from app.db.models.usage import AIUsageLog
from app.db.models.user import PasswordResetToken, User, UserSession
from app.db.models.version import ResumeVersion

__all__ = [
    "AIUsageLog",
    "Base",
    "GeneratedDocument",
    "JobDescription",
    "PasswordResetToken",
    "ResumeAnalysis",
    "ResumeDocument",
    "ResumeFeedback",
    "ResumeProject",
    "ResumeScore",
    "ResumeVersion",
    "User",
    "UserSession",
    "WorkflowStage",
]
