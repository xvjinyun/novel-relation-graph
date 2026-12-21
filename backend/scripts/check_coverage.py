"""Fail with exit code 1 when Cobertura line coverage is below the CI gate.

Usage (from backend/, after pytest --cov=app --cov-report=xml):

    python scripts/check_coverage.py coverage.xml --minimum 40

Uses only the Python standard library so it works in every CI/local environment.
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_MINIMUM = 40.0


def read_line_coverage(xml_path: Path) -> float:
    """Return root ``line-rate`` from a Cobertura XML report as a percentage."""

    root = ET.parse(xml_path).getroot()
    raw_rate = root.get("line-rate")
    if raw_rate is None:
        raise ValueError("coverage XML 缺少根节点 line-rate 属性")
    rate = float(raw_rate)
    if not 0.0 <= rate <= 1.0:
        raise ValueError(f"coverage line-rate 越界: {raw_rate}")
    return rate * 100.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cobertura 行覆盖率门禁")
    parser.add_argument("xml_path", type=Path, nargs="?", default=Path("coverage.xml"))
    parser.add_argument(
        "--minimum",
        type=float,
        default=DEFAULT_MINIMUM,
        help="最低行覆盖率百分比（默认 40）",
    )
    args = parser.parse_args(argv)
    if not 0.0 <= args.minimum <= 100.0:
        print("最低覆盖率阈值必须在 0–100 之间", file=sys.stderr)
        return 2
    try:
        coverage = read_line_coverage(args.xml_path)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"无法读取覆盖率报告 {args.xml_path}: {exc}", file=sys.stderr)
        return 2

    print(f"line coverage: {coverage:.2f}% (required >= {args.minimum:.2f}%)")
    if coverage < args.minimum:
        print(
            f"::error::覆盖率 {coverage:.2f}% 低于要求的 {args.minimum:.2f}%",
            file=sys.stderr,
        )
        return 1
    print("coverage gate passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
