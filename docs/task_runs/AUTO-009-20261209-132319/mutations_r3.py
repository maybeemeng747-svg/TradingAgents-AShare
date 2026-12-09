"""Round-3 mutations (after the review-fix round): reviewer's named survivors + every new guard."""

R = "scripts/task_dependency_resolver.py"
S = "scripts/auto_dev_loop.sh"

MUTATIONS = [
    # ── reviewer P2: resolver guards without tests ──
    ("X1 gate value: false compare case-insensitive", R,
     '''            elif gate_raw == "false":''',
     '''            elif gate_raw.lower() == "false":''',
     "FALSE / False must be illegal"),
    ("X2a loose counter status loses IGNORECASE", R,
     r'''    r"^-\s+\*\*(?:status|状态)\*\*\s*[：:,]", re.IGNORECASE''',
     r'''    r"^-\s+\*\*(?:status|状态)\*\*\s*[：:,]", 0''',
     "mixed-case status duplicate diagnosed"),
    ("X2b loose counter depends_on loses IGNORECASE", R,
     r'''    r"^-\s+\*\*depends_on\*\*\s*[：:,]", re.IGNORECASE''',
     r'''    r"^-\s+\*\*depends_on\*\*\s*[：:,]", 0''',
     "mixed-case depends_on duplicate diagnosed"),
    ("X2c loose counter auto_release loses IGNORECASE", R,
     r'''    r"^-\s+\*\*auto_release\*\*\s*[：:,]", re.IGNORECASE''',
     r'''    r"^-\s+\*\*auto_release\*\*\s*[：:,]", 0''',
     "mixed-case auto_release duplicate diagnosed"),
    ("X2d loose counter human_gate loses IGNORECASE", R,
     r'''    r"^-\s+\*\*human_gate\*\*\s*[：:,]", re.IGNORECASE''',
     r'''    r"^-\s+\*\*human_gate\*\*\s*[：:,]", 0''',
     "human_gate + Human_Gate twin blocks claim"),
    ("X3 closure: root exempt from DUPLICATE_ID", R,
     '''        if tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     '''        if tid != root_id and tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     "two same-ID ready cards block claim"),
    ("X4 closure: leaves exempt from DUPLICATE_ID", R,
     '''        if tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     '''        if not leaf and tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     "same-ID twin hidden behind human-held copy"),
    ("X5 _is_human_gated: blocked-human always a leaf", R,
     '''        return task.human_gate is not False''',
     '''        return True''',
     "blocked-human+false conflict is not a leaf"),
    ("X6a dry-run: Blocking problems section emptied", R,
     '''    for p in problems:
        print(f"- {p}")''',
     '''    for p in []:
        print(f"- {p}")''',
     "dry-run lists blocking problems"),
    ("X6b dry-run: Metadata-invalid section emptied", R,
     '''    for t in invalid_cards:''',
     '''    for t in []:''',
     "dry-run lists metadata-invalid cards"),
    ("X6c dry-run: missing-gate section emptied", R,
     '''    for tid in missing_gate:''',
     '''    for tid in []:''',
     "dry-run lists cards without human_gate"),
    # ── A1 top-level field lines ──
    ("F1 top-level: indented bullets accepted", R,
     r'''_BULLET_RE = re.compile(r"^-\s+")''',
     r'''_BULLET_RE = re.compile(r"^\s*-\s+")''',
     "indented / quote lines are not fields"),
    ("F2 top-level: fence detection disabled", R,
     r'''_FENCE_RE = re.compile(r"^ {0,3}(```|~~~)")''',
     r'''_FENCE_RE = re.compile(r"(?!x)x")''',
     "fenced example lines are not fields"),
    ("F4 parse_tasks: all lines instead of top-level", R,
     '''        top_lines = _top_level_lines(body)''',
     '''        top_lines = list(enumerate(body.split("\\n")))''',
     "quote / indented / fenced examples not fields"),
    ("F5 top-level: fenced content not skipped", R,
     '''        if in_fence:
            continue''',
     '''        if False:
            continue''',
     "fenced example lines are not fields"),
    ("F6 status line of section: all lines", R,
     '''    for li, line in _top_level_lines(section):''',
     '''    for li, line in enumerate(section.split("\\n")):''',
     "flip / migrate / write-status use the same rule"),
    ("F7 write-status: gate lines from all lines", R,
     '''    for li, gline in _top_level_lines(new_section):''',
     '''    for li, gline in enumerate(new_section.split("\\n")):''',
     "write-status refuses card with only fenced example"),
    ("F8 migrate insert: appended at card end", R,
     '''    lines.insert(status_li + 1, f"- **human_gate**：{value}")''',
     '''    lines.append(f"- **human_gate**：{value}")''',
     "migrate inserts after the status line"),
    # ── A3 migrate gate markers ──
    ("G1 migrate: prose gate markers ignored", R,
     '''        elif t.status_kind in ("ready", "blocked_auto") and markers:''',
     '''        elif False:''',
     "gated ready prose is unresolved"),
    ("G2 migrate: only ready protected, not blocked-auto", R,
     '''        elif t.status_kind in ("ready", "blocked_auto") and markers:''',
     '''        elif t.status_kind in ("ready",) and markers:''',
     "gated blocked-auto prose is unresolved"),
    ("G4 migrate: done cards with notes not named", R,
     '''            if t.status_kind == "done" and markers:''',
     '''            if False:''',
     "done card with human note is named"),
    ("G5 migrate: naming section emptied", R,
     '''    for t, row in named:''',
     '''    for t, row in []:''',
     "done card with human note is named"),
    # ── A4 atomic write ──
    ("T1 atomic write: direct truncating write", R,
     '''    tmp = path.parent / (path.name + ".tmp-auto009")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)''',
     '''    path.write_text(text, encoding="utf-8")''',
     "os.replace fault injection leaves target intact"),
    ("T2 atomic write: replace never happens", R,
     '''    tmp = path.parent / (path.name + ".tmp-auto009")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)''',
     '''    tmp = path.parent / (path.name + ".tmp-auto009")
    tmp.write_text(text, encoding="utf-8")''',
     "every write-path test"),
    # ── A5 write-status ──
    ("W1 write-status: duplicate gate lines tolerated (blocked-human)", R,
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 1:''',
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 2:''',
     "write-status refuses duplicate gate lines"),
    ("W2 write-status: duplicate gate lines tolerated (other)", R,
     '''    else:
        if len(gate_hits) > 1:''',
     '''    else:
        if len(gate_hits) > 2:''',
     "write-status refuses duplicate gate lines"),
    ("W3 write-status: done accepted without explicit false", R,
     '''        if gate_match is None or gate_match.group(1).strip() != "false":''',
     '''        if False:''',
     "write-status refuses done without false"),
    ("W4 write-status: field appended at card end", R,
     '''            lines.insert(status_li + 1, "- **human_gate**：true")''',
     '''            lines.append("- **human_gate**：true")''',
     "write-status inserts after the status line"),
    ("W5 write-status: blocked-human does not force true", R,
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 1:''',
     '''    if False:
        if len(gate_hits) > 1:''',
     "write-status blocked-human sets true"),
    ("W6 write-status: non-atomic write", R,
     '''    _write_text_atomic(tasks_file, new_content)''',
     '''    tasks_file.write_text(new_content, encoding="utf-8")''',
     "(atomic helper not used by write-status)"),
    ("W7 write-status: existing line set to false instead of true", R,
     '''            lines[li] = rm.group(1) + "true"''',
     '''            lines[li] = rm.group(1) + "false"''',
     "write-status in-place replace sets true"),
    # ── loop script ──
    ("L1 loop: final NEEDS_HUMAN write deleted", S,
     '''    update_task_status "blocked-human — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"
''',
     "",
     "e2e scenario 2 / 6; exact call-site pin"),
    ("L2 loop: final NEEDS_HUMAN write says in_progress", S,
     '''    update_task_status "blocked-human — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"''',
     '''    update_task_status "in_progress — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"''',
     "e2e scenario 2 / 6; exact call-site pin"),
    ("L3 loop: KB preflight write changed", S,
     '''update_task_status "blocked-human — NEEDS_HUMAN, local knowledge preflight failed,''',
     '''update_task_status "in_progress — NEEDS_HUMAN, local knowledge preflight failed,''',
     "exact call-site pin"),
    ("L4 loop: claim write deleted", S,
     '''update_task_status "in_progress — claimed $RUN_ID"
''',
     "",
     "e2e scenario 1 (in_progress in the implementation commit)"),
    ("L5 loop: claim failure treated as NONE", S,
     '''    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE"''',
     '''    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE" || echo "NONE|||"''',
     "e2e scenario 3"),
    ("L6 loop: claim failure swallowed", S,
     '''    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE"''',
     '''    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE" || true''',
     "e2e scenario 3"),
    ("L7 loop: no break after a failed task", S,
     '''if [ $FAILED_TASKS -gt 0 ]; then
    break
fi''',
     '''if [ $FAILED_TASKS -gt 0 ]; then
    :
fi''',
     "e2e scenario 2 / 4 (next task must not be claimed)"),
    ("L8a loop: NEEDS_HUMAN loop reverts to unsafe expansion", S,
     '''    for issue in ${ISSUES_LOG[@]+"${ISSUES_LOG[@]}"}; do
        echo "- $issue" >> "$RUN_DIR/summary.md"''',
     '''    for issue in "${ISSUES_LOG[@]}"; do
        echo "- $issue" >> "$RUN_DIR/summary.md"''',
     "e2e scenario 2 (unbound variable before the write)"),
    ("L8b loop: summary loop reverts to unsafe expansion", S,
     '''    for issue in ${ISSUES_LOG[@]+"${ISSUES_LOG[@]}"}; do
        echo "  - $issue"''',
     '''    for issue in "${ISSUES_LOG[@]}"; do
        echo "  - $issue"''',
     "bash 3.2 safe expansion pin; e2e summary path"),
    ("L9 loop: top-level ISSUES_LOG declaration deleted", S,
     '''# EMPTY arrays).
ISSUES_LOG=()
''',
     '''# EMPTY arrays).
''',
     "declaration pin"),
    ("L10 loop: writer returns 0 when resolver missing", S,
     '''refusing to write status without the resolver (ADR-008)"
        return 1''',
     '''refusing to write status without the resolver (ADR-008)"
        return 0''',
     "writer refuses without resolver"),
    ("L12 loop: writer targets the wrong task", S,
     '''--tasks-file "$TASKS_FILE" --task-id "$TASK_ID" --status "$status_text"''',
     '''--tasks-file "$TASKS_FILE" --task-id "NO-SUCH-TASK" --status "$status_text"''',
     "every writer test"),
    ("S05 loop: done write failure swallowed", S,
     '''    update_task_status "done -- commit ${COMMIT_HASH}" || exit 1''',
     '''    update_task_status "done -- commit ${COMMIT_HASH}"''',
     "test_done_write_refused_fails_harness"),
    ("S06 loop: commit failure swallowed", S,
     '''    git commit -m "docs: mark $TASK_ID done after auto run" || exit 1''',
     '''    git commit -m "docs: mark $TASK_ID done after auto run"''',
     "test_git_commit_failure_fails_harness"),
    # ── r4 small additions ──
    ("G6 migrate: keep rows with notes not named", R,
     '''            if t.status_kind == "done" and t.human_gate is False and markers:''',
     '''            if False:''',
     "done keep row with a note is named; naming idempotent"),
    ("G7 markers: 复核 removed", R,
     '''    "复核", "用户确认",''',
     '''    "用户确认",''',
     "ready prose 等用户复核 is unresolved"),
    ("G8 markers: 用户确认 removed", R,
     '''    "复核", "用户确认",''',
     '''    "复核",''',
     "ready prose 等用户确认 is unresolved"),
]
