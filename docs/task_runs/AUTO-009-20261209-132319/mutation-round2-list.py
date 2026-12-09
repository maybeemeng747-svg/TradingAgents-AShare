"""Round-2 re-verification: the 5 survivors from round 1, 2 new mutants for the writer fixes, and every loop-script mutant."""
ns = {}
_p = "/tmp/ta-stage/auto009/mutations_r1.py"
exec(compile(open(_p, encoding="utf-8").read(), _p, "exec"), ns)
_keep = (
    "R21 _is_human_gated: blocked-human never a leaf",
    "R22 _closure: descend into human-held leaves",
    "S04b writer: duplicate gate lines tolerated (blocked-human)",
    "S05 loop: done write failure swallowed",
    "S06 loop: commit failure swallowed",
)
S = "scripts/auto_dev_loop.sh"
MUTATIONS = [m for m in ns["MUTATIONS"] if m[0] in _keep or m[1] == S]
MUTATIONS += [
    ("W01 writer: field-name match case-sensitive again (findall)", S,
     '''    r"-\\s+\\*\\*human_gate\\*\\*\\s*[：:,][^\\n]*", new_section, re.IGNORECASE''',
     '''    r"-\\s+\\*\\*human_gate\\*\\*\\s*[：:,][^\\n]*", new_section, 0''',
     "TestShellWriterIntegration::test_writer_case_insensitive_field_name_done_kept"),
    ("W02 writer: replace pattern swallows newline again", S,
     '''            r"(- \\*\\*human_gate\\*\\*\\s*[：:,]+)[^\\n]*",''',
     '''            r"(- \\*\\*human_gate\\*\\*\\s*[：:,]+\\s*).*",''',
     "TestShellWriterIntegration::test_writer_blocked_human_replaces_empty_value_line_only"),
]
