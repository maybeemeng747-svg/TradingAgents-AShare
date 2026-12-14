# [AUTO-009] explicit_human_gate
"""Hardening regressions from the 2026-12-09 independent review (round 4).

Covers:

  * A1 (P1): field lines are TOP-LEVEL bullet lines only — fenced code
    blocks, indented list items and quote lines are prose and can never
    masquerade as explicit fields; parsing, release's status flip, migrate's
    insertion and write-status all share one rule.
  * A2 (P2): duplicate IDs are reported for every closure member, including
    roots and human-held leaves (no more hiding a gated twin behind a
    done+false twin with the same ID).
  * A3 (P2): migrate refuses to write a field for a non-done card whose
    status prose declares a human gate, and names done cards that carry
    such history (field still written false per ADR-008 contract 4).
  * A4: TASKS.md writes are atomic; no temp residue.
  * A5 (P1's other half): the write-status subcommand is the single
    implementation of the status-write + human_gate sync protocol.
  * The review's surviving mutants: case-insensitive false, non-IGNORECASE
    duplicate counters, duplicate-ID candidates, conflict cards as closure
    leaves, dry-run section contents.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import task_dependency_resolver as R  # noqa: E402

RESOLVER = SCRIPTS_DIR / "task_dependency_resolver.py"


# ────────────────────────────────────────────────────────────────────
# Fixture helpers (self-contained; do not import other test modules)
# ────────────────────────────────────────────────────────────────────

def raw_card(task_id, body, title="任务", prio="1") -> str:
    """Card header + a hand-written body (the body owns every field line)."""
    return f"### {task_id}: {title} (P{prio})\n- **优先级**：P{prio}\n" + body


def card(task_id, title="任务", prio="1", status="ready", gate="unset",
         deps=(), release=False) -> str:
    """Field-driven card (no free-form body)."""
    lines = [f"### {task_id}: {title} (P{prio})"]
    lines.append(f"- **优先级**：P{prio}")
    lines.append(f"- **状态**：{status}")
    if deps:
        lines.append("- **depends_on**：" + ", ".join(deps))
    if release:
        lines.append("- **auto_release**：true")
    if gate != "unset":
        lines.append("- **human_gate**：" + ("true" if gate is True else "false"))
    return "\n".join(lines)


def pool(*cards) -> str:
    return "# 任务池\n\n" + "\n\n".join(cards) + "\n"


def _write(tmp_path: Path, text: str) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    f = docs / "TASKS.md"
    f.write_text(text, encoding="utf-8")
    return f


def _resolver(tmp_path: Path, *args: str):
    import subprocess
    return subprocess.run(
        [sys.executable, str(RESOLVER), *args, "--tasks-file",
         str(tmp_path / "docs" / "TASKS.md")],
        capture_output=True, text=True, check=False,
    )


def _parsed(tmp_path: Path):
    f = tmp_path / "docs" / "TASKS.md"
    return R.parse_tasks(f.read_text(encoding="utf-8"))


def _by_id(tmp_path: Path):
    return {t.task_id: t for t in _parsed(tmp_path)}


# r9 B：每个门禁字样配一句**只命中它自己**的说明（与模块词表一一对应；
# 词表本身遍历 R._GATE_MARKERS，不在这里另抄）。
GATE_MARKER_PROSE = {
    "人工": "等待人工处理",
    "human": "waiting for human sign-off",
    "等孟": "等孟回来再执行",
    "孟确认": "孟确认后动工",
    "待确认": "事项待确认",
    "拍板": "方案待主管拍板",
    "strategic": "strategic hold",
    "门禁": "门禁未解除",
    "暂停": "实施暂停，等待指示",
    "搁置": "已搁置，等预算",
    "复核": "复核通过前不动",
    "用户确认": "等用户确认范围",
}


# ────────────────────────────────────────────────────────────────────
# A1 — field lines are top-level bullet lines only
# ────────────────────────────────────────────────────────────────────

class TestCardHeaderFieldLines:
    def test_backtick_fence_example_not_a_field(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "```\n"
            "- **human_gate**：false\n"
            "```\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        # The card has NO real field line — the fenced example is prose.
        # r12 A2：示例行是字段样子的行 → 记 stray_field_line，卡不可领取
        #（不再是无诊断的可解析卡）。
        assert t.human_gate is None
        assert t.issues == ("stray_field_line",)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "METADATA_INVALID T [stray_field_line]" in result.stderr
        assert result.stdout.strip() == ""

    def test_backtick_fence_done_example_not_done_dep(self, tmp_path):
        body = (
            "- **状态**：done -- commit abc\n"
            "```\n"
            "- **human_gate**：false\n"
            "```\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        assert "T" not in R.collect_done_ids(_parsed(tmp_path))

    def test_tilde_fence_example_not_a_field(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "~~~\n"
            "- **human_gate**：false\n"
            "~~~\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        # 示例不是字段（r12 A2 起还带 stray 诊断，卡不可领取）。
        assert t.human_gate is None
        assert t.issues == ("stray_field_line",)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "stray_field_line" in result.stderr

    def test_fenced_status_example_does_not_set_kind(self, tmp_path):
        body = (
            "- **状态**：proposed — 草稿\n"
            "```\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "```\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "proposed"

    def test_fenced_depends_example_is_not_a_dep(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "```\n"
            "- **depends_on**：GHOST\n"
            "```\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        assert t.depends_on == []

    def test_fenced_auto_release_example_is_not_true(self, tmp_path):
        body = (
            "- **状态**：blocked-auto — 等待 D\n"
            "- **human_gate**：false\n"
            "- **depends_on**：D\n"
            "```\n"
            "- **auto_release**：true\n"
            "```\n"
        )
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            raw_card("T", body),
        ))
        t = _by_id(tmp_path)["T"]
        assert t.auto_release is False

    def test_quote_line_is_not_a_field(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "> - **human_gate**：false\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is None

    def test_indented_line_is_not_a_field(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "  - **human_gate**：false\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is None

    def test_real_field_plus_fenced_example_is_not_a_duplicate(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "```\n"
            "- **human_gate**：false\n"
            "- **状态**：done -- commit x\n"
            "```\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        # 意图不变：示例不冒充字段——真字段仍是 ready + false，且没有
        # 任何 *_duplicate 诊断。r12 A2：示例行本身是字段样子的行，记
        # stray_field_line（卡因此不可领取）。
        assert t.human_gate is False
        assert t.status_kind == "ready"
        assert t.issues == ("stray_field_line",)
        assert not any(i.endswith("_duplicate") for i in t.issues)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "stray_field_line" in result.stderr
        assert result.stdout.strip() == ""

    def test_leading_fence_block_is_a_failure_direction(self, tmp_path):
        """r9 A 失败方向（有意钉住）：第 0 列围栏出现在字段之前 → 开头
        列表提前结束，其后的字段行**不被识别**（状态未知、字段缺失、不可
        领取）；write-status 报找不到状态行、退出码 1、文件不变。旧规则
        下“围栏闭合后的真字段照常识别”从此不成立——确需显式字段，必须把
        字段放在卡片开头那一段列表里。"""
        body = (
            "```\n"
            "- **human_gate**：false\n"
            "```\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
        )
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "unknown"
        assert t.human_gate is None
        # r12 A2：围栏之后的真字段行不再是静默丢失——记 stray 诊断。
        assert t.issues == ("stray_field_line",)
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:stray_field_line"
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit abc"])
        assert rc == 1
        assert f.read_text(encoding="utf-8") == text

    def test_write_status_refuses_card_with_only_fenced_example(self, tmp_path):
        """复审员探针：卡体只有代码块示例（无真字段行）→ 写 done 被拒。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "```\n"
            "- **human_gate**：false\n"
            "```\n"
        )))
        f = _write(tmp_path, text)
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit abc"])
        assert rc == 1
        assert f.read_text(encoding="utf-8") == text

    def test_flip_and_migrate_use_the_same_top_level_rule(self, tmp_path):
        """r12 A2 更新：真字段在前、第 0 列围栏示例（含假状态行/假字段行）
        在后——示例行不再被静默忽略：解析层真字段照常生效（示例不是字
        段、无 *_duplicate 诊断），但卡片带 stray_field_line → release 拒
        绝该候选、migrate 按未决处理不写入，两条写入路径与解析共用同一
        份开头列表规则（一致的拒绝方向）。“翻转真状态行/插在真状态行之
        后”的正向意图由 test_space_before_colon_release_flips_child、
        test_space_before_colon_migrate_inserts_after_status_line 与
        TestStrayDirectionBehaviors 的 done+附属文字用例继续钉住。"""
        child_body = (
            "- **状态**：blocked-auto — 等待 BASE\n"
            "- **human_gate**：false\n"
            "- **depends_on**：BASE\n"
            "- **auto_release**：true\n"
            "```\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "```\n"
        )
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            raw_card("CHILD", child_body),
        )
        f = _write(tmp_path, text)
        t = {x.task_id: x for x in _parsed(tmp_path)}["CHILD"]
        assert t.status_kind == "blocked_auto"
        assert t.human_gate is False
        assert t.depends_on == ["BASE"]
        assert t.auto_release is True
        assert t.issues == ("stray_field_line",)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert "METADATA_INVALID CHILD [stray_field_line]" in result.stderr
        assert "REFUSE release: nothing written" in result.stderr
        # 文件逐字节不变（真状态行没有被翻转，示例原样保留）
        assert f.read_text(encoding="utf-8") == text

        # migrate --apply：示例在卡片段落里 → 卡未决，不写入
        text2 = pool(raw_card("M", (
            "- **状态**：done — 历史\n"
            "```\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "```\n"
        )))
        f2 = _write(tmp_path, text2)
        result2 = _resolver(tmp_path, "migrate", "--apply")
        assert result2.returncode == 0, result2.stderr
        assert f2.read_text(encoding="utf-8") == text2
        row = next(
            ln for ln in result2.stdout.splitlines()
            if ln.startswith("| M ")
        )
        assert "unresolved_metadata_invalid" in row

    # ── r9 A：直接测新函数 ──

    def test_card_header_lines_leading_list_exact(self):
        text = (
            "### T: x (P1)\n"
            "- **状态**：ready\n"
            "\n"
            "- **human_gate**：false\n"
            "    - 缩进的嵌套项（不是字段）\n"
            "\n"
            "- **depends_on**：D\n"
            "```\n"
            "- **auto_release**：true\n"
            "- **状态**：done -- commit x\n"
        )
        got = R._card_header_lines(text, has_title=True)
        assert [i for i, _ in got] == [1, 3, 6]
        assert [l for _, l in got] == [
            "- **状态**：ready",
            "- **human_gate**：false",
            "- **depends_on**：D",
        ]

    def test_card_header_lines_col0_fence_terminates(self):
        text = (
            "### T: x\n"
            "```\n"
            "- **human_gate**：false\n"
            "```\n"
            "- **状态**：ready\n"
        )
        assert R._card_header_lines(text) == []

    def test_card_header_lines_paragraph_first_terminates(self):
        text = "说明段落\n- **状态**：ready\n"
        assert R._card_header_lines(text) == []

    def test_card_header_lines_title_forms_skipped(self):
        """r10：标题跳过只作用于调用方显式声明的卡片标题行
        （has_title=True）；正文第一行是更深的标题属于终止内容，默认调用
        得到空列表。"""
        # 带标题的整段文本：has_title=True 时跳过第 0 行，得到第 1 行
        text = "### T: x (P1)\n- **状态**：ready\n"
        got = R._card_header_lines(text, has_title=True)
        assert [i for i, _ in got] == [1]
        assert [l for _, l in got] == ["- **状态**：ready"]
        # 同一文本以默认参数（无标题声明）调用：第 0 行的标题是“第 0 列
        # 的其它内容”→ 终止，得到空列表
        assert R._card_header_lines(text) == []
        # 正文第一行是更深的标题（#### T: 备注）：默认调用 → 终止 → 空列表
        assert R._card_header_lines("#### T: 备注\n- **状态**：ready\n") == []

    def test_deep_header_body_consistent_between_parse_and_write(self, tmp_path):
        """r10 一致性用例：卡片正文第一行是更深的标题（#### 备注），其后
        是状态行与字段行 → 解析为状态未知、字段缺失、不可领取、claim 输
        出 NONE|||；write-status 退出码 1（找不到状态行）、文件逐字节不
        变——解析与写入两条路径行为一致。"""
        # 注意：#### 必须是正文的第一行（标题行之后、优先级行之前）——
        # 放在优先级之后就成了“列表之后的内容”，两种实现下行为相同，
        # 用例失去区分度。
        text = pool(
            "### T: 任务 (P1)\n"
            "#### 备注\n"
            "- **状态**：in_progress — claimed X\n"
            "- **human_gate**：false\n"
        )
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "unknown"
        assert t.human_gate is None
        # r12 A2：更深的标题之后的状态/字段行记 stray 诊断。
        assert t.issues == ("stray_field_line",)
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:stray_field_line"
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0
        assert claim.stdout.strip() == "NONE|||"
        ws = _resolver(tmp_path, "write-status", "--task-id", "T",
                       "--status", "done -- commit abc")
        assert ws.returncode == 1
        assert "status line for T not found" in ws.stderr
        assert f.read_text(encoding="utf-8") == text

    def test_card_header_lines_indented_is_never_terminator_or_field(self):
        text = (
            "    - 缩进列表项\n"
            "- **状态**：ready\n"
        )
        got = R._card_header_lines(text)
        assert [i for i, _ in got] == [1]

    # ── r9 A：复审员点名的六种围栏绕过 + HTML 块 + 引用块 ──

    @pytest.mark.parametrize(
        "construct,stray",
        [
            pytest.param(
                "````\n```\n- **human_gate**：false\n```\n````\n", True,
                id="four-backtick-wrapping-three",
            ),
            pytest.param(
                "```\n~~~\n- **human_gate**：false\n```\n", True,
                id="backtick-closed-by-tilde",
            ),
            pytest.param(
                "```python\n- **human_gate**：false\n``` markdown\n", True,
                id="info-string-close",
            ),
            pytest.param(
                "~~~\n```\n- **human_gate**：false\n```\n~~~\n", True,
                id="tilde-wrapping-backtick",
            ),
            pytest.param(
                "~~~~\n~~~\n- **human_gate**：false\n~~~\n~~~~\n", True,
                id="longer-tilde-wrapping-shorter",
            ),
            pytest.param(
                "<!--\n- **human_gate**：false\n-->\n", True,
                id="html-comment",
            ),
            pytest.param(
                "<div>\n- **human_gate**：false\n</div>\n", True,
                id="html-div",
            ),
            pytest.param(
                "> - **human_gate**：false\n", False,
                id="quote-block",
            ),
        ],
    )
    def test_bypass_construct_example_is_not_a_field(
        self, tmp_path, construct, stray,
    ):
        """r9 A：六种围栏绕过 + HTML 块 + 引用块——示例行在开头列表之外，
        不冒充字段。r12 A2：围栏/HTML 里的示例行是字段样子的行 → 记
        stray_field_line、卡不可领取；引用行不是字段样子的行，预期不变
        （无诊断、缺字段、不可领取）。write-status 写 done 一律被拒。"""
        body = "- **状态**：ready\n" + construct
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.human_gate is None
        assert t.issues == (("stray_field_line",) if stray else ())
        claim = _resolver(tmp_path, "claim")
        if stray:
            assert claim.returncode == 1
            assert "stray_field_line" in claim.stderr
            assert claim.stdout.strip() == ""
        else:
            assert claim.returncode == 0
            assert claim.stdout.strip() == "NONE|||"
            assert "T: skip (human_gate_missing)" in claim.stderr
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit abc"])
        assert rc == 1
        assert f.read_text(encoding="utf-8") == text

    @pytest.mark.parametrize(
        "construct,stray",
        [
            pytest.param(
                "````\n```\n- **状态**：done -- commit abc\n```\n````\n", True,
                id="four-backtick-wrapping-three",
            ),
            pytest.param(
                "```\n~~~\n- **状态**：done -- commit abc\n```\n", True,
                id="backtick-closed-by-tilde",
            ),
            pytest.param(
                "```python\n- **状态**：done -- commit abc\n``` markdown\n", True,
                id="info-string-close",
            ),
            pytest.param(
                "~~~\n```\n- **状态**：done -- commit abc\n```\n~~~\n", True,
                id="tilde-wrapping-backtick",
            ),
            pytest.param(
                "~~~~\n~~~\n- **状态**：done -- commit abc\n~~~\n~~~~\n", True,
                id="longer-tilde-wrapping-shorter",
            ),
            pytest.param(
                "<!--\n- **状态**：done -- commit abc\n-->\n", True,
                id="html-comment",
            ),
            pytest.param(
                "<div>\n- **状态**：done -- commit abc\n</div>\n", True,
                id="html-div",
            ),
            pytest.param(
                "> - **状态**：done -- commit abc\n", False,
                id="quote-block",
            ),
        ],
    )
    def test_bypass_construct_done_example_never_satisfies_dep(
        self, tmp_path, construct, stray,
    ):
        """r9 A：示例写成 done 放进依赖后，下游卡不被领取。r12 A2：围栏/
        HTML 里的示例行带 stray 诊断 → T 是 gating 候选时 claim 直接退出
        码 1（不再只是 NONE）；引用行示例预期不变。"""
        body = "- **状态**：ready\n" + construct
        _write(tmp_path, pool(
            raw_card("T", body),
            card("DOWN", status="ready", gate=False, deps=["T"]),
        ))
        assert "T" not in R.collect_done_ids(_parsed(tmp_path))
        claim = _resolver(tmp_path, "claim")
        if stray:
            assert claim.returncode == 1
            assert "METADATA_INVALID T [stray_field_line]" in claim.stderr
            assert claim.stdout.strip() == ""
        else:
            assert claim.returncode == 0
            assert claim.stdout.strip() == "NONE|||"
            assert "DOWN: skip (deps_not_satisfied:T)" in claim.stderr

    # ── r9 A：正向——松散列表与缩进嵌套不打断开头列表 ──

    def test_loose_list_with_blank_and_indented_lines_still_fields(
        self, tmp_path,
    ):
        body = (
            "- **状态**：ready\n"
            "\n"
            "- **human_gate**：false\n"
            "\n"
            "    - 缩进的嵌套项（不是字段）\n"
            "\n"
            "- **depends_on**：D\n"
            "- **auto_release**：true\n"
        )
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            raw_card("T", body),
        ))
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.human_gate is False
        assert t.depends_on == ["D"]
        assert t.auto_release is True
        assert t.issues == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("T|")

    # ── r9 A：失败方向（有意钉住）——非列表内容在字段之前 ──

    @pytest.mark.parametrize(
        "blocker",
        [
            pytest.param("```\n", id="fence"),
            pytest.param("<!--\n", id="html-comment"),
            pytest.param("> 引用行\n", id="quote"),
            pytest.param("普通段落文字\n", id="paragraph"),
        ],
    )
    def test_leading_non_list_content_kills_field_lines(
        self, tmp_path, blocker,
    ):
        body = blocker + "- **状态**：ready\n- **human_gate**：false\n"
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "unknown"
        assert t.human_gate is None
        # r12 A2：开头列表被提前终止后，其后的真字段行记 stray 诊断
        #（不再是无诊断的静默丢失）。
        assert t.issues == ("stray_field_line",)
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:stray_field_line"
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit abc"])
        assert rc == 1
        assert f.read_text(encoding="utf-8") == text


