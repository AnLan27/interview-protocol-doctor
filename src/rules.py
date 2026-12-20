"""访谈提问缺陷规则库（中英双语 + 多学科术语包）。

规则依据 Kvale & Brinkmann《InterViews》、Patton《Qualitative Research &
Evaluation Methods》与 Castillo-Montoya《Interview Protocol Refinement (IPR)》
框架整理。每条规则包含：识别模式、风险等级、为什么是问题、怎么改。

规则完全以纯 Python 标准库数据结构表达，支持通过学科词库或外部 JSON 配置扩展。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    severity: str  # high / medium / low
    patterns: tuple
    reason: str
    suggestion: str
    structural: bool = False  # 结构检查而非文本匹配
    check_probes: bool = False  # 是否同时检查追问文本


@dataclass(frozen=True)
class DomainPack:
    key: str
    label: str
    jargon_patterns: tuple
    sensitive_patterns: tuple = ()


@dataclass
class RuleConfig:
    """诊断规则可选项（默认启用教育/外语教学学科包以保持向后兼容）。"""

    domains: List[str] = field(default_factory=lambda: ["education"])
    extra_jargon: List[str] = field(default_factory=list)
    extra_sensitive: List[str] = field(default_factory=list)
    disabled_rules: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 多学科术语包（可按研究领域勾选）
# ---------------------------------------------------------------------------

DOMAIN_PACKS: Dict[str, DomainPack] = {
    "education": DomainPack(
        key="education",
        label="教育学 / 外语教学",
        jargon_patterns=(
            r"形成性评价", r"终结性评价", r"最近发展区", r"支架式?", r"图式", r"语块",
            r"语料库", r"中介语", r"交际法", r"任务型", r"输入假说",
            r"情感过滤", r"二语习得", r"元认知", r"自我效能", r"语用能力",
            r"核心素养", r"建构主义", r"翻转课堂",
            r"formative assessment", r"summative assessment", r"\bZPD\b",
            r"scaffolding", r"interlanguage", r"comprehensible input",
            r"affective filter", r"\bschema\b", r"\bcorpus\b", r"task-based",
            r"communicative approach", r"metalinguistic", r"self-efficacy",
            r"metacognition", r"constructivism", r"\bSLA\b", r"\bL2\b",
        ),
    ),
    "psychology_sociology": DomainPack(
        key="psychology_sociology",
        label="心理学 / 社会学",
        jargon_patterns=(
            r"认知失调", r"依恋类型", r"社会资本", r"文化资本", r"场域", r"惯习",
            r"归因理论", r"社会认同", r"刻板印象", r"内化", r"异化", r"去个性化",
            r"心理弹性", r"创伤后成长", r"情绪劳动", r"共情疲劳", r"阶层固化",
            r"cognitive dissonance", r"attachment style", r"social capital",
            r"cultural capital", r"\bhabitus\b", r"attribution theory",
            r"social identity", r"emotional labor", r"alienation",
            r"internalization", r"resilience",
        ),
    ),
    "ux_product": DomainPack(
        key="ux_product",
        label="UX / 用户研究",
        jargon_patterns=(
            r"心智模型", r"信息架构", r"转化漏斗", r"留存率", r"交互范式",
            r"用户旅程", r"可用性", r"可供性", r"冷启动", r"痛点", r"触点",
            r"日活", r"次日留存", r"\bNPS\b", r"\bDAU\b", r"\bMAU\b",
            r"mental model", r"information architecture", r"conversion funnel",
            r"affordance", r"onboarding", r"friction", r"churn",
            r"user journey", r"usability", r"touchpoint",
        ),
    ),
    "management": DomainPack(
        key="management",
        label="管理学 / 组织行为",
        jargon_patterns=(
            r"组织公民行为", r"心理安全感", r"变革型领导", r"赋能", r"颗粒度",
            r"闭环", r"抓手", r"协同效应", r"核心竞争力", r"组织认同", r"角色冲突",
            r"organizational citizenship", r"psychological safety",
            r"transformational leadership", r"synergy", r"stakeholder",
            r"role ambiguity", r"empowerment",
        ),
    ),
    "healthcare": DomainPack(
        key="healthcare",
        label="医学 / 护理健康",
        jargon_patterns=(
            r"依从性", r"并发症", r"预后", r"姑息治疗", r"躯体化", r"临床路径",
            r"循证护理", r"共病", r"致病机制", r"康复期管理",
            r"adherence", r"compliance", r"comorbidity", r"prognosis",
            r"palliative", r"somatization", r"etiology", r"clinical pathway",
        ),
        sensitive_patterns=(
            r"病史", r"绝症", r"自杀", r"自残", r"抑郁症", r"精神疾病",
            r"suicid", r"self-harm", r"terminal illness", r"diagnosis",
        ),
    ),
    "general": DomainPack(
        key="general",
        label="通用研究方法术语",
        jargon_patterns=(
            r"信度", r"效度", r"三角互证", r"扎根理论", r"现象学", r"范式",
            r"本体论", r"认识论", r"调节变量", r"中介变量", r"显著性",
            r"triangulation", r"grounded theory", r"phenomenology",
            r"epistemology", r"ontology", r"\bconstruct\b", r"\bparadigm\b",
            r"validity", r"reliability", r"mediator", r"moderator",
        ),
    ),
}


# ---------------------------------------------------------------------------
# 十一类核心提问缺陷规则
# ---------------------------------------------------------------------------

RULES: List[Rule] = [
    Rule(
        code="leading",
        label="引导性问题",
        severity="high",
        check_probes=True,
        patterns=(
            r"你是不是", r"难道不?", r"你不觉得", r"你应该(?:觉得|认为)",
            r"是不是觉得", r"对吧", r"我想你(?:应该|会)", r"很多人都说",
            r"你同意.{0,12}吧", r"不会.{0,8}吗", r"大家都(?:觉得|认为)",
            r"难道不是", r"显然.{0,8}(?:是|很)", r"确实很",
            r"don'?t you think", r"do you (?:agree|believe) that",
            r"wouldn'?t you say", r"isn'?t it true", r"you believe that",
            r"everyone (?:knows|thinks|says)", r"surely you",
            r"it'?s obvious that", r"would you agree", r"correct\?\s*$",
            r"right\?\s*$", r"wouldn'?t you agree",
        ),
        reason="把研究者的预期答案嵌进问题，受访者容易顺从，得到的不是真实经验。",
        suggestion="去掉评价性预设，改为中性开放提问：『你对 X 有什么体验或看法？』『能说说你的实际经历吗？』",
    ),
    Rule(
        code="double_barreled",
        label="双重问题",
        severity="high",
        check_probes=True,
        patterns=(
            r".{1,12}和.{1,12}(?:怎么样|如何|看法|感受|区别|关系|影响)",
            r"分别(?:谈谈|说说|讲讲|介绍)",
            r"两者.{0,10}(?:区别|不同|比较)",
            r"对.{1,12}和.{1,12}的(?:看法|感受|评价|态度)",
            r"(?:以及|并且).{0,15}[?？]",
            r"\band\b.{1,40}\band\b.{1,40}\?",
            r"both .{1,30} and .{1,30}\??",
            r"and (?:how|what) about",
            r"\b(?:view|views|opinion|thoughts?|think|feel|about|regarding)\b[^?]{1,35}\band\b[^?]{1,35}\?",
            r"\bwhat about\b[^?]{1,35}\band\b[^?]{1,35}\?",
            r"respectively",
        ),
        reason="一个问题同时问了两件事，受访者只能择一回答，或给出难以归因的混合回答。",
        suggestion="拆成两个独立问题，每个问题只聚焦一个核心议题，分别追问。",
    ),
    Rule(
        code="stacked_questions",
        label="多问叠加",
        severity="high",
        check_probes=False,
        patterns=(
            r"[?？]\s*[^?？]{2,}[?？]",
        ),
        reason="一条问题里连续抛出多个问句，受访者认知负荷高，通常只回答最后一个而遗漏前面内容。",
        suggestion="保留 1 个核心主问题，把其余子问题移到下方的『追问』里按节奏逐一抛出。",
    ),
    Rule(
        code="presupposition",
        label="预设存在",
        severity="medium",
        check_probes=True,
        patterns=(
            r"什么时候开始", r"何时开始",
            r"你是如何(?:克服|解决|使用|应对).{0,12}的",
            r"用了.{0,10}之后", r"自从你?.{0,12}",
            r"既然你", r"你一直", r"为什么(?:还|仍然|一直)",
            r"when did you start", r"how did you .{1,30}ing",
            r"since you", r"after you (?:started|began|used)",
            r"what made you", r"do you still", r"have you stopped",
            r"how long have you been",
        ),
        reason="问题预设了某件事已经发生（如『你什么时候开始用 X』预设对方在用），未经历者可能被迫编造。",
        suggestion="先确认是否经历过，再问细节：『你有用过 X 吗？如果有，是从什么时候开始的？』",
    ),
    Rule(
        code="defensive_why",
        label="防御性『为什么』",
        severity="medium",
        check_probes=True,
        patterns=(
            r"为什么不", r"为啥不", r"怎么不", r"为何不",
            r"你为什么(?:没|没有|不)",
            r"why don'?t you", r"why didn'?t you",
            r"why haven'?t you", r"why aren'?t you", r"why wouldn'?t you",
        ),
        reason="带有质问意味的『为什么不……』易触发受访者防御心理，使其给出合理化辩解而非真实动因（Patton 原则）。",
        suggestion="改为中性归因提问：『是什么原因让你没有选择……？』『当时是什么情况影响了你的决定？』",
    ),
    Rule(
        code="loaded_language",
        label="价值/情绪加载词",
        severity="medium",
        check_probes=True,
        patterns=(
            r"浪费时间", r"糟糕", r"低效", r"毫无意义", r"没用", r"无用",
            r"太差", r"落后", r"枯燥乏味", r"完美的", r"极其优秀",
            r"\bwaste of time\b", r"\bterrible\b", r"\bhorrible\b",
            r"\buseless\b", r"\bineffective\b", r"\bawful\b",
            r"\bpathetic\b", r"\bwonderful\b", r"\bbrilliant\b",
        ),
        reason="问题中嵌入了带有明显好恶或情绪色彩的形容词，会框定受访者的评价基调。",
        suggestion="替换成中性描述词，把评价权交给受访者：『你觉得这种方式的效果如何？对你产生了哪些影响？』",
    ),
    Rule(
        code="overly_broad",
        label="抽象宽泛",
        severity="medium",
        check_probes=False,
        patterns=(
            r"你怎么看", r"你对.{0,12}的看法", r"谈谈.{0,12}看法",
            r"你的想法", r"总体.{0,8}(?:看法|感受|想法)",
            r"关于.{0,12}说说", r"什么看法", r"如何看待",
            r"对.{0,12}有什么想法", r"你怎样理解",
            r"what do you think (?:about|of)", r"tell me about your",
            r"your views on", r"what is your view", r"how do you feel about",
            r"\bin general\b", r"\bgenerally speaking\b", r"\boverall\b",
        ),
        reason="问题过大过抽象，受访者往往只能给出概括性套话，难以触及具体经验与情境细节。",
        suggestion="锚定到具体事件或时间点：『最近一次课堂上你具体是怎么做的？』『能讲一个印象最深的经历吗？』",
    ),
    Rule(
        code="closed",
        label="封闭/是非题",
        severity="medium",
        check_probes=False,
        patterns=(
            r"是不是", r"对不对", r"有没有", r"能不能", r"是否会",
            r"是否", r"好不好", r"行不行", r"是.{1,8}还是.{1,8}",
            r"吗\s*[?？]\s*$", r"吧\s*[?？]\s*$",
            # 英文是非题：句首为助动词（避免误伤 When did you... 等特殊疑问句）
            r"^\s*(?:do|does|did|is|are|was|were|can|could|have|has|will|would|shall|should)\b",
        ),
        reason="只能用『是/否』或简短选项回答，限制了受访者展开叙述的空间。",
        suggestion="改用『如何』『什么』『哪方面』『能描述一下……的经过』等开放句式，给叙述留出空间。",
    ),
    Rule(
        code="missing_probe",
        label="缺少追问",
        severity="low",
        patterns=(),
        structural=True,
        reason="主问题后没有设计追问，受访者回答笼统时访谈员难以顺势深入。",
        suggestion="为核心问题准备 1–2 条追问：『能举一个具体例子吗？』『当时你具体是怎么想的？』",
    ),
    Rule(
        code="sensitive_early",
        label="敏感问题前置",
        severity="high",
        check_probes=False,
        patterns=(
            r"收入", r"工资", r"薪水", r"成绩", r"挂科",
            r"家庭", r"父母", r"离婚", r"分手", r"政治", r"宗教",
            r"隐私", r"年龄", r"婚姻", r"学费", r"失败", r"看不起",
            r"抑郁", r"焦虑", r"负债", r"失业",
            r"\bsalary\b", r"\bincome\b", r"\bgrades?\b", r"\bGPA\b",
            r"\bdivorce\b", r"religio", r"politic", r"\btuition\b",
            r"\bage\b", r"\bdebt\b", r"mental health",
        ),
        reason="敏感话题放在访谈前段会破坏信任关系，受访者容易防御性应付或产生抵触。",
        suggestion="把敏感问题移到访谈中后段，并在提问前重申保密原则、使用中性缓冲措辞。",
    ),
    Rule(
        code="jargon",
        label="术语行话",
        severity="low",
        check_probes=True,
        patterns=(),  # 动态由学科包 + 自定义词典组装（默认含 education）
        reason="学术或行业术语受访者未必理解，容易答非所问，或诱使他们猜测研究者想要的『标准答案』。",
        suggestion="翻译成受访者熟悉的日常语言，或在保留术语的同时附带一句通俗解释。",
    ),
]

RULE_BY_CODE = {rule.code: rule for rule in RULES}

# 常规结尾/暖场收束题豁免模式（避免被误报为封闭题或缺少追问）
CLOSING_EXEMPT_PATTERNS = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"还有什么.{0,12}(?:补充|想说|想分享|建议|遗漏)",
        r"有没有.{0,10}(?:补充|其他想法|想问)",
        r"anything else.{0,25}(?:add|share|mention|say)",
        r"would you like to add",
        r"any (?:other|final) thoughts",
    )
)

# 常规礼貌邀请式追问豁免（如“能举个例子吗？”不按封闭题或引导题误杀）
POLITE_PROBE_PATTERNS = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"能(?:不能)?(?:举个|说个|给个)?例子",
        r"能(?:不能)?具体说说",
        r"could you (?:give|share|provide) an? example",
        r"could you elaborate",
        r"can you tell me more",
    )
)

# 研究问题对齐用的中英文停用词
STOPWORDS_ZH = {
    "的", "了", "和", "与", "在", "是", "对", "如何", "什么", "怎么", "怎样",
    "是否", "有", "吗", "呢", "啊", "吧", "我", "你", "他", "她", "它", "们",
    "一个", "这个", "那个", "这些", "那些", "以及", "或者", "还是", "进行",
    "产生", "觉得", "认为", "关于", "对于", "方面", "之间", "为什么", "哪些",
    "有没有", "是不是", "时候", "可以", "能够", "不会", "没有", "平时",
}
STOPWORDS_EN = {
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are",
    "was", "were", "do", "does", "did", "how", "what", "why", "when", "where",
    "who", "which", "that", "this", "these", "those", "with", "about", "as",
    "at", "by", "it", "its", "be", "been", "from", "you", "your", "they",
    "their", "can", "could", "would", "should", "will", "have", "has", "had",
    "there", "anything", "else", "like", "think", "feel", "tell", "give",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+")
_EN_WORD_RE = re.compile(r"[a-zA-Z]+")
# 用于先按停用词切分中文片段，避免拼出无意义的跨停用词 n-gram
_ZH_SPLIT_STOP_RE = re.compile(
    "|".join(sorted((re.escape(w) for w in STOPWORDS_ZH), key=len, reverse=True))
)


def _escape_terms(terms: Iterable[str]) -> List[re.Pattern]:
    compiled: List[re.Pattern] = []
    for raw in terms:
        term = raw.strip()
        if not term:
            continue
        # 纯英文短词加词边界，防止子串误伤
        if re.fullmatch(r"[A-Za-z0-9_-]+", term):
            pattern = rf"\b{re.escape(term)}\b"
        else:
            pattern = re.escape(term)
        compiled.append(re.compile(pattern, re.IGNORECASE))
    return compiled


def compile_rules(config: Optional[RuleConfig] = None) -> Dict[str, List[re.Pattern]]:
    """根据可选配置把每条规则的字符串模式编译成正则列表。"""
    cfg = config if config is not None else RuleConfig()
    selected_domains = list(cfg.domains)
    if "all" in selected_domains:
        selected_domains = list(DOMAIN_PACKS.keys())

    compiled: Dict[str, List[re.Pattern]] = {}
    for rule in RULES:
        patterns = [re.compile(p, re.IGNORECASE) for p in rule.patterns]

        if rule.code == "jargon":
            for domain_key in selected_domains:
                pack = DOMAIN_PACKS.get(domain_key)
                if pack:
                    patterns.extend(re.compile(p, re.IGNORECASE) for p in pack.jargon_patterns)
            patterns.extend(_escape_terms(cfg.extra_jargon))

        elif rule.code == "sensitive_early":
            for domain_key in selected_domains:
                pack = DOMAIN_PACKS.get(domain_key)
                if pack and pack.sensitive_patterns:
                    patterns.extend(re.compile(p, re.IGNORECASE) for p in pack.sensitive_patterns)
            patterns.extend(_escape_terms(cfg.extra_sensitive))

        compiled[rule.code] = patterns
    return compiled


COMPILED = compile_rules()


def load_rule_config(path: str | Path) -> RuleConfig:
    """从外部 JSON 文件加载自定义规则配置。

    支持字段：
    - domains: ["education", "ux_product"] 或 ["all"]
    - extra_jargon: ["术语A", "term B"]
    - extra_sensitive: ["敏感词A"]
    - disabled_rules: ["missing_probe"]
    """
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("自定义规则配置文件顶层必须是 JSON 对象。")
    return RuleConfig(
        domains=list(data.get("domains", ["education"])),
        extra_jargon=list(data.get("extra_jargon", [])),
        extra_sensitive=list(data.get("extra_sensitive", [])),
        disabled_rules=list(data.get("disabled_rules", [])),
    )


def detect_language(text: str) -> str:
    """判断提纲语言：zh / en / mixed / unknown。"""
    cjk = len(_CJK_RE.findall(text))
    en = len(_EN_WORD_RE.findall(text))
    if cjk and en > cjk:
        return "mixed"
    if cjk:
        return "zh"
    if en:
        return "en"
    return "unknown"


def is_closing_question(text: str) -> bool:
    """判断是否为常规结尾补充提问。"""
    return any(p.search(text) for p in CLOSING_EXEMPT_PATTERNS)


def is_polite_probe(text: str) -> bool:
    """判断是否为常规礼貌邀请式追问。"""
    return any(p.search(text) for p in POLITE_PROBE_PATTERNS)


def keywords(text: str) -> set:
    """从研究问题或访谈问题中抽取用于对齐的实词关键词。"""
    lower = text.lower()
    words = {
        word for word in _EN_WORD_RE.findall(lower)
        if len(word) > 2 and word not in STOPWORDS_EN
    }
    # 简单的英文复数/词尾归一，提升 feedback/grade/grades 等对齐准确度
    normalized_en = set()
    for word in words:
        normalized_en.add(word)
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            normalized_en.add(word[:-1])
    words = normalized_en

    # 中文先按非中文标点切块，再按停用词切分，仅在实词片段内提取 2-3 字 n-gram
    for seq in _CJK_SEQ_RE.findall(lower):
        for segment in _ZH_SPLIT_STOP_RE.split(seq):
            if len(segment) < 2:
                continue
            if len(segment) <= 3:
                words.add(segment)
                continue
            for size in (2, 3):
                for i in range(len(segment) - size + 1):
                    chunk = segment[i:i + size]
                    if chunk not in STOPWORDS_ZH:
                        words.add(chunk)
    return words
