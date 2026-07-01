from __future__ import annotations

import json
from io import BytesIO

from docx import Document

from app.core.schemas import AgentResult


def result_to_markdown(result: AgentResult) -> str:
    lines: list[str] = []
    for article in result.articles:
        lines.extend(
            [
                f"# {article.title}",
                "",
                f"_{article.subtitle}_" if article.subtitle else "",
                "",
                article.body,
                "",
            ]
        )
    lines.extend(
        [
            "---",
            "",
            "## Analysis / 分析",
            "",
            result.analysis.summary,
            "",
            f"**Status:** `{result.review.status}`",
            f"**Evidence coverage:** {result.review.evidence_coverage:.0%}",
            "",
            "### Uncertainties / 不确定信息",
            "",
            *[f"- {item}" for item in result.review.uncertainties],
            "",
            "### Review issues / 审查问题",
            "",
            *[
                f"- **{issue.severity} / {issue.category}** — {issue.location}: {issue.description}"
                for issue in result.review.issues
            ],
            "",
            "### Changes / 修改记录",
            "",
            *[
                f"- **{change.location}** ({change.category}): {change.reason}\n"
                f"  - Before: {change.before}\n  - After: {change.after}"
                for change in result.changes
            ],
        ]
    )
    return "\n".join(lines).strip() + "\n"


def result_to_json_bytes(result: AgentResult) -> bytes:
    return json.dumps(
        result.model_dump(mode="json"), ensure_ascii=False, indent=2
    ).encode("utf-8")


def result_to_docx_bytes(result: AgentResult) -> bytes:
    document = Document()
    for article in result.articles:
        document.add_heading(article.title, level=1)
        if article.subtitle:
            document.add_paragraph(article.subtitle, style="Subtitle")
        for paragraph in article.body.split("\n\n"):
            if paragraph.strip():
                document.add_paragraph(paragraph.strip())

    document.add_page_break()
    document.add_heading("Analysis / 分析", level=1)
    document.add_paragraph(result.analysis.summary)
    document.add_paragraph(f"Status: {result.review.status}")
    document.add_paragraph(f"Evidence coverage: {result.review.evidence_coverage:.0%}")

    document.add_heading("Review issues / 审查问题", level=2)
    for issue in result.review.issues:
        document.add_paragraph(
            f"[{issue.severity}] {issue.location}: {issue.description}", style="List Bullet"
        )

    document.add_heading("Changes / 修改记录", level=2)
    for change in result.changes:
        document.add_paragraph(
            f"{change.location} — {change.reason}", style="List Bullet"
        )
        if change.before:
            document.add_paragraph(f"Before: {change.before}")
        if change.after:
            document.add_paragraph(f"After: {change.after}")

    output = BytesIO()
    document.save(output)
    return output.getvalue()
