"""Mutation list for AUTO-009 round-4 spot check (run out of repo via spot_mutation.py).

Each entry: (name, relpath, old, new, expected-killing-tests). `old` must occur exactly once.
"""

R = "scripts/task_dependency_resolver.py"
S = "scripts/auto_dev_loop.sh"

MUTATIONS = [
    # ── status prefix boundary ──
    ("R01 prefix: startswith only (doneish -> done)", R,
     r'''if re.match(re.escape(prefix) + r"(?:\b|\s|[-—:：])", s):''',
     r'''if s.startswith(prefix):''',
     "TestStatusPrefixBoundary::test_glued_word_chars_are_unknown"),
    ("R02 prefix: drop \\b (done（ -> unknown)", R,
     r'''if re.match(re.escape(prefix) + r"(?:\b|\s|[-—:：])", s):''',
     r'''if re.match(re.escape(prefix) + r"(?:$|[\s\-—:：])", s):''',
     "TestStatusPrefixBoundary::test_non_word_boundary_after_prefix_keeps_kind"),
    ("R03 classify: unknown fallback -> blocked_auto", R,
     '''    prefix = _status_prefix(status_raw)
    if prefix is None:
        return "unknown"''',
     '''    prefix = _status_prefix(status_raw)
    if prefix is None:
        return "blocked_auto"''',
     "TestParser::test_status_classification, auto007 Round3 free-text"),
    ("R04 prefix table: drop blocked-human", R,
     '''    ("blocked-human", "blocked_human"),
''', "",
     "TestStatusPrefixBoundary::test_each_prefix_bare_and_with_explanation"),
    ("R05 prefix: case-sensitive match", R,
     '''    s = status_raw.strip().lower()
    if not s:
        return None''',
     '''    s = status_raw.strip()
    if not s:
        return None''',
     "auto007 TestParser::test_status_classification[READY]"),
    # ── human_gate parsing ──
    ("R06 gate value: case-insensitive true", R,
     '''            if gate_raw == "true":''',
     '''            if gate_raw.lower() == "true":''',
     "TestParseGateMatrix::test_gate_value_matrix[capital-True]"),
    ("R07 gate: missing defaults to False", R,
     '''never "false".
    human_gate: bool | None = None''',
     '''never "false".
    human_gate: bool | None = False''',
     "TestDependencySatisfaction::test_done_missing_field_not_in_done_ids"),
    ("R08 gate: duplicate lines tolerated", R,
     '''        if gate_field_count > 1:''',
     '''        if gate_field_count > 2:''',
     "TestParseGateMatrix::test_duplicate_gate_lines_same_value"),
    ("R09 status duplicate not diagnosed", R,
     '''        if len(_STATUS_FIELD_RE.findall(body)) > 1:''',
     '''        if len(_STATUS_FIELD_RE.findall(body)) > 2:''',
     "TestDuplicateFields::test_duplicate_field_codes[status]"),
    ("R10 depends_on duplicate not diagnosed", R,
     '''        if len(_DEPENDS_ON_FIELD_RE.findall(body)) > 1:''',
     '''        if len(_DEPENDS_ON_FIELD_RE.findall(body)) > 2:''',
     "TestDuplicateFields::test_duplicate_field_codes[depends_on]"),
    ("R11 auto_release duplicate not diagnosed", R,
     '''        if len(_AUTO_RELEASE_FIELD_RE.findall(body)) > 1:''',
     '''        if len(_AUTO_RELEASE_FIELD_RE.findall(body)) > 2:''',
     "TestDuplicateFields::test_duplicate_field_codes[auto_release]"),
    ("R12 conflict: add blocked_auto+true", R,
     '''        if human_gate is True and status_kind in ("done", "ready"):''',
     '''        if human_gate is True and status_kind in ("done", "ready", "blocked_auto"):''',
     "TestParseGateMatrix::test_conflict_only_for_three_combinations"),
    ("R13 conflict: drop done+true", R,
     '''        if human_gate is True and status_kind in ("done", "ready"):''',
     '''        if human_gate is True and status_kind in ("ready",):''',
     "TestDependencySatisfaction::test_downstream_of_done_true_is_blocked_by_conflict_not_just_deps"),
    ("R14 conflict: blocked_human+false -> blocked_auto+false", R,
     '''        elif human_gate is False and status_kind == "blocked_human":''',
     '''        elif human_gate is False and status_kind == "blocked_auto":''',
     "TestParseGateMatrix::test_conflict_only_for_three_combinations[bh+false]"),
    # ── dependency satisfaction ──
    ("R15 done_ids: drop human_gate is False", R,
     '''        if t.status_kind == "done" and t.human_gate is False and not t.issues''',
     '''        if t.status_kind == "done" and not t.issues''',
     "TestDependencySatisfaction::test_done_true_not_in_done_ids"),
    ("R16 done_ids: drop not t.issues", R,
     '''        if t.status_kind == "done" and t.human_gate is False and not t.issues''',
     '''        if t.status_kind == "done" and t.human_gate is False''',
     "TestDependencySatisfaction::test_done_with_issue_not_in_done_ids"),
    # ── claimability ──
    ("R17 is_claimable: drop issues guard", R,
     '''    if task.issues:
        return False, "metadata_invalid:"''',
     '''    if False:
        return False, "metadata_invalid:"''',
     "TestClaim::test_metadata_invalid_card_not_claimable_unit"),
    ("R18 is_claimable: missing gate treated as false", R,
     '''    if task.human_gate is None:
        return False, "human_gate_missing"''',
     '''    if False:
        return False, "human_gate_missing"''',
     "TestClaim::test_ready_missing_gate_skips_with_summary"),
    ("R19 is_claimable: true gate treated as false", R,
     '''    if task.human_gate is True:
        return False, "human_gate_true"''',
     '''    if False:
        return False, "human_gate_true"''',
     "TestClaim::test_ready_false_claimable_unit / blocked_auto gate tests"),
    # ── closure / gating ──
    ("R20 _is_human_gated: conflicts become leaves", R,
     '''    return task.human_gate is True and task.status_kind not in ("done", "ready")''',
     '''    return task.human_gate is True''',
     "TestDependencySatisfaction::test_downstream_of_done_true_is_blocked_by_conflict_not_just_deps"),
    ("R21 _is_human_gated: blocked-human never a leaf", R,
     '''    if task.status_kind == "blocked_human":
        return task.human_gate is not False''',
     '''    if task.status_kind == "blocked_human":
        return False''',
     "TestClaim::test_ghost_on_human_gated_external_dep_only_warns"),
    ("R22 _closure: descend into human-held leaves", R,
     '''        if tid != root_id and _is_human_gated(node):
            continue''',
     '''        if False:
            continue''',
     "TestClaim::test_ghost_on_human_gated_external_dep_only_warns"),
    ("R23 gating_problems: human-held roots not filtered", R,
     '''            t for t in tasks if is_gating_task(t) and not _is_human_gated(t)''',
     '''            t for t in tasks if is_gating_task(t)''',
     "TestClaim::test_human_held_candidate_with_ghost_dep_only_warns"),
    ("R24 closure: METADATA_INVALID dropped", R,
     '''        if not leaf and node.issues:''',
     '''        if False and node.issues:''',
     "TestClaim::test_issue_in_candidate_closure_blocks"),
    ("R25 closure: DUPLICATE_ID dropped", R,
     '''        if not leaf and tid in duplicates:''',
     '''        if False and tid in duplicates:''',
     "TestClaim::test_duplicate_id_in_candidate_closure_blocks"),
    ("R26 closure: CYCLE dropped", R,
     '''        if set(cyc) & closure:''',
     '''        if False:''',
     "TestClaim::test_cycle_touching_candidate_blocks"),
    ("R27 closure: MISSING_DEP dropped", R,
     '''        miss = missing.get(tid)
        if miss:''',
     '''        miss = missing.get(tid)
        if False:''',
     "TestClaim::test_candidate_with_ghost_dep_blocks"),
    ("R49 gating_problems: ignore explicit roots", R,
     '''    if roots is None:''',
     '''    if True:''',
     "TestRelease::test_basis_with_ghost_dep_refused"),
    # ── cmd_claim ──
    ("R28 claim: no blocking problems", R,
     '''    problems = gating_problems(tasks)
    if problems:''',
     '''    problems = []
    if problems:''',
     "auto007 TestMissingDeps::test_missing_dep_on_gating_task_stops_batch"),
    ("R29 claim: WARN summary text changed", R,
     '''"[AUTO-007] WARN human_gate_missing (not claimable, not usable "''',
     '''"[AUTO-007] WARN human_gate_missing_DISABLED (not claimable, not usable "''',
     "TestClaim::test_ready_missing_gate_skips_with_summary"),
    # ── cmd_release ──
    ("R30 release: restore in_progress/ready exemption", R,
     '''    if target.status_kind != "done":''',
     '''    if target.status_kind not in ("done", "in_progress", "ready"):''',
     "TestRelease::test_illegal_basis_refused[in_progress]"),
    ("R31 release: accept done+true basis", R,
     '''    if target.human_gate is True:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate is true;''',
     '''    if False:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate is true;''',
     "TestRelease::test_illegal_basis_refused[done+true]"),
    ("R32 release: accept done+missing basis", R,
     '''    if target.human_gate is None:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate missing;''',
     '''    if False:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate missing;''',
     "TestRelease::test_illegal_basis_refused[done+missing]"),
    ("R33 release: accept basis with issues", R,
     '''    if target.issues:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"metadata_invalid:''',
     '''    if False:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"metadata_invalid:''',
     "TestRelease::test_illegal_basis_refused[done+issue]"),
    ("R34 release: drop basis closure check", R,
     '''    basis_problems = gating_problems(tasks, roots=[target])''',
     '''    basis_problems = []''',
     "TestRelease::test_basis_with_ghost_dep_refused"),
    ("R35 release: drop candidate closure check", R,
     '''        cprobs = gating_problems(tasks, roots=[task])''',
     '''        cprobs = []''',
     "TestRelease::test_unsatisfied_candidate_closure_checked_before_deps"),
    ("R36 release: blocking candidates ignored (partial write)", R,
     '''    if blocking:''',
     '''    if False:''',
     "TestRelease::test_valid_and_invalid_children_no_partial_write"),
    ("R37 release: drop drift check", R,
     '''        if current != text:
            print(
                "[AUTO-007] REFUSE release: tasks file changed during the "''',
     '''        if False:
            print(
                "[AUTO-007] REFUSE release: tasks file changed during the "''',
     "TestRelease::test_release_refuses_drift"),
    ("R39 release: human-held candidate not skipped", R,
     '''        if _is_human_gated(task):
            skip_lines.append(''',
     '''        if False:
            skip_lines.append(''',
     "TestRelease::test_human_held_child_skipped_not_blocking"),
    ("R40 release: child deps not required (FAIL-OPEN if alive)", R,
     '''        miss = unsatisfied_deps(task, done_ids)
        if miss:
            skip_lines.append(
                f"SKIP {task.task_id} (deps_not_satisfied:''',
     '''        miss = unsatisfied_deps(task, done_ids)
        if False:
            skip_lines.append(
                f"SKIP {task.task_id} (deps_not_satisfied:''',
     "TestRelease child-with-unsatisfied-deps not released"),
    ("R41 release: auto_release not required", R,
     '''        if task.status_kind != "blocked_auto" or not task.auto_release:''',
     '''        if task.status_kind != "blocked_auto":''',
     "auto007 TestRelease::test_release_respects_auto_release_false"),
    ("R38 flip: status value changed to more than ready", R,
     '''        + "ready"
        + section[status_match.end(1):]''',
     '''        + "ready — auto"
        + section[status_match.end(1):]''',
     "TestRelease::test_valid_release_flips_only_status_value"),
    # ── dry-run ──
    ("R42 dry-run: gated candidate listed as release candidate", R,
     '''        and t.auto_release
        and t.human_gate is False
        and not t.issues''',
     '''        and t.auto_release
        and not t.issues''',
     "TestDryRunReport::test_gated_candidate_not_listed_as_release_candidate"),
    # ── migrate ──
    ("R43 migrate: blocked_human writes false", R,
     '''    "blocked_human": ("true", "explicit_blocked_human_prefix"),''',
     '''    "blocked_human": ("false", "explicit_blocked_human_prefix"),''',
     "TestMigrate::test_plan_rows_by_kind[blocked_human]"),
    ("R44 migrate: existing field overwritten", R,
     '''        elif t.human_gate is not None:''',
     '''        elif False:''',
     "TestMigrate::test_existing_true_kept_never_cleared"),
    ("R45 migrate: field appended at card end", R,
     r'''        section[: sm.end(1)] + "\n" + line + section[sm.end(1):]''',
     r'''        section + "\n" + line''',
     "TestMigrate::test_default_read_only_and_apply_inserts_after_status_line"),
    ("R46 migrate: writes without --apply", R,
     '''    if not args.apply:
        return 0''',
     '''    if False:
        return 0''',
     "TestMigrate::test_default_read_only_and_apply_inserts_after_status_line"),
    ("R50 migrate: drop drift check", R,
     '''        if current != text:
            print(
                "[AUTO-009] REFUSE migrate: tasks file changed during the "''',
     '''        if False:
            print(
                "[AUTO-009] REFUSE migrate: tasks file changed during the "''',
     "TestMigrate::test_migrate_refuses_drift"),
    # ── loop script ──
    ("S01 loop: resolver missing -> silent NONE exit 0", S,
     '''        exit 1
    fi
    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE"''',
     '''        echo "NONE|||"
        exit 0
    fi
    python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE"''',
     "auto007 TestShellIntegration::test_resolver_missing_refuses_without_fallback"),
    ("S02 writer: blocked-human does not force true", S,
     '''if status_text.startswith("blocked-human"):''',
     '''if False:''',
     "TestShellWriterIntegration::test_writer_blocked_human_from_false_sets_true"),
    ("S03 writer: done accepted without explicit false", S,
     '''    if gate_match is None or gate_match.group(1) != "false":''',
     '''    if False:''',
     "TestShellWriterIntegration::test_writer_done_refused_without_explicit_false"),
    ("S04a writer: duplicate gate lines tolerated (other statuses)", S,
     '''else:
    if len(gate_lines) > 1:''',
     '''else:
    if len(gate_lines) > 9:''',
     "TestShellWriterIntegration::test_writer_refuses_duplicate_gate_lines"),
    ("S04b writer: duplicate gate lines tolerated (blocked-human)", S,
     '''if status_text.startswith("blocked-human"):
    if len(gate_lines) > 1:''',
     '''if status_text.startswith("blocked-human"):
    if len(gate_lines) > 9:''',
     "TestShellWriterIntegration::test_writer_refuses_duplicate_gate_lines"),
    ("S05 loop: done write failure swallowed", S,
     '''    update_task_status "done -- commit ${COMMIT_HASH}" || exit 1''',
     '''    update_task_status "done -- commit ${COMMIT_HASH}"''',
     "TestShellWriterIntegration::test_done_write_refused_fails_harness"),
    ("S06 loop: commit failure swallowed", S,
     '''    git commit -m "docs: mark $TASK_ID done after auto run" || exit 1''',
     '''    git commit -m "docs: mark $TASK_ID done after auto run"''',
     "(no test known — checks whether the || exit 1 is locked)"),
    ("S07 loop: release failure never sets RELEASE_BLOCKED", S,
     '''    if [ "$release_failed" = true ]; then RESULT_STATUS="RELEASE_BLOCKED"; return 1; fi''',
     '''    if [ "$release_failed" = never ]; then RESULT_STATUS="RELEASE_BLOCKED"; return 1; fi''',
     "TestShellWriterIntegration::test_release_refusal_marks_release_blocked"),
    ("S08 loop: release result ignored", S,
     '''    if ! release_downstream; then''',
     '''    if false; then''',
     "TestShellWriterIntegration::test_release_refusal_marks_release_blocked"),
    ("S09 release_downstream: always returns 0", S,
     '''    return "$rel_exit"''',
     '''    return 0''',
     "TestShellWriterIntegration::test_release_refusal_marks_release_blocked"),
    ("S10 release_downstream: missing resolver returns 0", S,
     '''refusing to release without the resolver (ADR-008)"
        return 1''',
     '''refusing to release without the resolver (ADR-008)"
        return 0''',
     "TestShellWriterIntegration::test_resolver_missing_marks_release_blocked"),
    ("S11 loop: RELEASE_BLOCKED branch disabled", S,
     '''elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED" ]; then''',
     '''elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED_NEVER" ]; then''',
     "TestShellWriterIntegration::test_loop_tail_stops_batch_on_release_blocked"),
    ("S12 loop: final NEEDS_HUMAN write uses bare blocked", S,
     '''    update_task_status "blocked-human — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"''',
     '''    update_task_status "blocked — NEEDS_HUMAN, see docs/task_runs/$RUN_ID"''',
     "TestStaticPins::test_all_blocked_status_writes_are_blocked_human"),
    ("S13 release_downstream: exit status always 0 (PIPESTATUS ignored)", S,
     '''    local rel_exit=${PIPESTATUS[0]}''',
     '''    local rel_exit=0''',
     "TestShellWriterIntegration::test_release_refusal_marks_release_blocked"),
    ("S14 loop: mark_done_and_release called outside condition context", S,
     '''    if ! mark_done_and_release; then''',
     '''    if mark_done_and_release; then''',
     "TestStaticPins::test_mark_done_and_release_call_site_is_condition_context"),
]
