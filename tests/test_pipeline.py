from io import BytesIO

from docx import Document

from app.agents.pipeline import NewsroomAgent
from app.core.schemas import OutputLanguage, TaskType, WritingTask
from app.export.renderers import result_to_docx_bytes, result_to_json_bytes, result_to_markdown
from app.ingestion.readers import UploadData, ingest_sources
from app.llm.client import DemoModelClient


SOURCE = (
    "The transport agency issued a notice on June 30. "
    "The new line will begin a passenger trial on July 5."
)


def test_demo_pipeline_returns_all_required_sections() -> None:
    bundle = ingest_sources([UploadData("notice.txt", "text/plain", SOURCE.encode())])
    task = WritingTask(
        task_type=TaskType.NEW,
        output_language=OutputLanguage.BILINGUAL,
        requirements="Write a neutral bilingual news report.",
    )
    result = NewsroomAgent(DemoModelClient(), max_revision_rounds=1).run(task, bundle)
    assert {article.language for article in result.articles} == {"zh", "en"}
    assert result.analysis.evidence
    assert result.plan.outline
    assert result.review.status == "needs_review"
    assert result.source_ledger[0].ref == "S1-P1"
    assert "Analysis / 分析" in result_to_markdown(result)
    assert result_to_json_bytes(result).startswith(b"{")

    document = Document(BytesIO(result_to_docx_bytes(result)))
    assert any("Analysis" in paragraph.text for paragraph in document.paragraphs)


def test_revision_task_requires_and_returns_change_log() -> None:
    bundle = ingest_sources([UploadData("notice.txt", "text/plain", SOURCE.encode())])
    task = WritingTask(
        task_type=TaskType.REVISE,
        output_language=OutputLanguage.EN,
        requirements="Remove unsupported certainty.",
        original_text="This project will certainly solve every transport problem.",
    )
    result = NewsroomAgent(DemoModelClient(), max_revision_rounds=0).run(task, bundle)
    assert len(result.articles) == 1
    assert result.changes
    assert result.changes[0].before.startswith("This project")
