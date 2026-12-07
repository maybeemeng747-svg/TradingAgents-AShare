# [ZCODE-GUARD isolated-pytest-tests]
"""Tests for scripts/isolated_pytest.sh.

Each test writes a small *inner* pytest file into ``tmp_path``, runs it
through the real script in a subprocess, and checks the isolation
contract of the child environment plus the temp-directory cleanup. The
inner tests never touch repository files or .env; the only live process
is the local pytest run itself.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "isolated_pytest.sh"

MARK_ENV_VAR = "ZCODE_GUARD_INNER_MARK"

INNER_ENV_TEST_SOURCE = '''import os
from pathlib import Path


def test_child_process_is_isolated(tmp_path):
    knowledge_root = os.environ["KNOWLEDGE_ROOT"]
    auto_dev_knowledge_root = os.environ["AUTO_DEV_KNOWLEDGE_ROOT"]
    assert knowledge_root, "KNOWLEDGE_ROOT must be set"
    assert auto_dev_knowledge_root, "AUTO_DEV_KNOWLEDGE_ROOT must be set"
    assert knowledge_root == auto_dev_knowledge_root
    kb = Path(knowledge_root)
    assert kb.is_dir()
    assert not any(kb.iterdir()), "knowledge root must start empty"

    database_url = os.environ["DATABASE_URL"]
    assert database_url.startswith("sqlite:///")
    assert "/tmp/" in database_url

    assert os.environ["TA_API_KEY"] == "fixture-fail-closed"
    assert os.environ["TA_VLM_API_KEY"] == "fixture-fail-closed"
    assert os.environ["OPENAI_API_KEY"] == "fixture-fail-closed"

    created = tmp_path / "inner-created-file.txt"
    created.write_text("inner", encoding="utf-8")
    print(f"INNER-CREATED {created}")
    Path(os.environ["ZCODE_GUARD_INNER_MARK"]).write_text(
        str(created), encoding="utf-8"
    )
'''

INNER_FAILING_TEST_SOURCE = '''def test_inner_always_fails():
    assert False, "deliberate inner failure"
'''


def _run_script(tmp_path: Path, *pytest_args: str) -> tuple[subprocess.CompletedProcess, Path]:
    mark = tmp_path / "inner-mark.txt"
    mark.write_text("", encoding="utf-8")
    env = dict(os.environ)
    env["PYTHON"] = sys.executable
    env[MARK_ENV_VAR] = str(mark)
    proc = subprocess.run(
        ["bash", str(SCRIPT), *pytest_args],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
        timeout=300,
        check=False,
    )
    return proc, mark


def test_isolated_pytest_provides_isolated_child_environment(tmp_path: Path) -> None:
    inner = tmp_path / "inner_test_env_contract.py"
    inner.write_text(INNER_ENV_TEST_SOURCE, encoding="utf-8")

    proc, mark = _run_script(tmp_path, "-s", str(inner))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert "1 passed" in proc.stdout, combined

    # The inner test printed the file it created inside its tmp_path.
    assert "INNER-CREATED" in proc.stdout, combined

    inner_created = mark.read_text(encoding="utf-8").strip()
    assert inner_created, "inner test must record the file it created"
    assert inner_created in proc.stdout, combined

    # The script's mktemp tree (basetemp, knowledge root, fixture db) is
    # removed on exit, including the file the inner test created there.
    assert not Path(inner_created).exists(), "inner temp files must be cleaned up"
    assert not Path(inner_created).parent.exists(), "inner tmp_path must be cleaned up"


def test_isolated_pytest_propagates_pytest_failure_exit_code(tmp_path: Path) -> None:
    inner = tmp_path / "inner_test_failing.py"
    inner.write_text(INNER_FAILING_TEST_SOURCE, encoding="utf-8")

    proc, _mark = _run_script(tmp_path, str(inner))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 1, combined
    assert "1 failed" in proc.stdout, combined
