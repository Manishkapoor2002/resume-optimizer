"""Deterministic bidirectional sync between ParsedResume JSON and canonical ATS Markdown."""

import re

from app.core.errors import AppError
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
from app.services.resume_formatting import (
    CANONICAL_SECTION_TITLES,
    format_ats_date,
    format_ats_date_range,
    format_contact_entries,
    format_freeform_date_range,
)

_CANONICAL_SECTIONS = {
    "professional summary": "summary",
    "summary": "summary",
    "technical skills": "skills",
    "skills": "skills",
    "core skills": "skills",
    "professional experience": "experience",
    "experience": "experience",
    "work experience": "experience",
    "projects": "projects",
    "education": "education",
    "certifications": "certifications",
    "achievements": "achievements",
    "publications": "publications",
}

_RANGE_SPLIT_RE = re.compile(r"\s+(?:\u2013|\u2014|-)\s+|\s*[\u2013\u2014]\s*")


def structured_to_markdown(parsed: ParsedResume) -> str:
    """Deterministically render a ParsedResume into canonical ATS-strict Markdown."""
    lines: list[str] = [f"# {(parsed.contact.full_name or 'Candidate Name').strip()}"]
    contact_parts = _format_contact_parts(parsed.contact)
    if contact_parts:
        lines.append(" | ".join(contact_parts))
    lines.append("")

    if parsed.professional_summary and parsed.professional_summary.strip():
        lines.extend(
            [f"## {CANONICAL_SECTION_TITLES['summary']}", parsed.professional_summary.strip(), ""]
        )

    lines.extend(_render_skills_md(parsed.skills))
    lines.extend(_render_experience_md(parsed.experience))
    lines.extend(_render_projects_md(parsed.projects))
    lines.extend(_render_education_md(parsed.education))
    lines.extend(_render_certifications_md(parsed.certifications))
    lines.extend(_render_achievements_md(parsed.achievements))
    lines.extend(_render_publications_md(parsed.publications))
    lines.extend(_render_additional_md(parsed.additional_sections))

    return "\n".join(lines).strip() + "\n"


def _render_skills_md(skills: SkillsSection) -> list[str]:
    if not skills.categories and not skills.uncategorized:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['skills']}"]
    for cat in skills.categories:
        if cat.items:
            out.append(f"- **{cat.name}:** {', '.join(cat.items)}")
    if skills.uncategorized:
        out.append(f"- {', '.join(skills.uncategorized)}")
    out.append("")
    return out


def _render_experience_md(experience: list[ExperienceItem]) -> list[str]:
    if not experience:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['experience']}"]
    for exp in experience:
        header = f"### {exp.job_title or 'Role'}"
        if exp.company:
            header += f" — {exp.company}"
        date_part = format_ats_date_range(exp.start_date, exp.end_date, exp.is_current)
        if date_part:
            header += f" | {date_part}"
        if exp.location:
            header += f" | {exp.location}"
        out.append(header)
        out.extend(
            f"- {b.strip()}" for b in [*exp.responsibilities, *exp.achievements] if b.strip()
        )
        if exp.technologies:
            out.append(f"- Technologies: {', '.join(exp.technologies)}")
        out.append("")
    return out


def _render_projects_md(projects: list[ProjectItem]) -> list[str]:
    if not projects:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['projects']}"]
    for proj in projects:
        formatted_range = format_freeform_date_range(proj.date_range)
        header = " | ".join(
            p for p in (f"### {proj.name}", proj.role, formatted_range, proj.url) if p
        )
        out.append(header)
        if proj.description and proj.description.strip():
            out.append(proj.description.strip())
        out.extend(f"- {h.strip()}" for h in proj.highlights if h.strip())
        if proj.technologies:
            out.append(f"- Technologies: {', '.join(proj.technologies)}")
        out.append("")
    return out


