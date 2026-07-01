from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from app.core.schemas import (
    AnalysisBrief,
    ArticleVersion,
    ChangeRecord,
    DraftPackage,
    EvidenceItem,
    OutlineSection,
    ReviewIssue,
    ReviewReport,
    RevisionPackage,
    WritingPlan,
)


T = TypeVar("T", bound=BaseModel)


class ModelClientError(RuntimeError):
    """Raised for provider or structured response failures."""


class StructuredModelClient(ABC):
    mode = "unknown"
    supports_images = False

    @abstractmethod
    def generate(
        self,
        *,
        stage: str,
        system: str,
        payload: dict[str, Any],
        response_model: type[T],
        image_data_urls: list[str] | None = None,
        temperature: float = 0.1,
    ) -> T:
        raise NotImplementedError


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ModelClientError("The model did not return a JSON object.")
    return text[start : end + 1]


class OpenAICompatibleClient(StructuredModelClient):
    mode = "openai-compatible"
    supports_images = True

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 120,
        supports_images: bool = True,
        mode: str = "openai-compatible",
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        if not base_url.strip() or not model.strip():
            raise ValueError("Base URL and model name are required.")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.supports_images = supports_images
        self.mode = mode
        allowed_extra = {"thinking", "reasoning_effort", "max_tokens"}
        self.extra_body = {
            key: value
            for key, value in (extra_body or {}).items()
            if key in allowed_extra
        }

    def _request(self, body: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            json=body,
            headers=headers,
            timeout=self.timeout_seconds,
        )
        if response.status_code == 400 and "response_format" in body:
            fallback = dict(body)
            fallback.pop("response_format", None)
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                json=fallback,
                headers=headers,
                timeout=self.timeout_seconds,
            )
        return response

    def generate(
        self,
        *,
        stage: str,
        system: str,
        payload: dict[str, Any],
        response_model: type[T],
        image_data_urls: list[str] | None = None,
        temperature: float = 0.1,
    ) -> T:
        schema = response_model.model_json_schema()
        user_text = json.dumps(
            {
                "stage": stage,
                "input": payload,
                "required_output_json_schema": schema,
            },
            ensure_ascii=False,
        )
        if image_data_urls:
            content: str | list[dict[str, Any]] = [
                {"type": "text", "text": user_text},
                *[
                    {
                        "type": "image_url",
                        "image_url": {"url": data_url, "detail": "high"},
                    }
                    for data_url in image_data_urls
                ],
            ]
        else:
            content = user_text

        body: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "response_format": {"type": "json_object"},
        }
        body.update(self.extra_body)
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            response = self._request(body, headers)
            response.raise_for_status()
            content_value = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content_value, str):
                raise ModelClientError("Model response content was not text.")
            return response_model.model_validate_json(_extract_json(content_value))
        except (httpx.HTTPError, KeyError, ValueError, json.JSONDecodeError) as exc:
            raise ModelClientError(f"{stage} failed: {exc}") from exc


