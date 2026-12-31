"""Phase 8 HTML template rendering and WeasyPrint single-page PDF generation."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import pymupdf
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.errors import AppError
from app.core.security import safe_resolve_within
from app.schemas.document import ParsedResume
from app.schemas.export import (
    DEFAULT_SECTION_ORDER,
    PageSize,
    SectionKey,
    TemplateId,
    TemplateInfo,
)
from app.services.resume_formatting import (
    format_ats_date_range,
    format_contact_entries,
    format_contact_values,
    format_link_label,
    normalize_resume_for_export,
    sanitize_link_url,
)

_APP_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = _APP_DIR / "templates" / "pdf"
FONTS_DIR = _APP_DIR / "assets" / "fonts"


@dataclass(frozen=True)
class PDFLayoutTier:
    """Progressive single-page layout calibration parameters (all body sizes >= 10pt)."""

    name: str
    margin_letter: str
    margin_a4: str
    body_size_pt: float
    meta_size_pt: float
    line_height: float
    name_size_pt: float
    header_pad_pt: float
    header_gap_pt: float
    h2_size_pt: float
    h2_gap_pt: float
    section_gap_pt: float
    entry_gap_pt: float
    bullet_gap_pt: float


_SINGLE_PAGE_TIERS: tuple[PDFLayoutTier, ...] = (
    PDFLayoutTier(
        name="standard",
        margin_letter="0.52in",
        margin_a4="13mm",
        body_size_pt=10.5,
        meta_size_pt=10.0,
        line_height=1.36,
        name_size_pt=16.5,
        header_pad_pt=6.0,
        header_gap_pt=7.0,
        h2_size_pt=11.0,
        h2_gap_pt=4.5,
        section_gap_pt=8.5,
        entry_gap_pt=6.5,
        bullet_gap_pt=2.0,
    ),
    PDFLayoutTier(
        name="calibrated",
        margin_letter="0.44in",
        margin_a4="11mm",
        body_size_pt=10.2,
        meta_size_pt=10.0,
        line_height=1.28,
        name_size_pt=15.5,
        header_pad_pt=5.0,
        header_gap_pt=5.5,
        h2_size_pt=10.6,
        h2_gap_pt=3.5,
        section_gap_pt=6.5,
        entry_gap_pt=4.5,
        bullet_gap_pt=1.2,
    ),
    PDFLayoutTier(
        name="compact",
        margin_letter="0.38in",
        margin_a4="9.5mm",
        body_size_pt=10.0,
        meta_size_pt=10.0,
        line_height=1.20,
        name_size_pt=14.5,
        header_pad_pt=4.0,
        header_gap_pt=4.5,
        h2_size_pt=10.2,
        h2_gap_pt=2.5,
        section_gap_pt=4.8,
        entry_gap_pt=3.0,
        bullet_gap_pt=0.6,
    ),
    PDFLayoutTier(
        name="tight",
        margin_letter="0.32in",
        margin_a4="8mm",
        body_size_pt=10.0,
        meta_size_pt=10.0,
        line_height=1.18,
        name_size_pt=13.5,
        header_pad_pt=3.0,
        header_gap_pt=3.5,
        h2_size_pt=10.0,
        h2_gap_pt=2.5,
        section_gap_pt=4.0,
        entry_gap_pt=2.5,
        bullet_gap_pt=0.8,
    ),
)

BUILTIN_TEMPLATES: list[TemplateInfo] = [
    TemplateInfo(
        id="classic_professional",
        name="Corporate Professional",
        description=(
            "Single-page, single-column ATS classic using Lato typography, centered header, "
            "conventional headings, and crisp black hairline rules."
        ),
        ats_safe_default=True,
        recommended_for="General applications, enterprise ATS portals, finance & consulting",
    ),
    TemplateInfo(
        id="modern_technical",
        name="Modern Minimalist",
        description=(
            "Left-aligned Inter sans-serif hierarchy with clean navy accents, generous whitespace, "
            "and crisp tabular dates."
        ),
        ats_safe_default=True,
        recommended_for="Product-minded engineers, startups & design-forward teams",
    ),
    TemplateInfo(
        id="executive_professional",
        name="Executive Editorial",
        description=(
            "Harvard-style Liberation Serif typography with authoritative uppercase headings "
            "and strict single-column ATS structure."
        ),
        ats_safe_default=True,
        recommended_for="Staff/Principal engineers, directors, VP & executive leadership",
    ),
    TemplateInfo(
        id="software_engineer",
        name="Software Engineer",
        description=(
            "Places Technical Skills and Projects prominently alongside Experience, formatted in "
            "clean Jake's-Resume-inspired Inter typography."
        ),
        ats_safe_default=True,
        recommended_for="Full-stack, backend, frontend & systems software engineers",
    ),
    TemplateInfo(
        id="tech_lead",
        name="Senior Engineer / Tech Lead",
        description=(
            "Emphasizes architecture impact, leadership scope, and key systems with refined "
            "slate-charcoal typography."
        ),
        ats_safe_default=True,
        recommended_for="Senior engineers, tech leads, engineering managers & architects",
    ),
    TemplateInfo(
        id="product_manager",
        name="Product Manager",
        description=(
            "Clean, outcome-focused layout highlighting strategy, cross-functional execution, "
            "and quantified metrics."
        ),
        ats_safe_default=True,
        recommended_for="Product managers, technical PMs & growth/strategy roles",
    ),
    TemplateInfo(
        id="data_analyst",
        name="Data Analyst / Scientist",
        description=(
            "Highlights analytical stack, modeling/BI tools, and quantified experiments in a "
            "tight, scannable single-column grid."
        ),
        ats_safe_default=True,
        recommended_for="Data analysts, data scientists, ML engineers & BI specialists",
    ),
    TemplateInfo(
        id="fresher_entry",
        name="Fresher / Entry-Level",
        description=(
            "Leads with Education and Academic/Personal Projects before Work Experience and "
            "Skills for early-career candidates."
        ),
        ats_safe_default=True,
        recommended_for="New graduates, interns & early-career applicants",
    ),
    TemplateInfo(
        id="experienced_pro",
        name="Experienced Professional",
        description=(
            "Chronology-first executive layout prioritizing deep Work Experience and career "
            "progression over secondary sections."
        ),
        ats_safe_default=True,
        recommended_for="Experienced professionals with 5+ years of domain history",
    ),
]

TEMPLATE_DEFAULT_SECTION_ORDERS: dict[TemplateId, tuple[SectionKey, ...]] = {
    "software_engineer": (
        "summary",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
        "achievements",
        "publications",
    ),
    "fresher_entry": (
        "summary",
        "education",
        "projects",
        "skills",
        "experience",
        "certifications",
        "achievements",
        "publications",
    ),
    "data_analyst": (
        "summary",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
        "achievements",
        "publications",
    ),
}


def resolve_section_order(
    template_id: TemplateId,
    section_order: list[SectionKey] | None = None,
) -> list[SectionKey]:
    """Return a deduplicated, complete section ordering for rendering."""
    base = section_order or list(
        TEMPLATE_DEFAULT_SECTION_ORDERS.get(template_id, DEFAULT_SECTION_ORDER)
    )
    resolved: list[SectionKey] = []
    for key in base:
        if key in DEFAULT_SECTION_ORDER and key not in resolved:
            resolved.append(key)
    for key in DEFAULT_SECTION_ORDER:
        if key not in resolved:
            resolved.append(key)
    return resolved

_FONT_DEFINITIONS: list[tuple[str, str, int, str]] = [
    ("Liberation Sans", "LiberationSans-Regular.ttf", 400, "normal"),
    ("Liberation Sans", "LiberationSans-Italic.ttf", 400, "italic"),
    ("Liberation Sans", "LiberationSans-Bold.ttf", 700, "normal"),
    ("Liberation Sans", "LiberationSans-BoldItalic.ttf", 700, "italic"),
    ("Liberation Serif", "LiberationSerif-Regular.ttf", 400, "normal"),
    ("Liberation Serif", "LiberationSerif-Italic.ttf", 400, "italic"),
    ("Liberation Serif", "LiberationSerif-Bold.ttf", 700, "normal"),
    ("Liberation Serif", "LiberationSerif-BoldItalic.ttf", 700, "italic"),
    ("Inter", "Inter-Regular.ttf", 400, "normal"),
    ("Inter", "Inter-Italic.ttf", 400, "italic"),
    ("Inter", "Inter-Medium.ttf", 500, "normal"),
    ("Inter", "Inter-SemiBold.ttf", 600, "normal"),
    ("Inter", "Inter-Bold.ttf", 700, "normal"),
    ("Lato", "Lato-Regular.ttf", 400, "normal"),
    ("Lato", "Lato-Italic.ttf", 400, "italic"),
    ("Lato", "Lato-Bold.ttf", 700, "normal"),
]

_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html", "xml"), default_for_string=True),
)
_jinja_env.filters["safe_href"] = sanitize_link_url
_jinja_env.filters["link_label"] = format_link_label


def list_templates() -> list[TemplateInfo]:
    """Return built-in PDF resume template definitions."""
    return list(BUILTIN_TEMPLATES)


@lru_cache(maxsize=4)
def build_local_font_faces_css(fonts_dir: Path = FONTS_DIR) -> str:
    """Build @font-face CSS declarations pointing to bundled offline TTF assets."""
    rules: list[str] = []
    for family, filename, weight, style in _FONT_DEFINITIONS:
        font_file = fonts_dir / filename
        if font_file.exists():
            rules.append(
                f"@font-face {{\n"
                f'  font-family: "{family}";\n'
                f'  src: url("{font_file.as_uri()}") format("truetype");\n'
                f"  font-weight: {weight};\n"
                f"  font-style: {style};\n"
                f"}}"
            )
    return "\n".join(rules)


def render_resume_html(
    resume: ParsedResume,
    template_id: TemplateId = "classic_professional",
    page_size: PageSize = "letter",
    ats_mode: bool = True,
    *,
    include_local_font_faces: bool = True,
    layout_tier: PDFLayoutTier | None = None,
    section_order: list[SectionKey] | None = None,
) -> str:
    """Render structured ParsedResume JSON into ATS-strict single-column auto-escaped HTML."""
    template_name = f"{template_id}.html"
    if not (TEMPLATES_DIR / template_name).exists():
        raise AppError(
            code="TEMPLATE_NOT_FOUND",
            message=f"Unknown PDF template '{template_id}'.",
            status_code=400,
        )

    normalized_resume = normalize_resume_for_export(resume)
    tier = layout_tier or _SINGLE_PAGE_TIERS[0]
    template = _jinja_env.get_template(template_name)
    font_faces_css = build_local_font_faces_css() if include_local_font_faces else ""
    page_margin = tier.margin_letter if page_size == "letter" else tier.margin_a4
    ordered_sections = resolve_section_order(template_id, section_order)
    return template.render(
        resume=normalized_resume,
        contact_items=format_contact_values(normalized_resume.contact),
        contact_entries=format_contact_entries(normalized_resume.contact),
        section_order=ordered_sections,
        template_id=template_id,
        page_size=page_size,
        page_margin=page_margin,
        layout=tier,
        ats_mode=ats_mode,
        font_faces_css=font_faces_css,
    )


def _plain_text_summary(normalized: ParsedResume) -> list[str]:
    if not normalized.professional_summary:
        return []
    return ["PROFESSIONAL SUMMARY", normalized.professional_summary, ""]


def _plain_text_experience(normalized: ParsedResume) -> list[str]:
    if not normalized.experience:
        return []
    lines = ["WORK EXPERIENCE"]
    for exp in normalized.experience:
        dates = format_ats_date_range(exp.start_date, exp.end_date, exp.is_current)
        header = f"{exp.job_title or 'Role'} | {dates}" if dates else (exp.job_title or "Role")
        lines.append(header)
        if exp.company or exp.location:
            loc = f" ({exp.location})" if exp.location else ""
            lines.append(f"{exp.company or ''}{loc}".strip())
        lines.extend(f"- {bullet}" for bullet in [*exp.responsibilities, *exp.achievements])
        lines.append("")
    return lines


def _plain_text_projects(normalized: ParsedResume) -> list[str]:
    if not normalized.projects:
        return []
    lines = ["PROJECTS"]
    for proj in normalized.projects:
        tech = f" | {', '.join(proj.technologies)}" if proj.technologies else ""
        date_part = f" | {proj.date_range}" if proj.date_range else ""
        lines.append(f"{proj.name}{tech}{date_part}")
        if proj.description:
            lines.append(proj.description)
        lines.extend(f"- {hl}" for hl in proj.highlights)
        lines.append("")
    return lines


def _plain_text_education(normalized: ParsedResume) -> list[str]:
    if not normalized.education:
        return []
    lines = ["EDUCATION"]
    for edu in normalized.education:
        dates = format_ats_date_range(edu.start_date, edu.end_date, False)
        lines.append(f"{edu.institution}{f' | {dates}' if dates else ''}")
        deg = " ".join(p for p in [edu.degree, edu.field_of_study] if p)
        if deg or edu.gpa:
            lines.append(f"{deg}{f' (GPA: {edu.gpa})' if edu.gpa else ''}".strip())
        lines.append("")
    return lines


def _plain_text_skills(normalized: ParsedResume) -> list[str]:
    if not (normalized.skills.categories or normalized.skills.uncategorized):
        return []
    lines = ["SKILLS"]
    for cat in normalized.skills.categories:
        lines.append(f"{cat.name}: {', '.join(cat.items)}")
    if normalized.skills.uncategorized:
        prefix = "Additional: " if normalized.skills.categories else ""
        lines.append(f"{prefix}{', '.join(normalized.skills.uncategorized)}")
    lines.append("")
    return lines


def _plain_text_certifications(normalized: ParsedResume) -> list[str]:
    if not normalized.certifications:
        return []
    lines = ["CERTIFICATIONS"]
    for cert in normalized.certifications:
        issuer = f" - {cert.issuer}" if cert.issuer else ""
        date_str = f" ({cert.date})" if cert.date else ""
        lines.append(f"- {cert.name}{issuer}{date_str}")
    lines.append("")
    return lines


def _plain_text_achievements(normalized: ParsedResume) -> list[str]:
    if not normalized.achievements:
        return []
    return ["ACHIEVEMENTS", *(f"- {ach}" for ach in normalized.achievements), ""]


def _plain_text_publications(normalized: ParsedResume) -> list[str]:
    if not normalized.publications:
        return []
    lines = ["PUBLICATIONS"]
    for pub in normalized.publications:
        venue = f" - {pub.venue}" if pub.venue else ""
        lines.append(f"- {pub.title}{venue}")
    lines.append("")
    return lines


_PLAIN_TEXT_FORMATTERS: dict[SectionKey, Callable[[ParsedResume], list[str]]] = {
    "summary": _plain_text_summary,
    "experience": _plain_text_experience,
    "projects": _plain_text_projects,
    "education": _plain_text_education,
    "skills": _plain_text_skills,
    "certifications": _plain_text_certifications,
    "achievements": _plain_text_achievements,
    "publications": _plain_text_publications,
}


def _format_plain_text_section(normalized: ParsedResume, sec_key: SectionKey) -> list[str]:
    """Render a single normalized section into linear ATS plain-text lines."""
    formatter = _PLAIN_TEXT_FORMATTERS.get(sec_key)
    return formatter(normalized) if formatter else []


def render_resume_plain_text(
    resume: ParsedResume,
    template_id: TemplateId = "classic_professional",
    section_order: list[SectionKey] | None = None,
) -> str:
    """Render the linear ATS plain-text ('Notepad Test') preview for a resume."""
    normalized = normalize_resume_for_export(resume)
    lines: list[str] = [normalized.contact.full_name or "Candidate Name"]
    contact_vals = [entry.label for entry in format_contact_entries(normalized.contact)]
    if contact_vals:
        lines.append(" | ".join(contact_vals))
    lines.append("")
    for sec_key in resolve_section_order(template_id, section_order):
        lines.extend(_format_plain_text_section(normalized, sec_key))
    for add_sec in normalized.additional_sections:
        if add_sec.items:
            lines.append(add_sec.title.upper())
            for item in add_sec.items:
                lines.append(f"- {item}")
            lines.append("")
    return "\n".join(lines).strip()


def _count_pdf_pages(pdf_bytes: bytes) -> int:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")  # type: ignore[no-untyped-call]
    try:
        return len(doc)
    finally:
        doc.close()  # type: ignore[no-untyped-call]


def _estimate_starting_tier_index(resume: ParsedResume) -> int:
    """Skip obviously oversized layout tiers to avoid wasted WeasyPrint passes."""
    total_bullets = sum(
        len(exp.responsibilities) + len(exp.achievements) for exp in resume.experience
    ) + sum(len(proj.highlights) for proj in resume.projects)
    total_chars = len(resume.professional_summary or "") + sum(
        len(b)
        for exp in resume.experience
        for b in [*exp.responsibilities, *exp.achievements]
    ) + sum(
        len(proj.description or "") + sum(len(h) for h in proj.highlights)
        for proj in resume.projects
    )
    if total_chars > 3200 or total_bullets > 22:
        return 2
    if total_chars > 2200 or total_bullets > 14:
        return 1
    return 0


def generate_resume_pdf(
    resume: ParsedResume,
    output_path: Path,
    template_id: TemplateId = "classic_professional",
    page_size: PageSize = "letter",
    ats_mode: bool = True,
    *,
    single_page: bool = True,
    section_order: list[SectionKey] | None = None,
) -> bytes:
    """Render an HTML resume template with WeasyPrint, fitting a single page when possible."""
    try:
        import weasyprint  # type: ignore[import-untyped]
    except Exception as exc:  # pragma: no cover - defensive runtime check
        raise AppError(
            code="WEASYPRINT_UNAVAILABLE",
            message=f"WeasyPrint PDF engine is unavailable: {exc}",
            status_code=503,
        ) from exc

    start_idx = _estimate_starting_tier_index(resume) if single_page else 0
    tiers = _SINGLE_PAGE_TIERS[start_idx:] if single_page else (_SINGLE_PAGE_TIERS[0],)
    pdf_bytes = b""
    for tier in tiers:
        html_content = render_resume_html(
            resume,
            template_id=template_id,
            page_size=page_size,
            ats_mode=ats_mode,
            include_local_font_faces=True,
            layout_tier=tier,
            section_order=section_order,
        )
        pdf_bytes = bytes(
            weasyprint.HTML(string=html_content, base_url=str(TEMPLATES_DIR)).write_pdf()
        )
        if _count_pdf_pages(pdf_bytes) <= 1:
            break

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(pdf_bytes)
    return pdf_bytes


def coerce_template_id(template_id: str) -> TemplateId:
    """Validate template_id string or fall back to classic_professional."""
    if template_id in {"classic_professional", "modern_technical", "executive_professional"}:
        return template_id  # type: ignore[return-value]
    return "classic_professional"


def coerce_page_size(page_size: str) -> PageSize:
    """Validate page_size string or fall back to letter."""
    if page_size in {"letter", "a4"}:
        return page_size  # type: ignore[return-value]
    return "letter"


def ensure_export_pdf_file(
    *,
    exports_dir: Path,
    pdf_path: str,
    structured_json: dict[str, Any] | None,
    template_id: str,
    page_size: str,
    ats_mode: bool,
) -> Path | None:
    """Return existing export PDF path or regenerate it deterministically on ephemeral disks."""
    safe_path = safe_resolve_within(exports_dir, Path(pdf_path).name)
    if safe_path.exists():
        return safe_path
    if structured_json is None:
        return None
    parsed = ParsedResume.model_validate(structured_json)
    generate_resume_pdf(
        parsed,
        safe_path,
        template_id=coerce_template_id(template_id),
        page_size=coerce_page_size(page_size),
        ats_mode=ats_mode,
    )
    return safe_path
