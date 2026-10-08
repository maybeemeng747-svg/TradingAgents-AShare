# [AUTO-007] dependency_aware_claim
"""Tests for scripts/task_dependency_resolver.py and its wiring into
``scripts/auto_dev_loop.sh``.

Covers the AUTO-007 acceptance fixtures:

  * dependency satisfied / unsatisfied
  * missing dependency (typo) — gating vs non-gating
  * circular dependencies
  * NEEDS_HUMAN / 战略暂停 / blocked-human — must NEVER auto-release
  * legacy tasks without ``depends_on`` / ``auto_release`` fields
  * HY-008 done → HY-009 becomes claimable (and not before)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))
import task_dependency_resolver as R  # noqa: E402

LOOP_SCRIPT = SCRIPTS_DIR / "auto_dev_loop.sh"
RESOLVER = SCRIPTS_DIR / "task_dependency_resolver.py"


# ────────────────────────────────────────────────────────────────────
# Fixtures / helpers
# ────────────────────────────────────────────────────────────────────

def _write(tmp_path: Path, body: str) -> Path:
    """Write TASKS.md content under tmp_path and return its path."""
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    f = docs / "TASKS.md"
    f.write_text(textwrap.dedent(body), encoding="utf-8")
    return f


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=False, **kw)


SIMPLE_DAG = """\
# 任务池

### PARENT-001: 父任务（P1）
- **优先级**：P1
- **状态**：ready
- **验证方式**：无

### CHILD-A: 子任务 A 依赖 PARENT（P2）
- **优先级**：P2
- **状态**：blocked
- **depends_on**：PARENT-001
- **auto_release**：true

