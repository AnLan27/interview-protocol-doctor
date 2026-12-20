"""Streamlit 网页界面：温润学术纸感双栏诊室工作台。

启动：

    pip install -r requirements.txt
    streamlit run app.py
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Dict, List

import streamlit as st

from src.diagnoser import DiagnosisReport, compare_reports, diagnose
from src.parser import parse_protocol
from src.report import (
    generate_html,
    generate_issues_csv,
    generate_json,
    generate_markdown,
    generate_methodology_snippet,
    generate_revised_protocol,
    highlight_html,
    render_svg_gauge,
    verdict,
)
from src.rules import DOMAIN_PACKS, RULE_BY_CODE, RULES, RuleConfig

EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"

_SEV_COLOR = {"high": "#B42318", "medium": "#B54708", "low": "#1D6F42", "none": "#1B5E5A"}
_SEV_FILL = {"high": "#FEF3F2", "medium": "#FFFAEB", "low": "#ECFDF3", "none": "#EBF5F4"}
_SEV_BORDER = {"high": "#FECDCA", "medium": "#FEDF89", "low": "#ABEFC6", "none": "#CBE3E0"}


def _esc(val: object) -> str:
    return html.escape(str(val), quote=True)


st.set_page_config(
    page_title="访谈提纲诊断器 · Interview Protocol Doctor",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# 全局样式：温润学术纸感 + 精致诊单卡片体系
# ---------------------------------------------------------------------------

st.markdown(
    """<style>
