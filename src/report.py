"""报告导出：Markdown 诊断报告、带批注修订版提纲、CSV、JSON、自包含 HTML。"""

from __future__ import annotations

import csv
import html
import io
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .diagnoser import DiagnosisReport
from .rules import DOMAIN_PACKS, RULE_BY_CODE

_SEVERITY_COLOR = {"high": "#B42318", "medium": "#B54708", "low": "#1D6F42"}
_SEVERITY_FILL = {"high": "#FEF3F2", "medium": "#FFFAEB", "low": "#ECFDF3"}
_SEVERITY_BORDER = {"high": "#FECDCA", "medium": "#FEDF89", "low": "#ABEFC6"}

_METRIC_LABELS = {
    "health_score": "综合健康分",
    "issues_per_question": "平均每题缺陷数",
    "leading_ratio": "引导性问题占比",
    "closed_ratio": "封闭/是非题占比",
    "probe_coverage": "追问覆盖率",
    "rq_alignment": "研究问题呼应率",
    "rq_completeness": "研究问题覆盖完整率",
}

_RATIO_KEYS = {"leading_ratio", "closed_ratio", "probe_coverage", "rq_alignment", "rq_completeness"}
_INT_KEYS = {"question_count", "issue_count"}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _md_cell(value: object) -> str:
    """安全转义 Markdown 表格单元格（避免 HTML 实体破坏英文撇号）。"""
    return str(value).replace("\r\n", " ").replace("\n", " ").replace("|", "\\|")


def _format_metric(key: str, value: float) -> str:
    if key == "health_score":
        return f"{value:.1f} / 100"
    if key in _INT_KEYS:
        return f"{int(round(value))}"
    if key in _RATIO_KEYS:
        return f"{value:.1%}"
    return f"{value:.2f}"


def highlight_html(text: str, matches: Sequence[str], css_class: str = "hl") -> str:
    """在安全 HTML 转义的同时，高亮文本中命中的片段。"""
    if not matches:
        return _esc(text)

    # 长片段优先，避免短片段截断长片段
    unique_terms = sorted({m for m in matches if m}, key=len, reverse=True)
    if not unique_terms:
        return _esc(text)

    spans: List[Tuple[int, int]] = []
    for term in unique_terms:
        for match in re.finditer(re.escape(term), text, re.IGNORECASE):
            s, e = match.start(), match.end()
            if not any(not (e <= es or s >= ee) for es, ee in spans):
                spans.append((s, e))

    if not spans:
        return _esc(text)

    spans.sort(key=lambda item: item[0])
    parts: List[str] = []
    cursor = 0
    for s, e in spans:
        if s > cursor:
            parts.append(_esc(text[cursor:s]))
        parts.append(f'<mark class="{_esc(css_class)}">{_esc(text[s:e])}</mark>')
        cursor = e
    if cursor < len(text):
        parts.append(_esc(text[cursor:]))
    return "".join(parts)


# ---------------------------------------------------------------------------
# 一行结论 & 论文方法论核查摘要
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
    low_m, high_m = report.estimated_minutes
    duration_part = f"，预计访谈时长 {low_m}–{high_m} 分钟" if high_m > 0 else ""
    return (
        f"{level}：{total} 个主问题共发现 {issues} 处缺陷，健康分 {score:.1f}/100{duration_part}。"
    )


