"""Third targeted batch: cleanup masking, WARN card list, dedupe (final tree)."""
FAST = [
    "tests/test_auto009_resolver_hardening.py",
    "tests/test_auto009_human_gate.py",
    "tests/test_auto007_dependency_aware_claim.py",
]
R = "scripts/task_dependency_resolver.py"
MUTATIONS = [
    ("O2 atomic write: cleanup failure masks the original error", R,
     '        except OSError:\n            pass\n        raise\n',
     '        except OSError:\n            raise\n        raise\n', FAST),
    ("E8b claim: WARN lists only the last card", R,
     '            "card fields): " + ", ".join(tail_cards),\n',
     '            "card fields): " + ", ".join(tail_cards[-1:]),\n', FAST),
    ("E8c claim: WARN card ids replaced by a count", R,
     '            "card fields): " + ", ".join(tail_cards),\n',
     '            "card fields): " + str(len(tail_cards)),\n', FAST),
    ("E10 dry-run: tail names in reverse order", R,
     '''print(f"- `{t.task_id}` [{','.join(t.tail_field_lines)}]")''',
     '''print(f"- `{t.task_id}` [{','.join(t.tail_field_lines[::-1])}]")''', FAST),
    ("E11 dry-run: tail names replaced by the card issues", R,
     '''print(f"- `{t.task_id}` [{','.join(t.tail_field_lines)}]")''',
     '''print(f"- `{t.task_id}` [{','.join(t.issues)}]")''', FAST),
]
