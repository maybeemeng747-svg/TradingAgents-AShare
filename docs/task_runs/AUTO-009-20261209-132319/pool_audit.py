"""Read-only before/after audit of docs/TASKS.md for the AUTO-009 human_gate migration.

Usage: python pool_audit.py <repo> <old_resolver.py> <new_resolver.py>

Compares HEAD:docs/TASKS.md (old resolver) with the working copy (new resolver).
Writes nothing into the repo.
"""
import difflib
import importlib.util
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

repo, old_path, new_path = sys.argv[1:4]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses need the module registered
    spec.loader.exec_module(mod)
    return mod


old = load(old_path, "resolver_old")
new = load(new_path, "resolver_new")

old_text = subprocess.run(
    ["git", "-C", repo, "show", "HEAD:docs/TASKS.md"],
    capture_output=True, text=True, check=True,
).stdout
new_text = Path(repo, "docs/TASKS.md").read_text(encoding="utf-8")

old_tasks = old.parse_tasks(old_text)
new_tasks = new.parse_tasks(new_text)
problems = []

if [t.task_id for t in old_tasks] != [t.task_id for t in new_tasks]:
    problems.append("task ID list / order changed")
old_by = {t.task_id: t for t in old_tasks}
new_by = {t.task_id: t for t in new_tasks}

HAND_EDITED_STATUS = {"AUTO-009", "UPSTREAM-081-005", "B-002-R1"}
kind_flips = []
for tid, o in old_by.items():
    n = new_by.get(tid)
    if n is None:
        continue
    if o.status_kind != n.status_kind and tid not in HAND_EDITED_STATUS:
        kind_flips.append((tid, o.status_kind, n.status_kind))
    if (o.priority, o.depends_on, o.auto_release, o.title) != (
        n.priority, n.depends_on, n.auto_release, n.title
    ):
        problems.append(f"business metadata changed: {tid}")
    if o.status != n.status and tid not in HAND_EDITED_STATUS:
        problems.append(f"status text changed: {tid}")
    if n.issues:
        problems.append(f"metadata issue after migration: {tid} {n.issues}")
    if n.human_gate is None and n.status_kind != "proposed":
        print(f"  still without human_gate (unresolved): {tid} [{n.status_kind}]")

print(f"tasks: old={len(old_tasks)} new={len(new_tasks)}")
print("old kinds:", dict(Counter(t.status_kind for t in old_tasks)))
print("new kinds:", dict(Counter(t.status_kind for t in new_tasks)))
print("kind flips:", kind_flips or "NONE")
gate_by_kind = Counter((t.status_kind, str(t.human_gate)) for t in new_tasks)
print("human_gate by kind:")
for (kind, gate), cnt in sorted(gate_by_kind.items()):
    print(f"  {kind:14s} gate={gate:5s} {cnt}")

# Line-level diff: only human_gate lines may be added; only the hand-edited lines removed.
added = [l[2:] for l in difflib.ndiff(old_text.splitlines(), new_text.splitlines()) if l.startswith("+ ")]
removed = [l[2:] for l in difflib.ndiff(old_text.splitlines(), new_text.splitlines()) if l.startswith("- ")]
gate_line = re.compile(r"^- \*\*human_gate\*\*：(true|false)$")
odd_added = [l for l in added if not gate_line.match(l)]
odd_removed = list(removed)
print(f"added lines: {len(added)} (human_gate lines: {sum(1 for l in added if gate_line.match(l))})")
print(f"removed lines: {len(removed)}")
for l in odd_added:
    print("  ADDED (non-field):", l[:150])
for l in odd_removed:
    print("  REMOVED:", l[:150])

# Old-vs-new done semantics and picker output.
old_done = old.collect_done_ids(old_tasks)
new_done = new.collect_done_ids(new_tasks)
print(f"done ids: old={len(old_done)} new={len(new_done)}")
print("  only old:", sorted(old_done - new_done))
print("  only new:", sorted(new_done - old_done))

with tempfile.TemporaryDirectory() as tmp:
    p_old, p_new = Path(tmp, "old.md"), Path(tmp, "new.md")
    p_old.write_text(old_text, encoding="utf-8")
    p_new.write_text(new_text, encoding="utf-8")
    for label, script, target in (("old", old_path, p_old), ("new", new_path, p_new)):
        claim = subprocess.run([sys.executable, script, "claim", "--tasks-file", str(target)],
                               capture_output=True, text=True)
        dry = subprocess.run([sys.executable, script, "dry-run", "--tasks-file", str(target)],
                             capture_output=True, text=True)
        print(f"[{label}] claim rc={claim.returncode}: {claim.stdout.strip()[:120]}")
        print(f"[{label}] claim stderr: {claim.stderr.strip()[:600]}")
        print(f"[{label}] dry-run rc={dry.returncode}")
        Path(f"/tmp/ta-stage/auto009/after_dryrun_{label}.txt").write_text(dry.stdout, encoding="utf-8")

print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
for p in problems:
    print(" -", p)
sys.exit(1 if problems or kind_flips else 0)
