"""访谈提纲解析器。

支持中英混合提纲，识别：标题、研究问题、主问题、追问、章节标题。

示例格式::

    # 学生英语学习体验访谈提纲
    RQ1 学生如何理解形成性评价
    RQ2 反馈如何影响学习动机

    1. 你是不是觉得形成性评价很重要？
      - 追问：能举个例子吗？
    2. 你怎么看老师的反馈？
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

# 研究问题：RQ1 xxx / 研究问题1：xxx / Q1: xxx（当带 RQ 前缀时）
RQ_RE = re.compile(
    r"^\s*(?:RQ|研究问题|research\s+question)\s*(\d+)\s*[.：:、-]?\s*(.*)$",
    re.IGNORECASE,
)

# 主问题：1. xxx / Q1 xxx / 1）xxx / 问题1：xxx
QUESTION_RE = re.compile(
    r"^\s*(?:Q|问题)?\s*(\d+)\s*[.．、）):：]\s*(.+)$",
    re.IGNORECASE,
)

# 追问：- 追问：xxx / - Probe: xxx / 追问：xxx / 缩进的 - xxx
PROBE_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:追问|probe|follow[- ]?up)\s*[:：]?\s*(.+)$",
    re.IGNORECASE,
)

# 章节标题：## 一、导入问题（一级标题 # 留给文档标题）
SECTION_RE = re.compile(r"^\s*#{2,6}\s+(.+)$")

# 文档一级标题：# 学生访谈提纲
TITLE_RE = re.compile(r"^\s*#\s+(.+)$")


@dataclass
class Question:
    index: int
    text: str
    probes: List[str] = field(default_factory=list)
    section: str = ""
    line_no: int = 0

    @property
    def full_text(self) -> str:
        return self.text + " " + " ".join(self.probes)


@dataclass
class Protocol:
    title: str
    research_questions: List[str]
    questions: List[Question]
    language: str

    @property
    def question_count(self) -> int:
        return len(self.questions)


def _strip_comment(line: str) -> str:
    return line.strip()


def parse_protocol(text: str) -> Protocol:
    """把提纲文本解析为 :class:`Protocol`。"""
    title = ""
    research_questions: List[str] = []
    questions: List[Question] = []
    section = ""
    current_question: Optional[Question] = None

    for line_no, raw in enumerate(text.replace("\ufeff", "").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue

        # 章节标题（## 及以上）
        section_match = SECTION_RE.match(line)
        if section_match:
            section = section_match.group(1).strip()
            current_question = None
            continue

        # 一级标题作为文档标题
        title_match = TITLE_RE.match(line)
        if title_match:
            if not title:
                title = title_match.group(1).strip()
            continue

        # 其余注释行忽略
        if line.startswith("#"):
            continue

        rq_match = RQ_RE.match(line)
        if rq_match:
            content = rq_match.group(2).strip()
            if content:
                research_questions.append(content)
            current_question = None
            continue

        probe_match = PROBE_RE.match(line)
        if probe_match and current_question is not None:
            content = probe_match.group(1).strip()
            if content and not QUESTION_RE.match(content):
                current_question.probes.append(content)
                continue

        question_match = QUESTION_RE.match(line)
        if question_match:
            question = Question(
                index=int(question_match.group(1)),
                text=question_match.group(2).strip(),
                section=section,
                line_no=line_no,
            )
            questions.append(question)
            current_question = question
            continue

        # 无编号的独立行：若上一行是问题则视为追问，否则视为问题
        if current_question is not None:
            current_question.probes.append(line)
        else:
            question = Question(
                index=len(questions) + 1,
                text=line,
                section=section,
                line_no=line_no,
            )
            questions.append(question)
            current_question = question

    from .rules import detect_language

    language = detect_language(text)

    return Protocol(
        title=title,
        research_questions=research_questions,
        questions=questions,
        language=language,
    )