def _render_education_md(education: list[EducationItem]) -> list[str]:
    if not education:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['education']}"]
    for edu in education:
        degree_str = " in ".join(p for p in (edu.degree, edu.field_of_study) if p)
        date_part = format_ats_date_range(edu.start_date, edu.end_date, False)
        gpa_part = f"GPA: {edu.gpa}" if edu.gpa else None
        header = " | ".join(
            p for p in (f"### {edu.institution}", degree_str, date_part, gpa_part) if p
        )
        out.append(header)
        out.extend(f"- {h.strip()}" for h in edu.highlights if h.strip())
        out.append("")
    return out


def _render_certifications_md(certs: list[CertificationItem]) -> list[str]:
    if not certs:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['certifications']}"]
    for cert in certs:
        entry = f"- {cert.name}"
        if cert.issuer:
            entry += f" — {cert.issuer}"
        norm_date = format_ats_date(cert.date)
        if norm_date:
            entry += f" ({norm_date})"
        if cert.credential_id:
            entry += f" [ID: {cert.credential_id}]"
        out.append(entry)
    out.append("")
    return out


def _render_achievements_md(achievements: list[str]) -> list[str]:
    items = [a.strip() for a in achievements if a.strip()]
    if not items:
        return []
    return [f"## {CANONICAL_SECTION_TITLES['achievements']}", *(f"- {a}" for a in items), ""]


def _render_publications_md(pubs: list[PublicationItem]) -> list[str]:
    if not pubs:
        return []
    out = [f"## {CANONICAL_SECTION_TITLES['publications']}"]
    for pub in pubs:
        entry = f"- {pub.title}"
        if pub.venue:
            entry += f" — {pub.venue}"
        norm_date = format_ats_date(pub.date)
        if norm_date:
            entry += f" ({norm_date})"
        if pub.url:
            entry += f" | {pub.url}"
        out.append(entry)
    out.append("")
    return out


def _render_additional_md(sections: list[AdditionalSection]) -> list[str]:
    out: list[str] = []
    for extra in sections:
        items = [i.strip() for i in extra.items if i.strip()]
        if items:
            out.extend([f"## {extra.title}", *(f"- {i}" for i in items), ""])
    return out


def _format_contact_parts(contact: ContactInfo) -> list[str]:
    parts: list[str] = []
    for entry in format_contact_entries(contact):
        if entry.href:
            parts.append(f"[{entry.label}]({entry.href})")
        else:
            parts.append(entry.label)
    return parts


def markdown_to_structured(
    markdown_text: str,
    *,
    fallback_contact: ContactInfo | None = None,
) -> ParsedResume:
    """Parse canonical resume Markdown back into validated ParsedResume JSON."""
    lines = markdown_text.splitlines()
    name, header_idx = _extract_md_header(lines)
    contact = _init_contact(name, fallback_contact)
    contact, section_blocks = _split_md_sections(lines, header_idx, contact)

    if not section_blocks:
        raise AppError(
            code="MARKDOWN_SYNC_ERROR",
            message="Resume Markdown must include at least one '## Section' heading.",
            status_code=422,
        )

    parsed = ParsedResume(contact=contact)
    for title, sec_lines in section_blocks:
        _apply_parsed_md_section(parsed, title, sec_lines)
    return parsed


def _extract_md_header(lines: list[str]) -> tuple[str, int]:
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("# ") and not stripped.startswith("## "):
            name = stripped[2:].strip()
            if not name:
                break
            return name, idx
        raise AppError(
            code="MARKDOWN_SYNC_ERROR",
            message=f"Line {idx + 1}: Resume Markdown must start with a '# Full Name' heading.",
            status_code=422,
            details={"line": idx + 1},
        )
    raise AppError(
        code="MARKDOWN_SYNC_ERROR",
        message="Resume Markdown must contain a non-empty '# Full Name' heading.",
        status_code=422,
        details={"line": 1},
    )


def _init_contact(name: str, fallback: ContactInfo | None) -> ContactInfo:
    if fallback is None:
        return ContactInfo(full_name=name)
    return fallback.model_copy(update={"full_name": name})


