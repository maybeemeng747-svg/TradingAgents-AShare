"""Round-4 mutations (after fix round 2, r9/r10): every guard named by the
round-2 review plus the earlier resolver guards, re-expressed on the final code.
Shell mutants live in mutations_r4_shell.py. Run `python3 mutations_r4.py <self>`
to list patterns that do not match exactly once.
"""
import sys
from pathlib import Path

R = "scripts/task_dependency_resolver.py"
SRC = Path("/Users/maybee/TradingAgents-AShare")

MUTATIONS = [
    # ── A: header-list rule (r10 code) ──
    ("H01 header rule: no termination at column-0 non-bullets", R,
     '''        if _BULLET_RE.match(line):
            out.append((idx, line))
            continue
        break
    return out''',
     '''        if _BULLET_RE.match(line):
            out.append((idx, line))
            continue
    return out''',
     "every bypass-construct probe (fields after a fence/HTML/quote)"),
    ("H02 header rule: indented line terminates", R,
     '''        if line[0] in (" ", "\\t"):
            continue''',
     '''        if line[0] in (" ", "\\t"):
            break''',
     "nested items between fields; indented-first body"),
    ("H03 header rule: blank line terminates", R,
     '''        if not line.strip():
            continue
        if line[0] in (" ", "\\t"):''',
     '''        if not line.strip():
            break
        if line[0] in (" ", "\\t"):''',
     "loose list with blank lines between fields"),
    ("H04 header rule: title line skipped even without has_title", R,
     '''        if has_title and idx == 0 and _HEADER_TITLE_RE.match(line):''',
     '''        if idx == 0 and _HEADER_TITLE_RE.match(line):''',
     "deep header first in the body: parse and write agree"),
    ("H05 header rule: has_title never skips the card title", R,
     '''        if has_title and idx == 0 and _HEADER_TITLE_RE.match(line):''',
     '''        if False and has_title and idx == 0 and _HEADER_TITLE_RE.match(line):''',
     "every writer test (status line not found)"),
    # ── F: section / card locating anchors ──
    ("F01 _SECTION_RE loses the line-start anchor", R,
     '''    r"^###\\s+([A-Za-z0-9][\\w-]*)\\s*:\\s*(.+?)\\n(.*?)(?=\\n###|\\n---|\\Z)",
    re.DOTALL | re.MULTILINE,''',
     '''    r"###\\s+([A-Za-z0-9][\\w-]*)\\s*:\\s*(.+?)\\n(.*?)(?=\\n###|\\n---|\\Z)",
    re.DOTALL,''',
     "indented / deep / mid-sentence fake cards are not cards"),
    ("F02 write-status locator loses the anchor", R,
     '''        r"(^###\\s+" + re.escape(target_id) + r"\\s*:.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL | re.MULTILINE,''',
     '''        r"(###\\s+" + re.escape(target_id) + r"\\s*:.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL,''',
     "write-status on an indented fake card is refused"),
    ("F03 write-status locator requires the colon right after the ID", R,
     '''        r"(^###\\s+" + re.escape(target_id) + r"\\s*:.*?)(?=\\n###|\\n---|\\Z)",''',
     '''        r"(^###\\s+" + re.escape(target_id) + r":.*?)(?=\\n###|\\n---|\\Z)",''',
     "space before the colon: parsed and writable"),
    ("F04 flip locator requires the colon right after the ID", R,
     '''        r"(^###\\s+" + re.escape(task_id) + r"\\s*:.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    current = status_sm.group(1).strip()''',
     '''        r"(^###\\s+" + re.escape(task_id) + r":.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    current = status_sm.group(1).strip()''',
     "(flip on a space-before-colon card)"),
    ("F05 migrate insert locator requires the colon right after the ID", R,
     '''        r"(^###\\s+" + re.escape(task_id) + r"\\s*:.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    lines = section.split("\\n")
    lines.insert(status_li + 1, f"- **human_gate**：{value}")''',
     '''        r"(^###\\s+" + re.escape(task_id) + r":.*?)(?=\\n###|\\n---|\\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    lines = section.split("\\n")
    lines.insert(status_li + 1, f"- **human_gate**：{value}")''',
     "space before the colon: migrate --apply inserts"),
    # ── C: auto_release exact value ──
    ("C01 auto_release: value compare case-insensitive", R,
     '''            if ar_raw == "true":
                auto_release = True
            elif ar_raw != "false":''',
     '''            if ar_raw.lower() == "true":
                auto_release = True
            elif ar_raw.lower() != "false":''',
     "True / TRUE are illegal"),
    ("C02 auto_release: value prefix match", R,
     '''            if ar_raw == "true":
                auto_release = True
            elif ar_raw != "false":''',
     '''            if ar_raw.startswith("true"):
                auto_release = True
            elif not ar_raw.startswith("false"):''',
     "true（…） is illegal"),
    ("C03 auto_release: illegal value not diagnosed", R,
     '''        if auto_release_illegal:
            issues.append("auto_release_illegal")''',
     '''        if False:
            issues.append("auto_release_illegal")''',
     "illegal auto_release values fail closed"),
    ("C04 auto_release: empty value not diagnosed", R,
     '''                    if ar_match is None:
                        # 字段行存在但值为空：严格正则不匹配（组至少一个
                        # 字符），按非法值处理。
                        auto_release_illegal = True''',
     '''                    if ar_match is None:
                        # 字段行存在但值为空：严格正则不匹配（组至少一个
                        # 字符），按非法值处理。
                        pass''',
     "empty auto_release value is illegal"),
    # ── D: dry-run sections ──
    ("D01 dry-run: (none) printed even when problems exist", R,
     '''    print("## Blocking problems (claim / release would stop)")
    if not problems:
        print("- (none)")''',
     '''    print("## Blocking problems (claim / release would stop)")
    if True:
        print("- (none)")''',
     "dry-run three sections list real ids"),
    ("D02 dry-run: blocking problems section emptied", R,
     '''    for p in problems:
        print(f"- {p}")''',
     '''    for p in []:
        print(f"- {p}")''',
     "dry-run three sections list real ids"),
    ("D03 dry-run: metadata-invalid section emptied", R,
     '''    for t in invalid_cards:''',
     '''    for t in []:''',
     "dry-run three sections list real ids"),
    ("D04 dry-run: missing-gate section emptied", R,
     '''    for tid in missing_gate:''',
     '''    for tid in []:''',
     "dry-run missing-gate section"),
    # ── B: marker vocabulary, one deletion per word ──
    ("B01 markers: 人工 removed", R, '''    "人工", "human", "等孟",''', '''    "human", "等孟",''', "per-word marker tests"),
    ("B02 markers: human removed", R, '''    "人工", "human", "等孟",''', '''    "人工", "等孟",''', "per-word marker tests"),
    ("B03 markers: 等孟 removed", R, '''"human", "等孟", "孟确认",''', '''"human", "孟确认",''', "per-word marker tests"),
    ("B04 markers: 孟确认 removed", R, '''"等孟", "孟确认", "待确认",''', '''"等孟", "待确认",''', "per-word marker tests"),
    ("B05 markers: 待确认 removed", R, '''"孟确认", "待确认", "拍板",''', '''"孟确认", "拍板",''', "per-word marker tests"),
    ("B06 markers: 拍板 removed", R, '''"待确认", "拍板", "strategic",''', '''"待确认", "strategic",''', "per-word marker tests"),
    ("B07 markers: strategic removed", R, '''"拍板", "strategic",
    "门禁",''', '''"拍板",
    "门禁",''', "per-word marker tests"),
    ("B08 markers: 门禁 removed", R, '''    "门禁", "暂停", "搁置",''', '''    "暂停", "搁置",''', "per-word marker tests"),
    ("B09 markers: 暂停 removed", R, '''    "门禁", "暂停", "搁置",''', '''    "门禁", "搁置",''', "per-word marker tests"),
    ("B10 markers: 搁置 removed", R, '''    "门禁", "暂停", "搁置", "复核", "用户确认",''', '''    "门禁", "暂停", "复核", "用户确认",''', "per-word marker tests"),
    ("B11 markers: 复核 removed", R, '''"搁置", "复核", "用户确认",''', '''"搁置", "用户确认",''', "per-word marker tests"),
    ("B12 markers: 用户确认 removed", R, '''"搁置", "复核", "用户确认",''', '''"搁置", "复核",''', "per-word marker tests"),
    # ── G: migrate gate markers / naming ──
    ("G01 migrate: prose gate markers ignored", R,
     '''        elif t.status_kind in ("ready", "blocked_auto") and markers:''',
     '''        elif False:''',
     "gated ready / blocked-auto prose is unresolved"),
    ("G02 migrate: only ready protected", R,
     '''        elif t.status_kind in ("ready", "blocked_auto") and markers:''',
     '''        elif t.status_kind in ("ready",) and markers:''',
     "gated blocked-auto prose is unresolved"),
    ("G03 migrate: keep rows with notes not named", R,
     '''            if t.status_kind == "done" and t.human_gate is False and markers:''',
     '''            if False:''',
     "done keep row with a note is named"),
    ("G04 migrate: write rows with notes not named", R,
     '''            if t.status_kind == "done" and markers:
                row["gate_markers"] = markers''',
     '''            if False:
                row["gate_markers"] = markers''',
     "done card with a human note is named"),
    ("G05 migrate: naming section emptied", R,
     '''    for t, row in named:''',
     '''    for t, row in []:''',
     "done card with a human note is named"),
    # ── T: atomic write ──
    ("T01 atomic write: no fsync", R,
     '''        os.fsync(fh.fileno())
''',
     "",
     "fsync once per successful write"),
    ("T02 atomic write: no temp cleanup on failure", R,
     '''        tmp.unlink(missing_ok=True)
''',
     "",
     "no residue after a failed replace"),
    ("T03 atomic write: replace never happens", R,
     '''    try:
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise''',
     '''    try:
        pass
    except OSError:
        tmp.unlink(missing_ok=True)
        raise''',
     "every write-path test"),
    ("T04 write-status: non-atomic write", R,
     '''    _write_text_atomic(tasks_file, new_content)''',
     '''    tasks_file.write_text(new_content, encoding="utf-8")''',
     "write-status refuses when os.replace fails"),
    ("T05 release: non-atomic write", R,
     '''        _write_text_atomic(tasks_file, new_text)

    for line in skip_lines:''',
     '''        tasks_file.write_text(new_text, encoding="utf-8")

    for line in skip_lines:''',
     "release refuses when os.replace fails"),
    ("T06 migrate --apply: non-atomic write", R,
     '''        _write_text_atomic(tasks_file, new_text)
    # Nothing to write''',
     '''        tasks_file.write_text(new_text, encoding="utf-8")
    # Nothing to write''',
     "migrate apply refuses when os.replace fails"),
    # ── W: write-status ──
    ("W01 write-status: old value appended to the new status", R,
     '''    lines[status_li] = line[: status_sm.start(1)] + status_text
    new_section = "\\n".join(lines)''',
     '''    lines[status_li] = line[: status_sm.start(1)] + status_text + status_sm.group(1)
    new_section = "\\n".join(lines)''',
     "whole-line assertions; e2e scenarios 1/2"),
    ("W02 write-status: drift check disabled", R,
     '''    current = tasks_file.read_text(encoding="utf-8")
    if current != text:''',
     '''    current = tasks_file.read_text(encoding="utf-8")
    if False:''',
     "write-status refuses drift"),
    ("W03 write-status: done accepted without explicit false", R,
     '''        if gate_match is None or gate_match.group(1).strip() != "false":''',
     '''        if False:''',
     "write-status refuses done without false"),
    ("W04 write-status: duplicate gate lines tolerated (other)", R,
     '''    else:
        if len(gate_hits) > 1:''',
     '''    else:
        if len(gate_hits) > 2:''',
     "write-status refuses duplicate gate lines"),
    ("W05 write-status: duplicate gate lines tolerated (blocked-human)", R,
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 1:''',
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 2:''',
     "write-status refuses duplicate gate lines"),
    ("W06 write-status: existing line set to false instead of true", R,
     '''            lines[li] = rm.group(1) + "true"''',
     '''            lines[li] = rm.group(1) + "false"''',
     "blocked-human forces true"),
    ("W07 write-status: field appended at card end", R,
     '''            lines.insert(status_li + 1, "- **human_gate**：true")''',
     '''            lines.append("- **human_gate**：true")''',
     "insert directly under the status line"),
    ("W08 write-status: blocked-human does not force true", R,
     '''    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 1:''',
     '''    if False:
        if len(gate_hits) > 1:''',
     "blocked-human sets true"),
    # ── X: resolver guards named in round 1 ──
    ("X01 gate value: false compare case-insensitive", R,
     '''            elif gate_raw == "false":''',
     '''            elif gate_raw.lower() == "false":''',
     "FALSE / False are illegal"),
    ("X02 closure: root exempt from DUPLICATE_ID", R,
     '''        if tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     '''        if tid != root_id and tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     "two same-ID ready cards block claim"),
    ("X03 closure: leaves exempt from DUPLICATE_ID", R,
     '''        if tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     '''        if not leaf and tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")''',
     "same-ID twin hidden behind human-held copy"),
    ("X04 _is_human_gated: blocked-human always a leaf", R,
     '''        return task.human_gate is not False''',
     '''        return True''',
     "blocked-human+false conflict is not a leaf"),
    ("X05 loose counter status loses IGNORECASE", R,
     '''    r"^-\\s+\\*\\*(?:status|状态)\\*\\*\\s*[：:,]", re.IGNORECASE''',
     '''    r"^-\\s+\\*\\*(?:status|状态)\\*\\*\\s*[：:,]", 0''',
     "mixed-case status duplicate diagnosed"),
    ("X06 loose counter human_gate loses IGNORECASE", R,
     '''    r"^-\\s+\\*\\*human_gate\\*\\*\\s*[：:,]", re.IGNORECASE''',
     '''    r"^-\\s+\\*\\*human_gate\\*\\*\\s*[：:,]", 0''',
     "human_gate + Human_Gate twin blocks claim"),
]


def _live(m):
    return (SRC / m[1]).read_text(encoding="utf-8").count(m[2]) == 1


if __name__ == "__main__":
    bad = [m[0] for m in MUTATIONS if not _live(m)]
    for name in bad:
        print("BAD " + name)
    print(f"mutations: {len(MUTATIONS)}; stale patterns: {len(bad)}")
    sys.exit(1 if bad else 0)
