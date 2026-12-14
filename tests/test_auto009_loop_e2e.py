# [AUTO-009] explicit_human_gate
"""End-to-end regressions for the REAL auto_dev_loop.sh copy in a tmp git
repo (2026-12-09 review round 4).

The review proved the harness feasible: fake opencode / codex / pytest stubs
let the whole batch run in seconds. Every scenario asserts card status,
human_gate fields, exit code and key output; each run finishes well under
60 seconds.

Scenarios:

  1. PASS full chain: claim → in_progress → tests → review → impl commit →
     done -- commit → release → docs commit.
  2. NEEDS_HUMAN full chain (review findings exhaust both rounds): the task
     must end blocked-human + human_gate true, the batch must exit 1 and
     never continue to the next task; no bash 3.2 ``unbound variable``
     crash before the write (B2).
  3. A claim failure (ready+true conflict in the pool) is never treated as
     ``NONE``: the batch aborts with a non-zero exit and TASKS.md stays
     byte-identical.
  4. Release failure stops the batch: the claimed task's done state is
     committed, RELEASE_BLOCKED is reported exactly once, the next task is
     never claimed.
  5. Missing resolver: the batch refuses to run; TASKS.md untouched.
  6. Test failures exhaust both rounds: same NEEDS_HUMAN conclusions as
     scenario 2.
  7. Claim returning empty output (broken resolver stub exiting 0): the
     explicit claim-site guard stops the batch; no run archive is created
     and TASKS.md stays byte-identical.
  8. Two-task batch (AUTO_DEV_MAX_TASKS=2): both cards are written done,
     two docs commits, Completed: 2, exit 0.
  9. KB- prefixed card fails the local knowledge preflight: the card is
     written blocked-human + field true, batch exits 1, summary says
     NEEDS_HUMAN, SECOND untouched.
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
LOOP_SCRIPT = SCRIPTS_DIR / "auto_dev_loop.sh"
RESOLVER = SCRIPTS_DIR / "task_dependency_resolver.py"


def card(task_id, title="任务", prio="1", status="ready", gate="unset",
         deps=(), release=False, tests=None) -> str:
    lines = [f"### {task_id}: {title} (P{prio})"]
    lines.append(f"- **优先级**：P{prio}")
    lines.append(f"- **状态**：{status}")
    if tests:
        lines.append(f"- **验证方式**：`{tests}`")
    if deps:
        lines.append("- **depends_on**：" + ", ".join(deps))
    if release:
        lines.append("- **auto_release**：true")
    if gate != "unset":
        lines.append("- **human_gate**：" + ("true" if gate is True else "false"))
    return "\n".join(lines)


def pool(*cards) -> str:
    return "# 任务池\n\n" + "\n\n".join(cards) + "\n"


def _make_e2e_repo(tmp_path: Path, tasks_text: str, *, with_resolver=True,
                   patch_release=False, stub_resolver=False):
    """Tmp git repo with the REAL loop script + resolver copies and inert
    stubs for every external tool the loop may invoke."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "bin").mkdir()
    (repo / ".venv" / "bin").mkdir(parents=True)
    for d in ("tests", "tradingagents", "api", "frontend", "scheduler", "docs"):
        (repo / d).mkdir(exist_ok=True)
        (repo / d / ".gitkeep").write_text("", encoding="utf-8")
    shutil.copy2(LOOP_SCRIPT, repo / "scripts" / "auto_dev_loop.sh")
    if with_resolver:
        if stub_resolver:
            # r6 场景 7：解析器副本换成“不打印、退出码 0”的桩——必须在
            # git init 之前做，保持工作树干净。桩内容必须是合法 Python
            # 且无输出（parse_ready_tasks 用 python3 直接执行它）：空文件
            # 被 python3 执行即退出 0 且不打印。
            stub = repo / "scripts" / "task_dependency_resolver.py"
            stub.write_text("", encoding="utf-8")
            stub.chmod(0o755)
        else:
            shutil.copy2(RESOLVER, repo / "scripts" / "task_dependency_resolver.py")
        if patch_release:
            # 复制后、git init 前打补丁，保持工作树干净
            resolver_copy = repo / "scripts" / "task_dependency_resolver.py"
            patched = resolver_copy.read_text(encoding="utf-8").replace(
                'if __name__ == "__main__":',
                "\n# [e2e-harness] simulate permanent release failure\n"
                "def cmd_release(args):\n"
                "    import sys\n"
                "    print('[e2e] simulated release failure', file=sys.stderr)\n"
                "    return 1\n\n"
                'if __name__ == "__main__":',
            )
            resolver_copy.write_text(patched, encoding="utf-8")

    guard = repo / "scripts" / "primary_worktree_guard.sh"
    guard.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    guard.chmod(0o755)

    parser_stub = repo / "scripts" / "parse_codex_review.py"
    parser_stub.write_text(
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "sys.exit(int(os.environ.get('FAKE_REVIEW_EXIT', '0')))\n",
        encoding="utf-8",
    )

    opencode = repo / "bin" / "opencode"
    opencode.write_text(
        "#!/usr/bin/env bash\n"
        'case "${1:-}" in\n'
        '  --help) echo "usage: opencode run [prompt]"; exit 0 ;;\n'
        '  --version) echo "opencode 1.0-fake"; exit 0 ;;\n'
        '  run) cat > /dev/null; exit 0 ;;\n'
        "esac\n"
        "exit 0\n",
        encoding="utf-8",
    )
    opencode.chmod(0o755)

    codex = repo / "bin" / "codex"
    codex.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "${1:-}" = "review" ] && [ "${2:-}" = "--help" ]; then exit 0; fi\n'
        'if [ "${1:-}" = "review" ] && [ "${2:-}" = "--uncommitted" ]; then\n'
        '    echo "No P0/P1/P2 findings.";\n'
        "    exit 0;\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    codex.chmod(0o755)

    activate = repo / ".venv" / "bin" / "activate"
    activate.write_text(f'export PATH="{repo}/.venv/bin:$PATH"\n', encoding="utf-8")
    # r9 备注：这个假 pytest 桩失败时固定打印含 FAILED 的文本——它
    # 掩盖了循环脚本的一个既有缺陷（测试输出不含 FAILED / ERROR /
    # AssertionError 时脚本直接退出、不写 blocked-human），该缺陷
    # 不在本卡范围（见 r2 复审报告）。
    pytest_stub = repo / ".venv" / "bin" / "pytest"
    pytest_stub.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "${1:-}" = "--version" ]; then echo "pytest 8.0.0-fake"; fi\n'
        'if [ -n "${FAKE_TEST_EXIT:-}" ] && [ "${FAKE_TEST_EXIT}" != "0" ]; then\n'
        '    echo "FAILED: fake test failure";\n'
        '    exit "${FAKE_TEST_EXIT}";\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    pytest_stub.chmod(0o755)

    (repo / "docs" / "TASKS.md").write_text(tasks_text, encoding="utf-8")
    (repo / "docs" / "DEVLOG.md").write_text("# Devlog\n", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "T"],
                   cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t"],
                   cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"],
                   cwd=repo, check=True, capture_output=True)
    return repo, home


