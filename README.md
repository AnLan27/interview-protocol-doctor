# Interview Protocol Doctor

> 在访谈开始之前，给你的访谈提纲做一次系统体检：逐条诊断主问题与追问的提问缺陷，核查研究问题（RQ）覆盖矩阵，估算访谈时长，并生成可直接参考写入论文方法论的核查记录。
>
> **在线体验（免安装）**：https://interview-protocol-doctor.streamlit.app/

一个面向**质性研究**的轻量工具。核心分析层（`cli.py` + `src/`）只用 **Python 标准库**，零外部依赖、clone 下来即可运行；Streamlit 网页界面为可选交互增强。支持**中英双语**访谈提纲与**多学科术语包**。

---

## 它解决什么问题

质性访谈的质量在**数据收集之前**就被访谈提纲决定了。但研究生与一线研究者设计提纲时普遍踩坑，且很难靠肉眼自查：

- "你是不是觉得交际法更有效？"——把预期答案塞进问题，受访者容易附和
- "你觉得教材和教法怎么样？"——一个问题问两件事，回答无法归因
- "你喜欢英语吗？为什么？老师怎么教的？"——多问叠加，受访者只记得最后一个
- "你什么时候开始用任务教学法的？"——预设对方在用，未经历者被迫编造
- "你为什么不提前预习？"——防御性"为什么"，容易诱发辩护而非真实动因
- "你对英语教育的看法是什么？"——太大太空，只能得到概括套话
- 一上来就问收入、成绩——破坏信任，后面全废
- 写了 3 个研究问题（RQ），正式提纲却漏掉了 RQ2——访谈结束才发现关键证据缺失

这个工具把 **Kvale & Brinkmann**、**Patton** 与 **Castillo-Montoya（IPR 框架）** 的质性提问原则变成**可执行的检查**，在访谈前就把风险暴露出来。

## 诊断什么

### 1. 单题与追问层：十一类缺陷（中英双语 + 贴合原句的改写参考）

| 缺陷类型 | 风险等级 | 中文例子 | 英文例子 |
| --- | --- | --- | --- |
| 引导性问题 | 高 | "你是不是觉得……" | "Don't you think……" |
| 双重问题 | 高 | "教材和教法怎么样？" | "What about A and B?" |
| 多问叠加 | 高 | "喜欢吗？为什么？怎么学的？" | "Do you like it? Why?" |
| 敏感问题前置 | 高 | 提纲前 1/3 就问收入、成绩 | Early GPA / income questions |
| 预设存在 | 中 | "你什么时候开始用……" | "When did you start……" |
| 防御性「为什么」 | 中 | "你为什么不……" | "Why didn't you……" |
| 价值/情绪加载词 | 中 | "是不是很糟糕 / 浪费时间" | "terrible / waste of time" |
| 抽象宽泛 | 中 | "你怎么看……" | "What do you think about……" |
| 封闭/是非题 | 中 | "……吗？"（自动豁免收尾补充题） | "Do you agree……?" |
| 缺少追问 | 低 | 核心主问题下未设计追问 | Missing probes |
| 术语行话 | 低 | 按所选学科词库识别学术/行业术语 | Domain-specific jargon |

每条诊断都提供：**全量命中片段（支持原文高亮）**、**为什么是问题**、**结合原句上下文的改写参考**；同时还会对**追问文本本身**做引导性、双重问题、预设、加载词等质量检查。

### 2. 整份提纲宏观体检

- **研究问题覆盖矩阵（RQ Alignment Matrix）**：明确标出每个 RQ 对应的访谈题，预警**漏测 RQ** 与**游离问题**。
- **访谈时长与结构预警**：估算半结构化访谈耗时区间，检测**题量过长**、**连续封闭题**、**追问覆盖率偏低**、**缺少收尾补充题**。
- **题量无关的综合健康分**：按单题加权风险密度与宏观结构归一化评分（0–100），5 题和 25 题提纲公平可比。

---

## 快速开始

### 命令行（零依赖，Python 3.9+）

```bash
git clone https://github.com/<your-username>/interview-protocol-doctor.git
cd interview-protocol-doctor

python cli.py examples/student_interview_zh.txt --outdir output
```

生成五份文件：

- `diagnosis.html` — 自包含交互式网页报告（SVG 健康仪表盘、原文高亮、缺陷分布、RQ 矩阵、风险筛选与打印 PDF 样式）
- `diagnosis.md` — Markdown 诊断报告（含论文方法论核查参考片段）
- `protocol_revised.txt` — **带批注的修订版提纲**（保留原章节与备注，改完删批注即可用）
- `issues.csv` — 缺陷清单，可导入 Excel 逐条核对
- `diagnosis.json` — 结构化 JSON 数据，便于脚本集成

常用 CLI 选项：

