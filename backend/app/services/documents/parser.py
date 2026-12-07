"""Deterministic structured resume parser and AI-assisted resume normalization."""

import re
from functools import lru_cache
from typing import Any

import phonenumbers
import spacy
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.document import (
    AdditionalSection,
    CertificationItem,
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParsedResume,
    ProjectItem,
    PublicationItem,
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
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3,5}[-.\s]?\d{4,5}(?!\d)"
)
_URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s|,;)>\]\"']+|"
    r"(?:linkedin\.com|github\.com|gitlab\.com|bitbucket\.org)/[^\s|,;)>\]\"']+",
    re.I,
)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•●▪◦‣▸➤]|\d+[.)])\s+")
_HEADING_MARKDOWN_RE = re.compile(r"^\s*#{1,4}\s+")
_DECORATION_TRIM_RE = re.compile(r"^[\s=*\-_\[|•·]+|[\s=*\-_\]|:•·]+$")
_LOCATION_RE = re.compile(
    r"\b([A-Z][A-Za-z.\s]{1,24},\s*(?:[A-Z]{2}|[A-Z][a-zA-Z\s]{2,20}))\b"
)
_MONTH_YEAR = (
    r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|\d{1,2}/\d{4}"
    r"|\d{4})"
)
_DATE_RANGE_RE = re.compile(
    rf"(?P<start>{_MONTH_YEAR})\s*(?:-|\u2013|—|to)\s*"
    rf"(?P<end>Present|Current|Now|Ongoing|Till\s+Date|{_MONTH_YEAR})",
    re.I,
)
_SINGLE_DATE_RE = re.compile(rf"\b({_MONTH_YEAR})\b", re.I)
_GPA_RE = re.compile(
    r"(?:C?GPA|Grade)\s*:?\s*(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?)",
    re.I,
)
_DEGREE_RE = re.compile(
    r"\b(?:B\.?S\.?|B\.?A\.?|B\.?Tech\.?|B\.?E\.?|M\.?S\.?|M\.?A\.?|M\.?Tech\.?|MBA|Ph\.?D\.?|"
    r"Bachelor(?:\s+of\s+[A-Za-z\s]+)?|Master(?:\s+of\s+[A-Za-z\s]+)?|"
    r"Associate(?:\s+of\s+[A-Za-z\s]+)?|Diploma)\b",
    re.I,
)
_TECH_PREFIX_RE = re.compile(
    r"^(?:Technologies|Tech\s*Stack|Environment|Tools|Stack|Skills\s*Used)\s*:\s*(.+)$",
    re.I,
)
_CREDENTIAL_ID_RE = re.compile(
    r"(?:Credential\s*ID|Certificate\s*ID|ID)\s*:?\s*([A-Za-z0-9._-]+)",
    re.I,
)

_TITLE_STOPWORDS = frozenset(
    {
        "engineer",
        "developer",
        "architect",
        "manager",
        "director",
        "lead",
        "analyst",
        "consultant",
        "specialist",
        "sdet",
        "qa",
        "devops",
        "intern",
        "resume",
        "curriculum",
        "vitae",
        "profile",
        "remote",
    }
)

_SECTION_ALIASES: dict[str, str] = {
    "summary": "summary",
    "professional summary": "summary",
    "executive summary": "summary",
    "career summary": "summary",
    "summary of qualifications": "summary",
    "profile": "summary",
    "career profile": "summary",
    "objective": "summary",
    "career objective": "summary",
    "about": "summary",
    "about me": "summary",
    "overview": "summary",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "work history": "experience",
    "career history": "experience",
    "relevant experience": "experience",
    "industry experience": "experience",
    "experience highlights": "experience",
    "internships": "experience",
    "positions held": "experience",
    "skills": "skills",
    "technical skills": "skills",
    "core skills": "skills",
    "key skills": "skills",
    "core competencies": "skills",
    "competencies": "skills",
    "areas of expertise": "skills",
    "technologies": "skills",
    "tech stack": "skills",
    "tools and technologies": "skills",
    "technical proficiencies": "skills",
    "skills summary": "skills",
    "projects": "projects",
    "key projects": "projects",
    "selected projects": "projects",
    "personal projects": "projects",
    "academic projects": "projects",
    "technical projects": "projects",
    "notable projects": "projects",
    "open source": "projects",
    "education": "education",
    "academic background": "education",
    "academics": "education",
    "education and training": "education",
    "academic qualifications": "education",
    "qualifications": "education",
    "certifications": "certifications",
    "licenses and certifications": "certifications",
    "certifications and licenses": "certifications",
    "certificates": "certifications",
    "professional certifications": "certifications",
    "credentials": "certifications",
    "training and certifications": "certifications",
    "achievements": "achievements",
    "awards": "achievements",
    "honors and awards": "achievements",
    "awards and honors": "achievements",
    "honors": "achievements",
    "accomplishments": "achievements",
    "key achievements": "achievements",
    "publications": "publications",
    "research and publications": "publications",
    "research": "publications",
    "papers": "publications",
    "articles": "publications",
}

