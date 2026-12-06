"""Deterministic pre-parser and AI-assisted structured resume normalization."""

import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.document import (
    AdditionalSection,
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    ProjectItem,
    SkillCategory,
    SkillsSection,
)
from app.services.ai.model_config import AITask
from app.services.ai.prompts.extraction import (
    EXTRACTION_SYSTEM_PROMPT,
    build_extraction_user_prompt,
)
from app.services.ai.router import AIRouter

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_URL_RE = re.compile(r"https?://[^\s|,;)>]+|(?:linkedin\.com|github\.com)/[^\s|,;)>]+", re.I)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•●▪◦]|\d+[.)])\s+")
_HEADING_MARKDOWN_RE = re.compile(r"^\s*#{1,3}\s+")

_SECTION_ALIASES: dict[str, str] = {
    "summary": "summary",
    "professional summary": "summary",
    "profile": "summary",
    "objective": "summary",
    "about": "summary",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "skills": "skills",
    "technical skills": "skills",
    "core competencies": "skills",
    "technologies": "skills",
    "projects": "projects",
    "key projects": "projects",
    "personal projects": "projects",
    "education": "education",
    "academic background": "education",
    "certifications": "certifications",
    "licenses & certifications": "certifications",
    "certificates": "certifications",
    "achievements": "achievements",
    "awards": "achievements",
    "honors & awards": "achievements",
    "publications": "publications",
}


def deterministic_parse_resume(extracted_text: str) -> ParsedResume:
    """Heuristically extract contact info and basic sections without AI."""
    lines = [line.rstrip() for line in extracted_text.splitlines()]
    contact = _extract_contact(lines, extracted_text)

    sections: dict[str, list[str]] = {}
    extra_sections: dict[str, list[str]] = {}
    current_key: str | None = None
    current_extra_title: str | None = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        heading_candidate = _HEADING_MARKDOWN_RE.sub("", stripped).rstrip(":").strip().lower()
        if heading_candidate in _SECTION_ALIASES and len(stripped) <= 60:
            current_key = _SECTION_ALIASES[heading_candidate]
            current_extra_title = None
            sections.setdefault(current_key, [])
            continue
        if _HEADING_MARKDOWN_RE.match(stripped) and current_key is not None and len(stripped) <= 60:
            title = _HEADING_MARKDOWN_RE.sub("", stripped).strip()
            current_key = "__extra__"
            current_extra_title = title
            extra_sections.setdefault(title, [])
            continue

        if current_key == "__extra__" and current_extra_title:
            extra_sections[current_extra_title].append(stripped)
        elif current_key:
            sections[current_key].append(stripped)

    summary = " ".join(sections.get("summary", [])).strip() or None
    skills = _parse_skills_lines(sections.get("skills", []))
    experience = _parse_experience_lines(sections.get("experience", []))
    projects = _parse_project_lines(sections.get("projects", []))
    education = _parse_education_lines(sections.get("education", []))
    certifications = [
        CertificationItem(name=_strip_bullet(line))
        for line in sections.get("certifications", [])
        if _strip_bullet(line)
    ]
    achievements = [
        _strip_bullet(line) for line in sections.get("achievements", []) if _strip_bullet(line)
    ]
    additional = [
        AdditionalSection(title=title, items=[_strip_bullet(i) for i in items if _strip_bullet(i)])
        for title, items in extra_sections.items()
        if items
    ]

    return ParsedResume(
        contact=contact,
        professional_summary=summary,
        experience=experience,
        skills=skills,
        projects=projects,
        education=education,
        certifications=certifications,
        achievements=achievements,
        additional_sections=additional,
    )


def _extract_contact(lines: list[str], full_text: str) -> ContactInfo:
    email_match = _EMAIL_RE.search(full_text)
    phone_match = _PHONE_RE.search(full_text)
    urls = _URL_RE.findall(full_text)

    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None
    other_links: list[str] = []

    for url in urls:
        lower = url.lower()
        if "linkedin.com" in lower and linkedin is None:
            linkedin = url
        elif "github.com" in lower and github is None:
            github = url
        elif portfolio is None:
            portfolio = url
        else:
            other_links.append(url)

    full_name: str | None = None
    for line in lines[:5]:
        cleaned = _HEADING_MARKDOWN_RE.sub("", line).strip()
        if not cleaned:
            continue
        if (
            "@" not in cleaned
            and not _PHONE_RE.search(cleaned)
            and "http" not in cleaned.lower()
            and cleaned.lower().rstrip(":") not in _SECTION_ALIASES
            and len(cleaned.split()) <= 5
        ):
            full_name = cleaned
            break

    return ContactInfo(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        linkedin=linkedin,
        github=github,
        portfolio=portfolio,
        other_links=other_links,
    )


