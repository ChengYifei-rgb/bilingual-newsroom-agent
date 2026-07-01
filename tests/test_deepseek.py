from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.agents.pipeline import NewsroomAgent
from app.core.schemas import AnalysisBrief, WritingTask
from app.ingestion.readers import UploadData, ingest_sources
from app.llm.client import DemoModelClient, OpenAICompatibleClient


def test_deepseek_v4_pro_configuration_is_sent(monkeypatch) -> None:
    captured = {}

    def fake_post(url, *, json, headers, timeout):
        captured.update(url=url, body=json, headers=headers, timeout=timeout)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"summary":"ok","timeline":[],"key_entities":[],"evidence":[],"conflicts":[],"gaps":[],"source_quality_notes":[]}'
                        }
                    }
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    client = OpenAICompatibleClient(
        base_url="https://api.deepseek.com",
        model="deepseek-v4-pro",
        api_key="test-key",
        supports_images=False,
        mode="deepseek-v4-pro",
        extra_body={
            "thinking": {"type": "enabled"},
            "reasoning_effort": "high",
        },
    )
    result = client.generate(
        stage="analysis",
        system="Return JSON",
        payload={"sources": []},
        response_model=AnalysisBrief,
    )
    assert result.summary == "ok"
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["body"]["model"] == "deepseek-v4-pro"
    assert captured["body"]["thinking"] == {"type": "enabled"}
    assert captured["body"]["reasoning_effort"] == "high"
    assert captured["headers"]["Authorization"] == "Bearer test-key"


def test_text_only_writer_requires_separate_vision_client() -> None:
    image = Image.new("RGB", (32, 32), "white")
    output = BytesIO()
    image.save(output, format="PNG")
    bundle = ingest_sources([UploadData("photo.png", "image/png", output.getvalue())])
    text_only = OpenAICompatibleClient(
        base_url="https://api.deepseek.com",
        model="deepseek-v4-pro",
        supports_images=False,
    )
    with pytest.raises(ValueError, match="vision-capable"):
        NewsroomAgent(text_only).run(
            WritingTask(requirements="Write a captioned news brief."), bundle
        )


def test_separate_vision_client_allows_image_workflow() -> None:
    class TextOnlyDemo(DemoModelClient):
        supports_images = False
        mode = "deepseek-demo"

    image = Image.new("RGB", (32, 32), "white")
    output = BytesIO()
    image.save(output, format="PNG")
    bundle = ingest_sources([UploadData("photo.png", "image/png", output.getvalue())])
    result = NewsroomAgent(
        TextOnlyDemo(),
        max_revision_rounds=0,
        vision_client=DemoModelClient(),
    ).run(WritingTask(requirements="Write a cautious image brief."), bundle)
    assert result.review.status == "needs_review"
    assert "vision=offline-demo" in result.model_mode
