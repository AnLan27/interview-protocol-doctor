"""访谈提纲解析器。

支持中英混合提纲，识别：标题、章节标题、研究问题、主问题、追问与访谈员备注。

示例格式::

    # 学生英语学习体验访谈提纲
    RQ1 学生如何理解形成性评价
    RQ2 反馈如何影响学习动机

    ## 开场与背景
    1. 你是不是觉得形成性评价很重要？
       - 追问：能举个例子吗？
       [备注：先介绍保密原则]
    2. 你怎么看老师的反馈？
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

# 研究问题：RQ1 xxx / 研究问题1：xxx / Research Question 1: xxx
RQ_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:RQ|研究问题|research\s+question)\s*(\d+)\s*[.．：:、)\）-]?\s*(.*)$",
    re.IGNORECASE,
)

# 访谈员备注行：[备注：...] / (注：...) / 备注：... / Note: ... / > ...
NOTE_RE = re.compile(
    r"^\s*(?:>\s*(.+)|[\[【(（]\s*(?:备注|注|说明|提示|note|tip)\s*[:：]?\s*(.+?)[\]】)）]|(?:备注|注|note)\s*[:：]\s*(.+))$",
    re.IGNORECASE,
)

# 追问：- 追问：xxx / - Probe: xxx / 追问：xxx / Follow-up: xxx
PROBE_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:追问|延伸|probe|follow[- ]?up)\s*\d*\s*[:：]?\s*(.+)$",
    re.IGNORECASE,
)

# 缩进的无序列表项作为追问：  - xxx /   * xxx /   • xxx
INDENTED_BULLET_RE = re.compile(r"^(?:[ \t]{2,})[-*•]\s+(.+)$")

# 主问题：1. xxx / Q1 xxx / 1）xxx / （1）xxx / 问题1：xxx / - 1. xxx
QUESTION_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?(?:(?:Q|问题)\s*(\d+)\s*[.．、）):：]?\s*|[\(（](\d+)[\)）]\s*[.．、:：]?\s*|(\d+)\s*[.．、）):：]\s*)(.+)$",
    re.IGNORECASE,
)

# 中文数字编号主问题：一、xxx / 二、xxx（不含 ## 章节标题）
CN_NUM_QUESTION_RE = re.compile(r"^\s*([一二三四五六七八九十]+)[、.．]\s*(.+)$")

# 章节标题：## 一、导入问题（一级标题 # 留给文档标题）
SECTION_RE = re.compile(r"^\s*#{2,6}\s+(.+)$")

# 文档一级标题：# 学生访谈提纲
TITLE_RE = re.compile(r"^\s*#\s+(.+)$")


@dataclass
class Question:
    index: int
    text: str
    probes: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    section: str = ""
    line_no: int = 0
    original_label: str = ""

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


def _extract_note(line: str) -> Optional[str]:
    match = NOTE_RE.match(line)
    if not match:
        return None
    for group in match.groups():
        if group and group.strip():
            return group.strip()
    return None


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

        # 研究问题
        rq_match = RQ_RE.match(line)
        if rq_match:
            content = rq_match.group(2).strip()
            if content:
                research_questions.append(content)
            current_question = None
            continue

        # 访谈员备注（不误判为追问或主问题）
        note_content = _extract_note(line)
        if note_content is not None:
            if current_question is not None:
                current_question.notes.append(note_content)
            continue

        # 显式追问
        probe_match = PROBE_RE.match(line)
        if probe_match and current_question is not None:
            content = probe_match.group(1).strip()
            if content and not QUESTION_RE.match(content):
                current_question.probes.append(content)
                continue

        # 缩进列表项追问
        indented_bullet = INDENTED_BULLET_RE.match(raw)
        if indented_bullet and current_question is not None:
            content = indented_bullet.group(1).strip()
            if content and not QUESTION_RE.match(content):
                current_question.probes.append(content)
                continue

        # 编号主问题
        question_match = QUESTION_RE.match(line)
        if question_match:
            orig_num = question_match.group(1) or question_match.group(2) or question_match.group(3) or ""
            q_text = question_match.group(4).strip()
            question = Question(
                index=len(questions) + 1,
                text=q_text,
                section=section,
                line_no=line_no,
                original_label=orig_num,
            )
            questions.append(question)
            current_question = question
            continue

        # 中文数字编号主问题
        cn_match = CN_NUM_QUESTION_RE.match(line)
        if cn_match:
            question = Question(
                index=len(questions) + 1,
                text=cn_match.group(2).strip(),
                section=section,
                line_no=line_no,
                original_label=cn_match.group(1),
            )
            questions.append(question)
            current_question = question
            continue

        # 无编号独立行：若上一行是问题则视为追问，否则视为问题
        if current_question is not None:
            cleaned = re.sub(r"^[-*•]\s+", "", line).strip()
            if cleaned:
                current_question.probes.append(cleaned)
        else:
            cleaned = re.sub(r"^[-*•]\s+", "", line).strip()
            if cleaned:
                question = Question(
                    index=len(questions) + 1,
                    text=cleaned,
                    section=section,
                    line_no=line_no,
                    original_label=str(len(questions) + 1),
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
