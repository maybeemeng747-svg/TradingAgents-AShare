# [AUTO-007] dependency_aware_claim
# [AUTO-009] explicit_human_gate — fixtures updated for the ADR-008 field
# contract: every claimable / done-dependency / releasable card carries an
# explicit ``- **human_gate**：false`` line, human-gated cards carry ``true``,
# and bare ``blocked …`` statuses are rewritten to the explicit
# ``blocked-auto`` / ``blocked-human`` prefixes. Status prose never changes
# machine results — only the fields do.
"""Tests for scripts/task_dependency_resolver.py and its wiring into
``scripts/auto_dev_loop.sh``.

Covers the AUTO-007 acceptance fixtures plus the AUTO-009 ADR-008 contract:

  * dependency satisfied / unsatisfied
  * missing dependency (typo) — gating vs non-gating
  * circular dependencies
  * NEEDS_HUMAN / 战略暂停 / blocked-human — must NEVER auto-release
  * legacy tasks without ``depends_on`` / ``auto_release`` fields
  * HY-008 done → HY-009 becomes claimable (and not before)
  * human_gate true/missing cards are never claimable / done deps / basis
"""

from __future__ import annotations

import os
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


def _resolver(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    """Run the resolver CLI against docs/TASKS.md inside tmp_path."""
    return _run(
        [sys.executable, str(RESOLVER), *args, "--tasks-file",
         str(tmp_path / "docs" / "TASKS.md")],
    )


def _make_loop_repo(
    tmp_path: Path, tasks_text: str, with_resolver: bool = True,
    name: str = "repo",
):
    """[AUTO-009] Shell-integration fixture.

    Builds a tmp git repo with a copy of the loop script, a copy of the
    resolver (unless deliberately omitted), and an executable no-op
    ``scripts/primary_worktree_guard.sh`` stub. The subprocess HOME is
    pointed at ``tmp_path/<name>-home`` because the loop reads
    ``~/.openclaw/openclaw.json`` at startup — tests must never touch the
    real HOME.
    """
    repo = tmp_path / name
    (repo / "scripts").mkdir(parents=True)
    (repo / "docs").mkdir()
    shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
    if with_resolver:
        shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
    guard = repo / "scripts" / "primary_worktree_guard.sh"
    guard.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    guard.chmod(0o755)
    (repo / "docs" / "TASKS.md").write_text(
        textwrap.dedent(tasks_text), encoding="utf-8"
    )
    (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
    home = tmp_path / f"{name}-home"
    home.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-m", "i"],
        cwd=repo, check=True, capture_output=True,
    )
    return repo, home


def _run_loop(repo: Path, home: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["HOME"] = str(home)
    return subprocess.run(
        ["bash", "scripts/auto_dev_loop.sh", *args],
        capture_output=True, text=True, check=False, cwd=str(repo), env=env,
    )


SIMPLE_DAG = """\
# 任务池

### PARENT-001: 父任务（P1）
- **优先级**：P1
- **状态**：ready
- **human_gate**：false
- **验证方式**：无

### CHILD-A: 子任务 A 依赖 PARENT（P2）
- **优先级**：P2
- **状态**：blocked-auto — 等待 PARENT-001
- **human_gate**：false
- **depends_on**：PARENT-001
- **auto_release**：true

### CHILD-B: 子任务 B 依赖 PARENT 且依赖 CHILD-A（P2）
- **优先级**：P2
- **状态**：blocked-auto — 等待 PARENT-001, CHILD-A
- **human_gate**：false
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
            - **human_gate**：false
            - **depends_on**：T-002, T-003
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        t = tasks[0]
        assert t.task_id == "T-001"
        assert t.depends_on == ["T-002", "T-003"]
        assert t.auto_release is True
        assert t.human_gate is False
        assert t.issues == ()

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
            - **状态**：blocked-auto — 等待依赖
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
        assert tasks[0].human_gate is None
        assert tasks[0].issues == ()

    @pytest.mark.parametrize(
        "status, expected",
        [
            # ── bounded explicit prefix table (ADR-008, spec 1.1) ──
            ("done", "done"),
            ("done — commit abc123", "done"),
            ("done ✓", "done"),
            ("done, see x", "done"),
            ("done（2026-09-09 独立复审 PASS）", "done"),
            ("in_progress", "in_progress"),
            ("in_progress（claimed）", "in_progress"),
            ("in_progress — claimed X", "in_progress"),
            ("proposed", "proposed"),
            ("proposed — 草稿", "proposed"),
            ("ready", "ready"),
            ("READY", "ready"),
            # 前缀后的任何说明文字都不改变结果（文字不产生/不解除权限）
            ("ready — 前置任务已由补修闭环", "ready"),
            ("ready — NEEDS_HUMAN，等待人工", "ready"),
            ("blocked-auto", "blocked_auto"),
            ("blocked-auto — 等待 X", "blocked_auto"),
            ("blocked-auto（等待 X）", "blocked_auto"),
            ("blocked-human", "blocked_human"),
            ("blocked-human — NEEDS_HUMAN", "blocked_human"),
            ("blocked-human（等待人工确认）", "blocked_human"),
            # ── everything else → unknown (no prose vocabulary) ──
            ("", "unknown"),
            ("   ", "unknown"),
            ("doneish", "unknown"),
            ("done_x", "unknown"),
            ("done已由 后续任务 闭环", "unknown"),
            ("blocked-autoish", "unknown"),
            ("闭环", "unknown"),
            ("已由 后续任务 闭环", "unknown"),
            ("已完成 ✓", "unknown"),
            ("等待 X 闭环", "unknown"),
            ("blocked", "unknown"),
            ("blocked — 等待 X", "unknown"),
            ("blocked — NEEDS_HUMAN, see X", "unknown"),
            ("blocked — 战略暂停", "unknown"),
            ("blocked — 等待人工确认", "unknown"),
            ("blocked — 已由 后续任务 闭环", "unknown"),
            ("blocked — 已由 SCORE-005A 跟进中，等待闭环", "unknown"),
            ("waiting for human approval", "unknown"),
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
            - **human_gate**：false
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
            - **human_gate**：false
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert "T-001" in R.collect_done_ids(tasks)

    def test_done_without_human_gate_is_not_done(self, tmp_path):
        """[AUTO-009] 旧 done 缺字段：不进 done_ids（只读展示）。"""
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：done -- commit abc
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert "T-001" not in R.collect_done_ids(tasks)

    def test_done_with_true_gate_is_not_done(self, tmp_path):
        """[AUTO-009] done+true 冲突：诊断 + 不进 done_ids。"""
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：done -- commit abc
            - **human_gate**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].issues == ("human_gate_conflict",)
        assert "T-001" not in R.collect_done_ids(tasks)

    def test_closure_wording_without_done_prefix_is_never_done(self, tmp_path):
        """[AUTO-009] 有界前缀契约：无显式前缀的完成词写法一律 unknown，
        不进 done_ids（自由文本永不产生依赖满足）。"""
        f = _write(tmp_path, """\
            ### T-001: 任务 (P1)
            - **状态**：blocked — 已由 后续任务 闭环
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "unknown"
        assert "T-001" not in R.collect_done_ids(tasks)

    def test_ready_with_closure_explanation_is_not_done(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: 待领取任务 (P0)
            - **状态**：ready — 前置任务已由补修闭环
            - **human_gate**：false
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
            - **human_gate**：true
            - **depends_on**：ZC-RS-001

            ### T-002: y (P1)
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        # Should still pick the claimable task
        assert "T-002|" in result.stdout

    def test_missing_dep_on_gating_task_stops_batch(self, tmp_path):
        f = _write(tmp_path, """\
            ### T-001: x (P1)
            - **状态**：ready
            - **human_gate**：false
            - **depends_on**：T-TYPO
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "MISSING_DEP" in result.stderr
        assert "stopping batch" in result.stderr

    def test_missing_dep_on_gated_candidate_only_warns(self, tmp_path):
        """[AUTO-009] 人工持有的 gating 候选不当根：幽灵依赖只告警。"""
        f = _write(tmp_path, """\
            ### G: 人工持有的候选 (P1)
            - **状态**：blocked-auto — 等待人工
            - **human_gate**：true
            - **auto_release**：true
            - **depends_on**：GHOST-G

            ### OK: 健康候选 (P2)
            - **优先级**：P2
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert "OK|" in result.stdout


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
            - **human_gate**：false
            - **depends_on**：B
            ### B: b (P1)
            - **状态**：ready
            - **human_gate**：false
            - **depends_on**：A
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "CYCLE" in result.stderr

    def test_cycle_on_non_gating_task_is_warning(self, tmp_path):
        """A cycle between two blocked-human tasks should not stop the batch."""
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：blocked-human
            - **human_gate**：true
            - **depends_on**：B
            ### B: b (P1)
            - **状态**：blocked-human
            - **human_gate**：true
            - **depends_on**：A
            ### C: c (P1)
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN cycle" in result.stderr
        assert "C|" in result.stdout


# ────────────────────────────────────────────────────────────────────
# 4. Claimability matrix
# ────────────────────────────────────────────────────────────────────

class TestClaimability:
    def test_ready_no_deps_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", human_gate=False)
        ok, _ = R.is_claimable(t, set())
        assert ok

    def test_ready_with_satisfied_deps_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", depends_on=["A"],
                   human_gate=False)
        ok, _ = R.is_claimable(t, {"A"})
        assert ok

    def test_ready_with_unsatisfied_deps_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", depends_on=["A"],
                   human_gate=False)
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert "deps_not_satisfied" in reason

    def test_blocked_auto_with_release_and_satisfied_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked-auto", status_kind="blocked_auto",
                   depends_on=["A"], auto_release=True, human_gate=False)
        ok, _ = R.is_claimable(t, {"A"})
        assert ok

    def test_blocked_auto_without_auto_release_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked-auto", status_kind="blocked_auto",
                   depends_on=["A"], auto_release=False, human_gate=False)
        ok, reason = R.is_claimable(t, {"A"})
        assert not ok
        assert "auto_release" in reason

    def test_blocked_human_never_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="blocked-human", status_kind="blocked_human",
                   depends_on=["A"], auto_release=True, human_gate=True)
        ok, _ = R.is_claimable(t, {"A"})
        assert not ok

    def test_ready_with_true_gate_not_claimable(self):
        """[AUTO-009] ready+true → 冲突诊断优先，不可领取。"""
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready",
                   human_gate=True, issues=("human_gate_conflict",))
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:human_gate_conflict"

    def test_ready_with_missing_gate_not_claimable(self):
        """[AUTO-009] 缺失字段 fail-closed（不默认 false）。"""
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready")
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "human_gate_missing"

    def test_in_progress_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="in_progress", status_kind="in_progress",
                   human_gate=False)
        ok, _ = R.is_claimable(t, set())
        assert not ok

    def test_proposed_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="proposed", status_kind="proposed",
                   human_gate=False)
        ok, _ = R.is_claimable(t, set())
        assert not ok

    def test_done_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="done", status_kind="done", human_gate=False)
        ok, _ = R.is_claimable(t, set())
        assert not ok

    def test_metadata_invalid_not_claimable(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", human_gate=False,
                   issues=("depends_on_duplicate",))
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:depends_on_duplicate"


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
        - **human_gate**：false
        - **depends_on**：

        ### HY-009: 半年报增量刷新与冲突审计（P2）
        - **优先级**：P2
        - **状态**：blocked-auto — 等待 HY-008
        - **human_gate**：false
        - **depends_on**：HY-008
        - **auto_release**：true
        """

    def _mark_hy008_done(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        text = f.read_text(encoding="utf-8").replace(
            "### HY-008: 半年报端到端验收（P2）\n- **优先级**：P2\n- **状态**：ready",
            "### HY-008: 半年报端到端验收（P2）\n- **优先级**：P2\n- **状态**：done -- commit abc",
        )
        f.write_text(text, encoding="utf-8")
        return f

    def test_hy009_not_claimable_when_hy008_pending(self, tmp_path):
        f = _write(tmp_path, self.HY_FIXTURE)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert "HY-008|" in result.stdout
        assert "HY-009|" not in result.stdout

    def test_hy009_claimable_after_hy008_done(self, tmp_path):
        f = self._mark_hy008_done(tmp_path)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert "HY-009|" in result.stdout

    def test_release_flips_blocked_to_ready_after_dep_done(self, tmp_path):
        f = self._mark_hy008_done(tmp_path)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "HY-008")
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
            - **human_gate**：false
            ### B: b (P1)
            - **状态**：blocked-auto — 等待 A
            - **human_gate**：false
            - **depends_on**：A
            - **auto_release**：false
            """)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "A")
        assert result.returncode == 0
        after = f.read_text(encoding="utf-8")
        assert before == after, "must NOT release when auto_release=false"
        assert "no downstream tasks to release" in result.stdout

    def test_release_skips_needs_human(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            - **human_gate**：false
            ### B: b (P1)
            - **状态**：blocked-human — NEEDS_HUMAN
            - **human_gate**：true
            - **depends_on**：A
            - **auto_release**：true
            """)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "A")
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")
        # blocked-human cards are not release candidates at all
        assert "no downstream tasks to release" in result.stdout

    def test_release_skips_strategic_pause(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            - **human_gate**：false
            ### B: b (P1)
            - **状态**：blocked-human — 战略暂停
            - **human_gate**：true
            - **depends_on**：A
            - **auto_release**：true
            """)
        before = f.read_text(encoding="utf-8")
        _run_resolver = _resolver(tmp_path, "release", "--task-id", "A")
        assert _run_resolver.returncode == 0
        assert before == f.read_text(encoding="utf-8")

    def test_release_does_not_touch_ready_or_inprogress(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            - **human_gate**：false
            ### R: r (P1)
            - **状态**：ready
            - **human_gate**：false
            ### I: i (P1)
            - **状态**：in_progress
            - **human_gate**：false
            """)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "A")
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")

    def test_release_dry_run_does_not_modify(self, tmp_path):
        f = self._mark_hy008_done(tmp_path)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "HY-008", "--dry-run")
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")
        # Should still report what WOULD be released
        assert "HY-009" in result.stdout

    def test_release_refuses_ready_basis_even_if_just_finished(self, tmp_path):
        """[AUTO-009] ADR-008 删除隐式完成豁免：依据仍是 ready → 拒绝。"""
        f = _write(tmp_path, self.HY_FIXTURE)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "HY-008")
        assert result.returncode == 1
        assert before == f.read_text(encoding="utf-8")
        assert "RELEASED" not in result.stdout
        assert "REFUSE release basis HY-008" in result.stderr


# ────────────────────────────────────────────────────────────────────
# 7. cmd_claim end-to-end
# ────────────────────────────────────────────────────────────────────

class TestCmdClaim:
    def test_picks_first_ready(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false
            - **验证方式**：`pytest tests/test_a.py -q`
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.strip() == "A|a (P1)|P1|pytest tests/test_a.py -q"

    def test_returns_none_when_empty(self, tmp_path):
        f = _write(tmp_path, """\
            ### A: a (P1)
            - **状态**：done
            """)
        result = _resolver(tmp_path, "claim")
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
            - **human_gate**：false
            ### B: b (P1)
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false
            - **depends_on**：A
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        # B is ready but A is not done, so nothing claimable
        assert result.stdout.strip() == "NONE|||"
        assert "B: skip" in result.stderr

    def test_ready_missing_gate_skips_with_summary_warning(self, tmp_path):
        """[AUTO-009] ready+缺失 → 退出码 0、不领取，stderr 有 skip 与
        一行 WARN human_gate_missing 汇总。"""
        f = _write(tmp_path, """\
            ### G: 缺字段的旧卡 (P1)
            - **优先级**：P1
            - **状态**：ready
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.strip() == "NONE|||"
        assert "G: skip (human_gate_missing)" in result.stderr
        assert result.stderr.count("WARN human_gate_missing") == 1
        assert (
            "WARN human_gate_missing (not claimable, not usable as a done "
            "dependency): G" in result.stderr
        )

    def test_proposed_card_not_in_human_gate_missing_warning(self, tmp_path):
        """[AUTO-009] proposed 草稿不进 WARN human_gate_missing 行。"""
        f = _write(tmp_path, """\
            ### P: 草稿 (P1)
            - **优先级**：P1
            - **状态**：proposed — draft
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert "WARN human_gate_missing" not in result.stderr

    def test_ghost_dep_on_human_gated_external_dep_only_warns(self, tmp_path):
        """[AUTO-009] 幽灵依赖挂在 blocked-human+true 的外部依赖上：
        退出码 0、只有 WARN，健康候选照常领取（无关人工外部依赖不误伤）。"""
        f = _write(tmp_path, """\
            ### EXT: 人工阻塞的外部依赖 (P1)
            - **状态**：blocked-human — 等待 ZC 交付
            - **human_gate**：true
            - **depends_on**：ZC-GHOST

            ### HEALTHY: 健康候选 (P2)
            - **优先级**：P2
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert "HEALTHY|" in result.stdout


# ────────────────────────────────────────────────────────────────────
# 8. cmd_dry_run — must never modify TASKS.md
# ────────────────────────────────────────────────────────────────────

class TestCmdDryRun:
    def test_does_not_modify_tasks_file(self, tmp_path):
        f = _write(tmp_path, SIMPLE_DAG)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "dry-run")
        assert result.returncode == 0
        assert before == f.read_text(encoding="utf-8")

    def test_includes_all_sections(self, tmp_path):
        f = _write(tmp_path, SIMPLE_DAG)
        result = _resolver(tmp_path, "dry-run")
        assert "Claimable tasks" in result.stdout
        assert "blocked by dependencies" in result.stdout
        assert "Auto-release candidates" in result.stdout

    def test_reports_new_gate_sections(self, tmp_path):
        """[AUTO-009] dry-run 追加三节。"""
        f = _write(tmp_path, SIMPLE_DAG)
        result = _resolver(tmp_path, "dry-run")
        assert "## Blocking problems (claim / release would stop)" in result.stdout
        assert "## Metadata-invalid cards" in result.stdout
        assert (
            "## Cards without human_gate (read-only display; not claimable, "
            "not usable as a done dependency)" in result.stdout
        )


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
        repo, home = _make_loop_repo(tmp_path, """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _run_loop(repo, home, "--dry-run")
        assert result.returncode == 0, result.stderr
        assert "AUTO-007" in result.stdout  # dependency report
        # dry-run prints "  Task ID:    A" not the raw ID|title payload
        assert "Task ID:    A" in result.stdout

    def test_dry_run_does_not_modify_tasks_file_with_resolver(self, tmp_path):
        """The dry-run report path must not touch TASKS.md."""
        tasks_text = """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false
            """
        repo, home = _make_loop_repo(tmp_path, tasks_text)
        result = _run_loop(repo, home, "--dry-run")
        assert result.returncode == 0, result.stderr
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8"
        ) == textwrap.dedent(tasks_text)

    def test_resolver_missing_refuses_without_fallback(self, tmp_path):
        """[AUTO-009] ADR-008：解析器缺失 → 拒绝运行，绝不回退旧词表
        picker。"""
        repo, home = _make_loop_repo(
            tmp_path,
            """\
            ### A: a (P1)
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false
            """,
            with_resolver=False,
        )
        result = _run_loop(repo, home, "--dry-run")
        assert result.returncode != 0, result.stdout
        assert "refusing to fall back" in result.stderr
        assert "Task ID:" not in result.stdout

    def test_lock_recovery_still_works_with_resolver(self, tmp_path):
        """Stale lock recovery is a fail-stop gate (AUTO-007 must not
        weaken it). End-to-end smoke with the resolver present."""
        import time
        repo, home = _make_loop_repo(tmp_path, """\
            ### TEST-001: t (P1)
            - **状态**：in_progress — claimed TEST-001-20260629
            - **human_gate**：false
            """)
        lock_dir = repo / ".auto_dev.lock"
        lock_dir.mkdir()
        old_time = time.strftime("%Y-%m-%d_%H:%M:%S", time.localtime(time.time() - 3600))
        (lock_dir / "owner").write_text(
            f"pid=999999\nstarted_at={old_time}\nrepo={repo}\ntask_id=TEST-001\n",
            encoding="utf-8",
        )
        result = _run_loop(repo, home, "--dry-run")
        assert result.returncode == 0, result.stderr
        assert not lock_dir.exists(), "stale lock must be cleared"
        updated = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "ready" in updated

    def test_dry_run_skips_gated_and_ungated_legacy_cards(self, tmp_path):
        """[AUTO-009] ready+false 可领取；blocked-auto+auto_release+true
        不被领取（ready+true 是冲突会让 claim 退出 1，故人工持有用
        blocked-auto 形态）；只有 ready+缺失 的卡时 NONE 且退出码 0。"""
        repo, home = _make_loop_repo(tmp_path, """\
            ### A: 可领取（P1）
            - **优先级**：P1
            - **状态**：ready
            - **human_gate**：false

            ### G: 人工持有的下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto — 等待依赖
            - **human_gate**：true
            - **auto_release**：true
            """)
        result = _run_loop(repo, home, "--dry-run")
        assert result.returncode == 0, result.stderr
        assert "Task ID:    A" in result.stdout
        assert "Task ID:    G" not in result.stdout

        repo2, home2 = _make_loop_repo(tmp_path, """\
            ### M: 缺字段的旧卡（P1）
            - **优先级**：P1
            - **状态**：ready
            """, name="repo2")
        result2 = _run_loop(repo2, home2, "--dry-run")
        assert result2.returncode == 0, result2.stderr
        assert "No status=ready tasks found." in result2.stdout
        assert "Task ID:    M" not in result2.stdout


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

    def test_loop_script_auto009_marker_and_no_legacy_picker(self):
        """[AUTO-009] ADR-008：循环脚本带新标注；旧词表 picker 与
        warn-and-continue 释放策略必须消失。"""
        text = LOOP_SCRIPT.read_text(encoding="utf-8")
        assert "# [AUTO-009] explicit_human_gate" in text
        assert "parse_ready_tasks_legacy" not in text
        assert "falling back to the legacy picker" not in text
        assert "release step exited" not in text


# ────────────────────────────────────────────────────────────────────
# 11. [AUTO-009] explicit_blocked_status_precedence（2026-10-02 审计 F10）
# ────────────────────────────────────────────────────────────────────

class TestExplicitBlockedStatusPrecedence:
    """显式阻塞语义必须优先于状态说明里的完成词（闭环/已由/✓）。

    F10 原始缺陷：父任务 "blocked-human — NEEDS_HUMAN，等待人工确认闭环"
    被误分类 done，下游 blocked-auto + auto_release=true 的子任务绕过
    人工确认被释放/领取。ADR-008 后：人工门禁由显式字段表达。
    """

    F10_PARENT_MD = """\
        # 任务池

        ### PARENT-GATE: 人工门禁父任务（P1）
        - **优先级**：P1
        - **状态**：blocked-human — NEEDS_HUMAN，等待人工确认闭环
        - **human_gate**：true

        ### CHILD-AUTO: 依赖人工门禁的下游（P2）
        - **优先级**：P2
        - **状态**：blocked-auto（等待 PARENT-GATE）
        - **human_gate**：false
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
        --task-id 传不存在的 ID（UNRELATED-DONE）→ REFUSE fail-stop
        退出码 1（release 绝不把缺失依赖当 PASS）。"""
        f = _write(tmp_path, self.F10_PARENT_MD)
        result = _resolver(tmp_path, "release", "--task-id", "UNRELATED-DONE")
        assert result.returncode == 1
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
            - **human_gate**：false

            ### CHILD-WORDS: 描述带完成词的下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto — 依赖说明已由文档闭环 ✓
            - **human_gate**：false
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
            - **human_gate**：false

            ### CHILD-WORDS: 描述带完成词的下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto — 依赖说明已由文档闭环 ✓
            - **human_gate**：false
            - **depends_on**：DEP-REAL
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "DEP-REAL")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD-WORDS" in result.stdout

    def test_title_completion_words_lose_to_explicit_human_gate(self, tmp_path):
        """标题完成词与显式人工阻塞冲突：阻塞语义获胜。"""
        f = _write(tmp_path, """\
            ### T-GATE: 已闭环任务 ✓ (P1)
            - **优先级**：P1
            - **状态**：blocked-human — 等待人工确认
            - **human_gate**：true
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
            - **human_gate**：false

            ### CHILD-OK: 正常下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-OK）
            - **human_gate**：false
            - **depends_on**：PARENT-OK
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        done = R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, done)
        assert task is not None and task.task_id == "CHILD-OK"
        result = _resolver(tmp_path, "release", "--task-id", "PARENT-OK")
        assert result.returncode == 0, result.stderr
        text = f.read_text(encoding="utf-8")
        assert "- **状态**：ready" in text

    def test_legacy_closure_style_without_human_gate_fail_closed(self):
        """[AUTO-009] 无人工标记的历史完成写法不再兼容为 done：
        "blocked — 已由 X 闭环" → unknown（fail-closed；确需完成
        必须人工改成显式 done 前缀）。"""
        assert R._classify_status("blocked — 已由 后续任务 闭环") == "unknown"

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
    """[AUTO-009 修复轮 2→4] ADR-008 契约回归：轮 2 的词表断言全部改为
    字段断言——同一状态文字下换任何说明结果不变，只有改 human_gate 才变。
    """

    def test_in_progress_closure_wording_is_not_done(self):
        """[轮 2 P1] "等待 X 闭环" 等自由文本不产生 done：一律 unknown
        （有界前缀契约，无兜底词表）。"""
        for status in (
            "等待 AUTO-X 闭环",
            "blocked — 等待 SCORE-005A 闭环",
            "blocked，等 X 闭环后自动放行",
            "blocked — auto 等待 X 闭环",
            "blocked — 等待 X 完成 ✓",
        ):
            assert R._classify_status(status) == "unknown", status

    def test_passive_completed_compat_removed_fail_closed(self):
        """[AUTO-009] 任何含完成语的 blocked 自由文本都不产生任何
        机器状态（unknown），更不产生 done。"""
        for status in (
            "blocked — 已由 后续任务 闭环",
            "blocked — 已由 SCORE-005A 跟进中，等待闭环",
            "blocked — 已由他人接手，等待闭环",
            "blocked — 已由 SCORE-005A 处理中",
            "blocked — 等待孟确认，此前部分已由 SCORE-005A 闭环",
            "blocked — 已由于 SCORE-005A 闭环",
        ):
            assert R._classify_status(status) == "unknown", status

    def test_in_progress_closure_wording_end_to_end_no_release(self, tmp_path):
        """端到端：前置自由文本 unknown 不进 done_ids，下游不领取；
        in_progress 不得作 release 依据（ADR-008 删除隐式豁免）。"""
        f = _write(tmp_path, """\
            ### CHILD-A: 进行中的前置（P1）
            - **优先级**：P1
            - **状态**：in_progress — claimed by Z
            - **human_gate**：false

            ### PARENT-B: 等待前置闭环（P1）
            - **优先级**：P1
            - **状态**：等待 CHILD-A 闭环
            - **depends_on**：CHILD-A

            ### DOWN-C: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-B）
            - **human_gate**：false
            - **depends_on**：PARENT-B
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        by_id = {t.task_id: t for t in tasks}
        assert by_id["PARENT-B"].status_kind == "unknown"
        assert "PARENT-B" not in R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is None or task.task_id != "DOWN-C"
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "CHILD-A")
        assert result.returncode != 0
        assert "REFUSE release basis CHILD-A" in result.stderr
        assert before == f.read_text(encoding="utf-8")
        assert "- **状态**：blocked-auto（等待 PARENT-B）" in before

    def test_ready_prefix_with_human_marker_field_decides(self, tmp_path):
        """[轮 2 P2 → ADR-008 改写] ready 前缀 + 人工措辞：文字不产生
        权限。+true → human_gate_conflict、不可领取；+false → kind 仍是
        ready。"""
        status = "ready — NEEDS_HUMAN，等待人工"
        f = _write(tmp_path, f"""\
            ### GATE-X: 人工门禁测试任务 (P1)
            - **优先级**：P1
            - **状态**：{status}
            - **human_gate**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "ready"
        assert "human_gate_conflict" in tasks[0].issues
        claimable, reason = R.is_claimable(tasks[0], set())
        assert not claimable
        assert reason.startswith("metadata_invalid")

        f2 = _write(tmp_path, f"""\
            ### GATE-X: 人工门禁测试任务 (P1)
            - **优先级**：P1
            - **状态**：{status}
            - **human_gate**：false
            """)
        tasks2 = R.parse_tasks(f2.read_text(encoding="utf-8"))
        assert tasks2[0].status_kind == "ready"
        assert tasks2[0].issues == ()
        claimable2, _ = R.is_claimable(tasks2[0], set())
        assert claimable2

    def test_soft_human_wording_on_ready_has_no_effect(self):
        """[轮 3 收口 → ADR-008] 软性人工/等待措辞挂在 ready 前缀不再
        降级：文字一律无效果，kind 恒为 ready。"""
        for soft in (
            "ready — 人工确认后领取",
            "ready — 等待孟人工复核",
            "ready — 移交人工处理",
            "ready — 人工阻塞",
            "ready — blocked（人工）",
            "ready — 等待复核",
            "ready — 等待孟确认后领取",
            "ready — blocked-human，等待孟确认后领取",
        ):
            assert R._classify_status(soft) == "ready", soft

    def test_ready_human_marker_not_claimable_end_to_end(self, tmp_path):
        """[ADR-008 改写] +true → claim 退出码 1 且不领取；+false →
        同一状态文字可领取。"""
        base = """\
            ### GATE-X: 人工门禁测试任务 (P1)
            - **优先级**：P1
            - **状态**：ready — blocked-human，等待孟确认后领取
            - **human_gate**：{gate}

            ### NORMAL-Y: 正常任务 (P2)
            - **优先级**：P2
            - **状态**：ready
            - **human_gate**：false
            """
        f = _write(tmp_path, base.format(gate="true"))
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "GATE-X|" not in result.stdout
        assert "NORMAL-Y|" not in result.stdout
        assert "human_gate_conflict" in result.stderr
        assert before == f.read_text(encoding="utf-8")

        f2 = _write(tmp_path, base.format(gate="false"))
        result2 = _resolver(tmp_path, "claim")
        assert result2.returncode == 0, result2.stderr
        assert result2.stdout.startswith("GATE-X|")

    def test_done_prefix_with_human_words_stays_done(self):
        """done 前缀 + 人工词说明 = 合法完成写法（真实池存在），
        不得被翻成阻塞。"""
        assert R._classify_status(
            "done — NEEDS_HUMAN 拆分任务已由后续闭环") == "done"

    def test_release_refuses_blocked_human_as_release_basis(self, tmp_path):
        """[轮 2 P2] release --task-id 传入显式阻塞任务：拒绝并
        fail-stop，下游不得翻转。"""
        f = _write(tmp_path, """\
            ### PARENT-GATE: 人工阻塞父任务（P1）
            - **优先级**：P1
            - **状态**：blocked-human — NEEDS_HUMAN，等待人工确认闭环
            - **human_gate**：true

            ### CHILD-AUTO: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-GATE）
            - **human_gate**：false
            - **depends_on**：PARENT-GATE
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "PARENT-GATE")
        assert result.returncode != 0
        assert "REFUSE release basis PARENT-GATE" in result.stderr
        assert "- **状态**：blocked-auto（等待 PARENT-GATE）" in (
            f.read_text(encoding="utf-8"))

    def test_release_refuses_blocked_auto_as_release_basis(self, tmp_path):
        f = _write(tmp_path, """\
            ### MID-BLOCK: 未完成前置（P1）
            - **优先级**：P1
            - **状态**：blocked-auto（等待别的任务）
            - **human_gate**：false

            ### DOWN-D: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 MID-BLOCK）
            - **human_gate**：false
            - **depends_on**：MID-BLOCK
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "MID-BLOCK")
        assert result.returncode != 0
        assert "RELEASED DOWN-D" not in result.stdout

    def test_release_refuses_in_progress_basis_after_adr008(self, tmp_path):
        """[AUTO-009] ADR-008：刚领取（in_progress）不再是隐式完成豁免，
        release 拒绝。"""
        f = _write(tmp_path, """\
            ### JUST-FINISHED: 刚完成的任务（P1）
            - **优先级**：P1
            - **状态**：in_progress — claimed by Z
            - **human_gate**：false

            ### CHILD-OK: 正常下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 JUST-FINISHED）
            - **human_gate**：false
            - **depends_on**：JUST-FINISHED
            - **auto_release**：true
            """)
        before = f.read_text(encoding="utf-8")
        result = _resolver(tmp_path, "release", "--task-id", "JUST-FINISHED")
        assert result.returncode != 0
        assert "RELEASED CHILD-OK" not in result.stdout
        assert before == f.read_text(encoding="utf-8")


class TestExplicitBlockedStatusPrecedenceRound3:
    """[AUTO-009 修复轮 3→4] ADR-008 契约回归：自由文本永不产生 done；
    release 信任层只收显式 done + false；文字无效果、字段决定一切。"""

    def test_handover_wording_with_yiyou_is_not_done_end_to_end(self, tmp_path):
        """[轮 3 P1] "已由 X 跟进中，等待闭环" 类移交措辞 → unknown
        （有界前缀契约），不进 done_ids，下游不领取。"""
        f = _write(tmp_path, """\
            ### PARENT-1: 移交中的父任务（P1）
            - **优先级**：P1
            - **状态**：blocked — 已由 SCORE-005A 跟进中，等待闭环

            ### CHILD-1: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 PARENT-1）
            - **human_gate**：false
            - **depends_on**：PARENT-1
            - **auto_release**：true
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        by_id = {t.task_id: t for t in tasks}
        assert by_id["PARENT-1"].status_kind == "unknown"
        assert "PARENT-1" not in R.collect_done_ids(tasks)
        task, _ = R.pick_next(tasks, R.collect_done_ids(tasks))
        assert task is None

    def test_english_human_blocked_status_is_not_release_basis(self, tmp_path):
        """[轮 3 P2] unknown 状态不得作为 release 依据。"""
        f = _write(tmp_path, """\
            ### GATE-3: English gated task (P1)
            - **优先级**：P1
            - **状态**：waiting for human approval
            - **human_gate**：false

            ### CHILD-3: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 GATE-3）
            - **human_gate**：false
            - **depends_on**：GATE-3
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "GATE-3")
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
            - **human_gate**：false

            ### CHILD-A: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 GATE-A）
            - **human_gate**：false
            - **depends_on**：GATE-A
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "GATE-A")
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
            - **human_gate**：false
            - **depends_on**：GHOST-5
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "GHOST-5")
        assert result.returncode != 0
        assert "no such task" in result.stderr
        assert "- **状态**：blocked-auto（等待 GHOST-5）" in (
            f.read_text(encoding="utf-8"))

    def test_release_accepts_only_explicit_done_basis(self, tmp_path):
        """[AUTO-009] ADR-008 白名单收窄：只有 done+false 可作依据；
        in_progress / ready 一律拒绝（文件逐字节不变）。"""
        # done + false 仍放行
        f_done = _write(tmp_path, """\
            ### BASE: 基线任务（P1）
            - **优先级**：P1
            - **状态**：done — commit abc
            - **human_gate**：false

            ### CHILD-W: 下游（P2）
            - **优先级**：P2
            - **状态**：blocked-auto（等待 BASE）
            - **human_gate**：false
            - **depends_on**：BASE
            - **auto_release**：true
            """)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD-W" in result.stdout

        for status in ("in_progress — claimed by Z", "ready"):
            f = _write(tmp_path, f"""\
                ### BASE: 基线任务（P1）
                - **优先级**：P1
                - **状态**：{status}
                - **human_gate**：false

                ### CHILD-W: 下游（P2）
                - **优先级**：P2
                - **状态**：blocked-auto（等待 BASE）
                - **human_gate**：false
                - **depends_on**：BASE
                - **auto_release**：true
                """)
            before = f.read_text(encoding="utf-8")
            result = _resolver(tmp_path, "release", "--task-id", "BASE")
            assert result.returncode != 0, status
            assert "RELEASED CHILD-W" not in result.stdout, status
            assert before == f.read_text(encoding="utf-8"), status

    def test_ready_text_has_no_effect_only_field_does(self, tmp_path):
        """[轮 3 P2 收口 → ADR-008 改写] ready 前缀上的自然中文人工
        措辞：+false → 可领取；+true → 冲突、claim 退出码 1。"""
        wording = "ready — 等待孟人工复核"
        f_false = _write(tmp_path, f"""\
            ### GATE-2: 人工门禁（P1）
            - **优先级**：P1
            - **状态**：{wording}
            - **human_gate**：false

            ### NORMAL-2: 正常任务 (P2)
            - **优先级**：P2
            - **状态**：ready
            - **human_gate**：false
            """)
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("GATE-2|")

        f_true = _write(tmp_path, f"""\
            ### GATE-2: 人工门禁（P1）
            - **优先级**：P1
            - **状态**：{wording}
            - **human_gate**：true

            ### NORMAL-2: 正常任务 (P2)
            - **优先级**：P2
            - **状态**：ready
            - **human_gate**：false
            """)
        result2 = _resolver(tmp_path, "claim")
        assert result2.returncode == 1
        assert "GATE-2|" not in result2.stdout
        assert "NORMAL-2|" not in result2.stdout
        assert "human_gate_conflict" in result2.stderr

    def test_free_text_done_words_never_satisfy_deps(self, tmp_path):
        """collect_done_ids 只认显式 done 前缀分类（自由文本兜底已移除）。"""
        f = _write(tmp_path, """\
            ### T-FREE: 自由文本完成词（P1）
            - **状态**：已由 后续任务 闭环 ✓
            """)
        tasks = R.parse_tasks(f.read_text(encoding="utf-8"))
        assert tasks[0].status_kind == "unknown"
        assert R.collect_done_ids(tasks) == set()
