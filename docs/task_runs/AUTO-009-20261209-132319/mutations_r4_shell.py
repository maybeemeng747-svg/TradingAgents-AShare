"""Round-4 shell mutants: all 33 of round 3c plus the r9 H archive appends."""
import sys
from pathlib import Path

S = "scripts/auto_dev_loop.sh"
SRC = Path("/Users/maybee/TradingAgents-AShare")


def _load(fn):
    here = Path(globals().get("__file__") or sys.argv[1]).resolve().parent
    ns = {}
    exec(compile((here / fn).read_text(encoding="utf-8"), fn, "exec"), ns)
    return ns["MUTATIONS"]


def _live(m):
    return (SRC / m[1]).read_text(encoding="utf-8").count(m[2]) == 1


MUTATIONS = list(_load("mutations_r3c.py"))
MUTATIONS += [
    ("L30 loop: RELEASE_BLOCKED summary append removed", S,
     '''        {
            echo "## Release"
            echo "- Final status (updated): RELEASE_BLOCKED — release after $TASK_ID failed; downstream tasks were NOT released; no further task was claimed in this batch; needs human"
        } >> "$RUN_DIR/summary.md" || exit 1
''',
     "",
     "summary.md records RELEASE_BLOCKED"),
    ("L31 loop: RELEASE_BLOCKED DEVLOG append removed", S,
     '''        {
            echo ""
            echo "## $(date +%Y-%m-%d) | AUTO-002 Release Blocked"
            echo ""
            echo "- **Task**: $TASK_ID - $TASK_TITLE"
            echo "- **Status**: RELEASE_BLOCKED NEEDS_HUMAN"
            echo "- **Reason**: release after $TASK_ID failed; downstream tasks were NOT released"
            echo "- **Run archive**: docs/task_runs/$RUN_ID/"
        } >> "$DEVLOG_FILE" || exit 1
''',
     "",
     "DEVLOG records Release Blocked"),
]

if __name__ == "__main__":
    bad = [m[0] for m in MUTATIONS if not _live(m)]
    for name in bad:
        print("BAD " + name)
    print(f"mutations: {len(MUTATIONS)}; stale patterns: {len(bad)}")
    sys.exit(1 if bad else 0)
