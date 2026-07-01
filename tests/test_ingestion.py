from io import BytesIO

import pymupdf
import pytest
from docx import Document
from PIL import Image

from app.ingestion.readers import IngestionError, UploadData, ingest_sources


def test_plain_text_and_pasted_text_are_traced() -> None:
    bundle = ingest_sources(
        [UploadData("source.txt", "text/plain", "消息于周一发布。".encode("utf-8"))],
        "补充资料显示试运行持续一周。",
    )
    assert [chunk.ref for chunk in bundle.chunks] == ["S1-P1", "USER-P1"]
    assert bundle.chunks[0].confidence == 0.99


def test_docx_paragraphs_and_tables_are_extracted() -> None:
    document = Document()
    document.add_paragraph("A confirmed paragraph.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Date"
    table.cell(0, 1).text = "2026-07-01"
    output = BytesIO()
    document.save(output)

    bundle = ingest_sources(
        [
            UploadData(
                "source.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                output.getvalue(),
            )
        ]
    )
    methods = {chunk.extraction_method for chunk in bundle.chunks}
    assert methods == {"docx_paragraph", "docx_table"}
    assert all(chunk.filename == "source.docx" for chunk in bundle.chunks)


def test_pdf_text_and_scanned_page_are_supported() -> None:
    document = pymupdf.open()
    text_page = document.new_page()
    text_page.insert_text((72, 72), "Official notice issued on July 1, 2026. " * 2)
    document.new_page()
    data = document.tobytes()
    document.close()

    bundle = ingest_sources([UploadData("notice.pdf", "application/pdf", data)])
    assert any(chunk.extraction_method == "pdf_text_sorted" for chunk in bundle.chunks)
    assert len(bundle.images) == 1
    assert bundle.images[0].ref == "S1-I2"


def test_image_is_validated_and_metadata_is_removed() -> None:
    image = Image.new("RGB", (120, 80), color="white")
    output = BytesIO()
    image.save(output, format="PNG")
    bundle = ingest_sources([UploadData("photo.png", "image/png", output.getvalue())])
    assert len(bundle.images) == 1
    assert bundle.images[0].data_url.startswith("data:image/jpeg;base64,")


def test_unsupported_and_oversized_files_are_rejected() -> None:
    with pytest.raises(IngestionError, match="Unsupported"):
        ingest_sources([UploadData("data.exe", "application/octet-stream", b"hello")])
    with pytest.raises(IngestionError, match="exceeds"):
        ingest_sources([UploadData("large.txt", "text/plain", b"x" * 2048)], max_file_mb=0)
