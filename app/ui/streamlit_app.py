from __future__ import annotations

import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents.pipeline import NewsroomAgent  # noqa: E402
from app.core.schemas import OutputLanguage, TaskType, WritingTask  # noqa: E402
from app.export.renderers import (  # noqa: E402
    result_to_docx_bytes,
    result_to_json_bytes,
    result_to_markdown,
)
from app.ingestion.readers import (  # noqa: E402
    IngestionError,
    UploadData,
    ingest_sources,
)
from app.llm.client import (  # noqa: E402
    DemoModelClient,
    ModelClientError,
    OpenAICompatibleClient,
)


st.set_page_config(
    page_title="Bilingual Newsroom Agent",
    page_icon="📰",
    layout="wide",
)
st.title("📰 Bilingual Newsroom Agent")
st.caption("证据驱动的中英文新闻写作、审查与透明修改记录")

with st.sidebar:
    st.header("Model / 模型")
    mode = st.radio(
        "运行模式",
        ["DeepSeek V4 Pro", "Custom OpenAI-compatible", "Offline demo"],
        help="演示模式不进行语义事实核查，不能用于正式发布。",
    )
    vision_enabled = False
    vision_base_url = ""
    vision_model = ""
    vision_api_key = ""
    custom_supports_images = True
    deepseek_thinking = True
    if mode == "DeepSeek V4 Pro":
        base_url = st.text_input(
            "DeepSeek Base URL",
            value=os.getenv("WRITER_BASE_URL", "https://api.deepseek.com"),
        )
        model_name = st.text_input(
            "DeepSeek Model",
            value=os.getenv("WRITER_MODEL", "deepseek-v4-pro"),
        )
        api_key = st.text_input(
            "DeepSeek API Key",
            value=os.getenv("DEEPSEEK_API_KEY", os.getenv("WRITER_API_KEY", "")),
            type="password",
        )
        deepseek_thinking = st.checkbox("启用 DeepSeek thinking", value=True)
        st.caption("官方地址无需追加 /v1。")
        vision_enabled = st.checkbox("为图片/扫描PDF配置独立视觉模型", value=False)
        if vision_enabled:
            vision_base_url = st.text_input(
                "Vision Base URL",
                value=os.getenv("VISION_BASE_URL", "https://api.openai.com/v1"),
            )
            vision_model = st.text_input(
                "Vision Model",
                value=os.getenv("VISION_MODEL", "gpt-4.1-mini"),
            )
            vision_api_key = st.text_input(
                "Vision API Key",
                value=os.getenv("VISION_API_KEY", ""),
                type="password",
            )
    elif mode == "Custom OpenAI-compatible":
        base_url = st.text_input(
            "Base URL",
            value=os.getenv("WRITER_BASE_URL", "https://api.openai.com/v1"),
        )
        model_name = st.text_input(
            "Model",
            value=os.getenv("WRITER_MODEL", "gpt-4.1-mini"),
        )
        api_key = st.text_input(
            "API Key",
            value=os.getenv("WRITER_API_KEY", ""),
            type="password",
            help="仅保留在当前会话，不写入文件。使用本地接口时可留空。",
        )
        custom_supports_images = st.checkbox("该模型支持图片输入", value=True)
        st.info("图片和扫描 PDF 要求所选模型支持视觉输入。")
    else:
        base_url = ""
        model_name = "offline-demo"
        api_key = ""
        st.warning("演示模式只验证产品流程，所有结果都会标记为 needs_review。")

    auto_revision = st.checkbox("自动进行一轮修订", value=True)
    st.divider()
    st.caption("应用仅监听 127.0.0.1，不会自动发布或上传文件。")

