"""Round-4b: extra mutants on the final code (after r11), mostly paths the
round-3 brief advertises as unified."""
import sys
from pathlib import Path

R = "scripts/task_dependency_resolver.py"
S = "scripts/auto_dev_loop.sh"
SRC = Path("/Users/maybee/TradingAgents-AShare")

MUTATIONS = [
    ("E01 status-line locator does not skip the card title", R,
     "    for li, line in _card_header_lines(section, has_title=True):",
     "    for li, line in _card_header_lines(section):",
     "every flip / migrate / write-status test"),
    ("E02 write-status gate scan does not skip the card title", R,
     "    for li, gline in _card_header_lines(new_section, has_title=True):",
     "    for li, gline in _card_header_lines(new_section):",
     "write-status: exactly one gate line"),
    ("E03 write-status: drift condition inverted", R,
     '''    current = tasks_file.read_text(encoding="utf-8")
    if current != text:''',
     '''    current = tasks_file.read_text(encoding="utf-8")
    if current == text:''',
     "every successful write-status test"),
    ("E04 auto_release: non-true values never diagnosed", R,
     '''            elif ar_raw != "false":''',
     '''            elif False:''',
     "illegal auto_release values fail closed"),
    ("E05 parser: heading must have the colon right after the ID", R,
     '''    r"^###\\s+([A-Za-z0-9][\\w-]*)\\s*:\\s*(.+?)\\n(.*?)(?=\\n###|\\n---|\\Z)",''',
     '''    r"^###\\s+([A-Za-z0-9][\\w-]*):\\s*(.+?)\\n(.*?)(?=\\n###|\\n---|\\Z)",''',
     "space before the colon is parsed"),
    ("E06 release flip: flips any status, not only blocked-auto", R,
     '''    if _classify_status(current) != "blocked_auto":
        return text, False''',
     '''    if False:
        return text, False''',
     "release never flips done / blocked-human / in_progress"),
    ("E07 release: drift check disabled", R,
     '''        if current != text:
            print(
                "[AUTO-007] REFUSE release: tasks file changed during the "''',
     '''        if False:
            print(
                "[AUTO-007] REFUSE release: tasks file changed during the "''',
     "release refuses drift"),
    ("E08 migrate --apply: drift check disabled", R,
     '''        if current != text:
            print(
                "[AUTO-009] REFUSE migrate: tasks file changed during the "''',
     '''        if False:
            print(
                "[AUTO-009] REFUSE migrate: tasks file changed during the "''',
     "migrate refuses drift"),
    ("E09 loop: summary append reports the wrong final status", S,
     '''            echo "- Final status (updated): RELEASE_BLOCKED — release after $TASK_ID failed;''',
     '''            echo "- Final status (updated): DONE — release after $TASK_ID failed;''',
     "summary.md records RELEASE_BLOCKED"),
    ("E10 loop: DEVLOG append reports the wrong status", S,
     '''            echo "- **Status**: RELEASE_BLOCKED NEEDS_HUMAN"''',
     '''            echo "- **Status**: PASS"''',
     "DEVLOG records Release Blocked"),
    ("E11 release: human-held candidate gets released", R,
     '''        if _is_human_gated(task):
            skip_lines.append(''',
     '''        if False:
            skip_lines.append(''',
     "human-held candidates are never auto-released"),
    ("E12 release: basis closure problems ignored", R,
     '''    basis_problems = gating_problems(tasks, roots=[target])
    if basis_problems:''',
     '''    basis_problems = gating_problems(tasks, roots=[target])
    if False:''',
     "release refuses a basis with closure problems"),
    ("E13 claim: gating problems do not stop the batch", R,
     '''    problems = gating_problems(tasks)
    if problems:''',
     '''    problems = gating_problems(tasks)
    if False:''',
     "e2e scenario 3; claim exits 1 on blocking problems"),
    ("E14 collect_done_ids: done alone satisfies dependencies", R,
     '''        if t.status_kind == "done" and t.human_gate is False and not t.issues''',
     '''        if t.status_kind == "done"''',
     "done + true / missing / invalid never satisfies a dependency"),
    ("E15 claim: human_gate true still claimable", R,
     '''    if task.human_gate is True:
        return False, "human_gate_true"''',
     '''    if False:
        return False, "human_gate_true"''',
     "true never claimable"),
    ("E16 claim: missing human_gate still claimable", R,
     '''    if task.human_gate is None:
        return False, "human_gate_missing"''',
     '''    if False:
        return False, "human_gate_missing"''',
     "missing field never claimable"),
]


def _live(m):
    return (SRC / m[1]).read_text(encoding="utf-8").count(m[2]) == 1


if __name__ == "__main__":
    bad = [m[0] for m in MUTATIONS if not _live(m)]
    for name in bad:
        print("BAD " + name)
    print(f"mutations: {len(MUTATIONS)}; stale patterns: {len(bad)}")
    sys.exit(1 if bad else 0)
