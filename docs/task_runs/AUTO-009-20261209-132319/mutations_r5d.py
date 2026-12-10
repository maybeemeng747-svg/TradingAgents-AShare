"""Fourth batch: the reviewer's round-4 test-gap mutants (final tree)."""
FAST = [
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto007_dependency_aware_claim.py",
]
R = "scripts/task_dependency_resolver.py"
MUTATIONS = [
    ("W1 claim: no metadata_invalid WARN for stray-only cards", R,
     '    for t in tasks:\n        if t.issues:\n            print(\n                f"[AUTO-007] WARN metadata_invalid (non-gating) "',
     '    for t in tasks:\n        if t.issues and t.issues != ("stray_field_line",):\n            print(\n                f"[AUTO-007] WARN metadata_invalid (non-gating) "', FAST),
    ("W2 stray regex: numbered marker is a single digit", R,
     r'r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"', r'r"^(?:[-*+]|\d[.)])\s*\*{0,2}\s*"', FAST),
    ("W3 classify: body line count off by one", R,
     'body_line_count = len(body.split("\\n"))', 'body_line_count = len(body.split("\\n")) - 1', FAST),
]