# ────────────────────────────────────────────────────────────────────
# r9 F — 卡片定位正则锚定行首
# ────────────────────────────────────────────────────────────────────

class TestCardLocatingAnchors:
    def test_indented_fake_card_not_parsed(self, tmp_path):
        """卡体里缩进的整卡示例不被当成卡；write-status 对它报找不到。
        r12 A2：缩进示例的字段样子行现在记 stray_field_line（T 是 gating
        候选 → claim 退出码 1），锚定与拒绝方向不变。"""
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "    ### FAKE-1: 示例卡 (P0)\n"
            "    - **状态**：ready\n"
            "    - **human_gate**：false\n"
        )
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        tasks = _parsed(tmp_path)
        assert [x.task_id for x in tasks] == ["T"]
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "stray_field_line" in claim.stderr
        assert "FAKE-1" not in claim.stdout
        ws = _resolver(tmp_path, "write-status", "--task-id", "FAKE-1",
                       "--status", "done -- commit abc")
        assert ws.returncode == 1
        # 锚定生效时报“任务不存在”，而不是去改写示例行
        assert "task FAKE-1 not found" in ws.stderr
        assert f.read_text(encoding="utf-8") == text

    def test_deep_header_inside_card_is_not_a_card(self, tmp_path):
        """卡体里 `#### AUTO-009: 备注` 不产生第二张同 ID 的卡。"""
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "#### AUTO-009: 备注\n"
            "正文说明。\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        tasks = _parsed(tmp_path)
        assert [x.task_id for x in tasks] == ["T"]

    def test_mid_sentence_marker_is_not_a_card(self, tmp_path):
        body = (
            "- **描述**：详见 ### OTHER: 说明\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        tasks = _parsed(tmp_path)
        assert [x.task_id for x in tasks] == ["T"]

    def test_space_before_colon_parsed_and_writable(self, tmp_path):
        """r11：`### T :`（冒号前有空格）在三条写入路径上都要被钉住——
        解析、write-status（整行断言）、migrate --apply（不带字段的
        `### M :` 卡，字段行恰好插在状态行下一行、整份文件逐字节等于
        预期）。`_flip_status_to_ready` / `_insert_human_gate` 的定位正则
        改回 `^###\\s+ID:`（去掉 `\\s*`）时，migrate 与 release 两条的
        对应断言变红。"""
        text = (
            "# 任务池\n\n"
            "### T : 标题带空格 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — 历史\n"
            "- **human_gate**：false\n"
        )
        f = _write(tmp_path, text)
        tasks = _parsed(tmp_path)
        assert [x.task_id for x in tasks] == ["T"]
        assert tasks[0].status_kind == "done"
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit xyz"])
        assert rc == 0
        after = f.read_text(encoding="utf-8")
        # r11：整行精确断言
        assert "- **状态**：done -- commit xyz" in after.splitlines()

    def test_space_before_colon_migrate_inserts_after_status_line(
        self, tmp_path,
    ):
        """r11：不带 human_gate 字段的 `### M :` 卡——migrate --apply 退
        出码 0，字段行恰好插在状态行的下一行，整份文件逐字节等于预期。
        `_insert_human_gate` 的定位正则改回 `^###\\s+M:` 时这条变红。"""
        text = (
            "# 任务池\n\n"
            "### M : 待迁移卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — 历史\n"
        )
        f = _write(tmp_path, text)
        rc = R.main(["migrate", "--tasks-file", str(f), "--apply"])
        assert rc == 0
        expected = (
            "# 任务池\n\n"
            "### M : 待迁移卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — 历史\n"
            "- **human_gate**：false\n"
        )
        assert f.read_text(encoding="utf-8") == expected

    def test_space_before_colon_release_flips_child(self, tmp_path):
        """r11：`### BASE :`（done+false）与 `### CHILD :`（blocked-auto、
        依赖 BASE、auto_release：true、字段 false）——release --task-id
        BASE 退出码 0、输出 RELEASED CHILD，CHILD 状态行整行等于
        `- **状态**：ready`、字段行原样保留。`_flip_status_to_ready` 的
        定位正则改回 `^###\\s+BASE:` 时这条变红。"""
        text = pool(
            "### BASE : 依据 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n",
            "### CHILD : 下游 (P2)\n"
            "- **优先级**：P2\n"
            "- **状态**：blocked-auto — 等待 BASE\n"
            "- **human_gate**：false\n"
            "- **depends_on**：BASE\n"
            "- **auto_release**：true\n",
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD" in result.stdout
        after = f.read_text(encoding="utf-8")
        child_section = after.split("### CHILD :", 1)[1].split("###", 1)[0]
        status_lines = [l for l in child_section.splitlines()
                        if l.startswith("- **状态**：")]
        assert status_lines == ["- **状态**：ready"]
        assert "- **human_gate**：false" in child_section
        base_section = after.split("### BASE :", 1)[1].split("###", 1)[0]
        assert "- **状态**：done — commit abc" in base_section

    def test_release_flips_real_card_not_indented_doc_example(self, tmp_path):
        """r12 B：release 的状态行翻转必须锚定行首——排在真卡之前的文档
        卡里有一个缩进的整卡示例（ID 与真卡相同、标题行缩进、字段行顶
        格）时，翻转的是真卡 CHILD 的状态行、输出 RELEASED CHILD ->
        ready，示例的那一行逐字节不变。定位正则去掉 ^ 时这条变红。"""
        text = pool(
            "### DOC: 文档卡 (P3)\n"
            "- **优先级**：P3\n"
            "- **状态**：proposed — 文档\n"
            "示例如下：\n"
            "  ### CHILD: 示例 (P2)\n"
            "- **状态**：blocked-auto — 示例\n"
            "- **auto_release**：true\n"
            "- **depends_on**：BASE\n"
            "\n"
            "### CHILD: 真卡 (P2)\n"
            "- **优先级**：P2\n"
            "- **状态**：blocked-auto — 等待 BASE\n"
            "- **human_gate**：false\n"
            "- **depends_on**：BASE\n"
            "- **auto_release**：true\n",
            card("BASE", status="done — commit abc", gate=False),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD -> ready" in result.stdout
        after = f.read_text(encoding="utf-8")
        # 真卡被翻转
        real_section = after.split("### CHILD: 真卡", 1)[1].split("###", 1)[0]
        real_status = [l for l in real_section.splitlines()
                       if l.startswith("- **状态**：")]
        assert real_status == ["- **状态**：ready"]
        # 文档卡里的示例逐字节不变（翻转没有落在示例上）
        doc_section = after.split("### DOC:", 1)[1].split("### CHILD: 真卡", 1)[0]
        assert "- **状态**：blocked-auto — 示例" in doc_section
        assert (
            "- **状态**：blocked-auto — 示例\n"
            "- **auto_release**：true\n"
            "- **depends_on**：BASE"
        ) in doc_section
        assert after.count("- **状态**：blocked-auto — 示例") == 1

    def test_migrate_inserts_into_real_card_not_indented_doc_example(
        self, tmp_path,
    ):
        """r12 B：migrate --apply 的插行必须锚定行首——缩进的整卡示例排在
        真卡 X（done、还没有字段行）之前时，`- **human_gate**：false` 插
        在真卡 X 的状态行之后，示例里没有插入。定位正则去掉 ^ 时这条变
        红。"""
        text = pool(
            "### DOC: 文档卡 (P3)\n"
            "- **优先级**：P3\n"
            "- **状态**：proposed — 文档\n"
            "示例如下：\n"
            "  ### X: 示例 (P1)\n"
            "- **状态**：done — commit abc\n"
            "\n"
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n",
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate", "--apply")
        assert result.returncode == 0, result.stderr
        expected = text.replace(
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc",
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false",
        )
        assert f.read_text(encoding="utf-8") == expected
        # 示例的那一行原样保留（没有插行）
        assert "- **状态**：done — commit abc\n\n### X: 真卡" in (
            f.read_text(encoding="utf-8"))

    def test_release_skips_malformed_pseudo_header_and_flips_real_card(
        self, tmp_path,
    ):
        """r12 C（release 定位正则）：真卡 CHILD 之前有三段不成卡的伪标题
        （`###` 单独一行；`### CHILD` 换行再写 `: 示例`；`### CHILD:` 换行
        再写标题）时，定位必须全部跳过、找到真卡并翻转真状态行。定位正
        则里的 `[ \\t]` 改回可跨行的 `\\s`、`[^\\n]` 改回 `.` 时，变异体先
        匹配某段伪标题、找不到状态行、不翻转，这里变红。"""
        text = pool(
            raw_card("BASE", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "不成卡的写法示例：\n"
                "###\n"
                "CHILD: 示例 A (P2)\n"
                "### CHILD\n"
                ": 示例 B (P2)\n"
                "### CHILD:\n"
                "示例 C (P2)\n"
            )),
            "### CHILD: 真卡 (P2)\n"
            "- **优先级**：P2\n"
            "- **状态**：blocked-auto — 等待 BASE\n"
            "- **human_gate**：false\n"
            "- **depends_on**：BASE\n"
            "- **auto_release**：true\n",
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD -> ready" in result.stdout
        after = f.read_text(encoding="utf-8")
        real_section = after.split("### CHILD: 真卡", 1)[1].split("###", 1)[0]
        real_status = [l for l in real_section.splitlines()
                       if l.startswith("- **状态**：")]
        assert real_status == ["- **状态**：ready"]
        # 三段伪标题逐字节不变
        assert (
            "###\n"
            "CHILD: 示例 A (P2)\n"
            "### CHILD\n"
            ": 示例 B (P2)\n"
            "### CHILD:\n"
            "示例 C (P2)\n"
        ) in after

    def test_migrate_skips_malformed_pseudo_header_and_inserts_into_real_card(
        self, tmp_path,
    ):
        """r12 C（migrate 定位正则）：真卡 X 之前有三段不成卡的伪标题
        （`###` 单独一行；`### X` 换行再写 `: 示例`；`### X:` 换行再写标
        题）时，--apply 的插行必须全部跳过它们、落在真卡 X 的状态行之
        后。定位正则里的 `[ \\t]` 改回可跨行的 `\\s`、`[^\\n]` 改回 `.`
        时，变异体先匹配某段伪标题、报 no writable status line，这里变
        红。"""
        text = pool(
            raw_card("DOC", (
                "- **状态**：proposed — 文档\n"
                "\n"
                "不成卡的写法示例：\n"
                "###\n"
                "X: 示例 A (P1)\n"
                "### X\n"
                ": 示例 B (P1)\n"
                "### X:\n"
                "示例 C (P1)\n"
            )),
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n",
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate", "--apply")
        assert result.returncode == 0, result.stderr
        expected = text.replace(
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc",
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false",
        )
        assert f.read_text(encoding="utf-8") == expected
        assert (
            "###\n"
            "X: 示例 A (P1)\n"
            "### X\n"
            ": 示例 B (P1)\n"
            "### X:\n"
            "示例 C (P1)\n"
        ) in f.read_text(encoding="utf-8")

    # ── r13 A：`### ID:` 冒号后直接换行、下一行就是状态行的畸形示例 ──

    def test_release_colon_newline_example_skipped_real_card_flipped(
        self, tmp_path,
    ):
        """r13 A：`### CHILD:` 冒号后直接换行、下一行就是状态行的畸形示例
        排在真卡之前——现在的定位正则不把它当成卡头（`[^\\n]+?` 不吃换
        行），翻转落在真卡；定位正则改回可跨行的 `\\s` + `.*?` 时，变异
        体先匹配示例段、去改示例的状态行并照常报告 RELEASED，这里变红。"""
        text = pool(
            "### DOC: 文档卡 (P3)\n"
            "- **优先级**：P3\n"
            "- **状态**：proposed — 文档\n"
            "示例如下：\n"
            "\n"
            "### CHILD:\n"
            "- **状态**：blocked-auto — 示例\n"
            "- **auto_release**：true\n"
            "- **depends_on**：BASE\n"
            "\n"
            "### CHILD: 真卡 (P2)\n"
            "- **优先级**：P2\n"
            "- **状态**：blocked-auto — 等待 BASE\n"
            "- **human_gate**：false\n"
            "- **depends_on**：BASE\n"
            "- **auto_release**：true\n",
            card("BASE", status="done — commit abc", gate=False),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD -> ready" in result.stdout
        after = f.read_text(encoding="utf-8")
        # 真卡被翻转
        real_section = after.split("### CHILD: 真卡", 1)[1].split("###", 1)[0]
        real_status = [l for l in real_section.splitlines()
                       if l.startswith("- **状态**：")]
        assert real_status == ["- **状态**：ready"]
        # 示例三行逐字节不变
        assert (
            "### CHILD:\n"
            "- **状态**：blocked-auto — 示例\n"
            "- **auto_release**：true\n"
            "- **depends_on**：BASE\n"
        ) in after

    def test_migrate_colon_newline_example_skipped_insert_into_real_card(
        self, tmp_path,
    ):
        """r13 A：同款畸形示例（示例 ID 与真卡 X 相同、示例里是
        `- **状态**：done — commit abc`）排在真卡 X（done、还没有字段行）
        之前——migrate --apply 把 `- **human_gate**：false` 插在真卡 X 的
        状态行之后，示例里没有插入（整份文件与预期逐字节相等）。定位正
        则改回可跨行的 `\\s` + `.*?` 时这里变红。"""
        text = pool(
            "### DOC: 文档卡 (P3)\n"
            "- **优先级**：P3\n"
            "- **状态**：proposed — 文档\n"
            "示例如下：\n"
            "\n"
            "### X:\n"
            "- **状态**：done — commit abc\n"
            "\n"
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n",
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate", "--apply")
        assert result.returncode == 0, result.stderr
        expected = text.replace(
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc",
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false",
        )
        assert f.read_text(encoding="utf-8") == expected
        assert "### X:\n- **状态**：done — commit abc\n" in (
            f.read_text(encoding="utf-8"))

    def test_write_status_colon_newline_example_skipped_real_card_written(
        self, tmp_path,
    ):
        """r13 A：同款畸形示例排在真卡 X 之前——write-status 改的是真卡
        X 的状态行，示例不变。定位正则改回可跨行的 `\\s` + `.*?` 时，变
        异体改示例（示例没有显式 false → 写入被拒，退出码 1），这里变
        红。"""
        text = pool(
            "### DOC: 文档卡 (P3)\n"
            "- **优先级**：P3\n"
            "- **状态**：proposed — 文档\n"
            "示例如下：\n"
            "\n"
            "### X:\n"
            "- **状态**：done — commit abc\n"
            "\n"
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n",
        )
        f = _write(tmp_path, text)
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "X", "--status", "done -- commit abc"])
        assert rc == 0
        expected = text.replace(
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done — commit abc",
            "### X: 真卡 (P1)\n"
            "- **优先级**：P1\n"
            "- **状态**：done -- commit abc",
        )
        assert f.read_text(encoding="utf-8") == expected
        # 示例的那一行原样保留（没有被改写）
        assert "### X:\n- **状态**：done — commit abc\n" in (
            f.read_text(encoding="utf-8"))


# ────────────────────────────────────────────────────────────────────
# 复审存活变异组
# ────────────────────────────────────────────────────────────────────

class TestSurvivorMutations:
    @pytest.mark.parametrize(
        "raw", [pytest.param("FALSE", id="FALSE"), pytest.param("False", id="False")],
    )
    def test_false_case_variants_are_illegal(self, tmp_path, raw):
        """false 的比较必须精确小写：FALSE / False → human_gate_illegal，
        不可领取。"""
        body = f"- **状态**：ready\n- **human_gate**：{raw}\n"
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is None
        assert "human_gate_illegal" in t.issues
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason.startswith("metadata_invalid")

    def test_duplicate_counters_are_case_insensitive(self, tmp_path):
        """四个宽松计数正则必须 IGNORECASE：混合大小写的同字段第二行
        要被诊断。"""
        cases = [
            ("- **human_gate**：false\n- **状态**：ready",
             "- **Human_Gate**：true", "human_gate_duplicate"),
            ("- **状态**：ready\n- **human_gate**：false",
             "- **Status**: done", "status_duplicate"),
            ("- **状态**：ready\n- **depends_on**：X",
             "- **Depends_On**：Y", "depends_on_duplicate"),
            ("- **状态**：blocked-auto — 等待 D\n- **auto_release**：true",
             "- **Auto_Release**：true", "auto_release_duplicate"),
        ]
        for base_lines, dup_line, code in cases:
            body = base_lines + "\n" + dup_line + "\n"
            _write(tmp_path, pool(raw_card("T", body)))
            t = _by_id(tmp_path)["T"]
            assert code in t.issues, (dup_line, t.issues)

    def test_mixed_case_gate_twin_blocks_claim(self, tmp_path):
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "- **Human_Gate**：true\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "human_gate_duplicate" in result.stderr

    def test_duplicate_id_candidates_block_claim(self, tmp_path):
        """候选自身的 ID 重复：两张同 ID 的 ready+false 卡 → 退出码 1、
        一张都不领取。"""
        text = pool(card("DUP", status="ready", gate=False))
        f = _write(tmp_path, text)
        f.write_text(text + "\n" + card("DUP", status="ready", gate=False) + "\n",
                     encoding="utf-8")
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "DUPLICATE_ID DUP" in result.stderr
        assert result.stdout.strip() == ""

    def test_conflict_card_in_closure_is_not_a_leaf(self, tmp_path):
        """blocked-human + false 是冲突卡，不是叶子：候选 → D(done+false)
        → H(blocked-human+false) → claim 退出码 1。把它当叶子的变异这里
        变红。"""
        _write(tmp_path, pool(
            card("H", status="blocked-human — 等待人工", gate=False),
            card("D", status="done — commit abc", gate=False, deps=["H"]),
            card("C", status="ready", gate=False, deps=["D"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "METADATA_INVALID H [human_gate_conflict]" in result.stderr

    def test_dry_run_three_sections_list_real_ids(self, tmp_path):
        _write(tmp_path, pool(
            # 阻断问题：候选有幽灵依赖
            card("BLOCKER", status="ready", gate=False, deps=["GHOST"]),
            # 诊断卡：done + 两行 depends_on（与候选无关，不阻断）
            raw_card("BAD", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "- **depends_on**：GHOST-2\n"
                "- **depends_on**：GHOST-2\n"
            )),
            # 缺字段卡
            card("NOGATE", status="in_progress — claimed X"),
            # 健康候选
            card("OK", status="ready", gate=False),
        ))
        result = _resolver(tmp_path, "dry-run")
        assert result.returncode == 0
        blocking = result.stdout.split(
            "## Blocking problems (claim / release would stop)", 1)[1].split("##", 1)[0]
        assert "BLOCKER" in blocking
        invalid = result.stdout.split("## Metadata-invalid cards", 1)[1].split("##", 1)[0]
        assert "BAD" in invalid
        missing = result.stdout.split("## Cards without human_gate", 1)[1].split("##", 1)[0]
        assert "NOGATE" in missing
        # r9 D：非空小节里不得出现 (none)，紧跟标题的第一行就是真实条目
        # （第 1 轮存活变异 R66c：if not problems 改 if True 后先印
        # (none) 再逐条列问题——这条断言把它变红）。
        for section in (blocking, invalid, missing):
            assert "(none)" not in section
            entries = [l for l in section.splitlines() if l.startswith("- ")]
            assert entries and entries[0] != "- (none)"
            assert entries[0].startswith("- `") or entries[0].startswith(
                "- MISSING_DEP"
            ), entries[0]
        assert "OK" not in missing

    def test_dry_run_clean_pool_all_none(self, tmp_path):
        _write(tmp_path, pool(card("OK", status="ready", gate=False)))
        result = _resolver(tmp_path, "dry-run")
        assert result.returncode == 0
        blocking = result.stdout.split(
            "## Blocking problems (claim / release would stop)", 1)[1].split("##", 1)[0]
        assert "(none)" in blocking
        invalid = result.stdout.split("## Metadata-invalid cards", 1)[1].split("##", 1)[0]
        assert "(none)" in invalid
        missing = result.stdout.split("## Cards without human_gate", 1)[1].split("##", 1)[0]
        assert "(none)" in missing


# ────────────────────────────────────────────────────────────────────
# A2 — duplicate IDs on every closure member (no human-held exemption)
# ────────────────────────────────────────────────────────────────────

class TestDuplicateIdInClosure:
    TWIN_DONE = "- **状态**：done -- commit abc\n- **human_gate**：false"
    TWIN_GATED = "- **状态**：blocked-human — 等待人工\n- **human_gate**：true"

    def _twin_pool(self, first_twin: str, second_twin: str, tail: str) -> str:
        return (
            "# 任务池\n\n"
            + raw_card("X", first_twin + "\n") + "\n\n"
            + raw_card("X", second_twin + "\n") + "\n\n"
            + tail
        )

    @pytest.mark.parametrize(
        "first_twin,second_twin",
        [
            pytest.param(TWIN_DONE, TWIN_GATED, id="done-first"),
            pytest.param(TWIN_GATED, TWIN_DONE, id="gated-first"),
        ],
    )
    def test_twin_hidden_behind_same_id_blocks_claim(
        self, tmp_path, first_twin, second_twin,
    ):
        text = self._twin_pool(
            first_twin, second_twin,
            card("C", status="ready", gate=False, deps=["X"]) + "\n",
        )
        _write(tmp_path, text)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "DUPLICATE_ID X" in result.stderr

    @pytest.mark.parametrize(
        "first_twin,second_twin",
        [
            pytest.param(TWIN_DONE, TWIN_GATED, id="done-first"),
            pytest.param(TWIN_GATED, TWIN_DONE, id="gated-first"),
        ],
    )
    def test_twin_in_basis_closure_refuses_release(
        self, tmp_path, first_twin, second_twin,
    ):
        tail = (
            card("BASE", status="done — commit abc", gate=False,
                 deps=["X"]) + "\n\n"
            + card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                   deps=["BASE"], release=True) + "\n"
        )
        text = self._twin_pool(first_twin, second_twin, tail)
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert "DUPLICATE_ID X" in result.stderr
        assert "- **状态**：blocked-auto — 等待 BASE" in (
            f.read_text(encoding="utf-8"))


# ────────────────────────────────────────────────────────────────────
# A3 — migrate never clears a gate the prose still declares
# ────────────────────────────────────────────────────────────────────

GATED_PROSE_CASES = [
    pytest.param("ready — NEEDS_HUMAN，等待人工确认", id="ready-needs-human"),
    pytest.param("ready — 等待孟人工复核", id="ready-meng"),
    pytest.param("ready — blocked-human，等待孟确认", id="ready-blocked-human"),
]


class TestMigrateGateMarkers:
    @pytest.mark.parametrize("status", GATED_PROSE_CASES)
    def test_gated_ready_prose_is_unresolved(self, tmp_path, status):
        text = pool(card("T", status=status))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "unresolved" in row
        assert "unresolved_gate_in_status_text" in row
        # --apply 不写
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert f.read_text(encoding="utf-8") == text
        # 之后 claim 仍不领取
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0
        assert claim.stdout.strip() == "NONE|||"
        assert "T: skip (human_gate_missing)" in claim.stderr

    def test_gated_blocked_auto_prose_is_unresolved(self, tmp_path):
        text = pool(
            card("D", status="done — commit abc", gate=False),
            card("C", status="blocked-auto — NEEDS_HUMAN，等待人工确认",
                 deps=["D"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| C "))
        assert "unresolved_gate_in_status_text" in row
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert f.read_text(encoding="utf-8") == text
        # 依赖已 done，但迁移前（缺字段）与迁移后（仍缺字段）都不可领取
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0
        assert claim.stdout.strip() == "NONE|||"

    def test_done_with_human_note_written_false_and_named(self, tmp_path):
        text = pool(card("T", status="done — 人工复核通过"))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "| write | false | explicit_done_prefix |" in row
        assert (
            "## Done cards whose status text carries human-handling notes "
            "(kept as history; field=false per ADR-008 contract 4)"
        ) in result.stdout
        naming = result.stdout.split(
            "## Done cards whose status text carries human-handling notes", 1)[1]
        assert "`T` | markers: 人工" in naming
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        after = f.read_text(encoding="utf-8")
        assert "- **human_gate**：false" in after
        # 写入后 done_ids 认它
        assert "T" in R.collect_done_ids(_parsed(tmp_path))

    def test_clean_ready_still_writes_false(self, tmp_path):
        """真实池 3 张 ready、4 张 blocked-auto 说明无标记：迁移计划不受
        A3 影响。"""
        text = pool(card("T", status="ready — 前置已闭环"))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "| write | false | explicit_ready_prefix |" in row
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert "- **human_gate**：false" in f.read_text(encoding="utf-8")

    def test_user_instruction_without_confirm_not_blocked(self, tmp_path):
        """r4 补 2 防误拦：「用户指示」不含「用户确认」，也不含其它门禁
        字样 → 仍写 false。"""
        text = pool(card("T", status="ready — 2026-12-08 用户指示布置"))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "| write | false | explicit_ready_prefix |" in row
        assert _resolver(tmp_path, "migrate", "--apply").returncode == 0
        assert "- **human_gate**：false" in f.read_text(encoding="utf-8")

    @pytest.mark.parametrize(
        "status",
        [
            pytest.param("ready — 等用户复核后执行", id="user-review"),
            pytest.param("ready — 等用户确认范围", id="user-confirm"),
        ],
    )
    def test_user_review_prose_is_unresolved(self, tmp_path, status):
        """r4 补 2：等用户复核 / 等用户确认 → 未决、不写。从
        _GATE_MARKERS 删掉「复核」或「用户确认」，对应参数变红。"""
        text = pool(card("T", status=status))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "unresolved" in row
        assert "unresolved_gate_in_status_text" in row
        assert _resolver(tmp_path, "migrate", "--apply").returncode == 0
        assert f.read_text(encoding="utf-8") == text

    def test_done_keep_row_with_gate_note_is_named(self, tmp_path):
        """r4 补 1：done + 已有字段 false + 状态说明带门禁字样 → keep 行
        也进点名一节（迁移过的池再跑不得打印 (none)）。把 named 改回只取
        write 行，这条变红。"""
        text = pool(card("T", status="done — 人工复核通过", gate=False))
        _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "| keep | false | existing_field_kept |" in row
        naming = result.stdout.split(
            "## Done cards whose status text carries human-handling notes", 1)[1]
        assert "`T` | markers: 人工" in naming
        assert "- tasks parsed: 1; write: 0; keep: 1; unresolved: 0" in (
            result.stdout)

    def test_apply_then_readonly_naming_is_identical(self, tmp_path):
        """r4 补 1 幂等钉：迁移前的 write 行与迁移后的 keep 行点名完全
        相同。把 named 改回只取 write 行，这条变红。"""
        text = pool(card("T", status="done — 人工复核通过"))
        f = _write(tmp_path, text)
        before_apply = _resolver(tmp_path, "migrate")
        assert _resolver(tmp_path, "migrate", "--apply").returncode == 0
        after_apply = _resolver(tmp_path, "migrate")

        def naming_section(output: str) -> str:
            return output.split(
                "## Done cards whose status text carries human-handling notes",
                1)[1]

        assert naming_section(before_apply.stdout) == naming_section(
            after_apply.stdout)
        row = next(
            ln for ln in after_apply.stdout.splitlines() if ln.startswith("| T "))
        assert "| keep | false | existing_field_kept |" in row
        assert "`T` | markers:" in naming_section(after_apply.stdout)
        assert "- **human_gate**：false" in f.read_text(encoding="utf-8")

    # ── r9 B：词表逐词钉住 ──

    def test_gate_markers_are_pairwise_non_contained(self):
        """r9 B：词表里任何两个词互不包含——保持最小、每个词都能被单独
        钉住（第 2 轮复审：19 词里只有 3 个被钉住，9 个独立词删除后全绿）。"""
        markers = R._GATE_MARKERS
        assert len(markers) == len(set(markers))
        for a in markers:
            for b in markers:
                if a != b:
                    assert a not in b, (a, b)

    def test_gate_markers_vocabulary_pinned(self):
        """r9 B 补充钉：词表整体钉死。逐词参数化在删词时会静默失去参数
        （复审原话：删除是放行方向）——这条让“删掉任何一个词”必红；
        直接调用删词版词表的验证已单独做（human / 门禁 / 搁置 三个）。"""
        assert tuple(R._GATE_MARKERS) == (
            "人工", "human", "等孟", "孟确认", "待确认", "拍板", "strategic",
            "门禁", "暂停", "搁置", "复核", "用户确认",
        )

    @pytest.mark.parametrize("word", sorted(R._GATE_MARKERS))
    def test_each_marker_word_blocks_ready_and_blocked_auto(
        self, tmp_path, word,
    ):
        """r9 B：遍历模块自己的词表——每个词配一句只命中它的说明（先断言
        `_gate_markers_in` 恰好返回 [该词]）；ready 与 blocked-auto 两种卡
        都列未决、不写、不被领取。删掉任何一个词，对应参数变红。"""
        prose = GATE_MARKER_PROSE[word]
        # 只命中该词（这是逐词参数化的前提）
        probe = R.Task(task_id="P", title="p", body="", body_offset=0,
                       status=f"ready — {prose}")
        assert R._gate_markers_in(probe) == [word]

        # ready 卡：列未决、--apply 不写、claim 不领取
        text = pool(card("R", status=f"ready — {prose}"))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines()
                   if ln.startswith("| R "))
        assert "unresolved" in row
        assert "unresolved_gate_in_status_text" in row
        assert _resolver(tmp_path, "migrate", "--apply").returncode == 0
        assert f.read_text(encoding="utf-8") == text
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0
        assert claim.stdout.strip() == "NONE|||"
        assert "R: skip (human_gate_missing)" in claim.stderr

        # blocked-auto（auto_release：true、依赖已 done）：同样未决、不写、
        # 不被领取
        text2 = pool(
            card("D", status="done — commit abc", gate=False),
            card("C", status=f"blocked-auto — {prose}", deps=["D"],
                 release=True),
        )
        f2 = _write(tmp_path, text2)
        result2 = _resolver(tmp_path, "migrate")
        row2 = next(ln for ln in result2.stdout.splitlines()
                    if ln.startswith("| C "))
        assert "unresolved_gate_in_status_text" in row2
        assert _resolver(tmp_path, "migrate", "--apply").returncode == 0
        assert f2.read_text(encoding="utf-8") == text2
        claim2 = _resolver(tmp_path, "claim")
        assert claim2.returncode == 0
        assert claim2.stdout.strip() == "NONE|||"

    @pytest.mark.parametrize("word", sorted(R._GATE_MARKERS))
    def test_each_marker_word_named_on_done_cards(self, tmp_path, word):
        """r9 B：done 卡逐词——写 false 并在点名一节出现（每个词恰好被
        自己的说明命中）。"""
        prose = GATE_MARKER_PROSE[word]
        _write(tmp_path, pool(card("T", status=f"done — {prose}")))
        result = _resolver(tmp_path, "migrate")
        row = next(ln for ln in result.stdout.splitlines()
                   if ln.startswith("| T "))
        assert "| write | false | explicit_done_prefix |" in row
        naming = result.stdout.split(
            "## Done cards whose status text carries human-handling notes",
            1)[1]
        assert f"`T` | markers: {word} |" in naming

    # ── r9 C：auto_release 值必须精确 ──

    @pytest.mark.parametrize(
        "raw",
        [
            pytest.param("True", id="capital-True"),
            pytest.param("TRUE", id="upper-TRUE"),
            pytest.param("1", id="one"),
            pytest.param("yes", id="yes"),
            pytest.param("ture", id="typo-ture"),
            pytest.param("", id="empty"),
            pytest.param("true（需用户复核后才允许，暂不自动）", id="true-with-prose"),
        ],
    )
    def test_blocked_auto_illegal_auto_release_value_fails_closed(
        self, tmp_path, raw,
    ):
        """r9 C：blocked-auto 的 auto_release 值不是精确小写 true/false →
        记 auto_release_illegal、按元数据非法处理：不被领取、不被 release
        翻转、dry-run 元数据诊断一节点名。"""
        body = (
            "- **状态**：blocked-auto — 等待 D\n"
            "- **human_gate**：false\n"
            "- **depends_on**：D\n"
            f"- **auto_release**：{raw}\n"
        )
        text = pool(
            card("D", status="done — commit abc", gate=False),
            raw_card("C", body),
        )
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["C"]
        assert t.auto_release is False
        assert t.issues == ("auto_release_illegal",)
        ok, reason = R.is_claimable(t, R.collect_done_ids(_parsed(tmp_path)))
        assert not ok
        assert reason.startswith("metadata_invalid")

        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0
        assert claim.stdout.strip() == "NONE|||"
        assert "metadata_invalid" in claim.stderr
        assert "auto_release_illegal" in claim.stderr

        release = _resolver(tmp_path, "release", "--task-id", "D")
        # 非法值按 false 处理 → 该卡不是释放候选（结构性跳过）：
        # 不翻转、原文件逐字节不变，实现如实现实钉住。
        assert release.returncode == 0
        assert "RELEASED C" not in release.stdout
        assert f.read_text(encoding="utf-8") == text

        dry = _resolver(tmp_path, "dry-run")
        invalid = dry.stdout.split("## Metadata-invalid cards", 1)[1].split("##", 1)[0]
        assert "C" in invalid
        assert "auto_release_illegal" in invalid

    def test_ready_illegal_auto_release_value_blocks_claim(self, tmp_path):
        """r9 C：ready 卡带非法 auto_release 值 → claim 退出码 1（gating
        候选的元数据诊断）。"""
        body = (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            f"- **auto_release**：TRUE\n"
        )
        _write(tmp_path, pool(raw_card("T", body)))
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "auto_release_illegal" in claim.stderr

    def test_exact_auto_release_values_still_work(self, tmp_path):
        """r9 C 正向：精确的 true / false 照常（true 可领取、false 不
        自动释放）。"""
        text = pool(
            card("D", status="done — commit abc", gate=False),
            card("ON", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=True),
            card("OFF", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=False),
        )
        f = _write(tmp_path, text)
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("ON|")
        release = _resolver(tmp_path, "release", "--task-id", "D")
        assert release.returncode == 0, release.stderr
        assert "RELEASED ON" in release.stdout
        after = f.read_text(encoding="utf-8")
        assert "- **状态**：ready\n- **depends_on**：D" in after
        off_section = after.split("### OFF:", 1)[1].split("###", 1)[0]
        assert "- **状态**：blocked-auto — 等待 D" in off_section


# ────────────────────────────────────────────────────────────────────
# A4 — atomic writes
# ────────────────────────────────────────────────────────────────────

class TestAtomicWrite:
    def test_migrate_apply_refuses_when_replace_fails(self, tmp_path, monkeypatch):
        text = pool(card("T", status="done — commit abc"))
        f = _write(tmp_path, text)

        def boom(src, dst):
            raise OSError("simulated replace failure")

        monkeypatch.setattr(R.os, "replace", boom)
        with pytest.raises(OSError):
            R.main(["migrate", "--tasks-file", str(f), "--apply"])
        assert f.read_text(encoding="utf-8") == text
        # r9 G：替换失败后不留 *.tmp-auto009
        assert list(f.parent.glob("*.tmp-auto009")) == []

    def test_release_refuses_when_replace_fails(self, tmp_path, monkeypatch):
        """r5：release 的成功写入必须走原子替换——os.replace 抛错时文件
        逐字节不变。把 cmd_release 改回直接 write_text 的变异这里变红。"""
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)

        def boom(src, dst):
            raise OSError("simulated replace failure")

        monkeypatch.setattr(R.os, "replace", boom)
        with pytest.raises(OSError):
            R.main(["release", "--tasks-file", str(f), "--task-id", "BASE"])
        assert f.read_text(encoding="utf-8") == text
        # r9 G：替换失败后不留 *.tmp-auto009
        assert list(f.parent.glob("*.tmp-auto009")) == []

    def test_write_status_refuses_when_replace_fails(self, tmp_path, monkeypatch):
        """r5：write-status 的成功写入必须走原子替换——os.replace 抛错时
        文件逐字节不变。把 cmd_write_status 改回直接 write_text 的变异
        这里变红。"""
        text = pool(card("T", status="ready", gate=False))
        f = _write(tmp_path, text)

        def boom(src, dst):
            raise OSError("simulated replace failure")

        monkeypatch.setattr(R.os, "replace", boom)
        with pytest.raises(OSError):
            R.main(["write-status", "--tasks-file", str(f),
                    "--task-id", "T", "--status",
                    "blocked-human — NEEDS_HUMAN"])
        assert f.read_text(encoding="utf-8") == text
        # r9 G：替换失败后不留 *.tmp-auto009
        assert list(f.parent.glob("*.tmp-auto009")) == []

    def test_no_tmp_residue_after_normal_writes(self, tmp_path):
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
            card("M", status="done — commit def"),
        )
        docs = tmp_path / "docs"
        f = _write(tmp_path, text)
        r1 = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert r1.returncode == 0, r1.stderr
        r2 = _resolver(tmp_path, "migrate", "--apply")
        assert r2.returncode == 0, r2.stderr
        # r5：正常 write-status（blocked-human 插入字段）之后同样无残留
        r3 = _resolver(tmp_path, "write-status", "--task-id", "M",
                       "--status", "blocked-human — NEEDS_HUMAN, see X")
        assert r3.returncode == 0, r3.stderr
        assert "- **human_gate**：true" in f.read_text(encoding="utf-8")
        assert list(docs.glob("*.tmp-auto009")) == []

    # ── r9 G：write-status 漂移检查；原子写 fsync 与失败清理 ──

    def test_write_status_refuses_drift(self, tmp_path, monkeypatch, capsys):
        """r9 G：write-status 读与写之间文件被并发修改 → 拒绝、退出码 1、
        内容保持被修改后的样子（没有被覆盖）、stderr 含 drift。去掉漂移
        检查这条变红。"""
        text = pool(card("T", status="ready", gate=False))
        f = _write(tmp_path, text)
        drifted = text + "\n<!-- 并发修改 -->\n"
        orig = R._status_line_of_section
        state = {"fired": False}

        def spy(section):
            if not state["fired"]:
                state["fired"] = True
                f.write_text(drifted, encoding="utf-8")
            return orig(section)

        monkeypatch.setattr(R, "_status_line_of_section", spy)
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status",
                     "blocked-human — NEEDS_HUMAN"])
        assert rc == 1
        assert "drift" in capsys.readouterr().err
        assert f.read_text(encoding="utf-8") == drifted

    def test_atomic_write_fsyncs_once_per_successful_write(
        self, tmp_path, monkeypatch,
    ):
        """r9 G：_write_text_atomic 每次成功写入恰好调用一次 os.fsync。"""
        real_fsync = os.fsync
        calls = []
        monkeypatch.setattr(
            os, "fsync",
            lambda fd: (calls.append(fd), real_fsync(fd)) and None)

        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
            card("M", status="done — commit def"),
        )
        f = _write(tmp_path, text)
        for args, label in (
            (["write-status", "--task-id", "M",
              "--status", "blocked-human — NEEDS_HUMAN"], "write-status"),
            (["release", "--task-id", "BASE"], "release"),
            (["migrate", "--apply"], "migrate"),
        ):
            if args[0] == "migrate":
                # 前两步已把池处理完，重置回原文让 migrate 有卡可写
                f.write_text(text, encoding="utf-8")
            calls.clear()
            assert R.main([args[0], "--tasks-file", str(f), *args[1:]]) == 0, label
            assert len(calls) == 1, (label, len(calls))

    # ── r12 D：任何一步失败都清理临时文件；E2：flush 先落盘 ──

    def _assert_no_residue(self, f: Path, original: str):
        assert f.read_text(encoding="utf-8") == original
        assert list(f.parent.glob("*.tmp-auto009")) == []

    def test_atomic_write_cleans_tmp_when_fsync_fails(
        self, tmp_path, monkeypatch,
    ):
        """r12 D：os.fsync 抛 OSError → 异常照常抛出、目标文件逐字节不
        变、目录里没有 *.tmp-auto009。清理挪回只包住 os.replace 时这条变
        红。"""
        text = pool(card("T", status="done — commit abc"))
        f = _write(tmp_path, text)

        def boom(fd):
            raise OSError("simulated fsync failure")

        monkeypatch.setattr(R.os, "fsync", boom)
        with pytest.raises(OSError):
            R.main(["migrate", "--tasks-file", str(f), "--apply"])
        self._assert_no_residue(f, text)

    def test_atomic_write_cleans_tmp_when_write_is_disk_full(
        self, tmp_path, monkeypatch,
    ):
        """r12 D / r13 B：写入抛磁盘满（ENOSPC）→ 异常照常抛出、目标文件
        逐字节不变、无临时文件残留。替身先用真的 open 把临时文件建出来
        （磁盘上确实出现过 *.tmp-auto009），write 再抛错——把清理挪回只
        包住 os.replace 时这条也要变红。"""
        import errno
        import builtins
        text = pool(card("T", status="done — commit abc"))
        f = _write(tmp_path, text)
        real_open = builtins.open

        class FullFile:
            def __init__(self, fh):
                self._fh = fh

            def write(self, s):
                raise OSError(errno.ENOSPC, "simulated disk full")

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self._fh.__exit__(*exc)

        def fake_open(file, mode="r", *args, **kw):
            fh = real_open(file, mode, *args, **kw)
            if str(file).endswith(".tmp-auto009") and "w" in mode:
                return FullFile(fh)
            return fh

        monkeypatch.setattr(builtins, "open", fake_open)
        with pytest.raises(OSError) as excinfo:
            R.main(["migrate", "--tasks-file", str(f), "--apply"])
        assert excinfo.value.errno == errno.ENOSPC
        self._assert_no_residue(f, text)

    def test_atomic_write_cleans_tmp_when_interrupted(
        self, tmp_path, monkeypatch,
    ):
        """r12 D / r13 B：写入过程中抛 KeyboardInterrupt → BaseException 路
        径同样清理临时文件后再抛出，目标文件逐字节不变。替身先建出真文
        件再包一层 write 抛错的对象——把 except BaseException 改成
        except OSError（KeyboardInterrupt 不再被捕获）时这条变红。"""
        import builtins
        text = pool(card("T", status="done — commit abc"))
        f = _write(tmp_path, text)
        real_open = builtins.open

        class InterruptFile:
            def __init__(self, fh):
                self._fh = fh

            def write(self, s):
                raise KeyboardInterrupt

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self._fh.__exit__(*exc)

        def fake_open(file, mode="r", *args, **kw):
            fh = real_open(file, mode, *args, **kw)
            if str(file).endswith(".tmp-auto009") and "w" in mode:
                return InterruptFile(fh)
            return fh

        monkeypatch.setattr(builtins, "open", fake_open)
        with pytest.raises(KeyboardInterrupt):
            R.main(["migrate", "--tasks-file", str(f), "--apply"])
        self._assert_no_residue(f, text)

    def test_atomic_write_flush_reaches_disk_before_fsync(
        self, tmp_path, monkeypatch,
    ):
        """r12 E2：os.fsync 被调用的那一刻从磁盘读临时文件，内容必须已经
        等于完整的新文本（不是空文件）。删掉 fh.flush() 时这条变红。"""
        text = pool(card("T", status="ready", gate=False))
        f = _write(tmp_path, text)
        tmp = f.parent / (f.name + ".tmp-auto009")
        real_fsync = os.fsync
        seen: dict[str, str] = {}

        def probe(fd):
            seen["content"] = tmp.read_text(encoding="utf-8")
            return real_fsync(fd)

        monkeypatch.setattr(os, "fsync", probe)
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit xyz"])
        assert rc == 0
        expected = text.replace(
            "- **状态**：ready", "- **状态**：done -- commit xyz")
        assert seen["content"] == expected
        assert seen["content"] != ""

    def test_cleanup_failure_does_not_mask_the_original_error(
        self, tmp_path, monkeypatch,
    ):
        """r15 E：os.fsync 抛磁盘满、同时清理临时文件的 unlink 也抛
        PermissionError → 抛出来的是原来的 ENOSPC（清理失败被 except
        OSError 吞掉），不掩盖原错误；目标文件逐字节不变。临时文件的状
        态不作断言（清理失败，它还在）。"""
        import errno
        text = pool(card("T", status="done — commit abc"))
        f = _write(tmp_path, text)
        real_unlink = Path.unlink

        def boom_fsync(fd):
            raise OSError(errno.ENOSPC, "disk full")

        def failing_unlink(self, missing_ok=False):
            if str(self).endswith(".tmp-auto009"):
                raise PermissionError(errno.EACCES, "cannot unlink")
            return real_unlink(self, missing_ok=missing_ok)

        monkeypatch.setattr(os, "fsync", boom_fsync)
        monkeypatch.setattr(Path, "unlink", failing_unlink)
        with pytest.raises(OSError) as excinfo:
            R._write_text_atomic(f, "x")
        assert excinfo.value.errno == errno.ENOSPC
        assert f.read_text(encoding="utf-8") == text


# ────────────────────────────────────────────────────────────────────
# A5 — write-status subcommand (single implementation of the protocol)
# ────────────────────────────────────────────────────────────────────

def _ws(tmp_path: Path, task_id: str, status: str):
    f = tmp_path / "docs" / "TASKS.md"
    return R.main(["write-status", "--tasks-file", str(f),
                   "--task-id", task_id, "--status", status])


class TestWriteStatus:
    def test_blocked_human_flips_existing_false_in_place(self, tmp_path):
        text = pool(card("T", status="in_progress — claimed X", gate=False))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "blocked-human — NEEDS_HUMAN, see X") == 0
        after = f.read_text(encoding="utf-8")
        assert after == text.replace(
            "- **状态**：in_progress — claimed X",
            "- **状态**：blocked-human — NEEDS_HUMAN, see X",
        ).replace("- **human_gate**：false", "- **human_gate**：true")

    def test_blocked_human_inserts_after_status_line_when_missing(self, tmp_path):
        text = pool(card("T", status="in_progress — claimed X"))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "blocked-human — NEEDS_HUMAN, see X") == 0
        after = f.read_text(encoding="utf-8")
        assert (
            "- **状态**：blocked-human — NEEDS_HUMAN, see X\n"
            "- **human_gate**：true"
        ) in after
        # r9 E：改写后的状态行必须**整行**等于前缀 + 新状态文本
        assert "- **状态**：blocked-human — NEEDS_HUMAN, see X" in after.splitlines()

    def test_in_progress_and_done_do_not_touch_field(self, tmp_path):
        # r9 E：夹具的旧状态带尾巴（in_progress — claimed RUN-1）——把
        # "done -- commit abc" 拼回旧尾巴的变异（写成
        # `done -- commit abc — claimed RUN-1`）只有在这里才可见。
        for old_status, status in (
            ("ready", "in_progress — claimed RUN-9"),
            ("ready", "done -- commit abc"),
            ("in_progress — claimed RUN-1", "done -- commit abc"),
        ):
            text = pool(card("T", status=old_status, gate=False))
            f = _write(tmp_path, text)
            assert _ws(tmp_path, "T", status) == 0
            after = f.read_text(encoding="utf-8")
            assert f"- **状态**：{status}" in after
            # r9 E：整行精确断言（不得拼回旧状态的尾巴）
            assert f"- **状态**：{status}" in after.splitlines()
            assert "- **human_gate**：false" in after

    @pytest.mark.parametrize(
        "gate_lines",
        [
            pytest.param(("- **human_gate**：true",), id="true"),
            pytest.param((), id="missing"),
            pytest.param(("- **human_gate**：False",), id="capital-False"),
            pytest.param(
                ("- **human_gate**：false", "- **human_gate**：false"),
                id="duplicate",
            ),
        ],
    )
    def test_done_write_refused_without_explicit_false(self, tmp_path, gate_lines):
        body = "- **状态**：in_progress — claimed X\n"
        for ln in gate_lines:
            body += ln + "\n"
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        rc = _ws(tmp_path, "T", "done -- commit abc")
        assert rc == 1
        assert f.read_text(encoding="utf-8") == text

    def test_task_not_found_refused(self, tmp_path):
        text = pool(card("OTHER", status="ready", gate=False))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "done -- commit abc") == 1
        assert f.read_text(encoding="utf-8") == text

    def test_card_without_status_line_refused(self, tmp_path):
        text = pool(raw_card("T", "- **human_gate**：false\n"))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "done -- commit abc") == 1
        assert f.read_text(encoding="utf-8") == text

    def test_empty_status_value_line_refused(self, tmp_path):
        """空值状态行不再被严格正则匹配（fail-closed）。"""
        text = pool(raw_card("T", "- **状态**：\n- **human_gate**：false\n"))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "done -- commit abc") == 1
        assert f.read_text(encoding="utf-8") == text

    @pytest.mark.parametrize(
        "gate_line",
        [
            pytest.param("- **human_gate**：false", id="standard"),
            pytest.param("-  **human_gate**：false", id="two-spaces"),
            pytest.param("-\t**human_gate**：false", id="tab"),
        ],
    )
    def test_blocked_human_replaces_whitespace_variants_in_place(
        self, tmp_path, gate_line,
    ):
        r"""复审建议级：检测与替换用同一条 `-\s+` 规则——两个空格与制表符
        形式的已有字段行被原位改成 true，不再留下 false。"""
        text = pool(raw_card("T", (
            "- **状态**：in_progress — claimed X\n"
            + gate_line + "\n"
        )))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "blocked-human — NEEDS_HUMAN, see X") == 0
        after = f.read_text(encoding="utf-8")
        assert "- **状态**：blocked-human — NEEDS_HUMAN, see X" in after
        t = R.parse_tasks(after)[0]
        assert t.human_gate is True  # 原位改值成功（解析器认它）
        assert "false" not in after

    def test_empty_value_gate_line_replaced_whole_line_only(self, tmp_path):
        """空值字段行后紧跟另一行：只改这一行，下一行逐字节保留。"""
        text = pool(raw_card("T", (
            "- **状态**：in_progress — claimed X\n"
            "- **human_gate**：\n"
            "- **auto_release**：false\n"
        )))
        f = _write(tmp_path, text)
        assert _ws(tmp_path, "T", "blocked-human — NEEDS_HUMAN, see X") == 0
        after = f.read_text(encoding="utf-8")
        expected = text.replace(
            "- **状态**：in_progress — claimed X",
            "- **状态**：blocked-human — NEEDS_HUMAN, see X",
        ).replace("- **human_gate**：\n", "- **human_gate**：true\n")
        assert after == expected


