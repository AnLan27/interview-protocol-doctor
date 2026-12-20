"""报告导出：Markdown 诊断报告、带批注修订版提纲、CSV、自包含 HTML。"""

from __future__ import annotations

import csv
import html
import io
from datetime import datetime
from pathlib import Path
from typing import Dict

from .diagnoser import DiagnosisReport

_SEVERITY_COLOR = {"high": "#A32D2D", "medium": "#854F0B", "low": "#3B6D11"}
_SEVERITY_FILL = {"high": "#FCEBEB", "medium": "#FAEEDA", "low": "#EAF3DE"}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


# ---------------------------------------------------------------------------
# 一行结论
# ---------------------------------------------------------------------------

def verdict(report: DiagnosisReport) -> str:
    """给出一句总体判断。"""
    score = report.health_score
    total = len(report.diagnoses)
    issues = report.total_issues
    if score >= 85:
        level = "整体良好"
    elif score >= 65:
        level = "需要局部修订"
    else:
        level = "建议大幅修订"
    return (
        f"{level}：{total} 个问题共发现 {issues} 处缺陷，健康分 {score:.1f}/100。"
    )


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def generate_markdown(report: DiagnosisReport, source: str = "protocol.txt") -> str:
    protocol = report.protocol
    lines = [
        "# 访谈提纲诊断报告",
        "",
        f"- 提纲：{protocol.title or source}",
        f"- 语言：{protocol.language}",
        f"- 问题数：{protocol.question_count}",
        f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M}",
        "",
        "## 总体结论",
        "",
        verdict(report),
        "",
        "## 整体指标",
        "",
        "| 指标 | 数值 | 说明 |",
        "| --- | --- | --- |",
    ]
    for key in ("health_score", "issues_per_question", "leading_ratio", "closed_ratio", "probe_coverage", "rq_alignment"):
        value = report.metrics.get(key, 0)
        display = f"{value:.1f}" if key == "health_score" else f"{value:.1%}" if isinstance(value, float) and value <= 1 else str(value)
        lines.append(f"| {report.metric_notes.get(key, key)} | {display} | |")

    lines += ["", "## 逐条诊断", ""]
    if protocol.research_questions:
        lines += ["**研究问题**", ""]
        for index, rq in enumerate(protocol.research_questions, start=1):
            lines.append(f"- RQ{index}：{rq}")
        lines.append("")

    for diagnosis in report.diagnoses:
        question = diagnosis.question
        lines.append(f"### 问题 {question.index}（风险：{diagnosis.risk_label}）")
        lines.append("")
        lines.append(f"> {question.text}")
        lines.append("")
        for probe in question.probes:
            lines.append(f"> 　└ 追问：{probe}")
        if question.probes:
            lines.append("")
        if diagnosis.aligned_rqs:
            lines.append(f"对应研究问题：{', '.join('RQ' + str(i) for i in diagnosis.aligned_rqs)}")
            lines.append("")
        if not diagnosis.issues:
            lines += ["未发现明显缺陷。", ""]
            continue
        lines.append("| 缺陷 | 等级 | 命中片段 | 原因 | 修改建议 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for issue in diagnosis.issues:
            lines.append(
                "| {label} | {sev} | {ev} | {reason} | {sug} |".format(
                    label=issue.label,
                    sev=issue.severity_label,
                    ev=_esc(issue.evidence).replace("|", "\\|"),
                    reason=_esc(issue.reason).replace("|", "\\|"),
                    sug=_esc(issue.suggestion).replace("|", "\\|"),
                )
            )
        lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 带批注修订版提纲
# ---------------------------------------------------------------------------

def generate_revised_protocol(report: DiagnosisReport) -> str:
    """生成带批注的修订版提纲，研究者可直接对照修改。"""
    protocol = report.protocol
    lines = []
    if protocol.title:
        lines += [f"# {protocol.title}", ""]
    lines.append("> 批注版：每条问题下方列出诊断建议，修改后删除批注即可使用。")
    lines.append("")

    if protocol.research_questions:
        for index, rq in enumerate(protocol.research_questions, start=1):
            lines.append(f"RQ{index} {rq}")
        lines.append("")

    for diagnosis in report.diagnoses:
        question = diagnosis.question
        lines.append(f"{question.index}. {question.text}")
        for probe in question.probes:
            lines.append(f"   - 追问：{probe}")
        if diagnosis.issues:
            lines.append(f"   【诊断：{diagnosis.risk_label}风险】")
            for issue in diagnosis.issues:
                lines.append(f"     - {issue.label}（{issue.severity_label}）：{issue.suggestion}")
        lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------

def generate_issues_csv(report: DiagnosisReport) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["问题序号", "问题原文", "缺陷类型", "风险等级", "命中片段", "修改建议"])
    for diagnosis in report.diagnoses:
        for issue in diagnosis.issues:
            writer.writerow(
                [
                    diagnosis.question.index,
                    diagnosis.question.text,
                    issue.label,
                    issue.severity_label,
                    issue.evidence,
                    issue.suggestion,
                ]
            )
    return "\ufeff" + buffer.getvalue()


