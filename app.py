"""Streamlit 网页界面：粘贴或上传访谈提纲，即时诊断并下载报告。

启动：

    pip install streamlit
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from src.diagnoser import diagnose
from src.parser import parse_protocol
from src.report import (
    generate_html,
    generate_issues_csv,
    generate_markdown,
    generate_revised_protocol,
    verdict,
)

st.set_page_config(page_title="访谈提纲诊断器", page_icon="🔍", layout="wide")

st.title("访谈提纲诊断器")
st.caption("访谈开始之前，逐条检查提问缺陷，给出改写建议。支持中英双语。")

with st.sidebar:
    st.header("提纲格式")
    st.markdown(
        "```\n"
        "# 提纲标题\n"
        "RQ1 研究问题一\n"
        "RQ2 研究问题二\n\n"
        "1. 你的问题？\n"
        "   - 追问：能举个例子吗？\n"
        "2. 下一个问题？\n"
        "```\n\n"
        "用 `RQ1` 标注研究问题，用 `1.` 标注主问题，"
        "缩进行写追问。也支持英文 `Q1` / `Probe:`。"
    )

upload_tab, paste_tab = st.tabs(["上传文件", "粘贴提纲"])

text = ""
source_name = "protocol.txt"
with upload_tab:
    uploaded = st.file_uploader("选择 .txt / .md 提纲文件", type=["txt", "md"])
    if uploaded is not None:
        text = uploaded.getvalue().decode("utf-8-sig", errors="replace")
        source_name = uploaded.name

with paste_tab:
    text = st.text_area(
        "粘贴访谈提纲",
        height=320,
        placeholder="RQ1 学生如何理解形成性评价\n\n1. 你是不是觉得形成性评价很重要？\n   - 追问：能举个例子吗？",
    )
    if text:
        source_name = "pasted-protocol"

st.divider()

if st.button("开始诊断", type="primary", disabled=not text.strip()):
    protocol = parse_protocol(text)
    if not protocol.questions:
        st.warning("未解析到问题，请检查格式是否包含类似 `1. 你的问题` 的行。")
    else:
        report = diagnose(protocol)

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("问题数", protocol.question_count)
        col2.metric("缺陷总数", report.total_issues)
        col3.metric("追问覆盖率", f"{report.metrics['probe_coverage']:.0%}")
        col4.metric("健康分", f"{report.health_score:.1f}")

        st.info(verdict(report))

        st.subheader("逐条诊断")
        for diagnosis in report.diagnoses:
            question = diagnosis.question
            with st.expander(
                f"Q{question.index} · 风险 {diagnosis.risk_label} · {question.text[:40]}",
                expanded=diagnosis.max_severity == "high",
            ):
                st.write(f"**问题原文**：{question.text}")
                for probe in question.probes:
                    st.write(f"└ 追问：{probe}")
                if diagnosis.aligned_rqs:
                    st.caption("对应 " + ", ".join(f"RQ{i}" for i in diagnosis.aligned_rqs))
                if not diagnosis.issues:
                    st.success("未发现明显缺陷")
                for issue in diagnosis.issues:
                    if issue.severity == "high":
                        st.error(f"**{issue.label}** · 命中「{issue.evidence}」")
                    elif issue.severity == "medium":
                        st.warning(f"**{issue.label}** · 命中「{issue.evidence}」")
                    else:
                        st.info(f"**{issue.label}** · 命中「{issue.evidence}」")
                    st.write(f"为什么：{issue.reason}")
                    st.write(f"怎么改：{issue.suggestion}")

        st.subheader("下载")
        d1, d2, d3, d4 = st.columns(4)
        with d1:
            st.download_button(
                "HTML 报告",
                data=generate_html(report, source_name),
                file_name="diagnosis.html",
                mime="text/html",
            )
        with d2:
            st.download_button(
                "带批注修订版",
                data=generate_revised_protocol(report),
                file_name="protocol_revised.txt",
                mime="text/plain",
            )
        with d3:
            st.download_button(
                "诊断 Markdown",
                data=generate_markdown(report, source_name),
                file_name="diagnosis.md",
                mime="text/markdown",
            )
        with d4:
            st.download_button(
                "缺陷清单 CSV",
                data=generate_issues_csv(report),
                file_name="issues.csv",
                mime="text/csv",
            )
