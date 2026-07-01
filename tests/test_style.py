from app.core.schemas import ArticleVersion
from app.review.style import audit_style


def test_style_audit_detects_invalid_reference_and_connector_repetition() -> None:
    article = ArticleVersion(
        language="zh",
        title="测试稿",
        body=(
            "此外，项目已经启动。[S1-P1]\n\n"
            "此外，项目将在本周继续推进。[FAKE-P1]"
        ),
    )
    metrics, issues = audit_style(article, {"S1-P1"})
    assert metrics.overused_connectors["此外"] == 2
    assert metrics.invalid_references == ["FAKE-P1"]
    assert any(issue.severity == "critical" for issue in issues)


def test_style_audit_accepts_plain_cited_paragraphs() -> None:
    article = ArticleVersion(
        language="en",
        title="Transit trial begins",
        body=(
            "The transit agency said the trial starts on July 5. [S1-P1]\n\n"
            "The notice did not provide an end date. [S1-P2]"
        ),
    )
    metrics, issues = audit_style(article, {"S1-P1", "S1-P2"})
    assert metrics.citation_coverage == 1.0
    assert metrics.invalid_references == []
    assert not any(issue.category == "invalid_reference" for issue in issues)
