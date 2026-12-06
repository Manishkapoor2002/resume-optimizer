"""Canonical ParsedResume and ResumeDocument Pydantic schemas (Phase 2)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ContactInfo(BaseModel):
    """Candidate contact information extracted from resume."""

    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None
    other_links: list[str] = Field(default_factory=list)


class ExperienceItem(BaseModel):
    """Single work experience entry."""

    id: str = Field(min_length=1)
    company: str | None = None
    job_title: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    location: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class SkillCategory(BaseModel):
    """Grouped skill list under a category heading."""

    name: str = Field(min_length=1)
    items: list[str] = Field(default_factory=list)


class SkillsSection(BaseModel):
    """Structured skills grouped by category plus uncategorized skills."""

    categories: list[SkillCategory] = Field(default_factory=list)
    uncategorized: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    """Single project entry."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    role: str | None = None
    date_range: str | None = None
    description: str | None = None
    highlights: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    url: str | None = None


class EducationItem(BaseModel):
    """Single education record."""

    id: str = Field(min_length=1)
    institution: str = Field(min_length=1)
    degree: str | None = None
    field_of_study: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    gpa: str | None = None
    highlights: list[str] = Field(default_factory=list)


class CertificationItem(BaseModel):
    """Single certification entry."""

    name: str = Field(min_length=1)
    issuer: str | None = None
    date: str | None = None
    credential_id: str | None = None


class PublicationItem(BaseModel):
    """Single publication entry."""

    title: str = Field(min_length=1)
    venue: str | None = None
    date: str | None = None
    url: str | None = None


class AdditionalSection(BaseModel):
    """Any additional custom resume section (e.g., Awards, Volunteering)."""

    title: str = Field(min_length=1)
    items: list[str] = Field(default_factory=list)


class ParsedResume(BaseModel):
    """Canonical structured resume schema shared across Phases 2-8."""

    contact: ContactInfo = Field(default_factory=ContactInfo)
    professional_summary: str | None = None
    experience: list[ExperienceItem] = Field(default_factory=list)
    skills: SkillsSection = Field(default_factory=SkillsSection)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    publications: list[PublicationItem] = Field(default_factory=list)
    additional_sections: list[AdditionalSection] = Field(default_factory=list)


class ProcessingMetadata(BaseModel):
    """Extraction diagnostics and OCR metadata."""

    page_count: int = 1
    ocr_pages: list[int] = Field(default_factory=list)
    page_sources: dict[str, str] = Field(default_factory=dict)
    extraction_method: str = "unknown"
    warnings: list[str] = Field(default_factory=list)
    char_count: int = 0


class ResumeDocumentResponse(BaseModel):
    """API response schema for an uploaded and parsed resume document."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    extraction_method: str | None
    extracted_text: str | None
    parsed_json: dict[str, Any] | None
    enriched_profile_json: dict[str, Any] | None
    extraction_status: str
    processing_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class ResumeParseRequest(BaseModel):
    """Options for structuring extracted resume text."""

    use_ai: bool = True


class ResumeParsedUpdateRequest(BaseModel):
    """User-corrected ParsedResume payload."""

    parsed_json: ParsedResume
