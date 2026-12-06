"""Phase 8 HTML template rendering and WeasyPrint PDF generation."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.errors import AppError
from app.schemas.document import ContactInfo, ParsedResume
from app.schemas.export import PageSize, TemplateId, TemplateInfo

_APP_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = _APP_DIR / "templates" / "pdf"
FONTS_DIR = _APP_DIR / "assets" / "fonts"

BUILTIN_TEMPLATES: list[TemplateInfo] = [
    TemplateInfo(
        id="classic_professional",
        name="Classic Professional",
        description=(
            "Single-column ATS-first layout with crisp rules, high contrast, "
            "and traditional Liberation Sans typography."
        ),
        ats_safe_default=True,
        recommended_for="General applications, enterprise ATS portals, finance & consulting",
    ),
    TemplateInfo(
        id="modern_technical",
        name="Modern Technical",
        description=(
            "Clean Inter typography, subtle navy accents, and structured skill groups "
            "keeping logical DOM reading order."
        ),
        ats_safe_default=True,
        recommended_for="Software engineering, data/ML, cloud & DevOps roles",
    ),
    TemplateInfo(
        id="executive_professional",
        name="Executive Professional",
        description=(
            "Refined Lato & Liberation Serif hierarchy with framed summary emphasis "
            "and balanced executive spacing."
        ),
        ats_safe_default=True,
        recommended_for="Staff/Principal engineers, engineering managers, director & VP roles",
    ),
]

_FONT_DEFINITIONS: list[tuple[str, str, int, str]] = [
    ("Inter", "Inter-Regular.ttf", 400, "normal"),
    ("Inter", "Inter-Italic.ttf", 400, "italic"),
    ("Inter", "Inter-Medium.ttf", 500, "normal"),
    ("Inter", "Inter-SemiBold.ttf", 600, "normal"),
    ("Inter", "Inter-Bold.ttf", 700, "normal"),
    ("Lato", "Lato-Regular.ttf", 400, "normal"),
    ("Lato", "Lato-Italic.ttf", 400, "italic"),
    ("Lato", "Lato-Bold.ttf", 700, "normal"),
    ("Liberation Sans", "LiberationSans-Regular.ttf", 400, "normal"),
    ("Liberation Sans", "LiberationSans-Italic.ttf", 400, "italic"),
    ("Liberation Sans", "LiberationSans-Bold.ttf", 700, "normal"),
    ("Liberation Sans", "LiberationSans-BoldItalic.ttf", 700, "italic"),
    ("Liberation Serif", "LiberationSerif-Regular.ttf", 400, "normal"),
    ("Liberation Serif", "LiberationSerif-Italic.ttf", 400, "italic"),
    ("Liberation Serif", "LiberationSerif-Bold.ttf", 700, "normal"),
    ("Liberation Serif", "LiberationSerif-BoldItalic.ttf", 700, "italic"),
]

_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html", "xml"), default_for_string=True),
)


def list_templates() -> list[TemplateInfo]:
    """Return built-in PDF resume template definitions."""
    return list(BUILTIN_TEMPLATES)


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


def _format_contact_display(contact: ContactInfo) -> list[str]:
    fields = [
        contact.email,
        contact.phone,
        contact.location,
        contact.linkedin,
        contact.github,
        contact.portfolio,
        *contact.other_links,
    ]
    return [item.strip() for item in fields if item and item.strip()]


def render_resume_html(
    resume: ParsedResume,
    template_id: TemplateId = "classic_professional",
    page_size: PageSize = "letter",
    ats_mode: bool = True,
    *,
    include_local_font_faces: bool = True,
) -> str:
    """Render structured ParsedResume JSON into auto-escaped HTML using Jinja2."""
    template_name = f"{template_id}.html"
    if not (TEMPLATES_DIR / template_name).exists():
        raise AppError(
            code="TEMPLATE_NOT_FOUND",
            message=f"Unknown PDF template '{template_id}'.",
            status_code=400,
        )

    template = _jinja_env.get_template(template_name)
    font_faces_css = build_local_font_faces_css() if include_local_font_faces else ""
    page_margin = "0.58in" if page_size == "letter" else "15mm"
    return template.render(
        resume=resume,
        contact_items=_format_contact_display(resume.contact),
        template_id=template_id,
        page_size=page_size,
        page_margin=page_margin,
        ats_mode=ats_mode,
        font_faces_css=font_faces_css,
    )


def generate_resume_pdf(
    resume: ParsedResume,
    output_path: Path,
    template_id: TemplateId = "classic_professional",
    page_size: PageSize = "letter",
    ats_mode: bool = True,
) -> bytes:
    """Render an HTML resume template with WeasyPrint, persist PDF to disk, and return bytes."""
    try:
        import weasyprint  # type: ignore[import-untyped]
    except Exception as exc:  # pragma: no cover - defensive runtime check
        raise AppError(
            code="WEASYPRINT_UNAVAILABLE",
            message=f"WeasyPrint PDF engine is unavailable: {exc}",
            status_code=503,
        ) from exc

    html_content = render_resume_html(
        resume,
        template_id=template_id,
        page_size=page_size,
        ats_mode=ats_mode,
        include_local_font_faces=True,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = bytes(
        weasyprint.HTML(string=html_content, base_url=str(TEMPLATES_DIR)).write_pdf()
    )
    output_path.write_bytes(pdf_bytes)
    return pdf_bytes
