"""核心模块、报告导出与 CLI 单元测试（纯标准库 unittest）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli import main as cli_main  # noqa: E402
from src.diagnoser import compare_reports, diagnose  # noqa: E402
from src.parser import parse_protocol  # noqa: E402
from src.report import (  # noqa: E402
    _svg_gauge,
    generate_html,
    generate_issues_csv,
    generate_json,
    generate_markdown,
    generate_methodology_snippet,
    generate_revised_protocol,
    highlight_html,
    save_all,
)
from src.rules import RuleConfig, detect_language, load_rule_config  # noqa: E402

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


class ParserTests(unittest.TestCase):
    def test_parse_chinese_protocol(self):
        text = (
            "# 学生访谈提纲\n"
            "RQ1 学生如何理解形成性评价\n\n"
            "1. 你是不是觉得形成性评价很重要？\n"
            "   - 追问：能举个例子吗？\n"
            "2. 你怎么看老师的反馈？\n"
        )
        protocol = parse_protocol(text)
        self.assertEqual(protocol.title, "学生访谈提纲")
        self.assertEqual(protocol.research_questions, ["学生如何理解形成性评价"])
        self.assertEqual(len(protocol.questions), 2)
        self.assertEqual(protocol.questions[0].probes, ["能举个例子吗？"])

    def test_parse_english_protocol(self):
        text = (
            "RQ1 How do students perceive feedback?\n\n"
            "1. Don't you think English is important?\n"
            "   - Probe: Could you give an example?\n"
        )
        protocol = parse_protocol(text)
        self.assertEqual(protocol.questions[0].probes, ["Could you give an example?"])
        self.assertEqual(detect_language(text), "en")

    def test_section_headings_and_unique_indices(self):
        text = (
            "# 提纲\n"
            "## 开场\n"
            "1. 第一个问题？\n"
            "## 结尾\n"
            "1. 第二个问题？\n"
        )
        protocol = parse_protocol(text)
        self.assertEqual(protocol.questions[0].section, "开场")
        self.assertEqual(protocol.questions[1].section, "结尾")
        # 即使分章节重新从 1 开始编号，全局 index 也应唯一递增
        self.assertEqual([q.index for q in protocol.questions], [1, 2])
        self.assertEqual([q.original_label for q in protocol.questions], ["1", "1"])

    def test_chinese_numerals_parentheses_and_notes(self):
        text = (
            "（1）回忆一下你上次使用这款软件的经历？\n"
            "   - 追问：当时遇到了什么情况？\n"
            "   [备注：此处可展示界面截图]\n"
            "二、这个过程中最让你印象深刻的是什么？\n"
        )
        protocol = parse_protocol(text)
        self.assertEqual(len(protocol.questions), 2)
        self.assertEqual(protocol.questions[0].probes, ["当时遇到了什么情况？"])
        self.assertEqual(protocol.questions[0].notes, ["此处可展示界面截图"])
        self.assertEqual(protocol.questions[1].original_label, "二")


class DiagnoserTests(unittest.TestCase):
    def test_leading_and_closed(self):
        protocol = parse_protocol("1. 你是不是觉得英语很重要？\n2. 你怎么看英语学习？\n")
        report = diagnose(protocol)
        codes = [issue.code for issue in report.diagnoses[0].issues]
        self.assertIn("leading", codes)
        self.assertIn("closed", codes)

    def test_missing_probe(self):
        protocol = parse_protocol("1. 你怎么看老师的反馈？\n")
        report = diagnose(protocol)
        self.assertIn("missing_probe", [issue.code for issue in report.diagnoses[0].issues])

    def test_probe_present(self):
        protocol = parse_protocol("1. 你怎么看老师的反馈？\n   - 追问：能举个例子吗？\n")
        report = diagnose(protocol)
        self.assertNotIn("missing_probe", [issue.code for issue in report.diagnoses[0].issues])

    def test_sensitive_early_only(self):
        early = parse_protocol("1. 你的收入和家庭背景怎么样？\n2. 第二题？\n3. 第三题？\n4. 第四题？\n5. 第五题？\n")
        report = diagnose(early)
        self.assertIn("sensitive_early", [issue.code for issue in report.diagnoses[0].issues])

        late = parse_protocol("1. 第一题？\n2. 第二题？\n3. 第三题？\n4. 第四题？\n5. 你的收入和家庭背景怎么样？\n")
        report = diagnose(late)
        self.assertNotIn("sensitive_early", [issue.code for issue in report.diagnoses[-1].issues])

    def test_rq_alignment_and_uncovered_warning(self):
        protocol = parse_protocol(
            "RQ1 学生如何理解形成性评价\n"
            "RQ2 家庭支持如何影响学习动机\n\n"
            "1. 你怎么理解形成性评价？\n"
            "2. 你平时怎么学英语？\n"
        )
        report = diagnose(protocol)
        self.assertIn(1, report.diagnoses[0].aligned_rqs)
        self.assertNotIn(1, report.diagnoses[1].aligned_rqs)
        self.assertEqual(report.uncovered_rqs, [2])
        self.assertIn("uncovered_rq", [w.code for w in report.warnings])

    def test_english_wh_question_not_closed(self):
        protocol = parse_protocol("1. When did you start learning English?\n")
        report = diagnose(protocol)
        self.assertNotIn("closed", [issue.code for issue in report.diagnoses[0].issues])

    def test_screening_question_not_presupposition(self):
        # 合理的筛选问句“你有没有用过 X”不应被误报为预设存在
        protocol = parse_protocol("1. 你之前有没有接触过同伴互评？\n   - 追问：如果有，能讲讲具体经过吗？\n")
        report = diagnose(protocol)
        self.assertNotIn("presupposition", [issue.code for issue in report.diagnoses[0].issues])

    def test_new_rules_stacked_defensive_why_loaded_and_probe_check(self):
        text = (
            "1. 你喜欢这门课吗？为什么不提前预习？老师是不是很糟糕？\n"
            "   - 追问：你是不是觉得这完全是浪费时间？\n"
        )
        protocol = parse_protocol(text)
        report = diagnose(protocol)
        q_codes = {issue.code for issue in report.diagnoses[0].issues if issue.target == "question"}
        p_codes = {issue.code for issue in report.diagnoses[0].issues if issue.target == "probe"}
        self.assertIn("stacked_questions", q_codes)
        self.assertIn("defensive_why", q_codes)
        self.assertIn("loaded_language", q_codes)
        self.assertIn("leading", p_codes)
        self.assertIn("loaded_language", p_codes)

    def test_closing_question_exempt_from_closed_and_missing_probe(self):
        text = (
            "## 开场\n1. 回忆一下你学英语的经历？\n   - 追问：能举个例子吗？\n"
            "## 结尾\n2. 关于今天聊的内容，你还有什么想补充的吗？\n"
        )
        protocol = parse_protocol(text)
        report = diagnose(protocol)
        closing_diag = report.diagnoses[-1]
        self.assertTrue(closing_diag.is_closing)
        codes = {issue.code for issue in closing_diag.issues}
        self.assertNotIn("closed", codes)
        self.assertNotIn("missing_probe", codes)

    def test_multiple_jargon_matches_collected(self):
        protocol = parse_protocol("1. 老师用 ZPD 和支架式反馈的时候，你的体验是什么？\n   - 追问：能举个例子吗？\n")
        report = diagnose(protocol)
        jargon_issues = [i for i in report.diagnoses[0].issues if i.code == "jargon"]
        self.assertEqual(len(jargon_issues), 1)
        self.assertGreaterEqual(len(jargon_issues[0].matches), 2)

    def test_english_double_barreled_detection(self):
        path = EXAMPLES_DIR / "student_interview_en.txt"
        report = diagnose(parse_protocol(path.read_text(encoding="utf-8")))
        q4_codes = {i.code for i in report.diagnoses[3].issues}
        q6_codes = {i.code for i in report.diagnoses[5].issues}
        self.assertIn("double_barreled", q4_codes)
        self.assertIn("double_barreled", q6_codes)

    def test_domain_packs_and_custom_config(self):
        protocol = parse_protocol("1. 你在冷启动阶段的转化漏斗体验如何？\n   - 追问：能具体说说吗？\n")
        edu_report = diagnose(protocol, config=RuleConfig(domains=["education"]))
        ux_report = diagnose(protocol, config=RuleConfig(domains=["ux_product"]))
        self.assertNotIn("jargon", [i.code for i in edu_report.diagnoses[0].issues])
        self.assertIn("jargon", [i.code for i in ux_report.diagnoses[0].issues])

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "rules.json"
            cfg_path.write_text(
                json.dumps({"domains": [], "extra_jargon": ["具身认知"], "disabled_rules": ["missing_probe"]}),
                encoding="utf-8",
            )
            cfg = load_rule_config(cfg_path)
            custom_report = diagnose(parse_protocol("1. 请描述你在具身认知活动中的体验？\n"), config=cfg)
            codes = {i.code for i in custom_report.diagnoses[0].issues}
            self.assertIn("jargon", codes)
            self.assertNotIn("missing_probe", codes)

    def test_health_score_decoupled_from_length_and_before_after_compare(self):
        zh_raw = EXAMPLES_DIR / "student_interview_zh.txt"
        zh_rev = EXAMPLES_DIR / "student_interview_zh_revised.txt"
        raw_report = diagnose(parse_protocol(zh_raw.read_text(encoding="utf-8")))
        rev_report = diagnose(parse_protocol(zh_rev.read_text(encoding="utf-8")))

        self.assertTrue(0 <= raw_report.health_score <= 100)
        self.assertGreater(rev_report.health_score, raw_report.health_score + 20)
        self.assertGreaterEqual(rev_report.health_score, 85.0)

        diff = compare_reports(raw_report, rev_report)
        self.assertGreater(diff["score_delta"], 20)
        self.assertLess(diff["issues_delta"], 0)

        # 20 道高质量题 + 仅 2 题少追问，健康分仍应保持高位（不再因题量长而被扣成低分）
        long_lines = [f"{i}. 回忆最近一次课堂实践，你具体做了什么？\n   - 追问：能举个例子吗？" for i in range(1, 19)]
        long_lines += [
            "19. 当时你的同伴有什么反应？",
            "20. 关于今天的话题，你还有什么想补充的吗？",
        ]
        long_report = diagnose(parse_protocol("\n".join(long_lines)))
        self.assertGreaterEqual(long_report.health_score, 90.0)


class ReportAndCLITests(unittest.TestCase):
    def test_svg_gauge_geometry_and_boundaries(self):
        svg_0 = _svg_gauge(0)
        svg_75 = _svg_gauge(75)
        svg_100 = _svg_gauge(100)
        # 半圆仪表盘的 large-arc-flag 始终应为 0（修复 >50 分反画 Bug）
        self.assertNotIn(" 1 1 ", svg_75)
        self.assertIn(" 0 1 ", svg_75)
        self.assertIn(" 0 1 ", svg_100)
        self.assertIn("0</text>", svg_0)

    def test_html_card_issue_count_not_percentage(self):
        # 恰好 1 处缺陷时，HTML 卡片不能显示成 100%
        protocol = parse_protocol("1. 回忆一下你上次学习英语的经历？\n")
        report = diagnose(protocol)
        self.assertEqual(report.total_issues, 1)
        html_out = generate_html(report)
        self.assertIn('<div class="label">缺陷总数</div><div class="value">1</div>', html_out)
        self.assertNotIn('<div class="label">缺陷总数</div><div class="value">100%</div>', html_out)

    def test_markdown_no_html_entities_and_preserves_sections(self):
        path = EXAMPLES_DIR / "student_interview_en.txt"
        report = diagnose(parse_protocol(path.read_text(encoding="utf-8")))
        md = generate_markdown(report, source=path.name)
        self.assertNotIn("&#x27;", md)
        self.assertIn("### 章节：Opening", md)
        self.assertIn("## 研究问题覆盖矩阵", md)
        self.assertIn("## 论文方法论参考片段", md)

        revised = generate_revised_protocol(report)
        self.assertIn("## Opening", revised)
        self.assertIn("## Core questions", revised)

    def test_highlight_html_and_json_and_csv_and_snippet(self):
        highlighted = highlight_html("Don't you think <script> is bad?", ["Don't you think"])
        self.assertIn("<mark class=\"hl\">Don&#x27;t you think</mark>", highlighted)
        self.assertNotIn("<script>", highlighted)

        path = EXAMPLES_DIR / "student_interview_zh.txt"
        report = diagnose(parse_protocol(path.read_text(encoding="utf-8")))
        data = json.loads(generate_json(report, source=path.name))
        self.assertEqual(data["metrics"]["question_count"], 9.0)
        self.assertIn("methodology_snippet", data)

        csv_text = generate_issues_csv(report)
        self.assertIn("问题序号,章节,定位", csv_text)

        snippet_zh = generate_methodology_snippet(report)
        self.assertIn("Interview Protocol Doctor", snippet_zh)

        en_report = diagnose(parse_protocol((EXAMPLES_DIR / "student_interview_en.txt").read_text(encoding="utf-8")))
        snippet_en = generate_methodology_snippet(en_report)
        self.assertIn("Prior to data collection", snippet_en)

    def test_cli_save_all_and_fail_under(self):
        with tempfile.TemporaryDirectory() as tmp:
            outdir = Path(tmp) / "out"
            cli_main([str(EXAMPLES_DIR / "student_interview_zh.txt"), "--outdir", str(outdir), "--quiet"])
            for name in ("diagnosis.md", "protocol_revised.txt", "issues.csv", "diagnosis.html", "diagnosis.json"):
                self.assertTrue((outdir / name).exists(), f"missing {name}")

            with self.assertRaises(SystemExit) as ctx:
                cli_main([
                    str(EXAMPLES_DIR / "student_interview_zh.txt"),
                    "--outdir", str(outdir),
                    "--fail-under", "95",
                    "--quiet",
                ])
            self.assertIn("低于阈值", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