def _strip_bullet(line: str) -> str:
    return _BULLET_PREFIX_RE.sub("", line).strip()


def _parse_skills_lines(lines: list[str]) -> SkillsSection:
    categories: list[SkillCategory] = []
    uncategorized: list[str] = []

    for line in lines:
        cleaned = _strip_bullet(line)
        if ":" in cleaned:
            cat_name, rest = cleaned.split(":", 1)
            items = [item.strip() for item in re.split(r"[,;|]", rest) if item.strip()]
            if cat_name.strip() and items:
                categories.append(SkillCategory(name=cat_name.strip(), items=items))
                continue
        for item in re.split(r"[,;|]", cleaned):
            token = item.strip()
            if token:
                uncategorized.append(token)

    return SkillsSection(categories=categories, uncategorized=uncategorized)


def _parse_experience_lines(lines: list[str]) -> list[ExperienceItem]:
    if not lines:
        return []
    entries: list[ExperienceItem] = []
    current: ExperienceItem | None = None

    for line in lines:
        is_bullet = bool(_BULLET_PREFIX_RE.match(line))
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        if not is_bullet and (
            current is None or ("|" in cleaned or "—" in cleaned or " - " in cleaned)
        ):
            parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", cleaned) if p.strip()]
            title = parts[0] if parts else cleaned
            company = parts[1] if len(parts) > 1 else None
            current = ExperienceItem(
                id=f"exp_{len(entries) + 1}",
                job_title=title,
                company=company,
                responsibilities=[],
            )
            entries.append(current)
        else:
            if current is None:
                current = ExperienceItem(id="exp_1", responsibilities=[])
                entries.append(current)
            current.responsibilities.append(cleaned)

    return entries


def _parse_project_lines(lines: list[str]) -> list[ProjectItem]:
    if not lines:
        return []
    projects: list[ProjectItem] = []
    current: ProjectItem | None = None
    for line in lines:
        is_bullet = bool(_BULLET_PREFIX_RE.match(line))
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        if not is_bullet:
            current = ProjectItem(id=f"proj_{len(projects) + 1}", name=cleaned)
            projects.append(current)
        elif current is not None:
            current.highlights.append(cleaned)
        else:
            current = ProjectItem(id="proj_1", name="Project", highlights=[cleaned])
            projects.append(current)
    return projects


def _parse_education_lines(lines: list[str]) -> list[EducationItem]:
    items: list[EducationItem] = []
    for line in lines:
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        if not _BULLET_PREFIX_RE.match(line):
            parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", cleaned) if p.strip()]
            items.append(
                EducationItem(
                    id=f"edu_{len(items) + 1}",
                    institution=parts[0],
                    degree=parts[1] if len(parts) > 1 else None,
                )
            )
        elif items:
            items[-1].highlights.append(cleaned)
    return items


def _ensure_normalized_ids(parsed: ParsedResume) -> ParsedResume:
    """Ensure every experience, project, and education item has deterministic non-empty IDs."""
    for idx, exp in enumerate(parsed.experience, start=1):
        if not exp.id:
            exp.id = f"exp_{idx}"
    for idx, proj in enumerate(parsed.projects, start=1):
        if not proj.id:
            proj.id = f"proj_{idx}"
    for idx, edu in enumerate(parsed.education, start=1):
        if not edu.id:
            edu.id = f"edu_{idx}"
    return parsed


async def normalize_resume_with_ai(
    *,
    extracted_text: str,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> ParsedResume:
    """Normalize extracted resume text into ParsedResume via OpenRouter."""
    parsed, _ = await ai_router.generate_structured(
        task=AITask.EXTRACTION,
        system_prompt=EXTRACTION_SYSTEM_PROMPT,
        user_prompt=build_extraction_user_prompt(extracted_text),
        response_schema=ParsedResume,
        db=db,
        project_id=project_id,
    )
    return _ensure_normalized_ids(parsed)
