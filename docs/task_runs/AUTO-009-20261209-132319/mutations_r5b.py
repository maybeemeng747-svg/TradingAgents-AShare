"""Second targeted batch for AUTO-009 fix round 5 (final tree, after the 64-run).

Same entry shape as mutations_r5.py: (name, relpath, old, new, tests, nth).
"""
FAST = [
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto007_dependency_aware_claim.py",
]
R = "scripts/task_dependency_resolver.py"

_TERM = r'    r"\*{0,2}(?:$|[\s：:,（(])",'
_OPEN = r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"'
_SECTION_OLD = '    r"^###[ \\t]+([A-Za-z0-9][\\w-]*)[ \\t]*:[ \\t]*([^\\n]+?)\\n(.*?)(?=\\n###|\\n---|\\Z)",\n    re.DOTALL | re.MULTILINE,\n'
_SECTION_NO_SEP = '    r"^###[ \\t]+([A-Za-z0-9][\\w-]*)[ \\t]*:[ \\t]*([^\\n]+?)\\n(.*?)(?=\\n###|\\Z)",\n    re.DOTALL | re.MULTILINE,\n'
_LOCATOR = r'r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",'
_LOCATOR_NO_SEP = r'r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\Z)",'

MUTATIONS = [
    # T. terminators of _STRAY_FIELD_RE -----------------------------------------
    ("T1 terminator: full-width colon dropped", R, _TERM, r'    r"\*{0,2}(?:$|[\s:,（(])",', FAST),
    ("T2 terminator: ASCII colon dropped", R, _TERM, r'    r"\*{0,2}(?:$|[\s：,（(])",', FAST),
    ("T3 terminator: comma dropped", R, _TERM, r'    r"\*{0,2}(?:$|[\s：:（(])",', FAST),
    ("T4 terminator: full-width paren dropped", R, _TERM, r'    r"\*{0,2}(?:$|[\s：:, (])",', FAST),
    ("T5 terminator: ASCII paren dropped", R, _TERM, r'    r"\*{0,2}(?:$|[\s：:,（])",', FAST),
    ("T6 terminator: whitespace dropped", R, _TERM, r'    r"\*{0,2}(?:$|[：:,（(])",', FAST),
    ("T7 terminator: end of line dropped", R, _TERM, r'    r"\*{0,2}(?:[\s：:,（(])",', FAST),
    ("T8 stray regex: closing bold required", R, _TERM,
     r'    r"\*\*(?:$|[\s：:,（(])",', FAST),
    ("T9 stray regex: opening bold required", R, _OPEN,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*\*\s*"', FAST),
    # O. other logic ---------------------------------------------------------------
    ("O1 classify: stray issue appended per line", R,
     '                if "stray_field_line" not in issues:\n                    issues.append("stray_field_line")\n',
     '                issues.append("stray_field_line")\n', FAST),
    ("O2 atomic write: cleanup failure masks the original error", R,
     '        try:\n            tmp.unlink(missing_ok=True)\n        except OSError:\n            pass\n        raise\n',
     '        try:\n            tmp.unlink(missing_ok=True)\n        raise\n', FAST),
    ("O4 classify: zone ignores run_lines", R,
     'zone = "section" if (i in run_lines or i < body_line_count) else "tail"',
     'zone = "section" if i < body_line_count else "tail"', FAST),
    ("O5 opener: tabs not stripped", R,
     'def _is_block_opener(line: str) -> bool:\n    s = line.strip()\n',
     'def _is_block_opener(line: str) -> bool:\n    s = line.strip(" ")\n', FAST),
    ("O10 classify: canonical check uses search", R,
     'if i in run_lines and any(rx.match(line) for rx in field_res):',
     'if i in run_lines and any(rx.search(line) for rx in field_res):', FAST),
    ("O11 classify: field name not lower-cased", R,
     'raw = sm.group("name").lower()', 'raw = sm.group("name")', FAST),
    ("O16 classify: region starts at the title line", R,
     'region_text = text[m.start(3):region_end]', 'region_text = text[m.start(2):region_end]', FAST),
    # L. lookaheads ----------------------------------------------------------------
    ("L1 section regex: --- not a boundary", R, _SECTION_OLD, _SECTION_NO_SEP, FAST),
    ("L3 flip locator: --- not a boundary", R, _LOCATOR, _LOCATOR_NO_SEP, FAST, 1),
    ("L4 insert locator: --- not a boundary", R, _LOCATOR, _LOCATOR_NO_SEP, FAST, 2),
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
