#!/usr/bin/env python3
"""Behaviour probes for the AUTO-009 field-line rule, fix round 5 (review round 4).

Contract under test (task.md section 18):

  * an INDENTED block-opener line ends the card's leading list;
  * a field-looking line that is not a leading-list field line is never silently
    ignored: inside the card section, or (after the section) on a non-done card,
    or a `human_gate` line anywhere -> `stray_field_line` (card unusable);
  * on a done card, status / depends_on / auto_release lines after the section
    (history) are only reported in `Task.tail_field_lines`.

Every probe builds a pool in memory / in a temp dir; the real TASKS.md is never
read or written.

Usage: python3 bypass_probe_r5.py [repo_root]
"""
import contextlib
import importlib.util
import io
import sys
import tempfile
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else "/Users/maybee/TradingAgents-AShare")
spec = importlib.util.spec_from_file_location("R_probe5", repo / "scripts" / "task_dependency_resolver.py")
R = importlib.util.module_from_spec(spec)
sys.modules["R_probe5"] = R  # dataclass modules need sys.modules registration
spec.loader.exec_module(R)

LINE = {
    "status": "- **状态**：blocked-human",
    "status_en": "- **status**：blocked-human",
    "depends_on": "- **depends_on**：X",
    "auto_release": "- **auto_release**：true",
    "human_gate": "- **human_gate**：true",
}

# position -> (lines inserted after the card's fields, the field line goes last)
POSITIONS = {
    "paragraph": ["一段说明。"],
    "fence-col0": ["```", "{L}", "```"],
    "comment-1line": ["<!-- 说明 -->"],
    "quote": ["> 说明"],
    "table": ["| a | b |", "|---|---|"],
    "empty-item": ["-"],
    "heading4": ["#### 备注"],
    "separator": ["---", ""],
    "sep-then-h2": ["---", "", "## A. 章节", ""],
    "indented-fence-1": [" ```", "{L}", " ```"],
    "indented-fence-2": ["  ```", "{L}", "  ```"],
    "indented-fence-3": ["   ```", "{L}", "   ```"],
    "indented-fence-4": ["    ```", "{L}", "    ```"],
    "indented-fence-tab": ["\t```", "{L}", "\t```"],
    "h2-in-fence-tail": ["```", "## 示例", "```"],
    "hash-no-colon-in-fence-tail": ["```", "### 备注", "### : 示例", "```"],
    "indented-between-fields": None,   # handled separately
}


def fields(status, gate, release=None, deps=None):
    out = ["- **优先级**：P1", f"- **状态**：{status}"]
    if gate is not None:
        out.append(f"- **human_gate**：{gate}")
    if deps is not None:
        out.append(f"- **depends_on**：{deps}")
    if release is not None:
        out.append(f"- **auto_release**：{release}")
    return out


def card(tid, status="ready", gate="false", after=("", None), title="任务", release=None, deps=None):
    """after = (position, line): the lines of `position` with `line` appended go
    after the card's own fields."""
    pos, line = after
    lines = [f"### {tid}: {title} (P1)"] + fields(status, gate, release, deps)
    if pos:
        block = POSITIONS[pos]
        if block is None:
            raise ValueError(pos)
        if "{L}" in block:
            lines += [ln if ln != "{L}" else line for ln in block]
        else:
            lines += list(block) + [line]
    return "\n".join(lines) + "\n"


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = R.main(argv)
    return rc, out.getvalue(), err.getvalue()


BAD = 0
TOTAL = 0


def report(name, problems):
    global BAD, TOTAL
    TOTAL += 1
    BAD += 1 if problems else 0
    print(("OK   " if not problems else "BAD  ") + name + ("" if not problems else "  <- " + "; ".join(problems)))


def pool(*cards):
    return "# 池\n\n" + "".join(c if c.endswith("\n") else c + "\n" for c in cards) + "\n"


