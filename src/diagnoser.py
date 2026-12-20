"""诊断引擎：逐条问题过规则，生成问题清单与整体指标。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .parser import Protocol, Question
from .rules import COMPILED, RULE_BY_CODE, RULES, keywords

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}
SEVERITY_LABEL = {"high": "高", "medium": "中", "low": "低"}


@dataclass
class Issue:
    code: str
    label: str
    severity: str
    evidence: str
    reason: str
    suggestion: str

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABEL[self.severity]


@dataclass
class Diagnosis:
    question: Question
    issues: List[Issue] = field(default_factory=list)
    aligned_rqs: List[int] = field(default_factory=list)

    @property
    def max_severity(self) -> str:
        if not self.issues:
            return "none"
        return max(self.issues, key=lambda item: SEVERITY_ORDER[item.severity]).severity

    @property
    def risk_label(self) -> str:
        return SEVERITY_LABEL.get(self.max_severity, "无")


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

    @property
    def total_issues(self) -> int:
        return sum(len(item.issues) for item in self.diagnoses)

    @property
    def health_score(self) -> float:
        return self.metrics.get("health_score", 0.0)


def _collect_evidence(text: str, patterns) -> str:
    """返回第一个命中的片段，作为诊断依据展示。"""
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match.group(0).strip()
    return ""


def _diagnose_question(
    question: Question,
    position: float,
    rq_keywords: List[set],
) -> Diagnosis:
    diagnosis = Diagnosis(question=question)

    for rule in RULES:
        if rule.structural:
            if rule.code == "missing_probe" and not question.probes:
                diagnosis.issues.append(
                    Issue(
                        code=rule.code,
                        label=rule.label,
                        severity=rule.severity,
                        evidence="（无追问）",
                        reason=rule.reason,
                        suggestion=rule.suggestion,
                    )
                )
            continue

        patterns = COMPILED[rule.code]
        evidence = _collect_evidence(question.text, patterns)
        if not evidence:
            continue

        # 敏感问题仅在提纲前 1/3 视作缺陷
        if rule.code == "sensitive_early" and position > 0.34:
            continue

        diagnosis.issues.append(
            Issue(
                code=rule.code,
                label=rule.label,
                severity=rule.severity,
                evidence=evidence,
                reason=rule.reason,
                suggestion=rule.suggestion,
            )
        )

    # 研究问题对齐
    question_words = keywords(question.text)
    for index, rq_words in enumerate(rq_keywords, start=1):
        if question_words & rq_words:
            diagnosis.aligned_rqs.append(index)

    return diagnosis


def _compute_metrics(report_diagnoses: List[Diagnosis], protocol: Protocol) -> tuple:
    total = len(report_diagnoses) or 1
    counts: Dict[str, int] = {}
    for diagnosis in report_diagnoses:
        for issue in diagnosis.issues:
            counts[issue.code] = counts.get(issue.code, 0) + 1

    metrics = {
        "question_count": float(len(report_diagnoses)),
        "issue_count": float(sum(counts.values())),
        "issues_per_question": round(sum(counts.values()) / total, 2),
        "leading_ratio": round(counts.get("leading", 0) / total, 3),
        "closed_ratio": round(counts.get("closed", 0) / total, 3),
    }

    with_probe = sum(1 for item in report_diagnoses if item.question.probes)
    metrics["probe_coverage"] = round(with_probe / total, 3)

    aligned = sum(1 for item in report_diagnoses if item.aligned_rqs)
    if protocol.research_questions:
        metrics["rq_alignment"] = round(aligned / total, 3)
    else:
        metrics["rq_alignment"] = 0.0

    # 健康分：从 100 分起扣，高/中/低风险分别扣 12/6/2 分
    penalty = 0
    for diagnosis in report_diagnoses:
        for issue in diagnosis.issues:
            penalty += {"high": 12, "medium": 6, "low": 2}[issue.severity]
    metrics["health_score"] = round(max(0.0, 100 - penalty), 1)

    notes = {
        "leading_ratio": "引导性问题占比，越低越好",
        "closed_ratio": "封闭/是非题占比，建议控制在 30% 以下",
        "probe_coverage": "追问覆盖率，建议 60% 以上",
        "rq_alignment": "与研究问题有关键词呼应的问题比例",
        "health_score": "综合健康分（100 分满分，按缺陷风险扣分）",
    }
    return metrics, notes


def diagnose(protocol: Protocol) -> DiagnosisReport:
    """对整份提纲执行诊断。"""
    rq_keywords = [keywords(rq) for rq in protocol.research_questions]
    total = len(protocol.questions) or 1

    diagnoses = [
        _diagnose_question(question, (index + 1) / total, rq_keywords)
        for index, question in enumerate(protocol.questions)
    ]
    metrics, notes = _compute_metrics(diagnoses, protocol)

    return DiagnosisReport(
        protocol=protocol,
        diagnoses=diagnoses,
        metrics=metrics,
        metric_notes=notes,
    )
