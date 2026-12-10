"""SCRATCH PROBE (main session, fix round 5, 2026-12-10 21:4x) — not product code.
Reads the working tree read-only: .venv/bin/python <this file> [repo_root].
"""
"""Read-only probe of the real pool for the fix-round design (AUTO-009 r12).

Design S ("strict run"): field lines = the run of col-0 ``- `` bullets at the
very top of a card body; blank lines do not interrupt; ANY other non-blank
line (indented continuation, nested list, fence, paragraph) ends the run.
Everything after the run is prose; field-looking lines there would be a
``stray_field_line`` diagnostic.

Reports: (1) would Design S drop any machine field the current rule reads?
(2) how many field-looking lines exist outside the run, by pattern?
(3) how often does a card body end at a col-0 ``---`` (region tail)?
"""
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(sys.argv[1] if len(sys.argv) > 1 else "/Users/maybee/TradingAgents-AShare")
spec = importlib.util.spec_from_file_location("tres", REPO / "scripts/task_dependency_resolver.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["tres"] = mod
spec.loader.exec_module(mod)

text = (REPO / "docs/TASKS.md").read_text(encoding="utf-8")
tasks = mod.parse_tasks(text)
BULLET = re.compile(r"^-\s+")
NAMES = r"(?:status|状态|depends_on|auto_release|human_gate)"
LOOSE = re.compile(rf"^-\s+\*\*{NAMES}\*\*\s*[：:,]", re.IGNORECASE)
LOOSE_IND = re.compile(rf"^\s+-\s+\*\*{NAMES}\*\*\s*[：:,]", re.IGNORECASE)
NEARMISS = re.compile(rf"^\s*[-*+]\s*\*\*{NAMES}\*\*", re.IGNORECASE)
NOSEP = re.compile(rf"^\s*[-*+]\s*\*\*{NAMES}\*\*(?!\s*[：:,])", re.IGNORECASE)
MENTION = re.compile(rf"\*\*{NAMES}\*\*", re.IGNORECASE)
REGION_END = re.compile(r"^#{1,3}(?=\s|$)", re.MULTILINE)


def run_strict(body: str):
    """(end_line_index_exclusive, field_line_indices) under Design S."""
    out = []
    for idx, line in enumerate(body.split("\n")):
        if not line.strip():
            continue
        if not BULLET.match(line):
            return idx, out
        out.append(idx)
    return None, out


dropped = []          # (task_id, kind, [field line numbers lost])
stray = {k: [] for k in ("a_col0_loose", "b_indented_loose", "c_nearmiss_marker", "d_nosep")}
tails = 0
tail_field_lines = []
indented_before_field = Counter()
for t in tasks:
    body = t.body
    end, run = run_strict(body)
    lines = body.split("\n")
    after = lines[end:] if end is not None else []
    # (1) machine fields the current rule reads but Design S would not
    lost = [ln for ln in run if False]
    cur_fields = {li: ln for li, ln in mod._card_header_lines(body) if LOOSE.match(ln)}
    s_fields = {li: lines[li] for li in run if LOOSE.match(lines[li])}
    gone = {li: ln[:60] for li, ln in cur_fields.items() if li not in s_fields}
    if gone:
        dropped.append((t.task_id, t.status_kind, t.human_gate, gone))
    first_indented = next((i for i, ln in enumerate(lines) if ln.strip() and ln[0] in (" \t")), None)
    if first_indented is not None:
        for li in cur_fields:
            if li > first_indented:
                indented_before_field[t.task_id] += 1
    # (2) field-looking lines outside the run, within the card region
    m2 = REGION_END.search(text, t.body_offset)
    region = text[t.body_offset: m2.start() if m2 else len(text)]
    # lines of the region after the parse body (tail)
    if len(body) < len(region):
        tails += 1
        tail = region[len(body):]
        for ln in tail.split("\n"):
            if LOOSE.match(ln) or LOOSE_IND.match(ln):
                tail_field_lines.append((t.task_id, ln[:70]))
    for off, ln in enumerate(after):
        if LOOSE.match(ln):
            stray["a_col0_loose"].append((t.task_id, t.status_kind, ln[:70]))
        elif LOOSE_IND.match(ln):
            stray["b_indented_loose"].append((t.task_id, t.status_kind, ln[:70]))
        elif NEARMISS.match(ln):
            stray["c_nearmiss_marker"].append((t.task_id, t.status_kind, ln[:70]))
        elif NOSEP.search(ln):
            stray["d_nosep"].append((t.task_id, t.status_kind, ln[:70]))

print(f"cards parsed: {len(tasks)}")
print(f"(1a) cards where Design S loses a machine field the current rule reads: {len(dropped)}")
for row in dropped[:40]:
    print("     ", row)
print(f"(1b) cards with a machine field AFTER an indented non-blank line (current rule): {len(indented_before_field)}")
for tid, n in list(indented_before_field.items())[:40]:
    print("     ", tid, n)
for k, v in stray.items():
    ids = sorted({x[0] for x in v})
    print(f"(2) {k}: lines={len(v)} cards={len(ids)}")
    for x in v[:12]:
        print("       ", x)
print(f"(3) cards whose parse body ends before the region does (col-0 '---' inside region): {tails}")
for x in tail_field_lines[:20]:
    print("     tail field-looking:", x)
