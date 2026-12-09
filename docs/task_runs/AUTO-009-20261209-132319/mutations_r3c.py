"""Round-3c mutations: the whole shell set of round 3b (29) plus the guards
added by r6 at the claim call site. Resolver mutants are unchanged since round
3 (the resolver has not been modified since r4) and are not repeated here.
Run `python3 mutations_r3c.py` to list the set.
"""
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


GUARD_LINE = (
    'TASK_LINE=$(parse_ready_tasks) || { err "[AUTO-007] claim failed; '
    'stopping batch for human review"; exit 1; }'
)

MUTATIONS = list(_load("mutations_r3b.py"))
MUTATIONS += [
    ("L20 loop: claim call-site guard removed", S, GUARD_LINE + "\n",
     "TASK_LINE=$(parse_ready_tasks)\n",
     "static pin test_claim_call_site_has_explicit_failure_guard"),
    ("L24 loop: claim call-site guard exits 0", S, GUARD_LINE,
     GUARD_LINE.replace("exit 1; }", "exit 0; }"),
     "e2e scenario 3 (non-zero exit); static pin"),
    ("L25 loop: empty-output guard removed", S,
     '''if [ -z "$TASK_LINE" ]; then
    err "[AUTO-007] claim returned nothing; stopping batch for human review"
    exit 1
fi
''',
     "",
     "e2e scenario 7; static pin"),
    ("L26 loop: empty-output guard exits 0", S,
     '''    err "[AUTO-007] claim returned nothing; stopping batch for human review"
    exit 1
''',
     '''    err "[AUTO-007] claim returned nothing; stopping batch for human review"
    exit 0
''',
     "e2e scenario 7 (non-zero exit)"),
]

if __name__ == "__main__":
    bad = 0
    for m in MUTATIONS:
        ok = _live(m)
        bad += 0 if ok else 1
        print(("OK  " if ok else "BAD ") + m[0])
    print(f"mutations: {len(MUTATIONS)}; stale patterns: {bad}")
    sys.exit(1 if bad else 0)