_EXTRA_SECTION_TITLES: dict[str, str] = {
    "languages": "Languages",
    "volunteering": "Volunteering",
    "volunteer": "Volunteering",
    "volunteer experience": "Volunteering",
    "leadership": "Leadership",
    "patents": "Patents",
    "interests": "Interests",
    "extracurricular activities": "Extracurricular Activities",
}


@lru_cache(maxsize=1)
def _get_spacy_nlp() -> Any | None:
    try:
        return spacy.load(settings.spacy_model)
    except Exception:
        return None


def _normalize_heading_key(raw: str) -> str:
    stripped = _HEADING_MARKDOWN_RE.sub("", raw).strip()
    stripped = _DECORATION_TRIM_RE.sub("", stripped)
    stripped = re.sub(r"\s*&\s*", " and ", stripped)
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _detect_section_heading(raw_line: str) -> tuple[str | None, str | None, str | None]:
    """Classify a resume line as a canonical section, extra section, or None."""
    stripped = raw_line.strip()
    if not stripped or _BULLET_PREFIX_RE.match(stripped):
        return None, None, None

    is_markdown = bool(_HEADING_MARKDOWN_RE.match(stripped))
    if len(stripped) > 75 and ":" not in stripped:
        return None, None, None

    candidate = _normalize_heading_key(stripped)
    if candidate in _SECTION_ALIASES:
        return _SECTION_ALIASES[candidate], None, None
    if candidate in _EXTRA_SECTION_TITLES:
        return "__extra__", _EXTRA_SECTION_TITLES[candidate], None

    if ":" in stripped and not stripped.lower().startswith(("http://", "https://")):
        prefix, remainder = stripped.split(":", 1)
        prefix_key = _normalize_heading_key(prefix)
        if prefix_key in _SECTION_ALIASES and len(prefix.strip()) <= 45:
            return _SECTION_ALIASES[prefix_key], None, remainder.strip() or None
        if prefix_key in _EXTRA_SECTION_TITLES and len(prefix.strip()) <= 45:
            return "__extra__", _EXTRA_SECTION_TITLES[prefix_key], remainder.strip() or None

    if is_markdown and len(stripped) <= 60:
        title = _HEADING_MARKDOWN_RE.sub("", stripped).rstrip(":").strip()
        return "__extra__", title, None

    return None, None, None


def _partition_sections(
    lines: list[str],
) -> tuple[list[str], dict[str, list[str]], dict[str, list[str]]]:
    """Split extracted lines into header lines, canonical sections, and extra sections."""
    header_lines: list[str] = []
    sections: dict[str, list[str]] = {}
    extra_sections: dict[str, list[str]] = {}
    current_key: str | None = None
    current_extra_title: str | None = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        if (
            current_key in {"experience", "projects"}
            and sections.get(current_key)
            and _TECH_PREFIX_RE.match(stripped)
        ):
            sections[current_key].append(stripped)
            continue
        canon_key, extra_title, inline_value = _detect_section_heading(stripped)
        if canon_key is not None:
            current_key = canon_key
            current_extra_title = extra_title
            if canon_key == "__extra__" and extra_title:
                extra_sections.setdefault(extra_title, [])
                if inline_value:
                    extra_sections[extra_title].append(inline_value)
            else:
                sections.setdefault(canon_key, [])
                if inline_value:
                    sections[canon_key].append(inline_value)
            continue

        if current_key == "__extra__" and current_extra_title:
            extra_sections[current_extra_title].append(stripped)
        elif current_key is not None:
            sections[current_key].append(stripped)
        else:
            header_lines.append(stripped)

    return header_lines, sections, extra_sections


