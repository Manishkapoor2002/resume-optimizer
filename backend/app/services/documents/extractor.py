"""Independent document text extraction for PDF (with OCR fallback), DOCX, TXT, and MD."""

import io
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
import pymupdf
import pytesseract  # type: ignore[import-untyped]
from PIL import Image

from app.core.config import settings
from app.core.errors import AppError
from app.schemas.document import ProcessingMetadata

_OCR_MIN_ALNUM_CHARS = 50


@dataclass(frozen=True)
class ExtractionResult:
    """Raw extracted text and processing diagnostics."""

    text: str
    extraction_method: str
    metadata: ProcessingMetadata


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


def _sort_pdf_blocks_column_aware(blocks: list[tuple[Any, ...]], page_width: float) -> list[str]:
    """Sort PyMuPDF text blocks preserving reading order across single- and two-column layouts."""
    text_blocks = [
        (float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4]).strip())
        for b in blocks
        if len(b) >= 7 and int(b[6]) == 0 and str(b[4]).strip()
    ]
    if not text_blocks:
        return []

    mid_x = page_width / 2.0
    margin_tol = page_width * 0.06
    left_blocks: list[tuple[float, float, float, float, str]] = []
    right_blocks: list[tuple[float, float, float, float, str]] = []
    spanning_blocks: list[tuple[float, float, float, float, str]] = []

    for blk in text_blocks:
        x0, _y0, x1, _y1, _txt = blk
        if x1 <= mid_x + margin_tol:
            left_blocks.append(blk)
        elif x0 >= mid_x - margin_tol:
            right_blocks.append(blk)
        else:
            spanning_blocks.append(blk)

    is_two_column = False
    if len(left_blocks) >= 2 and len(right_blocks) >= 2:
        left_top, left_bot = min(b[1] for b in left_blocks), max(b[3] for b in left_blocks)
        right_top, right_bot = min(b[1] for b in right_blocks), max(b[3] for b in right_blocks)
        # Confirm vertical overlap between left and right column blocks
        is_two_column = min(left_bot, right_bot) > max(left_top, right_top)

    if not is_two_column:
        ordered = sorted(text_blocks, key=lambda b: (round(b[1], 1), round(b[0], 1)))
        return [b[4] for b in ordered]

    col_start_y = min(min(b[1] for b in left_blocks), min(b[1] for b in right_blocks))
    headers = sorted(
        [b for b in spanning_blocks if b[3] <= col_start_y + 4.0],
        key=lambda b: (b[1], b[0]),
    )
    other_spanning = sorted(
        [b for b in spanning_blocks if b[3] > col_start_y + 4.0],
        key=lambda b: (b[1], b[0]),
    )
    left_sorted = sorted(left_blocks, key=lambda b: (b[1], b[0]))
    right_sorted = sorted(right_blocks, key=lambda b: (b[1], b[0]))

    return [b[4] for b in (*headers, *left_sorted, *right_sorted, *other_spanning)]


def _run_ocr_on_page(page: pymupdf.Page) -> str:
    """Rasterize a PDF page at 300 DPI and run Tesseract OCR."""
    if shutil.which(settings.tesseract_cmd) is None:
        raise AppError(
            code="OCR_UNAVAILABLE",
            message=(
                "This PDF appears to be scanned/image-based, "
                "but Tesseract OCR is not installed or available in PATH."
            ),
            status_code=503,
            retryable=False,
        )
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    pixmap = page.get_pixmap(dpi=300)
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
            page = doc[idx]
            page_num = idx + 1
            blocks = page.get_text("blocks")  # type: ignore[no-untyped-call]
            ordered_chunks = _sort_pdf_blocks_column_aware(blocks, float(page.rect.width))
            embedded_text = "\n".join(ordered_chunks).strip()
            alnum_count = sum(1 for ch in embedded_text if ch.isalnum())

            if alnum_count < _OCR_MIN_ALNUM_CHARS:
                ocr_text = _run_ocr_on_page(page)
                page_texts.append(ocr_text)
                ocr_pages.append(page_num)
                page_sources[str(page_num)] = "ocr"
                if not ocr_text:
                    warnings.append(f"OCR extracted no readable text on page {page_num}.")
            else:
                page_texts.append(embedded_text)
                page_sources[str(page_num)] = "text"

        method = (
            "ocr" if len(ocr_pages) == page_count else ("pymupdf+ocr" if ocr_pages else "pymupdf")
        )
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


def _extract_docx(file_path: Path) -> ExtractionResult:
    try:
        document = docx.Document(str(file_path))
    except Exception as exc:
        raise AppError(
            code="CORRUPTED_FILE",
            message="Uploaded DOCX could not be parsed.",
            status_code=400,
        ) from exc

    chunks: list[str] = []
    # Iterate body children in document order so paragraphs and tables retain sequence
    for child in document.element.body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para_text = "".join(child.itertext()).strip()
            if para_text:
                chunks.append(para_text)
        elif tag == "tbl":
            for row in child.findall(
                ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tr"
            ):
                cells: list[str] = []
                for cell in row.findall(
                    ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tc"
                ):
                    cell_text = " ".join(t.strip() for t in cell.itertext() if t and t.strip())
                    if cell_text:
                        cells.append(cell_text)
                if cells:
                    chunks.append(" | ".join(cells))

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
