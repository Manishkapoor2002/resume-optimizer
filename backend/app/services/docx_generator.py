"""Strict single-column text-based DOCX exporter adhering to ATS parsing guidelines."""

from io import BytesIO
from typing import Any

from docx import Document
from docx.shared import Inches, Mm, Pt, RGBColor

from app.schemas.document import ParsedResume
from app.schemas.export import PageSize, TemplateId
from app.services.resume_formatting import (
    CANONICAL_SECTION_TITLES,
    format_ats_date,
    format_ats_date_range,
    format_contact_values,
    normalize_resume_for_export,
)

_TEMPLATE_FONT_MAP: dict[TemplateId, str] = {
    "classic_professional": "Calibri",
    "modern_technical": "Arial",
    "executive_professional": "Georgia",
}

_BODY_COLOR = RGBColor(0x11, 0x18, 0x27)
_MUTED_COLOR = RGBColor(0x37, 0x41, 0x51)
_ACCENT_NAVY = RGBColor(0x1E, 0x3A, 0x5F)


def generate_resume_docx(
    resume: ParsedResume,
    *,
    template_id: TemplateId = "classic_professional",
    page_size: PageSize = "letter",
) -> bytes:
    """Render a ParsedResume into a clean single-column text-based DOCX without tables/graphics."""
    normalized = normalize_resume_for_export(resume)
    font_name = _TEMPLATE_FONT_MAP.get(template_id, "Calibri")
    heading_color = (
        _BODY_COLOR if template_id == "classic_professional" else _ACCENT_NAVY
    )

    doc: Any = Document()
    _configure_page_and_styles(doc, font_name=font_name, page_size=page_size)
    _add_header(doc, normalized, font_name=font_name)
    _add_summary_section(doc, normalized, font_name=font_name, heading_color=heading_color)
    _add_skills_section(doc, normalized, font_name=font_name, heading_color=heading_color)
    _add_experience_section(doc, normalized, font_name=font_name, heading_color=heading_color)
    _add_projects_section(doc, normalized, font_name=font_name, heading_color=heading_color)
    _add_education_section(doc, normalized, font_name=font_name, heading_color=heading_color)
    _add_list_sections(doc, normalized, font_name=font_name, heading_color=heading_color)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _configure_page_and_styles(doc: Any, *, font_name: str, page_size: PageSize) -> None:
    section = doc.sections[0]
    if page_size == "a4":
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        margin: Inches | Mm = Mm(11.5)
    else:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        margin = Inches(0.45)
    section.top_margin = margin
    section.bottom_margin = margin
    section.left_margin = margin
    section.right_margin = margin

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10.0)
    normal_style.font.color.rgb = _BODY_COLOR
    normal_style.paragraph_format.line_spacing = 1.12


def _add_run(
    paragraph: Any,
    text: str,
    *,
    font_name: str,
    size_pt: float = 10.5,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = _BODY_COLOR,
) -> None:
    run = paragraph.add_run(text)
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color


def _add_section_heading(
    doc: Any,
    title: str,
    *,
    font_name: str,
    color: RGBColor,
) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    _add_run(p, title.upper(), font_name=font_name, size_pt=10.5, bold=True, color=color)


def _add_bullets(doc: Any, items: list[str], *, font_name: str) -> None:
    for item in items:
        text = item.strip()
        if not text:
            continue
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.12
        _add_run(p, text, font_name=font_name, size_pt=10.0)


def _add_header(doc: Any, resume: ParsedResume, *, font_name: str) -> None:
    name_p = doc.add_paragraph()
    name_p.paragraph_format.space_before = Pt(0)
    name_p.paragraph_format.space_after = Pt(2)
    _add_run(
        name_p,
        resume.contact.full_name or "Candidate Name",
        font_name=font_name,
        size_pt=17.0,
        bold=True,
    )
    contact_items = format_contact_values(resume.contact)
    if contact_items:
        contact_p = doc.add_paragraph()
        contact_p.paragraph_format.space_before = Pt(0)
        contact_p.paragraph_format.space_after = Pt(6)
        _add_run(
            contact_p,
            " | ".join(contact_items),
            font_name=font_name,
            size_pt=10.0,
            color=_MUTED_COLOR,
        )