:root {
  --ipd-bg: #FAF8F4;
  --ipd-surface: #FFFFFF;
  --ipd-subtle: #F3EFE7;
  --ipd-border: #E8E4DA;
  --ipd-primary: #1B5E5A;
  --ipd-primary-soft: #EBF5F4;
  --ipd-text: #232524;
  --ipd-muted: #666A67;
}
html, body, [class*="css"] {
  font-family: "PingFang SC", "Noto Sans SC", -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
}
header[data-testid="stHeader"] {
  background: transparent !important;
}
.stApp {
  background-color: var(--ipd-bg);
}
.block-container {
  padding-top: 2.2rem !important;
  padding-bottom: 2.5rem !important;
  max-width: 1420px;
}
section[data-testid="stSidebar"] {
  background-color: #F3EFE7;
  border-right: 1px solid #E5E0D5;
}
section[data-testid="stSidebar"] .block-container {
  padding-top: 1.5rem !important;
}
/* 按钮与输入控件精修 */
.stButton > button {
  border-radius: 9px !important;
  font-weight: 500 !important;
  border-color: #DCD7CA !important;
  transition: all 0.16s ease !important;
}
.stButton > button[kind="primary"] {
  background-color: #1B5E5A !important;
  border-color: #1B5E5A !important;
  color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover {
  background-color: #144A47 !important;
  border-color: #144A47 !important;
}
.stButton > button[kind="secondary"] {
  background-color: #FFFFFF !important;
  color: #2E3230 !important;
}
.stButton > button[kind="secondary"]:hover {
  border-color: #1B5E5A !important;
  color: #1B5E5A !important;
}
.stDownloadButton > button {
  border-radius: 9px !important;
  background-color: #FFFFFF !important;
  border-color: #DCD7CA !important;
  color: #232524 !important;
  font-weight: 500 !important;
}
.stDownloadButton > button:hover {
  border-color: #1B5E5A !important;
  color: #1B5E5A !important;
  background-color: #F4FAF9 !important;
}
.stTextArea textarea {
  background-color: #FFFFFF !important;
  border: 1px solid #DDD8CC !important;
  border-radius: 12px !important;
  font-size: 14px !important;
  line-height: 1.7 !important;
  padding: 14px 16px !important;
  color: #232524 !important;
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.02);
}
.stTextArea textarea:focus {
  border-color: #1B5E5A !important;
  box-shadow: 0 0 0 2px rgba(27, 94, 90, 0.14) !important;
}
.stTabs [data-baseweb="tab-list"] {
  gap: 6px;
  border-bottom: 1px solid #E8E4DA;
}
.stTabs [data-baseweb="tab"] {
  border-radius: 8px 8px 0 0;
  padding: 8px 16px;
  font-weight: 600;
  color: #5C605D;
}
.stTabs [aria-selected="true"] {
  color: #1B5E5A !important;
}
/* 顶部品牌横幅 */
.ipd-banner {
  background: linear-gradient(135deg, #FFFFFF 0%, #F6F4EE 100%);
  border: 1px solid #E8E4DA;
  border-radius: 16px;
  padding: 18px 24px;
  margin-bottom: 20px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  box-shadow: 0 2px 10px rgba(27, 94, 90, 0.04);
}
.ipd-brand-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.ipd-logo {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: #1B5E5A;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 3px 8px rgba(27, 94, 90, 0.22);
}
.ipd-title {
  font-size: 21px;
  font-weight: 700;
  color: #1D2120;
  letter-spacing: -0.01em;
  line-height: 1.2;
}
.ipd-subtitle {
  font-size: 13px;
  color: #666A67;
  margin-top: 3px;
}
.ipd-brand-pills {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
.ipd-pill {
  font-size: 12px;
  font-weight: 500;
  padding: 4px 11px;
  border-radius: 999px;
  background: #F3EFE7;
  color: #464A47;
  border: 1px solid #E5E0D5;
}
.ipd-pill-primary {
  background: #EBF5F4;
  color: #1B5E5A;
  border-color: #CBE3E0;
}
/* 栏标题 */
.ipd-pane-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}
.ipd-pane-title {
  font-size: 14px;
  font-weight: 700;
  color: #1D2120;
  letter-spacing: 0.01em;
  display: flex;
  align-items: center;
  gap: 8px;
}
.ipd-step-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  color: #1B5E5A;
  background: #EBF5F4;
  border: 1px solid #CBE3E0;
  border-radius: 6px;
  padding: 1px 7px;
}
.ipd-pane-meta {
  font-size: 12px;
  color: #7A7E7B;
}
/* 空状态引导卡片 */
.ipd-empty {
  background: #FFFFFF;
  border: 1px dashed #D8D3C5;
  border-radius: 16px;
  padding: 32px 28px;
  text-align: center;
}
.ipd-empty-icon {
  width: 56px;
  height: 56px;
  margin: 0 auto 14px;
  border-radius: 16px;
  background: #EBF5F4;
  display: flex;
  align-items: center;
  justify-content: center;
}
.ipd-empty h3 {
  margin: 0 0 8px;
  font-size: 18px;
  font-weight: 700;
  color: #1D2120;
}
.ipd-empty p {
  margin: 0 auto 22px;
  max-width: 480px;
  font-size: 13.5px;
  color: #666A67;
  line-height: 1.65;
}
.ipd-steps-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  text-align: left;
  margin-bottom: 22px;
}
.ipd-step-card {
  background: #FAF8F4;
  border: 1px solid #EAE5DA;
  border-radius: 12px;
  padding: 12px 14px;
}
.ipd-step-card b {
  display: block;
  font-size: 13px;
  color: #1B5E5A;
  margin-bottom: 4px;
}
.ipd-step-card span {
  font-size: 12px;
  color: #5C605D;
  line-height: 1.5;
}
.ipd-rule-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
}
.ipd-rule-chip {
  font-size: 11.5px;
  padding: 3px 10px;
  border-radius: 999px;
  background: #F5F2EB;
  color: #4D514E;
  border: 1px solid #E8E4DA;
}
/* 体检总览 Hero 卡片 */
.ipd-hero {
  background: #FFFFFF;
  border: 1px solid #E8E4DA;
  border-radius: 16px;
  padding: 20px 22px;
  margin-bottom: 14px;
  box-shadow: 0 2px 8px rgba(27, 94, 90, 0.04);
}
.ipd-hero-top {
  display: flex;
  gap: 22px;
  align-items: center;
  flex-wrap: wrap;
}
.ipd-gauge-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 176px;
}
.ipd-level-row {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-top: 2px;
}
.ipd-level-pill {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 11px;
  border-radius: 999px;
}
.ipd-kpi-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  flex: 1;
  min-width: 240px;
}
.ipd-kpi {
  background: #FAF8F4;
  border: 1px solid #EAE5DA;
  border-radius: 12px;
  padding: 11px 14px;
}
.ipd-kpi-label {
  font-size: 11.5px;
  color: #6B6F6C;
}
.ipd-kpi-val-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-top: 4px;
}
.ipd-kpi-val {
  font-size: 20px;
  font-weight: 700;
  color: #1D2120;
  font-variant-numeric: tabular-nums;
}
.ipd-kpi-sub {
  font-size: 11.5px;
  color: #777B78;
}
.ipd-delta {
  font-size: 11.5px;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 999px;
  font-variant-numeric: tabular-nums;
}
.ipd-delta-good { background: #ECFDF3; color: #1D6F42; }
.ipd-delta-bad { background: #FEF3F2; color: #B42318; }
.ipd-delta-flat { background: #F3EFE7; color: #666A67; }
.ipd-verdict-strip {
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #F4F1E9;
  font-size: 13px;
  color: #2B2F2D;
  line-height: 1.55;
}
.ipd-diff-banner {
  background: #ECFDF3;
  border: 1px solid #ABEFC6;
  border-left: 4px solid #1B5E5A;
  border-radius: 10px;
  padding: 11px 14px;
  margin-bottom: 14px;
  font-size: 13px;
  color: #1D3B2B;
  line-height: 1.6;
}
/* 诊单式逐条诊断卡片 */
.ipd-sec-divider {
  font-size: 12.5px;
  font-weight: 700;
  color: #1B5E5A;
  letter-spacing: 0.03em;
  margin: 16px 0 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.ipd-sec-divider::after {
  content: "";
  flex: 1;
  height: 1px;
  background: #E8E4DA;
}
.ipd-qcard {
  background: #FFFFFF;
  border: 1px solid #E8E4DA;
  border-radius: 12px;
  padding: 15px 17px;
  margin-bottom: 11px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.025);
}
.ipd-qhead {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ipd-qhead-left {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.ipd-qnum {
  font-size: 12px;
  font-weight: 700;
  color: #1D2120;
  background: #F3EFE7;
  padding: 2px 8px;
  border-radius: 6px;
  font-variant-numeric: tabular-nums;
}
.ipd-risk-pill {
  font-size: 11.5px;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
}
.ipd-closing-pill {
  font-size: 11px;
  color: #5C605D;
  background: #F3EFE7;
  padding: 2px 8px;
  border-radius: 999px;
}
.ipd-rq-group {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}
.ipd-rq-pill {
  font-size: 11px;
  font-weight: 600;
  color: #1B5E5A;
  background: #EBF5F4;
  border: 1px solid #CBE3E0;
  padding: 1px 8px;
  border-radius: 999px;
}
.ipd-qtext {
  font-size: 15px;
  font-weight: 500;
  color: #1D2120;
  margin: 10px 0 6px;
  line-height: 1.6;
}
mark.ipd-hl {
  background-color: #FEF0C7;
  color: #232524;
  padding: 1px 4px;
  border-radius: 4px;
  box-shadow: inset 0 -1px 0 #F7B955;
}
.ipd-probe {
  font-size: 13px;
  color: #4D524F;
  margin: 4px 0 4px 6px;
  padding-left: 10px;
  border-left: 2px solid #E5E0D5;
  line-height: 1.55;
}
.ipd-probe-tag {
  font-size: 11.5px;
  color: #858986;
  margin-right: 6px;
}
.ipd-note {
  font-size: 12px;
  color: #7D817E;
  font-style: italic;
  margin: 5px 0 0 6px;
}
.ipd-issue-box {
  border-radius: 9px;
  padding: 9px 13px;
  margin-top: 9px;
}
.ipd-issue-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 12.5px;
  font-weight: 600;
}
.ipd-ev-pill {
  font-size: 11.5px;
  font-weight: 500;
  padding: 1px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.72);
}
.ipd-issue-line {
  font-size: 12.5px;
  color: #2E3230;
  margin-top: 5px;
  line-height: 1.6;
}
.ipd-ok-line {
  font-size: 12.5px;
  font-weight: 500;
  color: #1D6F42;
  margin-top: 8px;
}
/* 宏观体检卡片、条形图与 RQ 矩阵 */
.ipd-panel {
  background: #FFFFFF;
  border: 1px solid #E8E4DA;
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 14px;
}
.ipd-panel-title {
  font-size: 13.5px;
  font-weight: 700;
  color: #1D2120;
  margin: 0 0 12px;
}
.ipd-bar-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12.5px;
  margin-bottom: 9px;
}
.ipd-bar-row:last-child { margin-bottom: 0; }
.ipd-bar-label { width: 120px; color: #2E3230; font-weight: 500; flex-shrink: 0; }
.ipd-bar-track { flex: 1; height: 9px; background: #F1EDE4; border-radius: 999px; overflow: hidden; }
.ipd-bar-fill { height: 100%; border-radius: 999px; }
.ipd-bar-count { width: 72px; text-align: right; color: #666A67; font-variant-numeric: tabular-nums; font-size: 12px; }
.ipd-warn-card {
  border-radius: 10px;
  padding: 11px 14px;
  margin-bottom: 9px;
}
.ipd-warn-card:last-child { margin-bottom: 0; }
.ipd-warn-title { font-size: 13px; font-weight: 600; }
.ipd-warn-body { font-size: 12.5px; color: #363937; margin-top: 4px; line-height: 1.55; }
.ipd-rq-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 13px;
  border: 1px solid #E8E4DA;
  border-radius: 10px;
  overflow: hidden;
}
.ipd-rq-table th, .ipd-rq-table td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid #EFECE4;
}
.ipd-rq-table tr:last-child td { border-bottom: none; }
.ipd-rq-table th {
  background: #F5F2EB;
  font-weight: 600;
  color: #4A4E4B;
  font-size: 12px;
}
.ipd-status-ok {
  display: inline-block;
  color: #1D6F42;
  background: #ECFDF3;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}
.ipd-status-bad {
  display: inline-block;
  color: #B42318;
  background: #FEF3F2;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}
.ipd-cite-card {
  background: #FFFFFF;
  border: 1px solid #E8E4DA;
  border-left: 4px solid #1B5E5A;
  border-radius: 10px;
  padding: 14px 16px;
  font-size: 13.5px;
  line-height: 1.8;
  color: #2A2E2C;
  margin-bottom: 12px;
}
.ipd-sidebar-title {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #1B5E5A;
  margin-bottom: 6px;
}
</style>""",
    unsafe_allow_html=True,
)


def _init_state() -> None:
    st.session_state.setdefault("protocol_text", "")
    st.session_state.setdefault("source_name", "pasted-protocol")
    st.session_state.setdefault("last_upload_sig", None)
    st.session_state.setdefault("current_report", None)
    st.session_state.setdefault("baseline_report", None)


def _load_example(filename: str) -> None:
    path = EXAMPLES_DIR / filename
    if path.exists():
        st.session_state["protocol_text"] = path.read_text(encoding="utf-8-sig")
        st.session_state["source_name"] = filename


def _clear_editor() -> None:
    st.session_state["protocol_text"] = ""
    st.session_state["source_name"] = "pasted-protocol"
    st.session_state["current_report"] = None
    st.session_state["baseline_report"] = None


def _parse_term_list(raw: str) -> List[str]:
    return [item.strip() for item in re.split(r"[,，\n;；]+", raw) if item.strip()]


def _delta_badge(value: float, fmt: str, higher_is_better: bool = True) -> str:
    if value == 0:
        return '<span class="ipd-delta ipd-delta-flat">持平</span>'
    good = (value > 0) if higher_is_better else (value < 0)
    cls = "ipd-delta-good" if good else "ipd-delta-bad"
    return f'<span class="ipd-delta {cls}">{fmt}</span>'


def _render_question_card(diagnosis) -> str:
    question = diagnosis.question
    max_sev = diagnosis.max_severity
    risk_color = _SEV_COLOR[max_sev]
    risk_fill = _SEV_FILL[max_sev]

    rq_html = ""
    if diagnosis.aligned_rqs:
        rq_pills = "".join(f'<span class="ipd-rq-pill">RQ{i}</span>' for i in diagnosis.aligned_rqs)
        rq_html = f'<div class="ipd-rq-group">{rq_pills}</div>'

    closing_html = '<span class="ipd-closing-pill">收尾题</span>' if diagnosis.is_closing else ""

    probe_hl_map: Dict[int, List[str]] = {}
    issue_blocks: List[str] = []
    for issue in diagnosis.issues:
        if issue.target == "probe" and issue.probe_index:
            probe_hl_map.setdefault(issue.probe_index, []).extend(issue.matches)
        ic = _SEV_COLOR[issue.severity]
        ifill = _SEV_FILL[issue.severity]
        iborder = _SEV_BORDER[issue.severity]
        issue_blocks.append(
            f'<div class="ipd-issue-box" style="background:{ifill};border:1px solid {iborder};">'
            f'<div class="ipd-issue-head" style="color:{ic};">'
            f'<span>● {_esc(issue.label)}（{issue.severity_label}风险）</span>'
            f'<span class="ipd-ev-pill" style="color:{ic};">命中「{_esc(issue.evidence)}」</span>'
            f'</div>'
            f'<div class="ipd-issue-line"><b>为什么：</b>{_esc(issue.reason)}</div>'
            f'<div class="ipd-issue-line"><b>怎么改：</b>{_esc(issue.suggestion)}</div>'
            f'</div>'
        )

    probes_html = "".join(
        f'<div class="ipd-probe"><span class="ipd-probe-tag">└ 追问</span>'
        f'{highlight_html(p, probe_hl_map.get(idx, []), css_class="ipd-hl")}</div>'
        for idx, p in enumerate(question.probes, start=1)
    )
    notes_html = "".join(f'<div class="ipd-note">备注：{_esc(n)}</div>' for n in question.notes)
    body_issues = "".join(issue_blocks) if issue_blocks else '<div class="ipd-ok-line">✓ 未发现明显提问缺陷</div>'

    return (
        f'<div class="ipd-qcard" style="border-left:4px solid {risk_color};">'
        f'<div class="ipd-qhead">'
        f'<div class="ipd-qhead-left">'
        f'<span class="ipd-qnum">Q{question.index}</span>'
        f'<span class="ipd-risk-pill" style="color:{risk_color};background:{risk_fill};">{diagnosis.risk_label}风险</span>'
        f'{closing_html}'
        f'</div>'
        f'{rq_html}'
        f'</div>'
        f'<div class="ipd-qtext">{highlight_html(question.text, diagnosis.question_highlights, css_class="ipd-hl")}</div>'
        f'{probes_html}{notes_html}{body_issues}'
        f'</div>'
    )


_init_state()

# ---------------------------------------------------------------------------
# 侧边栏：简洁学科词库与可选自定义规则
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown('<div class="ipd-sidebar-title">学科词库配置</div>', unsafe_allow_html=True)
    domain_keys = list(DOMAIN_PACKS.keys())
    selected_domains = st.multiselect(
        "选择术语检测学科包",
        options=domain_keys,
        default=["education"],
        format_func=lambda key: DOMAIN_PACKS[key].label,
    )

    with st.expander("自定义术语词 / 敏感词", expanded=False):
        extra_jargon_raw = st.text_area(
            "追加术语词（逗号或换行分隔）",
            height=74,
            placeholder="例如：具身认知, 话语分析, discourse marker",
        )
        extra_sensitive_raw = st.text_area(
            "追加敏感词（逗号或换行分隔）",
            height=74,
            placeholder="例如：绩效考核, 抑郁量表",
        )

    with st.expander("提纲格式速查", expanded=False):
        st.markdown(
            "```markdown\n"
            "# 提纲标题\n"
            "RQ1 研究问题一\n"
            "RQ2 研究问题二\n\n"
            "## 开场与背景\n"
            "1. 你的主问题？\n"
            "   - 追问：能举个例子吗？\n"
            "   [备注：先说明保密原则]\n"
            "```\n"
            "- 支持 `1.`、`（1）`、`Q1`、`一、` 编号\n"
            "- 支持 `##` 章节与 `[备注：...]` 备注行\n"
            "- 支持英文 `Probe:` / `RQ1`"
        )

# ---------------------------------------------------------------------------
# 顶部精致品牌 Banner
# ---------------------------------------------------------------------------

domain_summary = (
    " · ".join(DOMAIN_PACKS[d].label.split(" / ")[0] for d in selected_domains if d in DOMAIN_PACKS)
    or "通用基础规则"
)

st.markdown(
    f'<div class="ipd-banner">'
    f'<div class="ipd-brand-left">'
    f'<div class="ipd-logo">'
    f'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    f'<path d="M9 12h6"/><path d="M12 9v6"/><rect x="4" y="3" width="16" height="18" rx="3"/>'
    f'</svg></div>'
    f'<div>'
    f'<div class="ipd-title">Interview Protocol Doctor · 访谈提纲诊断器</div>'
    f'<div class="ipd-subtitle">基于 Kvale、Patton 与 IPR 框架的质性访谈事前体检工作台</div>'
    f'</div></div>'
    f'<div class="ipd-brand-pills">'
    f'<span class="ipd-pill ipd-pill-primary">词库：{_esc(domain_summary)}</span>'
    f'<span class="ipd-pill">中英双语</span>'
    f'<span class="ipd-pill">11 类提问缺陷 + RQ 矩阵</span>'
    f'</div></div>',
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 双栏诊室工作台：左编辑区（4.3） + 右体检报告看板（5.7）
# ---------------------------------------------------------------------------

left_col, right_col = st.columns([4.3, 5.7], gap="large")

with left_col:
    live_lines = len([ln for ln in st.session_state["protocol_text"].splitlines() if ln.strip()])
    meta_hint = f"当前 {live_lines} 行 · {_esc(st.session_state['source_name'])}" if live_lines else "支持粘贴、示例载入或上传文件"
    st.markdown(
        f'<div class="ipd-pane-head">'
        f'<div class="ipd-pane-title"><span class="ipd-step-badge">01</span>访谈提纲工作区</div>'
        f'<div class="ipd-pane-meta">{meta_hint}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    b1, b2, b3, b4 = st.columns([1.05, 1.05, 1.15, 0.7])
    with b1:
        st.button("中文示例", use_container_width=True, on_click=_load_example, args=("student_interview_zh.txt",))
    with b2:
        st.button("英文示例", use_container_width=True, on_click=_load_example, args=("student_interview_en.txt",))
    with b3:
        st.button("高分示范", use_container_width=True, on_click=_load_example, args=("student_interview_zh_revised.txt",))
    with b4:
        st.button("清空", use_container_width=True, on_click=_clear_editor)

    with st.expander("上传本地 .txt / .md 提纲文件", expanded=False):
        uploaded = st.file_uploader(
            "选择文件（上传后自动填入下方编辑框）",
            type=["txt", "md"],
            label_visibility="collapsed",
        )
        if uploaded is not None:
            sig = (uploaded.name, uploaded.size)
            if sig != st.session_state["last_upload_sig"]:
                st.session_state["protocol_text"] = uploaded.getvalue().decode("utf-8-sig", errors="replace")
                st.session_state["source_name"] = uploaded.name
                st.session_state["last_upload_sig"] = sig

    protocol_text = st.text_area(
        "提纲正文",
        key="protocol_text",
        height=440,
        label_visibility="collapsed",
        placeholder=(
            "# 学生英语学习体验访谈提纲\n"
            "RQ1 学生如何理解形成性评价\n"
            "RQ2 课堂反馈如何影响学习动机\n\n"
            "## 开场与背景\n"
            "1. 你是不是觉得英语这门课很重要？\n"
            "   - 追问：能举个例子吗？\n"
            "   [备注：先说明匿名与保密原则]"
        ),
    )

    has_report = st.session_state["current_report"] is not None
    has_baseline = st.session_state["baseline_report"] is not None

    if has_baseline:
        ac1, ac2, ac3 = st.columns([1.5, 1.1, 0.9])
    elif has_report:
        ac1, ac2 = st.columns([1.4, 1.2])
        ac3 = None
    else:
        ac1 = st.container()
        ac2 = ac3 = None

    with ac1:
        run_clicked = st.button(
            "开始诊断 / 复检",
            type="primary",
            use_container_width=True,
            disabled=not protocol_text.strip(),
        )
    if ac2 is not None:
        with ac2:
            if st.button("设为修订基线", use_container_width=True):
                st.session_state["baseline_report"] = st.session_state["current_report"]
                st.toast("已锁定当前诊断为基线！在左侧修改提纲后点击「开始诊断 / 复检」即可对比提升。")
                st.rerun()
    if ac3 is not None:
        with ac3:
            if st.button("清除基线", use_container_width=True):
                st.session_state["baseline_report"] = None
                st.rerun()

    if run_clicked:
        protocol = parse_protocol(protocol_text)
        if not protocol.questions:
            st.warning("未解析到主问题，请检查格式是否包含类似 `1. 你的问题` 的行。")
        else:
            config = RuleConfig(
                domains=selected_domains,
                extra_jargon=_parse_term_list(extra_jargon_raw),
                extra_sensitive=_parse_term_list(extra_sensitive_raw),
            )
            st.session_state["current_report"] = diagnose(protocol, config=config)
            if not st.session_state.get("source_name"):
                st.session_state["source_name"] = "pasted-protocol"
            st.rerun()

with right_col:
    report: DiagnosisReport | None = st.session_state["current_report"]
    baseline: DiagnosisReport | None = st.session_state["baseline_report"]
    source_name: str = st.session_state["source_name"]

    st.markdown(
        '<div class="ipd-pane-head">'
        '<div class="ipd-pane-title"><span class="ipd-step-badge">02</span>实时体检报告看板</div>'
        '<div class="ipd-pane-meta">'
        + (f"基线已锁定：{baseline.health_score:.1f} 分" if baseline is not None else "左侧修改后点击复检即可即时更新")
        + '</div></div>',
        unsafe_allow_html=True,
    )

    if report is None:
        rule_chips = "".join(f'<span class="ipd-rule-chip">{_esc(r.label)}</span>' for r in RULES)
        st.markdown(
            '<div class="ipd-empty">'
            '<div class="ipd-empty-icon">'
            '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#1B5E5A" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="M11 8v6"/><path d="M8 11h6"/>'
            '</svg></div>'
            '<h3>准备开始你的访谈提纲体检</h3>'
            '<p>在左侧粘贴提纲，或点击「中文示例 / 英文示例」一键体验。系统将逐条诊断主问题与追问缺陷，并生成研究问题覆盖矩阵与论文方法论摘要。</p>'
            '<div class="ipd-steps-grid">'
            '<div class="ipd-step-card"><b>1 · 导入提纲</b><span>粘贴文本、上传 .txt/.md 或一键载入内置中英示例</span></div>'
            '<div class="ipd-step-card"><b>2 · 逐条诊单</b><span>原文高亮命中片段，给出贴合原句的改写参考与 RQ 矩阵</span></div>'
            '<div class="ipd-step-card"><b>3 · 边改边复检</b><span>锁定基线后原地修改，直观追踪健康分提升并导出报告</span></div>'
            '</div>'
            f'<div class="ipd-rule-chips">{rule_chips}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        diff = compare_reports(baseline, report) if (baseline is not None and baseline is not report) else None
        low_m, high_m = report.estimated_minutes

        level_color = "#1B5E5A" if report.health_score >= 85 else "#B54708" if report.health_score >= 65 else "#B42318"
        level_bg = "#EBF5F4" if report.health_score >= 85 else "#FFFAEB" if report.health_score >= 65 else "#FEF3F2"
        level_text = "整体良好" if report.health_score >= 85 else "需要局部修订" if report.health_score >= 65 else "建议大幅修订"

        score_delta_html = _delta_badge(diff["score_delta"], f"{diff['score_delta']:+.1f} 分", True) if diff else ""
        issue_delta_html = _delta_badge(diff["issues_delta"], f"{diff['issues_delta']:+d}", False) if diff else ""
        probe_delta_html = _delta_badge(diff["probe_delta"], f"{diff['probe_delta']:+.0%}", True) if diff else ""

        rq_val = f"{report.metrics['rq_completeness']:.0%}" if report.protocol.research_questions else "未填"
        rq_sub = (
            f"共 {len(report.protocol.research_questions)} 个 RQ"
            if report.protocol.research_questions
            else "添加 RQ1 开启校验"
        )

        # Hero 总览卡片（含 SVG 半圆健康仪表盘）
        st.markdown(
            f'<div class="ipd-hero">'
            f'<div class="ipd-hero-top">'
            f'<div class="ipd-gauge-wrap">'
            f'{render_svg_gauge(report.health_score, width=176)}'
            f'<div class="ipd-level-row">'
            f'<span class="ipd-level-pill" style="color:{level_color};background:{level_bg};">{level_text}</span>'
            f'{score_delta_html}'
            f'</div></div>'
            f'<div class="ipd-kpi-grid">'
            f'<div class="ipd-kpi"><div class="ipd-kpi-label">主问题数 / 预计时长</div>'
            f'<div class="ipd-kpi-val-row"><span class="ipd-kpi-val">{report.protocol.question_count} 题</span>'
            f'<span class="ipd-kpi-sub">约 {low_m}–{high_m} 分钟</span></div></div>'
            f'<div class="ipd-kpi"><div class="ipd-kpi-label">检出缺陷总数</div>'
            f'<div class="ipd-kpi-val-row"><span class="ipd-kpi-val">{report.total_issues} 处</span>'
            f'{issue_delta_html}</div></div>'
            f'<div class="ipd-kpi"><div class="ipd-kpi-label">追问覆盖率（建议 ≥ 60%）</div>'
            f'<div class="ipd-kpi-val-row"><span class="ipd-kpi-val">{report.metrics["probe_coverage"]:.0%}</span>'
            f'{probe_delta_html}</div></div>'
            f'<div class="ipd-kpi"><div class="ipd-kpi-label">RQ 覆盖完整率</div>'
            f'<div class="ipd-kpi-val-row"><span class="ipd-kpi-val">{rq_val}</span>'
            f'<span class="ipd-kpi-sub">{rq_sub}</span></div></div>'
            f'</div></div>'
            f'<div class="ipd-verdict-strip">{_esc(verdict(report))}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # 修订前后对比条
        if diff is not None:
            changes = []
            for item in diff["by_code_delta"].values():
                sign = "+" if item["delta"] > 0 else ""
                changes.append(f"{item['label']} {item['before']}→{item['after']}（{sign}{item['delta']}）")
            change_text = "；".join(changes) if changes else "缺陷结构与基线一致"
            st.markdown(
                f'<div class="ipd-diff-banner">'
                f'<b>修订前后对比：</b>健康分 <b>{diff["score_before"]:.1f} → {diff["score_after"]:.1f}</b>（{diff["score_delta"]:+.1f}），'
                f'缺陷总数 <b>{diff["issues_before"]} → {diff["issues_after"]}</b>。<br/>'
                f'<span>变化明细：{_esc(change_text)}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

        # 三大内容页签
        tab_detail, tab_macro, tab_export = st.tabs(["逐条诊单", "宏观体检与 RQ 矩阵", "方法论摘要与导出"])

        # --- Tab 1: 诊单式逐条诊断 ---
        with tab_detail:
            sev_counts = {"all": len(report.diagnoses), "high": 0, "medium": 0, "low": 0, "none": 0}
            for diag in report.diagnoses:
                sev_counts[diag.max_severity] = sev_counts.get(diag.max_severity, 0) + 1

            filter_choice = st.radio(
                "按风险等级筛选",
                options=["all", "high", "medium", "low", "none"],
                format_func=lambda v: {
                    "all": f"全部 ({sev_counts['all']})",
                    "high": f"高风险 ({sev_counts['high']})",
                    "medium": f"中风险 ({sev_counts['medium']})",
                    "low": f"低风险 ({sev_counts['low']})",
                    "none": f"无缺陷 ({sev_counts['none']})",
                }[v],
                horizontal=True,
                label_visibility="collapsed",
            )

            visible = [d for d in report.diagnoses if filter_choice == "all" or d.max_severity == filter_choice]
            if not visible:
                st.caption("当前筛选条件下暂无问题。")
            else:
                cards_html: List[str] = []
                last_sec = None
                for diag in visible:
                    if diag.question.section and diag.question.section != last_sec:
                        cards_html.append(f'<div class="ipd-sec-divider">章节 · {_esc(diag.question.section)}</div>')
                        last_sec = diag.question.section
                    cards_html.append(_render_question_card(diag))
                st.markdown("".join(cards_html), unsafe_allow_html=True)

        # --- Tab 2: 宏观体检与 RQ 矩阵 ---
        with tab_macro:
            # 1. 宏观结构预警
            if not report.warnings:
                st.markdown(
                    '<div class="ipd-panel"><div class="ipd-panel-title">宏观结构预警</div>'
                    '<div class="ipd-ok-line" style="margin-top:0;">✓ 提纲整体结构良好，未触发宏观预警。</div></div>',
                    unsafe_allow_html=True,
                )
            else:
                warn_items = []
                for warn in report.warnings:
                    wc = _SEV_COLOR[warn.severity]
                    wf = _SEV_FILL[warn.severity]
                    wb = _SEV_BORDER[warn.severity]
                    warn_items.append(
                        f'<div class="ipd-warn-card" style="background:{wf};border:1px solid {wb};border-left:4px solid {wc};">'
                        f'<div class="ipd-warn-title" style="color:{wc};">[{warn.severity_label}风险] {_esc(warn.label)}</div>'
                        f'<div class="ipd-warn-body">{_esc(warn.detail)}</div>'
                        f'<div class="ipd-warn-body"><b>建议：</b>{_esc(warn.suggestion)}</div>'
                        f'</div>'
                    )
                st.markdown(
                    f'<div class="ipd-panel"><div class="ipd-panel-title">宏观结构预警</div>{"".join(warn_items)}</div>',
                    unsafe_allow_html=True,
                )

            # 2. 缺陷类型分布
            if not report.issue_counts_by_code:
                dist_body = '<div class="ipd-ok-line" style="margin-top:0;">✓ 未检出任何规则缺陷。</div>'
            else:
                sorted_counts = sorted(report.issue_counts_by_code.items(), key=lambda pair: (-pair[1], pair[0]))
                max_cnt = max(cnt for _, cnt in sorted_counts) or 1
                total_cnt = sum(cnt for _, cnt in sorted_counts) or 1
                bar_rows = []
                for code, cnt in sorted_counts:
                    rule = RULE_BY_CODE.get(code)
                    label = rule.label if rule else code
                    color = _SEV_COLOR.get(rule.severity if rule else "low", "#1D6F42")
                    width = max(8, int(round(cnt / max_cnt * 100)))
                    pct = int(round(cnt / total_cnt * 100))
                    bar_rows.append(
                        f'<div class="ipd-bar-row">'
                        f'<div class="ipd-bar-label">{_esc(label)}</div>'
                        f'<div class="ipd-bar-track"><div class="ipd-bar-fill" style="width:{width}%;background:{color};"></div></div>'
                        f'<div class="ipd-bar-count">{cnt} 处 ({pct}%)</div>'
                        f'</div>'
                    )
                dist_body = "".join(bar_rows)
            st.markdown(
                f'<div class="ipd-panel"><div class="ipd-panel-title">缺陷类型分布</div>{dist_body}</div>',
                unsafe_allow_html=True,
            )

            # 3. RQ 覆盖矩阵
            if not report.protocol.research_questions:
                st.markdown(
                    '<div class="ipd-panel"><div class="ipd-panel-title">研究问题覆盖矩阵（RQ Alignment）</div>'
                    '<div style="font-size:13px;color:#666A67;">当前提纲未标注研究问题，可在提纲顶部用 <code>RQ1 ...</code> 或 <code>研究问题1：...</code> 添加以开启覆盖核查。</div></div>',
                    unsafe_allow_html=True,
                )
            else:
                rq_rows = []
                for rq_idx, rq_text in enumerate(report.protocol.research_questions, start=1):
                    qs = report.rq_coverage.get(rq_idx, [])
                    if qs:
                        chips = "".join(f'<span class="ipd-rq-pill" style="margin-right:4px;">Q{q}</span>' for q in qs)
                        status_html = '<span class="ipd-status-ok">已覆盖</span>'
                    else:
                        chips = '<span style="color:#8B8E8B;">暂无呼应问题</span>'
                        status_html = '<span class="ipd-status-bad">漏测风险</span>'
                    rq_rows.append(
                        f'<tr><td><b>RQ{rq_idx}</b> · {_esc(rq_text)}</td><td>{chips}</td><td>{status_html}</td></tr>'
                    )
                st.markdown(
                    f'<div class="ipd-panel"><div class="ipd-panel-title">研究问题覆盖矩阵（RQ Alignment）</div>'
                    f'<table class="ipd-rq-table"><thead><tr><th>研究问题</th><th>对应访谈题</th><th>状态</th></tr></thead>'
                    f'<tbody>{"".join(rq_rows)}</tbody></table></div>',
                    unsafe_allow_html=True,
                )

        # --- Tab 3: 方法论摘要与多格式导出 ---
        with tab_export:
            snippet = generate_methodology_snippet(report)
            st.markdown(
                f'<div class="ipd-panel-title" style="margin-top:4px;">论文方法论核查参考片段</div>'
                f'<div class="ipd-cite-card">{_esc(snippet)}</div>',
                unsafe_allow_html=True,
            )
            with st.expander("展开纯文本一键复制框", expanded=False):
                st.code(snippet, language=None)

            st.markdown('<div class="ipd-panel-title" style="margin-top:16px;">导出完整报告</div>', unsafe_allow_html=True)
            row1_c1, row1_c2, row1_c3 = st.columns(3)
            with row1_c1:
                st.download_button(
                    "📄 HTML 交互报告",
                    data=generate_html(report, source_name),
                    file_name="diagnosis.html",
                    mime="text/html",
                    use_container_width=True,
                )
            with row1_c2:
                st.download_button(
                    "📝 带批注修订版",
                    data=generate_revised_protocol(report),
                    file_name="protocol_revised.txt",
                    mime="text/plain",
                    use_container_width=True,
                )
            with row1_c3:
                st.download_button(
                    "📑 Markdown 报告",
                    data=generate_markdown(report, source_name),
                    file_name="diagnosis.md",
                    mime="text/markdown",
                    use_container_width=True,
                )

            row2_c1, row2_c2, _ = st.columns(3)
            with row2_c1:
                st.download_button(
                    "📊 缺陷清单 CSV",
                    data=generate_issues_csv(report),
                    file_name="issues.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with row2_c2:
                st.download_button(
                    "🧩 结构化 JSON",
                    data=generate_json(report, source_name),
                    file_name="diagnosis.json",
                    mime="application/json",
                    use_container_width=True,
                )
