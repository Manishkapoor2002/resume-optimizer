"""Phase 8 PyMuPDF automated quality checks for generated resume PDFs."""

import re

import pymupdf

from app.schemas.document import ParsedResume
from app.schemas.export import PageSize, PDFQualityReport, QAStatus
from app.services.resume_formatting import CANONICAL_SECTION_TITLES, normalize_resume_for_export

_PAGE_DIMENSIONS_PT: dict[PageSize, tuple[float, float]] = {
    "letter": (612.0, 792.0),
    "a4": (595.28, 841.89),
}
_DIMENSION_TOLERANCE_PT = 8.0
_MARGIN_BOUND_PT = 12.0
_OVERLAP_MIN_PT = 2.0


def inspect_generated_pdf(
    pdf_bytes: bytes,
    source_resume: ParsedResume,
    expected_page_size: PageSize,
) -> tuple[PDFQualityReport, QAStatus]:
    """Run validity, dimension, word recall, font embedding, and plain-text QA via PyMuPDF."""
    normalized_source = normalize_resume_for_export(source_resume)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")  # type: ignore[no-untyped-call]
    try:
        page_count = len(doc)
        if page_count < 1:
            report = PDFQualityReport(
                page_count=0,
                page_size_expected=expected_page_size,
                page_dimensions_ok=False,
                selectable_text=False,
                word_recall_ratio=0.0,
                fonts_embedded_ok=False,
                errors=["Generated PDF contains zero pages."],
            )
            return report, "failed"

        dimensions_ok = _check_dimensions(doc, expected_page_size)
        extracted_text = "\n".join(
            str(doc[i].get_text("text") or "")  # type: ignore[no-untyped-call]
            for i in range(page_count)
        )
        selectable_text = bool(extracted_text.strip())
        recall = _compute_word_recall(normalized_source, extracted_text)
        missing_headings = _find_missing_headings(normalized_source, extracted_text)
        embedded_fonts = _collect_embedded_fonts(doc)
        fonts_ok = len(embedded_fonts) > 0
        images_count = _count_embedded_images(doc)
        plain_text_order_ok = _check_plain_text_order(normalized_source, extracted_text)
        clipped_count, overlapping_count = _check_layout_boxes(doc)
        sparse_last, last_fill = _check_sparse_last_page(doc, page_count)

        warnings, errors = _classify_findings(
            page_count=page_count,
            dimensions_ok=dimensions_ok,
            selectable_text=selectable_text,
            recall=recall,
            missing_headings=missing_headings,
            fonts_ok=fonts_ok,
            images_count=images_count,
            plain_text_order_ok=plain_text_order_ok,
            clipped_count=clipped_count,
            overlapping_count=overlapping_count,
            sparse_last=sparse_last,
            last_fill=last_fill,
        )

        status: QAStatus = "failed" if errors else ("warn" if warnings else "passed")
        report = PDFQualityReport(
            page_count=page_count,
            page_size_expected=expected_page_size,
            page_dimensions_ok=dimensions_ok,
            selectable_text=selectable_text,
            word_recall_ratio=round(recall, 4),
            missing_headings=missing_headings,
            embedded_fonts=embedded_fonts,
            fonts_embedded_ok=fonts_ok,
            clipped_blocks_count=clipped_count,
            overlapping_blocks_count=overlapping_count,
            sparse_last_page=sparse_last,
            last_page_fill_ratio=round(last_fill, 4),
            warnings=warnings,
            errors=errors,
        )
        return report, status
    finally:
        doc.close()  # type: ignore[no-untyped-call]


def _tokenize(text: str) -> list[str]:
    normalized = text.lower().replace("\u2013", "-").replace("\u2014", "-")
    return re.findall(r"[a-z0-9]{2,}", normalized)


def _source_resume_tokens(resume: ParsedResume) -> set[str]:
    chunks: list[str] = [
        v
        for v in (
            resume.contact.full_name,
            resume.contact.email,
            resume.contact.location,
            resume.professional_summary,
        )
        if v
    ]
    for cat in resume.skills.categories:
        chunks.extend([cat.name, *cat.items])
    chunks.extend(resume.skills.uncategorized)
    _append_entry_chunks(chunks, resume)
    return set(_tokenize(" ".join(chunks)))


