"""SCRATCH PROBE (main session, fix round 5, 2026-12-10 21:4x) — not product code.
Run from anywhere: .venv/bin/python <this file> — it reads the working tree read-only.
It loads the scratch prototype `proto_resolver_strict.py` next to this file: the STRICT
variant of the new rules (every field-looking line outside the leading list is a
diagnostic, with no tolerance for history in done cards). The shipped rule adds the
done-card tail tolerance described in task.md section 18.
"""
"""Quantify the real-pool impact of strict stray detection (read-only)."""
import importlib.util
import sys
from pathlib import Path

REPO = Path("/Users/maybee/TradingAgents-AShare")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cand = load("cand", REPO / "scripts/task_dependency_resolver.py")
proto = load("proto", STAGE := Path(__file__).resolve().parent / "proto_resolver_strict.py")
text = (REPO / "docs/TASKS.md").read_text(encoding="utf-8")
a = {t.task_id: t for t in cand.parse_tasks(text)}
b = {t.task_id: t for t in proto.parse_tasks(text)}
flagged = sorted(t for t in b if "stray_field_line" in b[t].issues)
print("flagged:", [(t, b[t].status_kind) for t in flagged])

# where do the flagged lines sit: inside the ### section body, or beyond it (#### / ---)?
for tid in flagged:
    m = proto._SECTION_RE.search(text, b[tid].body_offset)
    body_end_abs = m.end()
    region_end = proto._REGION_END_RE.search(text, m.end())
    region = text[m.start(3): region_end.start() if region_end else len(text)]
    run_idx = {li for li, _ in proto._card_header_lines(b[tid].body)}
    body_lines = b[tid].body.split("\n")
    in_body = beyond = 0
    for i, ln in enumerate(region.split("\n")):
        if i in run_idx or not proto._STRAY_FIELD_RE.match(ln.strip()):
            continue
        if i < len(body_lines):
            in_body += 1
        else:
            beyond += 1
    print(f"  {tid}: stray lines inside section body={in_body}, beyond body (####/---)={beyond}; body ends before: {text[body_end_abs:body_end_abs+40].splitlines()[1][:50]!r}")

# who depends on the flagged cards?
deps = {}
for t in b.values():
    for d in t.depends_on:
        if d in flagged:
            deps.setdefault(d, []).append((t.task_id, t.status_kind, t.human_gate))
print("declared dependents of flagged cards (direct):")
for d, lst in deps.items():
    print("  ", d, "<-", lst)
print("tasks (any status) with depends_on pointing at flagged cards:", sum(len(v) for v in deps.values()))

# claimable set and gating problems before/after
for label, mod, pool in (("candidate", cand, a), ("prototype", proto, b)):
    tasks = list(pool.values())
    done = mod.collect_done_ids(tasks)
    claimable = sorted(t.task_id for t in tasks if mod.is_claimable(t, done)[0])
    problems = mod.gating_problems(tasks)
    blocked = sorted((t.task_id, mod.is_claimable(t, done)[1]) for t in tasks if t.status_kind in ("ready", "blocked_auto") and not mod.is_claimable(t, done)[0])
    print(f"{label}: done_ids={len(done)} claimable={claimable} gating_problems={problems}")
    print(f"   non-claimable ready/blocked_auto: {blocked}")