def deterministic_parse_resume(extracted_text: str) -> ParsedResume:
    """Parse extracted text into structured sections deterministically without AI."""
    lines = [line.rstrip() for line in extracted_text.splitlines()]
    header_lines, sections, extra_sections = _partition_sections(lines)
    contact = _extract_contact(header_lines or lines[:12], extracted_text)

    summary = " ".join(sections.get("summary", [])).strip() or None
    skills = _parse_skills_lines(sections.get("skills", []))
    experience = _parse_experience_lines(sections.get("experience", []))
    projects = _parse_project_lines(sections.get("projects", []))
    education = _parse_education_lines(sections.get("education", []))
    certifications = _parse_certifications_lines(sections.get("certifications", []))
    achievements = [
        _strip_bullet(line) for line in sections.get("achievements", []) if _strip_bullet(line)
    ]
    publications = _parse_publications_lines(sections.get("publications", []))
    additional = [
        AdditionalSection(
            title=title,
            items=[_strip_bullet(item) for item in items if _strip_bullet(item)],
        )
        for title, items in extra_sections.items()
        if any(_strip_bullet(item) for item in items)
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
        publications=publications,
        additional_sections=additional,
    )


def _extract_phone(full_text: str) -> str | None:
    for region in (None, "US", "IN", "GB"):
        try:
            for match in phonenumbers.PhoneNumberMatcher(full_text, region):
                return str(match.raw_string).strip()
        except Exception:
            continue
    regex_match = _PHONE_RE.search(full_text)
    return regex_match.group(0).strip() if regex_match else None


def _classify_urls(full_text: str) -> tuple[str | None, str | None, str | None, list[str]]:
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None
    other_links: list[str] = []
    seen: set[str] = set()

    for raw_url in _URL_RE.findall(full_text):
        cleaned = raw_url.rstrip(".,;:)")
        lower = cleaned.lower()
        if not cleaned or lower in seen:
            continue
        seen.add(lower)
        if "linkedin.com" in lower and linkedin is None:
            linkedin = cleaned
        elif "github.com" in lower and github is None:
            github = cleaned
        elif portfolio is None:
            portfolio = cleaned
        else:
            other_links.append(cleaned)
    return linkedin, github, portfolio, other_links


def _extract_location(header_lines: list[str]) -> str | None:
    for line in header_lines[:10]:
        cleaned = _EMAIL_RE.sub("", _URL_RE.sub("", line))
        for segment in re.split(r"\s*[|•·]\s*", cleaned):
            seg = segment.strip()
            if not seg:
                continue
            if re.fullmatch(r"Remote(?:\s*\([^)]+\))?", seg, re.I):
                return seg
            loc_match = _LOCATION_RE.search(seg)
            if loc_match and "@" not in loc_match.group(1):
                candidate = loc_match.group(1).strip()
                if len(candidate.split()) <= 4:
                    return candidate
    return None


def _extract_name_with_spacy(header_block: str) -> str | None:
    nlp = _get_spacy_nlp()
    if nlp is None or not header_block.strip():
        return None
    doc = nlp(header_block[:600])
    for ent in doc.ents:
        if ent.label_ == "PERSON":
            tokens = ent.text.strip().split()
            if 1 <= len(tokens) <= 4 and all(tok.lower() not in _TITLE_STOPWORDS for tok in tokens):
                return str(ent.text.strip())
    return None


