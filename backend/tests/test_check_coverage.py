"""CI 覆盖率门禁脚本的边界与失败路径测试（#15）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_coverage import DEFAULT_MINIMUM, main, read_line_coverage


def _report(tmp_path: Path, line_rate: str | None) -> Path:
    path = tmp_path / "coverage.xml"
    attr = f' line-rate="{line_rate}"' if line_rate is not None else ""
    path.write_text(
        f'<?xml version="1.0" ?><coverage{attr} lines-valid="100" lines-covered="50"></coverage>',
        encoding="utf-8",
    )
    return path


def test_default_minimum_is_40_percent():
    assert DEFAULT_MINIMUM == 40.0


@pytest.mark.parametrize(
    ("rate", "expected"),
    [("0.9523", 95.23), ("0.4000", 40.0), ("0", 0.0), ("1", 100.0)],
)
def test_reads_cobertura_line_rate_as_percentage(tmp_path, rate, expected):
    assert read_line_coverage(_report(tmp_path, rate)) == pytest.approx(expected, abs=1e-9)


def test_exact_threshold_is_allowed(tmp_path, capsys):
    assert main([str(_report(tmp_path, "0.4")), "--minimum", "40"]) == 0
    output = capsys.readouterr().out
    assert "40.00%" in output and "coverage gate passed" in output


def test_just_below_40_fails_and_prints_actual_rate(tmp_path, capsys):
    code = main([str(_report(tmp_path, "0.3999")), "--minimum", "40"])
    captured = capsys.readouterr()
    assert code == 1
    assert "39.99%" in captured.out
    assert "低于要求的 40.00%" in captured.err


def test_current_project_style_rate_passes(tmp_path, capsys):
    assert main([str(_report(tmp_path, "0.952"))]) == 0
    assert "95.20%" in capsys.readouterr().out


@pytest.mark.parametrize("rate", [None, "not-a-number", "1.1", "-0.1"])
def test_missing_or_invalid_report_returns_configuration_error(tmp_path, capsys, rate):
    assert main([str(_report(tmp_path, rate))]) == 2
    assert "无法读取覆盖率报告" in capsys.readouterr().err


def test_missing_file_and_invalid_threshold_return_error(tmp_path, capsys):
    assert main([str(tmp_path / "missing.xml")]) == 2
    assert main([str(_report(tmp_path, "0.9")), "--minimum", "101"]) == 2
    assert "0–100" in capsys.readouterr().err