def probe_stray(name, status, gate, after, release=None):
    text = pool(card("T", status=status, gate=gate, after=after, release=release, title="任务"), "\n")
    problems = []
    t = {x.task_id: x for x in R.parse_tasks(text)}["T"]
    if t.issues != ("stray_field_line",):
        problems.append(f"issues={t.issues}")
    if t.tail_field_lines:
        problems.append(f"tail={t.tail_field_lines}")
    done = R.collect_done_ids(R.parse_tasks(text))
    if "T" in done:
        problems.append("T counts as done")
    ok, _ = R.is_claimable(t, done)
    if ok:
        problems.append("claimable")
    with tempfile.TemporaryDirectory(prefix="ta-probe5-") as d:
        f = Path(d) / "TASKS.md"
        f.write_text(text, encoding="utf-8")
        rc, out, err = run(["claim", "--tasks-file", str(f)])
        if "T|" in out:
            problems.append("claim printed T")
        if status in ("ready", "blocked-auto") and rc == 0:
            problems.append("claim exit 0 on an invalid gating card")
        if "stray_field_line" not in err:
            problems.append("claim stderr has no stray_field_line")
        rc, out, err = run(["release", "--tasks-file", str(f), "--task-id", "T"])
        if rc == 0:
            problems.append("release accepted T as a basis")
    report(name, problems)


# ── A. outside-list field lines on ACTIVE cards ──────────────────────────────
ACTIVE = [("ready", "false", None), ("in_progress", "false", None), ("proposed", None, None),
          ("blocked-auto", "false", "true"), ("blocked-human", "true", None), ("unknown", "false", None)]
for status, gate, release in ACTIVE:
    for name_key, line in LINE.items():
        probe_stray(f"A {status:13} {name_key:12} after paragraph", status, gate, ("paragraph", line), release)
for pos in ("fence-col0", "comment-1line", "quote", "table", "empty-item", "heading4", "separator",
            "sep-then-h2", "h2-in-fence-tail", "hash-no-colon-in-fence-tail",
            "indented-fence-1", "indented-fence-2", "indented-fence-3", "indented-fence-4", "indented-fence-tab"):
    probe_stray(f"A ready        depends_on   after {pos}", "ready", "false", (pos, LINE["depends_on"]))
# the same positions with a late human_gate / status line on a ready card
for key in ("human_gate", "status", "status_en", "auto_release"):
    for pos in ("paragraph", "heading4", "separator", "h2-in-fence-tail"):
        probe_stray(f"A ready        {key:12} after {pos}", "ready", "false", (pos, LINE[key]))

# ── B. indented block openers end the leading list ───────────────────────────
OPENERS = ["```", "```python", "~~~", "~~~md", "````", "$$", "<!-- x -->", "<!--", '<?xml version="1.0"?>',
           "<!DOCTYPE html>", "<!ELEMENT x>", "<![CDATA[", "<div>", "<pre>", "<script>", "<style>",
           "<textarea>", "<table>", "<p>", '<custom-tag attr="1">', "</div>", '<a href="x">', "# 备注", "#### 备注"]
INDENTS = [" ", "  ", "   ", "    ", "\t", " \t"]
opener_bad = []
for op in OPENERS:
    for ind in INDENTS:
        text = pool("### T: 任务 (P1)\n- **状态**：ready\n" + ind + op + "\n- **human_gate**：false\n", "\n")
        t = R.parse_tasks(text)[0]
        if not (t.human_gate is None and t.issues == ("stray_field_line",)):
            opener_bad.append(f"{op!r}/{ind!r}: gate={t.human_gate} issues={t.issues}")
        # the opener function itself
        if not R._is_block_opener(ind + op + " trailing"):
            opener_bad.append(f"_is_block_opener false for {op!r}")
# non-openers must stay skippable
for non in ["  - 子项", "\t- 子项", "    1. 编号", "  续行文字", "  > 引用", "  ---", "  | a |", "  `code` 说明", "  < 不是标签", "  x <div>", "  "]:
    if R._is_block_opener(non):
        opener_bad.append(f"_is_block_opener true for {non!r}")
report(f"B indented block openers terminate ({len(OPENERS)} openers x {len(INDENTS)} indents)", opener_bad[:6])