# ────────────────────────────────────────────────────────────────────
# r12 A3.1 — 缩进的块开头行终止开头列表
# ────────────────────────────────────────────────────────────────────

BLOCK_OPENERS = [
    "```",
    "```python",
    "~~~",
    "~~~md",
    "````",
    "$$",
    "<!-- x -->",
    "<!--",
    '<?xml version="1.0"?>',
    "<!DOCTYPE html>",
    "<!ELEMENT x>",
    "<![CDATA[",
    "<div>",
    "<pre>",
    "<script>",
    "<style>",
    "<textarea>",
    "<table>",
    "<p>",
    '<custom-tag attr="1">',
    "</div>",
    '<a href="x">',
    "# 备注",
    "#### 备注",
]
BLOCK_OPENER_INDENTS = [" ", "  ", "   ", "    ", "\t"]


class TestBlockOpenerTermination:
    @pytest.mark.parametrize("indent", BLOCK_OPENER_INDENTS)
    @pytest.mark.parametrize("opener", BLOCK_OPENERS)
    def test_indented_block_opener_terminates_and_stray_is_diagnosed(
        self, tmp_path, opener, indent,
    ):
        """缩进的块开头行（围栏/公式/HTML/标题）终止开头列表：其后顶格的
        字段样子行不再是字段（human_gate None），记 stray_field_line，卡
        不可领取；claim 退出码 1。r12 A1。"""
        body = (
            "- **状态**：ready\n"
            f"{indent}{opener}\n"
            "- **human_gate**：false\n"
        )
        text = pool(raw_card("T", body))
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.human_gate is None
        assert t.issues == ("stray_field_line",)
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:stray_field_line"
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "stray_field_line" in claim.stderr
        assert "T|" not in claim.stdout
        assert f.read_text(encoding="utf-8") == text

    @pytest.mark.parametrize("indent", BLOCK_OPENER_INDENTS)
    @pytest.mark.parametrize("opener", BLOCK_OPENERS)
    def test_card_header_lines_fields_before_opener_only(self, opener, indent):
        """直接测 _card_header_lines：块开头行之前的字段行返回，之后的
        不返回（r12 A1 的缩进分支终止）。"""
        text = (
            "### T: x (P1)\n"
            "- **状态**：ready\n"
            f"{indent}{opener}\n"
            "- **human_gate**：false\n"
        )
        got = R._card_header_lines(text, has_title=True)
        assert [i for i, _ in got] == [1]
        assert [l for _, l in got] == ["- **状态**：ready"]