def _is_plausible_name_phrase(phrase: str, location: str | None) -> bool:
    if not phrase or len(phrase.split()) > 5:
        return False
    if "@" in phrase or "http" in phrase.lower() or "www." in phrase.lower():
        return False
    if _PHONE_RE.search(phrase):
        return False
    if location and phrase.lower() == location.lower():
        return False
    key = _normalize_heading_key(phrase)
    if key in _SECTION_ALIASES or key in _EXTRA_SECTION_TITLES:
        return False
    words = [w.strip(".,-") for w in phrase.split() if w.strip(".,-")]
    if not words:
        return False
    if any(w.lower() in _TITLE_STOPWORDS for w in words):
        return False
    return all(any(ch.isalpha() for ch in w) for w in words)


def _extract_contact(header_lines: list[str], full_text: str) -> ContactInfo:
    header_text = "\n".join(header_lines[:12])
    email_match = _EMAIL_RE.search(header_text) or _EMAIL_RE.search(full_text)
    phone = _extract_phone(header_text) or _extract_phone(full_text)
    linkedin, github, portfolio, other_links = _classify_urls(full_text)
    location = _extract_location(header_lines)

    full_name: str | None = None
    for line in header_lines[:10]:
        cleaned = _HEADING_MARKDOWN_RE.sub("", line).strip()
        for segment in re.split(r"\s*[|•·]\s*", cleaned):
            seg = segment.strip()
            if _is_plausible_name_phrase(seg, location):
                full_name = seg
                break
        if full_name:
            break

    if full_name is None:
        full_name = _extract_name_with_spacy(header_text)

    return ContactInfo(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone=phone,
        location=location,
        linkedin=linkedin,
        github=github,
        portfolio=portfolio,
        other_links=other_links,
    )


def _strip_bullet(line: str) -> str:
    return _BULLET_PREFIX_RE.sub("", line).strip()


def _extract_date_range(text: str) -> tuple[str | None, str | None, bool, str]:
    match = _DATE_RANGE_RE.search(text)
    if match:
        start = match.group("start").strip()
        raw_end = match.group("end").strip()
        is_current = raw_end.lower() in {"present", "current", "now", "ongoing", "till date"}
        end = "Present" if is_current else raw_end
        remainder = (text[: match.start()] + " " + text[match.end() :]).strip()
        remainder = re.sub(r"\(\s*\)", "", remainder)
        remainder = re.sub(r"^\s*[|—,\-]+\s*|\s*[|—,\-]+\s*$", "", remainder).strip()
        return start, end, is_current, remainder
    return None, None, False, text


def _split_role_and_company(text: str) -> tuple[str | None, str | None, str | None]:
    """Extract job_title, company, and optional location from a role header line."""
    loc_match = _LOCATION_RE.search(text)
    location: str | None = None
    working = text
    if loc_match:
        location = loc_match.group(1).strip()
        working = (working[: loc_match.start()] + " " + working[loc_match.end() :]).strip()
        working = re.sub(r"\s*[|—,\-]+\s*$", "", working).strip()

    at_match = re.match(r"^(?P<title>.+?)\s+at\s+(?P<company>.+)$", working, re.I)
    if at_match:
        return at_match.group("title").strip(), at_match.group("company").strip(), location

    parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", working) if p.strip()]
    if len(parts) >= 2:
        return parts[0], parts[1], location
    if parts:
        return parts[0], None, location
    return None, None, location


def _parse_skills_lines(lines: list[str]) -> SkillsSection:
    categories: list[SkillCategory] = []
    uncategorized: list[str] = []

    for line in lines:
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        if ":" in cleaned:
            cat_name, rest = cleaned.split(":", 1)
            items = [item.strip() for item in re.split(r"[,;|•·]", rest) if item.strip()]
            if cat_name.strip() and items:
                categories.append(SkillCategory(name=cat_name.strip(), items=items))
                continue
        for item in re.split(r"[,;|•·]", cleaned):
            token = item.strip()
            if token:
                uncategorized.append(token)

    return SkillsSection(categories=categories, uncategorized=uncategorized)


def _looks_like_experience_header(cleaned: str) -> bool:
    if _DATE_RANGE_RE.search(cleaned):
        return True
    if any(sep in cleaned for sep in ("|", "—", " - ")):
        return len(cleaned) <= 120
    if re.search(r"\s+at\s+", cleaned, re.I) and len(cleaned.split()) <= 10:
        return True
    return len(cleaned.split()) <= 7 and not cleaned.endswith(".")


