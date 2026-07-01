from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document
from PIL import Image, UnidentifiedImageError

from app.core.schemas import ImageAsset, IngestionBundle, SourceChunk


SUPPORTED_SUFFIXES = {".txt", ".md", ".docx", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}


class IngestionError(ValueError):
    """Raised when an input cannot be processed safely."""


@dataclass(frozen=True)
class UploadData:
    filename: str
    content_type: str
    data: bytes


def _sanitize(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            return _sanitize(data.decode(encoding))
        except UnicodeDecodeError:
            continue
    raise IngestionError("Unable to decode text file as UTF-8, GB18030, or UTF-16.")


def _split_text(text: str, max_chars: int = 1800) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for start in range(0, len(paragraph), max_chars):
                chunks.append(paragraph[start : start + max_chars])
            continue
        candidate = f"{current}\n\n{paragraph}".strip()
        if len(candidate) > max_chars and current:
            chunks.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or ([text[:max_chars]] if text else [])


def _image_to_asset(
    data: bytes,
    source_id: str,
    filename: str,
    location: str,
    ref: str,
) -> ImageAsset:
    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail((2048, 2048))
            output = BytesIO()
            image.save(output, format="JPEG", quality=88, optimize=True)
    except (UnidentifiedImageError, OSError) as exc:
        raise IngestionError(f"Invalid image {filename}: {exc}") from exc
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return ImageAsset(
        ref=ref,
        source_id=source_id,
        filename=filename,
        location=location,
        mime_type="image/jpeg",
        data_url=f"data:image/jpeg;base64,{encoded}",
        confidence=0.7,
    )


def _read_docx(upload: UploadData, source_id: str) -> list[SourceChunk]:
    try:
        document = Document(BytesIO(upload.data))
    except Exception as exc:
        raise IngestionError(f"Unable to read Word file {upload.filename}: {exc}") from exc

    chunks: list[SourceChunk] = []
    index = 1
    for paragraph_no, paragraph in enumerate(document.paragraphs, start=1):
        text = _sanitize(paragraph.text)
        if not text:
            continue
        chunks.append(
            SourceChunk(
                ref=f"{source_id}-P{index}",
                source_id=source_id,
                filename=upload.filename,
                location=f"paragraph {paragraph_no}",
                text=text,
                extraction_method="docx_paragraph",
                confidence=0.98,
            )
        )
        index += 1

    for table_no, table in enumerate(document.tables, start=1):
        for row_no, row in enumerate(table.rows, start=1):
            text = _sanitize(" | ".join(cell.text for cell in row.cells))
            if not text:
                continue
            chunks.append(
                SourceChunk(
                    ref=f"{source_id}-P{index}",
                    source_id=source_id,
                    filename=upload.filename,
                    location=f"table {table_no}, row {row_no}",
                    text=text,
                    extraction_method="docx_table",
                    confidence=0.96,
                )
            )
            index += 1
    return chunks


def _read_pdf(
    upload: UploadData,
    source_id: str,
    max_pages: int,
    max_scanned_pages: int,
) -> tuple[list[SourceChunk], list[ImageAsset], list[str]]:
    try:
        document = pymupdf.open(stream=upload.data, filetype="pdf")
    except Exception as exc:
        raise IngestionError(f"Unable to read PDF {upload.filename}: {exc}") from exc

    chunks: list[SourceChunk] = []
    images: list[ImageAsset] = []
    warnings: list[str] = []
    page_limit = min(document.page_count, max_pages)
    if document.page_count > max_pages:
        warnings.append(f"{upload.filename}: only the first {max_pages} pages were processed.")

    scanned_count = 0
    for page_index in range(page_limit):
        page = document.load_page(page_index)
        text = _sanitize(page.get_text("text", sort=True))
        if len(text) >= 30:
            for chunk_index, chunk in enumerate(_split_text(text), start=1):
                chunks.append(
                    SourceChunk(
                        ref=f"{source_id}-P{page_index + 1}-C{chunk_index}",
                        source_id=source_id,
                        filename=upload.filename,
                        location=f"page {page_index + 1}",
                        text=chunk,
                        extraction_method="pdf_text_sorted",
                        confidence=0.95,
                    )
                )
            continue

        if scanned_count >= max_scanned_pages:
            warnings.append(
                f"{upload.filename}: scanned page {page_index + 1} was skipped because the image limit was reached."
            )
            continue
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.7, 1.7), alpha=False)
        image_data = pixmap.tobytes("png")
        ref = f"{source_id}-I{page_index + 1}"
        images.append(
            _image_to_asset(
                image_data,
                source_id,
                upload.filename,
                f"scanned page {page_index + 1}",
                ref,
            )
        )
        scanned_count += 1
    document.close()
    return chunks, images, warnings


def ingest_sources(
    uploads: list[UploadData],
    pasted_text: str = "",
    *,
    max_file_mb: int = 20,
    max_files: int = 10,
    max_pages: int = 50,
    max_scanned_pages: int = 6,
    max_source_chars: int = 80000,
) -> IngestionBundle:
    if len(uploads) > max_files:
        raise IngestionError(f"At most {max_files} files may be uploaded at once.")

    bundle = IngestionBundle()
    for source_number, upload in enumerate(uploads, start=1):
        source_id = f"S{source_number}"
        suffix = Path(upload.filename).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise IngestionError(f"Unsupported file type: {upload.filename}")
        if not upload.data:
            raise IngestionError(f"File is empty: {upload.filename}")
        if len(upload.data) > max_file_mb * 1024 * 1024:
            raise IngestionError(f"{upload.filename} exceeds the {max_file_mb} MB limit.")

        if suffix in {".txt", ".md"}:
            text = _decode_text(upload.data)
            for index, chunk in enumerate(_split_text(text), start=1):
                bundle.chunks.append(
                    SourceChunk(
                        ref=f"{source_id}-P{index}",
                        source_id=source_id,
                        filename=upload.filename,
                        location=f"text chunk {index}",
                        text=chunk,
                        extraction_method="plain_text",
                        confidence=0.99,
                    )
                )
        elif suffix == ".docx":
            bundle.chunks.extend(_read_docx(upload, source_id))
        elif suffix == ".pdf":
            chunks, images, warnings = _read_pdf(
                upload, source_id, max_pages, max_scanned_pages
            )
            bundle.chunks.extend(chunks)
            bundle.images.extend(images)
            bundle.warnings.extend(warnings)
        else:
            bundle.images.append(
                _image_to_asset(
                    upload.data,
                    source_id,
                    upload.filename,
                    "image",
                    f"{source_id}-I1",
                )
            )

    pasted_text = _sanitize(pasted_text)
    if pasted_text:
        source_id = "USER"
        for index, chunk in enumerate(_split_text(pasted_text), start=1):
            bundle.chunks.append(
                SourceChunk(
                    ref=f"{source_id}-P{index}",
                    source_id=source_id,
                    filename="pasted_text",
                    location=f"text chunk {index}",
                    text=chunk,
                    extraction_method="user_text",
                    confidence=0.9,
                )
            )

    total_chars = 0
    retained: list[SourceChunk] = []
    for chunk in bundle.chunks:
        if total_chars + len(chunk.text) > max_source_chars:
            bundle.warnings.append(
                f"Source text was truncated at {max_source_chars} characters to control context size."
            )
            break
        retained.append(chunk)
        total_chars += len(chunk.text)
    bundle.chunks = retained

    if not bundle.chunks and not bundle.images:
        raise IngestionError("No usable source content was provided.")
    return bundle