# ────────────────────────────────────────────────────────────────────
# r12 A3.2 / E3 — 缩进的列表子项不终止开头列表
# ────────────────────────────────────────────────────────────────────

class TestIndentedSubitemsStayFields:
    def test_nested_and_tab_subitems_do_not_terminate(self, tmp_path):
        """真实池的形状：字段行之间的空格/制表符缩进子项与缩进续行不终止
        开头列表，其后的字段行照常识别（done、False、无诊断、无 tail）。"""
        text = pool(
            "### T: 任务 (P1)\n"
            "- **背景**：历史背景说明\n"
            "  - 子项\n"
            "    - 更深的子项\n"
            "\t- 制表符缩进的子项\n"
            "  缩进的续行文字\n"
            "- **优先级**：P0\n"
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n"
        )
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "done"
        assert t.human_gate is False
        assert t.issues == ()
        assert t.tail_field_lines == ()

    def test_numbered_subitems_do_not_terminate(self, tmp_path):
        """缩进的数字编号子项同样不终止：depends_on 与 auto_release 都
        读到。"""
        text = pool(
            "### T: 任务 (P1)\n"
            "- **设计输入**：设计说明\n"
            "  1. 第一项\n"
            "  2. 第二项\n"
            "  3. 第三项\n"
            "- **depends_on**：X\n"
            "- **auto_release**：false\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
        )
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.depends_on == ["X"]
        assert t.auto_release is False
        assert t.issues == ()
        assert t.tail_field_lines == ()

    def test_card_header_lines_tab_indented_subitem_does_not_terminate(self):
        """r12 E3：制表符缩进的列表子项单独钉住——缩进分支改成只认空格
        时这里变红。"""
        text = (
            "- **状态**：done — commit abc\n"
            "\t- 制表符缩进的子项\n"
            "- **human_gate**：false\n"
        )
        got = R._card_header_lines(text)
        assert [i for i, _ in got] == [0, 2]
        assert [l for _, l in got] == [
            "- **状态**：done — commit abc",
            "- **human_gate**：false",
        ]

    @pytest.mark.parametrize(
        "indented",
        [
            pytest.param("  <", id="lone-lt"),
            pytest.param("  <>", id="lone-lt-gt"),
            pytest.param("  < ", id="lone-lt-space"),
            pytest.param("  <1", id="lone-lt-digit"),
        ],
    )
    def test_lone_angle_bracket_lines_are_not_block_openers(
        self, tmp_path, indented,
    ):
        """r15 C：单独的 `<`、`<>`、`< `、`<1`（缩进）不是块的开头行——
        `_is_block_opener` 的 `<` 分支要求第二个字符是字母或 `!?/`，这几
        种剥掉缩进后都不满足，照普通缩进行跳过，其后的字段行照常识别。
        （顶格的 `<` 是“第 0 列的其它内容”，终止列表，不在本条。）"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            f"{indented}\n"
            "- **human_gate**：false\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.human_gate is False
        assert t.issues == ()
        assert t.tail_field_lines == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("T|")
        got = R._card_header_lines(
            "### T: x (P1)\n- **状态**：ready\n"
            f"{indented}\n- **human_gate**：false\n",
            has_title=True,
        )
        assert [i for i, _ in got] == [1, 3]


# ────────────────────────────────────────────────────────────────────
# r12 A3.3 — 字段样子的行矩阵
# ────────────────────────────────────────────────────────────────────

# 卡片的真实字段（legal，不带其它诊断）
MATRIX_FIELDS = {
    "ready": ["- **状态**：ready", "- **human_gate**：false"],
    "in_progress": [
        "- **状态**：in_progress — claimed X",
        "- **human_gate**：false",
    ],
    "proposed": ["- **状态**：proposed — 草稿", "- **human_gate**：false"],
    "blocked_auto": [
        "- **状态**：blocked-auto — 等待 D",
        "- **human_gate**：false",
        "- **depends_on**：D",
        "- **auto_release**：true",
    ],
    "blocked_human": [
        "- **状态**：blocked-human — NEEDS_HUMAN",
        "- **human_gate**：true",
    ],
    "done": ["- **状态**：done — commit abc", "- **human_gate**：false"],
}
MATRIX_POSITIONS = (
    "para", "fence", "html", "quote", "table", "empty_item",
    "indented_fence", "tail_header", "tail_sep",
)
MATRIX_NAMES = ("状态", "status", "depends_on", "auto_release", "human_gate")
MATRIX_NAME_MAP = {
    "状态": "status",
    "status": "status",
    "depends_on": "depends_on",
    "auto_release": "auto_release",
    "human_gate": "human_gate",
}
MATRIX_VALUES = {
    "状态": "done",
    "status": "done",
    "depends_on": "X",
    "auto_release": "true",
    "human_gate": "true",
}


def _matrix_body(status_key: str, position: str, stray_line: str) -> str:
    lines = list(MATRIX_FIELDS[status_key])
    if position == "para":
        lines += ["一段说明。", stray_line]
    elif position == "fence":
        lines += ["```", stray_line, "```"]
    elif position == "html":
        lines += ["<!-- 说明 -->", stray_line]
    elif position == "quote":
        lines += ["> 说明", stray_line]
    elif position == "table":
        lines += ["| a | b |", "|---|---|", stray_line]
    elif position == "empty_item":
        lines += ["-", stray_line]
    elif position == "indented_fence":
        lines += ["  ```", stray_line, "  ```"]
    elif position == "tail_header":
        lines += ["#### 备注", stray_line]
    elif position == "tail_sep":
        lines += ["---", stray_line]
    else:  # pragma: no cover
        raise AssertionError(position)
    return "\n".join(lines) + "\n"


class TestStrayFieldLineMatrix:
    @pytest.mark.parametrize("status_key", list(MATRIX_FIELDS))
    @pytest.mark.parametrize("position", MATRIX_POSITIONS)
    @pytest.mark.parametrize("field_name", MATRIX_NAMES)
    def test_stray_matrix(self, tmp_path, field_name, position, status_key):
        """字段名 × 位置 × 卡片状态：卡片段落里一律 stray_field_line；附属
        文字里只有 done 卡的非 human_gate 字段进 tail_field_lines（只提
        示），其余组合全部记 stray_field_line 且无 tail。"""
        mapped = MATRIX_NAME_MAP[field_name]
        stray_line = f"- **{field_name}**：{MATRIX_VALUES[field_name]}"
        body = _matrix_body(status_key, position, stray_line)
        # 矩阵卡是任务池里的最后一张卡：附属文字一直延伸到文件末尾
        _write(tmp_path, pool(raw_card("T", body)))
        t = _by_id(tmp_path)["T"]
        in_section = position not in ("tail_header", "tail_sep")
        expect_tail = (
            (not in_section) and status_key == "done"
            and mapped != "human_gate"
        )
        if expect_tail:
            assert t.issues == (), (field_name, position, status_key)
            assert t.tail_field_lines == (mapped,), (
                field_name, position, status_key)
        else:
            assert t.issues == ("stray_field_line",), (
                field_name, position, status_key)
            assert t.tail_field_lines == (), (
                field_name, position, status_key)


# ────────────────────────────────────────────────────────────────────
# r12 A3.4 — 三个放行方向各自的行为
# ────────────────────────────────────────────────────────────────────

class TestStrayDirectionBehaviors:
    def test_depends_on_after_paragraph_blocks_claim(self, tmp_path):
        """ready + false 卡，depends_on 写在一行段落之后：行不被读取
        （depends_on 仍为空），但记 stray 诊断 → claim 退出码 1，不领取。"""
        text = pool(
            card("X", status="in_progress — claimed RUN-1", gate=False),
            raw_card("T", (
                "- **状态**：ready\n"
                "- **human_gate**：false\n"
                "设计说明一行。\n"
                "- **depends_on**：X\n"
            )),
        )
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.depends_on == []
        assert t.issues == ("stray_field_line",)
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "T|" not in claim.stdout
        assert "METADATA_INVALID T" in claim.stderr
        assert "stray_field_line" in claim.stderr

    def test_appended_human_gate_true_never_grants_or_revokes(self, tmp_path):
        """ready + false 卡，卡末（段落之后）追加 human_gate：true——不被
        读取（真字段仍是 false），但记 stray 诊断：claim 不领取；
        write-status 写 done 退出码 0（写入协议只认开头列表里的那行
        false）；写完后卡带诊断，不进 done_ids，不能当 release 依据。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "补充说明。\n"
            "- **human_gate**：true\n"
        )))
        f = _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is False
        assert t.issues == ("stray_field_line",)
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "T|" not in claim.stdout
        rc = R.main(["write-status", "--tasks-file", str(f),
                     "--task-id", "T", "--status", "done -- commit abc"])
        assert rc == 0
        after_text = f.read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc" in after_text
        assert "- **human_gate**：true" in after_text
        tasks = R.parse_tasks(after_text)
        by_id = {x.task_id: x for x in tasks}
        assert by_id["T"].status_kind == "done"
        assert by_id["T"].human_gate is False
        assert "T" not in R.collect_done_ids(tasks)
        release = _resolver(tmp_path, "release", "--task-id", "T")
        assert release.returncode == 1
        assert "metadata_invalid:stray_field_line" in release.stderr

    def test_appended_status_line_does_not_change_kind(self, tmp_path):
        """ready + false 卡，卡末追加 `- **状态**：blocked-human`：不被
        读取（kind 仍是 ready），claim 不领取（带 stray 诊断退出码 1）。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "补充说明。\n"
            "- **状态**：blocked-human\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.issues == ("stray_field_line",)
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "T|" not in claim.stdout

    def test_stray_status_in_section_keeps_done_out_of_done_ids(
        self, tmp_path,
    ):
        """done + false 卡，卡片段落里追加一行 `- **状态**：done`：不在
        collect_done_ids 里，依赖它的下游卡不被领取（闭包诊断阻断）。"""
        text = pool(
            raw_card("D", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "归档说明。\n"
                "- **状态**：done\n"
            )),
            card("DOWN", status="ready", gate=False, deps=["D"]),
        )
        _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["D"].status_kind == "done"
        assert by_id["D"].issues == ("stray_field_line",)
        assert by_id["D"].tail_field_lines == ()
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "DOWN|" not in claim.stdout
        assert "METADATA_INVALID D" in claim.stderr

    def test_done_card_tail_history_fields_stay_usable(self, tmp_path):
        """done + false 卡，附属文字（#### 历史说明：OLD-1 之后）有完整
        字段行：进 tail_field_lines（只提示），卡照常当依赖：下游可领取、
        release 以它为依据退出码 0；claim stderr 有 WARN tail_field_lines
        行，dry-run 新小节列出它和三个字段名。"""
        text = pool(
            raw_card("D", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD-1\n"
                "- **状态**：done\n"
                "- **depends_on**：A\n"
                "- **auto_release**：true\n"
            )),
            card("DOWN", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=True),
        )
        f = _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["D"].tail_field_lines == (
            "status", "depends_on", "auto_release")
        assert by_id["D"].issues == ()
        assert "D" in R.collect_done_ids(_parsed(tmp_path))
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("DOWN|")
        # r15 A1：逐行相等——`card fields): D` 是 `): DOWN` 的前缀，子串
        # 断言在 WARN 列错卡时仍然成立。
        warn_lines = [ln for ln in claim.stderr.splitlines()
                      if ln.startswith("[AUTO-007] WARN tail_field_lines")]
        assert warn_lines == [
            "[AUTO-007] WARN tail_field_lines (done cards; history, not "
            "card fields): D"
        ]
        release = _resolver(tmp_path, "release", "--task-id", "D")
        assert release.returncode == 0, release.stderr
        assert "RELEASED DOWN -> ready" in release.stdout
        dry = _resolver(tmp_path, "dry-run")
        section = dry.stdout.split(
            "## Done cards with field-looking lines after the card section",
            1,
        )[1]
        assert "`D` [status,depends_on,auto_release]" in section

    def test_done_card_tail_human_gate_is_diagnosed(self, tmp_path):
        """done + false 卡，附属文字里有 `- **human_gate**：true`：唯一能
        收回权限的字段不留口子 → stray 诊断、不在 done_ids、release 被拒。"""
        text = pool(
            raw_card("D", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD-2\n"
                "- **human_gate**：true\n"
            )),
            card("DOWN", status="ready", gate=False, deps=["D"]),
        )
        f = _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["D"].issues == ("stray_field_line",)
        assert by_id["D"].tail_field_lines == ()
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))
        release = _resolver(tmp_path, "release", "--task-id", "D")
        assert release.returncode == 1
        assert "metadata_invalid:stray_field_line" in release.stderr
        assert f.read_text(encoding="utf-8") == text

    def test_status_line_after_paragraph_is_unknown_and_diagnosed(
        self, tmp_path,
    ):
        """状态行本身写在段落之后的卡：状态 unknown、字段缺失、
        stray_field_line，dry-run 的 Metadata-invalid 小节点名。"""
        text = pool(raw_card("T", (
            "说明段。\n"
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "unknown"
        assert t.human_gate is None
        assert t.issues == ("stray_field_line",)
        dry = _resolver(tmp_path, "dry-run")
        invalid = dry.stdout.split(
            "## Metadata-invalid cards", 1)[1].split("##", 1)[0]
        assert "`T` [stray_field_line]" in invalid

    def test_claim_warn_lists_exactly_the_done_cards_with_tail_lines(
        self, tmp_path,
    ):
        """r15 A2：WARN tail_field_lines 行按文档顺序只列带附属文字的
        done 卡（D1、D2），不夹带 ready/proposed/无附属文字的卡，且恰好
        一行、整行相等。"""
        text = pool(
            raw_card("D1", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD-1\n"
                "- **状态**：done\n"
            )),
            card("R1", status="ready", gate=False),
            raw_card("D2", (
                "- **状态**：done — commit def\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD-2\n"
                "- **depends_on**：A\n"
            )),
            card("P1", status="proposed — draft", gate=False),
            card("D3", status="done — commit ghi", gate=False),
        )
        _write(tmp_path, text)
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("R1|")
        warn_lines = [ln for ln in claim.stderr.splitlines()
                      if ln.startswith("[AUTO-007] WARN tail_field_lines")]
        assert warn_lines == [
            "[AUTO-007] WARN tail_field_lines (done cards; history, not "
            "card fields): D1, D2"
        ]

    def test_tail_field_names_recorded_once_in_first_seen_order(self, tmp_path):
        """r15 B1：done 卡附属文字里重复的字段名只记一次，按第一次出现
        的顺序（含 `**depends_on**：B` 这种顶格粗体写法，名字同样归一为
        depends_on）；卡无诊断，dry-run 小节整行相等。"""
        text = pool(raw_card("D", (
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n"
            "\n"
            "#### 历史说明：OLD-1\n"
            "- **状态**：done\n"
            "- **状态**：done\n"
            "\n"
            "#### 历史说明：OLD-2\n"
            "- **depends_on**：A\n"
            "**depends_on**：B\n"
            "- **auto_release**：true\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["D"]
        assert t.issues == ()
        assert t.tail_field_lines == ("status", "depends_on", "auto_release")
        dry = _resolver(tmp_path, "dry-run")
        tail_lines = [ln for ln in dry.stdout.splitlines()
                      if ln.startswith("- `D` [")]
        assert tail_lines == ["- `D` [status,depends_on,auto_release]"]

    def test_done_card_tail_upper_case_gate_is_diagnosed(self, tmp_path):
        """r15 B2：附属文字里的 `- **HUMAN_GATE**：true` 与小写同判——
        字段样子正则不分大小写，唯一能收回权限的字段不留口子。"""
        text = pool(
            raw_card("D", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD-2\n"
                "- **HUMAN_GATE**：true\n"
            )),
            card("DOWN", status="ready", gate=False, deps=["D"]),
        )
        f = _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["D"].issues == ("stray_field_line",)
        assert by_id["D"].tail_field_lines == ()
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))
        release = _resolver(tmp_path, "release", "--task-id", "D")
        assert release.returncode == 1
        assert "metadata_invalid:stray_field_line" in release.stderr
        assert f.read_text(encoding="utf-8") == text

    def test_done_card_tail_upper_case_status_is_history(self, tmp_path):
        """r15 B3：附属文字里的 `- **STATUS**：done` 名字归一为小写
        status，照常进 tail_field_lines（历史，只提示），卡仍可用。"""
        text = pool(raw_card("D", (
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n"
            "\n"
            "#### 历史说明：OLD-3\n"
            "- **STATUS**：done\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["D"]
        assert t.issues == ()
        assert t.tail_field_lines == ("status",)
        assert "D" in R.collect_done_ids(_parsed(tmp_path))


# ────────────────────────────────────────────────────────────────────
# r12 A3.5 — 写法的变体（两个位置）与正向对照
# ────────────────────────────────────────────────────────────────────

STRAY_VARIANTS = [
    pytest.param("  - **depends_on**：X", id="indent-two-spaces"),
    pytest.param("\t- **depends_on**：X", id="indent-tab"),
    pytest.param("* **depends_on**：X", id="star-bullet"),
    pytest.param("+ **depends_on**：X", id="plus-bullet"),
    pytest.param("-**depends_on**：X", id="no-space-after-marker"),
    pytest.param("1. **depends_on**：X", id="number-dot"),
    pytest.param("1) **depends_on**：X", id="number-paren"),
    pytest.param("- depends_on：X", id="not-bold"),
    pytest.param("- **depends_on** X", id="no-separator"),
    pytest.param("- **depends_on**", id="name-only"),
    pytest.param("- **状态**（历史）：done", id="name-with-parenthetical"),
    pytest.param("- **状态**(历史)：done", id="name-with-ascii-parenthetical"),
    pytest.param("**depends_on**：X", id="bold-name-no-list-marker"),
]

# r13 C：混合大小写的规范字段行——只在段落之后的位置钉 _STRAY_FIELD_RE
# 的 IGNORECASE；开头列表之内它们是真实字段（r9 D6 / r12 更正三），由
# test_mixed_case_canonical_line_in_leading_list_is_a_real_field 钉住，
# 不进上面这组。
MIXED_CASE_CANONICAL = [
    pytest.param("- **Status**：done", id="status-mixed-case"),
    pytest.param("- **HUMAN_GATE**：true", id="gate-upper-case"),
]

# r15 D2：分隔符本来就认半角冒号与逗号——这些写法在开头列表之内是规范
# 字段行（走正常的字段逻辑），不是近似写法，不进开头列表之内的那组；
# 只在段落之后的位置钉 stray_field_line。
CANONICAL_OTHER_SEPARATORS = [
    pytest.param("- **状态**: done", id="status-ascii-colon"),
    pytest.param("- **status**: done", id="status-ascii-colon-latin"),
    pytest.param("- **depends_on**: X", id="deps-ascii-colon"),
    pytest.param("- **auto_release**, true", id="release-comma"),
    pytest.param("- **human_gate**: true", id="gate-ascii-colon"),
    pytest.param("- **human_gate**,false", id="gate-comma-no-space"),
]


class TestStrayLineVariants:
    @pytest.mark.parametrize(
        "line",
        STRAY_VARIANTS + MIXED_CASE_CANONICAL + CANONICAL_OTHER_SEPARATORS,
    )
    def test_variant_after_paragraph_is_stray(self, tmp_path, line):
        """位置 (a)：近似写法写在一行段落之后（开头列表之外）→ 记
        stray_field_line，依赖值不被读取。混合大小写的两条规范字段行
        （MIXED_CASE_CANONICAL）只测这个位置：字段名不分大小写（r9 D6），
        它们在开头列表之内匹配规范字段正则、是真实字段而非近似写法
        （由 test_mixed_case_canonical_line_in_leading_list_is_a_real_field
        钉住），只有落在开头列表之外时才是字段样子的行。分隔符变体
        （CANONICAL_OTHER_SEPARATORS）同理：分隔符本来就认半角冒号与逗
        号，在开头列表之内是规范字段行，只有段落之后才是字段样子的行。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "一段说明。\n"
            f"{line}\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == ("stray_field_line",), line
        assert t.tail_field_lines == ()
        assert t.depends_on == []

    @pytest.mark.parametrize("line", STRAY_VARIANTS)
    def test_variant_inside_leading_list_is_stray(self, tmp_path, line):
        """位置 (b)：近似写法插在开头列表之内（状态行与字段行之间）。
        不是 `- ` 列表项的写法（星号、加号、不留空格、数字编号）会终止
        开头列表，其后规范字段行也成了字段样子的行；是列表项但不匹配规
        范字段正则的写法（没加粗、没有分隔符、只有字段名、字段名后带括
        号）是列表之内的近似写法——两种都记 stray_field_line，卡不可领
        取（字段值不要求）。混合大小写的规范字段行不在本组：它们在开头
        列表之内是真实字段，见
        test_mixed_case_canonical_line_in_leading_list_is_a_real_field。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            f"{line}\n"
            "- **human_gate**：false\n"
            "- **depends_on**：D\n"
            "- **auto_release**：true\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == ("stray_field_line",), line
        ok, reason = R.is_claimable(t, set())
        assert not ok, line
        assert reason == "metadata_invalid:stray_field_line", line
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "T|" not in claim.stdout

    @pytest.mark.parametrize(
        "extra_line, expected_issue",
        [
            pytest.param("- **Status**：done", "status_duplicate",
                         id="status-mixed-case"),
            pytest.param("- **HUMAN_GATE**：true", "human_gate_conflict",
                         id="gate-upper-case"),
        ],
    )
    def test_mixed_case_canonical_line_in_leading_list_is_a_real_field(
        self, tmp_path, extra_line, expected_issue,
    ):
        """r13 C（与说明的差异，如实钉住）：字段名不分大小写是 r9 D6 钉住
        的既有行为——开头列表之内的混合大小写字段行匹配规范字段正则
        （带 IGNORECASE），按 r12 第三处更正的跳过条件走正常的字段逻辑
        （status 重复 / ready+true 冲突），不是字段样子的行、不记
        stray_field_line。r13 C 要钉的 _STRAY_FIELD_RE 的 IGNORECASE 缺口
        由段落之后位置的两条参数钉住。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            f"{extra_line}\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert expected_issue in t.issues, extra_line
        assert "stray_field_line" not in t.issues
        assert t.tail_field_lines == ()

    def test_in_list_line_with_a_canonical_name_later_is_stray(self, tmp_path):
        """r15 D3：行首是粗体字段名、后面是空白（不是规范分隔符）的近似
        写法——即使同一行后面还带着一段规范的 `**状态**：`——仍是开头列
        表之内的字段样子的行，记 stray_field_line，不被读取。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "- **depends_on** 说明见 **状态**：ready\n"
            "- **human_gate**：false\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == ("stray_field_line",)
        assert t.depends_on == []
        assert t.status_kind == "ready"
        assert t.human_gate is False
        assert t.tail_field_lines == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "T|" not in claim.stdout

    @pytest.mark.parametrize(
        "body_lines",
        [
            pytest.param(("- **状态**：ready",), id="status"),
            pytest.param(
                ("- **状态** : ready",), id="status-space-before-colon"),
            pytest.param(
                ("- **状态**：ready", "- **human_gate**：false"), id="gate"),
            pytest.param(
                ("- **状态**：ready", "- **Human_Gate**：false"),
                id="gate-mixed-case",
            ),
            pytest.param(
                ("- **状态**：ready", "- **depends_on**：D"), id="deps"),
            pytest.param(
                ("- **状态**：ready", "- **DEPENDS_ON**：D"), id="deps-upper"),
            pytest.param(
                ("- **状态**：ready", "- **auto_release**：true"), id="release"),
            pytest.param(
                ("- **状态**：ready", "-  **auto_release**：false"),
                id="release-two-spaces",
            ),
        ],
    )
    def test_canonical_field_lines_in_leading_list_are_not_stray(
        self, tmp_path, body_lines,
    ):
        """正向对照：开头列表里的规范字段行（含字段名大小写混写、`- ` 后
        两个空格、冒号前带空白）走正常的字段逻辑，永远不会被当成字段样
        子的行。"""
        text = pool(raw_card("T", "\n".join(body_lines) + "\n"))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == ()
        assert t.tail_field_lines == ()


# ────────────────────────────────────────────────────────────────────
# r12 A3.6 — 不该被当成字段样子的行
# ────────────────────────────────────────────────────────────────────

NOT_FIELD_LINES = [
    pytest.param("- **状态机**设计：见文档", id="status-machine"),
    pytest.param("- **status_code**：x", id="status-code"),
    pytest.param("- **状态说明**：略", id="status-note"),
    pytest.param("- **human_gate**字段必须显式", id="gate-prose-suffix"),
    pytest.param("> - **状态**：done", id="quote-line"),
    pytest.param("| - **状态** | done |", id="table-row"),
    pytest.param("说明：把 **human_gate** 改成 true", id="sentence-colon"),
    pytest.param("- 把 human_gate 改成 true", id="bullet-prose"),
    pytest.param("状态：见上文", id="prose-name-only"),
    pytest.param("status = task.status_kind", id="code-line"),
]


class TestNotFieldLookingLines:
    @pytest.mark.parametrize("line", NOT_FIELD_LINES)
    def test_non_field_lines_are_not_diagnosed(self, tmp_path, line):
        """近似但不匹配字段样子正则的行：无诊断、无 tail，卡照常可领取。"""
        text = pool(raw_card("T", (
            "- **状态**：ready\n"
            "- **human_gate**：false\n"
            "一段说明。\n"
            f"{line}\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == (), line
        assert t.tail_field_lines == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, (line, claim.stderr)
        assert claim.stdout.startswith("T|")


# ────────────────────────────────────────────────────────────────────
# r12 A3.7 — 归属与检查范围的终点
# ────────────────────────────────────────────────────────────────────

class TestStrayRegionAttribution:
    def test_tail_after_deep_header_belongs_to_card_a_only(self, tmp_path):
        """卡 A（done）的 #### 之后有 `- **状态**：done`，紧跟字段干净的
        ready 卡 B：A 的 tail_field_lines == ("status",)，B 无诊断、可领
        取；A 的 body 不含 #### 之后的内容。"""
        text = pool(
            raw_card("A", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
                "\n"
                "#### 历史说明：OLD\n"
                "- **状态**：done\n"
            )),
            card("B", status="ready", gate=False),
        )
        _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["A"].tail_field_lines == ("status",)
        assert by_id["A"].issues == ()
        assert "####" not in by_id["A"].body
        assert "历史说明" not in by_id["A"].body
        assert by_id["B"].issues == ()
        assert by_id["B"].tail_field_lines == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 0, claim.stderr
        assert claim.stdout.startswith("B|")

    def test_body_ends_at_separator_and_deep_header(self, tmp_path):
        """卡片段落的两个终止符：body 在 `---` 与 `####` 之前结束；之后的
        历史字段行算附属文字（done 卡 → tail_field_lines，卡仍可用）。"""
        text = pool(raw_card("A", (
            "- **状态**：done — commit abc\n"
            "- **human_gate**：false\n"
            "\n"
            "---\n"
            "#### 历史说明：OLD\n"
            "- **状态**：done\n"
        )))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["A"]
        assert t.issues == ()
        assert t.tail_field_lines == ("status",)
        assert "---" not in t.body
        assert "####" not in t.body
        assert "历史说明" not in t.body
        assert "A" in R.collect_done_ids(_parsed(tmp_path))

    @pytest.mark.parametrize(
        "middle",
        [
            pytest.param(["#### 备注"], id="deep-header"),
            pytest.param(["---"], id="separator"),
            pytest.param(["---", "## A. 章节"],
                         id="separator-then-section-header"),
            pytest.param(
                ["```", "## 示例", "### 备注", "### : 示例", "```"],
                id="fence-with-headers",
            ),
        ],
    )
    def test_region_extends_to_next_card_header_only(self, tmp_path, middle):
        """检查范围到下一张卡的标题行为止：`####`、`---`、`## ` 与围栏里
        的标题行都不是终点——其后的 `- **depends_on**：X` 仍是 T 的字段样
        子的行（记 stray_field_line，没有被截断成无诊断）。"""
        lines = [
            "- **状态**：ready",
            "- **human_gate**：false",
            *middle,
            "- **depends_on**：X",
        ]
        text = pool(raw_card("T", "\n".join(lines) + "\n"))
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.status_kind == "ready"
        assert t.human_gate is False
        assert t.depends_on == []
        assert t.issues == ("stray_field_line",)
        assert t.tail_field_lines == ()

    def test_region_stops_at_next_real_card(self, tmp_path):
        """紧挨着的下一张是真卡 U 时：depends_on 那行算在 T 的附属文字里
        （T 记 stray_field_line），U 的字段干净、不带诊断。"""
        text = pool(
            raw_card("T", (
                "- **状态**：ready\n"
                "- **human_gate**：false\n"
                "#### 备注\n"
                "- **depends_on**：X\n"
            )),
            raw_card("U", (
                "- **状态**：ready\n"
                "- **human_gate**：false\n"
            )),
        )
        _write(tmp_path, text)
        by_id = _by_id(tmp_path)
        assert by_id["T"].issues == ("stray_field_line",)
        assert by_id["T"].tail_field_lines == ()
        assert by_id["U"].issues == ()
        assert by_id["U"].tail_field_lines == ()
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "U|" not in claim.stdout

    def test_content_after_last_card_is_its_tail(self, tmp_path):
        """最后一张卡之后到文件末尾的内容（`---` 与 `## 说明` 之后）也算
        最后一张卡的附属文字。"""
        text = (
            "# 任务池\n\n"
            + raw_card("T", (
                "- **状态**：done — commit abc\n"
                "- **human_gate**：false\n"
            ))
            + "\n---\n\n## 说明\n\n历史记录：\n"
            + "- **状态**：done\n"
            + "- **depends_on**：A\n"
        )
        _write(tmp_path, text)
        t = _by_id(tmp_path)["T"]
        assert t.issues == ()
        assert t.tail_field_lines == ("status", "depends_on")
        assert "T" in R.collect_done_ids(_parsed(tmp_path))


