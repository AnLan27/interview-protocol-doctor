"""访谈提问缺陷规则库（中英双语）。

八类缺陷依据 Kvale & Brinkmann《InterViews》与 Patton《Qualitative Research
& Evaluation Methods》的提问原则整理。每条规则包含：识别模式、风险等级、
为什么是问题、怎么改。规则集中在数据文件式的列表里，便于研究者按自己
的学科语境增补词条。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    severity: str  # high / medium / low
    patterns: tuple
    reason: str
    suggestion: str
    structural: bool = False  # 结构检查而非文本匹配


# ---------------------------------------------------------------------------
# 八类缺陷
# ---------------------------------------------------------------------------

RULES: List[Rule] = [
    Rule(
        code="leading",
        label="引导性问题",
        severity="high",
        patterns=(
            r"你是不是", r"难道不?", r"你不觉得", r"你应该(?:觉得|认为)",
            r"是不是觉得", r"对吧", r"我想你(?:应该|会)", r"很多人都说",
            r"你同意.{0,12}吧", r"不会.{0,8}吗", r"大家都(?:觉得|认为)",
            r"don'?t you think", r"do you (?:agree|believe) that",
            r"wouldn'?t you say", r"isn'?t it true", r"you believe that",
            r"everyone (?:knows|thinks|says)", r"surely you",
            r"it'?s obvious that", r"would you agree", r"correct\?\s*$",
            r"right\?\s*$",
        ),
        reason="把研究者的预期答案嵌进问题，受访者容易顺从，得到的不是真实经验。",
        suggestion="去掉评价性预设，改为开放式提问：『你对 X 有什么看法？』『能说说你的经历吗？』",
    ),
    Rule(
        code="double_barreled",
        label="双重问题",
        severity="high",
        patterns=(
            r".{1,12}和.{1,12}(?:怎么样|如何|看法)",
            r"分别(?:谈谈|说说|讲讲)",
            r"两者.{0,10}(?:区别|不同|比较)",
            r"对.{1,10}和.{1,10}的(?:看法|感受)",
            r"(?:以及|并且).{0,12}\?",
            r"\band\b.{1,40}\band\b.{1,40}\?",
            r"both .{1,30} and .{1,30}\?",
            r"and (?:how|what) about",
            r"respectively",
        ),
        reason="一个问题同时问了两件事，受访者只能择一回答，或给出含糊的混合答案。",
        suggestion="拆成两个独立问题，每个问题只聚焦一个议题。",
    ),
    Rule(
        code="presupposition",
        label="预设存在",
        severity="medium",
        patterns=(
            r"什么时候开始", r"何时开始", r"为什么不", r"怎么不",
            r"你是如何.{0,12}的", r"用了.{0,10}之后", r"自从.{0,12}",
            r"既然你", r"你.{0,8}的时候", r"有没有.{0,10}过",
            r"when did you start", r"why don'?t you", r"how did you .{1,30}ing",
            r"since you", r"after you", r"what made you",
            r"do you still", r"have you stopped",
        ),
        reason="问题预设了某件事已经发生（如『你什么时候开始用 X』预设了在用），未经历者被迫编造。",
        suggestion="先确认是否发生过，再问细节：『你有用过 X 吗？如果有，是什么时候开始的？』",
    ),
    Rule(
        code="overly_broad",
        label="抽象宽泛",
        severity="medium",
        patterns=(
            r"你怎么看", r"你对.{0,12}的看法", r"谈谈.{0,12}看法",
            r"你的想法", r"总体.{0,8}(?:看法|感受|想法)",
            r"关于.{0,12}说说", r"什么看法", r"如何看待",
            r"对.{0,12}有什么想法", r"你怎样理解",
            r"what do you think (?:about|of)", r"tell me about your",
            r"your views on", r"what is your view", r"how do you feel about",
            r"in general", r"generally speaking", r"overall",
        ),
        reason="问题过大过抽象，受访者只能给出空泛的套话，难以落到具体经验。",
        suggestion="收窄到具体情境或行为：『上次课堂上你具体是怎么做的？』『能举一个印象最深的例子吗？』",
    ),
    Rule(
        code="closed",
        label="封闭/是非题",
        severity="medium",
        patterns=(
            r"是不是", r"对不对", r"有没有", r"能不能", r"是否会",
            r"是否", r"好不好", r"行不行", r"是.{1,8}还是.{1,8}",
            r"吗\s*[?？]\s*$", r"吧\s*[?？]\s*$",
            # 英文是非题：句首为助动词（避免误伤 When did you... 等特殊疑问句）
            r"^\s*(?:do|does|did|is|are|was|were|can|could|have|has|will|would|shall|should)\b",
        ),
        reason="只能用『是/否』或简短选项回答，限制了受访者展开叙述的空间。",
        suggestion="把是非题改成特殊疑问句：『是什么』『为什么』『能描述一下吗』，给叙述留出空间。",
    ),
    Rule(
        code="missing_probe",
        label="缺少追问",
        severity="low",
        patterns=(),
        structural=True,
        reason="主问题后没有设计追问，受访者的回答一旦笼统就无从深入。",
        suggestion="为每个核心问题准备至少一条追问：『能举个例子吗？』『当时你具体是怎么想的？』",
    ),
    Rule(
        code="sensitive_early",
        label="敏感问题前置",
        severity="high",
        patterns=(
            r"收入", r"工资", r"薪水", r"成绩", r" frac", r"挂科",
            r"家庭", r"父母", r"离婚", r"分手", r"政治", r"宗教",
            r"隐私", r"年龄", r"婚姻", r"学费", r"失败", r"看不起",
            r"salary", r"income", r"\bgrade\b", r"\bGPA\b", r"divorce",
            r"religio", r"politic", r"tuition", r"\bage\b",
        ),
        reason="敏感话题放在访谈开头会破坏信任，受访者容易防御性回答或中途退出。",
        suggestion="把敏感问题移到访谈后段，先说明保密原则，并用中性措辞引入。",
    ),
    Rule(
        code="jargon",
        label="术语行话",
        severity="low",
        patterns=(
            r"形成性评价", r"最近发展区", r"支架", r"图式", r"语块",
            r"语料库", r"中介语", r"交际法", r"任务型", r"输入假说",
            r"情感过滤", r"二语习得", r"元认知", r"自我效能", r"语用能力",
            r"formative assessment", r"\bZPD\b", r"scaffolding",
            r"interlanguage", r"comprehensible input", r"affective filter",
            r"\bschema\b", r"\bcorpus\b", r"task-based",
            r"communicative approach", r"metalinguistic", r"self-efficacy",
            r"\bSLA\b", r"\bL2\b",
        ),
        reason="学术术语受访者未必理解，容易答非所问，也可能诱导他们猜测『正确答案』。",
        suggestion="换成日常语言：把『形成性评价』说成『平时的小测验和反馈』，必要时附一句解释。",
    ),
]

RULE_BY_CODE = {rule.code: rule for rule in RULES}

# 敏感词中误伤的噪声（如 "frac" 是占位，实际不使用）
_SENSITIVE_STOP = {" frac"}

# 研究问题对齐用的停用词
STOPWORDS_ZH = {"的", "了", "和", "与", "在", "是", "对", "如何", "什么", "怎么", "怎样", "是否", "有", "吗", "呢", "我", "你", "他", "们", "一个", "这个", "那个"}
STOPWORDS_EN = {
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are",
    "was", "were", "do", "does", "did", "how", "what", "why", "that", "this",
    "with", "about", "as", "at", "by", "it", "its", "be", "been", "from",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_EN_WORD_RE = re.compile(r"[a-zA-Z]+")


def compile_rules() -> dict:
    """把每条规则的字符串模式编译成正则对象。"""
    compiled = {}
    for rule in RULES:
        compiled[rule.code] = [
            re.compile(pattern, re.IGNORECASE) for pattern in rule.patterns
        ]
    return compiled


COMPILED = compile_rules()


def detect_language(text: str) -> str:
    """判断提纲语言：zh / en / mixed。"""
    cjk = len(_CJK_RE.findall(text))
    en = len(_EN_WORD_RE.findall(text))
    if cjk and en > cjk:
        return "mixed"
    if cjk:
        return "zh"
    if en:
        return "en"
    return "unknown"


def keywords(text: str) -> set:
    """从研究问题里抽取用于对齐的关键词。"""
    text = text.lower()
    words = {
        word for word in _EN_WORD_RE.findall(text)
        if len(word) > 2 and word not in STOPWORDS_EN
    }
    # 中文按 2-3 字切块
    cjk_text = "".join(_CJK_RE.findall(text))
    for size in (2, 3):
        for i in range(len(cjk_text) - size + 1):
            chunk = cjk_text[i:i + size]
            if chunk not in STOPWORDS_ZH:
                words.add(chunk)
    return words
