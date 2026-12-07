"""Document text extraction for PDF (PyMuPDF + pdfplumber + OCR), DOCX, TXT, and MD."""

import io
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
import pdfplumber
import pymupdf
import pytesseract  # type: ignore[import-untyped]
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image

from app.core.config import settings
from app.core.errors import AppError
from app.schemas.document import ProcessingMetadata

_OCR_MIN_ALNUM_CHARS = 50
_ROW_Y_TOLERANCE_PT = 3.5
_MAX_PDF_PAGE_DIM_PT = 2000.0
_MAX_OCR_PIXELS = 25_000_000


@dataclass(frozen=True)
class ExtractionResult:
    """Raw extracted text and processing diagnostics."""

    text: str
    extraction_method: str
    metadata: ProcessingMetadata


@dataclass(frozen=True)
class _TextLineBox:
    """Visual line box with normalized coordinates for reading-order reconstruction."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def extract_document_text(file_path: Path, extension: str) -> ExtractionResult:
    """Extract normalized plain text from a validated local resume file."""
    ext = extension.lower()
    if ext == ".pdf":
        result = _extract_pdf(file_path)
    elif ext == ".docx":
        result = _extract_docx(file_path)
    elif ext in {".txt", ".md"}:
        result = _extract_plain_text(file_path, ext)
    else:
        raise AppError(
            code="INVALID_FILE_TYPE",
            message=f"Unsupported file extension '{ext}'.",
            status_code=400,
        )

    cleaned = result.text.strip()
    if not cleaned:
        raise AppError(
            code="EMPTY_RESUME_CONTENT",
            message="No readable text could be extracted from the uploaded resume.",
            status_code=422,
        )
    if len(cleaned) > settings.max_extracted_chars:
        raise AppError(
            code="EXTRACTED_TEXT_TOO_LARGE",
            message=(
                f"Extracted text exceeds maximum allowed length of "
                f"{settings.max_extracted_chars} characters."
            ),
            status_code=413,
        )

    return ExtractionResult(
        text=cleaned,
        extraction_method=result.extraction_method,
        metadata=result.metadata.model_copy(update={"char_count": len(cleaned)}),
    )


def _extract_visual_lines_from_page(page: pymupdf.Page) -> list[_TextLineBox]:
    """Extract individual visual line boxes from PyMuPDF dict output."""
    text_dict = page.get_text("dict")  # type: ignore[no-untyped-call]
    lines: list[_TextLineBox] = []
    for block in text_dict.get("blocks", []):
        if int(block.get("type", 1)) != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            line_text = "".join(str(s.get("text", "")) for s in spans).strip()
            if not line_text:
                continue
            bbox = line.get("bbox")
            if not bbox or len(bbox) < 4:
                continue
            lines.append(
                _TextLineBox(
                    x0=float(bbox[0]),
                    y0=float(bbox[1]),
                    x1=float(bbox[2]),
                    y1=float(bbox[3]),
                    text=line_text,
                )
            )
    return lines


def _find_column_gutter(lines: list[_TextLineBox], page_width: float) -> float | None:
    """Detect the cleanest vertical gutter separating two columns or an asymmetric sidebar."""
    if page_width <= 0 or len(lines) < 4:
        return None

    narrow = [ln for ln in lines if (ln.x1 - ln.x0) <= page_width * 0.62]
    if len(narrow) < 4:
        return None

    mid_x = page_width / 2.0
    best_score: tuple[int, bool, float] | None = None
    best_split: float | None = None

    for step in range(24, 75, 2):
        split_x = page_width * (step / 100.0)
        left = [ln for ln in narrow if ln.x1 <= split_x + 4.0]
        right = [ln for ln in narrow if ln.x0 >= split_x - 4.0]
        if len(left) < 2 or len(right) < 2:
            continue
        left_top, left_bot = min(ln.y0 for ln in left), max(ln.y1 for ln in left)
        right_top, right_bot = min(ln.y0 for ln in right), max(ln.y1 for ln in right)
        overlap_top = max(left_top, right_top)
        overlap_bot = min(left_bot, right_bot)
        if overlap_bot <= overlap_top + 6.0:
            continue
        crossing = sum(
            1
            for ln in narrow
            if ln.x0 < split_x - 4.0
            and ln.x1 > split_x + 4.0
            and ln.y1 >= overlap_top - 4.0
            and ln.y0 <= overlap_bot + 4.0
        )
        top_mismatch = abs(left_top - right_top) > 25.0
        score = (crossing, top_mismatch, abs(split_x - mid_x))
        if best_score is None or score < best_score:
            best_score = score
            best_split = split_x

    if best_score is not None and best_score[0] > max(1, len(narrow) // 5):
        return None
    return best_split


def _join_visual_rows(lines: list[_TextLineBox]) -> list[str]:
    """Group horizontally aligned line fragments onto a single logical text row."""
    if not lines:
        return []
    ordered = sorted(lines, key=lambda ln: (round(ln.y0, 1), round(ln.x0, 1)))
    rows: list[list[_TextLineBox]] = []
    for ln in ordered:
        if rows and abs(ln.y0 - rows[-1][0].y0) <= _ROW_Y_TOLERANCE_PT:
            rows[-1].append(ln)
        else:
            rows.append([ln])

    merged_rows: list[str] = []
    for row in rows:
        row_sorted = sorted(row, key=lambda ln: ln.x0)
        if len(row_sorted) == 1:
            merged_rows.append(row_sorted[0].text)
        else:
            merged_rows.append(" | ".join(item.text for item in row_sorted))
    return merged_rows


def _sort_pdf_blocks_column_aware(blocks: list[tuple[Any, ...]], page_width: float) -> list[str]:
    """Backward-compatible block sorter preserving column order on synthetic block lists."""
    lines = [
        _TextLineBox(
            x0=float(b[0]),
            y0=float(b[1]),
            x1=float(b[2]),
            y1=float(b[3]),
            text=str(b[4]).strip(),
        )
        for b in blocks
        if len(b) >= 7 and int(b[6]) == 0 and str(b[4]).strip()
    ]
    return _order_visual_lines(lines, page_width)


def _order_visual_lines(lines: list[_TextLineBox], page_width: float) -> list[str]:
    """Order PDF visual lines reading top headers, then left column, then right column."""
    if not lines:
        return []

    gutter = _find_column_gutter(lines, page_width)
    if gutter is None:
        return _join_visual_rows(lines)

    left_lines: list[_TextLineBox] = []
    right_lines: list[_TextLineBox] = []
    spanning_lines: list[_TextLineBox] = []

    for ln in lines:
        if ln.x1 <= gutter + 4.0:
            left_lines.append(ln)
        elif ln.x0 >= gutter - 4.0:
            right_lines.append(ln)
        else:
            spanning_lines.append(ln)

    col_start_y = min(min(ln.y0 for ln in left_lines), min(ln.y0 for ln in right_lines))
    headers = [ln for ln in spanning_lines if ln.y1 <= col_start_y + 6.0]
    other_spanning = [ln for ln in spanning_lines if ln.y1 > col_start_y + 6.0]

    return [
        *_join_visual_rows(headers),
        *_join_visual_rows(left_lines),
        *_join_visual_rows(right_lines),
        *_join_visual_rows(other_spanning),
    ]


def _extract_pdf_links(page: pymupdf.Page, page_text: str) -> list[str]:
    """Recover embedded PDF hyperlinks (LinkedIn/GitHub/email) omitted from plain text."""
    lower_text = page_text.lower()
    recovered: list[str] = []
    seen: set[str] = set()
    try:
        links = page.get_links()
    except Exception:
        return []

    for link in links:
        uri = str(link.get("uri") or "").strip()
        if not uri:
            continue
        cleaned = uri[7:].strip() if uri.lower().startswith("mailto:") else uri
        lower_uri = cleaned.lower()
        if not cleaned or lower_uri in seen:
            continue
        if not (lower_uri.startswith(("http://", "https://")) or "@" in cleaned):
            continue
        if lower_uri not in lower_text:
            seen.add(lower_uri)
            recovered.append(cleaned)
    return recovered


def _extract_page_with_pdfplumber(file_path: Path, page_index: int) -> str:
    """Fallback single-page extraction via pdfplumber for custom-font or gridded PDFs."""
    try:
        with pdfplumber.open(file_path) as plumber_doc:
            if page_index >= len(plumber_doc.pages):
                return ""
            page = plumber_doc.pages[page_index]
            chunks: list[str] = []
            text = (page.extract_text(layout=False) or "").strip()
            if text:
                chunks.append(text)
            for table in page.extract_tables() or []:
                for row in table:
                    cells = [str(cell).strip() for cell in row if cell and str(cell).strip()]
                    if cells:
                        row_str = " | ".join(cells)
                        if row_str not in text:
                            chunks.append(row_str)
            return "\n".join(chunks).strip()
    except Exception:
        return ""


def _default_tesseract_candidates(sys_platform: str) -> list[Path]:
    """Return standard OS-specific Tesseract install locations."""
    if sys_platform.startswith("win"):
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
            / "Tesseract-OCR"
            / "tesseract.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
            / "Tesseract-OCR"
            / "tesseract.exe",
        ]
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(
                Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe"
            )
        return candidates
    if sys_platform == "darwin":
        return [
            Path("/opt/homebrew/bin/tesseract"),
            Path("/usr/local/bin/tesseract"),
            Path("/opt/local/bin/tesseract"),
        ]
    return []


def resolve_tesseract_cmd(
    cmd: str | None = None,
    *,
    platform: str | None = None,
) -> str | None:
    """Resolve Tesseract executable path across Linux, macOS, and Windows."""
    target = cmd or settings.tesseract_cmd
    found = shutil.which(target)
    if found:
        return found

    target_path = Path(target)
    if target_path.is_file():
        return str(target_path)

    if Path(target).name in {"tesseract", "tesseract.exe"}:
        sys_platform = platform or sys.platform
        for candidate in _default_tesseract_candidates(sys_platform):
            if candidate.is_file():
                return str(candidate)
    return None


def _run_ocr_on_page(page: pymupdf.Page) -> str:
    """Rasterize a PDF page at 300 DPI and run Tesseract OCR."""
    tesseract_bin = resolve_tesseract_cmd()
    if tesseract_bin is None:
        raise AppError(
            code="OCR_UNAVAILABLE",
            message=(
                "This PDF appears to be scanned/image-based, "
                "but Tesseract OCR is not installed or available in PATH."
            ),
            status_code=503,
            retryable=False,
        )
    pytesseract.pytesseract.tesseract_cmd = tesseract_bin
    scale = 300.0 / 72.0
    est_pixels = max(page.rect.width * scale, 1.0) * max(page.rect.height * scale, 1.0)
    if est_pixels > _MAX_OCR_PIXELS:
        scale *= (_MAX_OCR_PIXELS / est_pixels) ** 0.5
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))  # type: ignore[no-untyped-call]
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))  # type: ignore[no-untyped-call]
    try:
        return str(pytesseract.image_to_string(image, lang="eng")).strip()
    except Exception as exc:
        raise AppError(
            code="OCR_FAILED",
            message="Tesseract OCR failed while reading a scanned PDF page.",
            status_code=500,
            retryable=False,
        ) from exc


def _resolve_pdf_extraction_method(page_sources: dict[str, str], ocr_pages: list[int]) -> str:
    sources = set(page_sources.values())
    if ocr_pages and len(ocr_pages) == len(page_sources):
        return "ocr"
    if ocr_pages:
        return "pymupdf+ocr"
    if sources == {"pdfplumber"}:
        return "pdfplumber"
    if "pdfplumber" in sources:
        return "pymupdf+pdfplumber"
    return "pymupdf"


def _extract_single_pdf_page(
    *,
    file_path: Path,
    page: pymupdf.Page,
    idx: int,
    warnings: list[str],
    ocr_pages: list[int],
    page_sources: dict[str, str],
) -> str:
    page_num = idx + 1
    visual_lines = _extract_visual_lines_from_page(page)
    ordered_chunks = _order_visual_lines(visual_lines, float(page.rect.width))
    embedded_text = "\n".join(ordered_chunks).strip()
    alnum_count = sum(1 for ch in embedded_text if ch.isalnum())

    if alnum_count < _OCR_MIN_ALNUM_CHARS:
        plumber_text = _extract_page_with_pdfplumber(file_path, idx)
        if sum(1 for ch in plumber_text if ch.isalnum()) >= _OCR_MIN_ALNUM_CHARS:
            embedded_text = plumber_text
            page_sources[str(page_num)] = "pdfplumber"
        else:
            ocr_text = _run_ocr_on_page(page)
            ocr_pages.append(page_num)
            page_sources[str(page_num)] = "ocr"
            if not ocr_text:
                warnings.append(f"OCR extracted no readable text on page {page_num}.")
            embedded_text = ocr_text
    else:
        page_sources[str(page_num)] = "text"

    hidden_links = _extract_pdf_links(page, embedded_text)
    if hidden_links:
        embedded_text = f"{embedded_text}\n" + " | ".join(hidden_links)
    return embedded_text.strip()


def _extract_pdf(file_path: Path) -> ExtractionResult:
    try:
        doc = pymupdf.open(file_path)  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise AppError(
            code="CORRUPTED_FILE",
            message="Uploaded PDF is corrupted or cannot be opened.",
            status_code=400,
        ) from exc

    try:
        if doc.needs_pass:
            raise AppError(
                code="PASSWORD_PROTECTED_PDF",
                message="Password-protected PDFs are not supported. Upload an unlocked PDF.",
                status_code=400,
            )

        page_count = len(doc)
        if page_count == 0:
            raise AppError(
                code="EMPTY_RESUME_CONTENT",
                message="Uploaded PDF contains zero pages.",
                status_code=422,
            )
        if page_count > settings.max_upload_pages:
            raise AppError(
                code="PAGE_LIMIT_EXCEEDED",
                message=f"Uploaded PDF exceeds maximum limit of {settings.max_upload_pages} pages.",
                status_code=400,
            )

        page_texts: list[str] = []
        ocr_pages: list[int] = []
        page_sources: dict[str, str] = {}
        warnings: list[str] = []

        for idx in range(page_count):
            rect = doc[idx].rect
            if (
                rect.width <= 0
                or rect.height <= 0
                or rect.width > _MAX_PDF_PAGE_DIM_PT
                or rect.height > _MAX_PDF_PAGE_DIM_PT
            ):
                raise AppError(
                    code="INVALID_PDF_DIMENSIONS",
                    message="Uploaded PDF page dimensions exceed allowed limits.",
                    status_code=400,
                    retryable=False,
                )
            text = _extract_single_pdf_page(
                file_path=file_path,
                page=doc[idx],
                idx=idx,
                warnings=warnings,
                ocr_pages=ocr_pages,
                page_sources=page_sources,
            )
            page_texts.append(text)

        method = _resolve_pdf_extraction_method(page_sources, ocr_pages)
        metadata = ProcessingMetadata(
            page_count=page_count,
            ocr_pages=ocr_pages,
            page_sources=page_sources,
            extraction_method=method,
            warnings=warnings,
        )
        return ExtractionResult(
            text="\n\n".join(t for t in page_texts if t),
            extraction_method=method,
            metadata=metadata,
        )
    finally:
        doc.close()  # type: ignore[no-untyped-call]


def _extract_docx_header_lines(document: Any) -> list[str]:
    """Collect unique text lines from DOCX page headers where resumes often store contacts."""
    seen: set[str] = set()
    lines: list[str] = []
    for section in document.sections:
        for hdr in (section.header, section.first_page_header, section.even_page_header):
            if hdr is None or hdr.is_linked_to_previous:
                continue
            for para in hdr.paragraphs:
                txt = para.text.strip()
                if txt and txt not in seen:
                    seen.add(txt)
                    lines.append(txt)
    return lines


def _extract_docx_table_chunks(table_el: Any, document: Any) -> list[str]:
    """Extract DOCX table rows cleanly without lxml CT_P itertext duplication."""
    table = Table(table_el, document)
    rows: list[list[list[str]]] = []
    for row in table.rows:
        row_cells: list[list[str]] = []
        for cell in row.cells:
            clean_paras = [p.text.strip() for p in cell.paragraphs if p.text and p.text.strip()]
            if not clean_paras:
                cell_txt = cell.text.strip()
                if cell_txt:
                    clean_paras = [cell_txt]
            if clean_paras:
                row_cells.append(clean_paras)
        if row_cells:
            rows.append(row_cells)

    if not rows:
        return []

    is_layout_grid = len(rows) <= 2 and any(
        len(cell_paras) >= 3 for row in rows for cell_paras in row
    )
    if is_layout_grid:
        return [para for row in rows for cell_paras in row for para in cell_paras]

    return [" | ".join(" ".join(cell_paras) for cell_paras in row) for row in rows]


def _extract_docx(file_path: Path) -> ExtractionResult:
    try:
        document = docx.Document(str(file_path))
    except Exception as exc:
        raise AppError(
            code="CORRUPTED_FILE",
            message="Uploaded DOCX could not be parsed.",
            status_code=400,
        ) from exc

    chunks: list[str] = _extract_docx_header_lines(document)
    for child in document.element.body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para_text = Paragraph(child, document).text.strip()
            if para_text:
                chunks.append(para_text)
        elif tag == "tbl":
            chunks.extend(_extract_docx_table_chunks(child, document))

    text = "\n".join(chunks).strip()
    return ExtractionResult(
        text=text,
        extraction_method="docx",
        metadata=ProcessingMetadata(
            page_count=1,
            page_sources={"1": "docx"},
            extraction_method="docx",
        ),
    )


def _extract_plain_text(file_path: Path, extension: str) -> ExtractionResult:
    raw = file_path.read_bytes()
    warnings: list[str] = []
    decoded: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = raw.decode(encoding)
            if encoding not in ("utf-8-sig", "utf-8"):
                warnings.append(f"Decoded text using fallback encoding {encoding}.")
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise AppError(
            code="CORRUPTED_FILE",
            message="Could not decode text file.",
            status_code=400,
        )

    method = "markdown" if extension == ".md" else "text"
    return ExtractionResult(
        text=decoded,
        extraction_method=method,
        metadata=ProcessingMetadata(
            page_count=1,
            page_sources={"1": method},
            extraction_method=method,
            warnings=warnings,
        ),
    )
