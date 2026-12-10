"""文本统计小工具（接口层与 AI 层共用）。"""

from __future__ import annotations

import re


def count_mentions(text: str, names: list[str]) -> int:
    """按「最长优先、非重叠」统计人名与别名出现次数，避免主名被别名重复计数。"""

    ordered = sorted({name for name in names if name}, key=len, reverse=True)
    if not text or not ordered:
        return 0
    pattern = re.compile("|".join(re.escape(name) for name in ordered))
    return sum(1 for _ in pattern.finditer(text))
