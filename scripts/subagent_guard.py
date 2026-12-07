#!/usr/bin/env python3
# [ZCODE-GUARD subagent-guard]
"""Mechanical fingerprint checks around subagent dispatch.

The write-capable flash-worker and the read-only independent-reviewer are
both constrained by prompt text only; nothing at the tool layer stops Bash
from writing anywhere. After a subagent returns, the orchestrating session
must therefore verify mechanically that the tree it is about to trust is
the tree it dispatched against. This tool provides three fingerprints,
each with an optional ``--against <snapshot>`` comparison (the snapshot is
the stdout of the same subcommand without ``--against``, saved by the
caller):

  scope     sha256 of the *current workspace* content of the given paths.
            ``MISSING`` is recorded for files that do not exist; passing a
            directory is an error (exit 2). Paths whose name starts with
            ``.env`` are refused (exit 2) — this tool must never read
            secret files. Used to bind a review verdict to an unchanged
            tree.

  index     sha256 of the *staged* content (``git show :<path>``) of the
            given paths. ``MISSING`` means the path is not in the index.
            With ``--against``, after the content comparison the FULL
            staged path list (``git diff --cached --name-only -z``) is
            checked: every staged path must be in PATHS or in the
            repeatable ``--allow-extra PATH`` list, otherwise
            ``UNREVIEWED_STAGED <path>`` is printed to stderr and the tool
            exits 1. Use ``--allow-extra`` to exempt wrap-up documents
            that legitimately change at commit time (``docs/TASKS.md``,
            ``docs/DEVLOG.md``, run archives under ``docs/task_runs/``).
            Used to confirm "what is about to be committed is exactly what
            was reviewed".

  protected Fingerprints of red-line paths that must never change during a
            task: ``tradingagents.db*`` / ``tradeflow.db*`` / ``.env`` /
            ``.env.*`` (size + mtime ONLY — the content is never read) and
            every file under ``eval_results/`` (relative path + size +
            mtime). Additionally, git-ignored database-like files anywhere
            in the tree (``git ls-files --others --ignored`` for ``*.db``,
            ``*.db-wal``, ``*.db-shm``, ``*.sqlite``, ``*.sqlite3``,
            ``.env``, ``.env.*`` — e.g. backups under ``var/db_backups/``)
            are recorded with the same SIZE/MTIME format, deduplicated
            against the root-glob results. ``logs/`` is hashed as the *set
            of file names* only (``LOGS count=<n> digest=<sha256 of the
            sorted name list>``) because a live service keeps appending to
            those files; the digest changes if history is deleted or
            renamed. ``protected`` is fail closed about the root: a
            missing ``--root`` directory, a root that is not a git
            worktree root, or running outside a git repository without
            ``--root`` is an error (exit 2) — never an empty snapshot.

Output format (sorted by path): one ``<fingerprint>  <path>`` line per
path, then a final ``DIGEST <sha256 of all preceding lines>``. Paths are
recorded relative to the git repository root (absolute only if outside
it), so take snapshots and comparisons with the same path list and from
the same repository root. The DIGEST is an UNKEYED hash: it detects
accidental truncation or editing of a snapshot file, but it does NOT
protect against deliberate tampering — anyone can recompute it after
modifying the content.

Exit codes: 0 = fingerprint saved or snapshot matches; 1 = snapshot
mismatch / unreviewed staged file (diff printed to stderr); 2 =
usage/operational error (empty path list, directory passed to scope,
unreadable/tampered/non-UTF-8 snapshot, not a git repository, bad or
missing ``--root``, ``.env``-like path passed to scope/index, OSError
while reading or stat-ing a fingerprinted file).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path


EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_USAGE = 2

_DIGEST_PREFIX = "DIGEST "
_LOGS_LINE_RE = re.compile(r"^LOGS count=\d+ digest=[0-9a-f]{64}$")
# Fingerprint line: content hash, MISSING marker, or size/mtime metadata,
# followed by two spaces and the (canonical) path.
_FINGERPRINT_LINE_RE = re.compile(
    r"^(?:[0-9a-f]{64}|MISSING|SIZE=\d+ MTIME=\d+)  (.+)$"
)

_DB_GLOBS = ("tradingagents.db*", "tradeflow.db*")
_ENV_GLOBS = (".env", ".env.*")
# Nested gitignored database/env files (backups like var/db_backups/*.db)
# that the repo-root glob never sees.
_IGNORED_REDLINE_PATHSPEC = (
    "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.sqlite3", ".env", ".env.*",
)


class GuardError(Exception):
    """Operational error that maps to exit code 2."""


# ── helpers ──────────────────────────────────────────────────────────────────

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_lines(lines: list[str]) -> str:
    """sha256 over the newline-terminated concatenation of ``lines``."""
    payload = "".join(line + "\n" for line in lines)
    return _sha256_bytes(payload.encode("utf-8"))


def _git_repo_root(cwd: str | None) -> Path | None:
    """Top of the current git worktree, or ``None`` outside a repository."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return Path(proc.stdout.strip())