```bash
# 英文提纲
python cli.py examples/student_interview_en.txt --outdir output

# 查看与指定多学科术语包（支持逗号分隔或 all）
python cli.py --list-domains
python cli.py my_protocol.txt --domain ux_product,general --outdir output

# 使用外部自定义规则 JSON（追加术语、敏感词或关闭指定规则）
python cli.py my_protocol.txt --custom-rules custom_rules.json --outdir output

# 设定最低健康分阈值（低于阈值返回非零退出码）
python cli.py examples/student_interview_zh_revised.txt --fail-under 85
```

### 网页界面（在线体验 / 本地运行）

- **在线免安装体验**：直接打开 https://interview-protocol-doctor.streamlit.app/
- **Windows 一键启动**：下载项目后直接双击根目录下的 `start.bat`（首次运行自动创建虚拟环境并通过清华/阿里云国内镜像安装依赖，完成后自动打开浏览器）
- **手动命令行启动**：

```bash
pip install -r requirements.txt
streamlit run app.py
```

网页端支持：
- **一键载入示例**（中文示例 / 英文示例 / 修订高分示范）或上传 `.txt` / `.md` 文件
- **边改边检与前后对比（Before / After Diff）**：将初版设为基线，在线修改后复检即可直观看到健康分提升与消除的缺陷
- **侧边栏可视化配置**：多选学科术语包，在线追加自定义术语词与敏感词
- **论文方法论摘要一键复制**与 5 种格式报告下载

---

## 提纲格式

```markdown
# 学生英语学习体验访谈提纲

RQ1 学生如何理解形成性评价
RQ2 课堂反馈如何影响学习动机

## 开场与背景

1. 你是不是觉得英语这门课很重要？
   - 追问：能举个例子吗？
   [备注：先说明匿名与保密原则]
2. 你什么时候开始学英语的？

## 核心问题

3. 你怎么看老师的课堂反馈？
```

- `#` 一级标题：文档标题；`##` 二级标题：访谈章节（报告与修订版中完整保留）
- `RQ1` / `研究问题1` / `Research Question 1`：研究问题（用于生成 RQ 覆盖矩阵）
- `1.` / `（1）` / `Q1` / `一、`：主问题（分章节重新编号时自动维护唯一全局题号）
- 缩进行 `- 追问：` / `- Probe:` / `- ...`：追问
- `[备注：...]` / `（注：...）` / `Note: ...`：访谈员备注（不会被误判为追问）

---

## 多学科术语包与自定义规则

内置 6 套常用学科术语包：

| 参数键 (`--domain`) | 适用学科 |
| --- | --- |
| `education`（默认） | 教育学 / 外语教学 |
| `psychology_sociology` | 心理学 / 社会学 |
| `ux_product` | UX / 用户研究 |
| `management` | 管理学 / 组织行为 |
| `healthcare` | 医学 / 护理健康 |
| `general` | 通用研究方法术语 |

无需修改源码即可通过 JSON 文件自定义规则（`--custom-rules`）：

```json
{
  "domains": ["education", "general"],
  "extra_jargon": ["具身认知", "话语分析", "discourse marker"],
  "extra_sensitive": ["绩效考核"],
  "disabled_rules": []
}
```

---

## 项目结构

```text
interview-protocol-doctor/
├── .streamlit/
│   └── config.toml                         # Streamlit 温润学术纸感主题配置
├── start.bat                               # Windows 一键启动脚本（自动建环境 + 国内镜像安装）
├── cli.py                                  # 命令行入口（零依赖）
├── app.py                                  # Streamlit 网页界面（可选）
├── src/
│   ├── parser.py                           # 提纲解析（标题/章节/RQ/主问题/追问/备注）
│   ├── rules.py                            # 十一类缺陷规则库 + 六套学科术语包 + JSON 配置
│   ├── diagnoser.py                        # 诊断引擎、题量归一化健康分、宏观体检与对比
│   └── report.py                           # HTML/Markdown/修订版/CSV/JSON 与方法论摘要
├── examples/
│   ├── student_interview_zh.txt            # 中文反面示例
│   ├── student_interview_zh_revised.txt    # 中文修订高分示范
│   └── student_interview_en.txt            # 英文反面示例
└── tests/
    └── test_diagnoser.py                   # 单元测试（标准库 unittest）
```

## 运行测试

```bash
python -m unittest discover -s tests -v
```

## 边界

规则化诊断是**提纲体检**，不是代笔。它能系统暴露高风险提问与结构漏洞，但不能替代研究者结合具体受访群体与研究语境做出的最终判断。敏感问题仅在提纲前 1/3 视为前置缺陷，常规结尾补充题自动豁免封闭题与追问检查。

## 许可

MIT License。欢迎用于教学、研究和个人项目。
