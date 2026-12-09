"""Round-3b mutations: every shell-script mutant that round 3 could not validate
(the runner's old syntax check inspected the pristine file, so all 14 were
reported INVALID), plus the atomic-write gaps found in round 3.

Built from:
  * mutations_r3.py  — all .sh mutants (L1..L12, S05, S06)
  * mutations_r2.py  — .sh mutants of the release-propagation family that still
                       match the current script exactly once (stale ones are
                       dropped and named on stderr when this file is run alone)
  * new entries below
Run `python3 mutations_r3b.py` to list what is in and what was dropped.
"""
import sys
from pathlib import Path

R = "scripts/task_dependency_resolver.py"
S = "scripts/auto_dev_loop.sh"
SRC = Path("/Users/maybee/TradingAgents-AShare")


def _load(fn):
    # The runner exec()s this file without __file__, so fall back to the spec
    # path it was given on the command line.
    here = Path(globals().get("__file__") or sys.argv[1]).resolve().parent
    ns = {}
    exec(compile((here / fn).read_text(encoding="utf-8"), fn, "exec"), ns)
    return ns["MUTATIONS"]


def _live(m):
    return (SRC / m[1]).read_text(encoding="utf-8").count(m[2]) == 1


MUTATIONS = [m for m in _load("mutations_r3.py") if m[1].endswith(".sh")]
_names = {m[0] for m in MUTATIONS}
_DROPPED = []
for m in _load("mutations_r2.py"):
    if not m[1].endswith(".sh") or m[0] in _names:
        continue
    if _live(m):
        MUTATIONS.append(m)
    else:
        _DROPPED.append(m[0])

MUTATIONS += [
    ("T3 release: non-atomic write", R,
     '''        _write_text_atomic(tasks_file, new_text)

    for line in skip_lines:''',
     '''        tasks_file.write_text(new_text, encoding="utf-8")

    for line in skip_lines:''',
     "release refuses when os.replace fails"),
    ("T5 migrate --apply: non-atomic write", R,
     '''        _write_text_atomic(tasks_file, new_text)
    # Nothing to write''',
     '''        tasks_file.write_text(new_text, encoding="utf-8")
    # Nothing to write''',
     "migrate apply refuses when os.replace fails"),
    ("L14 loop: resolver-missing branch loses exit 1", S,
     '''refusing to fall back to the legacy vocabulary picker (ADR-008)"
        exit 1
''',
     '''refusing to fall back to the legacy vocabulary picker (ADR-008)"
''',
     "e2e scenario 5 (refuses without fallback)"),
    ("L17 loop: done commit without staging TASKS.md", S,
     '''    git add docs/TASKS.md
    git commit -m "docs: mark $TASK_ID done after auto run" || exit 1''',
     '''    git commit -m "docs: mark $TASK_ID done after auto run" || exit 1''',
     "e2e scenario 1 (docs commit present, exit 0)"),
    ("L18 loop: RELEASE_BLOCKED not counted as failure", S,
     '''elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED" ]; then
    # [AUTO-009] explicit_human_gate — release failure stops the batch here,
    # NOT via the NEEDS_HUMAN path (which would rewrite the finished task
    # back to blocked).
    FAILED_TASKS=$((FAILED_TASKS + 1))''',
     '''elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED" ]; then
    # [AUTO-009] explicit_human_gate — release failure stops the batch here,
    # NOT via the NEEDS_HUMAN path (which would rewrite the finished task
    # back to blocked).
    :''',
     "e2e scenario 4 (non-zero exit)"),
    ("L19 loop: RELEASE_BLOCKED tail falls through to the generic branch", S,
     '''elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED" ]; then''',
     '''elif false; then''',
     "release failure must not take the NEEDS_HUMAN path; scenario 4"),
]

if __name__ == "__main__":
    for m in MUTATIONS:
        print(("OK  " if _live(m) else "BAD ") + m[0])
    for n in _DROPPED:
        print("DROPPED (stale pattern) " + n)
    print(f"mutations: {len(MUTATIONS)}; dropped: {len(_DROPPED)}")
    sys.exit(0 if all(_live(m) for m in MUTATIONS) else 1)