def _append_entry_chunks(chunks: list[str], resume: ParsedResume) -> None:
    for exp in resume.experience:
        chunks.extend(filter(None, [exp.company, exp.job_title, exp.location]))
        chunks.extend([*exp.responsibilities, *exp.achievements, *exp.technologies])
    for proj in resume.projects:
        chunks.extend(filter(None, [proj.name, proj.role, proj.description]))
        chunks.extend([*proj.highlights, *proj.technologies])
    for edu in resume.education:
        chunks.extend(filter(None, [edu.institution, edu.degree, edu.field_of_study]))
        chunks.extend(edu.highlights)
    for cert in resume.certifications:
        chunks.extend(filter(None, [cert.name, cert.issuer]))
    chunks.extend(resume.achievements)
    for pub in resume.publications:
        chunks.extend(filter(None, [pub.title, pub.venue]))
    for extra in resume.additional_sections:
        chunks.extend([extra.title, *extra.items])


def _compute_word_recall(resume: ParsedResume, extracted_text: str) -> float:
    source_tokens = _source_resume_tokens(resume)
    if not source_tokens:
        return 1.0
    extracted_tokens = set(_tokenize(extracted_text))
    matched = sum(1 for tok in source_tokens if tok in extracted_tokens)
    return matched / len(source_tokens)


def _find_missing_headings(resume: ParsedResume, extracted_text: str) -> list[str]:
    lowered = extracted_text.lower()
    expected: list[str] = []
    if resume.professional_summary:
        expected.append(CANONICAL_SECTION_TITLES["summary"])
    if resume.skills.categories or resume.skills.uncategorized:
        expected.append(CANONICAL_SECTION_TITLES["skills"])
    if resume.experience:
        expected.append(CANONICAL_SECTION_TITLES["experience"])
    if resume.projects:
        expected.append(CANONICAL_SECTION_TITLES["projects"])
    if resume.education:
        expected.append(CANONICAL_SECTION_TITLES["education"])
    if resume.certifications:
        expected.append(CANONICAL_SECTION_TITLES["certifications"])
    if resume.achievements:
        expected.append(CANONICAL_SECTION_TITLES["achievements"])
    if resume.publications:
        expected.append(CANONICAL_SECTION_TITLES["publications"])
    return [h for h in expected if h.lower() not in lowered]


def _check_plain_text_order(resume: ParsedResume, extracted_text: str) -> bool:
    """Verify plain-text extraction places candidate name before Work Experience / Education."""
    name = (resume.contact.full_name or "").strip().lower()
    lowered = extracted_text.lower()
    if not name or name not in lowered:
        return True
    name_pos = lowered.find(name)
    for key in ("experience", "education"):
        heading = CANONICAL_SECTION_TITLES[key].lower()
        sec_pos = lowered.find(heading)
        if sec_pos != -1 and name_pos > sec_pos:
            return False
    return True


def _check_dimensions(doc: pymupdf.Document, expected: PageSize) -> bool:
    target_w, target_h = _PAGE_DIMENSIONS_PT[expected]
    for i in range(len(doc)):
        rect = doc[i].rect
        if (
            abs(float(rect.width) - target_w) > _DIMENSION_TOLERANCE_PT
            or abs(float(rect.height) - target_h) > _DIMENSION_TOLERANCE_PT
        ):
            return False
    return True


def _count_embedded_images(doc: pymupdf.Document) -> int:
    total = 0
    for i in range(len(doc)):
        total += len(doc[i].get_images(full=True))  # type: ignore[no-untyped-call]
    return total


def _collect_embedded_fonts(doc: pymupdf.Document) -> list[str]:
    names: set[str] = set()
    for i in range(len(doc)):
        font_list = doc[i].get_fonts(full=True)  # type: ignore[no-untyped-call]
        for font_tuple in font_list:
            raw_name = str(font_tuple[3] or "")
            if raw_name:
                cleaned = raw_name.split("+", 1)[-1]
                names.add(cleaned)
    return sorted(names)


