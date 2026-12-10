#!/usr/bin/env python3
"""Out-of-repo mutation spot-check runner (fix round 5).

Usage: python spot_mutation_r5.py <mutations.py> [--only NAME ...] [--jobs N]

MUTATIONS entries: (name, relpath, old, new, tests, nth)
  * `old` must occur at least once; `nth` (1-based, default 1) selects WHICH
    occurrence is replaced when the text is not unique;
  * `tests` is the list of test files to run for this mutant (None = all four);
  * every mutant is validated with ast.parse (.py) or bash -n on the MUTANT
    text (.sh) before the tests run, so a "red" is never a syntax error;
  * the working tree is never touched: each run happens in a fresh rsync copy
    under /tmp.
"""
import ast
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SRC = "/Users/maybee/TradingAgents-AShare"
PY = SRC + "/.venv/bin/python"
ALL_TESTS = [
    "tests/test_auto007_dependency_aware_claim.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_loop_e2e.py",
]
FAST_TESTS = ALL_TESTS[:3]
EXCLUDES = [
    ".git", ".venv", "node_modules", "*.db", "*.db-wal", "*.db-shm", ".env", ".env.*",
    "logs", "var/db_backups", "__pycache__", ".opencode", ".codegraph", ".pytest_cache",
]
_print = threading.Lock()
SNAPSHOT = None  # optional frozen copy of the working tree (see --snapshot)


def say(msg):
    with _print:
        print(msg, flush=True)


def make_copy(dst):
    cmd = ["rsync", "-a"]
    for ex in EXCLUDES:
        cmd.append(f"--exclude={ex}")
    cmd += ["--exclude=*.tmp-auto009", SRC + "/", dst + "/"]
    subprocess.run(cmd, check=True)


def syntax_ok(relpath, text):
    if relpath.endswith(".py"):
        ast.parse(text)
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as fh:
            fh.write(text)
            tmp = fh.name
        try:
            subprocess.run(["bash", "-n", tmp], check=True, capture_output=True)
        finally:
            os.unlink(tmp)


def run_tests(dst, tests):
    env = dict(os.environ, PYTHON=PY)
    started = time.time()
    p = subprocess.run(
        ["bash", "scripts/isolated_pytest.sh", *tests, "-q", "--tb=no", "-p", "no:cacheprovider"],
        cwd=dst, env=env, capture_output=True, text=True, timeout=2400,
    )
    failed = sorted(set(re.findall(r"^FAILED (\S+)", p.stdout, re.M)))
    errored = sorted(set(re.findall(r"^ERROR (\S+)", p.stdout, re.M)))
    summary = [l for l in p.stdout.splitlines() if re.search(r"\d+ (passed|failed|error)", l)]
    return p.returncode, failed, errored, (summary[-1] if summary else p.stdout[-300:]), time.time() - started


def replace_nth(text, old, new, nth):
    positions = [m.start() for m in re.finditer(re.escape(old), text)]
    if len(positions) < nth:
        return None, len(positions)
    pos = positions[nth - 1]
    return text[:pos] + new + text[pos + len(old):], len(positions)


def run_mutant(m):
    name, relpath, old, new = m[0], m[1], m[2], m[3]
    copy = list(m[4]) if m[4] else list(ALL_TESTS)
    tests = list(m[4]) if m[4] else list(ALL_TESTS)
    nth = m[5] if len(m) > 5 else 1
    with tempfile.TemporaryDirectory(prefix="ta-mut5-") as dst:
        if SNAPSHOT:
            subprocess.run(["rsync", "-a", SNAPSHOT + "/", dst + "/"], check=True)
        else:
            make_copy(dst)
        target = Path(dst, relpath)
        text = target.read_text(encoding="utf-8")
        mutated, count = replace_nth(text, old, new, nth)
        if mutated is None or mutated == text:
            return f"[SKIP] {name}: pattern occurs {count} times (need nth={nth})"
        try:
            syntax_ok(relpath, mutated)
        except subprocess.CalledProcessError as exc:
            return f"[INVALID] {name}: mutant fails bash -n: {exc.stderr.decode(errors='replace').strip()[:160]}"
        except Exception as exc:  # noqa: BLE001
            return f"[INVALID] {name}: mutant fails syntax check: {type(exc).__name__}: {str(exc)[:120]}"
        target.write_text(mutated, encoding="utf-8")
        rc, failed, errored, summary, secs = run_tests(dst, tests)
        verdict = "RED" if (rc != 0 and failed and not errored) else ("NOT-KILLED" if rc == 0 else "ERROR")
        lines = [f"[{verdict}] {name} | {summary} ({secs:.0f}s)"]
        for f in failed[:5]:
            lines.append(f"      FAILED {f.split('::')[-1]}")
        for e in errored[:3]:
            lines.append(f"      ERROR {e}")
        return "\n".join(lines), verdict != "RED"


def main():
    spec_path = sys.argv[1]
    argv = sys.argv[2:]
    only = []
    jobs = 2
    if "--only" in argv:
        only = argv[argv.index("--only") + 1:]
        for flag in ("--jobs", "--snapshot"):
            if flag in only:
                only = only[:only.index(flag)]
    if "--jobs" in argv:
        jobs = int(argv[argv.index("--jobs") + 1])
    ns = {}
    exec(compile(Path(spec_path).read_text(encoding="utf-8"), spec_path, "exec"), ns)
    mutations = [m for m in ns["MUTATIONS"] if not only or m[0] in only]

    global SNAPSHOT
    if "--snapshot" in argv:
        SNAPSHOT = tempfile.mkdtemp(prefix="ta-mut5-snap-")
        make_copy(SNAPSHOT)
    with tempfile.TemporaryDirectory(prefix="ta-mut5-base-") as base:
        if SNAPSHOT:
            subprocess.run(["rsync", "-a", SNAPSHOT + "/", base + "/"], check=True)
        else:
            make_copy(base)
        rc, failed, errored, summary, secs = run_tests(base, ALL_TESTS)
        say(f"BASELINE rc={rc} {summary} failed={failed} errored={errored} ({secs:.0f}s)")
        if rc != 0:
            say("baseline not green; aborting")
            return 2

    bad = 0
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(run_mutant, m): m[0] for m in mutations}
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            if isinstance(res, tuple):
                text, is_bad = res
                bad += 1 if is_bad else 0
            else:
                text, is_bad = res, True
                bad += 1
            say(text)
            results.append(text.split("]")[0][1:])
    kinds = {k: results.count(k) for k in set(results)}
    say(f"\nmutants: {len(mutations)}; {kinds}; problems: {bad}")
    if SNAPSHOT:
        shutil.rmtree(SNAPSHOT, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