def _run_loop(repo: Path, home: Path, extra_env: dict[str, str] | None = None):
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["AUTO_DEV_OPENCODE_BIN"] = str(repo / "bin" / "opencode")
    env["AUTO_DEV_CODEX_BIN"] = str(repo / "bin" / "codex")
    env["AUTO_DEV_MAX_TASKS"] = "1"
    env.pop("ZAI_API_KEY", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", "scripts/auto_dev_loop.sh"],
        capture_output=True, text=True, check=False,
        cwd=str(repo), env=env, timeout=60,
    )


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout


PASS_POOL = pool(
    card("X", tests="pytest --version", gate=False),
    card("C", status="blocked-auto — 等待 X", gate=False,
         deps=["X"], release=True),
)


class TestLoopEndToEnd:
    def test_scenario_1_pass_full_chain(self, tmp_path):
        repo, home = _make_e2e_repo(tmp_path, PASS_POOL)
        result = _run_loop(repo, home)
        assert result.returncode == 0, result.stdout + result.stderr
        out = result.stdout
        assert "Completed: 1" in out
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        # X 写成 done -- commit <提交号>，字段仍 false
        assert "- **状态**：done -- commit " in tasks_after
        x_section = tasks_after.split("### X:", 1)[1].split("###", 1)[0]
        assert "- **human_gate**：false" in x_section
        # r9 E：整行精确断言（不得拼回领取状态的尾巴）
        done_lines = [l for l in x_section.splitlines()
                      if l.startswith("- **状态**：done -- commit ")]
        assert len(done_lines) == 1
        assert re.fullmatch(r"- \*\*状态\*\*：done -- commit [0-9a-f]+",
                            done_lines[0]), done_lines[0]
        # C 被释放成 ready
        c_section = tasks_after.split("### C:", 1)[1].split("###", 1)[0]
        assert "- **状态**：ready" in c_section
        # 两个提交：实现提交与 docs 提交
        log = _git(repo, "log", "--oneline")
        assert "docs: mark X done after auto run" in log
        impl_line = next(
            ln for ln in log.splitlines() if "auto: X" in ln)
        impl_hash = impl_line.split()[0]
        impl_tasks = _git(repo, "show", f"{impl_hash}:docs/TASKS.md")
        # 实现提交里 X 处于领取态（领取写入被真实执行）
        assert "- **状态**：in_progress — claimed" in impl_tasks.split(
            "### X:", 1)[1].split("###", 1)[0]

    def test_scenario_2_review_findings_exhausted_needs_human(self, tmp_path):
        """B2：NEEDS_HUMAN 收尾在写 blocked-human + true 之前不得因空
        ISSUES_LOG 在 bash 3.2 下崩溃（修复前此场景红：unbound variable、
        退出码 0、卡片停在 in_progress）。"""
        text = pool(
            card("X", tests="pytest --version", gate=False),
            card("SECOND", gate=False),
        )
        repo, home = _make_e2e_repo(tmp_path, text)
        result = _run_loop(repo, home, {"FAKE_REVIEW_EXIT": "10"})
        out = result.stdout + result.stderr
        assert result.returncode == 1, out
        assert "Needs human intervention" in out
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        x_section = tasks_after.split("### X:", 1)[1].split("###", 1)[0]
        assert "- **状态**：blocked-human — NEEDS_HUMAN" in x_section
        # r9 E：整行精确断言
        bh_lines = [l for l in x_section.splitlines()
                    if l.startswith("- **状态**：blocked-human")]
        assert len(bh_lines) == 1
        assert re.fullmatch(
            r"- \*\*状态\*\*：blocked-human — NEEDS_HUMAN, "
            r"see docs/task_runs/\S+", bh_lines[0]), bh_lines[0]
        assert "- **human_gate**：true" in x_section
        second_section = tasks_after.split("### SECOND:", 1)[1].split("###", 1)[0]
        assert "- **状态**：ready" in second_section
        assert "unbound variable" not in out
        assert "Failed: 1" in result.stdout

    def test_scenario_3_claim_failure_is_not_none(self, tmp_path):
        text = pool(
            card("GATE", status="ready", gate=True),
            card("OK", gate=False),
        )
        f_text = text
        repo, home = _make_e2e_repo(tmp_path, text)
        result = _run_loop(repo, home)
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert "No status=ready tasks found." not in out
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == f_text
        # r6：claim 失败被吞掉（|| true）时批次会以空任务号继续——不得
        # 出现领取回显，也不得建出任何运行档案。
        assert "Selected task:" not in result.stdout
        task_runs = repo / "docs" / "task_runs"
        assert task_runs.is_dir() and not any(task_runs.iterdir())
        # r7：区分领取调用点的两道防线——真实 claim 失败必须报
        # "claim failed"（解析器空输出走的是另一条 "claim returned
        # nothing" 防线）；claim 被吞掉后这里只剩空输出守卫的报文，变红。
        assert "claim failed; stopping batch for human review" in result.stderr

    def test_scenario_7_claim_empty_output_stops_batch(self, tmp_path):
        """r6：解析器副本被换成“不打印、退出码 0”的桩 → 空输出守卫必须
        停住批次（无 Selected task 回显、无运行档案、TASKS.md 不变）。
        删掉空输出守卫这条变红。"""
        text = pool(card("X", tests="pytest --version", gate=False))
        repo, home = _make_e2e_repo(tmp_path, text, stub_resolver=True)
        result = _run_loop(repo, home)
        out = result.stdout + result.stderr
        assert result.returncode != 0, out
        assert "claim returned nothing" in out
        assert "Selected task:" not in result.stdout
        task_runs = repo / "docs" / "task_runs"
        assert task_runs.is_dir() and not any(task_runs.iterdir())
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == text

    def test_scenario_8_two_task_batch(self, tmp_path):
        """r9 I：AUTO_DEV_MAX_TASKS=2 的两任务批次——两张卡都写成 done、
        两个 docs 提交、Completed: 2、退出码 0（此前七个场景都是
        MAX_TASKS=1，连续做两个任务的路径没有用例）。"""
        text = pool(
            card("X", prio="1", tests="pytest --version", gate=False),
            card("Y", prio="2", tests="pytest --version", gate=False),
        )
        repo, home = _make_e2e_repo(tmp_path, text)
        result = _run_loop(repo, home, {"AUTO_DEV_MAX_TASKS": "2"})
        out = result.stdout + result.stderr
        assert result.returncode == 0, out
        assert "Completed: 2" in result.stdout
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        x_section = tasks_after.split("### X:", 1)[1].split("###", 1)[0]
        y_section = tasks_after.split("### Y:", 1)[1].split("###", 1)[0]
        assert "- **状态**：done -- commit " in x_section
        assert "- **状态**：done -- commit " in y_section
        assert "- **human_gate**：false" in x_section
        assert "- **human_gate**：false" in y_section
        log = _git(repo, "log", "--oneline")
        assert log.count("docs: mark X done after auto run") == 1
        assert log.count("docs: mark Y done after auto run") == 1

    def test_scenario_9_kb_preflight_failure_writes_blocked_human(self, tmp_path):
        """r9 I：KB- 前缀卡触发本地知识预检失败（HOME 指临时目录、知识库
        根不存在）→ 该卡写 blocked-human + 字段 true、批次退出 1、summary
        写 NEEDS_HUMAN、SECOND 未被动。删掉预检失败分支里的
        update_task_status 那一行，这条变红。"""
        text = pool(
            card("KB-DEMO", prio="1", tests="pytest --version", gate=False),
            card("SECOND", prio="2", gate=False),
        )
        repo, home = _make_e2e_repo(tmp_path, text)
        result = _run_loop(repo, home)
        out = result.stdout + result.stderr
        assert result.returncode == 1, out
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        kb_section = tasks_after.split("### KB-DEMO:", 1)[1].split("###", 1)[0]
        assert "- **状态**：blocked-human — NEEDS_HUMAN, local knowledge preflight failed" in kb_section
        assert "- **human_gate**：true" in kb_section
        second_section = tasks_after.split("### SECOND:", 1)[1].split("###", 1)[0]
        assert "- **状态**：ready" in second_section
        assert "- **human_gate**：false" in second_section
        run_dirs = list((repo / "docs" / "task_runs").iterdir())
        assert len(run_dirs) == 1, run_dirs
        summary = (run_dirs[0] / "summary.md").read_text(encoding="utf-8")
        assert "NEEDS_HUMAN" in summary

    def test_scenario_4_release_failure_stops_batch(self, tmp_path):
        """release 恒失败（副本解析器的 release 子命令被桩成退出 1）→
        done 已提交、RELEASE_BLOCKED 恰一次、下一张未被领取。

        触发方式说明：claim/release 闭包校验对称（ADR-008），任何会让
        release 拒绝的下游元数据问题也会先让 claim 失败（X 不会被领取、
        done 无从提交），因此端到端只能以 release 基础设施失败的形式模拟
        ——与复审报告的"release 恒失败"证据同构。
        """
        text = pool(
            card("X", tests="pytest --version", gate=False),
            card("CHILD", status="blocked-auto — 等待 X", gate=False,
                 deps=["X"], release=True),
            card("SECOND", gate=False),
        )
        repo, home = _make_e2e_repo(tmp_path, text, patch_release=True)
        result = _run_loop(repo, home)
        out = result.stdout + result.stderr
        assert result.returncode == 1, out
        assert out.count("Status: RELEASE_BLOCKED") == 1
        assert "docs: mark X done after auto run" in _git(repo, "log", "--oneline")
        # r9 H：档案如实记录——summary 同时含原 PASS 与追加的
        # RELEASE_BLOCKED，DEVLOG 有 Release Blocked 条目。
        # 运行档案目录名动态生成：直接搜索唯一一个 task_runs 子目录
        run_dirs = list((repo / "docs" / "task_runs").iterdir())
        assert len(run_dirs) == 1, run_dirs
        summary = (run_dirs[0] / "summary.md").read_text(encoding="utf-8")
        assert "Final status: PASS" in summary
        assert "Final status (updated): RELEASE_BLOCKED" in summary
        assert "## Release" in summary
        devlog = (repo / "docs" / "DEVLOG.md").read_text(encoding="utf-8")
        assert "Release Blocked" in devlog
        assert "RELEASE_BLOCKED NEEDS_HUMAN" in devlog
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        assert "- **状态**：done -- commit " in tasks_after
        child_section = tasks_after.split("### CHILD:", 1)[1].split("###", 1)[0]
        assert "- **状态**：blocked-auto — 等待 X" in child_section
        second_section = tasks_after.split("### SECOND:", 1)[1].split("###", 1)[0]
        assert "- **状态**：ready" in second_section

    def test_scenario_5_missing_resolver_refuses(self, tmp_path):
        text = pool(card("X", tests="pytest --version", gate=False))
        repo, home = _make_e2e_repo(tmp_path, text, with_resolver=False)
        before = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        result = _run_loop(repo, home)
        assert result.returncode != 0
        assert (repo / "docs" / "TASKS.md").read_text(
            encoding="utf-8") == before
        assert "refusing to fall back" in result.stderr

    def test_scenario_6_test_failures_exhaust_rounds(self, tmp_path):
        text = pool(
            card("X", tests="pytest --version", gate=False),
            card("SECOND", gate=False),
        )
        repo, home = _make_e2e_repo(tmp_path, text)
        result = _run_loop(repo, home, {"FAKE_TEST_EXIT": "1"})
        out = result.stdout + result.stderr
        assert result.returncode == 1, out
        assert "Needs human intervention" in out
        tasks_after = (repo / "docs" / "TASKS.md").read_text(encoding="utf-8")
        x_section = tasks_after.split("### X:", 1)[1].split("###", 1)[0]
        assert "- **状态**：blocked-human — NEEDS_HUMAN" in x_section
        assert "- **human_gate**：true" in x_section
        second_section = tasks_after.split("### SECOND:", 1)[1].split("###", 1)[0]
        assert "- **状态**：ready" in second_section
        assert "unbound variable" not in out
        assert "Failed: 1" in result.stdout