# ── C. forms of a field-looking line (ready card, after a paragraph) ─────────
FORMS = ["- **depends_on**：X", "  - **depends_on**：X", "\t- **depends_on**：X", "* **depends_on**：X",
         "+ **depends_on**：X", "-**depends_on**：X", "1. **depends_on**：X", "1) **depends_on**：X",
         "- depends_on：X", "- **depends_on** X", "- **depends_on**", "- **状态**（历史）：done",
         "- **状态** ：done", "- **状态**: done", "- **状态**：done", "-  **human_gate**：true",
         "- **Human_Gate**：true", "- **AUTO_RELEASE**：true", "**depends_on**：X"]
form_bad = []
for form in FORMS:
    text = pool("### T: 任务 (P1)\n- **状态**：ready\n- **human_gate**：false\n\n一段说明。\n" + form + "\n", "\n")
    t = R.parse_tasks(text)[0]
    if t.issues != ("stray_field_line",):
        form_bad.append(f"{form!r}: issues={t.issues}")
report(f"C field-looking forms are diagnosed ({len(FORMS)} forms)", form_bad)

# the same near-miss forms INSIDE the leading list, between the status and the gate line
INRUN = ["  - **depends_on**：X", "\t- **depends_on**：X", "- depends_on：X", "- **depends_on** X", "- **depends_on**",
         "- **状态**（历史）：done", "* **depends_on**：X", "+ **depends_on**：X", "-**depends_on**：X",
         "1. **depends_on**：X", "1) **depends_on**：X"]
inrun_bad = []
for form in INRUN:
    text = pool("### T: 任务 (P1)\n- **状态**：ready\n" + form + "\n- **human_gate**：false\n", "\n")
    t = R.parse_tasks(text)[0]
    if t.issues != ("stray_field_line",):
        inrun_bad.append(f"{form!r}: issues={t.issues} gate={t.human_gate}")
    if R.is_claimable(t, set())[0]:
        inrun_bad.append(f"{form!r}: claimable")
report(f"C2 near-miss forms inside the leading list are diagnosed ({len(INRUN)} forms)", inrun_bad)

CANON = ["- **状态**：ready", "- **Human_Gate**：false", "- **状态** ：in_progress", "- **depends_on**:D",
         "- **AUTO_RELEASE**：false", "-\t**human_gate**\t：false"]
canon_bad = []
for form in CANON:
    text = pool("### T: 任务 (P1)\n" + form + "\n- **优先级**：P1\n", "\n")
    t = R.parse_tasks(text)[0]
    if t.issues or t.tail_field_lines:
        canon_bad.append(f"{form!r}: issues={t.issues}")
report(f"C3 canonical field lines in the leading list are never field-looking ({len(CANON)} forms)", canon_bad)

# ── D. tail tolerance on done cards, and its limits ──────────────────────────
HIST = ["#### 历史说明：OLD-1 — 旧卡（P1）", "- **描述**：旧卡", "- **优先级**：P1",
        "- **状态**：done -- commit old", "- **depends_on**：A", "- **auto_release**：true"]


def hist_card(prefix_lines, hist):
    return "\n".join(["### D1: 任务 (P1)"] + fields("done", "false") + prefix_lines + hist) + "\n"


