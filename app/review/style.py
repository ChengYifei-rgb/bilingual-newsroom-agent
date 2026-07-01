from __future__ import annotations

import re
from collections import Counter

from app.core.schemas import ArticleVersion, ReviewIssue, StyleMetrics


ZH_CONNECTORS = (
    "此外",
    "与此同时",
    "然而",
    "值得注意的是",
    "不可否认的是",
    "综上所述",
    "总而言之",
    "从某种意义上说",
    "在这一背景下",
)

EN_CONNECTORS = (
    "moreover",
    "furthermore",
    "additionally",
    "it is worth noting that",
    "in conclusion",
    "overall",
    "in this context",
    "on the other hand",
)


def _sentences(text: str, language: str) -> list[str]:
    if language == "zh":
        return [item.strip() for item in re.split(r"[。！？!?]+", text) if item.strip()]
    return [item.strip() for item in re.split(r"(?<=[.!?])\s+", text) if item.strip()]


def _sentence_length(sentence: str, language: str) -> int:
    if language == "zh":
        return len(re.sub(r"\s+", "", sentence))
    return len(re.findall(r"\b[\w'-]+\b", sentence))


def _repeated_openings(sentences: list[str], language: str) -> list[str]:
    openings: list[str] = []
    for sentence in sentences:
        cleaned = re.sub(r"\[[A-Za-z0-9-]+\]", "", sentence).strip()
        if language == "zh":
            opening = cleaned[:8]
        else:
            opening = " ".join(re.findall(r"\b[\w'-]+\b", cleaned.lower())[:4])
        if opening:
            openings.append(opening)
    counts = Counter(openings)
    return [opening for opening, count in counts.items() if count > 1]


def _citation_coverage(text: str) -> float:
    paragraphs = [part.strip() for part in text.split("\n\n") if len(part.strip()) >= 20]
    if not paragraphs:
        return 0.0
    cited = sum(bool(re.search(r"\[[A-Za-z0-9-]+\]", paragraph)) for paragraph in paragraphs)
    return round(cited / len(paragraphs), 3)


def audit_style(article: ArticleVersion, valid_refs: set[str]) -> tuple[StyleMetrics, list[ReviewIssue]]:
    text = f"{article.title}\n{article.subtitle}\n{article.body}"
    lower = text.lower()
    connectors = ZH_CONNECTORS if article.language == "zh" else EN_CONNECTORS
    connector_counts = {
        connector: lower.count(connector.lower())
        for connector in connectors
        if lower.count(connector.lower())
    }
    sentences = _sentences(article.body, article.language)
    lengths = [_sentence_length(sentence, article.language) for sentence in sentences]
    long_limit = 55 if article.language == "zh" else 35
    long_count = sum(length > long_limit for length in lengths)
    repeated = _repeated_openings(sentences, article.language)
    referenced = set(re.findall(r"\[([A-Za-z0-9-]+)\]", article.body))
    invalid = sorted(referenced - valid_refs)
    coverage = _citation_coverage(article.body)
    connector_penalty = sum(max(0, count - 1) * 4 for count in connector_counts.values())
    score = max(0, 100 - connector_penalty - long_count * 3 - len(repeated) * 5 - len(invalid) * 20)
    metrics = StyleMetrics(
        overused_connectors=connector_counts,
        repeated_openings=repeated,
        long_sentence_count=long_count,
        average_sentence_length=round(sum(lengths) / len(lengths), 1) if lengths else 0,
        citation_coverage=coverage,
        invalid_references=invalid,
        style_score=score,
    )

    issues: list[ReviewIssue] = []
    if invalid:
        issues.append(
            ReviewIssue(
                severity="critical",
                category="invalid_reference",
                location=f"{article.language} article",
                description=f"Unknown source references: {', '.join(invalid)}",
                suggested_fix="Remove the claim or replace it with a valid source reference.",
            )
        )
    if coverage < 0.65:
        issues.append(
            ReviewIssue(
                severity="major",
                category="unsupported_claim",
                location=f"{article.language} article",
                description=f"Only {coverage:.0%} of substantive paragraphs contain source references.",
                suggested_fix="Add valid references or clearly label unsupported analysis.",
            )
        )
    repeated_connectors = [item for item, count in connector_counts.items() if count > 1]
    if repeated_connectors:
        issues.append(
            ReviewIssue(
                severity="minor",
                category="style",
                location=f"{article.language} article",
                description=f"Template connectors are repeated: {', '.join(repeated_connectors)}",
                suggested_fix="Use paragraph logic or direct factual transitions instead.",
            )
        )
    if long_count:
        issues.append(
            ReviewIssue(
                severity="minor",
                category="style",
                location=f"{article.language} article",
                description=f"Detected {long_count} sentence(s) above the plain-language length limit.",
                suggested_fix="Split long sentences without changing their factual meaning.",
            )
        )
    if repeated:
        issues.append(
            ReviewIssue(
                severity="minor",
                category="style",
                location=f"{article.language} article",
                description=f"Repeated sentence openings: {', '.join(repeated)}",
                suggested_fix="Vary sentence structure while preserving neutral tone.",
            )
        )
    return metrics, issues


def audit_articles(
    articles: list[ArticleVersion], valid_refs: set[str]
) -> tuple[dict[str, StyleMetrics], list[ReviewIssue]]:
    metrics: dict[str, StyleMetrics] = {}
    issues: list[ReviewIssue] = []
    for article in articles:
        article_metrics, article_issues = audit_style(article, valid_refs)
        metrics[article.language] = article_metrics
        issues.extend(article_issues)
    return metrics, issues
