"""Pydantic schemas for Phase 3 deterministic signals and AI resume analysis."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class BulletFlag(BaseModel):
    """Reference to a specific bullet or statement flagged by deterministic checks."""

    item_id: str
    quote: str
    detail: str


class DetectedGap(BaseModel):
    """Detected chronological gap between employment entries."""

    from_date: str
    to_date: str
    duration_months: int
    note: str


class DeterministicSignals(BaseModel):
    """Rule-based and spaCy NLP metrics computed locally prior to AI analysis."""

    word_count: int = 0
    section_completeness: dict[str, bool] = Field(default_factory=dict)
    total_bullets: int = 0
    bullets_per_role: dict[str, int] = Field(default_factory=dict)
    avg_bullet_word_length: float = 0.0
    quantified_bullet_count: int = 0
    quantified_bullet_ratio: float = 0.0
    weak_verb_matches: list[BulletFlag] = Field(default_factory=list)
    first_person_pronouns: list[BulletFlag] = Field(default_factory=list)
    passive_voice_bullets: list[BulletFlag] = Field(default_factory=list)
    repeated_starter_verbs: dict[str, int] = Field(default_factory=dict)
    near_duplicate_bullets: list[BulletFlag] = Field(default_factory=list)
    date_formats_detected: list[str] = Field(default_factory=list)
    date_format_consistent: bool = True
    detected_gaps: list[DetectedGap] = Field(default_factory=list)
    avg_sentence_complexity_words: float = 0.0
    nlp_entities: list[str] = Field(default_factory=list)
    nlp_mode: Literal["spacy_en_core_web_sm", "fallback"] = "fallback"


class CandidateProfile(BaseModel):
    """High-level candidate positioning inferred from resume content."""

    headline: str
    inferred_seniority: Literal["junior", "mid", "senior", "staff_plus", "executive"]
    primary_domain: str
    positioning_summary: str


class ExperienceSummary(BaseModel):
    """Career span, progression notes, and detected gaps."""

    total_years_estimate: float = Field(ge=0.0)
    career_progression_notes: str
    detected_gaps: list[DetectedGap] = Field(default_factory=list)


class TechnicalCompetencies(BaseModel):
    """Skill inventory cross-checked against work experience evidence."""

    core_skills: list[str] = Field(default_factory=list)
    supporting_tools: list[str] = Field(default_factory=list)
    skills_mentioned_in_experience_only: list[str] = Field(default_factory=list)
    skills_listed_without_experience_evidence: list[str] = Field(default_factory=list)


class AnalysisStrength(BaseModel):
    """Evidence-backed resume strength."""

    id: str
    section: str
    item_id: str = "general"
    quote: str
    title: str
    explanation: str


class AnalysisWeakness(BaseModel):
    """Evidence-backed resume weakness referencing an actual statement."""

    id: str
    section: str
    item_id: str = "general"
    quote: str
    issue_type: Literal[
        "responsibility_not_achievement",
        "weak_verb",
        "vague_metric",
        "repetition",
        "grammar",
        "ats_formatting",
        "date_inconsistency",
        "missing_context",
        "other",
    ]
    severity: Literal["high", "medium", "low"]
    problem: str
    recommendation: str


class MissingInformationItem(BaseModel):
    """Information omitted from resume that would strengthen claims if true."""

    id: str
    section: str
    item_id: str = "general"
    quote: str | None = None
    missing_detail: str
    why_it_matters: str


class ImprovementOpportunity(BaseModel):
    """Prioritized action item for resume improvement."""

    id: str
    priority: Literal["high", "medium", "low"]
    section: str
    summary: str


class ResumeAnalysisReport(BaseModel):
    """Canonical structured output schema for Phase 3 analysis."""

    candidate_profile: CandidateProfile
    experience_summary: ExperienceSummary
    technical_competencies: TechnicalCompetencies
    strengths: list[AnalysisStrength] = Field(default_factory=list)
    weaknesses: list[AnalysisWeakness] = Field(default_factory=list)
    missing_information: list[MissingInformationItem] = Field(default_factory=list)
    improvement_opportunities: list[ImprovementOpportunity] = Field(default_factory=list)


class ResumeAnalysisRunRequest(BaseModel):
    """Optional target role/seniority overrides supplied when running analysis."""

    target_role: str | None = Field(default=None, max_length=200)
    target_seniority: str | None = Field(default=None, max_length=50)


class ResumeAnalysisResponse(BaseModel):
    """API response schema for persisted Phase 3 analysis."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    document_id: str
    deterministic_signals: DeterministicSignals
    analysis: ResumeAnalysisReport
    model_used: str | None
    is_stale: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_record(cls, record: Any) -> "ResumeAnalysisResponse":
        """Build typed response from ResumeAnalysis ORM model."""
        return cls(
            id=record.id,
            project_id=record.project_id,
            document_id=record.document_id,
            deterministic_signals=DeterministicSignals.model_validate(
                record.deterministic_signals_json or {}
            ),
            analysis=ResumeAnalysisReport.model_validate(record.analysis_json or {}),
            model_used=record.model_used,
            is_stale=record.is_stale,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