class DemoModelClient(StructuredModelClient):
    """Deterministic workflow demo. It is intentionally not publication quality."""

    mode = "offline-demo"
    supports_images = True

    def generate(
        self,
        *,
        stage: str,
        system: str,
        payload: dict[str, Any],
        response_model: type[T],
        image_data_urls: list[str] | None = None,
        temperature: float = 0.1,
    ) -> T:
        del system, image_data_urls, temperature
        if stage == "analysis":
            result = self._analysis(payload)
        elif stage == "planning":
            result = self._plan(payload)
        elif stage == "drafting":
            result = self._draft(payload)
        elif stage in {"review", "final_review"}:
            result = self._review(payload)
        elif stage == "revision":
            result = self._revision(payload)
        else:
            raise ModelClientError(f"Unsupported demo stage: {stage}")
        return response_model.model_validate(result.model_dump())

    def _analysis(self, payload: dict[str, Any]) -> AnalysisBrief:
        evidence: list[EvidenceItem] = []
        for index, source in enumerate(payload.get("sources", [])[:8], start=1):
            text = source.get("text", "").strip()
            if not text:
                continue
            first_sentence = re.split(r"(?<=[。！？.!?])", text)[0].strip()[:300]
            evidence.append(
                EvidenceItem(
                    evidence_id=f"E{index}",
                    claim=first_sentence,
                    source_refs=[source["ref"]],
                    confidence="medium",
                    fact_kind="context",
                )
            )
        if payload.get("image_refs"):
            evidence.append(
                EvidenceItem(
                    evidence_id=f"E{len(evidence) + 1}",
                    claim="One or more images were supplied but demo mode cannot verify their contents.",
                    source_refs=payload["image_refs"],
                    confidence="low",
                    fact_kind="visual",
                )
            )
        return AnalysisBrief(
            summary="Offline demo extracted candidate statements from the supplied sources.",
            evidence=evidence,
            gaps=["Demo mode does not perform semantic fact verification."],
            source_quality_notes=["Use a configured model before publication."],
        )

    def _plan(self, payload: dict[str, Any]) -> WritingPlan:
        evidence = payload.get("analysis", {}).get("evidence", [])
        return WritingPlan(
            angle="Present only the supplied information in a neutral order.",
            intended_tone="Plain, concise, and attributed.",
            outline=[
                OutlineSection(
                    heading="Lead",
                    purpose="State the central event without exaggeration.",
                    evidence_ids=[item["evidence_id"] for item in evidence[:2]],
                ),
                OutlineSection(
                    heading="Details",
                    purpose="Add confirmed details and remaining uncertainty.",
                    evidence_ids=[item["evidence_id"] for item in evidence[2:]],
                ),
            ],
            forbidden_claims=["Claims not present in the supplied evidence."],
        )

    def _draft(self, payload: dict[str, Any]) -> DraftPackage:
        task = payload["task"]
        evidence = payload["analysis"].get("evidence", [])
        languages = [task["output_language"]]
        if task["output_language"] == "bilingual":
            languages = ["zh", "en"]
        articles: list[ArticleVersion] = []
        for language in languages:
            paragraphs = []
            for item in evidence[:6]:
                refs = " ".join(f"[{ref}]" for ref in item.get("source_refs", []))
                paragraphs.append(f"{item['claim']} {refs}".strip())
            if language == "zh":
                title = task.get("title_hint") or "资料整理稿（演示模式）"
                subtitle = "本稿仅用于验证流程，不应直接发布"
            else:
                title = task.get("title_hint") or "Source Brief (Demo Mode)"
                subtitle = "Workflow demonstration only; not ready for publication"
            articles.append(
                ArticleVersion(
                    language=language,
                    title=title,
                    subtitle=subtitle,
                    body="\n\n".join(paragraphs) or "No extractable text was available.",
                )
            )
        changes: list[ChangeRecord] = []
        if task["task_type"] == "revise":
            changes.append(
                ChangeRecord(
                    location="full article",
                    before=task.get("original_text", "")[:300],
                    after=articles[0].body[:300],
                    category="source_alignment",
                    reason="Demo mode replaced unsupported wording with source excerpts.",
                    evidence_refs=[ref for item in evidence for ref in item.get("source_refs", [])][:5],
                )
            )
        return DraftPackage(articles=articles, changes=changes)

    def _review(self, payload: dict[str, Any]) -> ReviewReport:
        return ReviewReport(
            status="needs_review",
            evidence_coverage=payload.get("deterministic_coverage", 0),
            issues=[
                ReviewIssue(
                    severity="major",
                    category="other",
                    location="entire output",
                    description="Offline demo mode cannot perform semantic fact checking.",
                    suggested_fix="Configure a capable bilingual model and run the review again.",
                )
            ],
            uncertainties=["Image content and semantic source conflicts were not verified."],
            review_summary="The workflow completed in demo mode; human review is required.",
        )

    def _revision(self, payload: dict[str, Any]) -> RevisionPackage:
        articles = [ArticleVersion.model_validate(item) for item in payload["articles"]]
        return RevisionPackage(
            articles=articles,
            changes=[
                ChangeRecord(
                    location="entire output",
                    before="",
                    after="",
                    category="source_alignment",
                    reason="No automatic semantic revision was attempted in offline demo mode.",
                )
            ],
        )
