"""Canonical Pydantic schemas for Phase 4 and Phase 9 resume scoring."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CanonicalCategoryKey = Literal[
    "ats_compatibility",
    "professional_summary",
    "work_experience",
    "technical_skills",
    "achievements_impact",
    "formatting_readability",
    "grammar_language",
    "career_progression",
    "overall_competitiveness",
]


@dataclass(frozen=True)
class CategorySpec:
    """Immutable definition of a canonical scoring rubric category."""

    key: CanonicalCategoryKey
    name: str
    max_score: int
    deterministic_max: int

    @property
    def ai_max(self) -> int:
        return self.max_score - self.deterministic_max


CANONICAL_CATEGORIES: tuple[CategorySpec, ...] = (
    CategorySpec("ats_compatibility", "ATS Compatibility", 15, 7),
    CategorySpec("professional_summary", "Professional Summary", 10, 0),
    CategorySpec("work_experience", "Work Experience", 20, 0),
    CategorySpec("technical_skills", "Technical Skills", 10, 0),
    CategorySpec("achievements_impact", "Achievements and Impact", 15, 0),
    CategorySpec("formatting_readability", "Formatting and Readability", 10, 5),
    CategorySpec("grammar_language", "Grammar and Language", 5, 2),
    CategorySpec("career_progression", "Career Progression", 10, 0),
    CategorySpec("overall_competitiveness", "Overall Competitiveness", 5, 0),
)

CATEGORY_SPEC_BY_KEY: dict[str, CategorySpec] = {spec.key: spec for spec in CANONICAL_CATEGORIES}


class CategoryScore(BaseModel):
    """Score and evidence for a single canonical rubric category."""

    key: CanonicalCategoryKey
    name: str
    score: int = Field(ge=0)
    max_score: int = Field(gt=0)
    deterministic_score: int = Field(ge=0)
    ai_score: int = Field(ge=0)
    reason: str
    evidence: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_bounds(self) -> "CategoryScore":
        spec = CATEGORY_SPEC_BY_KEY[self.key]
        self.name = spec.name
        self.max_score = spec.max_score
        self.deterministic_score = max(0, min(self.deterministic_score, spec.deterministic_max))
        self.ai_score = max(0, min(self.ai_score, spec.ai_max))
        self.score = max(0, min(self.deterministic_score + self.ai_score, spec.max_score))
        return self


class ReviewerPerspective(BaseModel):
    """Structured critique from one reviewer persona."""

    summary: str
    top_findings: list[str] = Field(default_factory=list)


class ReviewerPerspectives(BaseModel):
    """Three required reviewer perspectives."""

    ats_specialist: ReviewerPerspective
    technical_recruiter: ReviewerPerspective
    hiring_manager: ReviewerPerspective


class PriorityImprovement(BaseModel):
    """Prioritized actionable recommendation tied to a scoring category."""

    priority: Literal["high", "medium", "low"]
    category_key: CanonicalCategoryKey
    action: str


class ResumeScoreReport(BaseModel):
    """Canonical 100-point scoring output shared by Phases 4 and 9."""

    overall_score: int = Field(ge=0, le=100)
    max_possible_score: int = 100
    categories: list[CategoryScore]
    reviewer_perspectives: ReviewerPerspectives
    strengths: list[str] = Field(default_factory=list)
    critical_weaknesses: list[str] = Field(default_factory=list)
    recruiter_concerns: list[str] = Field(default_factory=list)
    priority_improvements: list[PriorityImprovement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_canonical_sum(self) -> "ResumeScoreReport":
        by_key = {cat.key: cat for cat in self.categories}
        expected_keys = [spec.key for spec in CANONICAL_CATEGORIES]
        if set(by_key.keys()) != set(expected_keys) or len(self.categories) != len(expected_keys):
            raise ValueError("Score report must include all 9 canonical categories exactly once.")
        self.categories = [by_key[key] for key in expected_keys]
        self.overall_score = sum(cat.score for cat in self.categories)
        self.max_possible_score = 100
        return self


class AICategoryAssessment(BaseModel):
    """Raw category assessment produced by OpenRouter before server-side assembly."""

    key: CanonicalCategoryKey
    ai_score: int = Field(ge=0)
    reason: str
    evidence: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class AIScoreRawOutput(BaseModel):
    """Validated AI output structure returned by OpenRouter scoring prompt."""

    categories: list[AICategoryAssessment]
    reviewer_perspectives: ReviewerPerspectives
    strengths: list[str] = Field(default_factory=list)
    critical_weaknesses: list[str] = Field(default_factory=list)
    recruiter_concerns: list[str] = Field(default_factory=list)
    priority_improvements: list[PriorityImprovement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_all_categories_present(self) -> "AIScoreRawOutput":
        keys = [cat.key for cat in self.categories]
        expected = {spec.key for spec in CANONICAL_CATEGORIES}
        if set(keys) != expected or len(keys) != len(expected):
            raise ValueError("AI output must assess all 9 canonical categories exactly once.")
        return self


class ResumeScoreResponse(BaseModel):
    """API response schema for persisted ResumeScore records."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version_id: str | None
    evaluation_target: str
    overall_score: int
    report: ResumeScoreReport
    is_stale: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(cls, record: Any) -> "ResumeScoreResponse":
        """Build typed response from ResumeScore ORM row."""
        return cls(
            id=record.id,
            project_id=record.project_id,
            version_id=record.version_id,
            evaluation_target=record.evaluation_target,
            overall_score=record.overall_score,
            report=ResumeScoreReport.model_validate(record.full_report_json),
            is_stale=record.is_stale,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