### CHILD-B: 子任务 B 依赖 PARENT 且依赖 CHILD-A（P2）
- **优先级**：P2
- **状态**：blocked
- **depends_on**：PARENT-001, CHILD-A
- **auto_release**：true
"""


# ────────────────────────────────────────────────────────────────────
# 1. Parser
# ────────────────────────────────────────────────────────────────────

class TestParser:
    def test_extracts_machine_readable_depends_on(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：ready
            - **depends_on**：T-002, T-003
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        t = tasks[0]
        assert t.task_id == "T-001"
        assert t.depends_on == ["T-002", "T-003"]
        assert t.auto_release is True

    def test_depends_on_strips_trailing_markers(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：ready
            - **前置条件**：T-002 完成 ✓, T-003 完成
            - **depends_on**：T-002 ✓, T-003
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        # The legacy "前置条件" line is NOT used for depends_on — only the
        # explicit machine-readable field is. Trailing ✓ must be stripped.
        assert tasks[0].depends_on == ["T-002", "T-003"]

    def test_auto_release_false_default(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：blocked
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].auto_release is False
        assert tasks[0].depends_on == []

    def test_legacy_task_has_no_machine_fields(self, tmp_path):
        """Tasks written before AUTO-007 must parse cleanly."""
        f = _write(tmp_path, """\
            ### T-001: 老任务 (P1)
            - **优先级**：P1
            - **状态**：ready
            - **前置条件**：T-OLD 完成 ✓
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].depends_on == []
        assert tasks[0].auto_release is False
        assert tasks[0].status_kind == "ready"

    @pytest.mark.parametrize(
        "status, expected",
        [
            ("ready", "ready"),
            # 纯完成语说明（无阻塞/人工词）不影响 ready——轮 1 原始用例
            ("ready — 前置任务已由补修闭环", "ready"),
            ("done — commit abc123", "done"),
            ("done ✓", "done"),
            # [AUTO-009 轮 3] 自由文本完成词永不产生 done（结构化原则）
            ("闭环", "unknown"),
            ("已由 后续任务 闭环", "unknown"),
            ("已完成 ✓", "unknown"),
            ("in_progress — claimed X", "in_progress"),
            ("proposed", "proposed"),
            ("blocked — 等待 X", "blocked_auto"),
            ("blocked-auto — 等待 X", "blocked_auto"),
            ("blocked-human — NEEDS_HUMAN", "blocked_human"),
            ("blocked — NEEDS_HUMAN, see X", "blocked_human"),
            ("blocked — 战略暂停", "blocked_human"),
            ("blocked — 等待人工确认", "blocked_human"),
            ("blocked — 已由 后续任务 闭环", "blocked_auto"),
            ("blocked — 已由 SCORE-005A 跟进中，等待闭环", "blocked_auto"),
        ],
    )
    def test_status_classification(self, status, expected):
        assert R._classify_status(status) == expected

    def test_priority_inline_overrides_body(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: 标题（P0）
            - **优先级**：P2
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        # 优先级字段优先于标题内联
        assert tasks[0].priority == "P2"

    def test_priority_fallback_to_inline_title(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: 标题（P0）
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].priority == "P0"


# ────────────────────────────────────────────────────────────────────
# 2. Done detection
# ────────────────────────────────────────────────────────────────────

class TestDoneDetection:
    def test_done_via_status(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：done -- commit abc
            ### T-002: y (P1)
            - **状态**：ready
            - **depends_on**：T-001
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        done = R.collect_done_ids(tasks)
        assert "T-001" in done

    def test_done_via_title_checkmark(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: 已完成任务 ✓ (P1)
            - **状态**：done
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert "T-001" in R.collect_done_ids(tasks)

    def test_closure_wording_without_done_prefix_is_never_done(self, tmp_path):
        """[AUTO-009 轮 3 结构化原则] 无 done 前缀的完成词写法一律不进
        done_ids（自由文本永不产生依赖满足；需要人工把状态行改成
        显式 done）。"""
        f = _write(tmp_path, """\
            ### T-001: 任务 (P1)
            - **状态**：blocked — 已由 后续任务 闭环
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "blocked_auto"
        assert "T-001" not in R.collect_done_ids(tasks)

    def test_ready_with_closure_explanation_is_not_done(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: 待领取任务 (P0)
            - **状态**：ready — 前置任务已由补修闭环
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "ready"
        assert "T-001" not in R.collect_done_ids(tasks)


# ────────────────────────────────────────────────────────────────────
# 3. Missing deps + cycle detection
# ────────────────────────────────────────────────────────────────────

class TestMissingDeps:
    def test_finds_missing_dep(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：ready
            - **depends_on**：T-TYPO
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        missing = R.find_missing_deps(tasks)
        assert missing == {"T-001": ["T-TYPO"]}

    def test_missing_dep_on_non_gating_task_is_warning(self, tmp_path):
        """blocked-human task waiting on a ZCode deliverable must not
        block the whole batch."""
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：blocked-human — 等待 ZC-RS-001
            - **depends_on**：ZC-RS-001

            ### T-002: y (P1)
            - **状态**：ready
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)],
        )
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        # Should still pick the claimable task
        assert "T-002|" in result.stdout

    def test_missing_dep_on_gating_task_stops_batch(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：ready
            - **depends_on**：T-TYPO
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)],
        )
        assert result.returncode == 1
        assert "MISSING_DEP" in result.stderr
        assert "stopping batch" in result.stderr


class TestCycleDetection:
    def test_detects_simple_cycle(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：ready
            - **depends_on**：B
            ### B: b (P1)
            - **状态**：ready
            - **depends_on**：A
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        cycles = R.detect_cycles(tasks)
        assert cycles, "expected at least one cycle"

    def test_detects_self_cycle(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：ready
            - **depends_on**：A
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        cycles = R.detect_cycles(tasks)
        assert cycles

    def test_dag_has_no_cycle(self, tmp_path):
        f = _write(tmp_path, SIMPLE_DAG)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert R.detect_cycles(tasks) == []

    def test_cycle_on_gating_task_stops_batch(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：ready
            - **depends_on**：B
            ### B: b (P1)
            - **状态**：ready
            - **depends_on**：A
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)],
        )
        assert result.returncode == 1
        assert "CYCLE" in result.stderr

    def test_cycle_on_non_gating_task_is_warning(self, tmp_path):
        """A cycle between two blocked-human tasks should not stop the batch."""
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：blocked-human
            - **depends_on**：B
            ### B: b (P1)
            - **状态**：blocked-human
            - **depends_on**：A
            ### C: c (P1)
            - **状态**：ready
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)],
        )
        assert result.returncode == 0, result.stderr
        assert "WARN cycle" in result.stderr
        assert "C|" in result.stdout


# ────────────────────────────────────────────────────────────────────
# 4. Claimability matrix
# ────────────────────────────────────────────────────────────────────

class TestClaimability:
    def test_ready_no_deps_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready")
        ok, _ = R.is_claimable(t, set())
        assert ok

    def test_ready_with_satisfied_deps_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", depends_on=["A"])
        ok, _ = R.is_claimable(t, {"A"})
        assert ok

    def test_ready_with_unsatisfied_deps_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", depends_on=["A"])
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert "deps_not_satisfied" in reason

    def test_blocked_auto_with_release_and_satisfied_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked", status_kind="blocked_auto",
                   depends_on=["A"], auto_release=True)
        ok, _ = R.is_claimable(t, {"A"})
        assert ok

    def test_blocked_auto_without_auto_release_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked", status_kind="blocked_auto",
                   depends_on=["A"], auto_release=False)
        ok, reason = R.is_claimable(t, {"A"})
        assert not ok
        assert "auto_release" in reason

    def test_blocked_human_never_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked-human", status_kind="blocked_human",
                   depends_on=["A"], auto_release=True)
        ok, _ = R.is_claimable(t, {"A"})
        assert not ok

    def test_in_progress_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="in_progress", status_kind="in_progress")
        ok, _ = R.is_claimable(t, set())
        assert not ok

    def test_proposed_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="proposed", status_kind="proposed")
        ok, _ = R.is_claimable(t, set())
        assert not ok

    def test_done_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="done", status_kind="done")
        ok, _ = R.is_claimable(t, set())
        assert not ok


# ────────────────────────────────────────────────────────────────────
# 5. Ordering
# ────────────────────────────────────────────────────────────────────

class TestOrdering:
    def test_priority_before_document_order(self, tmp_path):
        f = _write(tmp_path, """\
            ### FIRST: a (P2)
            - **优先级**：P2
            - **状态**：ready

            ### SECOND: b (P1)
            - **优先级**：P1
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        ordered = R.order_candidates(tasks)
        # P1 must come first despite appearing later in the document
        assert ordered[0].task_id == "SECOND"
        assert ordered[1].task_id == "FIRST"

    def test_same_priority_keeps_document_order(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready

            ### B: b (P1)
            - **优先级**：P1
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        ordered = R.order_candidates(tasks)
        assert [t.task_id for t in ordered] == ["A", "B"]


# ────────────────────────────────────────────────────────────────────
# 6. Release — HY-008 done → HY-009 claimable
# ────────────────────────────────────────────────────────────────────

class TestRelease:
    HY_FIXTURE = """\
        # 任务池

        ### HY-008: 半年报端到端验收（P2）
        - **优先级**：P2
        - **状态**：ready
        - **depends_on**：

        ### HY-009: 半年报增量刷新与冲突审计（P2）
        - **优先级**：P2
        - **状态**：blocked — 等待 HY-008
        - **depends_on**：HY-008
        - **auto_release**：true
        """

    def test_hy009_not_claimable_when_hy008_pending(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        result = _run([sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)])
        assert result.returncode == 0
        assert "HY-008|" in result.stdout
        assert "HY-009|" not in result.stdout

    def test_hy009_claimable_after_hy008_done(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        # Mark HY-008 done first
        text = f.read_text(encoding="utf-8").replace(
            "### HY-008: 半年报端到端验收（P2）\n- **优先级**：P2\n- **状态**：ready",
            "### HY-008: 半年报端到端验收（P2）\n- **优先级**：P2\n- **状态**：done -- commit abc",
        )
        f.write_text(text, encoding="utf-8")
        result = _run([sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)])
        assert result.returncode == 0
        assert "HY-009|" in result.stdout

    def test_release_flips_blocked_to_ready_after_dep_done(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        before = f.read_text(encoding="utf-8")
        result = _run([
            sys.executable, str(RESOLVER), "release",
            "--tasks-file", str(f), "--task-id", "HY-008",
        ])
        assert result.returncode == 0, result.stderr
        after = f.read_text(encoding="utf-8")
        assert before != after, "TASKS.md must be modified by release"
        # HY-009 should now have status ready
        assert "状态**：ready" in after
        assert "RELEASED HY-009" in result.stdout

    def test_release_respects_auto_release_false(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            ### B: b (P1)
            - **状态**：blocked — 等待 A
            - **depends_on**：A
            - **auto_release**：false
            """)
        before = f.read_text(encoding="utf-8")
        result = _run([
            sys.executable, str(RESOLVER), "release",
            "--tasks-file", str(f), "--task-id", "A",
        ])
        assert result.returncode == 0
        after = f.read_text(encoding="utf-8")
        assert before == after, "must NOT release when auto_release=false"
        assert "no downstream tasks to release" in result.stdout

    def test_release_skips_needs_human(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            ### B: b (P1)
            - **状态**：blocked — NEEDS_HUMAN
            - **depends_on**：A
            - **auto_release**：true
            """)
        before = f.read_text(encoding="utf-8")
        _run([sys.executable, str(RESOLVER), "release",
              "--tasks-file", str(f), "--task-id", "A"])
        assert before == f.read_text(encoding="utf-8")

    def test_release_skips_strategic_pause(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            ### B: b (P1)
            - **状态**：blocked — 战略暂停
            - **depends_on**：A
            - **auto_release**：true
            """)
        before = f.read_text(encoding="utf-8")
        _run([sys.executable, str(RESOLVER), "release",
              "--tasks-file", str(f), "--task-id", "A"])
        assert before == f.read_text(encoding="utf-8")

    def test_release_does_not_touch_ready_or_inprogress(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            ### R: r (P1)
            - **状态**：ready
            ### I: i (P1)
            - **状态**：in_progress
            """)
        before = f.read_text(encoding="utf-8")
        _run([sys.executable, str(RESOLVER), "release",
              "--tasks-file", str(f), "--task-id", "A"])
        assert before == f.read_text(encoding="utf-8")

    def test_release_dry_run_does_not_modify(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        before = f.read_text(encoding="utf-8")
        result = _run([
            sys.executable, str(RESOLVER), "release",
            "--tasks-file", str(f), "--task-id", "HY-008", "--dry-run",
        ])
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")
        # Should still report what WOULD be released
        assert "HY-009" in result.stdout

    def test_release_counts_just_finished_task_as_done(self, tmp_path):
        """Even if the just-finished task's status line has not yet been
        rewritten by the shell, release must still treat it as done."""
        f = _write(tmp_path, self.HY_FIXTURE)
        # HY-008 is still 'ready' in the file (shell rewrites status AFTER
        # release). Pass --task-id HY-008 so the resolver counts it as done.
        result = _run([
            sys.executable, str(RESOLVER), "release",
            "--tasks-file", str(f), "--task-id", "HY-008",
        ])
        assert result.returncode == 0
        assert "RELEASED HY-009" in result.stdout


# ────────────────────────────────────────────────────────────────────
# 7. cmd_claim end-to-end
# ────────────────────────────────────────────────────────────────────

class TestCmdClaim:
    def test_picks_first_ready(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            - **验证方式**：`pytest tests/test_a.py -q`
            """)
        result = _run([sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)])
        assert result.returncode == 0
        assert result.stdout.strip() == "A|a (P1)|P1|pytest tests/test_a.py -q"

    def test_returns_none_when_empty(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            """)
        result = _run([sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)])
        assert result.returncode == 0
        assert result.stdout.strip() == "NONE|||"

    def test_skip_legacy_ready_with_unsatisfied_natural_language_dep(self, tmp_path):
        """AUTO-007 mandate: don't claim a ready task whose machine-readable
        depends_on is unsatisfied. Closes the legacy hole where downstream
        tasks were prematurely flipped to ready."""
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：in_progress
            ### B: b (P1)
            - **优先级**：P1
            - **状态**：ready
            - **depends_on**：A
            """)
        result = _run([sys.executable, str(RESOLVER), "claim", "--tasks-file", str(f)])
        assert result.returncode == 0
        # B is ready but A is not done, so nothing claimable
        assert result.stdout.strip() == "NONE|||"
        assert "B: skip" in result.stderr


# ────────────────────────────────────────────────────────────────────
# 8. cmd_dry_run — must never modify TASKS.md
# ────────────────────────────────────────────────────────────────────

class TestCmdDryRun:
    def test_does_not_modify_tasks_file(self, tmp_path):
        f = _write(tmp_path, SIMPLE_DAG)
        before = f.read_text(encoding="utf-8")
        result = _run([sys.executable, str(RESOLVER), "dry-run", "--tasks-file", str(f)])
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")

    def test_includes_all_sections(self, tmp_path):
        f = _write(tmp_path, SIMPLE_DAG)
        result = _run([sys.executable, str(RESOLVER), "dry-run", "--tasks-file", str(f)])
        assert "Claimable tasks" in result.stdout
        assert "blocked by dependencies" in result.stdout
        assert "Auto-release candidates" in result.stdout


# ────────────────────────────────────────────────────────────────────
# 9. Shell integration
# ────────────────────────────────────────────────────────────────────

class TestShellIntegration:
    def test_auto_dev_loop_shell_syntax(self):
        result = _run(["bash", "-n", str(LOOP_SCRIPT)])
        assert result.returncode == 0, result.stderr

    def test_resolver_invoked_when_present(self, tmp_path):
        """When task_dependency_resolver.py is present alongside the loop,
        AUTO-007 markers must appear in the output."""
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "docs").mkdir()
        shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
        shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
        (repo / "docs" / "TASKS.md").write_text(textwrap.dedent("""\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            """), encoding="utf-8")
        (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "i"],
            cwd=repo, check=True, capture_output=True,
        )
        result = _run(["bash", "scripts/auto_dev_loop.sh", "--dry-run"], cwd=repo)
        assert result.returncode == 0, result.stderr
        assert "AUTO-007" in result.stdout  # dependency report
        # dry-run prints "  Task ID:    A" not the raw ID|title payload
        assert "Task ID:    A" in result.stdout

    def test_dry_run_does_not_modify_tasks_file_with_resolver(self, tmp_path):
        """The dry-run report path must not touch TASKS.md."""
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "docs").mkdir()
        shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
        shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
        tasks_text = textwrap.dedent("""\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            """)
        (repo / "docs" / "TASKS.md").write_text(tasks_text, encoding="utf-8")
        (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "i"],
            cwd=repo, check=True, capture_output=True,
        )
        _run(["bash", "scripts/auto_dev_loop.sh", "--dry-run"], cwd=repo)
        assert (repo / "docs" / "TASKS.md").read_text(encoding="utf-8") == tasks_text

    def test_legacy_fallback_when_resolver_missing(self, tmp_path):
        """If the resolver script is missing, the loop must still run via
        the legacy fallback parser and emit the AUTO-007 warning."""
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "docs").mkdir()
        shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
        # NOTE: deliberately NOT copying task_dependency_resolver.py
        (repo / "docs" / "TASKS.md").write_text(textwrap.dedent("""\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            """), encoding="utf-8")
        (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "i"],
            cwd=repo, check=True, capture_output=True,
        )
        result = _run(["bash", "scripts/auto_dev_loop.sh", "--dry-run"], cwd=repo)
        assert result.returncode == 0, result.stderr
        assert "[AUTO-007] task_dependency_resolver.py missing" in result.stderr
        # legacy picker still found the task — dry-run prints "  Task ID:    A"
        assert "Task ID:    A" in result.stdout

    def test_lock_recovery_still_works_with_resolver(self, tmp_path):
        """Stale lock recovery is a fail-stop gate (AUTO-007 must not
        weaken it). End-to-end smoke with the resolver present."""
        import os
        import time
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "docs").mkdir()
        shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
        shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
        (repo / "docs" / "TASKS.md").write_text(textwrap.dedent("""\
            ### TEST-001: t (P1)
            - **状态**：in_progress — claimed TEST-001-20260629
            """), encoding="utf-8")
        (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "i"],
            cwd=repo, check=True, capture_output=True,
        )
        lock_dir = repo / ".auto_dev.lock"
        lock_dir.mkdir()
        old_time = time.strftime("%Y-%m-%d_%H:%M:%S", time.localtime(time.time() - 3600))
        (lock_dir / "owner").write_text(
            f"pid=999999\nstarted_at={old_time}\nrepo={repo}\ntask_id=TEST-001\n",
            encoding="utf-8",
        )
        result = _run(["bash", "scripts/auto_dev_loop.sh", "--dry-run"], cwd=repo)
        assert result.returncode == 0, result.stderr
        assert not lock_dir.exists(), "stale lock must be cleared"
        updated = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "ready" in updated


# ────────────────────────────────────────────────────────────────────
# 10. Static markers — AUTO-007 wiring must be present
# ────────────────────────────────────────────────────────────────────

class TestStaticMarkers:
    def test_resolver_has_auto007_marker(self):
        text = RESOLVER.read_text(encoding="utf-8")
        assert "# [AUTO-007] dependency_aware_claim" in text

    def test_loop_script_has_auto007_marker(self):
        text = LOOP_SCRIPT.read_text(encoding="utf-8")
        assert "# [AUTO-007] dependency_aware_claim" in text

    def test_loop_script_invokes_resolver_claim(self):
        text = LOOP_SCRIPT.read_text(encoding="utf-8")
        assert 'claim --tasks-file' in text

    def test_loop_script_invokes_resolver_release(self):
        text = LOOP_SCRIPT.read_text(encoding="utf-8")
        assert 'release \\' in text
        assert '--task-id' in text

    def test_loop_script_invokes_resolver_dry_run(self):
        text = LOOP_SCRIPT.read_text(encoding="utf-8")
        assert 'dry-run --tasks-file' in text


# ────────────────────────────────────────────────────────────────────
# 9. [AUTO-009] explicit_blocked_status_precedence（2026-10-02 审计 F10）
# ────────────────────────────────────────────────────────────────────

class TestExplicitBlockedStatusPrecedence:
    """显式阻塞语义必须优先于状态说明里的完成词（闭环/已由/✓）。

    F10 原始缺陷：父任务 "blocked-human — NEEDS_HUMAN，等待人工确认闭环"
    被误分类 done，下游 blocked-auto + auto_release=true 的子任务绕过
    人工确认被释放/领取。
    """

    F10_PARENT_MD = """\
        # 任务池

        ### PARENT-GATE: 人工门禁父任务（P1）
        - **优先级**：P1
        - **状态**：blocked-human — NEEDS_HUMAN，等待人工确认闭环

        ### CHILD-AUTO: 依赖人工门禁的下游（P2）
        - **优先级**：P2
        - **状态**：blocked-auto（等待 PARENT-GATE）
        - **depends_on**：PARENT-GATE
        - **auto_release**：true
        """

    def test_f10_parent_is_blocked_human_not_done(self, tmp_path):
        """复现原函数：人工阻塞父任务不得被判 done。"""
        f = _write(tmp_path, self.F10_PARENT_MD)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        by_id = {t.task_id: t for t in tasks}
        assert by_id["PARENT-GATE"].status_kind == "blocked_human"
        assert "PARENT-GATE" not in R.collect_done_ids(tasks)

    def test_f10_child_not_claimable(self, tmp_path):
        f = _write(tmp_path, self.F10_PARENT_MD)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        done = R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, done)
        assert task is None

    def test_f10_release_does_not_flip_child(self, tmp_path):
        """release 命令在人工阻塞父任务存在时不得释放下游。
        [轮 3] --task-id 传不存在的 ID（UNRELATED-DONE）→ REFUSE
        fail-stop（release 绝不把缺失依赖当 PASS）。"""
        f = _write(tmp_path, self.F10_PARENT_MD)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "UNRELATED-DONE"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "REFUSE release basis UNRELATED-DONE" in result.stderr
        text = f.read_text(encoding="utf-8")
        assert "- **状态**：blocked-auto（等待 PARENT-GATE）" in text
        assert "- **状态**：ready" not in text

    def test_blocked_auto_with_completion_words_stays_blocked(self, tmp_path):
        """blocked-auto 描述带完成词：仍为 blocked_auto，不得提前算
        done，只能按真实依赖释放。"""
        f = _write(tmp_path, """\
            ### DEP-REAL: 真实前置（P1）
            - **优先级**：P1
            - **状态**：in_progress — 进行中

            ### CHILD-WORDS: 描述带完成词的下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto — 依赖说明已由文档闭环 ✓
            - **depends_on**：DEP-REAL
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        child = tasks[1]
        assert child.status_kind == "blocked_auto"
        done = R.collect_done_ids(tasks)
        assert "CHILD-WORDS" not in done
        claimable, reason = R.is_claimable(child, done)
        assert not claimable
        assert reason.startswith("deps_not_satisfied")

    def test_blocked_auto_releases_only_when_real_dep_done(self, tmp_path):
        """真实前置 done 后，带完成词的 blocked-auto 才被释放。"""
        f = _write(tmp_path, """\
            ### DEP-REAL: 真实前置（P1）
            - **优先级**：P1
            - **状态**：done — commit abc

            ### CHILD-WORDS: 描述带完成词的下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto — 依赖说明已由文档闭环 ✓
            - **depends_on**：DEP-REAL
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "DEP-REAL"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD-WORDS" in result.stdout

    def test_title_completion_words_lose_to_explicit_human_gate(self, tmp_path):
        """标题完成词与显式人工阻塞冲突：阻塞语义获胜。"""
        f = _write(tmp_path, """\
            ### T-GATE: 已闭环任务 ✓ (P1)
            - **优先级**：P1
            - **状态**：blocked-human — 等待人工确认
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "blocked_human"
        assert "T-GATE" not in R.collect_done_ids(tasks)

    def test_normal_done_release_path_unaffected(self, tmp_path):
        """正常 done 父任务 + blocked-auto 子任务：既有放行行为不变。"""
        f = _write(tmp_path, """\
            ### PARENT-OK: 正常完成父任务（P1）
            - **优先级**：P1
            - **状态**：done — commit abc

            ### CHILD-OK: 正常下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-OK）
            - **depends_on**：PARENT-OK
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        done = R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, done)
        assert task is not None and task.task_id == "CHILD-OK"
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "PARENT-OK"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode == 0, result.stderr
        text = f.read_text(encoding="utf-8")
        assert "- **状态**：ready" in text

    def test_legacy_closure_style_without_human_gate_fail_closed(self):
        """[AUTO-009 轮 3] 无人工标记的历史完成写法不再兼容为 done：
        "blocked — 已由 X 闭环" → blocked_auto（fail-closed；确需完成
        必须人工改成显式 done 前缀）。"""
        assert R._classify_status("blocked — 已由 后续任务 闭环") == (
            "blocked_auto")

    def test_parsing_is_idempotent_on_blocked_forms(self, tmp_path):
        """重复解析同一内容结果一致（幂等）。"""
        f = _write(tmp_path, self.F10_PARENT_MD)
        text = f.read_text(encoding="utf-8")
        first = R.collect_done_ids(R.parse_tasks(text))
        second = R.collect_done_ids(R.parse_tasks(text))
        assert first == second
        kinds_first = [t.status_kind for t in R.parse_tasks(text)]
        kinds_second = [t.status_kind for t in R.parse_tasks(text)]
        assert kinds_first == kinds_second


class TestExplicitBlockedStatusPrecedenceRound2:
    """[AUTO-009 修复轮 2] GLM-5.3 独立复审 1×P1 + 2×P2 补修回归。

    - P1：blocked 分支完成词兼容收窄为 "已由 X 闭环"——"等待 X 闭环"
      等进行时写法不得判 done（曾提前放行下游）。
    - P2：ready 前缀 + 显式人工标记 → blocked_human（曾 fail-open 可领取）。
    - P2：release --task-id 对显式阻塞态任务拒绝作为释放依据。
    """

    def test_in_progress_closure_wording_is_not_done(self):
        """[修复轮 2 P1] "等待 X 闭环" 是进行时写法，不是完成。"""
        assert R._classify_status("等待 AUTO-X 闭环") == "blocked_auto"
        assert R._classify_status("blocked — 等待 SCORE-005A 闭环") == (
            "blocked_auto")
        assert R._classify_status("blocked，等 X 闭环后自动放行") == (
            "blocked_auto")
        assert R._classify_status("blocked — auto 等待 X 闭环") == (
            "blocked_auto")
        assert R._classify_status("blocked — 等待 X 完成 ✓") == "blocked_auto"

    def test_passive_completed_compat_removed_fail_closed(self):
        """[AUTO-009 轮 3] 轮 2 的"已由"被动完成兼容整体移除：
        任何含完成语的 blocked 状态都不产生 done（复审 P1：
        '已由 X 跟进中，等待闭环' 类进行时措辞曾借兼容判 done）。"""
        for status in (
            "blocked — 已由 后续任务 闭环",
            "blocked — 已由 SCORE-005A 跟进中，等待闭环",
            "blocked — 已由他人接手，等待闭环",
            "blocked — 已由 SCORE-005A 处理中",
            "blocked — 等待孟确认，此前部分已由 SCORE-005A 闭环",
            "blocked — 已由于 SCORE-005A 闭环",
        ):
            kind = R._classify_status(status)
            assert kind in ("blocked_auto", "blocked_human"), status
            assert kind != "done", status

    def test_in_progress_closure_wording_end_to_end_no_release(self, tmp_path):
        """端到端：前置 "等待 X 闭环" 不进 done_ids，下游不领取不释放。"""
        f = _write(tmp_path, """\
            ### CHILD-A: 进行中的前置（P1）
            - **优先级**：P1
            - **状态**：in_progress — claimed by Z

            ### PARENT-B: 等待前置闭环（P1）
            - **优先级**：P1
            - **状态**：等待 CHILD-A 闭环
            - **depends_on**：CHILD-A

            ### DOWN-C: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-B）
            - **depends_on**：PARENT-B
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        by_id = {t.task_id: t for t in tasks}
        assert by_id["PARENT-B"].status_kind == "blocked_auto"
        assert "PARENT-B" not in R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is None or task.task_id != "DOWN-C"
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "CHILD-A"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode == 0, result.stderr
        assert "RELEASED DOWN-C" not in result.stdout
        assert "- **状态**：blocked-auto（等待 PARENT-B）" in (
            f.read_text(encoding="utf-8"))

    def test_ready_prefix_with_human_marker_is_blocked(self):
        """[轮 2 P2 + 轮 3 收口] ready 前缀 + 显式人工标记 →
        blocked_human；软性人工/等待措辞 → unknown（矛盾元数据，
        均不可领取）。"""
        assert R._classify_status(
            "ready — blocked-human，等待孟确认后领取") == "blocked_human"
        assert R._classify_status("ready — NEEDS_HUMAN，等待人工") == (
            "blocked_human")
        for soft in (
            "ready — 人工确认后领取",
            "ready — 等待孟人工复核",
            "ready — 移交人工处理",
            "ready — 人工阻塞",
            "ready — blocked（人工）",
            "ready — 等待复核",
            "ready — 等待孟确认后领取",
        ):
            assert R._classify_status(soft) == "unknown", soft

    def test_ready_human_marker_not_claimable_end_to_end(self, tmp_path):
        f = _write(tmp_path, """\
            ### GATE-X: 人工门禁测试任务 (P1)
            - **优先级**：P1
            - **状态**：ready — blocked-human，等待孟确认后领取

            ### NORMAL-Y: 正常任务 (P2)
            - **优先级**：P2
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is not None and task.task_id == "NORMAL-Y"

    def test_done_prefix_with_human_words_stays_done(self):
        """done 前缀 + 人工词说明 = 合法完成写法（真实池存在），
        不得被翻成阻塞。"""
        assert R._classify_status(
            "done — NEEDS_HUMAN 拆分任务已由后续闭环") == "done"

    def test_release_refuses_blocked_human_as_release_basis(self, tmp_path):
        """[修复轮 2 P2] release --task-id 传入显式阻塞任务：拒绝并
        fail-stop，下游不得翻转。"""
        f = _write(tmp_path, """\
            ### PARENT-GATE: 人工阻塞父任务（P1）
            - **优先级**：P1
            - **状态**：blocked-human — NEEDS_HUMAN，等待人工确认闭环

            ### CHILD-AUTO: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-GATE）
            - **depends_on**：PARENT-GATE
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "PARENT-GATE"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "REFUSE release basis PARENT-GATE" in result.stderr
        assert "- **状态**：blocked-auto（等待 PARENT-GATE）" in (
            f.read_text(encoding="utf-8"))

    def test_release_refuses_blocked_auto_as_release_basis(self, tmp_path):
        f = _write(tmp_path, """\
            ### MID-BLOCK: 未完成前置（P1）
            - **优先级**：P1
            - **状态**：blocked-auto（等待别的任务）

            ### DOWN-D: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 MID-BLOCK）
            - **depends_on**：MID-BLOCK
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "MID-BLOCK"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "RELEASED DOWN-D" not in result.stdout

    def test_release_still_trusts_in_progress_claimed_task(self, tmp_path):
        """既有契约保持：刚领取（in_progress）、状态行未重写时
        release --task-id 仍计 done（既有用例钉死的场景）。"""
        f = _write(tmp_path, """\
            ### JUST-FINISHED: 刚完成的任务（P1）
            - **优先级**：P1
            - **状态**：in_progress — claimed by Z

            ### CHILD-OK: 正常下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 JUST-FINISHED）
            - **depends_on**：JUST-FINISHED
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "JUST-FINISHED"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD-OK" in result.stdout


class TestExplicitBlockedStatusPrecedenceRound3:
    """[AUTO-009 修复轮 3] GLM-5.3 轮 2 复审 1×P1 + 3×P2 补修回归。

    结构化原则：done 只认显式前缀；自由文本永不产生 done；ready 矛盾
    降级；release 信任层白名单（in_progress/done/ready）。
    """

    def test_handover_wording_with_yiyou_is_not_done_end_to_end(self, tmp_path):
        """[轮 3 P1] "已由 X 跟进中，等待闭环" 类移交措辞端到端不放行
        下游（轮 2 裸子串兼容曾被 '已由 SCORE-005A 跟进中' 绕过）。"""
        f = _write(tmp_path, """\
            ### PARENT-1: 移交中的父任务（P1）
            - **优先级**：P1
            - **状态**：blocked — 已由 SCORE-005A 跟进中，等待闭环

            ### CHILD-1: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-1）
            - **depends_on**：PARENT-1
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert "PARENT-1" not in R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is None

    def test_english_human_blocked_status_is_not_release_basis(self, tmp_path):
        """[轮 3 P2] 纯英文人工阻塞写法（分类 unknown）不得作为
        release 依据——轮 2 权衡"方向安全"仅对 claim 面成立。"""
        f = _write(tmp_path, """\
            ### GATE-3: English gated task (P1)
            - **优先级**：P1
            - **状态**：waiting for human approval

            ### CHILD-3: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 GATE-3）
            - **depends_on**：GATE-3
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "GATE-3"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "REFUSE release basis GATE-3" in result.stderr
        assert "- **状态**：blocked-auto（等待 GATE-3）" in (
            f.read_text(encoding="utf-8"))

    def test_proposed_task_is_not_release_basis(self, tmp_path):
        """[轮 3 P2] 草稿任务不得作为释放依据。"""
        f = _write(tmp_path, """\
            ### GATE-A: 草稿任务（P1）
            - **优先级**：P1
            - **状态**：proposed — draft

            ### CHILD-A: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 GATE-A）
            - **depends_on**：GATE-A
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "GATE-A"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "REFUSE release basis GATE-A" in result.stderr
        assert "- **状态**：blocked-auto（等待 GATE-A）" in (
            f.read_text(encoding="utf-8"))

    def test_ghost_task_id_is_not_release_basis(self, tmp_path):
        """[轮 3 P2] 不存在的 ID 不得作为释放依据（模块约束：
        Never treat a missing dependency as PASS）。"""
        f = _write(tmp_path, """\
            ### CHILD-5: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 GHOST-5）
            - **depends_on**：GHOST-5
            - **auto_release**：true
            """)
        result = _run(
            [sys.executable, str(RESOLVER), "release",
             "--tasks-file", str(f), "--task-id", "GHOST-5"],
            cwd=str(REPO_ROOT),
        )
        assert result.returncode != 0
        assert "no such task" in result.stderr
        assert "- **状态**：blocked-auto（等待 GHOST-5）" in (
            f.read_text(encoding="utf-8"))

    def test_release_whitelist_still_accepts_legacy_forms(self, tmp_path):
        """白名单保留合法形态：in_progress（刚领取）/done/ready 仍可
        作为释放依据（既有调用契约）。"""
        for status in ("in_progress — claimed by Z", "done — commit abc",
                       "ready"):
            f = _write(tmp_path, f"""\
                ### BASE: 基线任务（P1）
                - **优先级**：P1
                - **状态**：{status}

                ### CHILD-W: 下游（P2）
                - **优先级**：P2
                - **状态**：blocked-auto（等待 BASE）
                - **depends_on**：BASE
                - **auto_release**：true
                """)
            result = _run(
                [sys.executable, str(RESOLVER), "release",
                 "--tasks-file", str(f), "--task-id", "BASE"],
                cwd=str(REPO_ROOT),
            )
            assert result.returncode == 0, (status, result.stderr)
            assert "RELEASED CHILD-W" in result.stdout, status

    def test_natural_chinese_gating_wording_on_ready_never_claimable(
        self, tmp_path,
    ):
        """[轮 3 P2 收口] 自然中文人工门禁措辞挂在 ready 前缀：
        全部落 unknown，claim 不选中（轮 2 词表漏 "等待孟人工复核" 等）。"""
        f = _write(tmp_path, """\
            ### GATE-2: 人工门禁（P1）
            - **优先级**：P1
            - **状态**：ready — 等待孟人工复核

            ### NORMAL-2: 正常任务 (P2)
            - **优先级**：P2
            - **状态**：ready
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "unknown"
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is not None and task.task_id == "NORMAL-2"

    def test_free_text_done_words_never_satisfy_deps(self, tmp_path):
        """collect_done_ids 只认显式 done 前缀分类（自由文本兜底已移除）。"""
        f = _write(tmp_path, """\
            ### T-FREE: 自由文本完成词（P1）
            - **状态**：已由 后续任务 闭环 ✓
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "unknown"
        assert R.collect_done_ids(tasks) == set()