def generate_methodology_snippet(report: DiagnosisReport) -> str:
    """生成可直接参考写入论文方法论部分的提纲系统核查说明（中/英自动适配）。"""
    protocol = report.protocol
    total_q = protocol.question_count
    rq_count = len(protocol.research_questions)
    score = report.health_score
    probe_cov = report.metrics.get("probe_coverage", 0.0)
    rq_comp = report.metrics.get("rq_completeness", 0.0)
    top_issues = sorted(report.issue_counts_by_code.items(), key=lambda item: -item[1])[:3]

    if protocol.language == "en":
        issue_desc = (
            ", ".join(f"{code.replace('_', ' ')} ({cnt})" for code, cnt in top_issues)
            if top_issues
            else "no major structural or wording defects"
        )
        rq_part = (
            f" Research-question alignment check verified {rq_comp:.0%} coverage across {rq_count} research question(s)."
            if rq_count
            else ""
        )
        return (
            f"Prior to data collection, the semi-structured interview protocol ({total_q} main questions) "
            f"underwent a systematic pre-interview protocol audit informed by Kvale & Brinkmann (2015), "
            f"Patton (2015), and Castillo-Montoya's (2016) Interview Protocol Refinement (IPR) framework "
            f"using Interview Protocol Doctor. The audit achieved a protocol health score of {score:.1f}/100 "
            f"with a {probe_cov:.0%} probe coverage rate, flagging {report.total_issues} issue(s) "
            f"({issue_desc}) for targeted refinement.{rq_part}"
        )

    issue_desc_zh = (
        "、".join(
            f"{RULE_BY_CODE[code].label}（{cnt} 处）" if code in RULE_BY_CODE else f"{code}（{cnt} 处）"
            for code, cnt in top_issues
        )
        if top_issues
        else "未检出明显措辞或结构缺陷"
    )
    rq_part_zh = (
        f"同时对照 {rq_count} 个研究问题完成了覆盖矩阵校验，研究问题覆盖完整率为 {rq_comp:.0%}。"
        if rq_count
        else ""
    )
    return (
        f"在正式数据收集前，本研究参照 Kvale & Brinkmann（2015）、Patton（2015）的质性提问原则与 "
        f"Castillo-Montoya（2016）访谈提纲优化框架（IPR），借助 Interview Protocol Doctor 对含 {total_q} 个主问题的"
        f"半结构化访谈提纲进行了系统化核查。当前提纲综合健康分为 {score:.1f}/100，追问覆盖率为 {probe_cov:.0%}，"
        f"共检出 {report.total_issues} 处风险点（主要涉及：{issue_desc_zh}），据此开展针对性修订以确保访谈问题中性、聚焦且可深入追问。"
        f"{rq_part_zh}"
    )


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def generate_markdown(report: DiagnosisReport, source: str = "protocol.txt") -> str:
    protocol = report.protocol
    domain_labels = "、".join(
        DOMAIN_PACKS[d].label for d in report.active_domains if d in DOMAIN_PACKS
    ) or "无"
    low_m, high_m = report.estimated_minutes

    lines = [
        "# 访谈提纲诊断报告",
        "",
        f"- 提纲：{protocol.title or source}",
        f"- 语言：{protocol.language}",
        f"- 问题数：{protocol.question_count}（预计访谈时长：{low_m}–{high_m} 分钟）",
        f"- 启用学科词库：{domain_labels}",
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
    metric_keys = [
        "health_score",
        "issues_per_question",
        "leading_ratio",
        "closed_ratio",
        "probe_coverage",
        "rq_alignment",
    ]
    if protocol.research_questions:
        metric_keys.append("rq_completeness")

    for key in metric_keys:
        value = report.metrics.get(key, 0.0)
        lines.append(
            f"| {_METRIC_LABELS.get(key, key)} | {_format_metric(key, value)} | {_md_cell(report.metric_notes.get(key, ''))} |"
        )

    if report.warnings:
        lines += ["", "## 宏观结构预警", ""]
        for warn in report.warnings:
            lines.append(f"- **[{warn.severity_label}风险] {warn.label}**：{warn.detail}")
            lines.append(f"  - 建议：{warn.suggestion}")

    if protocol.research_questions:
        lines += ["", "## 研究问题覆盖矩阵（RQ Alignment）", ""]
        lines.append("| 研究问题 | 覆盖访谈题 | 状态 |")
        lines.append("| --- | --- | --- |")
        for rq_idx, rq_text in enumerate(protocol.research_questions, start=1):
            qs = report.rq_coverage.get(rq_idx, [])
            q_str = ", ".join(f"Q{q}" for q in qs) if qs else "—"
            status = "已覆盖" if qs else "未覆盖（漏测风险）"
            lines.append(f"| RQ{rq_idx}：{_md_cell(rq_text)} | {q_str} | {status} |")

    lines += ["", "## 逐条诊断", ""]
    last_section = None
    for diagnosis in report.diagnoses:
        question = diagnosis.question
        if question.section and question.section != last_section:
            lines += [f"### 章节：{question.section}", ""]
            last_section = question.section

        closing_tag = " · 收尾题" if diagnosis.is_closing else ""
        lines.append(f"#### 问题 {question.index}（风险：{diagnosis.risk_label}{closing_tag}）")
        lines.append("")
        lines.append(f"> {question.text}")
        lines.append("")
        for probe in question.probes:
            lines.append(f"> 　└ 追问：{probe}")
        for note in question.notes:
            lines.append(f"> 　[备注：{note}]")
        if question.probes or question.notes:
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
                    label=_md_cell(issue.label),
                    sev=issue.severity_label,
                    ev=_md_cell(issue.evidence),
                    reason=_md_cell(issue.reason),
                    sug=_md_cell(issue.suggestion),
                )
            )
        lines.append("")

    lines += [
        "## 论文方法论参考片段",
        "",
        f"> {generate_methodology_snippet(report)}",
        "",
    ]

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 带批注修订版提纲
# ---------------------------------------------------------------------------