def _split_md_sections(
    lines: list[str],
    header_idx: int,
    contact: ContactInfo,
) -> tuple[ContactInfo, list[tuple[str, list[str]]]]:
    section_blocks: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_lines: list[str] = []

    for idx, raw_line in enumerate(lines[header_idx + 1 :], start=header_idx + 2):
        stripped = raw_line.strip()
        if current_title is None and stripped and not stripped.startswith("## "):
            contact = _parse_contact_line(stripped, contact)
            continue
        if stripped.startswith("## "):
            if current_title is not None:
                section_blocks.append((current_title, current_lines))
            heading = stripped[3:].strip()
            if not heading:
                raise AppError(
                    code="MARKDOWN_SYNC_ERROR",
                    message=f"Line {idx}: Section heading '##' cannot be empty.",
                    status_code=422,
                    details={"line": idx},
                )
            current_title = heading
            current_lines = []
        elif current_title is not None:
            current_lines.append(raw_line)

    if current_title is not None:
        section_blocks.append((current_title, current_lines))
    return contact, section_blocks


def _apply_parsed_md_section(parsed: ParsedResume, title: str, sec_lines: list[str]) -> None:
    canonical = _CANONICAL_SECTIONS.get(title.lower())
    if canonical == "summary":
        parsed.professional_summary = "\n".join(s.strip() for s in sec_lines if s.strip()) or None
    elif canonical == "skills":
        parsed.skills = _parse_md_skills(sec_lines)
    elif canonical == "experience":
        parsed.experience = _parse_md_experience(sec_lines)
    elif canonical == "projects":
        parsed.projects = _parse_md_projects(sec_lines)
    elif canonical == "education":
        parsed.education = _parse_md_education(sec_lines)
    elif canonical == "certifications":
        parsed.certifications = _parse_md_certifications(sec_lines)
    elif canonical == "achievements":
        parsed.achievements = _extract_bullets(sec_lines)
    elif canonical == "publications":
        parsed.publications = _parse_md_publications(sec_lines)
    else:
        parsed.additional_sections.append(
            AdditionalSection(title=title, items=_extract_bullets(sec_lines))
        )


def _extract_bullets(lines: list[str]) -> list[str]:
    return [
        line.strip()[2:].strip() if line.strip().startswith("- ") else line.strip()
        for line in lines
        if line.strip()
    ]


_MD_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)$")
_PHONE_PART_RE = re.compile(r"^[\d\s+().-]{7,}$")


def _apply_md_link_part(updated: ContactInfo, label: str, target: str) -> None:
    lower_target = target.lower()
    if lower_target.startswith("mailto:"):
        updated.email = target[7:].strip() or updated.email
        return
    if "linkedin.com" in lower_target:
        updated.linkedin = target
        return
    if "github.com" in lower_target:
        updated.github = target
        return
    if label.strip().lower() == "portfolio":
        updated.portfolio = target
        return
    if target not in updated.other_links:
        updated.other_links.append(target)


_CONTACT_FIELD_MAP = {"email", "phone", "location", "linkedin", "github", "portfolio"}


def _apply_contact_part(updated: ContactInfo, part: str) -> None:
    md_match = _MD_LINK_RE.match(part)
    if md_match:
        _apply_md_link_part(updated, md_match.group(1), md_match.group(2).strip())
        return
    if ":" in part and not part.lower().startswith(("http://", "https://")):
        label, val = [x.strip() for x in part.split(":", 1)]
        key = label.lower()
        if key in _CONTACT_FIELD_MAP:
            setattr(updated, key, val or None)
        elif val and val not in updated.other_links:
            updated.other_links.append(part)
        return
    if "@" in part:
        updated.email = part
    elif _PHONE_PART_RE.match(part):
        updated.phone = part
    elif part.lower().startswith(("http://", "https://")):
        if part not in updated.other_links:
            updated.other_links.append(part)
    elif not updated.location:
        updated.location = part