def _add_summary_section(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    if not (resume.professional_summary and resume.professional_summary.strip()):
        return
    _add_section_heading(
        doc, CANONICAL_SECTION_TITLES["summary"], font_name=font_name, color=heading_color
    )
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    _add_run(p, resume.professional_summary.strip(), font_name=font_name, size_pt=10.5)


def _add_skills_section(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    skills = resume.skills
    if not skills.categories and not skills.uncategorized:
        return
    _add_section_heading(
        doc, CANONICAL_SECTION_TITLES["skills"], font_name=font_name, color=heading_color
    )
    for cat in skills.categories:
        if not cat.items:
            continue
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        _add_run(p, f"{cat.name}: ", font_name=font_name, size_pt=10.5, bold=True)
        _add_run(p, ", ".join(cat.items), font_name=font_name, size_pt=10.5)
    if skills.uncategorized:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        if skills.categories:
            _add_run(p, "Additional: ", font_name=font_name, size_pt=10.5, bold=True)
        _add_run(p, ", ".join(skills.uncategorized), font_name=font_name, size_pt=10.5)


def _add_experience_section(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    if not resume.experience:
        return
    _add_section_heading(
        doc, CANONICAL_SECTION_TITLES["experience"], font_name=font_name, color=heading_color
    )
    for exp in resume.experience:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        _add_run(p, exp.job_title or "Role", font_name=font_name, size_pt=10.5, bold=True)
        if exp.company:
            _add_run(p, f" — {exp.company}", font_name=font_name, size_pt=10.5)
        if exp.location:
            _add_run(p, f" ({exp.location})", font_name=font_name, size_pt=10.0, color=_MUTED_COLOR)
        date_str = format_ats_date_range(exp.start_date, exp.end_date, exp.is_current)
        if date_str:
            _add_run(p, f" | {date_str}", font_name=font_name, size_pt=10.0, color=_MUTED_COLOR)
        _add_bullets(doc, [*exp.responsibilities, *exp.achievements], font_name=font_name)
        if exp.technologies:
            tech_p = doc.add_paragraph()
            tech_p.paragraph_format.space_before = Pt(1)
            tech_p.paragraph_format.space_after = Pt(3)
            _add_run(
                tech_p,
                "Technologies: ",
                font_name=font_name,
                size_pt=10.0,
                italic=True,
                color=_MUTED_COLOR,
            )
            _add_run(
                tech_p,
                ", ".join(exp.technologies),
                font_name=font_name,
                size_pt=10.0,
                color=_MUTED_COLOR,
            )


def _add_projects_section(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    if not resume.projects:
        return
    _add_section_heading(
        doc, CANONICAL_SECTION_TITLES["projects"], font_name=font_name, color=heading_color
    )
    for proj in resume.projects:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        _add_run(p, proj.name, font_name=font_name, size_pt=10.5, bold=True)
        meta = " | ".join(part for part in (proj.role, proj.date_range, proj.url) if part)
        if meta:
            _add_run(p, f" | {meta}", font_name=font_name, size_pt=10.0, color=_MUTED_COLOR)
        if proj.description:
            desc_p = doc.add_paragraph()
            desc_p.paragraph_format.space_before = Pt(0)
            desc_p.paragraph_format.space_after = Pt(2)
            _add_run(desc_p, proj.description.strip(), font_name=font_name, size_pt=10.5)
        _add_bullets(doc, proj.highlights, font_name=font_name)
        if proj.technologies:
            tech_p = doc.add_paragraph()
            tech_p.paragraph_format.space_before = Pt(1)
            tech_p.paragraph_format.space_after = Pt(3)
            _add_run(
                tech_p,
                f"Technologies: {', '.join(proj.technologies)}",
                font_name=font_name,
                size_pt=10.0,
                color=_MUTED_COLOR,
            )


def _add_education_section(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    if not resume.education:
        return
    _add_section_heading(
        doc, CANONICAL_SECTION_TITLES["education"], font_name=font_name, color=heading_color
    )
    for edu in resume.education:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(2)
        _add_run(p, edu.institution, font_name=font_name, size_pt=10.5, bold=True)
        degree_str = " in ".join(part for part in (edu.degree, edu.field_of_study) if part)
        if degree_str:
            _add_run(p, f" — {degree_str}", font_name=font_name, size_pt=10.5)
        if edu.gpa:
            _add_run(p, f" (GPA: {edu.gpa})", font_name=font_name, size_pt=10.0, color=_MUTED_COLOR)
        date_str = format_ats_date_range(edu.start_date, edu.end_date, False)
        if date_str:
            _add_run(p, f" | {date_str}", font_name=font_name, size_pt=10.0, color=_MUTED_COLOR)
        _add_bullets(doc, edu.highlights, font_name=font_name)


def _add_list_sections(
    doc: Any,
    resume: ParsedResume,
    *,
    font_name: str,
    heading_color: RGBColor,
) -> None:
    if resume.certifications:
        _add_section_heading(
            doc,
            CANONICAL_SECTION_TITLES["certifications"],
            font_name=font_name,
            color=heading_color,
        )
        cert_lines = [_format_cert_line(c) for c in resume.certifications]
        _add_bullets(doc, cert_lines, font_name=font_name)

    if resume.achievements:
        _add_section_heading(
            doc,
            CANONICAL_SECTION_TITLES["achievements"],
            font_name=font_name,
            color=heading_color,
        )
        _add_bullets(doc, resume.achievements, font_name=font_name)

    if resume.publications:
        _add_section_heading(
            doc,
            CANONICAL_SECTION_TITLES["publications"],
            font_name=font_name,
            color=heading_color,
        )
        pub_lines = [_format_pub_line(p) for p in resume.publications]
        _add_bullets(doc, pub_lines, font_name=font_name)

    for extra in resume.additional_sections:
        if extra.items:
            _add_section_heading(doc, extra.title, font_name=font_name, color=heading_color)
            _add_bullets(doc, extra.items, font_name=font_name)


def _format_cert_line(cert: Any) -> str:
    line = str(cert.name)
    if cert.issuer:
        line += f" — {cert.issuer}"
    norm_date = format_ats_date(cert.date)
    if norm_date:
        line += f" ({norm_date})"
    if cert.credential_id:
        line += f" [ID: {cert.credential_id}]"
    return line


def _format_pub_line(pub: Any) -> str:
    line = str(pub.title)
    if pub.venue:
        line += f" — {pub.venue}"
    norm_date = format_ats_date(pub.date)
    if norm_date:
        line += f" ({norm_date})"
    if pub.url:
        line += f" | {pub.url}"
    return line