def generate_revised_protocol(report: DiagnosisReport) -> str:
    """生成带批注的修订版提纲，保留原有章节与备注，研究者可直接对照修改。"""
    protocol = report.protocol
    lines = []
    if protocol.title:
        lines += [f"# {protocol.title}", ""]
    lines.append("> 批注版：每条问题下方列出诊断建议，修改后删除【诊断】批注行即可用于正式访谈。")
    lines.append("")

    if protocol.research_questions:
        for index, rq in enumerate(protocol.research_questions, start=1):
            lines.append(f"RQ{index} {rq}")
        lines.append("")

    if report.warnings:
        lines.append("【整份提纲宏观提醒】")
        for warn in report.warnings:
            lines.append(f"  - [{warn.severity_label}] {warn.label}：{warn.detail}")
        lines.append("")

    last_section = None
    for diagnosis in report.diagnoses:
        question = diagnosis.question
        if question.section and question.section != last_section:
            lines += [f"## {question.section}", ""]
            last_section = question.section

        lines.append(f"{question.index}. {question.text}")
        for probe in question.probes:
            lines.append(f"   - 追问：{probe}")
        for note in question.notes:
            lines.append(f"   [备注：{note}]")
        if diagnosis.issues:
            lines.append(f"   【诊断：{diagnosis.risk_label}风险】")
            for issue in diagnosis.issues:
                lines.append(
                    f"     - {issue.label}（{issue.severity_label} · 命中「{issue.evidence}」）：{issue.suggestion}"
                )
        lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CSV & JSON
# ---------------------------------------------------------------------------

def generate_issues_csv(report: DiagnosisReport) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["问题序号", "章节", "定位", "问题原文", "缺陷类型", "风险等级", "命中片段", "修改建议"])
    for diagnosis in report.diagnoses:
        for issue in diagnosis.issues:
            target_label = f"追问{issue.probe_index}" if issue.target == "probe" and issue.probe_index else "主问题"
            writer.writerow(
                [
                    diagnosis.question.index,
                    diagnosis.question.section,
                    target_label,
                    diagnosis.question.text,
                    issue.label,
                    issue.severity_label,
                    issue.evidence,
                    issue.suggestion,
                ]
            )
    return "\ufeff" + buffer.getvalue()


