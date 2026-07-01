from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class TaskType(str, Enum):
    NEW = "new"
    REVISE = "revise"


class OutputLanguage(str, Enum):
    ZH = "zh"
    EN = "en"
    BILINGUAL = "bilingual"


class WritingTask(BaseModel):
    task_type: TaskType = TaskType.NEW
    output_language: OutputLanguage = OutputLanguage.ZH
    genre: str = Field(default="news_report", min_length=2, max_length=80)
    audience: str = Field(default="general public", min_length=2, max_length=200)
    target_length: int = Field(default=800, ge=150, le=5000)
    requirements: str = Field(min_length=2, max_length=5000)
    title_hint: str = Field(default="", max_length=200)
    original_text: str = Field(default="", max_length=50000)

    @model_validator(mode="after")
    def require_original_for_revision(self) -> "WritingTask":
        if self.task_type == TaskType.REVISE and not self.original_text.strip():
            raise ValueError("Revision tasks require the original text.")
        return self


class SourceChunk(BaseModel):
    ref: str
    source_id: str
    filename: str
    location: str
    text: str
    extraction_method: str
    confidence: float = Field(ge=0, le=1)


class ImageAsset(BaseModel):
    ref: str
    source_id: str
    filename: str
    location: str
    mime_type: str
    data_url: str
    confidence: float = Field(default=0.7, ge=0, le=1)


class IngestionBundle(BaseModel):
    chunks: list[SourceChunk] = Field(default_factory=list)
    images: list[ImageAsset] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    evidence_id: str
    claim: str
    source_refs: list[str]
    confidence: Literal["high", "medium", "low"]
    fact_kind: Literal[
        "event", "person", "organization", "date", "number", "quote", "context", "visual"
    ] = "event"
    conflict_note: str = ""


class AnalysisBrief(BaseModel):
    summary: str
    timeline: list[str] = Field(default_factory=list)
    key_entities: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    source_quality_notes: list[str] = Field(default_factory=list)


class OutlineSection(BaseModel):
    heading: str
    purpose: str
    evidence_ids: list[str] = Field(default_factory=list)


class WritingPlan(BaseModel):
    angle: str
    intended_tone: str
    outline: list[OutlineSection]
    required_attributions: list[str] = Field(default_factory=list)
    forbidden_claims: list[str] = Field(default_factory=list)
    language_notes: list[str] = Field(default_factory=list)


class ArticleVersion(BaseModel):
    language: Literal["zh", "en"]
    title: str
    subtitle: str = ""
    body: str


class ChangeRecord(BaseModel):
    location: str
    before: str
    after: str
    category: Literal[
        "factual_accuracy",
        "clarity",
        "neutrality",
        "structure",
        "grammar",
        "style",
        "source_alignment",
        "privacy_or_safety",
    ]
    reason: str
    evidence_refs: list[str] = Field(default_factory=list)


class DraftPackage(BaseModel):
    articles: list[ArticleVersion]
    changes: list[ChangeRecord] = Field(default_factory=list)


class StyleMetrics(BaseModel):
    overused_connectors: dict[str, int] = Field(default_factory=dict)
    repeated_openings: list[str] = Field(default_factory=list)
    long_sentence_count: int = 0
    average_sentence_length: float = 0
    citation_coverage: float = Field(default=0, ge=0, le=1)
    invalid_references: list[str] = Field(default_factory=list)
    style_score: int = Field(default=100, ge=0, le=100)


class ReviewIssue(BaseModel):
    severity: Literal["critical", "major", "minor"]
    category: Literal[
        "unsupported_claim",
        "source_conflict",
        "incorrect_attribution",
        "privacy",
        "defamation",
        "sensationalism",
        "ambiguity",
        "style",
        "invalid_reference",
        "translation",
        "other",
    ]
    location: str
    description: str
    evidence_refs: list[str] = Field(default_factory=list)
    suggested_fix: str = ""


class ReviewReport(BaseModel):
    status: Literal["publishable", "needs_review", "blocked"]
    evidence_coverage: float = Field(ge=0, le=1)
    issues: list[ReviewIssue] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    style_metrics: dict[str, StyleMetrics] = Field(default_factory=dict)
    review_summary: str


class RevisionPackage(BaseModel):
    articles: list[ArticleVersion]
    changes: list[ChangeRecord]


class SourceLedgerEntry(BaseModel):
    ref: str
    filename: str
    location: str
    extraction_method: str
    confidence: float
    preview: str


class AgentResult(BaseModel):
    task: WritingTask
    analysis: AnalysisBrief
    plan: WritingPlan
    articles: list[ArticleVersion]
    review: ReviewReport
    changes: list[ChangeRecord]
    source_ledger: list[SourceLedgerEntry]
    ingestion_warnings: list[str] = Field(default_factory=list)
    model_mode: str