def _try_merge_two_line_role_header(
    current: ExperienceItem | None,
    *,
    title: str | None,
    company: str | None,
    start_dt: str | None,
    end_dt: str | None,
    is_curr: bool,
    location: str | None,
) -> bool:
    """Attach title/dates onto an incomplete company-only role header."""
    if (
        current is None
        or current.responsibilities
        or current.start_date is not None
        or start_dt is None
    ):
        return False
    if current.job_title and not current.company and title:
        current.company = current.job_title
        current.job_title = title
    elif title and company:
        current.job_title = title
        current.company = company
    current.start_date = start_dt
    current.end_date = end_dt
    current.is_current = is_curr
    if location and not current.location:
        current.location = location
    return True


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

        tech_match = _TECH_PREFIX_RE.match(cleaned)
        if tech_match and current is not None:
            techs = [t.strip() for t in re.split(r"[,;|•]", tech_match.group(1)) if t.strip()]
            current.technologies.extend(techs)
            continue

        if not is_bullet and _looks_like_experience_header(cleaned):
            start_dt, end_dt, is_curr, without_dates = _extract_date_range(cleaned)
            title, company, location = _split_role_and_company(without_dates)
            if _try_merge_two_line_role_header(
                current,
                title=title,
                company=company,
                start_dt=start_dt,
                end_dt=end_dt,
                is_curr=is_curr,
                location=location,
            ):
                continue
            current = ExperienceItem(
                id=f"exp_{len(entries) + 1}",
                job_title=title,
                company=company,
                start_date=start_dt,
                end_date=end_dt,
                is_current=is_curr,
                location=location,
                responsibilities=[],
            )
            entries.append(current)
            continue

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

        tech_match = _TECH_PREFIX_RE.match(cleaned)
        if tech_match and current is not None:
            techs = [t.strip() for t in re.split(r"[,;|•]", tech_match.group(1)) if t.strip()]
            current.technologies.extend(techs)
            continue

        if not is_bullet:
            url_match = _URL_RE.search(cleaned)
            proj_url = url_match.group(0).rstrip(".,;)") if url_match else None
            text_no_url = _URL_RE.sub("", cleaned).strip(" |—-") if url_match else cleaned
            start_dt, end_dt, _curr, header_body = _extract_date_range(text_no_url)
            date_range = f"{start_dt} - {end_dt}" if start_dt and end_dt else start_dt

            is_prose = len(cleaned.split()) > 12 and not date_range and current is not None
            if is_prose and current is not None and not current.description:
                current.description = cleaned
                continue

            parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", header_body) if p.strip()]
            name = parts[0] if parts else header_body or cleaned
            role = parts[1] if len(parts) > 1 else None
            current = ProjectItem(
                id=f"proj_{len(projects) + 1}",
                name=name,
                role=role,
                date_range=date_range,
                url=proj_url,
            )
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
        is_bullet = bool(_BULLET_PREFIX_RE.match(line))
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue

        if is_bullet and items:
            items[-1].highlights.append(cleaned)
            continue

        gpa_match = _GPA_RE.search(cleaned)
        gpa = gpa_match.group(1).strip() if gpa_match else None
        without_gpa = _GPA_RE.sub("", cleaned).strip(" |,;—-") if gpa_match else cleaned

        start_dt, end_dt, _curr, body = _extract_date_range(without_gpa)
        if end_dt is None:
            single_dates = _SINGLE_DATE_RE.findall(body)
            if single_dates:
                end_dt = single_dates[-1]
                body = _SINGLE_DATE_RE.sub("", body, count=1).strip(" |,;—-")

        deg_match = _DEGREE_RE.search(body)
        if items and not items[-1].degree and deg_match and len(body.split()) <= 10:
            items[-1].degree = body
            if start_dt and not items[-1].start_date:
                items[-1].start_date = start_dt
            if end_dt and not items[-1].end_date:
                items[-1].end_date = end_dt
            if gpa and not items[-1].gpa:
                items[-1].gpa = gpa
            continue

        parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", body) if p.strip()]
        institution = parts[0] if parts else body
        degree = parts[1] if len(parts) > 1 else (deg_match.group(0) if deg_match else None)
        field = parts[2] if len(parts) > 2 else None
        items.append(
            EducationItem(
                id=f"edu_{len(items) + 1}",
                institution=institution,
                degree=degree,
                field_of_study=field,
                start_date=start_dt,
                end_date=end_dt,
                gpa=gpa,
            )
        )
    return items


