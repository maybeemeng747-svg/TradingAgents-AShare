"""Main-session mutation list for AUTO-009 fix round 5 (r12 code).

Entry: (name, relpath, old, new, tests, nth). `tests` selects the test files
run for that mutant (FAST = the three fast files; LOOP = human_gate + e2e).
Patterns are matched against the literal file text.
"""
FAST = [
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto007_dependency_aware_claim.py",
]
LOOP = [
    "tests/test_auto009_human_gate.py",
    "tests/test_auto009_loop_e2e.py",
]
R = "scripts/task_dependency_resolver.py"
S = "scripts/auto_dev_loop.sh"

_LOCATOR = r'r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",'
_LOCATOR_OLD = r'r"(^###\s+" + re.escape(task_id) + r"\s*:.*?)(?=\n###|\n---|\Z)",'
_LOCATOR_NOANCHOR = r'r"(###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",'
_LOCATOR_EMPTY_TITLE = r'r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]*\n.*?)(?=\n###|\n---|\Z)",'

MUTATIONS = [
    # A. _is_block_opener -------------------------------------------------------
    ("A1 opener: backtick fence not an opener", R,
     's.startswith(("```", "~~~", "$$"))', 's.startswith(("~~~", "$$"))', FAST),
    ("A2 opener: tilde fence not an opener", R,
     's.startswith(("```", "~~~", "$$"))', 's.startswith(("```", "$$"))', FAST),
    ("A3 opener: $$ not an opener", R,
     's.startswith(("```", "~~~", "$$"))', 's.startswith(("```", "~~~"))', FAST),
    ("A4 opener: < only letters", R,
     'return len(s) > 1 and (s[1] in "!?/" or s[1].isalpha())', 'return len(s) > 1 and s[1].isalpha()', FAST),
    ("A5 opener: < only !?/", R,
     'return len(s) > 1 and (s[1] in "!?/" or s[1].isalpha())', 'return len(s) > 1 and s[1] in "!?/"', FAST),
    ("A6 opener: # not an opener", R,
     '    return s[:1] == "#"\n', '    return False\n', FAST),
    # B. header scan --------------------------------------------------------------
    ("B1 header: indented opener skipped again", R,
     '            if _is_block_opener(line):\n                break\n            continue\n', '            continue\n', FAST),
    ("B2 header: tab-indented lines terminate", R,
     'if line[0] in (" ", "\\t"):', 'if line[0] == " ":', FAST),
    # C. stray regex -------------------------------------------------------------
    ("C1 stray regex: status not field-looking", R,
     r'(?P<name>status|状态|depends_on|auto_release|human_gate)', r'(?P<name>状态|depends_on|auto_release|human_gate)', FAST),
    ("C2 stray regex: 状态 not field-looking", R,
     r'(?P<name>status|状态|depends_on|auto_release|human_gate)', r'(?P<name>status|depends_on|auto_release|human_gate)', FAST),
    ("C3 stray regex: depends_on not field-looking", R,
     r'(?P<name>status|状态|depends_on|auto_release|human_gate)', r'(?P<name>status|状态|auto_release|human_gate)', FAST),
    ("C4 stray regex: auto_release not field-looking", R,
     r'(?P<name>status|状态|depends_on|auto_release|human_gate)', r'(?P<name>status|状态|depends_on|human_gate)', FAST),
    ("C5 stray regex: human_gate not field-looking", R,
     r'(?P<name>status|状态|depends_on|auto_release|human_gate)', r'(?P<name>status|状态|depends_on|auto_release)', FAST),
    ("C6 stray regex: star/plus markers not field-looking", R,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"', r'r"^(?:[-]|\d{1,9}[.)])\s*\*{0,2}\s*"', FAST),
    ("C7 stray regex: numbered markers not field-looking", R,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"', r'r"^(?:[-*+])\s*\*{0,2}\s*"', FAST),
    ("C8 stray regex: bold required", R,
     '    r"^(?:[-*+]|\\d{1,9}[.)])\\s*\\*{0,2}\\s*"\n'
     + '    r"(?P<name>status|状态|depends_on|auto_release|human_gate)"\n'
     + '    r"\\*{0,2}(?:$|[\\s：:,（(])",\n',
     '    r"^(?:[-*+]|\\d{1,9}[.)])\\s*\\**\\s*"\n'
     + '    r"(?P<name>status|状态|depends_on|auto_release|human_gate)"\n'
     + '    r"\\*\\*(?:$|[\\s：:,（(])",\n', FAST),
    ("C9 stray regex: no space/paren after the name", R,
     '    r"\\*{0,2}(?:$|[\\s：:,（(])",\n',
     '    r"\\*{0,2}(?:$|[：:,])",\n', FAST),
    # D. classification ----------------------------------------------------------
    ("D1 classify: zone always tail", R,
     'zone = "section" if (i in run_lines or i < body_line_count) else "tail"', 'zone = "tail"', FAST),
    ("D2 classify: zone always section", R,
     'zone = "section" if (i in run_lines or i < body_line_count) else "tail"', 'zone = "section"', FAST),
    ("D3 classify: human_gate tolerated in a done card tail", R,
     'elif status_kind == "done" and name != "human_gate":', 'elif status_kind == "done":', FAST),
    ("D4 classify: done condition inverted", R,
     'elif status_kind == "done" and name != "human_gate":', 'elif status_kind != "done" and name != "human_gate":', FAST),
    ("D5 classify: leading-list lines skipped wholesale", R,
     'if i in run_lines and any(rx.match(line) for rx in field_res):', 'if i in run_lines:', FAST),
    ("D6 classify: check range never ends (always to EOF)", R,
     'region_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)', 'region_end = len(text)', FAST),
    ("D7 classify: section lines never diagnosed", R,
     '            if zone == "section":\n                stray = True\n', '            if zone == "section":\n                stray = False\n', FAST),
    ("D8 classify: tail lines on a done card diagnosed as stray", R,
     '            elif status_kind == "done" and name != "human_gate":\n                stray = False\n',
     '            elif status_kind == "done" and name != "human_gate":\n                stray = True\n', FAST),
    # E. reporting ---------------------------------------------------------------
    ("E1 claim: no tail_field_lines WARN", R,
     '    tail_cards = [t.task_id for t in tasks if t.tail_field_lines]\n    if tail_cards:\n',
     '    tail_cards = [t.task_id for t in tasks if t.tail_field_lines]\n    if False:\n', FAST),
    ("E2 dry-run: tail section always (none)", R,
     '    tail_cards = [t for t in tasks if t.tail_field_lines]\n    print(\n        "## Done cards with field-looking lines after the card section "',
     '    tail_cards = []\n    print(\n        "## Done cards with field-looking lines after the card section "', FAST),
    ("E3 Task: tail_field_lines never attached", R,
     '                tail_field_lines=tuple(tail_field_lines),\n', '                tail_field_lines=(),\n', FAST),
    # F. heading / locator regexes -----------------------------------------------
    ("F1 section regex: \\s and cross-line title again", R,
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n",
     r'    r"^###\s+([A-Za-z0-9][\w-]*)\s*:\s*(.+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n", FAST),
    ("F1b section regex: title may cross lines", R,
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n",
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*(.+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n", FAST),
    ("F1c section regex: whitespace may span lines", R,
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n",
     r'    r"^###\s+([A-Za-z0-9][\w-]*)\s*:\s*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n", FAST),
    ("F2 flip locator: \\s and cross-line title again", R, _LOCATOR, _LOCATOR_OLD, FAST, 1),
    ("F3 insert locator: \\s and cross-line title again", R, _LOCATOR, _LOCATOR_OLD, FAST, 2),
    ("F4 write-status locator: \\s and cross-line title again", R,
     r'r"(^###[ \t]+" + re.escape(target_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",',
     r'r"(^###\s+" + re.escape(target_id) + r"\s*:.*?)(?=\n###|\n---|\Z)",', FAST),
    ("F5 flip locator: no line-start anchor", R, _LOCATOR, _LOCATOR_NOANCHOR, FAST, 1),
    ("F6 insert locator: no line-start anchor", R, _LOCATOR, _LOCATOR_NOANCHOR, FAST, 2),
    # G. atomic write --------------------------------------------------------------
    ("G1 atomic write: cleanup only around replace", R,
     '    try:\n        with open(tmp, "w", encoding="utf-8") as fh:\n            fh.write(text)\n            fh.flush()\n            os.fsync(fh.fileno())\n        os.replace(tmp, path)\n    except BaseException:\n',
     '    with open(tmp, "w", encoding="utf-8") as fh:\n        fh.write(text)\n        fh.flush()\n        os.fsync(fh.fileno())\n    try:\n        os.replace(tmp, path)\n    except BaseException:\n', FAST),
    ("G2 atomic write: no flush before fsync", R,
     '            fh.flush()\n            os.fsync(fh.fileno())\n', '            os.fsync(fh.fileno())\n', FAST),
    ("G3 atomic write: failure swallowed", R,
     '            pass\n        raise\n\n\ndef cmd_release', '            pass\n\n\ndef cmd_release', FAST),
    ("G4 atomic write: KeyboardInterrupt not cleaned up", R,
     '    except BaseException:\n        try:\n            tmp.unlink(missing_ok=True)', '    except OSError:\n        try:\n            tmp.unlink(missing_ok=True)', FAST),
    # H. loop script guards ----------------------------------------------------------
    ("H1 loop: summary append no || exit 1", S,
     '        } >> "$RUN_DIR/summary.md" || exit 1\n', '        } >> "$RUN_DIR/summary.md"\n', LOOP),
    ("H2 loop: DEVLOG append no || exit 1", S,
     '        } >> "$DEVLOG_FILE" || exit 1\n', '        } >> "$DEVLOG_FILE"\n', LOOP),
    # ── second batch (added after r13/r14, final tree) ─────────────────────────
    ("F7 flip locator: title may be empty", R, _LOCATOR, _LOCATOR_EMPTY_TITLE, FAST, 1),
    ("F8 insert locator: title may be empty", R, _LOCATOR, _LOCATOR_EMPTY_TITLE, FAST, 2),
    ("F9 write-status locator: title may be empty", R,
     r'r"(^###[ \t]+" + re.escape(target_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",',
     r'r"(^###[ \t]+" + re.escape(target_id) + r"[ \t]*:[ \t]*[^\n]*\n.*?)(?=\n###|\n---|\Z)",', FAST),
    ("F10 section regex: title may be empty", R,
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n",
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]*)\n(.*?)(?=\n###|\n---|\Z)",' + "\n", FAST),
    ("F11 section regex: whitespace after ### may span lines", R,
     r'    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n",
     r'    r"^###\s+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",' + "\n", FAST),
    ("C10 stray regex: not case-insensitive", R,
     '    r"\\*{0,2}(?:$|[\\s：:,（(])",\n    re.IGNORECASE,\n)',
     '    r"\\*{0,2}(?:$|[\\s：:,（(])",\n    0,\n)', FAST),
    ("I3 stray regex: space required after the marker", R,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"', r'r"^(?:[-*+]|\d{1,9}[.)])\s+\*{0,2}\s*"', FAST),
    ("I4 stray regex: numbered marker needs a dot", R,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"', r'r"^(?:[-*+]|\d{1,9}[.])\s*\*{0,2}\s*"', FAST),
    ("D10 classify: 状态 not normalised to status", R,
     'name = "status" if raw == "状态" else raw', 'name = raw', FAST),
    ("D11 classify: zone boundary is <=", R,
     'zone = "section" if (i in run_lines or i < body_line_count) else "tail"',
     'zone = "section" if (i in run_lines or i <= body_line_count) else "tail"', FAST),
    ("D12 classify: region ends at the next card's body", R,
     'region_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)',
     'region_end = matches[idx + 1].start(3) if idx + 1 < len(matches) else len(text)', FAST),
    ("D14 classify: human_gate canonical lines not skipped in the list", R,
     'if i in run_lines and any(rx.match(line) for rx in field_res):',
     'if i in run_lines and any(rx.match(line) for rx in field_res[:3]):', FAST),
    ("D15 classify: canonical lines skipped wherever they are", R,
     'if i in run_lines and any(rx.match(line) for rx in field_res):',
     'if any(rx.match(line) for rx in field_res):', FAST),
    ("D16 classify: leading whitespace not stripped", R,
     'sm = _STRAY_FIELD_RE.match(line.strip())', 'sm = _STRAY_FIELD_RE.match(line)', FAST),
    ("E4 report: tail names may repeat", R,
     'elif name not in tail_field_lines:', 'elif True:', FAST),
    ("E7 dry-run: tail section prints no names", R,
     '''print(f"- `{t.task_id}` [{','.join(t.tail_field_lines)}]")''',
     '''print(f"- `{t.task_id}` []")''', FAST),
    ("E8 claim: WARN lists the wrong cards", R,
     '    tail_cards = [t.task_id for t in tasks if t.tail_field_lines]\n    if tail_cards:\n',
     '    tail_cards = [t.task_id for t in tasks if not t.tail_field_lines]\n    if tail_cards:\n', FAST),
    ("E9 dry-run: tail section lists the wrong cards", R,
     '    tail_cards = [t for t in tasks if t.tail_field_lines]\n    print(\n        "## Done cards',
     '    tail_cards = [t for t in tasks if not t.tail_field_lines]\n    print(\n        "## Done cards', FAST),
    ("G5 atomic write: no cleanup at all", R,
     '    except BaseException:\n        try:\n            tmp.unlink(missing_ok=True)\n        except OSError:\n            pass\n        raise\n',
     '    except BaseException:\n        raise\n', FAST),
    ("G6 atomic write: writes the target directly", R,
     'tmp = path.parent / (path.name + ".tmp-auto009")', 'tmp = path', FAST),
    ("G7 atomic write: no fsync", R,
     '            fh.flush()\n            os.fsync(fh.fileno())\n', '            fh.flush()\n', FAST),
    ("I1 opener: lone < not guarded", R,
     'return len(s) > 1 and (s[1] in "!?/" or s[1].isalpha())',
     'return s[1] in "!?/" or s[1].isalpha()', FAST),
]


def _live(m):
    from pathlib import Path
    text = (Path("/Users/maybee/TradingAgents-AShare") / m[1]).read_text(encoding="utf-8")
    return text.count(m[2]) >= (m[5] if len(m) > 5 else 1)


if __name__ == "__main__":
    import sys
    stale = [m[0] for m in MUTATIONS if not _live(m)]
    for name in stale:
        print("STALE " + name)
    print(f"mutations: {len(MUTATIONS)}; stale: {len(stale)}")
    sys.exit(1 if stale else 0)
