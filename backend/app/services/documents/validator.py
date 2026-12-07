"""Strict file type, size, magic-byte, and DOCX archive validation."""

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import AppError

_EXTENSION_MIME_MAP: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}

_MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024  # 20 MB zip-bomb guard
_MAX_DOCX_ENTRIES = 250
_MAX_COMPRESSION_RATIO = 100
_UPLOAD_CHUNK_BYTES = 65_536


async def read_upload_bounded(file: UploadFile) -> bytes:
    """Read an uploaded file in bounded chunks, failing fast above max_file_size_mb."""
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_UPLOAD_CHUNK_BYTES):
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                code="FILE_TOO_LARGE",
                message=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
                status_code=413,
                details={"size_bytes": total, "max_bytes": max_bytes},
            )
        chunks.append(chunk)
    return b"".join(chunks)


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated file metadata ready for local persistence and extraction."""

    extension: str
    mime_type: str
    size_bytes: int


def validate_upload_bytes(filename: str, content: bytes) -> ValidatedUpload:
    """Validate uploaded extension, size, and magic-byte/archive integrity."""
    ext = Path(filename).suffix.lower()
    if ext not in settings.allowed_extensions or ext not in _EXTENSION_MIME_MAP:
        allowed = ", ".join(sorted(settings.allowed_extensions))
        raise AppError(
            code="INVALID_FILE_TYPE",
            message=f"Unsupported file type '{ext or 'unknown'}'. Allowed formats: {allowed}.",
            status_code=400,
        )

    size_bytes = len(content)
    if size_bytes == 0:
        raise AppError(
            code="EMPTY_FILE",
            message="Uploaded file is empty.",
            status_code=400,
        )

    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
            status_code=413,
            details={"size_bytes": size_bytes, "max_bytes": max_bytes},
        )

    if ext == ".pdf":
        _validate_pdf_magic(content)
    elif ext == ".docx":
        _validate_docx_archive(content)
    else:
        _validate_plain_text_bytes(content)

    return ValidatedUpload(
        extension=ext,
        mime_type=_EXTENSION_MIME_MAP[ext],
        size_bytes=size_bytes,
    )


def _validate_pdf_magic(content: bytes) -> None:
    if not content.lstrip()[:5] == b"%PDF-":
        raise AppError(
            code="MAGIC_BYTE_MISMATCH",
            message="File extension is .pdf, but file header does not match a valid PDF document.",
            status_code=400,
        )


def _validate_docx_archive(content: bytes) -> None:
    if not content.startswith(b"PK\x03\x04"):
        raise AppError(
            code="MAGIC_BYTE_MISMATCH",
            message="File extension is .docx, but file is not a valid ZIP/DOCX archive.",
            status_code=400,
        )
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            infos = zf.infolist()
            if len(infos) > _MAX_DOCX_ENTRIES:
                raise AppError(
                    code="UNSAFE_ARCHIVE",
                    message="DOCX archive entry count exceeds safety limits.",
                    status_code=400,
                )
            names = set()
            total_uncompressed = 0
            for info in infos:
                if info.filename.startswith("/") or ".." in Path(info.filename).parts:
                    raise AppError(
                        code="UNSAFE_ARCHIVE",
                        message="DOCX archive contains unsafe entry paths.",
                        status_code=400,
                    )
                names.add(info.filename)
                total_uncompressed += max(0, info.file_size)

            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise AppError(
                    code="CORRUPTED_FILE",
                    message="Archive is missing required DOCX document structure.",
                    status_code=400,
                )
            ratio_limit = max(len(content) * _MAX_COMPRESSION_RATIO, 1024 * 1024)
            if (
                total_uncompressed > _MAX_DOCX_UNCOMPRESSED_BYTES
                or total_uncompressed > ratio_limit
            ):
                raise AppError(
                    code="UNSAFE_ARCHIVE",
                    message="DOCX uncompressed contents exceed safety limits.",
                    status_code=400,
                )
    except zipfile.BadZipFile as exc:
        raise AppError(
            code="CORRUPTED_FILE",
            message="Uploaded DOCX archive is corrupted or unreadable.",
            status_code=400,
        ) from exc


def _validate_plain_text_bytes(content: bytes) -> None:
    if b"\x00" in content:
        raise AppError(
            code="MAGIC_BYTE_MISMATCH",
            message="Binary bytes detected in a plain-text/Markdown file.",
            status_code=400,
        )