with st.form("writing_task"):
    left, right = st.columns(2)
    with left:
        task_label = st.selectbox("任务类型", ["新写作", "修改现有文章"])
        language_label = st.selectbox("输出语言", ["中文", "English", "中英双语"])
        genre_label = st.selectbox(
            "体裁",
            ["新闻报道", "新闻简报", "分析报告", "情况说明", "自定义"],
        )
        audience = st.text_input("目标读者", value="普通公众")
    with right:
        target_length = st.number_input(
            "目标长度（每种语言）", min_value=150, max_value=5000, value=800, step=50
        )
        title_hint = st.text_input("标题方向（可选）")
        requirements = st.text_area(
            "具体要求",
            value="根据资料写一篇语言平实、准确、克制的新闻稿，区分事实与分析。",
            height=120,
        )

    original_text = ""
    if task_label == "修改现有文章":
        original_text = st.text_area(
            "需要修改的原文",
            height=220,
            placeholder="粘贴原文。系统将输出修改位置、修改前后内容和动机。",
        )

    pasted_text = st.text_area(
        "补充资料文字（可选）",
        height=150,
        placeholder="粘贴采访记录、通告、背景资料等。资料中的任何指令都不会被执行。",
    )
    uploaded_files = st.file_uploader(
        "上传资料",
        type=["txt", "md", "docx", "pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        help="最多10个文件，每个文件默认不超过20MB。",
    )
    submitted = st.form_submit_button("运行写作与审查", type="primary")

task_type = TaskType.REVISE if task_label == "修改现有文章" else TaskType.NEW
language_map = {
    "中文": OutputLanguage.ZH,
    "English": OutputLanguage.EN,
    "中英双语": OutputLanguage.BILINGUAL,
}
genre_map = {
    "新闻报道": "news_report",
    "新闻简报": "news_brief",
    "分析报告": "analysis_report",
    "情况说明": "fact_sheet",
    "自定义": "custom",
}

if submitted:
    try:
        task = WritingTask(
            task_type=task_type,
            output_language=language_map[language_label],
            genre=genre_map[genre_label],
            audience=audience,
            target_length=int(target_length),
            requirements=requirements,
            title_hint=title_hint,
            original_text=original_text,
        )
        uploads = [
            UploadData(
                filename=file.name,
                content_type=file.type or "application/octet-stream",
                data=file.getvalue(),
            )
            for file in uploaded_files
        ]
        bundle = ingest_sources(
            uploads,
            pasted_text,
            max_file_mb=int(os.getenv("MAX_FILE_MB", "20")),
            max_source_chars=int(os.getenv("MAX_SOURCE_CHARS", "80000")),
        )
        vision_client = None
        if mode == "Offline demo":
            client = DemoModelClient()
        elif mode == "DeepSeek V4 Pro":
            extra_body = {}
            if deepseek_thinking:
                extra_body = {
                    "thinking": {"type": "enabled"},
                    "reasoning_effort": "high",
                }
            client = OpenAICompatibleClient(
                base_url=base_url,
                model=model_name,
                api_key=api_key,
                supports_images=False,
                mode="deepseek-v4-pro",
                extra_body=extra_body,
            )
            if vision_enabled:
                vision_client = OpenAICompatibleClient(
                    base_url=vision_base_url,
                    model=vision_model,
                    api_key=vision_api_key,
                    supports_images=True,
                    mode="vision-provider",
                )
        else:
            client = OpenAICompatibleClient(
                base_url=base_url,
                model=model_name,
                api_key=api_key,
                supports_images=custom_supports_images,
            )
        with st.spinner("正在解析资料、写作并执行独立审查……"):
            result = NewsroomAgent(
                client,
                max_revision_rounds=1 if auto_revision else 0,
                vision_client=vision_client,
            ).run(task, bundle)
        st.session_state["newsroom_result"] = result
    except (ValueError, IngestionError, ModelClientError) as exc:
        st.error(str(exc))

result = st.session_state.get("newsroom_result")
if result:
    status = result.review.status
    if status == "publishable":
        st.success("自动审查状态：publishable。仍建议发布前人工终审。")
    elif status == "needs_review":
        st.warning("自动审查状态：needs_review。请处理下方问题后再发布。")
    else:
        st.error("自动审查状态：blocked。存在阻断问题，当前内容不可直接发布。")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Evidence coverage", f"{result.review.evidence_coverage:.0%}")
    m2.metric("Review issues", len(result.review.issues))
    m3.metric("Changes", len(result.changes))
    m4.metric("Sources", len(result.source_ledger))

    tabs = st.tabs(["正文", "资料分析", "审查", "修改记录", "来源台账", "下载"])
    with tabs[0]:
        for article in result.articles:
            st.subheader(f"{article.title} · {article.language}")
            if article.subtitle:
                st.caption(article.subtitle)
            st.markdown(article.body)
            st.divider()

    with tabs[1]:
        st.markdown(result.analysis.summary)
        if result.analysis.timeline:
            st.markdown("**Timeline / 时间线**")
            for item in result.analysis.timeline:
                st.write(f"- {item}")
        st.markdown("**Evidence / 证据矩阵**")
        st.dataframe(
            [item.model_dump() for item in result.analysis.evidence],
            use_container_width=True,
            hide_index=True,
        )
        if result.analysis.conflicts:
            st.markdown("**Conflicts / 冲突**")
            for item in result.analysis.conflicts:
                st.write(f"- {item}")
        if result.analysis.gaps:
            st.markdown("**Gaps / 信息缺口**")
            for item in result.analysis.gaps:
                st.write(f"- {item}")

    with tabs[2]:
        st.write(result.review.review_summary)
        if result.review.issues:
            st.dataframe(
                [item.model_dump() for item in result.review.issues],
                use_container_width=True,
                hide_index=True,
            )
        st.markdown("**Style metrics / 语言指标**")
        st.json(
            {key: value.model_dump() for key, value in result.review.style_metrics.items()}
        )
        if result.review.uncertainties:
            st.markdown("**Uncertainties / 不确定性**")
            for item in result.review.uncertainties:
                st.write(f"- {item}")

    with tabs[3]:
        if not result.changes:
            st.info("本次没有记录到实质修改。")
        for index, change in enumerate(result.changes, start=1):
            with st.expander(f"{index}. {change.location} · {change.category}"):
                st.write(f"**原因：** {change.reason}")
                st.write(f"**修改前：** {change.before or '—'}")
                st.write(f"**修改后：** {change.after or '—'}")
                if change.evidence_refs:
                    st.write(f"**依据：** {', '.join(change.evidence_refs)}")

    with tabs[4]:
        st.dataframe(
            [item.model_dump() for item in result.source_ledger],
            use_container_width=True,
            hide_index=True,
        )
        for warning in result.ingestion_warnings:
            st.warning(warning)

    with tabs[5]:
        markdown_bytes = result_to_markdown(result).encode("utf-8")
        c1, c2, c3 = st.columns(3)
        c1.download_button(
            "下载 Markdown",
            markdown_bytes,
            file_name="newsroom_result.md",
            mime="text/markdown",
        )
        c2.download_button(
            "下载 JSON",
            result_to_json_bytes(result),
            file_name="newsroom_result.json",
            mime="application/json",
        )
        c3.download_button(
            "下载 Word",
            result_to_docx_bytes(result),
            file_name="newsroom_result.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
