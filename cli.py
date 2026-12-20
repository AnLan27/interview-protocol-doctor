"""命令行入口：诊断访谈提纲并导出报告。

用法：

    python cli.py examples/student_interview_zh.txt --outdir output
    python cli.py --text "1. 你是不是觉得英语很重要？"
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.diagnoser import diagnose
from src.parser import parse_protocol
from src.report import save_all, verdict


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="诊断访谈提纲中的提问缺陷，导出修订建议与报告。"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("file", nargs="?", help="访谈提纲文本文件")
    source.add_argument("--text", help="直接传入提纲文本")
    parser.add_argument("--outdir", default="output", help="报告输出目录（默认 output）")
    parser.add_argument("--quiet", action="store_true", help="只输出文件路径")
    return parser


def main() -> None:
    args = build_parser().parse_args()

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
        raise SystemExit("未解析到任何问题，请检查格式（如 1. 你的问题）.")

    report = diagnose(protocol)
    outputs = save_all(report, args.outdir, source_name)

    if not args.quiet:
        print(verdict(report))
        print()
        print("逐条诊断：")
        for diagnosis in report.diagnoses:
            codes = "、".join(issue.label for issue in diagnosis.issues) or "无明显缺陷"
            print(f"  Q{diagnosis.question.index} [{diagnosis.risk_label}] {codes}")
        print()

    print("已生成：")
    for key, value in outputs.items():
        print(f"  {key:10s} {value}")


if __name__ == "__main__":
    main()