def _resolve_base(cwd: str | None) -> Path:
    root = _git_repo_root(cwd)
    if root is not None:
        return root
    return Path(os.getcwd())


def _canonical_path(raw: str, base: Path) -> str:
    """Repo-root-relative posix path (absolute when outside the repo)."""
    abs_path = Path(os.path.abspath(raw))
    try:
        return abs_path.relative_to(base).as_posix()
    except ValueError:
        return abs_path.as_posix()


def _workspace_value(abs_path: Path) -> str:
    """sha256 of the current file content, or the MISSING marker."""
    if not abs_path.exists():
        return "MISSING"
    if abs_path.is_dir() or not abs_path.is_file():
        raise GuardError(f"not a regular file: {abs_path}")
    try:
        return _sha256_bytes(abs_path.read_bytes())
    except OSError as exc:
        raise GuardError(f"cannot read {abs_path}: {exc}") from exc


def _staged_value(rel_path: str, base: Path) -> str:
    """sha256 of the staged blob via ``git show :<path>``, else MISSING."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(base), "show", f":{rel_path}"],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise GuardError(f"cannot run git: {exc}") from exc
    if proc.returncode != 0:
        return "MISSING"
    return _sha256_bytes(proc.stdout)


def _staged_paths(base: Path) -> list[str]:
    """All paths currently in the git index (``git diff --cached``)."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(base), "diff", "--cached", "--name-only", "-z"],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise GuardError(f"cannot run git: {exc}") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GuardError(f"git diff --cached failed: {stderr}")
    return [
        raw for raw in proc.stdout.decode("utf-8", errors="replace").split("\0") if raw
    ]


def _refuse_env_like_path(raw: str, canon: str) -> None:
    """Refuse to read secret-like paths (scope/index hash file CONTENT)."""
    if Path(canon).name.startswith(".env"):
        raise GuardError(f"refusing to fingerprint a secret-like path: {raw}")


def build_fingerprint_lines(
    raw_paths: list[str],
    *,
    staged: bool,
    cwd: str | None = None,
) -> list[str]:
    """Fingerprint lines for scope (staged=False) / index (staged=True)."""
    if staged:
        # Fail closed: without a git repo every path would silently hash as
        # MISSING, which would fake "nothing staged" confidence.
        base = _git_repo_root(cwd)
        if base is None:
            raise GuardError("staged fingerprints require a git repository")
    else:
        base = _resolve_base(cwd)
    entries: list[tuple[str, str]] = []
    for raw in raw_paths:
        canon = _canonical_path(raw, base)
        _refuse_env_like_path(raw, canon)
        if staged:
            if canon.startswith("/"):
                raise GuardError(
                    f"path outside the repository cannot be staged-hashed: {raw}"
                )
            value = _staged_value(canon, base)
        else:
            value = _workspace_value(Path(os.path.abspath(raw)))
        entries.append((canon, f"{value}  {canon}"))
    entries.sort(key=lambda item: item[0])
    return [line for _, line in entries]


def _size_mtime_line(path: Path, root: Path) -> str:
    """Metadata-only fingerprint line — file content is never read here."""
    try:
        st = path.stat()
    except OSError as exc:
        raise GuardError(f"cannot stat red-line path {path}: {exc}") from exc
    rel = path.relative_to(root).as_posix()
    return f"SIZE={st.st_size} MTIME={st.st_mtime_ns}  {rel}"