def _parse_contact_line(line: str, base: ContactInfo) -> ContactInfo:
    updated = base.model_copy()
    for part in [p.strip() for p in line.split("|") if p.strip()]:
        _apply_contact_part(updated, part)
    return updated


def _parse_md_skills(lines: list[str]) -> SkillsSection:
    categories: list[SkillCategory] = []
    uncategorized: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        cleaned = stripped[2:].strip() if stripped.startswith("- ") else stripped
        bold_match = re.match(r"^\*\*(.+?):\*\*\s*(.+)$", cleaned)
        if bold_match:
            cat_name = bold_match.group(1).strip()
            items = [s.strip() for s in bold_match.group(2).split(",") if s.strip()]
            if cat_name and items:
                categories.append(SkillCategory(name=cat_name, items=items))
                continue
        uncategorized.extend(t.strip() for t in cleaned.split(",") if t.strip())
    return SkillsSection(categories=categories, uncategorized=uncategorized)


def _parse_experience_header(header: str, index: int) -> ExperienceItem:
    parts = [p.strip() for p in header.split("|")]
    title_company = parts[0]
    if " — " in title_company:
        title, company = [x.strip() for x in title_company.split(" — ", 1)]
    elif " - " in title_company:
        title, company = [x.strip() for x in title_company.split(" - ", 1)]
    else:
        title, company = title_company, None

    start_date, end_date, is_current = _parse_date_segment(parts[1] if len(parts) > 1 else "")
    location = parts[2] if len(parts) > 2 else None
    return ExperienceItem(
        id=f"exp_{index}",
        job_title=title or None,
        company=company or None,
        start_date=start_date,
        end_date=end_date,
        is_current=is_current,
        location=location or None,
    )


def _parse_date_segment(date_seg: str) -> tuple[str | None, str | None, bool]:
    if not date_seg:
        return None, None, False
    if not _RANGE_SPLIT_RE.search(date_seg):
        return format_ats_date(date_seg) or None, None, False
    s_raw, e_raw = [x.strip() for x in _RANGE_SPLIT_RE.split(date_seg, maxsplit=1)]
    is_current = e_raw.lower() in {"present", "current", "now", "ongoing"}
    norm_start = format_ats_date(s_raw) or None
    norm_end = None if is_current else (format_ats_date(e_raw) or None)
    return norm_start, norm_end, is_current


def _parse_md_experience(lines: list[str]) -> list[ExperienceItem]:
    entries: list[ExperienceItem] = []
    current: ExperienceItem | None = None
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            current = _parse_experience_header(stripped[4:].strip(), len(entries) + 1)
            entries.append(current)
            continue
        if current is None:
            current = ExperienceItem(id="exp_1")
            entries.append(current)
        bullet = stripped[2:].strip() if stripped.startswith("- ") else stripped
        if bullet.lower().startswith("technologies:"):
            tech_str = bullet.split(":", 1)[1]
            current.technologies = [t.strip() for t in tech_str.split(",") if t.strip()]
        elif bullet:
            current.responsibilities.append(bullet)
    return entries


def _parse_md_projects(lines: list[str]) -> list[ProjectItem]:
    items: list[ProjectItem] = []
    current: ProjectItem | None = None
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            parts = [p.strip() for p in stripped[4:].split("|")]
            name = parts[0] or "Project"
            role = parts[1] if len(parts) > 1 and not parts[1].startswith("http") else None
            url = next((p for p in parts[1:] if p.startswith("http")), None)
            date_range = parts[2] if len(parts) > 2 and not parts[2].startswith("http") else None
            current = ProjectItem(
                id=f"proj_{len(items) + 1}",
                name=name,
                role=role,
                date_range=date_range,
                url=url,
            )
            items.append(current)
        elif current is not None:
            if stripped.startswith("- "):
                bullet = stripped[2:].strip()
                if bullet.lower().startswith("technologies:"):
                    tech_str = bullet.split(":", 1)[1]
                    current.technologies = [t.strip() for t in tech_str.split(",") if t.strip()]
                elif bullet:
                    current.highlights.append(bullet)
            else:
                current.description = (
                    f"{current.description} {stripped}".strip() if current.description else stripped
                )
    return items


