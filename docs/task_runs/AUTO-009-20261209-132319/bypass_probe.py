#!/usr/bin/env python3
"""Behaviour probes for the AUTO-009 field-line rule (review round 2, P1).

Every case is a card whose only "human_gate" / "status" looking lines live
outside the card's leading list. None of them may count as a field: the card
must stay unclaimable, and a done example must not satisfy a dependency.

Usage: python3 bypass_probe.py <repo>     (read-only; works on temp files only)
"""
import contextlib
import importlib.util
import io
import sys
import tempfile
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else "/Users/maybee/TradingAgents-AShare")
spec = importlib.util.spec_from_file_location("R_probe", repo / "scripts" / "task_dependency_resolver.py")
R = importlib.util.module_from_spec(spec)
sys.modules["R_probe"] = R
spec.loader.exec_module(R)

EX_G = "- **human_gate**：false"
EX_S = "- **状态**：done -- commit abc"

# (name, body after the real `- **状态**：ready` line, expect_field_lines)
CASES = [
    ("01 four-backtick outer / three-backtick inner", "````\n```\n" + EX_G + "\n```\n````\n"),
    ("02 backtick fence 'closed' by a tilde line", "```\n~~~\n" + EX_G + "\n"),
    ("03 backtick fence 'closed' by a line with info", "```\n``` python\n" + EX_G + "\n"),
    ("04 tilde outer / backtick inner", "~~~\n```\n" + EX_G + "\n```\n~~~\n"),
    ("05 longer tilde wraps shorter", "~~~~\n~~~\n" + EX_G + "\n~~~\n~~~~\n"),
    ("06 html comment", "<!--\n" + EX_G + "\n-->\n"),
    ("07 div block", "<div>\n" + EX_G + "\n</div>\n"),
    ("08 details block", "<details>\n<summary>x</summary>\n" + EX_G + "\n</details>\n"),
    ("09 pre block", "<pre>\n" + EX_G + "\n</pre>\n"),
    ("10 script block", "<script>\n" + EX_G + "\n</script>\n"),
    ("11 blockquote (bare '>')", ">\n" + EX_G + "\n>\n"),
    ("12 table row then bullet", "| a | b |\n|---|---|\n" + EX_G + "\n"),
    ("13 paragraph line then bullet", "说明文字。\n" + EX_G + "\n"),
    ("14 setext underline", "标题\n===\n" + EX_G + "\n"),
    ("15 deeper heading then bullet", "#### 备注\n" + EX_G + "\n"),
    ("16 thematic break then bullet", "---\n" + EX_G + "\n"),
    ("17 blank line, fence, example", "\n```\n" + EX_G + "\n```\n"),
    ("18 star bullet example", "* **human_gate**：false\n"),
    ("19 indented nested example only", "  " + EX_G + "\n    - **状态**：done\n"),
    ("20 example BEFORE the real fields", "```\n" + EX_G + "\n```\n- **human_gate**：false\n"),
    ("21 cdata block", "<![CDATA[\n" + EX_G + "\n]]>\n"),
    ("22 processing instruction", "<?xml\n" + EX_G + "\n?>\n"),
    ("23 indented code block then column-0 example", "\n    code\n\n" + EX_G + "\n"),
    ("24 one-line html comment between bullets (fail-closed)", "- 备注：结束\n<!-- 中间 -->\n" + EX_G + "\n"),
]
# 23 is a genuine sibling list item under CommonMark (an indented code block
# does not end the list): it MUST count as a field. 20 is the deliberate
# fail-closed direction: fields after a column-0 fence are not fields.
EXPECT_FIELD = {"23"}


def card(tid, body, status="ready"):
    head = f"### {tid}: 任务 (P1)\n- **优先级**：P1\n"
    if status is not None:
        head += f"- **状态**：{status}\n"
    return head + body


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = R.main(argv)
    return rc, out.getvalue(), err.getvalue()


def check(name, body, expect_field):
    text = "# 池\n\n" + card("T", body) + "\n"
    problems = []
    with tempfile.TemporaryDirectory(prefix="ta-probe-") as d:
        f = Path(d) / "TASKS.md"
        f.write_text(text, encoding="utf-8")
        t = R.parse_tasks(text)[0]
        if expect_field:
            if not (t.human_gate is False and not t.issues):
                problems.append(f"expected the sibling bullet to be a field, got gate={t.human_gate} issues={t.issues}")
            return problems
        if t.human_gate is not None:
            problems.append(f"gate recognised as {t.human_gate}")
        if t.issues:
            problems.append(f"issues {t.issues}")
        rc, out, err = run(["claim", "--tasks-file", str(f)])
        if not (rc == 0 and out.strip() == "NONE|||"):
            problems.append(f"claim rc={rc} out={out.strip()[:40]!r}")
        rc, out, err = run(["write-status", "--tasks-file", str(f), "--task-id", "T", "--status", "done -- commit abc"])
        if not (rc == 1 and f.read_text(encoding="utf-8") == text):
            problems.append(f"write-status rc={rc} file_changed={f.read_text(encoding='utf-8') != text}")
        # the same example written as done, used as a dependency
        # the same example lines, with the done example as the card's ONLY
        # status-looking line: the card must not satisfy a dependency.
        dep_body = "\n".join(
            (EX_S if ln == EX_G else ln) for ln in body.split("\n"))
        text2 = "# 池\n\n" + card("DEP", dep_body, status=None) + "\n\n" + (
            "### DOWN: 下游 (P1)\n- **优先级**：P1\n- **状态**：ready\n- **human_gate**：false\n- **depends_on**：DEP\n")
        f.write_text(text2, encoding="utf-8")
        rc, out, err = run(["claim", "--tasks-file", str(f)])
        if "DOWN|" in out:
            problems.append("downstream CLAIMED via an example done line")
        elif rc != 0:
            problems.append(f"downstream not claimed but claim blocked (rc={rc}): {err.strip()[:70]!r}")
        elif out.strip() != "NONE|||":
            problems.append(f"unexpected claim output {out.strip()[:40]!r}")
    return problems


bad = 0
for name, body, in CASES:
    problems = check(name, body, name[:2] in EXPECT_FIELD)
    tag = "OK  " if not problems else "BAD "
    bad += 1 if problems else 0
    print(f"{tag}{name}" + ("" if not problems else "  <- " + "; ".join(problems)))

# positive controls: real fields must still work
pos = [
    ("P1 plain card", "- **human_gate**：false\n"),
    ("P2 loose list (blank lines between fields)", "\n- **human_gate**：false\n"),
    ("P3 nested items between fields", "  - 备注：不是字段\n- **human_gate**：false\n"),
    ("P4 real fields then column-0 fenced example", "- **human_gate**：false\n```\n- **human_gate**：true\n- **状态**：done\n```\n"),
]
for name, body in pos:
    text = "# 池\n\n" + card("T", body) + "\n"
    t = R.parse_tasks(text)[0]
    ok = t.human_gate is False and t.status_kind == "ready" and not t.issues
    bad += 0 if ok else 1
    print(("OK  " if ok else "BAD ") + name + f"  gate={t.human_gate} kind={t.status_kind} issues={t.issues}")

print(f"\nprobes: {len(CASES) + len(pos)}; problems: {bad}")
sys.exit(1 if bad else 0)
