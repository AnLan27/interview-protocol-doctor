"""Interview Protocol Doctor — 访谈提纲诊断与修订工具。

在访谈开始之前，对访谈提纲逐条诊断常见提问缺陷，给出改写建议，
并输出带批注的修订版提纲与诊断报告。核心层仅用 Python 标准库。
"""

from .parser import Question, Protocol, parse_protocol
from .diagnoser import diagnose, Diagnosis, Issue

__all__ = [
    "Question",
    "Protocol",
    "parse_protocol",
    "diagnose",
    "Diagnosis",
    "Issue",
]
__version__ = "0.1.0"
