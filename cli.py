"""命令行入口：诊断访谈提纲并导出多格式报告（纯标准库，零外部依赖）。

用法：

    python cli.py examples/student_interview_zh.txt --outdir output
    python cli.py examples/student_interview_zh.txt --domain education,general
    python cli.py --text "1. 你是不是觉得英语很重要？"
    python cli.py --list-domains
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

from src.diagnoser import diagnose
from src.parser import parse_protocol
from src.report import save_all, verdict
from src.rules import DOMAIN_PACKS, RuleConfig, load_rule_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="诊断质性研究访谈提纲中的提问缺陷，导出修订建议与多格式报告。"
    )
    source = parser.add_mutually_exclusive_group(required=False)
    source.add_argument("file", nargs="?", help="访谈提纲文本文件（.txt / .md）")
    source.add_argument("--text", help="直接传入提纲文本")
    parser.add_argument("--outdir", default="output", help="报告输出目录（默认 output）")
    parser.add_argument(
        "--domain",
        default=None,
        help="启用的学科术语包，逗号分隔（如 education,general 或 all；默认 education）",
    )
    parser.add_argument(
        "--custom-rules",
        default=None,
        help="自定义规则 JSON 配置文件路径（支持 domains / extra_jargon / extra_sensitive / disabled_rules）",
    )
    parser.add_argument(
        "--fail-under",
        type=float,
        default=None,
        help="若健康分低于该阈值则返回非零退出码（可用于自动化检查）",
    )
    parser.add_argument(
        "--list-domains",
        action="store_true",
        help="列出所有内置学科术语包并退出",
    )
    parser.add_argument("--quiet", action="store_true", help="只输出生成的文件路径")
    return parser


def _parse_domains(raw: str) -> List[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def main(argv: List[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_domains:
        print("内置学科术语包（通过 --domain 指定，多个用逗号分隔，或使用 all）：")
        for key, pack in DOMAIN_PACKS.items():
            print(f"  {key:22s} {pack.label}")
        return

    if not args.file and not args.text:
        parser.error("请提供访谈提纲文件路径，或使用 --text 传入提纲文本。")

    if args.custom_rules:
        rule_path = Path(args.custom_rules)
        if not rule_path.exists():
            raise SystemExit(f"自定义规则文件不存在：{rule_path}")
        config = load_rule_config(rule_path)
    else:
        config = RuleConfig()

    if args.domain is not None:
        config.domains = _parse_domains(args.domain)

    if args.text:
        text = args.text.replace("\\n", "\n")
        source_name = "pasted-protocol"
    else:
        path = Path(args.file)
        if not path.exists():
            raise SystemExit(f"文件不存在：{path}")
        text = path.read_text(encoding="utf-8-sig")
        source_name = path.name

    protocol = parse_protocol(text)
    if not protocol.questions:
        raise SystemExit("未解析到任何问题，请检查格式（如 1. 你的问题）。")

    report = diagnose(protocol, config=config)
    outputs = save_all(report, args.outdir, source_name)

    if not args.quiet:
        print(verdict(report))
        if report.warnings:
            print()
            print("宏观结构预警：")
            for warn in report.warnings:
                print(f"  [{warn.severity_label}] {warn.label}：{warn.detail}")
        print()
        print("逐条诊断：")
        for diagnosis in report.diagnoses:
            codes = "、".join(issue.label for issue in diagnosis.issues) or "无明显缺陷"
            print(f"  Q{diagnosis.question.index} [{diagnosis.risk_label}] {codes}")
        print()

    print("已生成：")
    for key, value in outputs.items():
        print(f"  {key:10s} {value}")

    if args.fail_under is not None and report.health_score < args.fail_under:
        raise SystemExit(
            f"健康分 {report.health_score:.1f} 低于阈值 {args.fail_under:.1f}。"
        )


if __name__ == "__main__":
    main()
