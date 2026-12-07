# [ZCODE-GUARD independent-review-parser-tests]
"""Tests for scripts/parse_independent_review.py (mechanical, fail closed)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts.parse_independent_review import (
    EXIT_FAIL,
    EXIT_PASS,
    EXIT_UNKNOWN,
    classify_review,
    parse_finding_counts,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
PARSER = REPO_ROOT / "scripts" / "parse_independent_review.py"


def _run(parser_args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(PARSER), *parser_args],
        capture_output=True,
        text=True,
        check=False,
    )


def _write_report(tmp_path: Path, content: str) -> Path:
    report = tmp_path / "review.md"
    report.write_text(content, encoding="utf-8")
    return report


def _complete_pass(*finding_lines: str) -> str:
    """A PASS report satisfying every completeness requirement."""
    lines = [
        "PASS",
        "## 门禁",
        "scripts/isolated_pytest.sh tests/test_parse_independent_review.py tests/test_subagent_guard.py — exit 0，全部解析器与守卫用例通过，无失败无跳过",
        "git diff --check — exit 0，工作树无空白错误输出",
        "scripts/subagent_guard.py protected 前后一致 — exit 0，红线路径快照未变，生产数据库与 .env 元数据核对一致",
        "scripts/subagent_guard.py scope 指纹与复审开始时一致 — exit 0，复审范围在复审期间未被改动，HEAD 与暂存区也保持不变",
        "## 发现",
        *finding_lines,
        "## 未覆盖",
        "未运行全量测试套件；前端 vitest 与调度器集成路径没有覆盖；生产数据库只做了 size/mtime 元数据核对，未读取业务内容；两份子代理定义在对抗性派发下的实际行为没有实测，仅静态阅读；历史任务运行档案没有逐份复核。",
    ]
    return "\n".join(lines) + "\n"


# ── unit level: finding shapes ───────────────────────────────────────────────


def test_list_bullet_findings_are_counted() -> None:
    text = "PASS\n- [P1] first\n* [P2] second\n  - [P3] indented third\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 1, "P3": 1}


def test_loose_finding_forms_are_counted() -> None:
    # [ZCODE-GUARD loose-finding-line] paraphrased finding shapes must not
    # slip past a PASS verdict.
    text = "PASS\n### P2-1 cache invalidation\n**P1** unsafe write\n- P3：建议\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 1, "P3": 1}


def test_ordered_list_bracket_finding_is_counted() -> None:
    text = "FAIL\n1. [P1] unsafe write\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 0, "P3": 0}


def test_bold_bracket_finding_is_counted() -> None:
    text = "FAIL\n  - **[P1]** unsafe write\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 0, "P3": 0}


def test_lowercase_bracket_finding_is_counted() -> None:
    text = "FAIL\n- [p1] unsafe write\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 0, "P3": 0}


def test_two_bracket_tags_on_one_line_both_count() -> None:
    text = "FAIL\n- [P3] naming；[P2] stale cache\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 0, "P2": 1, "P3": 1}


def test_loose_finding_with_ordinal_prefix_is_counted() -> None:
    text = "FAIL\n1. P2 stale cache\n2) P1 unsafe write\n3、P3 建议项\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 1, "P3": 1}


def test_inline_bracket_tag_counts_fail_closed() -> None:
    # Every bracketed [Pn] tag in a line counts, even inside prose — a
    # reviewer mentioning "[P1]" casually cannot hide a blocking finding.
    text = "PASS\nWe discussed the [P1] policy and found nothing actionable.\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 1, "P2": 0, "P3": 0}


def test_chinese_prose_mention_is_not_counted() -> None:
    # Chinese characters are word characters, so only line starts can match.
    text = "PASS\n优先级 P1 的任务不在此列\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 0, "P2": 0, "P3": 0}


def test_p10_is_not_counted() -> None:
    text = "PASS\nP10 问题不是发现\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 0, "P2": 0, "P3": 0}


# ── unit level: PASS completeness ────────────────────────────────────────────


def test_bare_pass_is_incomplete() -> None:
    # 2026-12-07 finding: a bare "PASS" with no evidence must not proceed.
    status, _, reason = classify_review("PASS\n")
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


def test_pass_with_empty_line_is_incomplete() -> None:
    status, _, reason = classify_review("PASS\n\n")
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


def test_three_section_shell_with_only_headings_is_incomplete() -> None:
    text = "PASS\n## 门禁\n## 发现\n## 未覆盖\n"
    status, _, reason = classify_review(text)
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


def test_bare_pass_is_not_a_pass_verdict() -> None:
    assert classify_review("PASS\n")[0] != "PASS"


def test_complete_pass_without_findings_is_pass() -> None:
    status, counts, reason = classify_review(_complete_pass())
    assert (status, counts, reason) == (
        "PASS",
        {"P0": 0, "P1": 0, "P2": 0, "P3": 0},
        "",
    )


def test_complete_pass_with_only_p3_is_pass() -> None:
    status, counts, _ = classify_review(_complete_pass("- P3：建议改个小命名"))
    assert status == "PASS"
    assert counts["P3"] == 1


def test_missing_gate_section_fails_completeness() -> None:
    text = _complete_pass().replace("## 门禁\n", "")
    status, _, reason = classify_review(text)
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


def test_missing_uncovered_section_fails_completeness() -> None:
    text = _complete_pass().replace("## 未覆盖", "## 其他")
    status, _, reason = classify_review(text)
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


def test_english_aliases_satisfy_sections() -> None:
    # English aliases are accepted for the gate and uncovered sections; the
    # findings section has no English alias (发现 only).
    text = (
        "PASS\n"
        "## Gates\n"
        "scripts/isolated_pytest.sh tests/ — exit 0, the whole suite passed locally with no failures\n"
        "git diff --check — exit 0, clean output across the entire working tree\n"
        "protected snapshot matched before and after — exit 0, production metadata unchanged\n"
        "## 发现\n"
        "no blocking findings; the adversarial probes listed above all came back clean\n"
        "## Uncovered\n"
        "the frontend vitest suite and scheduler integration were not exercised in this pass,\n"
        "and the historical task-run archives were only spot-checked rather than reviewed in full\n"
    )
    status, _, reason = classify_review(text)
    assert (status, reason) == ("PASS", "")


def test_short_report_below_line_floor_is_incomplete() -> None:
    text = "PASS\n## 门禁\nexit 0\n## 发现\nnone\n## 未覆盖\nnone\n"
    status, _, reason = classify_review(text)
    assert (status, reason) == ("UNKNOWN", "incomplete_report")


# ── unit level: verdict handling ─────────────────────────────────────────────


def test_finding_must_start_the_line_after_optional_bullet() -> None:
    # Bare-shape findings must start the line; mid-line prose without a
    # bracketed tag does not count.
    text = "PASS\nWe discussed the P1 policy and found nothing actionable.\n"
    assert parse_finding_counts(text) == {"P0": 0, "P1": 0, "P2": 0, "P3": 0}


def test_classify_pass_with_p2_is_fail() -> None:
    text = _complete_pass("- [P2] Stale state handling — api/services/x.py:44")
    status, counts, _ = classify_review(text)
    assert status == "FAIL"
    assert counts["P2"] == 1


def test_classify_fail_verdict_with_findings() -> None:
    text = "FAIL\n- [P0] data loss\n- [P1] unsafe write\n- [P3] style nit\n"
    status, counts, _ = classify_review(text)
    assert status == "FAIL"
    assert (counts["P0"], counts["P1"], counts["P3"]) == (1, 1, 1)


def test_classify_fail_verdict_without_blocking_findings_still_fails() -> None:
    status, _, _ = classify_review("FAIL\nReviewed, rejecting without line findings.\n")
    assert status == "FAIL"


def test_classify_unknown_verdict_is_unknown() -> None:
    status, _, reason = classify_review("UNKNOWN\nCould not run the tests.\n")
    assert (status, reason) == ("UNKNOWN", "verdict_unknown")


def test_bold_pass_marker_is_not_a_verdict() -> None:
    status, _, reason = classify_review("**PASS**\nAll good.\n")
    assert (status, reason) == ("UNKNOWN", "unrecognized_verdict")


def test_empty_and_whitespace_only_reports_are_unknown() -> None:
    assert classify_review("")[0] == "UNKNOWN"
    assert classify_review("\n\n   \n\t\n")[2] == "empty_report"


# ── CLI level ────────────────────────────────────────────────────────────────


def test_cli_exit_codes(tmp_path: Path) -> None:
    cases = (
        ("clean.txt", _complete_pass(), EXIT_PASS, "PASS"),
        (
            "finding.txt",
            "FAIL\n- [P1] unsafe write\n- [P2] stale cache\n- [P3] nit\n",
            EXIT_FAIL,
            "FAIL P0=0 P1=1 P2=1 P3=1",
        ),
        ("unknown.txt", "UNKNOWN\nCould not finish.\n", EXIT_UNKNOWN, "UNKNOWN reason=verdict_unknown"),
    )
    for name, content, expected_code, expected_line in cases:
        report = tmp_path / name
        report.write_text(content, encoding="utf-8")
        result = _run([str(report)])
        assert result.returncode == expected_code, (name, result.stdout, result.stderr)
        assert result.stdout.splitlines() == [expected_line], (name, result.stdout)


def test_cli_bare_pass_is_incomplete_not_pass(tmp_path: Path) -> None:
    report = _write_report(tmp_path, "PASS\n")
    result = _run([str(report)])
    assert result.returncode == EXIT_UNKNOWN
    assert result.stdout.strip() == "UNKNOWN reason=incomplete_report"


def test_cli_pass_with_p2_finding_fails_closed(tmp_path: Path) -> None:
    report = _write_report(
        tmp_path, _complete_pass("- [P2] Stale state — ui.tsx:44")
    )
    result = _run([str(report)])
    assert result.returncode == EXIT_FAIL
    assert result.stdout.strip() == "FAIL P0=0 P1=0 P2=1 P3=0"


def test_cli_pass_with_loose_p2_finding_fails_closed(tmp_path: Path) -> None:
    # `### P2-1 ...` must count as a P2 finding even though the reviewer
    # wrote PASS on the verdict line.
    report = _write_report(
        tmp_path, "PASS\n### P2-1 cache invalidation — api/services/x.py:12\n"
    )
    result = _run([str(report)])
    assert result.returncode == EXIT_FAIL
    assert result.stdout.strip() == "FAIL P0=0 P1=0 P2=1 P3=0"


def test_cli_bold_pass_is_unknown(tmp_path: Path) -> None:
    report = _write_report(tmp_path, "**PASS**\nLooks good to me.\n")
    result = _run([str(report)])
    assert result.returncode == EXIT_UNKNOWN
    assert result.stdout.strip() == "UNKNOWN reason=unrecognized_verdict"


def test_cli_empty_file_is_unknown(tmp_path: Path) -> None:
    report = _write_report(tmp_path, "\n   \n")
    result = _run([str(report)])
    assert result.returncode == EXIT_UNKNOWN
    assert result.stdout.strip() == "UNKNOWN reason=empty_report"


def test_cli_missing_file_is_unknown(tmp_path: Path) -> None:
    result = _run([str(tmp_path / "does-not-exist.md")])
    assert result.returncode == EXIT_UNKNOWN
    assert result.stdout.strip() == "UNKNOWN reason=unreadable_report"


def test_cli_dash_dash_p1(tmp_path: Path) -> None:
    report = _write_report(tmp_path, "- [P1] verdict line disguised as finding\n")
    result = _run([str(report)])
    # "- [P1] ..." is not one of PASS/FAIL/UNKNOWN -> UNKNOWN verdict,
    # and the same line also counts as a finding (which alone would FAIL).
    assert result.returncode == EXIT_UNKNOWN
    assert result.stdout.strip() == "UNKNOWN reason=unrecognized_verdict"


def test_cli_help_works() -> None:
    result = subprocess.run(
        [sys.executable, str(PARSER), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "review_file" in result.stdout