def generate_json(report: DiagnosisReport, source: str = "protocol.txt") -> str:
    """导出结构化 JSON 报告，便于脚本或外部工作流集成。"""
    protocol = report.protocol
    payload = {
        "source": source,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "title": protocol.title,
        "language": protocol.language,
        "active_domains": report.active_domains,
        "estimated_minutes": {
            "min": report.estimated_minutes[0],
            "max": report.estimated_minutes[1],
        },
        "verdict": verdict(report),
        "metrics": report.metrics,
        "issue_counts_by_code": report.issue_counts_by_code,
        "research_questions": [
            {
                "index": idx,
                "text": rq,
                "covered_by_questions": report.rq_coverage.get(idx, []),
                "covered": bool(report.rq_coverage.get(idx)),
            }
            for idx, rq in enumerate(protocol.research_questions, start=1)
        ],
        "warnings": [
            {
                "code": w.code,
                "label": w.label,
                "severity": w.severity,
                "detail": w.detail,
                "suggestion": w.suggestion,
            }
            for w in report.warnings
        ],
        "diagnoses": [
            {
                "index": d.question.index,
                "original_label": d.question.original_label,
                "section": d.question.section,
                "text": d.question.text,
                "probes": d.question.probes,
                "notes": d.question.notes,
                "is_closing": d.is_closing,
                "max_severity": d.max_severity,
                "aligned_rqs": d.aligned_rqs,
                "issues": [
                    {
                        "code": issue.code,
                        "label": issue.label,
                        "severity": issue.severity,
                        "target": issue.target,
                        "probe_index": issue.probe_index,
                        "evidence": issue.evidence,
                        "matches": issue.matches,
                        "reason": issue.reason,
                        "suggestion": issue.suggestion,
                    }
                    for issue in d.issues
                ],
            }
            for d in report.diagnoses
        ],
        "methodology_snippet": generate_methodology_snippet(report),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------
# HTML（自包含 + 内联 SVG 仪表盘 + 缺陷分布 + RQ 矩阵 + 交互筛选 + 打印样式）
# ---------------------------------------------------------------------------

def _svg_gauge(score: float, width: int = 200) -> str:
    """健康分半圆仪表盘（温润学术青/琥珀/砖红色系，修复 large-arc-flag 与 0/100 边界）。"""
    clamped = max(0.0, min(100.0, float(score)))
    radius = 70
    cx, cy = 100, 90
    color = "#1B5E5A" if clamped >= 85 else "#B54708" if clamped >= 65 else "#B42318"

    arc_path = ""
    if clamped > 0:
        if clamped >= 100:
            x, y = float(cx + radius), float(cy)
        else:
            angle = math.pi * (1.0 - clamped / 100.0)
            x = cx + radius * math.cos(angle)
            y = cy - radius * math.sin(angle)
        # 半圆弧扫描角始终 <= 180°，large-arc-flag 恒为 0
        arc_path = (
            f'<path d="M {cx - radius} {cy} A {radius} {radius} 0 0 1 {x:.1f} {y:.1f}" '
            f'fill="none" stroke="{color}" stroke-width="14" stroke-linecap="round"/>'
        )

    return (
        f'<svg viewBox="0 0 200 116" width="{width}" role="img" aria-label="健康分 {clamped:.1f}">'
        f'<path d="M {cx - radius} {cy} A {radius} {radius} 0 0 1 {cx + radius} {cy}" '
        f'fill="none" stroke="#EAE5DA" stroke-width="14" stroke-linecap="round"/>'
        f"{arc_path}"
        f'<text x="{cx}" y="{cy - 8}" font-size="32" font-weight="700" fill="#232524" '
        f'font-family="ui-sans-serif, -apple-system, Segoe UI, Microsoft YaHei, sans-serif" '
        f'text-anchor="middle">{clamped:.0f}</text>'
        f'<text x="{cx}" y="{cy + 16}" font-size="11.5" fill="#6B6E6B" letter-spacing="0.5" '
        f'text-anchor="middle">健康分 / 100</text>'
        f"</svg>"
    )


render_svg_gauge = _svg_gauge


def _render_distribution_bars(report: DiagnosisReport) -> str:
    if not report.issue_counts_by_code:
        return '<div class="ok-box">所有主问题与追问均未检出明显规则缺陷。</div>'

    items = sorted(report.issue_counts_by_code.items(), key=lambda pair: (-pair[1], pair[0]))
    max_cnt = max(cnt for _, cnt in items) or 1
    rows = []
    for code, cnt in items:
        rule = RULE_BY_CODE.get(code)
        label = rule.label if rule else code
        sev = rule.severity if rule else "low"
        color = _SEVERITY_COLOR.get(sev, "#3B6D11")
        width = max(8, int(round(cnt / max_cnt * 100)))
        rows.append(
            '<div class="bar-row">'
            f'<div class="bar-label">{_esc(label)}</div>'
            '<div class="bar-track">'
            f'<div class="bar-fill" style="width:{width}%;background:{color}"></div>'
            "</div>"
            f'<div class="bar-count">{cnt} 处</div>'
            "</div>"
        )
    return '<div class="bars">' + "".join(rows) + "</div>"


def _render_rq_matrix(report: DiagnosisReport) -> str:
    rqs = report.protocol.research_questions
    if not rqs:
        return ""
    rows = []
    for rq_idx, rq_text in enumerate(rqs, start=1):
        qs = report.rq_coverage.get(rq_idx, [])
        if qs:
            badges = "".join(f'<span class="q-chip">Q{q}</span>' for q in qs)
            status = '<span class="status-ok">已覆盖</span>'
        else:
            badges = '<span class="muted">暂无呼应问题</span>'
            status = '<span class="status-bad">漏测风险</span>'
        rows.append(
            "<tr>"
            f"<td><b>RQ{rq_idx}</b> · {_esc(rq_text)}</td>"
            f"<td>{badges}</td>"
            f"<td>{status}</td>"
            "</tr>"
        )
    return (
        "<h2>研究问题覆盖矩阵（RQ Alignment）</h2>"
        '<table class="rq-table">'
        "<thead><tr><th>研究问题</th><th>对应访谈问题</th><th>状态</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def generate_html(report: DiagnosisReport, source: str = "protocol.txt") -> str:
    protocol = report.protocol
    low_m, high_m = report.estimated_minutes
    domain_labels = "、".join(
        DOMAIN_PACKS[d].label for d in report.active_domains if d in DOMAIN_PACKS
    ) or "无"

    cards = []
    for key, label in (
        ("question_count", "主问题数"),
        ("issue_count", "缺陷总数"),
        ("probe_coverage", "追问覆盖率"),
        ("rq_alignment", "研究问题呼应率"),
    ):
        value = report.metrics.get(key, 0.0)
        display = _format_metric(key, value)
        cards.append(
            f'<div class="card"><div class="label">{label}</div>'
            f'<div class="value">{display}</div></div>'
        )

    warnings_html = ""
    if report.warnings:
        warn_items = []
        for warn in report.warnings:
            color = _SEVERITY_COLOR[warn.severity]
            fill = _SEVERITY_FILL[warn.severity]
            warn_items.append(
                f'<div class="warn" style="background:{fill};border-left:4px solid {color}">'
                f'<div class="warn-head" style="color:{color}">[{warn.severity_label}风险] {_esc(warn.label)}</div>'
                f'<div class="warn-body">{_esc(warn.detail)}</div>'
                f'<div class="warn-body"><b>建议：</b>{_esc(warn.suggestion)}</div>'
                "</div>"
            )
        warnings_html = "<h2>宏观结构预警</h2>" + "".join(warn_items)

    question_blocks = []
    last_section = None
    for diagnosis in report.diagnoses:
        question = diagnosis.question
        if question.section and question.section != last_section:
            question_blocks.append(f'<div class="sec-title">章节 · {_esc(question.section)}</div>')
            last_section = question.section

        issues_html = []
        probe_matches_map: Dict[int, List[str]] = {}
        for issue in diagnosis.issues:
            if issue.target == "probe" and issue.probe_index:
                probe_matches_map.setdefault(issue.probe_index, []).extend(issue.matches)
            color = _SEVERITY_COLOR[issue.severity]
            fill = _SEVERITY_FILL[issue.severity]
            border = _SEVERITY_BORDER[issue.severity]
            issues_html.append(
                f'<div class="issue" style="background:{fill};border:1px solid {border}">'
                f'<div class="issue-head"><span class="issue-tag" style="color:{color}">● {_esc(issue.label)}</span>'
                f'<span class="sev" style="color:{color}">{issue.severity_label}风险 · 命中「{_esc(issue.evidence)}」</span></div>'
                f'<div class="issue-body"><b>为什么：</b>{_esc(issue.reason)}</div>'
                f'<div class="issue-body"><b>怎么改：</b>{_esc(issue.suggestion)}</div>'
                "</div>"
            )

        probes = "".join(
            f'<div class="probe"><span class="probe-prefix">└ 追问</span>{highlight_html(p, probe_matches_map.get(idx, []))}</div>'
            for idx, p in enumerate(question.probes, start=1)
        )
        notes = "".join(f'<div class="note">备注：{_esc(n)}</div>' for n in question.notes)
        rq = ""
        if diagnosis.aligned_rqs:
            rq = '<span class="rq-group">' + "".join(f'<span class="rq-pill">RQ{i}</span>' for i in diagnosis.aligned_rqs) + "</span>"
        closing_badge = '<span class="badge-closing">收尾题</span>' if diagnosis.is_closing else ""
        sev_cls = f"sev-{diagnosis.max_severity}"
        risk_color = _SEVERITY_COLOR.get(diagnosis.max_severity, "#1B5E5A")
        risk_fill = _SEVERITY_FILL.get(diagnosis.max_severity, "#EBF5F4")

        question_blocks.append(
            f'<div class="question {sev_cls}" data-severity="{diagnosis.max_severity}" style="border-left:4px solid {risk_color}">'
            f'<div class="q-head">'
            f'<div class="q-head-left"><span class="q-num">Q{question.index}</span>'
            f'<span class="risk-pill" style="color:{risk_color};background:{risk_fill}">{diagnosis.risk_label}风险</span>{closing_badge}</div>'
            f'{rq}</div>'
            f'<div class="q-text">{highlight_html(question.text, diagnosis.question_highlights)}</div>'
            f"{probes}{notes}"
            + ("".join(issues_html) if issues_html else '<div class="ok">✓ 未发现明显提问缺陷</div>')
            + "</div>"
        )

    methodology_html = _esc(generate_methodology_snippet(report))
    level_color = "#1B5E5A" if report.health_score >= 85 else "#B54708" if report.health_score >= 65 else "#B42318"
    level_bg = "#EBF5F4" if report.health_score >= 85 else "#FFFAEB" if report.health_score >= 65 else "#FEF3F2"
    level_text = "整体良好" if report.health_score >= 85 else "需要局部修订" if report.health_score >= 65 else "建议大幅修订"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>访谈提纲诊断报告 · Interview Protocol Doctor</title>
<style>
* {{ box-sizing: border-box; }}
body {{ font-family: "PingFang SC", "Noto Sans SC", -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
        color: #232524; background: #FAF8F4; margin: 0; padding: 36px 24px; line-height: 1.6; }}
main {{ max-width: 960px; margin: 0 auto; }}
.brand-bar {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap;
              padding-bottom: 18px; border-bottom: 1px solid #E8E4DA; margin-bottom: 24px; }}
.brand-kicker {{ font-size: 11.5px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: #1B5E5A; margin-bottom: 4px; }}
h1 {{ font-size: 26px; font-weight: 700; margin: 0 0 6px; color: #1D2120; letter-spacing: -0.01em; }}
h2 {{ font-size: 16.5px; font-weight: 700; margin: 32px 0 14px; color: #1D2120; display: flex; align-items: center; gap: 8px; }}
h2::before {{ content: ""; display: inline-block; width: 4px; height: 16px; border-radius: 2px; background: #1B5E5A; }}
.meta {{ color: #666A67; font-size: 13px; }}
.hero-card {{ background: #FFFFFF; border: 1px solid #E8E4DA; border-radius: 16px; padding: 24px 26px;
              box-shadow: 0 2px 8px rgba(27, 94, 90, 0.04); }}
.top {{ display: flex; gap: 28px; align-items: center; flex-wrap: wrap; }}
.gauge-box {{ display: flex; flex-direction: column; align-items: center; min-width: 200px; }}
.level-pill {{ margin-top: 2px; font-size: 12.5px; font-weight: 600; padding: 3px 12px; border-radius: 999px;
               color: {level_color}; background: {level_bg}; }}
.cards {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; flex: 1; min-width: 280px; }}
.card {{ background: #FAF8F4; border: 1px solid #EAE5DA; border-radius: 12px; padding: 14px 16px; }}
.label {{ font-size: 12px; color: #666A67; }}
.value {{ font-size: 23px; font-weight: 700; margin-top: 4px; color: #1D2120; font-variant-numeric: tabular-nums; }}
.verdict {{ background: #F3EFE7; border-radius: 10px; padding: 12px 16px; font-size: 13.5px; margin-top: 18px; color: #2E3230; }}
.panel {{ background: #FFFFFF; border: 1px solid #E8E4DA; border-radius: 14px; padding: 18px 20px; }}
.bars {{ display: flex; flex-direction: column; gap: 10px; }}
.bar-row {{ display: flex; align-items: center; gap: 12px; font-size: 13px; }}
.bar-label {{ width: 136px; color: #2E3230; font-weight: 500; flex-shrink: 0; }}
.bar-track {{ flex: 1; height: 10px; background: #F1EDE4; border-radius: 999px; overflow: hidden; }}
.bar-fill {{ height: 100%; border-radius: 999px; }}
.bar-count {{ width: 52px; text-align: right; color: #666A67; font-variant-numeric: tabular-nums; }}
.warn {{ border-radius: 10px; padding: 12px 16px; margin-bottom: 10px; }}
.warn-head {{ font-size: 13.5px; font-weight: 600; }}
.warn-body {{ font-size: 12.5px; margin-top: 4px; color: #363937; }}
.rq-table {{ width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; background: #FFFFFF;
             border: 1px solid #E8E4DA; border-radius: 12px; overflow: hidden; }}
.rq-table th, .rq-table td {{ padding: 11px 14px; text-align: left; border-bottom: 1px solid #EFECE4; }}
.rq-table tr:last-child td {{ border-bottom: none; }}
.rq-table th {{ background: #F5F2EB; font-weight: 600; color: #4A4E4B; }}
.q-chip {{ display: inline-block; background: #EBF5F4; color: #1B5E5A; border: 1px solid #CBE3E0; border-radius: 6px; padding: 2px 8px; margin: 2px 4px 2px 0; font-size: 12px; font-weight: 600; }}
.status-ok {{ color: #1D6F42; background: #ECFDF3; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
.status-bad {{ color: #B42318; background: #FEF3F2; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
.muted {{ color: #8B8E8B; }}
.filters {{ display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }}
.filter-btn {{ border: 1px solid #DCD7CA; background: #FFFFFF; color: #444845; border-radius: 999px; padding: 6px 14px; font-size: 12.5px; font-weight: 500; cursor: pointer; transition: all .15s; }}
.filter-btn:hover {{ border-color: #1B5E5A; color: #1B5E5A; }}
.filter-btn.active {{ background: #1B5E5A; color: #FFFFFF; border-color: #1B5E5A; }}
.sec-title {{ font-size: 13px; font-weight: 700; color: #1B5E5A; letter-spacing: 0.03em; margin: 22px 0 10px; }}
.question {{ background: #FFFFFF; border: 1px solid #E8E4DA; border-radius: 12px; padding: 16px 18px; margin-bottom: 12px;
             box-shadow: 0 1px 3px rgba(0, 0, 0, 0.025); page-break-inside: avoid; }}
.q-head {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}
.q-head-left {{ display: flex; align-items: center; gap: 8px; }}
.q-num {{ font-size: 12.5px; font-weight: 700; color: #1D2120; background: #F3EFE7; padding: 2px 9px; border-radius: 6px; font-variant-numeric: tabular-nums; }}
.risk-pill {{ font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; }}
.badge-closing {{ font-size: 11px; background: #F3EFE7; color: #5C605D; padding: 2px 8px; border-radius: 999px; }}
.rq-group {{ display: flex; gap: 5px; flex-wrap: wrap; }}
.rq-pill {{ font-size: 11.5px; font-weight: 600; color: #1B5E5A; background: #EBF5F4; border: 1px solid #CBE3E0; padding: 2px 8px; border-radius: 999px; }}
.q-text {{ font-size: 15.5px; font-weight: 500; color: #1D2120; margin: 11px 0 8px; }}
mark.hl {{ background: #FEF0C7; color: #232524; padding: 1px 4px; border-radius: 4px; box-shadow: inset 0 -1px 0 #F7B955; }}
.probe {{ font-size: 13px; color: #4F5451; margin: 4px 0 4px 8px; padding-left: 10px; border-left: 2px solid #E6E1D6; }}
.probe-prefix {{ color: #868A87; font-size: 12px; margin-right: 6px; }}
.note {{ font-size: 12px; color: #7C7F7C; font-style: italic; margin: 6px 0 0 8px; }}
.issue {{ border-radius: 8px; padding: 10px 14px; margin-top: 10px; }}
.issue-head {{ display: flex; justify-content: space-between; gap: 12px; font-size: 13px; font-weight: 600; flex-wrap: wrap; }}
.sev {{ font-weight: 500; font-size: 12px; }}
.issue-body {{ font-size: 12.5px; margin-top: 5px; line-height: 1.65; color: #2E3230; }}
.ok {{ font-size: 13px; font-weight: 500; color: #1D6F42; margin-top: 10px; }}
.ok-box {{ background: #ECFDF3; border: 1px solid #ABEFC6; color: #1D6F42; padding: 12px 14px; border-radius: 10px; font-size: 13px; }}
.method-box {{ background: #FFFFFF; border: 1px solid #E8E4DA; border-left: 4px solid #1B5E5A; border-radius: 10px; padding: 16px 18px; font-size: 13.5px; line-height: 1.8; color: #2E3230; }}
footer {{ color: #8B8E8B; font-size: 12px; margin-top: 36px; text-align: center; padding-top: 16px; border-top: 1px solid #EAE5DA; }}
@media print {{
  body {{ background: #FFFFFF; padding: 0; }}
  .hero-card, .panel, .question {{ box-shadow: none; }}
  .filters {{ display: none; }}
  .question {{ break-inside: avoid; }}
}}
</style>
</head>
<body>
<main>
<div class="brand-bar">
  <div>
    <div class="brand-kicker">Interview Protocol Doctor · 质性访谈提纲体检报告</div>
    <h1>{_esc(protocol.title or source)}</h1>
    <div class="meta">语言：{_esc(protocol.language)}　·　预计访谈时长：{low_m}–{high_m} 分钟　·　词库：{_esc(domain_labels)}　·　生成时间：{datetime.now():%Y-%m-%d %H:%M}</div>
  </div>
</div>

<div class="hero-card">
  <div class="top">
    <div class="gauge-box">
      {_svg_gauge(report.health_score)}
      <div class="level-pill">{level_text}</div>
    </div>
    <div class="cards">{''.join(cards)}</div>
  </div>
  <div class="verdict">{_esc(verdict(report))}</div>
</div>

<h2>缺陷分布</h2>
<div class="panel">{_render_distribution_bars(report)}</div>

{warnings_html}
{_render_rq_matrix(report)}

<h2>逐条诊断</h2>
<div class="filters" role="group" aria-label="按风险筛选">
  <button class="filter-btn active" data-filter="all">全部（{len(report.diagnoses)}）</button>
  <button class="filter-btn" data-filter="high">高风险</button>
  <button class="filter-btn" data-filter="medium">中风险</button>
  <button class="filter-btn" data-filter="low">低风险</button>
  <button class="filter-btn" data-filter="none">无缺陷</button>
</div>
{''.join(question_blocks)}

<h2>论文方法论参考片段</h2>
<div class="method-box">{methodology_html}</div>

<footer>由 Interview Protocol Doctor 生成 · 规则化诊断仅作提纲自查参考，最终措辞由研究者结合研究语境决定</footer>
</main>
<script>
(function() {{
  var btns = document.querySelectorAll('.filter-btn');
  var items = document.querySelectorAll('.question');
  btns.forEach(function(btn) {{
    btn.addEventListener('click', function() {{
      btns.forEach(function(b) {{ b.classList.remove('active'); }});
      btn.classList.add('active');
      var target = btn.getAttribute('data-filter');
      items.forEach(function(el) {{
        var sev = el.getAttribute('data-severity');
        el.style.display = (target === 'all' || sev === target) ? '' : 'none';
      }});
    }});
  }});
}})();
</script>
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
        "json": directory / "diagnosis.json",
    }
    outputs["markdown"].write_text(generate_markdown(report, source), encoding="utf-8")
    outputs["revised"].write_text(generate_revised_protocol(report), encoding="utf-8")
    outputs["csv"].write_text(generate_issues_csv(report), encoding="utf-8")
    outputs["html"].write_text(generate_html(report, source), encoding="utf-8")
    outputs["json"].write_text(generate_json(report, source), encoding="utf-8")
    return {key: str(path) for key, path in outputs.items()}