def _check_layout_boxes(doc: pymupdf.Document) -> tuple[int, int]:
    clipped = 0
    overlapping = 0
    for idx in range(len(doc)):
        page = doc[idx]
        rect = page.rect
        boxes: list[tuple[float, float, float, float]] = []
        blocks = page.get_text("blocks")  # type: ignore[no-untyped-call]
        for blk in blocks:
            if int(blk[6]) != 0 or not str(blk[4]).strip():
                continue
            x0, y0, x1, y1 = float(blk[0]), float(blk[1]), float(blk[2]), float(blk[3])
            if (
                x0 < _MARGIN_BOUND_PT
                or y0 < _MARGIN_BOUND_PT
                or x1 > float(rect.width) - _MARGIN_BOUND_PT
                or y1 > float(rect.height) - _MARGIN_BOUND_PT
            ):
                clipped += 1
            boxes.append((x0, y0, x1, y1))

        for i in range(len(boxes)):
            ax0, ay0, ax1, ay1 = boxes[i]
            for j in range(i + 1, len(boxes)):
                bx0, by0, bx1, by1 = boxes[j]
                ix = min(ax1, bx1) - max(ax0, bx0)
                iy = min(ay1, by1) - max(ay0, by0)
                if ix > _OVERLAP_MIN_PT and iy > _OVERLAP_MIN_PT:
                    overlapping += 1
    return clipped, overlapping


def _check_sparse_last_page(doc: pymupdf.Document, page_count: int) -> tuple[bool, float]:
    if page_count <= 1:
        return False, 1.0
    last_page = doc[page_count - 1]
    usable_h = max(float(last_page.rect.height) - 80.0, 100.0)
    last_blocks = last_page.get_text("blocks")  # type: ignore[no-untyped-call]
    ys = [
        (float(blk[1]), float(blk[3]))
        for blk in last_blocks
        if int(blk[6]) == 0 and str(blk[4]).strip()
    ]
    if not ys:
        return True, 0.0
    span = max(y1 for _, y1 in ys) - min(y0 for y0, _ in ys)
    ratio = min(max(span / usable_h, 0.0), 1.0)
    return ratio < 0.15, ratio


def _classify_findings(
    *,
    page_count: int,
    dimensions_ok: bool,
    selectable_text: bool,
    recall: float,
    missing_headings: list[str],
    fonts_ok: bool,
    images_count: int,
    plain_text_order_ok: bool,
    clipped_count: int,
    overlapping_count: int,
    sparse_last: bool,
    last_fill: float,
) -> tuple[list[str], list[str]]:
    error_checks: list[tuple[bool, str]] = [
        (
            page_count > 1,
            f"Resume spans {page_count} pages; strict single-page layout requires 1 page. "
            "Tighten summary, projects, or older bullets in Rewrite.",
        ),
        (not dimensions_ok, "PDF page dimensions do not match requested page size."),
        (not selectable_text, "Generated PDF has no selectable text."),
        (
            recall < 0.95,
            f"Text completeness recall is {recall * 100:.1f}% (minimum required is 95.0%).",
        ),
        (not fonts_ok, "No embedded fonts detected in generated PDF."),
        (
            images_count > 0,
            f"Detected {images_count} embedded graphic/image object(s); "
            "graphics are disallowed in strict ATS resumes.",
        ),
        (
            clipped_count > 0,
            f"Detected {clipped_count} text block(s) extending past safe page bounds.",
        ),
        (overlapping_count > 0, f"Detected {overlapping_count} overlapping text block pair(s)."),
    ]
    errors = [msg for failed, msg in error_checks if failed]

    warning_checks: list[tuple[bool, str]] = [
        (bool(missing_headings), f"Missing section headings: {', '.join(missing_headings)}"),
        (
            not plain_text_order_ok,
            "Plain-text copy/paste reading order places a section heading before contact name.",
        ),
        (
            sparse_last,
            f"Final page contains sparse overflow ({last_fill * 100:.0f}% vertical fill); "
            "consider tightening bullets to fit cleanly.",
        ),
    ]
    warnings = [msg for warned, msg in warning_checks if warned]
    return warnings, errors