# ---------------------------------------------------------------------------
# HTML（自包含 + 内联 SVG 图表）
# ---------------------------------------------------------------------------

def _svg_gauge(score: float) -> str:
    """健康分半圆仪表盘。"""
    radius = 70
    cx, cy = 100, 90
    color = "#1D9E75" if score >= 85 else "#BA7517" if score >= 65 else "#A32D2D"
    import math
    angle = math.pi * (1 - score / 100)
    x = cx + radius * math.cos(angle)
    y = cy - radius * math.sin(angle)
    large = 1 if score > 50 else 0
    return (
        f'<svg viewBox="0 0 200 110" width="200" role="img" aria-label="健康分 {score}">'
        f'<path d="M {cx-radius} {cy} A {radius} {radius} 0 0 1 {cx+radius} {cy}" '
        f'fill="none" stroke="#F1EFE8" stroke-width="14" stroke-linecap="round"/>'
        f'<path d="M {cx-radius} {cy} A {radius} {radius} 0 {large} 1 {x:.1f} {y:.1f}" '
        f'fill="none" stroke="{color}" stroke-width="14" stroke-linecap="round"/>'
        f'<text x="{cx}" y="{cy-8}" font-size="30" font-weight="500" fill="#2C2C2A" '
        f'text-anchor="middle">{score:.0f}</text>'
        f'<text x="{cx}" y="{cy+16}" font-size="12" fill="#5F5E5A" text-anchor="middle">健康分</text>'
        f'</svg>'
    )