for label, prefix in (("heading4", [""]), ("separator", ["", "---", ""]), ("sep+h2", ["", "---", "", "## A. 章节", ""])):
    text = pool(hist_card(prefix, HIST), "### DOWN: 下游 (P1)\n- **优先级**：P1\n- **状态**：ready\n- **human_gate**：false\n- **depends_on**：D1\n", "\n")
    problems = []
    d1 = {x.task_id: x for x in R.parse_tasks(text)}["D1"]
    if d1.issues or d1.status_kind != "done" or d1.human_gate is not False:
        problems.append(f"D1 issues={d1.issues} kind={d1.status_kind} gate={d1.human_gate}")
    if d1.tail_field_lines != ("status", "depends_on", "auto_release"):
        problems.append(f"tail={d1.tail_field_lines}")
    if d1.depends_on:
        problems.append(f"history depends_on leaked into the card: {d1.depends_on}")
    if d1.auto_release:
        problems.append("history auto_release leaked into the card")
    if "D1" not in R.collect_done_ids(R.parse_tasks(text)):
        problems.append("D1 not usable as done dependency")
    with tempfile.TemporaryDirectory(prefix="ta-probe5-") as d:
        f = Path(d) / "TASKS.md"
        f.write_text(text, encoding="utf-8")
        rc, out, err = run(["claim", "--tasks-file", str(f)])
        if not out.startswith("DOWN|"):
            problems.append(f"downstream not claimed rc={rc} out={out.strip()[:30]!r}")
        if "WARN tail_field_lines" not in err or "D1" not in err:
            problems.append("claim stderr lacks the tail_field_lines WARN naming D1")
        rc, out, err = run(["release", "--tasks-file", str(f), "--task-id", "D1"])
        if rc != 0:
            problems.append(f"release refused a history-only basis rc={rc} {err.strip()[-60:]!r}")
        rc, out, err = run(["dry-run", "--tasks-file", str(f)])
        if "`D1` [status,depends_on,auto_release]" not in out or "history; not card fields" not in out:
            problems.append("dry-run does not list D1 in the tail section")
    report(f"D done card history after {label} is tolerated and reported", problems)

# last card to EOF
text = pool(hist_card(["", "---", "", "## 说明", ""], HIST), "\n")
d1 = {x.task_id: x for x in R.parse_tasks(text)}["D1"]
report("D last card: history before EOF is tolerated", [] if (not d1.issues and d1.tail_field_lines == ("status", "depends_on", "auto_release")) else [f"issues={d1.issues} tail={d1.tail_field_lines}"])

limits = [
    ("done + tail human_gate", fields("done", "false") + ["", "#### 备注", "- **human_gate**：true"], "done", "false"),
    ("in_progress + tail status", fields("in_progress", "false") + ["", "#### 备注", "- **状态**：blocked-human"], "in_progress", "false"),
    ("blocked-auto + tail depends_on", fields("blocked-auto", "false", "true") + ["", "#### 备注", "- **depends_on**：X"], "blocked_auto", "false"),
    ("done + SECTION status line", fields("done", "false") + ["", "一段说明。", "- **状态**：done"], "done", "false"),
    ("done + SECTION human_gate", fields("done", "false") + ["", "一段说明。", "- **human_gate**：true"], "done", "false"),
    ("done + tail star-bullet human_gate", fields("done", "false") + ["", "#### 备注", "* **human_gate**：true"], "done", "false"),
]
for label, body, status, gate in limits:
    text = pool("\n".join(["### T: 任务 (P1)"] + body) + "\n", "\n")
    t = R.parse_tasks(text)[0]
    problems = []
    if t.issues != ("stray_field_line",):
        problems.append(f"issues={t.issues}")
    if t.status_kind != status or t.human_gate is not (gate == "true"):
        problems.append(f"field values changed kind={t.status_kind} gate={t.human_gate}")
    if "T" in R.collect_done_ids(R.parse_tasks(text)):
        problems.append("T counts as done")
    report(f"D limit: {label}", problems)