def _looks_like_date_part(part: str) -> bool:
    if bool(_RANGE_SPLIT_RE.search(part)) and bool(re.search(r"\d{4}", part)):
        return True
    return bool(re.fullmatch(r"(?:[A-Za-z]+\.?\s+)?\d{4}", part.strip()))


def _parse_education_header(header: str, index: int) -> EducationItem:
    parts = [p.strip() for p in header.split("|")]
    inst = parts[0] or "Institution"
    degree: str | None = None
    field_of_study: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    gpa: str | None = None

    for part in parts[1:]:
        if part.upper().startswith("GPA:"):
            gpa = part.split(":", 1)[1].strip() or None
        elif _looks_like_date_part(part):
            start_date, end_date, _ = _parse_date_segment(part)
            if start_date and not end_date and not _RANGE_SPLIT_RE.search(part):
                end_date, start_date = start_date, None
        elif " in " in part and degree is None:
            d_raw, f_raw = [x.strip() for x in part.split(" in ", 1)]
            degree, field_of_study = d_raw or None, f_raw or None
        elif degree is None:
            degree = part

    return EducationItem(
        id=f"edu_{index}",
        institution=inst,
        degree=degree,
        field_of_study=field_of_study,
        start_date=start_date,
        end_date=end_date,
        gpa=gpa,
    )


def _parse_md_education(lines: list[str]) -> list[EducationItem]:
    items: list[EducationItem] = []
    current: EducationItem | None = None
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            current = _parse_education_header(stripped[4:].strip(), len(items) + 1)
            items.append(current)
        elif current is not None:
            bullet = stripped[2:].strip() if stripped.startswith("- ") else stripped
            if bullet:
                current.highlights.append(bullet)
    return items


def _parse_md_certifications(lines: list[str]) -> list[CertificationItem]:
    certs: list[CertificationItem] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        cleaned = stripped[2:].strip() if stripped.startswith("- ") else stripped
        cred_id: str | None = None
        cred_match = re.search(r"\[ID:\s*(.+?)\]\s*$", cleaned)
        if cred_match:
            cred_id = cred_match.group(1).strip()
            cleaned = cleaned[: cred_match.start()].strip()
        date: str | None = None
        date_match = re.search(r"\(([^)]+)\)\s*$", cleaned)
        if date_match:
            date = format_ats_date(date_match.group(1).strip())
            cleaned = cleaned[: date_match.start()].strip()
        name, issuer = (
            [x.strip() for x in cleaned.split(" — ", 1)] if " — " in cleaned else (cleaned, None)
        )
        if name:
            certs.append(
                CertificationItem(
                    name=name, issuer=issuer or None, date=date, credential_id=cred_id
                )
            )
    return certs


def _parse_md_publications(lines: list[str]) -> list[PublicationItem]:
    pubs: list[PublicationItem] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        cleaned = stripped[2:].strip() if stripped.startswith("- ") else stripped
        url: str | None = None
        if " | " in cleaned:
            cleaned, url_part = [x.strip() for x in cleaned.rsplit(" | ", 1)]
            url = url_part or None
        date: str | None = None
        date_match = re.search(r"\(([^)]+)\)\s*$", cleaned)
        if date_match:
            date = format_ats_date(date_match.group(1).strip())
            cleaned = cleaned[: date_match.start()].strip()
        title, venue = (
            [x.strip() for x in cleaned.split(" — ", 1)] if " — " in cleaned else (cleaned, None)
        )
        if title:
            pubs.append(PublicationItem(title=title, venue=venue or None, date=date, url=url))
    return pubs
