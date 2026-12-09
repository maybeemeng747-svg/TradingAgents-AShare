#!/usr/bin/env python3
"""Out-of-repo mutation spot check runner for AUTO-009.

Usage: python spot_mutation.py <mutations.py> [--only NAME]

The mutations file defines MUTATIONS = [(name, relpath, old, new, expect_tests)], where
`old` must occur exactly once in the file (a guard against silently mutating nothing).
Each mutant is validated with ast.parse (.py) or bash -n (.sh) before the tests run,
so a "red" is never a collection/syntax error. The working tree is never touched:
every run happens in a fresh rsync copy under /tmp.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SRC = "/Users/maybee/TradingAgents-AShare"
PY = SRC + "/.venv/bin/python"
TESTS = [
    "tests/test_auto007_dependency_aware_claim.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_loop_e2e.py",
]
EXCLUDES = [
    ".git", ".venv", "node_modules", "*.db", "*.db-wal", "*.db-shm", ".env", ".env.*",
    "logs", "var/db_backups", "__pycache__", ".opencode", ".codegraph", ".pytest_cache",
]


def make_copy(dst):
    cmd = ["rsync", "-a"]
    for ex in EXCLUDES:
        cmd.append(f"--exclude={ex}")
    cmd += [SRC + "/", dst + "/"]
    subprocess.run(cmd, check=True)


def syntax_ok(relpath, text):
    """Validate the MUTANT text. For shell scripts the mutant is written to a
    throwaway file first: `bash -n` on a path would otherwise check the
    pristine copy (or, with a relative path, whatever the launch directory
    resolves it to) instead of the mutated text."""
    if relpath.endswith(".py"):
        ast.parse(text)
    else:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".sh", delete=False, encoding="utf-8"
        ) as fh:
            fh.write(text)
            tmp = fh.name
        try:
            subprocess.run(["bash", "-n", tmp], check=True, capture_output=True)
        finally:
            os.unlink(tmp)


def run_tests(dst):
    env = dict(os.environ, PYTHON=PY)
    started = time.time()
    p = subprocess.run(
        ["bash", "scripts/isolated_pytest.sh", *TESTS, "-q", "--tb=no", "-p", "no:cacheprovider"],
        cwd=dst, env=env, capture_output=True, text=True, timeout=2400,
    )
    failed = sorted(set(re.findall(r"^FAILED (\S+)", p.stdout, re.M)))
    errored = sorted(set(re.findall(r"^ERROR (\S+)", p.stdout, re.M)))
    summary = [l for l in p.stdout.splitlines() if re.search(r"\d+ (passed|failed|error)", l)]
    return p.returncode, failed, errored, (summary[-1] if summary else p.stdout[-300:]), time.time() - started


def main():
    spec_path = sys.argv[1]
    only = sys.argv[sys.argv.index("--only") + 1:] if "--only" in sys.argv else None
    ns = {}
    exec(compile(Path(spec_path).read_text(encoding="utf-8"), spec_path, "exec"), ns)
    mutations = ns["MUTATIONS"]
    if only:
        mutations = [m for m in mutations if m[0] in only]

    with tempfile.TemporaryDirectory(prefix="ta-mut-base-") as base:
        make_copy(base)
        rc, failed, errored, summary, secs = run_tests(base)
        print(f"BASELINE rc={rc} {summary} failed={failed} errored={errored} ({secs:.0f}s)")
        if rc != 0:
            print("baseline not green; aborting")
            return 2

    bad = 0
    for name, relpath, old, new, expect in mutations:
        with tempfile.TemporaryDirectory(prefix="ta-mut-") as dst:
            make_copy(dst)
            target = Path(dst, relpath)
            text = target.read_text(encoding="utf-8")
            count = text.count(old)
            if count != 1:
                print(f"[SKIP] {name}: pattern occurs {count} times in {relpath}")
                bad += 1
                continue
            mutated = text.replace(old, new)
            try:
                syntax_ok(relpath, mutated)
            except subprocess.CalledProcessError as exc:
                print(f"[INVALID] {name}: mutant fails bash -n: "
                      f"{exc.stderr.decode(errors='replace').strip()[:160]}")
                bad += 1
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"[INVALID] {name}: mutant fails syntax check: {type(exc).__name__}: {str(exc)[:120]}")
                bad += 1
                continue
            target.write_text(mutated, encoding="utf-8")
            rc, failed, errored, summary, secs = run_tests(dst)
            verdict = "RED" if (rc != 0 and failed and not errored) else ("NOT-KILLED" if rc == 0 else "ERROR")
            if verdict != "RED":
                bad += 1
            print(f"[{verdict}] {name} | {summary} ({secs:.0f}s)")
            for f in failed[:6]:
                print(f"      FAILED {f.split('::')[-1]}")
            for e in errored[:4]:
                print(f"      ERROR {e}")
    print(f"\nmutants: {len(mutations)}; problems: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
