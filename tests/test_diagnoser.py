"""核心模块单元测试（标准库 unittest）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.diagnoser import diagnose  # noqa: E402
from src.parser import parse_protocol  # noqa: E402
from src.rules import detect_language  # noqa: E402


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

    def test_section_headings(self):
        text = "# 提纲\n## 开场\n1. 第一个问题？\n## 结尾\n2. 第二个问题？\n"
        protocol = parse_protocol(text)
        self.assertEqual(protocol.questions[0].section, "开场")
        self.assertEqual(protocol.questions[1].section, "结尾")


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

    def test_rq_alignment(self):
        protocol = parse_protocol(
            "RQ1 学生如何理解形成性评价\n\n1. 你怎么理解形成性评价？\n2. 你平时怎么学英语？\n"
        )
        report = diagnose(protocol)
        self.assertIn(1, report.diagnoses[0].aligned_rqs)
        self.assertNotIn(1, report.diagnoses[1].aligned_rqs)

    def test_english_wh_question_not_closed(self):
        protocol = parse_protocol("1. When did you start learning English?\n")
        report = diagnose(protocol)
        self.assertNotIn("closed", [issue.code for issue in report.diagnoses[0].issues])

    def test_health_score_range(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "student_interview_zh.txt"
        report = diagnose(parse_protocol(path.read_text(encoding="utf-8")))
        self.assertTrue(0 <= report.health_score <= 100)
        self.assertGreater(report.total_issues, 0)


if __name__ == "__main__":
    unittest.main()