# ────────────────────────────────────────────────────────────────────
# r12 C — 标题与定位正则里的空白不许跨行
# ────────────────────────────────────────────────────────────────────

class TestHeaderWhitespaceNoCrossLine:
    MALFORMED = [
        pytest.param("###\nT: x (P1)\n", id="marker-alone-then-title-line"),
        pytest.param("### T\n: x (P1)\n", id="id-newline-then-colon"),
        pytest.param("### T:\n标题\n", id="colon-newline-then-title"),
    ]

    def _pool_with(self, header_block: str) -> str:
        return (
            "# 任务池\n\n"
            + header_block
            + "- **优先级**：P1\n"
            + "- **状态**：ready\n"
            + "- **human_gate**：false\n"
        )

    @pytest.mark.parametrize("header_block", MALFORMED)
    def test_malformed_header_is_not_a_card_anywhere(
        self, tmp_path, header_block,
    ):
        """三种不成卡的畸形标题（空白跨行）：解析无卡；write-status 报
        task not found、退出码 1、文件不变；release 报 no such task；
        migrate 表格里没有它。"""
        text = self._pool_with(header_block)
        f = _write(tmp_path, text)
        assert R.parse_tasks(text) == []
        ws = _resolver(tmp_path, "write-status", "--task-id", "T",
                       "--status", "done -- commit abc")
        assert ws.returncode == 1
        assert "task T not found" in ws.stderr
        release = _resolver(tmp_path, "release", "--task-id", "T")
        assert release.returncode == 1
        assert "no such task" in release.stderr
        mig = _resolver(tmp_path, "migrate")
        assert mig.returncode == 0
        assert not any(
            ln.startswith("| T ") for ln in mig.stdout.splitlines()
        )
        assert f.read_text(encoding="utf-8") == text

    @pytest.mark.parametrize(
        "header",
        [
            pytest.param("### T: x (P1)", id="plain"),
            pytest.param("### T : x (P1)", id="space-before-colon"),
            pytest.param("###\tT:\tx (P1)", id="tabs"),
        ],
    )
    def test_valid_header_forms_still_parse(self, tmp_path, header):
        """正向：`### T: x`、`### T : x`、`###\\tT:\\tx` 照常是卡。"""
        text = (
            "# 任务池\n\n"
            + header + "\n"
            + "- **优先级**：P1\n"
            + "- **状态**：ready\n"
            + "- **human_gate**：false\n"
        )
        _write(tmp_path, text)
        tasks = R.parse_tasks(text)
        assert [t.task_id for t in tasks] == ["T"]
        assert tasks[0].status_kind == "ready"
        assert tasks[0].human_gate is False
        assert tasks[0].title == "x (P1)"

    @pytest.mark.parametrize(
        "header",
        [
            pytest.param("### T: \n", id="space-after-colon"),
            pytest.param("### T:\t\n", id="tab-after-colon"),
        ],
    )
    def test_whitespace_only_title_is_a_card_everywhere(self, tmp_path, header):
        """r15 F：冒号后只有空白（空格/制表符）再换行的标题行是一张卡，
        标题剥离后为空串；解析、write-status 三条路径一致——写入后标题
        行逐字节不变（含行尾空白）、状态行整行等于前缀加新状态，重解析
        为 done + 字段 false + 无诊断。"""
        text = (
            "# 任务池\n\n"
            + header
            + "- **优先级**：P1\n"
            + "- **状态**：ready\n"
            + "- **human_gate**：false\n"
        )
        f = _write(tmp_path, text)
        tasks = R.parse_tasks(text)
        assert [t.task_id for t in tasks] == ["T"]
        assert tasks[0].title == ""
        assert tasks[0].status_kind == "ready"
        assert tasks[0].human_gate is False
        assert tasks[0].issues == ()
        ws = _resolver(tmp_path, "write-status", "--task-id", "T",
                       "--status", "done -- commit abc")
        assert ws.returncode == 0, ws.stderr
        expected = text.replace(
            "- **状态**：ready", "- **状态**：done -- commit abc")
        after = f.read_text(encoding="utf-8")
        assert after == expected
        assert "- **状态**：done -- commit abc" in after.splitlines()
        tasks2 = R.parse_tasks(after)
        assert [t.task_id for t in tasks2] == ["T"]
        assert tasks2[0].status_kind == "done"
        assert tasks2[0].human_gate is False
        assert tasks2[0].issues == ()