def generate_html(report: DiagnosisReport, source: str = "protocol.txt") -> str:
    protocol = report.protocol
    cards = []
    for key, label in (
        ("question_count", "问题数"),
        ("issue_count", "缺陷总数"),
        ("probe_coverage", "追问覆盖率"),
        ("rq_alignment", "研究问题呼应率"),
    ):
        value = report.metrics.get(key, 0)
        display = f"{value:.0%}" if isinstance(value, float) and value <= 1 and key != "question_count" else f"{value:.0f}"
        cards.append(
            f'<div class="card"><div class="label">{label}</div>'
            f'<div class="value">{display}</div></div>'
        )

    question_blocks = []
    for diagnosis in report.diagnoses:
        question = diagnosis.question
        issues_html = []
        for issue in diagnosis.issues:
            color = _SEVERITY_COLOR[issue.severity]
            fill = _SEVERITY_FILL[issue.severity]
            issues_html.append(
                '<div class="issue" style="background:' + fill + '">'
                f'<div class="issue-head"><span style="color:{color}">{_esc(issue.label)}</span>'
                f'<span class="sev" style="color:{color}">{issue.severity_label}风险 · 命中「{_esc(issue.evidence)}」</span></div>'
                f'<div class="issue-body"><b>为什么：</b>{_esc(issue.reason)}</div>'
                f'<div class="issue-body"><b>怎么改：</b>{_esc(issue.suggestion)}</div>'
                '</div>'
            )
        probes = "".join(f'<div class="probe">└ 追问：{_esc(p)}</div>' for p in question.probes)
        rq = ""
        if diagnosis.aligned_rqs:
            rq = '<div class="rq">对应 ' + ", ".join(f"RQ{i}" for i in diagnosis.aligned_rqs) + "</div>"
        question_blocks.append(
            '<div class="question">'
            f'<div class="q-head">问题 {question.index} <span class="risk">风险：{diagnosis.risk_label}</span></div>'
            f'<div class="q-text">{_esc(question.text)}</div>'
            f'{probes}{rq}'
            + ("".join(issues_html) if issues_html else '<div class="ok">未发现明显缺陷</div>')
            + '</div>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>访谈提纲诊断报告</title>
<style>
body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
        color: #2C2C2A; background: #FFFFFF; margin: 0; padding: 32px 24px; }}
main {{ max-width: 920px; margin: 0 auto; }}
h1 {{ font-size: 24px; font-weight: 500; margin: 0 0 8px; }}
h2 {{ font-size: 17px; font-weight: 500; margin: 30px 0 12px; }}
.meta {{ color: #5F5E5A; font-size: 13px; margin-bottom: 24px; }}
.top {{ display: flex; gap: 32px; align-items: center; }}
.cards {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; flex: 1; }}
.card {{ border: 1px solid #D3D1C7; border-radius: 12px; padding: 14px; }}
.label {{ font-size: 12px; color: #5F5E5A; }}
.value {{ font-size: 22px; font-weight: 500; margin-top: 4px; }}
.verdict {{ background: #F1EFE8; border-radius: 12px; padding: 16px; font-size: 14px; margin-top: 16px; }}
.question {{ border: 1px solid #D3D1C7; border-radius: 12px; padding: 18px; margin-bottom: 14px; }}
.q-head {{ font-size: 13px; font-weight: 500; color: #5F5E5A; }}
.risk {{ font-weight: 400; margin-left: 8px; }}
.q-text {{ font-size: 15px; margin: 10px 0; }}
.probe {{ font-size: 13px; color: #5F5E5A; margin: 4px 0; }}
.rq {{ font-size: 12px; color: #185FA5; margin-top: 8px; }}
.issue {{ border-radius: 8px; padding: 12px 14px; margin-top: 10px; }}
.issue-head {{ display: flex; justify-content: space-between; font-size: 13px; font-weight: 500; }}
.sev {{ font-weight: 400; font-size: 12px; }}
.issue-body {{ font-size: 12px; margin-top: 6px; line-height: 1.6; }}
.ok {{ font-size: 13px; color: #3B6D11; margin-top: 8px; }}
footer {{ color: #888780; font-size: 12px; margin-top: 32px; }}
</style>
</head>
<body>
<main>
<h1>访谈提纲诊断报告</h1>
<div class="meta">提纲：{_esc(protocol.title or source)}　·　语言：{_esc(protocol.language)}　·　生成时间：{datetime.now():%Y-%m-%d %H:%M}</div>
<div class="top">
<div>{_svg_gauge(report.health_score)}</div>
<div class="cards">{''.join(cards)}</div>
</div>
<div class="verdict">{_esc(verdict(report))}</div>
<h2>逐条诊断</h2>
{''.join(question_blocks)}
<footer>由 Interview Protocol Doctor 生成 · 规则化诊断仅作提纲自查参考，最终措辞由研究者决定</footer>
</main>
</body>
</html>
"""


def save_all(report: DiagnosisReport, outdir: str | Path, source: str = "protocol.txt") -> Dict[str, str]:
    directory = Path(outdir)
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {
        "markdown": directory / "diagnosis.md",
        "revised": directory / "protocol_revised.txt",
        "csv": directory / "issues.csv",
        "html": directory / "diagnosis.html",
    }
    outputs["markdown"].write_text(generate_markdown(report, source), encoding="utf-8")
    outputs["revised"].write_text(generate_revised_protocol(report), encoding="utf-8")
    outputs["csv"].write_text(generate_issues_csv(report), encoding="utf-8")
    outputs["html"].write_text(generate_html(report, source), encoding="utf-8")
    return {key: str(path) for key, path in outputs.items()}
