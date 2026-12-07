# [ZCODE-GUARD subagent-guard-tests]
"""Tests for scripts/subagent_guard.py (scope / index / protected).

Everything runs inside a throwaway ``git init`` repo under ``tmp_path``;
no real repository file, .env content, database or network is touched.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

from scripts.subagent_guard import (
    EXIT_MISMATCH,
    EXIT_OK,
    EXIT_USAGE,
    _sha256_lines,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
GUARD = REPO_ROOT / "scripts" / "subagent_guard.py"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )


def _run_guard(*cli: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GUARD), *cli],
        capture_output=True,
        text=True,
        check=False,
        cwd=str(cwd) if cwd is not None else None,
    )


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    (repo / "a.txt").write_text("alpha\n", encoding="utf-8")
    sub = repo / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("bravo\n", encoding="utf-8")
    return repo


# ── scope ────────────────────────────────────────────────────────────────────


def test_scope_snapshot_is_stable(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    first = _run_guard("scope", "--", "a.txt", "sub/b.txt", cwd=repo)
    second = _run_guard("scope", "--", "a.txt", "sub/b.txt", cwd=repo)
    assert first.returncode == EXIT_OK
    assert first.returncode == second.returncode
    assert first.stdout == second.stdout

    lines = first.stdout.splitlines()
    assert lines[0] == f"{_sha(b'alpha\n')}  a.txt"
    assert lines[1] == f"{_sha(b'bravo\n')}  sub/b.txt"
    digest = lines[-1]
    assert digest.startswith("DIGEST ")
    assert digest.split(" ", 1)[1] == _sha256_lines(lines[:-1])


def test_scope_against_detects_modification(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    snap = tmp_path / "scope.snap"
    first = _run_guard("scope", "--", "a.txt", cwd=repo)
    assert first.returncode == EXIT_OK
    snap.write_text(first.stdout, encoding="utf-8")

    # Unchanged tree matches.
    unchanged = _run_guard("scope", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert unchanged.returncode == EXIT_OK

    # Modified content diverges.
    (repo / "a.txt").write_text("mutated\n", encoding="utf-8")
    modified = _run_guard("scope", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert modified.returncode == EXIT_MISMATCH
    assert "MODIFIED" in modified.stderr
    assert "a.txt" in modified.stderr


def test_scope_records_missing_file(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    missing = _run_guard("scope", "--", "ghost.txt", cwd=repo)
    assert missing.returncode == EXIT_OK
    assert "MISSING  ghost.txt" in missing.stdout.splitlines()

    # A file that disappears after the snapshot is also a mismatch.
    snap = tmp_path / "scope.snap"
    first = _run_guard("scope", "--", "a.txt", cwd=repo)
    snap.write_text(first.stdout, encoding="utf-8")
    (repo / "a.txt").unlink()
    after = _run_guard("scope", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert after.returncode == EXIT_MISMATCH
    assert "MODIFIED" in after.stderr


def test_scope_accepts_paths_starting_with_dash(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "-odd.txt").write_text("odd\n", encoding="utf-8")
    result = _run_guard("scope", "--", "-odd.txt", cwd=repo)
    assert result.returncode == EXIT_OK
    assert f"{_sha(b'odd\n')}  -odd.txt" in result.stdout.splitlines()


def test_scope_rejects_directory(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    result = _run_guard("scope", "--", "sub", cwd=repo)
    assert result.returncode == EXIT_USAGE
    assert "sub" in result.stderr


def test_scope_empty_path_list_is_a_usage_error(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    result = _run_guard("scope", "--", cwd=repo)
    assert result.returncode == EXIT_USAGE


# ── index ────────────────────────────────────────────────────────────────────


def test_index_hashes_staged_content_not_worktree(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _git(repo, "add", "a.txt")
    (repo / "a.txt").write_text("WORKTREE\n", encoding="utf-8")

    staged = subprocess.run(
        ["git", "-C", str(repo), "show", ":a.txt"],
        capture_output=True,
        check=True,
    ).stdout
    assert staged == b"alpha\n"

    result = _run_guard("index", "--", "a.txt", cwd=repo)
    assert result.returncode == EXIT_OK
    lines = result.stdout.splitlines()
    assert f"{_sha(staged)}  a.txt" in lines
    # The worktree content must NOT leak into the fingerprint.
    assert all(_sha(b"WORKTREE\n") != line.split("  ")[0] for line in lines[:-1])


def test_index_reports_missing_for_unstaged_file(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    # sub/b.txt exists in the worktree but was never staged.
    result = _run_guard("index", "--", "sub/b.txt", cwd=repo)
    assert result.returncode == EXIT_OK
    assert "MISSING  sub/b.txt" in result.stdout.splitlines()


def test_index_requires_a_git_repository(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.txt").write_text("alpha\n", encoding="utf-8")
    result = _run_guard("index", "--", "a.txt", cwd=plain)
    assert result.returncode == EXIT_USAGE


def test_index_empty_path_list_is_a_usage_error(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    result = _run_guard("index", "--", cwd=repo)
    assert result.returncode == EXIT_USAGE


def test_index_rejects_out_of_scope_staged_file(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _git(repo, "add", "a.txt")
    # Stage a file outside the reviewed scope after taking the snapshot.
    (repo / "extra.txt").write_text("extra\n", encoding="utf-8")
    _git(repo, "add", "extra.txt")
    snap = tmp_path / "scope.snap"
    snap.write_text(_run_guard("scope", "--", "a.txt", cwd=repo).stdout, encoding="utf-8")

    result = _run_guard("index", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert result.returncode == EXIT_MISMATCH
    assert "UNREVIEWED_STAGED extra.txt" in result.stderr


def test_index_allow_extra_tolerates_declared_wrapup_docs(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _git(repo, "add", "a.txt")
    (repo / "docs").mkdir()
    (repo / "docs" / "TASKS.md").write_text("tasks\n", encoding="utf-8")
    _git(repo, "add", "docs/TASKS.md")
    snap = tmp_path / "scope.snap"
    snap.write_text(_run_guard("scope", "--", "a.txt", cwd=repo).stdout, encoding="utf-8")

    without = _run_guard("index", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert without.returncode == EXIT_MISMATCH
    assert "UNREVIEWED_STAGED docs/TASKS.md" in without.stderr

    with_extra = _run_guard(
        "index", "--against", str(snap), "--allow-extra", "docs/TASKS.md",
        "--", "a.txt", cwd=repo,
    )
    assert with_extra.returncode == EXIT_OK
    assert with_extra.stderr == ""


def test_scope_refuses_env_like_paths(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    scope_env = _run_guard("scope", "--", ".env", cwd=repo)
    assert scope_env.returncode == EXIT_USAGE
    assert "secret-like" in scope_env.stderr

    index_env = _run_guard("index", "--", ".env", cwd=repo)
    assert index_env.returncode == EXIT_USAGE
    assert "secret-like" in index_env.stderr


# ── protected ────────────────────────────────────────────────────────────────


def _make_protected_tree(tmp_path: Path) -> Path:
    root = tmp_path / "protected-root"
    (root / "logs").mkdir(parents=True)
    (root / "eval_results").mkdir(parents=True)
    (root / "tradingagents.db").write_bytes(b"x" * 10)
    (root / "logs" / "svc.log").write_text("line1\n", encoding="utf-8")
    (root / "eval_results" / "r.json").write_text("{}", encoding="utf-8")
    # protected is fail closed about the root: it must be a git worktree.
    _git(root, "init")
    return root


def test_protected_rejects_missing_root(tmp_path: Path) -> None:
    result = _run_guard("protected", "--root", str(tmp_path / "does-not-exist"))
    assert result.returncode == EXIT_USAGE
    assert "does not exist" in result.stderr


def test_protected_rejects_non_git_root(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "tradingagents.db").write_bytes(b"x" * 10)
    result = _run_guard("protected", "--root", str(plain))
    assert result.returncode == EXIT_USAGE
    assert "not inside a git repository" in result.stderr


def test_protected_rejects_subdirectory_root(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    result = _run_guard("protected", "--root", str(repo / "sub"))
    assert result.returncode == EXIT_USAGE
    assert "not a git worktree root" in result.stderr


def test_protected_requires_git_repository_without_root(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    result = _run_guard("protected", cwd=plain)
    assert result.returncode == EXIT_USAGE
    assert "git repository" in result.stderr


def test_protected_covers_gitignored_nested_db_backups(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    backups = repo / "var" / "db_backups"
    backups.mkdir(parents=True)
    (repo / ".gitignore").write_text("var/\n", encoding="utf-8")
    (backups / "x.db").write_bytes(b"n" * 8)

    first = _run_guard("protected", "--root", str(repo))
    assert first.returncode == EXIT_OK
    nested_line = next(
        line for line in first.stdout.splitlines()
        if line.endswith("  var/db_backups/x.db")
    )
    assert nested_line.startswith("SIZE=8 MTIME=")

    snap = tmp_path / "protected.snap"
    snap.write_text(first.stdout, encoding="utf-8")

    time.sleep(0.02)
    (backups / "x.db").write_bytes(b"m" * 9)
    after = _run_guard("protected", "--against", str(snap), "--root", str(repo))
    assert after.returncode == EXIT_MISMATCH
    assert "var/db_backups/x.db" in after.stderr


def test_protected_nested_ignored_db_is_deduplicated(tmp_path: Path) -> None:
    # A root-level ignored db is caught by BOTH the root glob and git
    # ls-files; it must appear exactly once.
    repo = _init_repo(tmp_path)
    (repo / ".gitignore").write_text("*.db\n", encoding="utf-8")
    (repo / "tradeflow.db").write_bytes(b"d" * 4)
    result = _run_guard("protected", "--root", str(repo))
    assert result.returncode == EXIT_OK
    lines = [
        line for line in result.stdout.splitlines()
        if line.endswith("  tradeflow.db")
    ]
    assert len(lines) == 1


def test_protected_lines_cover_db_env_eval_and_logs(tmp_path: Path) -> None:
    root = _make_protected_tree(tmp_path)
    (root / ".env").write_text("SECRET_TOKEN=unique-marker-abc123\n", encoding="utf-8")
    (root / ".env.local").write_text("OTHER_TOKEN=unique-marker-xyz789\n", encoding="utf-8")

    result = _run_guard("protected", "--root", str(root))
    assert result.returncode == EXIT_OK
    lines = result.stdout.splitlines()
    content = lines[:-1]

    db_line = next(line for line in content if line.endswith("  tradingagents.db"))
    assert db_line.startswith("SIZE=10 MTIME=")

    assert any(line.endswith("  eval_results/r.json") for line in content)
    assert any(line.endswith("  .env") for line in content)
    assert any(line.endswith("  .env.local") for line in content)

    expected_logs = f"LOGS count=1 digest={_sha256_lines(['logs/svc.log'])}"
    assert expected_logs in content

    # Metadata-only fingerprinting: the secret content must never be printed.
    assert "unique-marker-abc123" not in result.stdout
    assert "unique-marker-xyz789" not in result.stdout

    digest = lines[-1]
    assert digest == f"DIGEST {_sha256_lines(content)}"


def test_protected_detects_db_size_and_mtime_change(tmp_path: Path) -> None:
    root = _make_protected_tree(tmp_path)
    snap = tmp_path / "protected.snap"
    first = _run_guard("protected", "--root", str(root))
    assert first.returncode == EXIT_OK
    snap.write_text(first.stdout, encoding="utf-8")

    # Different size.
    (root / "tradingagents.db").write_bytes(b"y" * 12)
    size_changed = _run_guard("protected", "--against", str(snap), "--root", str(root))
    assert size_changed.returncode == EXIT_MISMATCH
    assert "tradingagents.db" in size_changed.stderr

    # Same size, different content: only mtime can tell.
    snap.write_text(
        _run_guard("protected", "--root", str(root)).stdout, encoding="utf-8"
    )
    time.sleep(0.02)
    (root / "tradingagents.db").write_bytes(b"z" * 12)
    mtime_changed = _run_guard("protected", "--against", str(snap), "--root", str(root))
    assert mtime_changed.returncode == EXIT_MISMATCH
    assert "tradingagents.db" in mtime_changed.stderr


def test_protected_detects_deleted_log_file(tmp_path: Path) -> None:
    root = _make_protected_tree(tmp_path)
    snap = tmp_path / "protected.snap"
    first = _run_guard("protected", "--root", str(root))
    assert first.returncode == EXIT_OK
    snap.write_text(first.stdout, encoding="utf-8")

    (root / "logs" / "svc.log").unlink()
    after = _run_guard("protected", "--against", str(snap), "--root", str(root))
    assert after.returncode == EXIT_MISMATCH
    assert "LOGS count=0" in after.stderr


def test_protected_matches_when_nothing_changed(tmp_path: Path) -> None:
    root = _make_protected_tree(tmp_path)
    snap = tmp_path / "protected.snap"
    snap.write_text(_run_guard("protected", "--root", str(root)).stdout, encoding="utf-8")
    again = _run_guard("protected", "--against", str(snap), "--root", str(root))
    assert again.returncode == EXIT_OK


def test_protected_rejects_tampered_snapshot(tmp_path: Path) -> None:
    root = _make_protected_tree(tmp_path)
    snap = tmp_path / "protected.snap"
    snap.write_text(_run_guard("protected", "--root", str(root)).stdout, encoding="utf-8")
    original = snap.read_text(encoding="utf-8")
    snap.write_text(original.replace("SIZE=10", "SIZE=99"), encoding="utf-8")
    result = _run_guard("protected", "--against", str(snap), "--root", str(root))
    assert result.returncode == EXIT_USAGE
    assert "digest mismatch" in result.stderr


# ── snapshot trailer contract ────────────────────────────────────────────────


def test_scope_rejects_snapshot_without_digest_trailer(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    snap = tmp_path / "bad.snap"
    snap.write_text("deadbeef  a.txt\n", encoding="utf-8")
    result = _run_guard("scope", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert result.returncode == EXIT_USAGE
    assert "DIGEST" in result.stderr


def test_scope_rejects_non_utf8_snapshot(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    snap = tmp_path / "binary.snap"
    snap.write_bytes(b"\xff\xfe  a.txt\nDIGEST deadbeef\n")
    result = _run_guard("scope", "--against", str(snap), "--", "a.txt", cwd=repo)
    assert result.returncode == EXIT_USAGE
    assert "UTF-8" in result.stderr