# ── E. positive controls ─────────────────────────────────────────────────────
POS = [
    ("plain card", "- **状态**：ready\n- **human_gate**：false\n", ("ready", False, (), ())),
    ("loose list", "- **状态**：ready\n\n- **human_gate**：false\n", ("ready", False, (), ())),
    ("N-002 shape: nested sub-bullets before status/gate",
     "- **描述**：x\n- **背景**：\n  - `a` 已新增。\n  - Simon 的优势。\n- **优先级**：P0\n- **状态**：done\n- **human_gate**：false\n- **执行约束**：\n  - 不改 prompt。\n",
     ("done", False, (), ())),
    ("SCORE-007 shape: numbered sub-items before depends_on / auto_release",
     "- **描述**：x\n- **优先级**：P2\n- **状态**：proposed\n- **设计输入**：\n  1. 甲\n  2. 乙\n- **depends_on**：SCORE-006\n- **auto_release**：false\n",
     ("proposed", None, ("SCORE-006",), ())),
    ("tab-indented sub-item between fields", "- **状态**：ready\n\t- 子项\n- **human_gate**：false\n", ("ready", False, (), ())),
    ("4-space indented sub-item between fields", "- **状态**：ready\n    - 子项\n- **human_gate**：false\n", ("ready", False, (), ())),
    ("lazy continuation text between fields", "- **描述**：第一行\n  第二行\n- **状态**：ready\n- **human_gate**：false\n", ("ready", False, (), ())),
    ("real fields then a QUOTED example (not field-looking)", "- **状态**：ready\n- **human_gate**：false\n\n> - **human_gate**：true\n", ("ready", False, (), ())),
    ("real fields then a fenced example WITHOUT field-looking lines", "- **状态**：ready\n- **human_gate**：false\n\n```\n- 描述：示例\n```\n", ("ready", False, (), ())),
]
for label, body, (kind, gate, deps, tail) in POS:
    text = pool("### T: 任务 (P1)\n- **优先级**：P1\n" + body, "\n")
    t = R.parse_tasks(text)[0]
    problems = []
    if (t.status_kind, t.human_gate, tuple(t.depends_on), t.tail_field_lines) != (kind, gate, deps, tail) or t.issues:
        problems.append(f"got kind={t.status_kind} gate={t.human_gate} deps={t.depends_on} tail={t.tail_field_lines} issues={t.issues}")
    report(f"E positive: {label}", problems)

# ── F. the stray regex must not fire on prose ───────────────────────────────
NEG = ["- **状态机**设计：说明", "- **status_code**：x", "- **状态说明**：略", "- **human_gate**字段必须显式",
       "- 把 human_gate 改成 true", "说明：把 **human_gate** 改成 true", "| - **状态** | done |",
       "status = task.status_kind", "depends_on = []", "状态：见上文", "status: done", "auto_release：见上文"]
neg_bad = []
for line in NEG:
    text = pool("### T: 任务 (P1)\n- **状态**：ready\n- **human_gate**：false\n\n一段说明。\n" + line + "\n", "\n")
    t = R.parse_tasks(text)[0]
    if t.issues or t.tail_field_lines:
        neg_bad.append(f"{line!r}: issues={t.issues} tail={t.tail_field_lines}")
    if R._STRAY_FIELD_RE.match(line.strip()):
        neg_bad.append(f"_STRAY_FIELD_RE matches {line!r}")
report(f"F prose lines are not field-looking ({len(NEG)} lines)", neg_bad)

# ── G. malformed headings and the check range ────────────────────────────────
for label, head in (("hash alone", "###\nT: x\n"), ("id then newline colon", "### T\n: x\n"), ("colon then newline title", "### T:\n标题\n")):
    text = pool(head + "- **状态**：ready\n- **human_gate**：false\n", "\n")
    problems = []
    if [x.task_id for x in R.parse_tasks(text)]:
        problems.append("parsed as a card")
    with tempfile.TemporaryDirectory(prefix="ta-probe5-") as d:
        f = Path(d) / "TASKS.md"
        f.write_text(text, encoding="utf-8")
        rc, out, err = run(["write-status", "--tasks-file", str(f), "--task-id", "T", "--status", "done -- commit abc"])
        if rc != 1 or f.read_text(encoding="utf-8") != text:
            problems.append(f"write-status rc={rc}")
    report(f"G heading {label} is not a card", problems)

# attribution: the next real card ends the check range
text = pool("### T: 任务 (P1)\n- **状态**：ready\n- **human_gate**：false\n\n#### 备注\n",
            "### U: 任务 (P1)\n- **状态**：ready\n- **human_gate**：false\n- **depends_on**：X\n", "\n")
by = {x.task_id: x for x in R.parse_tasks(text)}
report("G range ends at the next card", [] if (by["T"].issues == () and by["U"].issues == () and by["U"].depends_on == ["X"]) else [f"T={by['T'].issues} U={by['U'].issues} {by['U'].depends_on}"])

print(f"\nprobes: {TOTAL}; problems: {BAD}")
sys.exit(1 if BAD else 0)
