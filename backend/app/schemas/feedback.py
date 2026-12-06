"""Canonical Pydantic schemas for Phase 5 interactive questioning and proposals."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.document import ParsedResume

QuestionStatus = Literal["pending", "answered", "skipped"]
ProposalStatus = Literal["pending", "approved", "rejected", "modified"]


class FeedbackQuestion(BaseModel):
    """Targeted question anchored to a specific resume statement."""

    id: str = Field(min_length=1)
    batch_number: int = Field(default=1, ge=1)
    section: str = Field(min_length=1)
    target_item_id: str = Field(default="general", min_length=1)
    quoted_statement: str
    question: str = Field(min_length=1)
    why_it_matters: str
    answer: str | None = None
    status: QuestionStatus = "pending"


class QuestionBatchAIOutput(BaseModel):
    """Structured batch of 1-5 questions returned by OpenRouter."""

    questions: list[FeedbackQuestion] = Field(min_length=1, max_length=5)


class ImprovementProposal(BaseModel):
    """Actionable resume edit proposal subject to user approval."""

    id: str = Field(min_length=1)
    section: str = Field(min_length=1)
    target_item_id: str = Field(default="general", min_length=1)
    original_content: str
    problem: str
    recommended_content: str = Field(min_length=1)
    user_modified_content: str | None = None
    required_information: list[str] = Field(default_factory=list)
    grounded_in_question_ids: list[str] = Field(default_factory=list)
    priority: Literal["high", "medium", "low"] = "medium"
    status: ProposalStatus = "pending"

    @model_validator(mode="after")
    def _validate_modified_content(self) -> "ImprovementProposal":
        if self.status == "modified" and not (
            self.user_modified_content and self.user_modified_content.strip()
        ):
            raise ValueError(
                "user_modified_content is required when proposal status is 'modified'."
            )
        return self


class ProposalsAndEnrichmentAIOutput(BaseModel):
    """Structured AI response containing enriched profile and improvement proposals."""

    enriched_profile: ParsedResume
    proposals: list[ImprovementProposal] = Field(default_factory=list)


class QuestionAnswerItem(BaseModel):
    """User answer or skip decision for a single question."""

    id: str = Field(min_length=1)
    answer: str | None = None
    status: QuestionStatus


class SubmitAnswersRequest(BaseModel):
    """Batch of user answers/skips for existing feedback questions."""

    answers: list[QuestionAnswerItem] = Field(min_length=1)


class ProposalDecisionItem(BaseModel):
    """User approval decision on a single improvement proposal."""

    id: str = Field(min_length=1)
    status: ProposalStatus
    user_modified_content: str | None = None

    @model_validator(mode="after")
    def _validate_modified(self) -> "ProposalDecisionItem":
        if self.status == "modified" and not (
            self.user_modified_content and self.user_modified_content.strip()
        ):
            raise ValueError("user_modified_content cannot be empty when status is 'modified'.")
        return self


class UpdateProposalsRequest(BaseModel):
    """Batch of user proposal approval/modify/reject decisions."""

    decisions: list[ProposalDecisionItem] = Field(min_length=1)


class GenerateQuestionsRequest(BaseModel):
    """Request options for generating initial or follow-up questions."""

    follow_up: bool = False


class ResumeFeedbackResponse(BaseModel):
    """API response schema for persisted Phase 5 feedback state."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    questions: list[FeedbackQuestion]
    proposals: list[ImprovementProposal]
    current_batch: int
    status: str
    enriched_profile: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(
        cls,
        record: Any,
        *,
        enriched_profile: dict[str, Any] | None = None,
    ) -> "ResumeFeedbackResponse":
        """Build typed response from ResumeFeedback ORM model."""
        return cls(
            id=record.id,
            project_id=record.project_id,
            questions=[FeedbackQuestion.model_validate(q) for q in (record.questions_json or [])],
            proposals=[
                ImprovementProposal.model_validate(p) for p in (record.proposals_json or [])
            ],
            current_batch=record.current_batch,
            status=record.status,
            enriched_profile=enriched_profile,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
