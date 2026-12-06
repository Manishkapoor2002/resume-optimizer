"""Canonical Pydantic schemas for Phase 6 job description matching and alignment."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AlignmentCategoryKey = Literal[
    "required_skills",
    "experience_fit",
    "preferred_terminology",
    "education_certifications",
]
RequirementImportance = Literal["required", "preferred"]
RequirementMatchStatus = Literal[
    "strong_match",
    "partial_match",
    "not_demonstrated",
    "explicitly_missing",
]
SkillConfirmationDecision = Literal["confirmed", "leave_as_gap"]


@dataclass(frozen=True)
class AlignmentCategorySpec:
    """Definition of a Job Alignment Score category."""

    key: AlignmentCategoryKey
    name: str
    max_score: int


JD_ALIGNMENT_CATEGORIES: tuple[AlignmentCategorySpec, ...] = (
    AlignmentCategorySpec("required_skills", "Required Skills & Technologies", 40),
    AlignmentCategorySpec("experience_fit", "Experience & Responsibilities Fit", 30),
    AlignmentCategorySpec("preferred_terminology", "Preferred Skills & Domain Terminology", 20),
    AlignmentCategorySpec("education_certifications", "Education & Certifications", 10),
)

ALIGNMENT_SPEC_BY_KEY: dict[str, AlignmentCategorySpec] = {
    spec.key: spec for spec in JD_ALIGNMENT_CATEGORIES
}


class ParsedJobDescription(BaseModel):
    """Structured requirements extracted from a pasted or uploaded job description."""

    job_title: str = Field(min_length=1)
    company: str | None = None
    seniority_level: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    industry_terminology: list[str] = Field(default_factory=list)
    education_certifications: list[str] = Field(default_factory=list)


class AlignmentCategoryScore(BaseModel):
    """Score and explanation for one Job Alignment category."""

    key: AlignmentCategoryKey
    name: str
    score: int = Field(ge=0)
    max_score: int = Field(gt=0)
    explanation: str

    @model_validator(mode="after")
    def _clamp_bounds(self) -> "AlignmentCategoryScore":
        spec = ALIGNMENT_SPEC_BY_KEY[self.key]
        self.name = spec.name
        self.max_score = spec.max_score
        self.score = max(0, min(self.score, spec.max_score))
        return self


class RequirementMatch(BaseModel):
    """Evidence-based classification of a single JD requirement."""

    id: str = Field(min_length=1)
    requirement: str = Field(min_length=1)
    category: AlignmentCategoryKey
    importance: RequirementImportance = "required"
    status: RequirementMatchStatus
    evidence: list[str] = Field(default_factory=list)
    recommendation: str | None = None


class UnmentionedSkillConfirmation(BaseModel):
    """Candidate confirmation or gap acknowledgment for a not_demonstrated requirement."""

    requirement_id: str = Field(min_length=1)
    requirement: str = Field(min_length=1)
    decision: SkillConfirmationDecision
    user_context: str | None = None

    @model_validator(mode="after")
    def _validate_confirmed_context(self) -> "UnmentionedSkillConfirmation":
        if self.decision == "confirmed" and not (self.user_context and self.user_context.strip()):
            raise ValueError("user_context is required when confirming an unmentioned skill.")
        return self


class JobAlignmentReport(BaseModel):
    """Canonical Job Alignment Score & matching report."""

    overall_alignment_score: int = 0
    categories: list[AlignmentCategoryScore]
    requirement_matches: list[RequirementMatch] = Field(default_factory=list)
    keyword_placement_suggestions: list[str] = Field(default_factory=list)
    experience_prioritization: list[str] = Field(default_factory=list)
    genuine_gaps: list[str] = Field(default_factory=list)
    skill_confirmations: list[UnmentionedSkillConfirmation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_alignment_sum(self) -> "JobAlignmentReport":
        by_key = {cat.key: cat for cat in self.categories}
        expected_keys = [spec.key for spec in JD_ALIGNMENT_CATEGORIES]
        if set(by_key.keys()) != set(expected_keys) or len(self.categories) != len(expected_keys):
            raise ValueError(
                "Job alignment report must include all 4 canonical categories exactly once."
            )
        self.categories = [by_key[key] for key in expected_keys]
        self.overall_alignment_score = sum(cat.score for cat in self.categories)
        return self


class JobPasteRequest(BaseModel):
    """Payload for adding a pasted target job description."""

    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    raw_text: str = Field(min_length=20)


class ConfirmUnmentionedSkillsRequest(BaseModel):
    """User confirmations or leave-as-gap choices for not_demonstrated JD requirements."""

    confirmations: list[UnmentionedSkillConfirmation] = Field(default_factory=list)


class JobDescriptionResponse(BaseModel):
    """API response schema for a target job description and its matching analysis."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    title: str
    company: str | None
    raw_text: str
    source_type: str
    parsed_requirements: ParsedJobDescription | None = None
    alignment_report: JobAlignmentReport | None = None
    alignment_score: int | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(cls, record: Any) -> "JobDescriptionResponse":
        """Build typed response from JobDescription ORM row."""
        parsed_req = (
            ParsedJobDescription.model_validate(record.parsed_requirements_json)
            if record.parsed_requirements_json
            else None
        )
        alignment_rep = (
            JobAlignmentReport.model_validate(record.match_results_json)
            if record.match_results_json
            else None
        )
        return cls(
            id=record.id,
            project_id=record.project_id,
            title=record.title,
            company=record.company,
            raw_text=record.raw_text,
            source_type=record.source_type,
            parsed_requirements=parsed_req,
            alignment_report=alignment_rep,
            alignment_score=record.alignment_score,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class JobDescriptionListResponse(BaseModel):
    """List wrapper for project job descriptions."""

    jobs: list[JobDescriptionResponse]
    total: int