def _parse_certifications_lines(lines: list[str]) -> list[CertificationItem]:
    certs: list[CertificationItem] = []
    for line in lines:
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        cred_match = _CREDENTIAL_ID_RE.search(cleaned)
        cred_id = cred_match.group(1).strip() if cred_match else None
        body = _CREDENTIAL_ID_RE.sub("", cleaned).strip(" |,;—-") if cred_match else cleaned

        date_val: str | None = None
        single_dates = _SINGLE_DATE_RE.findall(body)
        if single_dates:
            date_val = single_dates[-1]
            body = body.replace(date_val, "").strip(" |,;—-()")

        parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", body) if p.strip()]
        name = parts[0] if parts else body
        issuer = parts[1] if len(parts) > 1 else None
        certs.append(
            CertificationItem(
                name=name,
                issuer=issuer,
                date=date_val,
                credential_id=cred_id,
            )
        )
    return certs


def _parse_publications_lines(lines: list[str]) -> list[PublicationItem]:
    pubs: list[PublicationItem] = []
    for line in lines:
        cleaned = _strip_bullet(line)
        if not cleaned:
            continue
        url_match = _URL_RE.search(cleaned)
        url_val = url_match.group(0).rstrip(".,;)") if url_match else None
        body = _URL_RE.sub("", cleaned).strip(" |,;—-") if url_match else cleaned

        date_val: str | None = None
        single_dates = _SINGLE_DATE_RE.findall(body)
        if single_dates:
            date_val = single_dates[-1]
            body = body.replace(date_val, "").strip(" |,;—-()")

        parts = [p.strip() for p in re.split(r"\s*[|—]\s*|\s+-\s+", body) if p.strip()]
        title = parts[0] if parts else body
        venue = parts[1] if len(parts) > 1 else None
        pubs.append(PublicationItem(title=title, venue=venue, date=date_val, url=url_val))
    return pubs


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


def _merge_deterministic_contact_fallbacks(
    ai_parsed: ParsedResume,
    fallback: ParsedResume,
) -> ParsedResume:
    """Fill any missing contact metadata fields recovered deterministically from text/links."""
    contact_updates: dict[str, Any] = {}
    contact_fields = (
        "full_name",
        "email",
        "phone",
        "location",
        "linkedin",
        "github",
        "portfolio",
    )
    for field_name in contact_fields:
        if not getattr(ai_parsed.contact, field_name):
            fallback_val = getattr(fallback.contact, field_name)
            if fallback_val:
                contact_updates[field_name] = fallback_val
    if contact_updates:
        ai_parsed.contact = ai_parsed.contact.model_copy(update=contact_updates)
    return ai_parsed


async def normalize_resume_with_ai(
    *,
    extracted_text: str,
    ai_router: AIRouter,
    db: AsyncSession,
    project_id: str,
) -> ParsedResume:
    """Normalize extracted resume text into ParsedResume via Gemini with deterministic fallback."""
    deterministic = deterministic_parse_resume(extracted_text)
    hints = {
        k: v
        for k, v in deterministic.contact.model_dump().items()
        if v and k != "other_links"
    }
    parsed, _ = await ai_router.generate_structured(
        task=AITask.EXTRACTION,
        system_prompt=EXTRACTION_SYSTEM_PROMPT,
        user_prompt=build_extraction_user_prompt(extracted_text, contact_hints=hints or None),
        response_schema=ParsedResume,
        db=db,
        project_id=project_id,
    )
    merged = _merge_deterministic_contact_fallbacks(parsed, deterministic)
    return _ensure_normalized_ids(merged)