def _ignored_redline_files(root: Path) -> list[Path]:
    """Gitignored DB/.env-like files anywhere in the tree (paths only)."""
    try:
        proc = subprocess.run(
            [
                "git", "-C", str(root), "ls-files", "-z",
                "--others", "--ignored", "--exclude-standard",
                "--", *_IGNORED_REDLINE_PATHSPEC,
            ],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise GuardError(f"cannot run git: {exc}") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GuardError(f"git ls-files failed: {stderr}")
    files: list[Path] = []
    for raw in proc.stdout.decode("utf-8", errors="replace").split("\0"):
        if not raw:
            continue
        path = root / raw
        if path.is_file():
            files.append(path)
    return files


def build_protected_lines(root: Path) -> list[str]:
    """Fingerprint lines for the red-line paths under ``root``."""
    root = Path(os.path.abspath(root))
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()

    patterns = _DB_GLOBS + _ENV_GLOBS
    for pattern in patterns:
        for path in root.glob(pattern):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel in seen:
                continue
            seen.add(rel)
            entries.append((rel, _size_mtime_line(path, root)))

    # Nested gitignored databases (e.g. var/db_backups/*.db) that the
    # repo-root glob misses. Same SIZE/MTIME format, deduplicated.
    for path in _ignored_redline_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        entries.append((rel, _size_mtime_line(path, root)))

    eval_dir = root / "eval_results"
    if eval_dir.is_dir():
        for path in eval_dir.rglob("*"):
            if path.is_file():
                entries.append(
                    (path.relative_to(root).as_posix(), _size_mtime_line(path, root))
                )

    # logs/: live service keeps appending, so mtime would churn on every
    # legit run. Hash the sorted set of file names instead — deleting or
    # renaming history still changes it, appends do not.
    log_names: list[str] = []
    logs_dir = root / "logs"
    if logs_dir.is_dir():
        log_names = sorted(
            path.relative_to(root).as_posix()
            for path in logs_dir.rglob("*")
            if path.is_file()
        )
    logs_line = f"LOGS count={len(log_names)} digest={_sha256_lines(log_names)}"

    entries.sort(key=lambda item: item[0])
    lines = [line for _, line in entries]
    lines.append(logs_line)
    return lines


# ── snapshot comparison ──────────────────────────────────────────────────────

def _load_snapshot(snapshot: Path) -> list[str]:
    """Read and validate a saved fingerprint; return its content lines."""
    try:
        text = snapshot.read_text(encoding="utf-8")
    except OSError as exc:
        raise GuardError(f"cannot read snapshot {snapshot}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise GuardError(f"snapshot {snapshot} is not valid UTF-8: {exc}") from exc
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or not lines[-1].startswith(_DIGEST_PREFIX):
        raise GuardError(f"snapshot {snapshot} has no DIGEST trailer")
    content, digest_line = lines[:-1], lines[-1]
    expected = digest_line[len(_DIGEST_PREFIX):].strip()
    if expected != _sha256_lines(content):
        raise GuardError(
            f"snapshot {snapshot} digest mismatch (truncated or tampered)"
        )
    return content


def _line_key(line: str) -> str:
    match = _FINGERPRINT_LINE_RE.match(line)
    if match:
        return match.group(1)
    if _LOGS_LINE_RE.match(line):
        return "LOGS"
    return line


def _diff_lines(old_lines: list[str], new_lines: list[str]) -> list[str]:
    old_by_key = {_line_key(line): line for line in old_lines}
    new_by_key = {_line_key(line): line for line in new_lines}
    report: list[str] = []
    for key, line in new_by_key.items():
        if key not in old_by_key:
            report.append(f"ADDED   {line}")
    for key, line in old_by_key.items():
        if key not in new_by_key:
            report.append(f"REMOVED {line}")
    for key, line in new_by_key.items():
        old_line = old_by_key.get(key)
        if old_line is not None and old_line != line:
            report.append(f"MODIFIED {key}\n    old: {old_line}\n    new: {line}")
    return report


def compare_against(snapshot: Path, current_lines: list[str]) -> int:
    old_lines = _load_snapshot(snapshot)
    if old_lines == current_lines:
        return EXIT_OK
    print(f"SNAPSHOT MISMATCH {snapshot}", file=sys.stderr)
    for entry in _diff_lines(old_lines, current_lines):
        print(entry, file=sys.stderr)
    return EXIT_MISMATCH


# ── commands ─────────────────────────────────────────────────────────────────

def _emit_fingerprint(content: list[str], against: Path | None) -> int:
    for line in content:
        print(line)
    print(f"{_DIGEST_PREFIX}{_sha256_lines(content)}")
    if against is not None:
        return compare_against(against, content)
    return EXIT_OK


def cmd_fingerprint(args: argparse.Namespace) -> int:
    content = build_fingerprint_lines(args.paths, staged=args.staged)
    status = _emit_fingerprint(content, args.against)
    if status != EXIT_OK:
        return status
    if args.staged and args.against is not None:
        # Content matched, but the staged SET may contain files outside the
        # reviewed scope. Fail closed: only PATHS and explicit --allow-extra
        # (wrap-up docs like docs/TASKS.md, docs/DEVLOG.md, run archives)
        # may be staged.
        base = _git_repo_root(None)
        if base is None:
            raise GuardError("staged fingerprints require a git repository")
        allowed = {_canonical_path(p, base) for p in args.paths}
        allowed |= {_canonical_path(p, base) for p in (args.allow_extra or [])}
        for staged_path in _staged_paths(base):
            if staged_path not in allowed:
                print(f"UNREVIEWED_STAGED {staged_path}", file=sys.stderr)
                status = EXIT_MISMATCH
    return status


def _require_git_worktree_root(root: Path) -> None:
    if not root.is_dir():
        raise GuardError(f"protected root does not exist: {root}")
    top = _git_repo_root(str(root))
    if top is None:
        raise GuardError(f"protected root is not inside a git repository: {root}")
    try:
        same = top.resolve() == root.resolve()
    except OSError:
        same = False
    if not same:
        raise GuardError(
            f"protected root is not a git worktree root (worktree root is {top}): {root}"
        )


def cmd_protected(args: argparse.Namespace) -> int:
    # Fail closed: a wrong --root must never yield an empty snapshot.
    if args.root is not None:
        root = Path(os.path.abspath(args.root))
        _require_git_worktree_root(root)
    else:
        root = _git_repo_root(None)
        if root is None:
            raise GuardError(
                "protected requires a git repository (run from inside one, or pass --root)"
            )
    content = build_protected_lines(root)
    return _emit_fingerprint(content, args.against)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Mechanical fingerprint checks around subagent dispatch "
            "(scope / index / protected)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scope = sub.add_parser(
        "scope", help="Fingerprint current workspace file contents",
    )
    p_scope.add_argument(
        "--against", type=Path, default=None,
        help="compare against a saved snapshot (stdout of a previous run)",
    )
    p_scope.add_argument(
        "paths", nargs="+", metavar="PATH",
        help="paths to fingerprint; pass them after -- (they may start with -)",
    )
    p_scope.set_defaults(func=cmd_fingerprint, staged=False)

    p_index = sub.add_parser(
        "index", help="Fingerprint staged (git index) contents via git show :<path>",
    )
    p_index.add_argument(
        "--against", type=Path, default=None,
        help="compare against a saved snapshot (stdout of a previous run)",
    )
    p_index.add_argument(
        "--allow-extra", action="append", default=[], metavar="PATH",
        help=(
            "with --against: staged path tolerated beyond PATHS (repeatable). "
            "Use for wrap-up docs that change at commit time (docs/TASKS.md, "
            "docs/DEVLOG.md, run archives); anything else staged outside "
            "PATHS fails with UNREVIEWED_STAGED and exit 1"
        ),
    )
    p_index.add_argument(
        "paths", nargs="+", metavar="PATH",
        help="paths to fingerprint; pass them after -- (they may start with -)",
    )
    p_index.set_defaults(func=cmd_fingerprint, staged=True)

    p_protected = sub.add_parser(
        "protected", help="Fingerprint red-line paths (dbs, .env, eval_results, logs)",
    )
    p_protected.add_argument(
        "--against", type=Path, default=None,
        help="compare against a saved snapshot (stdout of a previous run)",
    )
    p_protected.add_argument(
        "--root", type=Path, default=None,
        help=(
            "repository root to scan (default: current git worktree root); "
            "must be an existing git worktree root, otherwise exit 2"
        ),
    )
    p_protected.set_defaults(func=cmd_protected)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except GuardError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
