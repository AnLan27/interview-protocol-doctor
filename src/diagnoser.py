"""诊断引擎：逐条问题与追问过规则、宏观结构体检与整体指标计算。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .parser import Protocol, Question
from .rules import (
    DOMAIN_PACKS,
    RULE_BY_CODE,
    RULES,
    Rule,
    RuleConfig,
    compile_rules,
    is_closing_question,
    is_polite_probe,
    keywords,
)

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}
SEVERITY_LABEL = {"high": "高", "medium": "中", "low": "低"}

# 单题内风险权重（题均归一化使用）
_QUESTION_PENALTY_WEIGHT = {"high": 26.0, "medium": 13.0, "low": 5.0}
_PROBE_PENALTY_MULTIPLIER = 0.6
_MAX_SINGLE_QUESTION_PENALTY = 50.0

_OPENING_SECTION_RE = re.compile(r"开场|暖场|导入|背景|破冰|opening|warm[- ]?up|background|intro", re.IGNORECASE)
_CLOSING_SECTION_RE = re.compile(r"结尾|结束|收尾|补充|closing|wrap[- ]?up|ending", re.IGNORECASE)


@dataclass
class Issue:
    code: str
    label: str
    severity: str
    evidence: str
    reason: str
    suggestion: str
    matches: List[str] = field(default_factory=list)
    target: str = "question"  # "question" 或 "probe"
    probe_index: Optional[int] = None

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABEL[self.severity]


@dataclass
class ProtocolWarning:
    """整份提纲维度的宏观结构预警（对标 Kvale / Patton / IPR 框架）。"""

    code: str
    label: str
    severity: str  # high / medium / low
    detail: str
    suggestion: str

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABEL[self.severity]


@dataclass
class Diagnosis:
    question: Question
    issues: List[Issue] = field(default_factory=list)
    aligned_rqs: List[int] = field(default_factory=list)
    is_closing: bool = False

    @property
    def max_severity(self) -> str:
        if not self.issues:
            return "none"
        return max(self.issues, key=lambda item: SEVERITY_ORDER[item.severity]).severity

    @property
    def risk_label(self) -> str:
        return SEVERITY_LABEL.get(self.max_severity, "无")

    @property
    def question_highlights(self) -> List[str]:
        """返回需在主问题原文中高亮的命中片段（去重）。"""
        seen = set()
        result: List[str] = []
        for issue in self.issues:
            if issue.target != "question":
                continue
            for item in issue.matches:
                key = item.lower()
                if item and key not in seen:
                    seen.add(key)
                    result.append(item)
        return result


@dataclass
class Metric:
    key: str
    label: str
    value: float
    display: str


@dataclass
class DiagnosisReport:
    protocol: Protocol
    diagnoses: List[Diagnosis]
    metrics: Dict[str, float]
    metric_notes: Dict[str, str]
    warnings: List[ProtocolWarning] = field(default_factory=list)
    rq_coverage: Dict[int, List[int]] = field(default_factory=dict)
    uncovered_rqs: List[int] = field(default_factory=list)
    issue_counts_by_code: Dict[str, int] = field(default_factory=dict)
    estimated_minutes: Tuple[int, int] = (0, 0)
    active_domains: List[str] = field(default_factory=list)

    @property
    def total_issues(self) -> int:
        return sum(len(item.issues) for item in self.diagnoses)

    @property
    def health_score(self) -> float:
        return self.metrics.get("health_score", 0.0)


def _collect_all_matches(text: str, patterns: List[re.Pattern]) -> List[str]:
    """收集文本中所有不重复的命中片段，保留出现顺序并去掉被更长片段包含的冗余子串。"""
    raw_spans: List[Tuple[int, int, str]] = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            frag = match.group(0).strip()
            if frag:
                raw_spans.append((match.start(), match.end(), frag))

    if not raw_spans:
        return []

    # 按起始位置升序、长度降序排序，去除完全重叠的短片段
    raw_spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    kept_spans: List[Tuple[int, int, str]] = []
    for start, end, frag in raw_spans:
        if any(ks <= start and end <= ke for ks, ke, _ in kept_spans):
            continue
        kept_spans.append((start, end, frag))

    deduped: List[str] = []
    seen = set()
    for _, _, frag in kept_spans:
        key = frag.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(frag)
    return deduped


def _contextual_suggestion(rule: Rule, text: str, matches: List[str]) -> str:
    """结合命中片段生成更贴合原句的改写参考。"""
    if not matches:
        return rule.suggestion

    first = matches[0]
    joined = "、".join(f"「{m}」" for m in matches[:4])

    if rule.code == "leading":
        # 尝试提取“你是不是觉得...”后的核心短语
        zh_tail = re.search(r"(?:你是不是觉得|你不觉得|你是不是|是不是觉得|你应该(?:觉得|认为))(.+?)[?？吗吧]*$", text)
        if zh_tail and len(zh_tail.group(1).strip()) >= 2:
            topic = zh_tail.group(1).strip("？?。！! ")
            return f"去掉引导词「{first}」，把预期判断改为开放体验提问，例如：『关于「{topic}」，你的实际体验或想法是什么？』"
        en_tail = re.search(r"(?:don'?t you think|do you agree that|wouldn'?t you say)\s+(.+?)\??$", text, re.IGNORECASE)
        if en_tail and len(en_tail.group(1).strip()) >= 3:
            topic = en_tail.group(1).strip(" ?.!")
            return f"去掉引导句式「{first}」，改为中性开放提问，例如：\"How would you describe your experience with {topic}?\""
        return f"删去引导性措辞 {joined}，改用中性开放句式，避免暗示『应该同意』。"

    if rule.code == "double_barreled":
        split_zh = re.search(r"([^\s，,、。？?]{1,12})和([^\s，,、。？?]{1,12})", first)
        if split_zh:
            a, b = split_zh.group(1), split_zh.group(2)
            return f"拆成两条独立问题：先单独问「{a}」的具体体验，再另起一题问「{b}」，避免回答混在一起无法归因。"
        split_en = re.search(r"([A-Za-z][A-Za-z\s-]{1,28}?)\s+and\s+([A-Za-z][A-Za-z\s-]{1,28})", first, re.IGNORECASE)
        if split_en:
            a = split_en.group(1).strip()
            b = split_en.group(2).strip(" ?.!")
            return f"建议拆成两题：先聚焦「{a}」，再单独询问「{b}」，各自配备追问。"
        return rule.suggestion

    if rule.code == "stacked_questions":
        q_count = len(re.findall(r"[?？]", text))
        return f"该条包含 {q_count} 个问句，建议只保留 1 个核心主问题，其余 {q_count - 1} 个拆为下方缩进的『追问』。"

    if rule.code == "jargon":
        return f"术语 {joined} 可能超出受访者日常词汇：建议换成通俗表达，或紧跟一句简短解释（例如『……，也就是平时……』）。"

    if rule.code == "defensive_why":
        return f"「{first}」带有质问感，容易触发辩护；可改为中性归因提问，如『当时是什么因素让你选择了现在的做法？』或 \"What led you to...?\""

    if rule.code == "loaded_language":
        return f"去掉带评价倾向的词语 {joined}，改由受访者自己用词描述感受（例如『对你来说，这段经历给你的感受是怎样的？』）。"

    if rule.code == "presupposition":
        return f"「{first}」隐含了前置假设；建议先加一句筛选确认（『你之前接触/使用过吗？』），确认后再展开细节追问。"

    return rule.suggestion


def _is_closing_slot(question: Question, index_zero_based: int, total: int) -> bool:
    """判断该题是否处于结尾收束位置且为常见补充提问。"""
    near_end = index_zero_based >= max(0, total - 2)
    in_closing_sec = bool(question.section and _CLOSING_SECTION_RE.search(question.section))
    return (near_end or in_closing_sec) and is_closing_question(question.text)


def _diagnose_question(
    question: Question,
    index_zero_based: int,
    total: int,
    rq_keywords: List[set],
    compiled_rules: Dict[str, List[re.Pattern]],
    disabled_rules: set,
) -> Diagnosis:
    position = (index_zero_based + 1) / total
    closing_exempt = _is_closing_slot(question, index_zero_based, total)
    diagnosis = Diagnosis(question=question, is_closing=closing_exempt)

    for rule in RULES:
        if rule.code in disabled_rules:
            continue

        if rule.structural:
            if rule.code == "missing_probe" and not question.probes and not closing_exempt:
                diagnosis.issues.append(
                    Issue(
                        code=rule.code,
                        label=rule.label,
                        severity=rule.severity,
                        evidence="（无追问）",
                        matches=[],
                        reason=rule.reason,
                        suggestion=rule.suggestion,
                        target="question",
                    )
                )
            continue

        patterns = compiled_rules.get(rule.code, [])
        if not patterns:
            continue

        # 1) 检查主问题
        if not (rule.code == "closed" and closing_exempt):
            matches = _collect_all_matches(question.text, patterns)
            if matches:
                # 敏感问题仅在提纲前 1/3 视作前置缺陷
                if not (rule.code == "sensitive_early" and position > 0.34):
                    diagnosis.issues.append(
                        Issue(
                            code=rule.code,
                            label=rule.label,
                            severity=rule.severity,
                            evidence="、".join(matches),
                            matches=matches,
                            reason=rule.reason,
                            suggestion=_contextual_suggestion(rule, question.text, matches),
                            target="question",
                        )
                    )

        # 2) 检查追问质量（跳过礼貌邀请式追问）
        if rule.check_probes and question.probes:
            for p_idx, probe_text in enumerate(question.probes, start=1):
                if is_polite_probe(probe_text):
                    continue
                probe_matches = _collect_all_matches(probe_text, patterns)
                if probe_matches:
                    diagnosis.issues.append(
                        Issue(
                            code=rule.code,
                            label=f"追问含{rule.label}",
                            severity=rule.severity,
                            evidence="、".join(probe_matches),
                            matches=probe_matches,
                            reason=f"第 {p_idx} 条追问「{probe_text}」触发了{rule.label}：{rule.reason}",
                            suggestion=_contextual_suggestion(rule, probe_text, probe_matches),
                            target="probe",
                            probe_index=p_idx,
                        )
                    )

    # 研究问题对齐（综合主问题与追问内容）
    question_words = keywords(question.full_text)
    for rq_idx, rq_words in enumerate(rq_keywords, start=1):
        if question_words & rq_words:
            diagnosis.aligned_rqs.append(rq_idx)

    return diagnosis


def _estimate_duration(protocol: Protocol) -> Tuple[int, int]:
    """按半结构化访谈经验值估算访谈时长（分钟区间）。"""
    q_count = protocol.question_count
    if q_count == 0:
        return (0, 0)
    probe_count = sum(len(q.probes) for q in protocol.questions)
    # 开场知情同意与暖场约 5 分钟；每个主问题 3~5 分钟，每条追问约 0.5~1 分钟
    low = round(5 + q_count * 3 + probe_count * 0.5)
    high = round(5 + q_count * 5 + probe_count * 1.0)
    return (low, high)


def _build_macro_warnings(
    protocol: Protocol,
    diagnoses: List[Diagnosis],
    rq_coverage: Dict[int, List[int]],
    uncovered_rqs: List[int],
    estimated_minutes: Tuple[int, int],
    probe_coverage: float,
) -> Tuple[List[ProtocolWarning], float]:
    """生成整份提纲维度的宏观预警，并返回宏观健康分扣减值。"""
    warnings: List[ProtocolWarning] = []
    macro_penalty = 0.0
    total = len(diagnoses)

    # 1. 未被任何问题覆盖的研究问题
    if uncovered_rqs:
        rq_list = "、".join(f"RQ{i}" for i in uncovered_rqs)
        warnings.append(
            ProtocolWarning(
                code="uncovered_rq",
                label="研究问题漏测风险",
                severity="high",
                detail=f"{rq_list} 在整份提纲中没有明显呼应的访谈问题。",
                suggestion="对照 IPR 框架第 1 步（RQ 对齐矩阵），为每个研究问题补充至少 1–2 个聚焦具体经验的主问题。",
            )
        )
        macro_penalty += min(len(uncovered_rqs) * 6.0, 18.0)

    # 2. 核心区游离问题（不在开场/结尾却与任何 RQ 无关）
    if protocol.research_questions and total >= 3:
        orphan_qs = []
        for idx, diag in enumerate(diagnoses):
            sec = diag.question.section
            is_opening = idx == 0 or bool(sec and _OPENING_SECTION_RE.search(sec))
            is_closing = diag.is_closing or bool(sec and _CLOSING_SECTION_RE.search(sec))
            if not diag.aligned_rqs and not is_opening and not is_closing:
                orphan_qs.append(diag.question.index)
        if orphan_qs:
            q_str = "、".join(f"Q{i}" for i in orphan_qs)
            warnings.append(
                ProtocolWarning(
                    code="unaligned_questions",
                    label="部分问题与研究问题脱节",
                    severity="low",
                    detail=f"{q_str} 位于非暖场/非结尾区域，但未与已列出的研究问题形成关键词呼应。",
                    suggestion="核对这些问题是否服务于核心研究目标；若仅为背景铺垫可移至开场区，否则建议删减或重新聚焦。",
                )
            )

    # 3. 题量与访谈时长预警
    if total > 18 or estimated_minutes[1] > 90:
        warnings.append(
            ProtocolWarning(
                code="long_duration",
                label="访谈时长可能过长",
                severity="medium",
                detail=f"共 {total} 个主问题，预计访谈耗时 {estimated_minutes[0]}–{estimated_minutes[1]} 分钟，容易引发受访者疲劳。",
                suggestion="半结构化访谈通常建议控制在 45–60 分钟（约 8–14 个核心主问题），可合并相似题或转为可选追问。",
            )
        )
        macro_penalty += 4.0

    # 4. 连续封闭题检测
    streak = 0
    max_streak = 0
    for diag in diagnoses:
        has_closed = any(issue.code == "closed" and issue.target == "question" for issue in diag.issues)
        if has_closed:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    if max_streak >= 3:
        warnings.append(
            ProtocolWarning(
                code="consecutive_closed",
                label="连续封闭题过多",
                severity="medium",
                detail=f"提纲中出现连续 {max_streak} 道封闭/是非题，容易把访谈变成『问卷问答』而打断叙事流。",
                suggestion="把其中部分封闭题改写为开放式叙事提问，或穿插具体经历回顾类问题。",
            )
        )
        macro_penalty += 5.0

    # 5. 缺少收尾补充题
    if total >= 5 and not any(diag.is_closing for diag in diagnoses):
        warnings.append(
            ProtocolWarning(
                code="missing_closing",
                label="缺少收尾补充提问",
                severity="low",
                detail="提纲末尾未检测到开放式收束/补充问题。",
                suggestion="建议在结尾增加一条如『关于今天聊的话题，你还有什么想补充或觉得我没问到的吗？』的收尾题。",
            )
        )

    # 6. 追问覆盖率偏低
    if total >= 3 and probe_coverage < 0.6:
        warnings.append(
            ProtocolWarning(
                code="low_probe_coverage",
                label="追问覆盖率偏低",
                severity="low",
                detail=f"当前追问覆盖率为 {probe_coverage:.0%}（建议 ≥ 60%），面对惜字如金的受访者时较难展开。",
                suggestion="优先为核心区的抽象问题和主干问题各准备 1–2 条追问（如举例、追问感受或具体情境）。",
            )
        )
        macro_penalty += min((0.6 - probe_coverage) * 15.0, 9.0)

    return warnings, macro_penalty


def _compute_metrics(
    report_diagnoses: List[Diagnosis],
    protocol: Protocol,
    rq_coverage: Dict[int, List[int]],
    uncovered_rqs: List[int],
    estimated_minutes: Tuple[int, int],
) -> Tuple[Dict[str, float], Dict[str, str], Dict[str, int], List[ProtocolWarning]]:
    total = len(report_diagnoses) or 1
    counts: Dict[str, int] = {}
    q_issue_counts: Dict[str, int] = {}

    high_issue_count = 0
    question_penalty_sum = 0.0

    for diagnosis in report_diagnoses:
        q_pen = 0.0
        for issue in diagnosis.issues:
            counts[issue.code] = counts.get(issue.code, 0) + 1
            if issue.target == "question":
                q_issue_counts[issue.code] = q_issue_counts.get(issue.code, 0) + 1
            if issue.severity == "high":
                high_issue_count += 1
            weight = _QUESTION_PENALTY_WEIGHT[issue.severity]
            if issue.target == "probe":
                weight *= _PROBE_PENALTY_MULTIPLIER
            q_pen += weight
        question_penalty_sum += min(q_pen, _MAX_SINGLE_QUESTION_PENALTY)

    non_closing = [item for item in report_diagnoses if not item.is_closing]
    probe_denom = len(non_closing) or total
    with_probe = sum(1 for item in non_closing if item.question.probes)
    probe_coverage = round(with_probe / probe_denom, 3)

    aligned = sum(1 for item in report_diagnoses if item.aligned_rqs)
    rq_alignment = round(aligned / total, 3) if protocol.research_questions else 0.0

    rq_completeness = (
        round((len(protocol.research_questions) - len(uncovered_rqs)) / len(protocol.research_questions), 3)
        if protocol.research_questions
        else 0.0
    )

    warnings, macro_penalty = _build_macro_warnings(
        protocol, report_diagnoses, rq_coverage, uncovered_rqs, estimated_minutes, probe_coverage
    )

    # 题量无关的归一化健康分：
    # 100 - 题均加权扣分 - 高风险底线惩罚(封顶15) - 宏观结构扣分
    avg_q_penalty = question_penalty_sum / total
    high_risk_floor = min(high_issue_count * 3.0, 15.0)
    health_score = round(max(0.0, min(100.0, 100.0 - avg_q_penalty - high_risk_floor - macro_penalty)), 1)

    total_issues = sum(counts.values())
    metrics = {
        "question_count": float(len(report_diagnoses)),
        "issue_count": float(total_issues),
        "issues_per_question": round(total_issues / total, 2),
        "leading_ratio": round(q_issue_counts.get("leading", 0) / total, 3),
        "closed_ratio": round(q_issue_counts.get("closed", 0) / total, 3),
        "probe_coverage": probe_coverage,
        "rq_alignment": rq_alignment,
        "rq_completeness": rq_completeness,
        "health_score": health_score,
    }

    notes = {
        "health_score": "综合健康分（100 分满分，按单题风险密度与宏观结构归一化计算）",
        "issues_per_question": "平均每题缺陷数，越接近 0 越好",
        "leading_ratio": "引导性问题占比，建议为 0%",
        "closed_ratio": "封闭/是非题占比，建议控制在 30% 以下",
        "probe_coverage": "非收尾题的追问覆盖率，建议 60% 以上",
        "rq_alignment": "与研究问题有实词呼应的访谈问题比例",
        "rq_completeness": "已被至少一道访谈问题覆盖的研究问题比例（目标 100%）",
    }
    return metrics, notes, counts, warnings


def diagnose(protocol: Protocol, config: Optional[RuleConfig] = None) -> DiagnosisReport:
    """对整份提纲执行单题与宏观诊断。"""
    cfg = config if config is not None else RuleConfig()
    compiled_rules = compile_rules(cfg)
    disabled_rules = set(cfg.disabled_rules)

    active_domains = list(DOMAIN_PACKS.keys()) if "all" in cfg.domains else [
        d for d in cfg.domains if d in DOMAIN_PACKS
    ]

    rq_keywords = [keywords(rq) for rq in protocol.research_questions]
    total = len(protocol.questions) or 1

    diagnoses = [
        _diagnose_question(
            question=question,
            index_zero_based=idx,
            total=total,
            rq_keywords=rq_keywords,
            compiled_rules=compiled_rules,
            disabled_rules=disabled_rules,
        )
        for idx, question in enumerate(protocol.questions)
    ]

    # 构建 RQ × 问题覆盖矩阵
    rq_coverage: Dict[int, List[int]] = {
        rq_idx: [] for rq_idx in range(1, len(protocol.research_questions) + 1)
    }
    for diag in diagnoses:
        for rq_idx in diag.aligned_rqs:
            rq_coverage[rq_idx].append(diag.question.index)
    uncovered_rqs = [rq_idx for rq_idx, q_list in rq_coverage.items() if not q_list]

    estimated_minutes = _estimate_duration(protocol)
    metrics, notes, counts, warnings = _compute_metrics(
        diagnoses, protocol, rq_coverage, uncovered_rqs, estimated_minutes
    )

    return DiagnosisReport(
        protocol=protocol,
        diagnoses=diagnoses,
        metrics=metrics,
        metric_notes=notes,
        warnings=warnings,
        rq_coverage=rq_coverage,
        uncovered_rqs=uncovered_rqs,
        issue_counts_by_code=counts,
        estimated_minutes=estimated_minutes,
        active_domains=active_domains,
    )


def compare_reports(before: DiagnosisReport, after: DiagnosisReport) -> Dict[str, object]:
    """对比修订前后两份诊断报告的变化。"""
    score_delta = round(after.health_score - before.health_score, 1)
    issue_delta = after.total_issues - before.total_issues
    probe_delta = round(
        after.metrics.get("probe_coverage", 0.0) - before.metrics.get("probe_coverage", 0.0), 3
    )

    all_codes = sorted(set(before.issue_counts_by_code) | set(after.issue_counts_by_code))
    by_code_delta: Dict[str, Dict[str, object]] = {}
    for code in all_codes:
        b_cnt = before.issue_counts_by_code.get(code, 0)
        a_cnt = after.issue_counts_by_code.get(code, 0)
        if b_cnt != a_cnt:
            rule = RULE_BY_CODE.get(code)
            by_code_delta[code] = {
                "label": rule.label if rule else code,
                "before": b_cnt,
                "after": a_cnt,
                "delta": a_cnt - b_cnt,
            }

    return {
        "score_before": before.health_score,
        "score_after": after.health_score,
        "score_delta": score_delta,
        "issues_before": before.total_issues,
        "issues_after": after.total_issues,
        "issues_delta": issue_delta,
        "probe_delta": probe_delta,
        "by_code_delta": by_code_delta,
    }
