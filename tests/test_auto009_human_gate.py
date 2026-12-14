# [AUTO-009] explicit_human_gate
"""Regression tests for the ADR-008 explicit human-gate contract.

Machine permission only comes from explicit fields: a bounded explicit
status prefix plus exactly one ``human_gate`` line with the exact lowercase
literal ``true``/``false``. Status prose and titles never create or remove
permission. Every guard line here has a case that goes red if that single
line is broken.

Covers:

  * parse matrix: true / false / missing / duplicate (same & mixed) /
    True / TRUE / yes / 1 / empty / true（…） × six status kinds
  * duplicate field diagnostics (status / depends_on / auto_release)
  * wording independence (验收项): swapping status prose must never change
    dependency satisfaction, claim output or release results
  * dependency satisfaction: only done + false + clean metadata counts
  * claim / release closure symmetry (gating_problems shared)
  * dry-run gate sections, migrate audit (mechanical, no vocabulary)
  * the real shell status writer (update_task_status / release_downstream /
    mark_done_and_release) in a tmp git repo harness
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import task_dependency_resolver as R  # noqa: E402

LOOP_SCRIPT = SCRIPTS_DIR / "auto_dev_loop.sh"
RESOLVER = SCRIPTS_DIR / "task_dependency_resolver.py"
LOOP_TEXT = LOOP_SCRIPT.read_text(encoding="utf-8")


# ────────────────────────────────────────────────────────────────────
# Fixture helpers (self-contained; do not import the AUTO-007 module)
# ────────────────────────────────────────────────────────────────────

def _gate_str(gate) -> str:
    if gate is True:
        return "true"
    if gate is False:
        return "false"
    return str(gate)  # raw illegal values: "True", "TRUE", "yes", "1", ""…


def card(task_id, title="任务", prio="1", status="ready", gate="unset",
         deps=(), release=False, dup_status=False, dup_deps=False,
         dup_release=False, dup_gate=False, extra_lines=()):
    """Build one task card. gate="unset" omits the human_gate line; True /
    False write the exact literals; any other value is written verbatim
    (illegal-value cases). dup_* flags add a second copy of that field."""
    lines = [f"### {task_id}: {title} (P{prio})"]
    lines.append(f"- **状态**：{status}")
    if dup_status:
        # 同字段的第二行（宽松计数判 status_duplicate；取值仍取第一行）
        lines.append("- **状态**：proposed — 重复的状态行二")
    if dup_deps:
        lines.append("- **depends_on**：GHOST-DUP")
    if deps or dup_deps:
        # dup_deps 且无显式 deps 时，主行也用 GHOST-DUP，保证恰有两行
        lines.append("- **depends_on**：" + (
            ", ".join(deps) if deps else "GHOST-DUP"))
    if release:
        lines.append("- **auto_release**：true")
    if dup_release:
        lines.append("- **auto_release**：true")
    if gate != "unset":
        if dup_gate:
            lines.append(f"- **human_gate**：{_gate_str(gate)}")
        lines.append(f"- **human_gate**：{_gate_str(gate)}")
    for ln in extra_lines:
        lines.append(ln)
    return "\n".join(lines)


def pool(*cards) -> str:
    return "# 任务池\n\n" + "\n\n".join(cards) + "\n"


def _write(tmp_path: Path, text: str) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    f = docs / "TASKS.md"
    f.write_text(text, encoding="utf-8")
    return f


def _run(cmd: list[str], cwd=None, home=None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if home is not None:
        env["HOME"] = str(home)
    return subprocess.run(
        cmd, capture_output=True, text=True, check=False,
        cwd=str(cwd) if cwd is not None else None, env=env,
    )


def _resolver(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    return _run(
        [sys.executable, str(RESOLVER), *args, "--tasks-file",
         str(tmp_path / "docs" / "TASKS.md")],
    )


def _parsed(tmp_path: Path):
    f = tmp_path / "docs" / "TASKS.md"
    return R.parse_tasks(f.read_text(encoding="utf-8"))


def _by_id(tmp_path: Path):
    return {t.task_id: t for t in _parsed(tmp_path)}


def _shell_functions(tmp_path: Path, *names: str) -> dict[str, str]:
    """Extract top-level shell functions from the REAL auto_dev_loop.sh."""
    out: dict[str, str] = {}
    for name in names:
        m = re.search(rf"^{re.escape(name)}\(\) \{{\n.*?^\}}\n", LOOP_TEXT, re.S | re.M)
        assert m, f"function {name} not found in auto_dev_loop.sh"
        out[name] = m.group(0)
    return out


def _make_harness_repo(
    tmp_path: Path,
    tasks_text: str,
    body: str,
    *,
    with_resolver: bool = True,
    task_id: str = "BASE-X",
    result_status: str = "PASS",
    functions=("update_task_status", "release_downstream", "mark_done_and_release"),
):
    """Tmp git repo + bash harness that sources the REAL shell functions.

    The harness runs with `set -euo pipefail`, defines log/err/warn, and
    the caller body decides how the functions are invoked (call sites must
    use `if ! mark_done_and_release; then …; fi`, same as the real loop).
    """
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "scripts").mkdir()
    (repo / "docs" / "TASKS.md").write_text(tasks_text, encoding="utf-8")
    if with_resolver:
        shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
    funcs = _shell_functions(tmp_path, *functions)
    harness = "\n".join([
        "set -euo pipefail",
        'log() { echo "[AUTO] $*"; }',
        'warn() { echo "[AUTO-WARN] $*" >&2; }',
        'err() { echo "[AUTO-ERR] $*" >&2; }',
        'TASKS_FILE="$PWD/docs/TASKS.md"',
        'DEP_RESOLVER="$PWD/scripts/task_dependency_resolver.py"',
        # r9 H：DEVLOG_FILE / TASK_TITLE 是 mark_done_and_release 追加
        # 档案需要的变量
        'DEVLOG_FILE="$PWD/docs/DEVLOG.md"',
        'TASK_TITLE="测试任务"',
        'RUN_ID="RUN-TEST-1"',
        'RUN_DIR="$PWD/run"',
        'mkdir -p "$RUN_DIR"',
        f'TASK_ID="{task_id}"',
        'COMMIT_HASH=abc1234',
        'ISSUES_LOG=()',
        f'RESULT_STATUS="{result_status}"',
        *funcs.values(),
        body,
    ])
    script = tmp_path / "harness.sh"
    script.write_text(harness, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "T"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@t"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=repo, check=True, capture_output=True)
    return repo, home, script


def _run_harness(repo: Path, home: Path, script: Path) -> subprocess.CompletedProcess:
    return _run(["bash", str(script)], cwd=repo, home=home)


def _git_log(repo: Path) -> str:
    return subprocess.run(
        ["git", "log", "--oneline"], cwd=repo,
        capture_output=True, text=True, check=True,
    ).stdout


# ────────────────────────────────────────────────────────────────────
# 1. Status prefix boundary (A 项缺陷钉住)
# ────────────────────────────────────────────────────────────────────

class TestStatusPrefixBoundary:
    """前缀边界对整串判断：紧贴的 word 字符（含下划线与汉字）不是边界，
    非紧贴字符（（ ， 等）是边界。改坏 _status_prefix 的边界判断，
    这里整组变红。"""

    @pytest.mark.parametrize(
        "status",
        ["doneish", "done_x", "blocked-autoish", "blocked-humanish",
         "done已由 X 闭环", "ready等待", "in_progressX"],
    )
    def test_glued_word_chars_are_unknown(self, status):
        assert R._classify_status(status) == "unknown", status

    @pytest.mark.parametrize(
        "status, kind",
        [
            ("done（2026-09-09 独立复审 PASS）", "done"),
            ("blocked-auto（等待 X）", "blocked_auto"),
            ("blocked-human（等待人工确认）", "blocked_human"),
            ("in_progress（claimed）", "in_progress"),
            ("done, see x", "done"),
            ("ready, 排队中", "ready"),
            ("proposed（草稿）", "proposed"),
        ],
    )
    def test_non_word_boundary_after_prefix_keeps_kind(self, status, kind):
        assert R._classify_status(status) == kind

    @pytest.mark.parametrize(
        "prefix, kind",
        [
            ("done", "done"),
            ("in_progress", "in_progress"),
            ("proposed", "proposed"),
            ("ready", "ready"),
            ("blocked-auto", "blocked_auto"),
            ("blocked-human", "blocked_human"),
        ],
    )
    def test_each_prefix_bare_and_with_explanation(self, prefix, kind):
        assert R._classify_status(prefix) == kind
        assert R._classify_status(f"{prefix} — 任意说明文字") == kind


# ────────────────────────────────────────────────────────────────────
# 2. Parse matrix: human_gate values × status kinds
# ────────────────────────────────────────────────────────────────────

GATE_INPUTS = [
    # (gate 参数, 期望 human_gate, 是否 human_gate_illegal)
    pytest.param("true", True, False, id="true"),
    pytest.param("false", False, False, id="false"),
    pytest.param("unset", None, False, id="missing"),
    pytest.param("True", None, True, id="capital-True"),
    pytest.param("TRUE", None, True, id="upper-TRUE"),
    pytest.param("yes", None, True, id="yes"),
    pytest.param("1", None, True, id="one"),
    pytest.param("", None, True, id="empty"),
    pytest.param("true（已人工复核）", None, True, id="true-with-prose"),
    pytest.param('"true"', None, True, id="quoted"),
]

STATUS_KINDS = [
    pytest.param("ready", id="ready"),
    pytest.param("ready — 等待孟人工复核", id="ready-prose"),
    pytest.param("in_progress — claimed X", id="in_progress"),
    pytest.param("blocked-auto — 等待 DEP", id="blocked_auto"),
    pytest.param("blocked-human — NEEDS_HUMAN，等待人工", id="blocked_human"),
    pytest.param("done — commit abc", id="done"),
    pytest.param("proposed — 草稿", id="proposed"),
]


class TestParseGateMatrix:
    @pytest.mark.parametrize("status", STATUS_KINDS)
    @pytest.mark.parametrize("gate,expect_gate,illegal", GATE_INPUTS)
    def test_gate_value_matrix(self, tmp_path, status, gate, expect_gate, illegal):
        kw = {} if gate == "unset" else {"gate": gate}
        _write(tmp_path, pool(card("T", status=status, **kw)))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is expect_gate, (status, gate)
        assert ("human_gate_illegal" in t.issues) == illegal, (status, gate)

    @pytest.mark.parametrize(
        "status,gate,conflict",
        [
            pytest.param("done — commit abc", "true", True, id="done+true"),
            pytest.param("ready", "true", True, id="ready+true"),
            pytest.param("blocked-human — NEEDS_HUMAN", "false", True, id="bh+false"),
            pytest.param("in_progress — claimed X", "true", False, id="ip+true"),
            pytest.param("in_progress — claimed X", "false", False, id="ip+false"),
            pytest.param("blocked-auto — 等待 D", "true", False, id="ba+true"),
            pytest.param("blocked-auto — 等待 D", "false", False, id="ba+false"),
            pytest.param("proposed — draft", "true", False, id="prop+true"),
            pytest.param("proposed — draft", "false", False, id="prop+false"),
            pytest.param("done — commit abc", "false", False, id="done+false"),
            pytest.param("ready", "false", False, id="ready+false"),
            pytest.param("blocked-human — NEEDS_HUMAN", "true", False, id="bh+true"),
        ],
    )
    def test_conflict_only_for_three_combinations(
        self, tmp_path, status, gate, conflict,
    ):
        _write(tmp_path, pool(card("T", status=status, gate=gate)))
        t = _by_id(tmp_path)["T"]
        assert ("human_gate_conflict" in t.issues) == conflict, (status, gate)

    def test_duplicate_gate_lines_same_value(self, tmp_path):
        _write(tmp_path, pool(card("T", gate="true", dup_gate=True)))
        t = _by_id(tmp_path)["T"]
        # 不静默采信第一项：重复即不可用
        assert t.human_gate is None
        assert t.issues == ("human_gate_duplicate",)

    def test_duplicate_gate_lines_mixed_values(self, tmp_path):
        _write(tmp_path, pool(
            card("T", gate="true", extra_lines=["- **human_gate**：false"])))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is None
        assert t.issues == ("human_gate_duplicate",)

    def test_missing_gate_is_not_an_issue_here(self, tmp_path):
        _write(tmp_path, pool(card("T", status="done — commit abc")))
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is None
        assert t.issues == ()


class TestDuplicateFields:
    """字段行重复 → 对应 *_duplicate 诊断；该卡不进 done_ids、不可领取、
    不可作释放依据（不静默采信第一项）。"""

    @pytest.mark.parametrize(
        "card_kw, code",
        [
            pytest.param(
                {"status": "done — commit abc", "gate": False, "dup_status": True},
                "status_duplicate", id="status",
            ),
            pytest.param(
                {"status": "done — commit abc", "gate": False, "dup_deps": True},
                "depends_on_duplicate", id="depends_on",
            ),
            pytest.param(
                {"status": "blocked-auto — 等待 D", "gate": False,
                 "release": True, "dup_release": True},
                "auto_release_duplicate", id="auto_release",
            ),
        ],
    )
    def test_duplicate_field_codes(self, tmp_path, card_kw, code):
        _write(tmp_path, pool(card("T", **card_kw)))
        t = _by_id(tmp_path)["T"]
        assert code in t.issues

    def test_duplicate_done_card_not_in_done_ids(self, tmp_path):
        _write(tmp_path, pool(
            card("T", status="done — commit abc", gate=False, dup_deps=True)))
        assert "T" not in R.collect_done_ids(_parsed(tmp_path))

    def test_duplicate_ready_card_not_claimable(self, tmp_path):
        _write(tmp_path, pool(
            card("T", status="ready", gate=False, dup_deps=True)))
        t = _by_id(tmp_path)["T"]
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason.startswith("metadata_invalid")

    def test_duplicate_done_card_not_release_basis(self, tmp_path):
        text = pool(
            card("T", status="done — commit abc", gate=False, dup_deps=True),
            card("CHILD", status="blocked-auto — 等待 T", gate=False,
                 deps=["T"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "T")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "REFUSE release basis T" in result.stderr

    def test_duplicate_auto_release_card_not_claimable(self, tmp_path):
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            card("T", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=True, dup_release=True),
        ))
        done = R.collect_done_ids(_parsed(tmp_path))
        ok, reason = R.is_claimable(_by_id(tmp_path)["T"], done)
        assert not ok
        assert reason.startswith("metadata_invalid")


# ────────────────────────────────────────────────────────────────────
# 3. Wording independence (验收项)
# ────────────────────────────────────────────────────────────────────

WORDINGS = [
    "等待孟人工复核",
    "等孟复核",
    "已由 X 跟进中",
    "已人工复核",
    "NEEDS_HUMAN 已闭环",
    "✓",
]


class TestWordingIndependence:
    """固定机器字段，状态说明/标题换成任何措辞：依赖满足、claim 输出、
    release 结果必须不变。只有改 human_gate 才变。"""

    @pytest.mark.parametrize("wording", WORDINGS)
    def test_dependency_satisfaction_ignores_wording(self, tmp_path, wording):
        _write(tmp_path, pool(
            card("P", status=f"done — {wording}", gate=False),
            card("C", status="ready", gate=False, deps=["P"]),
        ))
        assert "P" in R.collect_done_ids(_parsed(tmp_path))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("C|")

    @pytest.mark.parametrize("wording", WORDINGS)
    def test_release_result_ignores_wording(self, tmp_path, wording):
        text = pool(
            card("P", status=f"done — {wording}", gate=False),
            card("C", status=f"blocked-auto — {wording}", gate=False,
                 deps=["P"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "P")
        assert result.returncode == 0, result.stderr
        assert "RELEASED C" in result.stdout
        expected = text.replace(
            f"- **状态**：blocked-auto — {wording}", "- **状态**：ready")
        assert f.read_text(encoding="utf-8") == expected

    @pytest.mark.parametrize(
        "title", ["已闭环任务（人工复核）", "人工复核中", "普通任务"])
    def test_title_words_have_no_effect(self, tmp_path, title):
        _write(tmp_path, pool(
            card("P", title=title, status="done — commit abc", gate=False),
            card("C", title=title, status="ready", gate=False, deps=["P"]),
        ))
        assert "P" in R.collect_done_ids(_parsed(tmp_path))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.startswith("C|")

    @pytest.mark.parametrize("wording", WORDINGS)
    def test_gated_parent_never_satisfies_dep_regardless_of_wording(
        self, tmp_path, wording,
    ):
        _write(tmp_path, pool(
            card("P", status=f"blocked-human — {wording}", gate=True),
            card("C", status="ready", gate=False, deps=["P"]),
        ))
        assert "P" not in R.collect_done_ids(_parsed(tmp_path))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.strip() == "NONE|||"


# ────────────────────────────────────────────────────────────────────
# 4. Dependency satisfaction
# ────────────────────────────────────────────────────────────────────

class TestDependencySatisfaction:
    def test_done_false_in_done_ids(self, tmp_path):
        _write(tmp_path, pool(card("D", status="done — commit abc", gate=False)))
        assert "D" in R.collect_done_ids(_parsed(tmp_path))

    def test_done_true_not_in_done_ids(self, tmp_path):
        _write(tmp_path, pool(card("D", status="done — commit abc", gate=True)))
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))

    def test_done_missing_field_not_in_done_ids(self, tmp_path):
        _write(tmp_path, pool(card("D", status="done — commit abc")))
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))

    def test_done_with_issue_not_in_done_ids(self, tmp_path):
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False, dup_status=True)))
        assert "D" not in R.collect_done_ids(_parsed(tmp_path))

    def test_legacy_done_missing_field_never_releases_downstream(self, tmp_path):
        """旧 done 缺字段：只读展示，不能让下游被领取。"""
        _write(tmp_path, pool(
            card("D", status="done — 历史 commit"),
            card("C", status="ready", gate=False, deps=["D"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.strip() == "NONE|||"
        assert "C: skip (deps_not_satisfied:D)" in result.stderr

    def test_downstream_of_done_true_is_blocked_by_conflict_not_just_deps(self, tmp_path):
        """冲突卡不是叶子：ready 候选依赖 done+true → claim 退出码 1，
        METADATA_INVALID … [human_gate_conflict]。"""
        _write(tmp_path, pool(
            card("GATE", status="done — commit abc", gate=True),
            card("C", status="ready", gate=False, deps=["GATE"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "METADATA_INVALID GATE [human_gate_conflict]" in result.stderr


# ────────────────────────────────────────────────────────────────────
# 5. claim
# ────────────────────────────────────────────────────────────────────

class TestClaim:
    def test_ready_false_claimable_unit(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", human_gate=False)
        ok, reason = R.is_claimable(t, set())
        assert ok and reason == "ready"

    def test_ready_true_conflict_blocks_claim(self, tmp_path):
        _write(tmp_path, pool(card("C", status="ready", gate=True)))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "C|" not in result.stdout
        assert "human_gate_conflict" in result.stderr

    def test_ready_missing_gate_skips_with_summary(self, tmp_path):
        _write(tmp_path, pool(card("C", status="ready")))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        assert result.stdout.strip() == "NONE|||"
        assert "C: skip (human_gate_missing)" in result.stderr
        assert result.stderr.count("WARN human_gate_missing") == 1

    @pytest.mark.parametrize(
        "gate, skip_reason",
        [
            pytest.param("true", "human_gate_true", id="true"),
            pytest.param("unset", "human_gate_missing", id="missing"),
        ],
    )
    def test_blocked_auto_gate_not_false_skips(self, tmp_path, gate, skip_reason):
        kw = {} if gate == "unset" else {"gate": gate}
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            card("C", status="blocked-auto — 等待 D", deps=["D"],
                 release=True, **kw),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "NONE|||"
        assert f"C: skip ({skip_reason})" in result.stderr

    def test_blocked_auto_false_with_satisfied_deps_claimable(self, tmp_path):
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            card("C", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=True),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert result.stdout.startswith("C|")

    def test_metadata_invalid_card_not_claimable_unit(self):
        t = R.Task(task_id="X", title="x", body="", body_offset=0,
                   status="ready", status_kind="ready", human_gate=False,
                   issues=("auto_release_duplicate",))
        ok, reason = R.is_claimable(t, set())
        assert not ok
        assert reason == "metadata_invalid:auto_release_duplicate"

    def test_candidate_with_ghost_dep_blocks(self, tmp_path):
        _write(tmp_path, pool(card("C", status="ready", gate=False,
                                   deps=["GHOST"])))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "MISSING_DEP C -> ['GHOST']" in result.stderr

    def test_ghost_on_candidates_done_dep_blocks_via_closure(self, tmp_path):
        _write(tmp_path, pool(
            card("DONE", status="done — commit abc", gate=False, deps=["GHOST"]),
            card("C", status="ready", gate=False, deps=["DONE"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "MISSING_DEP DONE -> ['GHOST']" in result.stderr

    def test_ghost_on_human_gated_external_dep_only_warns(self, tmp_path):
        _write(tmp_path, pool(
            card("EXT", status="blocked-human — 等待 ZC 交付", gate=True,
                 deps=["ZC-GHOST"]),
            card("HEALTHY", status="ready", gate=False),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert result.stdout.startswith("HEALTHY|")

    def test_ungated_card_ghost_dep_only_warns(self, tmp_path):
        """非 gating 无关卡（旧 done 缺字段）卡有幽灵依赖 → 退出码 0。"""
        _write(tmp_path, pool(
            card("OLD", status="done — 历史", deps=["GHOST"]),
            card("HEALTHY", status="ready", gate=False),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        assert "WARN human_gate_missing" in result.stderr
        assert result.stdout.startswith("HEALTHY|")

    def test_cycle_touching_candidate_blocks(self, tmp_path):
        _write(tmp_path, pool(
            card("A", status="ready", gate=False, deps=["B"]),
            card("B", status="ready", gate=False, deps=["A"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "CYCLE" in result.stderr

    def test_duplicate_id_in_candidate_closure_blocks(self, tmp_path):
        text = pool(
            card("C", status="ready", gate=False, deps=["DUP"]),
            card("DUP", status="done — commit abc", gate=False),
        )
        f = _write(tmp_path, text)
        f.write_text(text + "\n" + card("DUP", status="done — commit abc",
                                        gate=False) + "\n", encoding="utf-8")
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "DUPLICATE_ID DUP" in result.stderr

    def test_issue_in_candidate_closure_blocks(self, tmp_path):
        _write(tmp_path, pool(
            card("BAD", status="done — commit abc", gate=False, dup_deps=True),
            card("C", status="ready", gate=False, deps=["BAD"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 1
        assert "METADATA_INVALID BAD" in result.stderr

    def test_issue_on_unrelated_card_only_warns(self, tmp_path):
        _write(tmp_path, pool(
            card("BAD", status="done — commit abc", gate=False, dup_deps=True),
            card("C", status="ready", gate=False),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN metadata_invalid" in result.stderr
        assert result.stdout.startswith("C|")

    def test_proposed_missing_gate_not_in_summary_warning(self, tmp_path):
        _write(tmp_path, pool(
            card("P", status="proposed — draft"),
            card("C", status="ready"),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0
        # 只有 ready 卡进 WARN 行，proposed 不进
        assert (
            "WARN human_gate_missing (not claimable, not usable as a done "
            "dependency): C" in result.stderr
        )

    def test_human_held_candidate_with_ghost_dep_only_warns(self, tmp_path):
        """补充点 2：blocked-auto + auto_release + true 且有幽灵依赖的卡
        不当根 → claim 退出码 0、只有 WARN。"""
        _write(tmp_path, pool(
            card("H", status="blocked-auto — 等待人工", gate=True,
                 release=True, deps=["GHOST"]),
            card("HEALTHY", status="ready", gate=False),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep" in result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert result.stdout.startswith("HEALTHY|")

    @pytest.mark.parametrize(
        "gate",
        [pytest.param("true", id="gate-true"),
         pytest.param("unset", id="gate-missing")],
    )
    def test_human_held_leaf_in_healthy_closure_only_warns(
        self, tmp_path, gate,
    ):
        """闭包里非根的人工持有节点自己带幽灵依赖：是叶子——不阻断、不
        产生 MISSING_DEP，健康候选照常领取。改坏 _is_human_gated（对
        blocked-human 一律不当叶子）或 _closure 的叶子判断这里变红。"""
        kw = {} if gate == "unset" else {"gate": gate}
        _write(tmp_path, pool(
            card("H", status="blocked-human — 等待 ZC 交付",
                 deps=["GHOST"], **kw),
            card("D", status="done — commit abc", gate=False, deps=["H"]),
            card("C", status="ready", gate=False, deps=["D"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "WARN missing_dep (non-gating) H -> ['GHOST']" in result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert result.stdout.startswith("C|")

    def test_human_held_leaf_deps_not_descended_two_levels(self, tmp_path):
        """再深一层：人工持有节点（blocked-human+true）依赖真实存在的
        X，X 自己声明幽灵依赖——叶子不下钻，X 不进闭包，只有全局 WARN。"""
        _write(tmp_path, pool(
            card("X", status="done — commit abc", gate=False, deps=["GHOST"]),
            card("H", status="blocked-human — 等待人工", gate=True, deps=["X"]),
            card("D", status="done — commit abc", gate=False, deps=["H"]),
            card("C", status="ready", gate=False, deps=["D"]),
        ))
        result = _resolver(tmp_path, "claim")
        assert result.returncode == 0, result.stderr
        assert "MISSING_DEP" not in result.stderr
        assert "WARN missing_dep (non-gating) X -> ['GHOST']" in result.stderr
        assert result.stdout.startswith("C|")


# ────────────────────────────────────────────────────────────────────
# 6. release
# ────────────────────────────────────────────────────────────────────

VALID_POOL = pool(
    card("BASE", status="done — commit abc", gate=False),
    card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
         deps=["BASE"], release=True),
)


class TestRelease:
    def test_valid_release_flips_only_status_value(self, tmp_path):
        f = _write(tmp_path, VALID_POOL)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        expected = VALID_POOL.replace(
            "- **状态**：blocked-auto — 等待 BASE", "- **状态**：ready")
        assert f.read_text(encoding="utf-8") == expected
        assert "RELEASED CHILD" in result.stdout
        # human_gate 行原样保留
        assert "- **human_gate**：false" in f.read_text(encoding="utf-8")

    def test_no_such_task_refused(self, tmp_path):
        f = _write(tmp_path, VALID_POOL)
        result = _resolver(tmp_path, "release", "--task-id", "GHOST-BASIS")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == VALID_POOL
        assert "REFUSE release basis GHOST-BASIS" in result.stderr

    @pytest.mark.parametrize(
        "basis_kw, err_fragment",
        [
            pytest.param(
                {"status": "in_progress — claimed X", "gate": False},
                "status_kind=in_progress", id="in_progress",
            ),
            pytest.param(
                {"status": "ready", "gate": False},
                "status_kind=ready", id="ready",
            ),
            pytest.param(
                {"status": "blocked-human — NEEDS_HUMAN", "gate": True},
                "status_kind=blocked_human", id="blocked_human",
            ),
            pytest.param(
                {"status": "blocked-auto — 等待 X", "gate": False},
                "status_kind=blocked_auto", id="blocked_auto",
            ),
            pytest.param(
                {"status": "done — commit abc", "gate": True},
                "human_gate is true", id="done+true",
            ),
            pytest.param(
                {"status": "done — commit abc"},
                "human_gate missing", id="done+missing",
            ),
            pytest.param(
                {"status": "done — commit abc", "gate": False, "dup_status": True},
                "metadata_invalid", id="done+issue",
            ),
            pytest.param(
                {"status": "proposed — draft", "gate": False},
                "status_kind=proposed", id="proposed",
            ),
            pytest.param(
                {"status": "等待 X 闭环"},
                "status_kind=unknown", id="unknown",
            ),
        ],
    )
    def test_illegal_basis_refused(
        self, tmp_path, basis_kw, err_fragment,
    ):
        text = pool(
            card("BASE", **basis_kw),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1, (basis_kw, result.stdout)
        assert f.read_text(encoding="utf-8") == text, basis_kw
        assert "REFUSE release basis BASE" in result.stderr
        assert err_fragment in result.stderr
        assert "- **状态**：blocked-auto — 等待 BASE" in (
            f.read_text(encoding="utf-8"))

    def test_duplicate_id_basis_refused(self, tmp_path):
        text = (
            pool(card("BASE", status="done — commit abc", gate=False),
                 card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                      deps=["BASE"], release=True))
            + card("BASE", status="done — commit abc", gate=False) + "\n"
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "duplicate task ID" in result.stderr

    def test_basis_with_ghost_dep_refused(self, tmp_path):
        text = pool(
            card("BASE", status="done — commit abc", gate=False, deps=["GHOST"]),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "MISSING_DEP BASE -> ['GHOST']" in result.stderr
        assert "REFUSE release basis BASE" in result.stderr

    def test_ghost_on_basis_done_dep_refused(self, tmp_path):
        text = pool(
            card("MID", status="done — commit abc", gate=False, deps=["GHOST"]),
            card("BASE", status="done — commit abc", gate=False, deps=["MID"]),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "MISSING_DEP MID -> ['GHOST']" in result.stderr

    def test_basis_in_cycle_refused(self, tmp_path):
        text = pool(
            card("OTHER", status="ready", gate=False, deps=["BASE"]),
            card("BASE", status="done — commit abc", gate=False, deps=["OTHER"]),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "CYCLE" in result.stderr

    def test_done_basis_with_unfinished_own_dep_is_accepted(self, tmp_path):
        """边界钉住：done 依据自己声明的依赖未完成不构成拒绝（只校验
        结构一致；真实池有 FUND-001 → E-002 历史形态）。"""
        text = pool(
            card("OPEN", status="in_progress — claimed X", gate=False),
            card("BASE", status="done — commit abc", gate=False, deps=["OPEN"]),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD" in result.stdout

    @pytest.mark.parametrize(
        "child_kw, expect",
        [
            pytest.param(
                {"status": "blocked-auto — 等待 BASE", "gate": True,
                 "deps": ["BASE"], "release": True},
                "SKIP CHILD (human_gate_true)", id="gate-true",
            ),
            pytest.param(
                {"status": "blocked-auto — 等待 BASE", "deps": ["BASE"],
                 "release": True},
                "SKIP CHILD (human_gate_missing)", id="gate-missing",
            ),
            pytest.param(
                {"status": "blocked-auto — 等待 BASE", "gate": False,
                 "deps": ["BASE", "OPEN2"], "release": True},
                "SKIP CHILD (deps_not_satisfied:OPEN2)", id="deps-open",
            ),
        ],
    )
    def test_child_skipped_exit_zero(self, tmp_path, child_kw, expect):
        text = pool(
            card("OPEN2", status="proposed — draft"),
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", **child_kw),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, (child_kw, result.stderr)
        assert f.read_text(encoding="utf-8") == text
        assert expect in result.stdout

    def test_child_without_auto_release_not_a_candidate(self, tmp_path):
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=False),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0
        assert f.read_text(encoding="utf-8") == text
        assert "no downstream tasks to release" in result.stdout

    @pytest.mark.parametrize(
        "child_kw, err_fragment",
        [
            pytest.param(
                {"status": "blocked-auto — 等待 BASE", "gate": False,
                 "deps": ["BASE"], "release": True, "dup_deps": True},
                "METADATA_INVALID CHILD", id="issue",
            ),
            pytest.param(
                {"status": "blocked-auto — 等待 BASE", "gate": False,
                 "deps": ["BASE", "GHOST"], "release": True},
                "MISSING_DEP CHILD", id="ghost-dep",
            ),
        ],
    )
    def test_bad_child_blocks_whole_release(
        self, tmp_path, child_kw, err_fragment,
    ):
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", **child_kw),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert err_fragment in result.stderr
        assert "REFUSE release: nothing written" in result.stderr

    def test_child_in_cycle_blocks_whole_release(self, tmp_path):
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("OTHER", status="blocked-auto — 等待 CHILD", gate=False,
                 deps=["CHILD"], release=True),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE", "OTHER"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "CYCLE" in result.stderr

    def test_valid_and_invalid_children_no_partial_write(self, tmp_path):
        """一个合法子任务与一个非法子任务并存 → 退出码 1、两个都没动。"""
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD-OK", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
            card("CHILD-BAD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True, dup_release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "RELEASED" not in result.stdout

    def test_human_held_child_skipped_not_blocking(self, tmp_path):
        """补充点 3：人工持有的候选（+true）有幽灵依赖 → release 跳过它，
        不拒绝、不误伤其它候选。"""
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("HUMAN", status="blocked-auto — 等待人工", gate=True,
                 release=True, deps=["GHOST"]),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 0, result.stderr
        assert "SKIP HUMAN (human_gate_true)" in result.stdout
        assert "RELEASED CHILD" in result.stdout
        assert f.read_text(encoding="utf-8") == text.replace(
            "- **状态**：blocked-auto — 等待 BASE", "- **状态**：ready")

    def test_human_held_leaf_in_basis_closure_does_not_block(self, tmp_path):
        """release 依据闭包里非根的人工持有节点（blocked-human+true，
        自己声明幽灵依赖）不阻断——无关的人工外部依赖不误伤健康候选。
        改坏叶子判断这里变红（MISSING_DEP H → 依据被拒）。"""
        text = pool(
            card("H", status="blocked-human — 等待 ZC 交付", gate=True,
                 deps=["GHOST"]),
            card("D", status="done — commit abc", gate=False, deps=["H"]),
            card("CHILD", status="blocked-auto — 等待 D", gate=False,
                 deps=["D"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "D")
        assert result.returncode == 0, result.stderr
        assert "RELEASED CHILD" in result.stdout
        assert f.read_text(encoding="utf-8") == text.replace(
            "- **状态**：blocked-auto — 等待 D", "- **状态**：ready")

    def test_unsatisfied_candidate_closure_checked_before_deps(
        self, tmp_path,
    ):
        """补充点 3（对称）：依赖未满足的候选自己也查闭包——声明了幽灵
        依赖 → 整个 release 拒绝。"""
        text = pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE", "GHOST"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text
        assert "MISSING_DEP CHILD -> ['GHOST']" in result.stderr

    def test_release_symmetric_with_claim_on_ghost_candidate(self, tmp_path):
        """同一结构：claim 与 release 都退出码 1。"""
        _write(tmp_path, pool(
            card("BASE", status="done — commit abc", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE", "GHOST"], release=True),
        ))
        claim = _resolver(tmp_path, "claim")
        assert claim.returncode == 1
        assert "MISSING_DEP CHILD" in claim.stderr

    def test_dry_run_reports_without_write(self, tmp_path):
        f = _write(tmp_path, VALID_POOL)
        result = _resolver(tmp_path, "release", "--task-id", "BASE", "--dry-run")
        assert result.returncode == 0, result.stderr
        assert f.read_text(encoding="utf-8") == VALID_POOL
        assert "RELEASED CHILD" in result.stdout

    def test_dry_run_refused_basis_exit_one(self, tmp_path):
        text = pool(
            card("BASE", status="ready", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE", gate=False,
                 deps=["BASE"], release=True),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "release", "--task-id", "BASE", "--dry-run")
        assert result.returncode == 1
        assert f.read_text(encoding="utf-8") == text

    def test_release_refuses_drift(self, tmp_path, monkeypatch, capsys):
        f = _write(tmp_path, VALID_POOL)
        original = R.parse_tasks

        def spy(t):
            original(t)
            # 解析之后、写回之前文件被外部改动
            f.write_text(VALID_POOL + "\n<!-- drift -->\n", encoding="utf-8")
            return original(t)

        monkeypatch.setattr(R, "parse_tasks", spy)
        rc = R.main(["release", "--tasks-file", str(f), "--task-id", "BASE"])
        assert rc == 1
        assert "drift" in capsys.readouterr().err
        # 文件保持漂移后的内容（拒绝写回）
        assert f.read_text(encoding="utf-8") == VALID_POOL + "\n<!-- drift -->\n"

    def test_release_is_idempotent(self, tmp_path):
        f = _write(tmp_path, VALID_POOL)
        first = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert first.returncode == 0
        after_first = f.read_text(encoding="utf-8")
        second = _resolver(tmp_path, "release", "--task-id", "BASE")
        assert second.returncode == 0
        assert "no downstream tasks to release" in second.stdout
        assert f.read_text(encoding="utf-8") == after_first


# ────────────────────────────────────────────────────────────────────
# 7. dry-run report
# ────────────────────────────────────────────────────────────────────

class TestDryRunReport:
    def test_zero_writes_and_new_sections(self, tmp_path):
        text = pool(
            card("C", status="ready"),
            card("GATE", status="blocked-human — 等待人工", gate=True),
            card("P", status="proposed — draft"),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "dry-run")
        assert result.returncode == 0
        assert f.read_text(encoding="utf-8") == text
        assert "## Blocking problems (claim / release would stop)" in result.stdout
        assert "## Metadata-invalid cards" in result.stdout
        assert (
            "## Cards without human_gate (read-only display; not claimable, "
            "not usable as a done dependency)" in result.stdout
        )
        # proposed 不进缺失清单
        tail = result.stdout.split(
            "## Cards without human_gate", 1)[1].split("##", 1)[0]
        assert "P" not in tail
        assert "`C`" in tail

    def test_gated_candidate_not_listed_as_release_candidate(self, tmp_path):
        """补充点：blocked-auto + auto_release + true 且依赖已满足的卡
        不出现在释放候选一节；但仍出现在 blocked 一节，reason=human_gate_true。"""
        _write(tmp_path, pool(
            card("D", status="done — commit abc", gate=False),
            card("H", status="blocked-auto — 等待 D", gate=True,
                 deps=["D"], release=True),
        ))
        result = _resolver(tmp_path, "dry-run")
        assert result.returncode == 0
        cand_section = result.stdout.split(
            "## Auto-release candidates", 1)[1].split("##", 1)[0]
        assert "H" not in cand_section
        blocked_section = result.stdout.split(
            "## Active tasks blocked by dependencies", 1)[1].split("##", 1)[0]
        assert "`H`" in blocked_section
        assert "human_gate_true" in blocked_section


# ────────────────────────────────────────────────────────────────────
# 8. migrate audit
# ────────────────────────────────────────────────────────────────────

class TestMigrate:
    PLAN_CASES = [
        pytest.param("done — commit abc", "write", "false",
                     "explicit_done_prefix", id="done"),
        pytest.param("ready", "write", "false",
                     "explicit_ready_prefix", id="ready"),
        pytest.param("blocked-auto — 等待 D", "write", "false",
                     "explicit_blocked_auto_prefix", id="blocked_auto"),
        pytest.param("blocked-human — NEEDS_HUMAN", "write", "true",
                     "explicit_blocked_human_prefix", id="blocked_human"),
        pytest.param("in_progress — claimed X", "unresolved", None,
                     "unresolved_in_progress", id="in_progress"),
        pytest.param("proposed — draft", "unresolved", None,
                     "unresolved_proposed", id="proposed"),
        pytest.param("等待 X 闭环", "unresolved", None,
                     "unresolved_unknown_status", id="unknown"),
        pytest.param("", "unresolved", None,
                     "unresolved_unknown_status", id="no-status-line"),
    ]

    @pytest.mark.parametrize("status,action,value,basis", PLAN_CASES)
    def test_plan_rows_by_kind(self, tmp_path, status, action, value, basis):
        _write(tmp_path, pool(card("T", status=status)))
        result = _resolver(tmp_path, "migrate")
        assert result.returncode == 0
        row = next(
            ln for ln in result.stdout.splitlines() if ln.startswith("| T ")
        )
        assert f"| {action} |" in row
        assert f"| {basis} |" in row
        gate_cell = row.split("|")[4].strip()
        assert gate_cell == (value if value else "—")

    def test_existing_true_kept_never_cleared(self, tmp_path):
        _write(tmp_path, pool(
            card("T", status="blocked-human — NEEDS_HUMAN", gate=True)))
        result = _resolver(tmp_path, "migrate")
        row = next(
            ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "keep" in row
        assert "existing_field_kept" in row
        assert "| true |" in row
        # --apply 也不改写已有的 true 行
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        t = _by_id(tmp_path)["T"]
        assert t.human_gate is True

    def test_existing_false_kept(self, tmp_path):
        _write(tmp_path, pool(card("T", status="done — commit abc", gate=False)))
        result = _resolver(tmp_path, "migrate")
        row = next(
            ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "keep" in row
        assert "existing_field_kept" in row
        assert "| false |" in row

    def test_illegal_value_not_corrected(self, tmp_path):
        text = pool(card("T", status="done — commit abc", gate="True"))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate", "--apply")
        assert result.returncode == 0
        # 未决卡不写入；已有的非法行原样保留
        assert f.read_text(encoding="utf-8") == text
        assert "- **human_gate**：True" in f.read_text(encoding="utf-8")

    def test_issue_card_unresolved_not_written(self, tmp_path):
        text = pool(
            card("T", status="done — commit abc", gate=False, dup_status=True))
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        row = next(
            ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "unresolved" in row
        assert "unresolved_metadata_invalid" in row
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert f.read_text(encoding="utf-8") == text

    def test_duplicate_id_unresolved_not_written(self, tmp_path):
        text = (
            pool(card("T", status="done — commit abc"))
            + card("T", status="done — commit abc") + "\n"
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        rows = [
            ln for ln in result.stdout.splitlines() if ln.startswith("| T ")
        ]
        assert len(rows) == 2
        for row in rows:
            assert "unresolved_duplicate_id" in row
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert f.read_text(encoding="utf-8") == text

    def test_default_read_only_and_apply_inserts_after_status_line(
        self, tmp_path,
    ):
        text = pool(
            card("A", status="done — commit abc", deps=["X"]),
            card("B", status="blocked-human — NEEDS_HUMAN"),
        )
        f = _write(tmp_path, text)
        result = _resolver(tmp_path, "migrate")
        assert result.returncode == 0
        assert f.read_text(encoding="utf-8") == text  # 默认只读
        assert "- tasks parsed: 2; write: 2; keep: 0; unresolved: 0" in (
            result.stdout)

        expected = text.replace(
            "- **状态**：done — commit abc\n- **depends_on**：X",
            "- **状态**：done — commit abc\n- **human_gate**：false\n"
            "- **depends_on**：X",
        ).replace(
            "- **状态**：blocked-human — NEEDS_HUMAN",
            "- **状态**：blocked-human — NEEDS_HUMAN\n- **human_gate**：true",
        )
        result_apply = _resolver(tmp_path, "migrate", "--apply")
        assert result_apply.returncode == 0
        assert f.read_text(encoding="utf-8") == expected
        # 插入位置钉死：状态行后、下一字段前
        assert expected.index("- **human_gate**：false") < expected.index(
            "- **depends_on**")

    def test_apply_idempotent(self, tmp_path):
        text = pool(card("A", status="done — commit abc"))
        f = _write(tmp_path, text)
        first = _resolver(tmp_path, "migrate", "--apply")
        assert first.returncode == 0
        after = f.read_text(encoding="utf-8")
        assert "- **human_gate**：false" in after
        second = _resolver(tmp_path, "migrate", "--apply")
        assert second.returncode == 0
        assert "- tasks parsed: 1; write: 0; keep: 1; unresolved: 0" in (
            second.stdout)
        assert f.read_text(encoding="utf-8") == after

    def test_migrate_refuses_drift(self, tmp_path, monkeypatch, capsys):
        text = pool(card("A", status="done — commit abc"))
        f = _write(tmp_path, text)
        original = R.parse_tasks

        def spy(t):
            original(t)
            f.write_text(text + "\n<!-- drift -->\n", encoding="utf-8")
            return original(t)

        monkeypatch.setattr(R, "parse_tasks", spy)
        rc = R.main(["migrate", "--tasks-file", str(f), "--apply"])
        assert rc == 1
        assert "drift" in capsys.readouterr().err
        assert f.read_text(encoding="utf-8") == text + "\n<!-- drift -->\n"

    def test_table_escapes_pipes_in_status_text(self, tmp_path):
        """C 项：状态行原文含 `|` 时不撑破 Markdown 表格列。"""
        _write(tmp_path, pool(card("T", status="done — a|b")))
        result = _resolver(tmp_path, "migrate")
        row = next(
            ln for ln in result.stdout.splitlines() if ln.startswith("| T "))
        assert "a｜b" in row
        assert "a|b" not in row

    def test_summary_counts(self, tmp_path):
        _write(tmp_path, pool(
            card("D", status="done — commit abc"),
            card("K", status="ready", gate=False),
            card("U", status="proposed — draft"),
        ))
        result = _resolver(tmp_path, "migrate")
        assert "- tasks parsed: 3; write: 1; keep: 1; unresolved: 1" in (
            result.stdout)


# ────────────────────────────────────────────────────────────────────
# 9. Real shell status writer in a tmp repo (3.4)
# ────────────────────────────────────────────────────────────────────

PASS_POOL = pool(
    card("BASE-X", status="in_progress — claimed RUN-1", gate=False),
    card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
         deps=["BASE-X"], release=True),
)

MARK_DONE_BODY = "\n".join([
    'if ! mark_done_and_release; then',
    '    log "mark_done_and_release returned non-zero: RESULT_STATUS=$RESULT_STATUS"',
    'fi',
    'log "final RESULT_STATUS=$RESULT_STATUS"',
])


class TestShellWriterIntegration:
    def test_pass_path_writes_done_and_releases(self, tmp_path):
        repo, home, script = _make_harness_repo(
            tmp_path, PASS_POOL, MARK_DONE_BODY)
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc1234" in tasks
        assert "- **状态**：ready" in tasks  # 子任务被释放
        assert "- **human_gate**：false" in tasks  # 字段未被改动
        assert "final RESULT_STATUS=DONE" in result.stdout
        assert "docs: mark BASE-X done after auto run" in _git_log(repo)

    def test_done_write_refused_fails_harness(self, tmp_path):
        """补充点 5：done 写入被拒（卡 human_gate 是 true）→ harness 退出
        码 1、文件逐字节不变、子任务没被释放、没有新提交（证明条件上下文
        里没被 set -e 屏蔽）。"""
        text = pool(
            card("BASE-X", status="in_progress — claimed RUN-1", gate=True),
            card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
                 deps=["BASE-X"], release=True),
        )
        repo, home, script = _make_harness_repo(tmp_path, text, MARK_DONE_BODY)
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "human_gate must be explicit false" in result.stdout + result.stderr
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text
        assert "- **状态**：blocked-auto — 等待 BASE-X" in text
        assert "docs: mark BASE-X done" not in _git_log(repo)
        assert "RELEASED" not in result.stdout
        # C4 加强：done 写入被拒后必须立刻退出，不得进入释放步骤
        assert "releasing downstream tasks" not in (
            result.stdout + result.stderr)

    def test_release_refusal_marks_release_blocked(self, tmp_path):
        """release 被拒（子任务有重复 auto_release 行）→ mark_done_and_release
        返回非 0、RESULT_STATUS=RELEASE_BLOCKED、子任务仍是 blocked-auto、
        done 状态已提交。"""
        text = pool(
            card("BASE-X", status="in_progress — claimed RUN-1", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
                 deps=["BASE-X"], release=True, dup_release=True),
        )
        repo, home, script = _make_harness_repo(
            tmp_path, text, "\n".join([
                # 真实脚本在 PASS 阶段已写过 summary.md（Final status: PASS）
                'mkdir -p "$RUN_DIR"',
                'echo "Final status: PASS" > "$RUN_DIR/summary.md"',
                MARK_DONE_BODY,
            ]))
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr  # 条件上下文吞掉非零
        assert (
            "mark_done_and_release returned non-zero: "
            "RESULT_STATUS=RELEASE_BLOCKED" in result.stdout
        )
        # r9 H：档案如实记录——summary 同时含原 PASS 与追加的
        # RELEASE_BLOCKED，DEVLOG 有 Release Blocked 条目。
        summary = (repo / "run" / "summary.md").read_text(encoding="utf-8")
        assert "Final status: PASS" in summary
        assert "Final status (updated): RELEASE_BLOCKED" in summary
        assert "## Release" in summary
        devlog = (repo / "docs" / "DEVLOG.md").read_text(encoding="utf-8")
        assert "Release Blocked" in devlog
        assert "RELEASE_BLOCKED NEEDS_HUMAN" in devlog
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc1234" in tasks
        assert "- **状态**：blocked-auto — 等待 BASE-X" in tasks
        assert "docs: mark BASE-X done after auto run" in _git_log(repo)

    # ── r12 E1：两处档案追加的 || exit 1（真实脚本的函数原样提取）──

    def test_summary_append_failure_stops_before_done_commit(self, tmp_path):
        """r12 E1：release 被拒后往 summary.md 的追加失败（追加目标是同
        名目录）→ mark_done_and_release 里那一行 `|| exit 1` 让 harness 以
        退出码 1 停住：没有 `docs: mark … done` 提交，也没有继续往下走。
        删掉 summary 追加的 `|| exit 1` 时这条变红。"""
        text = pool(
            card("BASE-X", status="in_progress — claimed RUN-1", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
                 deps=["BASE-X"], release=True, dup_release=True),
        )
        repo, home, script = _make_harness_repo(tmp_path, text, "\n".join([
            # 更早那次 summary.md 创建留下的同名目录 → 追加必然失败
            'mkdir -p "$RUN_DIR/summary.md"',
            MARK_DONE_BODY,
        ]))
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "docs: mark BASE-X done after auto run" not in _git_log(repo)
        # 失败点在追加，不在写入：done 状态已写入（未提交）
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc1234" in tasks
        # summary 目录是空的：追加没有写入
        assert list((repo / "run" / "summary.md").iterdir()) == []

    def test_devlog_append_failure_stops_before_done_commit(self, tmp_path):
        """r12 E1：release 被拒后往 DEVLOG.md 的追加失败（同名目录）→
        `|| exit 1` 停住、没有 done 提交；此时 summary 追加已成功写入。
        删掉 DEVLOG 追加的 `|| exit 1` 时这条变红。"""
        text = pool(
            card("BASE-X", status="in_progress — claimed RUN-1", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
                 deps=["BASE-X"], release=True, dup_release=True),
        )
        repo, home, script = _make_harness_repo(tmp_path, text, "\n".join([
            'mkdir -p "$RUN_DIR"',
            'echo "Final status: PASS" > "$RUN_DIR/summary.md"',
            'mkdir -p "$DEVLOG_FILE"',
            MARK_DONE_BODY,
        ]))
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "docs: mark BASE-X done after auto run" not in _git_log(repo)
        # summary 的追加已成功（失败点在它之后的 DEVLOG 追加）
        summary = (repo / "run" / "summary.md").read_text(encoding="utf-8")
        assert "Final status (updated): RELEASE_BLOCKED" in summary
        assert (repo / "docs" / "DEVLOG.md").is_dir()

    def test_resolver_missing_write_refused_exits_harness(self, tmp_path):
        """B1：解析器缺失时薄封装先拒绝写状态——mark_done_and_release 的
        `update_task_status … || exit 1` 立即让 harness 以退出码 1 结束，
        文件不变、无新提交（release 级别的缺失拒绝由 release_downstream
        自己的守卫与 e2e 场景 5 覆盖）。"""
        repo, home, script = _make_harness_repo(
            tmp_path, PASS_POOL, MARK_DONE_BODY, with_resolver=False)
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        out = result.stdout + result.stderr
        assert (
            "TASKS.md: task_dependency_resolver.py missing — refusing to "
            "write status without the resolver (ADR-008)" in out
        )
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == PASS_POOL
        assert "docs: mark BASE-X done" not in _git_log(repo)
        # r8 变异 1 钉住：写入方谎报成功后不得进入释放步骤，也不得由
        # 释放函数的守卫代为报错——拒绝必须来自写入方自己。
        assert "releasing downstream tasks" not in out
        assert "refusing to release without the resolver" not in out

    def test_release_downstream_missing_resolver_returns_nonzero(self, tmp_path):
        """r8 变异 2 钉住：解析器缺失时 release_downstream 必须报错并返回
        非零——守卫改成 return 0 会谎报成功，mark_done_and_release 会把
        RESULT_STATUS 记成 DONE。harness 正文只直接调用一次
        release_downstream 并把返回码打成一行。"""
        text = pool(card("BASE-X", status="done — commit abc", gate=False))
        body = (
            "if release_downstream; then echo \"RELEASE_RC=0\"; "
            "else echo \"RELEASE_RC=nonzero\"; fi"
        )
        repo, home, script = _make_harness_repo(
            tmp_path, text, body, with_resolver=False,
            functions=("release_downstream",), result_status="PASS",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        out = result.stdout + result.stderr
        assert "RELEASE_RC=nonzero" in out
        assert "RELEASE_RC=0" not in out
        assert (
            "[AUTO-007] task_dependency_resolver.py missing — refusing to "
            "release without the resolver (ADR-008)" in out
        )
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text

    def test_loop_tail_stops_batch_on_release_blocked(self, tmp_path):
        tail = LOOP_TEXT.split(
            "# --- Count and decide whether to continue ---", 1)[1]
        harness = "\n".join([
            "set -euo pipefail",
            'log() { echo "[AUTO] $*"; }',
            'err() { echo "[AUTO-ERR] $*" >&2; }',
            'TASK_ID="BASE-X"',
            'COMMIT_HASH=abc1234',
            'ISSUES_LOG=()',
            'COMPLETED_TASKS=0',
            'FAILED_TASKS=0',
            'AUTO_DEV_MAX_TASKS=0',
            'RESULT_STATUS="RELEASE_BLOCKED"',
            "for _it in 1; do",
            tail.rstrip("\n"),
            "done",
            'if [ "$FAILED_TASKS" -gt 0 ]; then exit 1; fi',
            "exit 0",
        ])
        script = tmp_path / "tail.sh"
        script.write_text(harness, encoding="utf-8")
        home = tmp_path / "home"
        home.mkdir()
        result = _run(["bash", str(script)], home=home)
        assert result.returncode == 1
        assert "stopping batch before claiming any further task" in (
            result.stdout + result.stderr)
        assert "Failed: 1" in result.stdout

    def test_loop_tail_chained_after_failed_release(self, tmp_path):
        """与 mark_done_and_release 串起来（失败场景）：done 已提交 →
        RELEASE_BLOCKED → 循环尾部停止，退出码 1。"""
        tail = LOOP_TEXT.split(
            "# --- Count and decide whether to continue ---", 1)[1]
        text = pool(
            card("BASE-X", status="in_progress — claimed RUN-1", gate=False),
            card("CHILD", status="blocked-auto — 等待 BASE-X", gate=False,
                 deps=["BASE-X"], release=True, dup_release=True),
        )
        repo, home, script = _make_harness_repo(tmp_path, text, "\n".join([
            'if ! mark_done_and_release; then',
            '    log "returned non-zero: $RESULT_STATUS"',
            'fi',
            "COMPLETED_TASKS=0",
            "FAILED_TASKS=0",
            "AUTO_DEV_MAX_TASKS=0",
            "for _it in 1; do",
            tail.rstrip("\n"),
            "done",
            'if [ "$FAILED_TASKS" -gt 0 ]; then exit 1; fi',
        ]))
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        out = result.stdout + result.stderr
        assert "returned non-zero: RELEASE_BLOCKED" in result.stdout
        assert "stopping batch before claiming any further task" in out
        assert "Failed: 1" in result.stdout
        assert "docs: mark BASE-X done after auto run" in _git_log(repo)

    def test_writer_blocked_human_from_false_sets_true(self, tmp_path):
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1",
                         gate=False))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "blocked-human — NEEDS_HUMAN, see RUN-1"',
            functions=("update_task_status",),
            result_status="NEEDS_HUMAN",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：blocked-human — NEEDS_HUMAN, see RUN-1" in tasks
        assert "- **human_gate**：true" in tasks

    def test_writer_blocked_human_inserts_field_when_missing(self, tmp_path):
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1"))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "blocked-human — NEEDS_HUMAN, see RUN-1"',
            functions=("update_task_status",),
            result_status="NEEDS_HUMAN",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        # 插入位置：状态行紧接的下一行
        assert (
            "- **状态**：blocked-human — NEEDS_HUMAN, see RUN-1\n"
            "- **human_gate**：true"
        ) in tasks

    def test_writer_done_keeps_false_field(self, tmp_path):
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1",
                         gate=False))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "done -- commit abc"',
            functions=("update_task_status",),
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc" in tasks
        assert "- **human_gate**：false" in tasks  # 字段不被改动

    @pytest.mark.parametrize(
        "gate",
        [pytest.param("true", id="true"),
         pytest.param("unset", id="missing"),
         pytest.param("True", id="illegal")],
    )
    def test_writer_done_refused_without_explicit_false(
        self, tmp_path, gate,
    ):
        kw = {} if gate == "unset" else {"gate": gate}
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1", **kw))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "done -- commit abc"',
            functions=("update_task_status",),
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 1, gate
        assert "human_gate must be explicit false" in (
            result.stdout + result.stderr)
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text

    def test_writer_in_progress_does_not_touch_field(self, tmp_path):
        text = pool(card("BASE-X", status="done — commit old", gate=False))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "in_progress — claimed RUN-9"',
            functions=("update_task_status",),
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        tasks = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：in_progress — claimed RUN-9" in tasks
        assert "- **human_gate**：false" in tasks

    def test_writer_refuses_duplicate_gate_lines(self, tmp_path):
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1",
                         gate="false", dup_gate=True))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "done -- commit abc"',
            functions=("update_task_status",),
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "multiple human_gate lines" in (
            result.stdout + result.stderr)
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text

    def test_writer_blocked_human_refuses_duplicate_gate_lines(self, tmp_path):
        """B：blocked-human 写入分支的多行拒绝也要有——两行 human_gate
        时退出码 1、文件逐字节不变。删掉该分支的 `len(gate_lines) > 1`
        拒绝这里变红。"""
        text = pool(card("BASE-X", status="in_progress — claimed RUN-1",
                         gate="false", dup_gate=True))
        repo, home, script = _make_harness_repo(
            tmp_path, text,
            'update_task_status "blocked-human — NEEDS_HUMAN, see RUN-1"',
            functions=("update_task_status",),
            result_status="NEEDS_HUMAN",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "multiple human_gate lines" in (
            result.stdout + result.stderr)
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text

    def test_writer_case_insensitive_field_name_done_kept(self, tmp_path):
        """D6：字段名大小写不敏感——混合大小写的字段行被识别为恰好一行
        合法 false，done 写入成功且该行原样保留。"""
        text = (
            "### BASE-X: 任务 (P1)\n"
            "- **状态**：in_progress — claimed RUN-1\n"
            "- **Human_Gate**：false\n"
        )
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "done -- commit abc"',
            functions=("update_task_status",),
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit abc" in after
        assert "- **Human_Gate**：false" in after  # 原样保留，不改大小写

    def test_writer_blocked_human_updates_mixed_case_line_in_place(
        self, tmp_path,
    ):
        """D6：blocked-human 写入对混合大小写的已有行原位改值，不新增行
        （新增行会让解析器判重复字段）。"""
        text = (
            "### BASE-X: 任务 (P1)\n"
            "- **状态**：in_progress — claimed RUN-1\n"
            "- **Human_Gate**：false\n"
        )
        repo, home, script = _make_harness_repo(
            tmp_path, text,
            'update_task_status "blocked-human — NEEDS_HUMAN, see RUN-1"',
            functions=("update_task_status",),
            result_status="NEEDS_HUMAN",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **Human_Gate**：true" in after
        assert "- **Human_Gate**：false" not in after
        assert after.count("uman_Gate") == 1  # 原位改值，没有插入第二行

    def test_writer_blocked_human_replaces_empty_value_line_only(
        self, tmp_path,
    ):
        r"""D7：已有空值行 `- **human_gate**：` 时替换只吃本行——下一行
        逐字节保留（旧模式 `\s*.*` 会吞掉下一行，这里变红）。"""
        text = (
            "### BASE-X: 任务 (P1)\n"
            "- **状态**：in_progress — claimed RUN-1\n"
            "- **human_gate**：\n"
            "- **auto_release**：false\n"
        )
        repo, home, script = _make_harness_repo(
            tmp_path, text,
            'update_task_status "blocked-human — NEEDS_HUMAN, see RUN-1"',
            functions=("update_task_status",),
            result_status="NEEDS_HUMAN",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 0, result.stderr
        after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert after == (
            "### BASE-X: 任务 (P1)\n"
            "- **状态**：blocked-human — NEEDS_HUMAN, see RUN-1\n"
            "- **human_gate**：true\n"
            "- **auto_release**：false\n"
        )

    def test_git_commit_failure_fails_harness(self, tmp_path):
        """C5：`git commit -m "docs: mark …" || exit 1` —— pre-commit
        钩子 exit 1 时 harness 必须以退出码 1 结束，不再继续。"""
        repo, home, script = _make_harness_repo(
            tmp_path, PASS_POOL, MARK_DONE_BODY)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "final RESULT_STATUS=DONE" not in result.stdout

    def test_writer_refuses_missing_task(self, tmp_path):
        text = pool(card("OTHER", status="ready", gate=False))
        repo, home, script = _make_harness_repo(
            tmp_path, text, 'update_task_status "done -- commit abc"',
            functions=("update_task_status",),
            task_id="BASE-X",
        )
        result = _run_harness(repo, home, script)
        assert result.returncode == 1
        assert "task BASE-X not found" in (result.stdout + result.stderr)


# ────────────────────────────────────────────────────────────────────
# 10. Static pins
# ────────────────────────────────────────────────────────────────────

class TestStaticPins:
    EXPECTED_STATUS_WRITES = (
        'update_task_status "done -- commit ${COMMIT_HASH}" || exit 1',
        "update_task_status \"blocked-human — NEEDS_HUMAN, local knowledge "
        "preflight failed, see docs/task_runs/$RUN_ID\"",
        'update_task_status "in_progress — claimed $RUN_ID"',
        'update_task_status "blocked-human — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"',
    )

    def test_status_write_call_sites_exact(self):
        """C3 静态钉：`update_task_status "` 的调用点恰好四处，文字精确
        ——删除/改写任何一处（含知识库预检与领取写入）这里变红。"""
        lines = [
            ln.strip() for ln in LOOP_TEXT.splitlines()
            if 'update_task_status "' in ln
        ]
        assert sorted(lines) == sorted(self.EXPECTED_STATUS_WRITES), lines

    def test_all_blocked_status_writes_are_blocked_human(self):
        """脚本里 `update_task_status "blocked` 的出现必须全部以
        `blocked-human — ` 开头。"""
        writes = [
            w for w in self.EXPECTED_STATUS_WRITES if '"blocked' in w
        ]
        assert len(writes) == 2
        for w in writes:
            assert w.startswith('update_task_status "blocked-human — '), w

    def test_mark_done_and_release_call_site_is_condition_context(self):
        assert "if ! mark_done_and_release" in LOOP_TEXT

    def test_claim_call_site_has_explicit_failure_guard(self):
        """r6：`TASK_LINE=$(parse_ready_tasks)` 必须带显式 `|| { … exit 1; }`
        守卫与空输出守卫——claim 失败不得只靠 set -e 传播。行首锚定匹配，
        不会误命中注释行。"""
        claim_lines = re.findall(
            r"^TASK_LINE=\$\(parse_ready_tasks\)[^\n]*", LOOP_TEXT, re.M)
        assert len(claim_lines) == 1, claim_lines
        assert claim_lines[0] == (
            'TASK_LINE=$(parse_ready_tasks) || { err "[AUTO-007] claim '
            'failed; stopping batch for human review"; exit 1; }'
        )
        assert 'if [ -z "$TASK_LINE" ]; then' in LOOP_TEXT
        assert (
            'err "[AUTO-007] claim returned nothing; stopping batch for '
            'human review"' in LOOP_TEXT
        )

    def test_loop_has_no_legacy_picker_or_warn_and_continue(self):
        assert "parse_ready_tasks_legacy" not in LOOP_TEXT
        assert "falling back to the legacy picker" not in LOOP_TEXT
        assert "release step exited" not in LOOP_TEXT

    def test_both_scripts_carry_auto009_marker(self):
        assert "# [AUTO-009] explicit_human_gate" in LOOP_TEXT
        assert "# [AUTO-009] explicit_human_gate" in (
            RESOLVER.read_text(encoding="utf-8"))

    def test_update_task_status_is_a_thin_wrapper(self):
        """B1：状态写入协议只在解析器的 write-status 里实现一份。"""
        assert 'write-status' in LOOP_TEXT
        assert '--task-id "$TASK_ID" --status "$status_text"' in LOOP_TEXT
        funcs = _shell_functions(Path("/tmp"), "update_task_status")
        body = funcs["update_task_status"]
        assert "PYEOF" not in body  # 旧 heredoc 已整段删除
        assert "write-status" in body

    def test_issuelog_expansion_is_bash32_safe(self):
        """B2：`set -u` 下空数组不得崩——两处 for 循环用受保护展开，
        且脚本顶部有已声明的空数组。"""
        assert 'for issue in "${ISSUES_LOG[@]}"; do' not in LOOP_TEXT
        assert LOOP_TEXT.count(
            'for issue in ${ISSUES_LOG[@]+"${ISSUES_LOG[@]}"}; do') == 2
        assert re.search(r"^ISSUES_LOG=\(\)", LOOP_TEXT, re.M) is not None
