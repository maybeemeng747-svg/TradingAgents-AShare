#!/usr/bin/env python3
# [AUTO-007] dependency_aware_claim
# [AUTO-009] explicit_human_gate — machine permission only comes from explicit
# fields (ADR-008): a bounded explicit status prefix plus exactly one
# ``human_gate`` line with the exact lowercase literal ``true``/``false``.
# Field lines are only the card's leading top-level list (an indented block
# opener ends it too); field-looking lines outside it are never silently
# ignored — diagnosed as ``stray_field_line``, or recorded as
# ``tail_field_lines`` when they are history in a done card's trailing text.
# Status prose and titles never create or remove machine permission.
"""
Dependency-aware task claim + blocked-task auto-release for the auto dev loop.

Contract (ADR-008, AUTO-009 fix round 4):

  * Status kinds come ONLY from a bounded explicit prefix at the start of the
    status line (case-insensitive): ``done`` / ``in_progress`` / ``proposed``
    / ``ready`` / ``blocked-auto`` / ``blocked-human``. Anything else —
    including a bare ``blocked …``, completion words, hand-over prose or a
    missing status line — classifies as ``unknown`` and never grants
    permission. Text after the prefix never changes the kind.
  * Field lines are only the card's LEADING top-level list (rule in
    _card_header_lines): blank lines and ordinary indented lines are
    skipped, col-0 ``- `` bullets are field lines, any other col-0 content
    ends the list, and an INDENTED line that opens a block (code fence,
    ``$$``, HTML, heading) ends the list too. Field-looking lines outside
    that list are never silently ignored: inside the card section they are
    the ``stray_field_line`` issue, and in a done card's trailing text only
    ``status`` / ``depends_on`` / ``auto_release`` are recorded as
    ``tail_field_lines`` (history). Approximate spellings inside the
    leading list count as field-looking lines too.
  * ``human_gate`` must be exactly one field line with the exact lowercase
    literal ``true`` or ``false``. Missing / duplicate / illegal values are
    diagnosed via ``issues`` and fail closed (never defaulted to false).
    Duplicate status / depends_on / auto_release fields are diagnosed too.
    Conflicts (``done``+true, ``ready``+true, ``blocked-human``+false) are
    diagnosed as ``human_gate_conflict``.
  * ``human_gate=true`` means an unresolved human gate: not claimable, not
    auto-releasable, not usable as a done dependency. ``false`` only means
    "no pending gate" — it is NOT a review PASS.
  * A card with non-empty ``issues`` cannot be claimed, cannot be released,
    and cannot count as a done dependency. Cards without ``human_gate`` are
    read-only display only.

Machine-readable fields per card (leading top-level list; rule in _card_header_lines):

  - **status**: <bounded prefix> …      # 状态 line
  - **depends_on**: TASK-A, TASK-B     # comma-separated task IDs
  - **auto_release**: true|false       # may a blocked task auto-flip?
  - **human_gate**: true|false         # exact lowercase boolean (ADR-008)

Usage::

    python3 scripts/task_dependency_resolver.py claim   --tasks-file docs/TASKS.md
    python3 scripts/task_dependency_resolver.py release --tasks-file docs/TASKS.md --task-id AUTO-XYZ
    python3 scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md
    python3 scripts/task_dependency_resolver.py migrate --tasks-file docs/TASKS.md [--apply]
    python3 scripts/task_dependency_resolver.py write-status --tasks-file docs/TASKS.md --task-id T --status "done -- commit abc"

Commands:

  * ``claim``    - Print the next claimable task as ``ID|title|priority|tests``
                   (or ``NONE|||``) on stdout. Exits non-zero when a gating
                   task or its dependency closure has missing deps / cycles /
                   duplicate IDs / metadata problems, so the shell loop stops
                   and archives the reason.
  * ``release``  - Flip downstream ``blocked-auto`` tasks that opted in via
                   ``auto_release=true`` and whose ``depends_on`` are now
                   satisfied to ``ready``. The release basis must be an
                   explicit ``done`` task with ``human_gate: false``, clean
                   metadata and a consistent dependency closure; the implicit
                   in_progress/ready "just finished" exemption is removed.
                   Anything refused → TASKS.md is left byte-for-byte
                   unchanged, and a pre-write drift check refuses stale
                   writes. A done basis whose OWN declared depends_on are not
                   finished is NOT refused (structural consistency only).
  * ``dry-run``  - Print a detailed report WITHOUT modifying TASKS.md.
  * ``migrate``  - Read-only (default) migration audit; ``--apply`` inserts a
                   ``human_gate`` line directly under the status line of
                   cards where a mechanical rule (explicit prefix kind)
                   determines the value. Existing legal fields are kept;
                   ambiguous cards are listed as unresolved and never
                   written; a card whose gate is already ``true`` is never
                   cleared. Non-done cards whose status prose declares a
                   human gate are never written (unresolved), and done cards
                   carrying such history are named in the report while the
                   field is still written false (ADR-008 contract 4).
  * ``write-status`` - The ONE implementation of the status write + human_gate
                   sync protocol (the shell loop's ``update_task_status`` is a
                   thin wrapper around this). blocked-human writes carry or
                   force an explicit ``true``; every other write (in_progress
                   claim / done commit) requires exactly one explicit
                   ``false`` field line. Any refusal exits 1 and leaves the
                   file untouched. Successful writes are atomic.

Constraints (per docs/TASKS.md AUTO-007 / ADR-008):

  * Never treat a missing dependency as PASS.
  * Never auto-release NEEDS_HUMAN / strategic-pause / auto_release=false /
    human_gate=true tasks.
  * Unrelated human-blocked external dependencies stay warnings, never
    silently satisfy a dependency.
  * Preserve dirty-tree / test / review / fail-stop gates in the caller.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


# ── Exclusion rules (mirror legacy parse_ready_tasks in auto_dev_loop.sh) ────
EXCLUDE_KEYWORDS: tuple[str, ...] = ("preflight", "checklist", "inspection", "baseline")
EXCLUDE_ID_PREFIXES: tuple[str, ...] = ("R-",)
EXCLUDE_IDS: frozenset[str] = frozenset({"T-000"})

PRIORITY_ORDER: dict[str, int] = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


@dataclass
class Task:
    task_id: str
    title: str
    body: str
    body_offset: int
    status: str = ""           # raw status text (lower-cased for kind checks)
    priority: str = "P2"
    depends_on: list[str] = field(default_factory=list)
    auto_release: bool = False
    test_cmds: list[str] = field(default_factory=list)
    status_kind: str = "unknown"   # ready / blocked_auto / blocked_human / in_progress / proposed / done / unknown
    section_header: str = ""
    # [AUTO-009] explicit_human_gate — exact lowercase true/false only; None
    # means the field is missing (or duplicated → issues), never "false".
    human_gate: bool | None = None
    # Metadata diagnostics; non-empty → not claimable, not releasable, and
    # not usable as a done dependency.
    issues: tuple[str, ...] = ()
    # [AUTO-009] explicit_human_gate — r12 A2：done 卡附属文字里的历史字段
    # 行（如「#### 历史说明：<被合并的卡>」小节里保留的字段行），不是这张
    # 卡的字段；只提示（claim WARN / dry-run 小节），不让卡失效。
    # human_gate 不进这里——它是唯一能收回权限的字段，附属文字里出现仍按
    # stray_field_line 记诊断。
    tail_field_lines: tuple[str, ...] = ()

    @property
    def priority_rank(self) -> int:
        return PRIORITY_ORDER.get(self.priority, 9)


# ── Parsing ──────────────────────────────────────────────────────────────────

# [AUTO-009] explicit_human_gate — r9 F：行首锚定（多行模式）——卡体里
# 缩进的整卡示例、句中出现的 "### X:" 都不算卡。r12 C：标题必须与 ID 同
# 一行（标题组用 [^\n]+?——本正则带 DOTALL，. 是能跨行的）；### 与 ID
# 之间、冒号前只认空格与制表符，空白不得跨行（`###` 单独一行再写
# `T: x`、`### T` 换行再写 `: x`、`### T:` 后换行写标题都不是卡）。
_SECTION_RE = re.compile(
    r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)",
    re.DOTALL | re.MULTILINE,
)
# [AUTO-009] explicit_human_gate — field lines are the card's LEADING
# top-level list only (r9 review fix, replaces the naive fence state
# machine): line-anchored, one per line; everything outside that leading
# list (fenced blocks, HTML, quotes, paragraphs) is prose and can never
# masquerade as an explicit field. All four field regexes are line-anchored
# and matched per leading-list line.
_STATUS_RE = re.compile(
    r"^-\s+\*\*(?:status|状态)\*\*\s*[：:,]+\s*(.+?)\s*$",
    re.IGNORECASE,
)
# [AUTO-009] explicit_human_gate — exact field contract (ADR-008): one line,
# exact lowercase literal. Case-insensitive field NAME, but the VALUE must be
# the precise lowercase token.
_HUMAN_GATE_RE = re.compile(
    r"^-\s+\*\*human_gate\*\*\s*[：:,]+\s*(.*?)\s*$",
    re.IGNORECASE,
)
_PRIO_RE = re.compile(r"\*\*优先级\*\*\s*[：:,]+\s*P(\d)", re.IGNORECASE)
# Accept both ASCII `(P0)` and full-width `（P0）` parens — Chinese task
# titles consistently use the full-width form.
_PRIO_INLINE_RE = re.compile(r"[（(]\s*P(\d)\s*[）)]")
_DEPENDS_ON_RE = re.compile(
    r"^-\s+\*\*depends_on\*\*\s*[：:,]+\s*(.*?)\s*$",
    re.IGNORECASE,
)
# [AUTO-009] explicit_human_gate — r9 C：字段名仍不分大小写，但值必须
# 是精确的小写 true / false（与 human_gate 同一口径）；其它值（True、
# TRUE、1、yes、ture、空值、true（…））记诊断 auto_release_illegal 并按
# false 处理，卡片按元数据非法 fail-closed。
_AUTO_RELEASE_RE = re.compile(
    r"^-\s+\*\*auto_release\*\*\s*[：:,]+\s*(.+?)\s*$",
    re.IGNORECASE,
)
_TEST_CMD_RE = re.compile(r"`(pytest\s+[^`]+)`")
_ID_RE = re.compile(r"[A-Za-z0-9][\w-]*")

# [AUTO-009] explicit_human_gate — loose "field name + colon" counters used
# only to detect duplicated field lines (a duplicated field makes the card
# metadata-invalid; the value is still taken from the strict regex above).
# Line-anchored like the strict ones, applied per leading-list line only
# (rule: _card_header_lines — anything after the leading list is prose).
_STATUS_FIELD_RE = re.compile(
    r"^-\s+\*\*(?:status|状态)\*\*\s*[：:,]", re.IGNORECASE
)
_DEPENDS_ON_FIELD_RE = re.compile(
    r"^-\s+\*\*depends_on\*\*\s*[：:,]", re.IGNORECASE
)
_AUTO_RELEASE_FIELD_RE = re.compile(
    r"^-\s+\*\*auto_release\*\*\s*[：:,]", re.IGNORECASE
)
_HUMAN_GATE_FIELD_RE = re.compile(
    r"^-\s+\*\*human_gate\*\*\s*[：:,]", re.IGNORECASE
)

_HEADER_TITLE_RE = re.compile(r"^#{1,6}\s")
_BULLET_RE = re.compile(r"^-\s+")
# [AUTO-009] explicit_human_gate — in-place value replacement for an
# existing human_gate field line (used by write-status). Bounded to one
# line; recognises the same `-\s+` bullet forms as detection so mixed
# whitespace forms (`-  ` / `-\t`) are rewritten in place, never duplicated.
_GATE_LINE_REPLACE_RE = re.compile(
    r"^(-\s+\*\*human_gate\*\*\s*[：:,]+)[^\n]*",
    re.IGNORECASE,
)

# [AUTO-009] explicit_human_gate — r12 A2：开头列表之外的「字段样子」的
# 行。列表标记（-、*、+、数字加点或括号）加可选粗体星号、五个字段名之
# 一，后面是行尾、空白、冒号、逗号或括号；缩进与否都算，没加粗也算。
# 不以列表标记字符（-、*、+ 或数字编号）开头的行不算（如 ``状态：见上
# 文``、``status = …``）；``**状态**：done`` 以 ``*`` 开头——第一个星号
# 被当成列表标记，算（有意宁可多报）。
_STRAY_FIELD_RE = re.compile(
    r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"
    r"(?P<name>status|状态|depends_on|auto_release|human_gate)"
    r"\*{0,2}(?:$|[\s：:,（(])",
    re.IGNORECASE,
)


# [AUTO-009] explicit_human_gate — r12 A1：块的开头行。缩进的扫描分支里，
# 行首空白之后的内容若是块的开头（代码围栏、公式块、HTML 块/注释/声明/
# 处理指令/任意标签、标题），开头列表就此终止——其后顶格的「字段样子」
# 行不再被当成字段（A2 记 stray_field_line 诊断）；普通缩进行（嵌套的
# 列表子项、续行文字）照旧跳过。
def _is_block_opener(line: str) -> bool:
    s = line.strip()
    if s.startswith(("```", "~~~", "$$")):
        return True
    if s[:1] == "<":
        return len(s) > 1 and (s[1] in "!?/" or s[1].isalpha())
    return s[:1] == "#"


def _card_header_lines(
    text: str, has_title: bool = False
) -> list[tuple[int, str]]:
    """[AUTO-009] explicit_human_gate — (行下标, 行文本)：只含**卡片开头那
    一段顶层列表**里的字段行（r9 结构性规则 + r12 A1 块开头终止）。

    规则（三条）：扫描从卡片正文第一行非空内容算起；只有调用方显式传
    ``has_title=True``（传入的是带标题行的整段文本）时，第 0 行是标题行
    （``^#{1,6}\\s``）才被跳过——正文第一行哪怕是更深的标题（如
    ``#### 备注``）也属于终止内容。之后逐行向下：

      1. 空行与普通缩进行（嵌套的列表子项、续行文字）跳过；
      2. 缩进行若是**块的开头行**（``_is_block_opener``：代码围栏、
         ``$$``、HTML 块/注释/声明/处理指令/任意标签、标题）→ 终止——
         它后面顶格的「字段样子」行不再被当成字段，而是按 r12 A2 记
         ``stray_field_line`` 诊断；
      3. 第 0 列以 ``- `` 加空白开头的行是字段行；第 0 列的任何**其它**
         内容（围栏标记、HTML、引用、表格、段落、更深的标题等）终止，
         这一行及其后整张卡里没有字段行。

    ``parse_tasks`` 传正文（无标题），``_status_line_of_section`` 与
    ``cmd_write_status`` 传整段文本（has_title=True），三条路径共用同一
    份规则，行为一致。

    为什么不做围栏识别（第 2 轮复审的六种绕过）：朴素围栏切换追不完——
    四反引号外层包三反引号块、反引号围栏被一行波浪线“关闭”、闭合行带信
    息串、波浪线外层包反引号、更长波浪线包更短、HTML 块还有七类；在这条
    结构性规则下，开头列表之外的示例行天然不可能成为字段（r12 起还会被
    诊断），不需要判断它在不在围栏里。
    """
    lines = text.split("\n")
    out: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        if has_title and idx == 0 and _HEADER_TITLE_RE.match(line):
            continue
        if not line.strip():
            continue
        if line[0] in (" ", "\t"):
            # [AUTO-009] explicit_human_gate — r12 A1：缩进的块开头行终止
            # 开头列表；其余缩进行（嵌套子项、续行）照旧跳过。
            if _is_block_opener(line):
                break
            continue
        if _BULLET_RE.match(line):
            out.append((idx, line))
            continue
        break
    return out


# [AUTO-009] explicit_human_gate — bounded explicit status prefixes only
# (ADR-008). No vocabulary of prose words: the prefix decides, everything
# after it is ignored.
_STATUS_PREFIXES: tuple[tuple[str, str], ...] = (
    ("done", "done"),
    ("in_progress", "in_progress"),
    ("proposed", "proposed"),
    ("ready", "ready"),
    ("blocked-auto", "blocked_auto"),
    ("blocked-human", "blocked_human"),
)
_STATUS_PREFIX_KIND: dict[str, str] = dict(_STATUS_PREFIXES)


def _status_prefix(status_raw: str) -> str | None:
    """Return the bounded explicit status prefix, or None.

    [AUTO-009] explicit_human_gate — the boundary is checked against the
    WHOLE string (matching the spec and the legacy parser): the prefix must
    sit at the very start (after strip) and be immediately followed by a
    word boundary, whitespace, ``-``, ``—``, ``:`` or ``：``.

    Consequences: ``doneish`` / ``done_x`` / ``done已…`` (a word character
    glued to the prefix, incl. CJK) are NOT a ``done`` prefix → unknown;
    ``done（2026-09-09 …）`` / ``done, see x`` / ``blocked-auto（等待 X）``
    ARE the respective prefixes (a non-word character right after the
    prefix is a boundary).
    """
    s = status_raw.strip().lower()
    if not s:
        return None
    for prefix in _STATUS_PREFIX_KIND:
        if re.match(re.escape(prefix) + r"(?:\b|\s|[-—:：])", s):
            return prefix
    return None


def _classify_status(status_raw: str) -> str:
    """Categorise a raw status string into a kind for downstream logic.

    [AUTO-009] explicit_human_gate — bounded explicit prefix ONLY (ADR-008).
    The three previous vocabulary rounds were each bypassed by reworded
    prose, so machine permission no longer reads prose at all:

    - ``done``          - dependency-satisfying terminal state (explicit
                          ``done`` prefix only; free-text completion words
                          never produce done)
    - ``in_progress``   - someone is already working on it; skip
    - ``proposed``      - draft; never auto-claim
    - ``ready``         - queued for the picker
    - ``blocked_auto``  - explicit ``blocked-auto`` prefix; may auto-release
    - ``blocked_human`` - explicit ``blocked-human`` prefix; never
                          auto-release
    - ``unknown``       - everything else (bare ``blocked …``, ``等待 X
                          闭环``, ``doneish``, empty, missing line); never
                          claimable, never a release basis

    Text after the prefix never changes the result; only the explicit
    ``human_gate`` field changes authorization.
    """
    prefix = _status_prefix(status_raw)
    if prefix is None:
        return "unknown"
    return _STATUS_PREFIX_KIND[prefix]


def _is_dev_task(task_id: str, title: str) -> bool:
    """Reproduce the legacy picker's exclusion rules so claim output stays
    backward compatible."""
    if task_id in EXCLUDE_IDS:
        return False
    if any(task_id.startswith(p) for p in EXCLUDE_ID_PREFIXES):
        return False
    title_lower = title.lower()
    if any(kw in title_lower for kw in EXCLUDE_KEYWORDS):
        return False
    if "done" in title_lower or "✓" in title:
        return False
    return True


def parse_tasks(text: str) -> list[Task]:
    """Parse all task sections from TASKS.md content.

    Each section looks like::

        ### TASK-ID: Title text (Pn)
        - **描述**: ...
        - **优先级**: P1
        - **状态**: ready
        - **human_gate**: false
        - **depends_on**: TASK-A, TASK-B
        - **auto_release**: true

    [AUTO-009] explicit_human_gate — fields are recognised only in the
    card's leading top-level list (rule: ``_card_header_lines``; an
    indented block opener ends the list too). Field-LOOKING lines outside
    that list are never fields and never silently ignored (r12 A2):

      * inside the card section (the parsed body): the ``stray_field_line``
        issue — the card fails closed (an approximate spelling INSIDE the
        leading list — not matching one of the four canonical field regexes
        — counts too, e.g. an unbolded ``- depends_on：X``);
      * in a done card's trailing text (e.g. a「#### 历史说明」section
        keeping a merged card's fields): only recorded as
        ``tail_field_lines`` (history, not card fields) so the real pool's
        done cards stay usable as dependencies — except ``human_gate``, the
        only field that can revoke permission, which is always diagnosed;
      * in a non-done card's trailing text: ``stray_field_line``.

    Missing/illegal/duplicate fields do NOT default to permissive values:
    they are recorded in ``Task.issues`` and fail closed downstream. A
    status line with an empty value matches no strict field regex
    (fail-closed: the card's kind is unknown).
    """
    tasks: list[Task] = []
    # [AUTO-009] explicit_human_gate — r12 A2：先把所有卡找齐再逐卡处理。
    # 字段样子行的检查范围：从卡片正文第一行起，到下一张卡的标题行
    # （matches[idx + 1] 的起点）或文件末尾止——中间的 ---、####、## 都不
    # 是终点，与解析器自己的分段完全一致。
    matches = list(_SECTION_RE.finditer(text))
    for idx, m in enumerate(matches):
        task_id = m.group(1)
        title = m.group(2).strip()
        body = m.group(3)

        # [AUTO-009] explicit_human_gate — one pass over the card's
        # leading-list field lines: loose counters for duplicate diagnostics,
        # first strict match per field for the value.
        top_lines = _card_header_lines(body)
        status_match = None
        status_count = 0
        dep_match = None
        depends_count = 0
        ar_match = None
        auto_release_count = 0
        # [AUTO-009] explicit_human_gate — r9 C：字段行存在但值不是精确的
        # 小写 true / false（含空值行）时置位。
        auto_release_illegal = False
        gate_values: list[str] = []
        human_gate_count = 0
        for _li, line in top_lines:
            if _STATUS_FIELD_RE.match(line):
                status_count += 1
                if status_match is None:
                    status_match = _STATUS_RE.match(line)
            if _DEPENDS_ON_FIELD_RE.match(line):
                depends_count += 1
                if dep_match is None:
                    dep_match = _DEPENDS_ON_RE.match(line)
            if _AUTO_RELEASE_FIELD_RE.match(line):
                auto_release_count += 1
                if ar_match is None:
                    ar_match = _AUTO_RELEASE_RE.match(line)
                    if ar_match is None:
                        # 字段行存在但值为空：严格正则不匹配（组至少一个
                        # 字符），按非法值处理。
                        auto_release_illegal = True
            if _HUMAN_GATE_FIELD_RE.match(line):
                human_gate_count += 1
                gm = _HUMAN_GATE_RE.match(line)
                if gm is not None:
                    gate_values.append(gm.group(1))

        # [AUTO-009] explicit_human_gate — r12 A2：字段样子的行不允许被
        # 静默忽略。检查范围分两段：卡片段落 = 卡体 m.group(3)（行下标
        # < body_line_count），之后到下一张卡标题行之前是附属文字（tail）。
        # 开头列表里的行只在与「规范字段行」（四个宽松计数正则之一）吻合
        # 时才跳过——列表之内的近似写法（漏了粗体、没有分隔符、字段名后
        # 带括号等）同样是字段样子的行，位置算 section。
        region_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        region_text = text[m.start(3):region_end]
        body_line_count = len(body.split("\n"))
        run_lines = {li for li, _ in top_lines}
        field_res = (
            _STATUS_FIELD_RE,
            _DEPENDS_ON_FIELD_RE,
            _AUTO_RELEASE_FIELD_RE,
            _HUMAN_GATE_FIELD_RE,
        )
        outside: list[tuple[str, str]] = []  # (字段名, "section" 或 "tail")
        for i, line in enumerate(region_text.split("\n")):
            if i in run_lines and any(rx.match(line) for rx in field_res):
                continue  # 开头列表里的规范字段行：走正常的字段逻辑
            sm = _STRAY_FIELD_RE.match(line.strip())
            if sm is None:
                continue
            raw = sm.group("name").lower()
            name = "status" if raw == "状态" else raw
            zone = "section" if (i in run_lines or i < body_line_count) else "tail"
            outside.append((name, zone))

        status_raw = ""
        if status_match is not None:
            status_raw = status_match.group(1).strip()

        prio = "P2"
        prio_match = _PRIO_RE.search(body)
        if prio_match:
            prio = f"P{prio_match.group(1)}"
        else:
            inline = _PRIO_INLINE_RE.search(title)
            if inline:
                prio = f"P{inline.group(1)}"
            else:
                body_match = re.search(r"\bP(\d)\b", body[:300])
                if body_match:
                    prio = f"P{body_match.group(1)}"

        depends_on: list[str] = []
        if dep_match is not None:
            for chunk in dep_match.group(1).split(","):
                chunk = chunk.strip()
                if not chunk:
                    continue
                # tolerate trailing "✓" or status markers in the value
                ident = _ID_RE.match(chunk)
                if ident:
                    depends_on.append(ident.group(0))

        auto_release = False
        if ar_match is not None:
            ar_raw = ar_match.group(1).strip()
            if ar_raw == "true":
                auto_release = True
            elif ar_raw != "false":
                # [AUTO-009] explicit_human_gate — r9 C：True / TRUE / 1 /
                # yes / ture / true（…）一律非法，与 human_gate 同口径。
                auto_release_illegal = True

        test_cmds = _TEST_CMD_RE.findall(body)

        # [AUTO-009] explicit_human_gate — metadata diagnostics. A duplicated
        # field line makes the card metadata-invalid (never silently trust
        # the first occurrence); the strict regex above still yields the
        # first value for display purposes.
        issues: list[str] = []
        if status_count > 1:
            issues.append("status_duplicate")
        if depends_count > 1:
            issues.append("depends_on_duplicate")
        if auto_release_count > 1:
            issues.append("auto_release_duplicate")
        if auto_release_illegal:
            issues.append("auto_release_illegal")

        human_gate: bool | None = None
        if human_gate_count > 1:
            issues.append("human_gate_duplicate")
        elif human_gate_count == 1:
            gate_raw = gate_values[0].strip() if gate_values else ""
            if gate_raw == "true":
                human_gate = True
            elif gate_raw == "false":
                human_gate = False
            else:
                # True / TRUE / FALSE / yes / 1 / empty / true（…） / quoted …
                # are all illegal: fail closed, never default to false.
                issues.append("human_gate_illegal")
        # human_gate_count == 0 → human_gate stays None; not an issue here,
        # downstream treats a missing field as unusable.

        status_kind = _classify_status(status_raw)
        # [AUTO-009] explicit_human_gate — status/field conflicts. Only the
        # three combinations below are conflicts; other kinds × true/false
        # (in_progress / proposed / blocked_auto / unknown) are legal.
        if human_gate is True and status_kind in ("done", "ready"):
            issues.append("human_gate_conflict")
        elif human_gate is False and status_kind == "blocked_human":
            issues.append("human_gate_conflict")

        # [AUTO-009] explicit_human_gate — r12 A2：按上表分类。卡片段落里
        # 的字段样子行一律 stray_field_line；附属文字里，human_gate（唯一
        # 能收回权限的字段，不留口子）与任何非 done 卡的字段样子行也记
        # 诊断；只有 done 卡附属文字里的 status / depends_on / auto_release
        # 是历史记录（真实池 6 张卡带「#### 历史说明：<被合并的卡>」，
        # 含 Q-001），
        # 进 tail_field_lines 只提示，不让卡失效。stray_field_line 一张卡
        # 最多记一次；tail_field_lines 同一字段名只记一次，按出现顺序。
        tail_field_lines: list[str] = []
        for name, zone in outside:
            if zone == "section":
                stray = True
            elif status_kind == "done" and name != "human_gate":
                stray = False
            else:
                stray = True
            if stray:
                if "stray_field_line" not in issues:
                    issues.append("stray_field_line")
            elif name not in tail_field_lines:
                tail_field_lines.append(name)

        # Find the most recent section header before this task.
        section_match = None
        for sm in re.finditer(r"^##\s+(.+?)$", text[: m.start()], re.MULTILINE):
            section_match = sm
        section_header = section_match.group(1).strip() if section_match else ""

        tasks.append(
            Task(
                task_id=task_id,
                title=title,
                body=body,
                body_offset=m.start(),
                status=status_raw,
                priority=prio,
                depends_on=depends_on,
                auto_release=auto_release,
                test_cmds=test_cmds,
                status_kind=status_kind,
                section_header=section_header,
                human_gate=human_gate,
                issues=tuple(issues),
                tail_field_lines=tuple(tail_field_lines),
            )
        )
    return tasks


# ── Dependency math ──────────────────────────────────────────────────────────

def collect_done_ids(tasks: Iterable[Task]) -> set[str]:
    """Set of task IDs considered ``done`` for dependency satisfaction.

    [AUTO-009] explicit_human_gate — an explicit ``done`` prefix alone is no
    longer enough: the card must carry ``human_gate: false`` and clean
    metadata. Old done cards without the field do NOT satisfy dependencies
    (they are read-only display until migrated).
    """
    return {
        t.task_id
        for t in tasks
        if t.status_kind == "done" and t.human_gate is False and not t.issues
    }


def find_missing_deps(tasks: list[Task]) -> dict[str, list[str]]:
    """Map task_id -> list of declared dependencies that don't exist at all."""
    all_ids = {t.task_id for t in tasks}
    missing: dict[str, list[str]] = {}
    for t in tasks:
        miss = [d for d in t.depends_on if d not in all_ids]
        if miss:
            missing[t.task_id] = miss
    return missing


def detect_cycles(tasks: list[Task]) -> list[list[str]]:
    """Return a list of dependency cycles (each a list of task IDs).

    Uses DFS with three colours. A cycle is recorded when we hit a node that
    is currently on the recursion stack (grey).
    """
    graph: dict[str, list[str]] = {t.task_id: list(t.depends_on) for t in tasks}
    WHITE, GREY, BLACK = 0, 1, 2
    colour: dict[str, int] = {tid: WHITE for tid in graph}
    cycles: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        colour[node] = GREY
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt not in colour:
                # References a non-existent task — handled elsewhere as a
                # missing dep; skip to avoid KeyError here.
                continue
            if colour[nxt] == GREY:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
            elif colour[nxt] == WHITE:
                visit(nxt, stack)
        stack.pop()
        colour[node] = BLACK

    for tid in sorted(graph):
        if colour.get(tid) == WHITE:
            visit(tid, [])
    return cycles


def unsatisfied_deps(task: Task, done_ids: set[str]) -> list[str]:
    return [d for d in task.depends_on if d not in done_ids]


def is_gating_task(task: Task) -> bool:
    """Tasks whose dependency metadata MUST be consistent because the auto
    loop could claim or release them on this run.

    Missing deps / cycles on non-gating tasks (e.g. ``blocked-human`` waiting
    on a ZCode deliverable) are reported as warnings but never hard-stop the
    batch, otherwise the picker could not co-exist with cross-project refs.
    """
    if task.status_kind == "ready":
        return True
    if task.status_kind == "blocked_auto" and task.auto_release:
        return True
    return False


# ── [AUTO-009] explicit_human_gate — shared claim/release closure checks ─────

def _index(tasks: list[Task]) -> tuple[dict[str, Task], set[str]]:
    """by_id (later occurrences override) plus the set of duplicated IDs."""
    by_id: dict[str, Task] = {}
    seen: set[str] = set()
    duplicates: set[str] = set()
    for t in tasks:
        if t.task_id in seen:
            duplicates.add(t.task_id)
        seen.add(t.task_id)
        by_id[t.task_id] = t
    return by_id, duplicates


def _is_human_gated(task: Task) -> bool:
    """[AUTO-009] explicit_human_gate — "consistently human-held" node.

    A blocked-human card whose field is not an explicit false, or any card
    outside done/ready carrying an explicit true, is held by a human: it is
    a closure leaf (its own metadata problems and dependencies are not
    chased) and never a gating root. CONFLICT cards (done+true, ready+true,
    blocked-human+false) are NOT leaves — their conflict must surface in any
    closure that touches them.
    """
    if task.status_kind == "blocked_human":
        return task.human_gate is not False
    return task.human_gate is True and task.status_kind not in ("done", "ready")


def _closure(
    by_id: dict[str, Task], root_id: str
) -> tuple[set[str], dict[str, list[str]]]:
    """Transitive depends_on closure of ``root_id`` plus, per closure member,
    the dependencies it declares that do not exist at all.

    Human-held nodes (``_is_human_gated``) are leaves: their own problems
    are not recorded and their own dependencies are not descended into.
    The root itself is always fully checked.
    """
    closure: set[str] = set()
    missing: dict[str, list[str]] = {}
    stack: list[str] = [root_id]
    while stack:
        tid = stack.pop()
        if tid in closure:
            continue
        closure.add(tid)
        node = by_id.get(tid)
        if node is None:
            # Ghost reference: recorded as MISSING_DEP on the parent that
            # declared it; nothing further to inspect.
            continue
        if tid != root_id and _is_human_gated(node):
            continue
        miss = [d for d in node.depends_on if d not in by_id]
        if miss:
            missing[tid] = miss
        for d in node.depends_on:
            if d not in closure:
                stack.append(d)
    return closure, missing


def _closure_problems(
    by_id: dict[str, Task],
    duplicates: set[str],
    root_id: str,
    cycles: list[list[str]],
) -> tuple[list[str], set[str]]:
    """Problems on ``root_id``'s closure: missing deps, metadata issues,
    duplicate IDs and cycles intersecting the closure. Returns (problem
    lines, closure member set).

    [AUTO-009] explicit_human_gate — A2 review fix: duplicate IDs are
    reported for EVERY closure member, including the root and human-held
    leaves (``_index`` keeps the last occurrence, so a done+false twin
    hiding a blocked-human+true twin must not slip through). MISSING_DEP
    and METADATA_INVALID keep their human-held-leaf exemption.
    """
    closure, missing = _closure(by_id, root_id)
    problems: list[str] = []
    members = sorted(
        closure,
        key=lambda tid: (
            by_id[tid].body_offset if tid in by_id else -1,
            tid,
        ),
    )
    for tid in members:
        node = by_id.get(tid)
        if node is None:
            continue
        leaf = tid != root_id and _is_human_gated(node)
        miss = missing.get(tid)
        if miss:
            problems.append(f"MISSING_DEP {tid} -> {miss}")
        if not leaf and node.issues:
            problems.append(f"METADATA_INVALID {tid} [{','.join(node.issues)}]")
        if tid in duplicates:
            problems.append(f"DUPLICATE_ID {tid}")
    for cyc in cycles:
        if set(cyc) & closure:
            problems.append("CYCLE " + " -> ".join(cyc))
    return problems, closure


def gating_problems(tasks: list[Task], roots: list[Task] | None = None) -> list[str]:
    """[AUTO-009] explicit_human_gate — problems that would stop a batch.

    For each root (the given ``roots``, or every gating candidate that is
    NOT human-held), report missing deps / metadata issues / duplicate IDs /
    cycles on the root or its dependency closure, in document order,
    deduplicated. Human-held roots (e.g. blocked-auto + auto_release + true)
    are skipped entirely: they only ever warn.
    """
    by_id, duplicates = _index(tasks)
    cycles = detect_cycles(tasks)
    if roots is None:
        roots = [
            t for t in tasks if is_gating_task(t) and not _is_human_gated(t)
        ]
    problems: list[str] = []
    seen: set[str] = set()
    for root in roots:
        for p in _closure_problems(by_id, duplicates, root.task_id, cycles)[0]:
            if p not in seen:
                seen.add(p)
                problems.append(p)
    return problems


def is_claimable(task: Task, done_ids: set[str]) -> tuple[bool, str]:
    """Decide if ``task`` may be claimed by the auto dev loop right now.

    Returns ``(claimable, reason)``:

    * excluded / metadata-invalid cards are never claimable;
    * only an explicit ``human_gate: false`` grants machine permission —
      ``true`` and missing both fail closed;
    * ``ready`` tasks are claimable only when all ``depends_on`` are done;
    * ``blocked_auto`` tasks are claimable only when they opt in via
      ``auto_release=true`` AND all ``depends_on`` are done.
    """
    if not _is_dev_task(task.task_id, task.title):
        return False, "excluded by picker rules"
    # [AUTO-009] explicit_human_gate — metadata diagnostics fail closed.
    if task.issues:
        return False, "metadata_invalid:" + ",".join(task.issues)
    # [AUTO-009] explicit_human_gate — explicit false is the only permission.
    if task.human_gate is True:
        return False, "human_gate_true"
    if task.human_gate is None:
        return False, "human_gate_missing"
    if task.status_kind == "ready":
        miss = unsatisfied_deps(task, done_ids)
        if miss:
            return False, f"deps_not_satisfied:{','.join(miss)}"
        return True, "ready"
    if task.status_kind == "blocked_auto":
        if not task.auto_release:
            return False, "blocked_auto_without_auto_release"
        miss = unsatisfied_deps(task, done_ids)
        if miss:
            return False, f"deps_not_satisfied:{','.join(miss)}"
        return True, "blocked_auto_released"
    return False, f"status_{task.status_kind}"


def order_candidates(tasks: list[Task]) -> list[Task]:
    """Stable order: priority rank ascending, then document order."""
    return sorted(tasks, key=lambda t: (t.priority_rank, t.body_offset))


def pick_next(tasks: list[Task], done_ids: set[str]) -> tuple[Task | None, list[str]]:
    """Return the next claimable task plus diagnostic lines for the log.

    Only emits diagnostics for tasks that the picker could have considered
    (``ready`` or ``blocked_auto``); terminal / non-dev tasks are skipped
    silently to keep the shell log readable on large TASKS.md files.
    """
    diagnostics: list[str] = []
    for task in order_candidates(tasks):
        claimable, reason = is_claimable(task, done_ids)
        if claimable:
            return task, diagnostics
        if task.status_kind in ("ready", "blocked_auto"):
            diagnostics.append(f"- {task.task_id}: skip ({reason})")
    return None, diagnostics


# ── Commands ─────────────────────────────────────────────────────────────────

def cmd_claim(args: argparse.Namespace) -> int:
    # [AUTO-009] explicit_human_gate — one shared gate for the whole batch.
    tasks_file = Path(args.tasks_file)
    text = tasks_file.read_text(encoding="utf-8")
    tasks = parse_tasks(text)

    problems = gating_problems(tasks)
    if problems:
        for p in problems:
            print(f"[AUTO-007] {p}", file=sys.stderr)
        if any(p.startswith("MISSING_DEP") for p in problems):
            print(
                "[AUTO-007] dependency metadata on a claimable/releaseable "
                "task references unknown IDs; stopping batch for human review",
                file=sys.stderr,
            )
        if any(p.startswith("CYCLE") for p in problems):
            print(
                "[AUTO-007] circular dependency touches a claimable task; "
                "stopping batch",
                file=sys.stderr,
            )
        if any(
            p.startswith("METADATA_INVALID") or p.startswith("DUPLICATE_ID")
            for p in problems
        ):
            print(
                "[AUTO-007] task metadata (duplicate/illegal/conflicting "
                "fields) on a claimable/releaseable task or its dependency "
                "closure; stopping batch for human review",
                file=sys.stderr,
            )
        return 1

    by_id, duplicates = _index(tasks)

    # [AUTO-009] explicit_human_gate — non-blocking warnings only (reaching
    # this point means nothing qualified as blocking above).
    for tid, deps in sorted(find_missing_deps(tasks).items()):
        print(
            f"[AUTO-007] WARN missing_dep (non-gating) {tid} -> {deps}",
            file=sys.stderr,
        )
    for cyc in detect_cycles(tasks):
        print(
            f"[AUTO-007] WARN cycle (non-gating) {' -> '.join(cyc)}",
            file=sys.stderr,
        )
    for t in tasks:
        if t.issues:
            print(
                f"[AUTO-007] WARN metadata_invalid (non-gating) "
                f"{t.task_id} [{','.join(t.issues)}]",
                file=sys.stderr,
            )
    # [AUTO-009] explicit_human_gate — r12 A2：done 卡附属文字里的历史字段
    # 行只提示一行 WARN（不是这张卡的字段，不影响领取/释放/依赖判定）。
    tail_cards = [t.task_id for t in tasks if t.tail_field_lines]
    if tail_cards:
        print(
            "[AUTO-007] WARN tail_field_lines (done cards; history, not "
            "card fields): " + ", ".join(tail_cards),
            file=sys.stderr,
        )
    for tid in sorted(duplicates):
        print(
            f"[AUTO-007] WARN duplicate_id (non-gating) {tid}",
            file=sys.stderr,
        )

    # [AUTO-009] explicit_human_gate — one-line summary of legacy cards that
    # still miss the explicit gate field (proposed drafts excluded).
    missing_gate = [
        t.task_id
        for t in tasks
        if t.human_gate is None and not t.issues and t.status_kind != "proposed"
    ]
    if missing_gate:
        print(
            "[AUTO-007] WARN human_gate_missing (not claimable, not usable "
            "as a done dependency): " + ", ".join(missing_gate),
            file=sys.stderr,
        )

    done_ids = collect_done_ids(tasks)
    task, diagnostics = pick_next(tasks, done_ids)
    for line in diagnostics:
        print(line, file=sys.stderr)

    if task is None:
        print("NONE|||")
        return 0

    test_cmds = ",".join(task.test_cmds)
    print(f"{task.task_id}|{task.title}|{task.priority}|{test_cmds}")
    return 0


def _status_line_of_section(section: str) -> tuple[int, re.Match | None]:
    """[AUTO-009] explicit_human_gate — first status line of a card
    section: (line index, strict regex match or None). Uses the same
    leading-top-level-list rule as parsing (rule: ``_card_header_lines``);
    anything after the leading list is prose, not a field."""
    for li, line in _card_header_lines(section, has_title=True):
        sm = _STATUS_RE.match(line)
        if sm is not None:
            return li, sm
    return -1, None


def _flip_status_to_ready(text: str, task_id: str) -> tuple[str, bool]:
    """Rewrite the first status line of ``task_id`` to ``ready``.

    Returns the new text and a flag indicating whether a change was made.
    Only flips when the current status is a blocked_auto candidate; never
    touches blocked_human / in_progress / done / proposed. Uses the same
    leading-top-level-list rule as parsing (rule: ``_card_header_lines``);
    fenced/HTML/quote/paragraph content after the leading list never matches.
    """
    # [AUTO-009] explicit_human_gate — r9 F：与解析器一致，锚定行首；
    # r12 C：标题与 ID 同一行、空白只认空格与制表符。
    section_re = re.compile(
        r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    current = status_sm.group(1).strip()
    if _classify_status(current) != "blocked_auto":
        return text, False
    line = section.split("\n")[status_li]
    lines = section.split("\n")
    lines[status_li] = line[: status_sm.start(1)] + "ready"
    new_section = "\n".join(lines)
    new_text = text[: m.start()] + new_section + text[m.end():]
    return new_text, True


def _write_text_atomic(path: Path, text: str) -> None:
    """[AUTO-009] explicit_human_gate — atomic TASKS.md write: temp file in
    the same directory, flush + os.fsync, then os.replace. The data is on
    disk before the rename, so a crash can never leave a truncated task
    source of truth behind. ANY failing step (open / write / fsync /
    replace) cleans the temp file up before re-raising (r12 D) — an
    in-process failure leaves no ``*.tmp-auto009`` residue that the loop's
    dirty-worktree check would trip over. Residue after a hard process
    kill (SIGKILL / power loss) is a known residual."""
    # [AUTO-009] explicit_human_gate — r12 D：清理包住全部步骤，不再只包
    # 住 os.replace（写入或 fsync 失败同样不留临时文件）。
    tmp = path.parent / (path.name + ".tmp-auto009")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def cmd_release(args: argparse.Namespace) -> int:
    """[AUTO-009] explicit_human_gate — ADR-008 release protocol.

    The release basis (``--task-id X``) must simultaneously: exist with a
    unique ID, carry an explicit ``done`` status prefix, carry an explicit
    ``human_gate: false``, have clean metadata, and have a structurally
    consistent dependency closure (no missing deps / cycles / duplicate IDs
    / metadata problems). The former in_progress/ready "just finished"
    implicit exemption is REMOVED (ADR-008).

    Boundary: a done basis whose OWN declared depends_on are not finished is
    NOT refused here — only structural consistency is checked, because the
    real pool carries historical forms like FUND-001 -> E-002 where a done
    task still references unfinished IDs.

    Every release candidate (blocked-auto + auto_release=true, other than X)
    is pre-checked symmetrically with claim: non-human-held candidates get
    the same closure check regardless of whether their dependencies are
    already satisfied; human-held candidates are never auto-released and
    only reported as SKIP. Any blocking problem refuses the whole release:
    nothing is written, not even for the valid candidates.
    """
    tasks_file = Path(args.tasks_file)
    text = tasks_file.read_text(encoding="utf-8")
    tasks = parse_tasks(text)
    by_id, duplicates = _index(tasks)
    done_ids = collect_done_ids(tasks)

    target = by_id.get(args.task_id)
    if target is None:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"no such task; release never treats a missing "
            f"dependency as PASS",
            file=sys.stderr,
        )
        return 1
    if args.task_id in duplicates:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"duplicate task ID; metadata is ambiguous",
            file=sys.stderr,
        )
        return 1
    # [AUTO-009] explicit_human_gate — done prefix only; no implicit
    # in_progress/ready exemption any more.
    if target.status_kind != "done":
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"status_kind={target.status_kind} is not an explicit done "
            f"state; release only accepts done with human_gate=false "
            f"(ADR-008 removed the implicit in_progress/ready exemption)",
            file=sys.stderr,
        )
        return 1
    if target.human_gate is True:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate is true; an unresolved human gate cannot be a "
            f"release basis",
            file=sys.stderr,
        )
        return 1
    if target.human_gate is None:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"human_gate missing; a release basis needs explicit false",
            file=sys.stderr,
        )
        return 1
    if target.issues:
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"metadata_invalid:{','.join(target.issues)}",
            file=sys.stderr,
        )
        return 1
    basis_problems = gating_problems(tasks, roots=[target])
    if basis_problems:
        for p in basis_problems:
            print(f"[AUTO-007] {p}", file=sys.stderr)
        print(
            f"[AUTO-007] REFUSE release basis {args.task_id}: "
            f"dependency closure has blocking problems",
            file=sys.stderr,
        )
        return 1

    released: list[str] = []
    skip_lines: list[str] = []
    blocking: list[str] = []
    new_text = text
    for task in tasks:
        if task.task_id == args.task_id:
            continue
        if task.status_kind != "blocked_auto" or not task.auto_release:
            continue
        # [AUTO-009] explicit_human_gate — human-held candidates are never
        # auto-released; report and skip, never block on their closure.
        if _is_human_gated(task):
            skip_lines.append(
                f"SKIP {task.task_id} (human_gate_true)"
                if task.human_gate is True
                else f"SKIP {task.task_id} (human_gate_missing)"
            )
            continue
        # Symmetry with claim: closure problems on a release candidate block
        # the whole release regardless of dependency satisfaction.
        cprobs = gating_problems(tasks, roots=[task])
        if cprobs:
            blocking.extend(cprobs)
            continue
        if task.human_gate is not False:
            skip_lines.append(f"SKIP {task.task_id} (human_gate_missing)")
            continue
        miss = unsatisfied_deps(task, done_ids)
        if miss:
            skip_lines.append(
                f"SKIP {task.task_id} (deps_not_satisfied:{','.join(miss)})"
            )
            continue
        new_text, changed = _flip_status_to_ready(new_text, task.task_id)
        if changed:
            released.append(task.task_id)

    if blocking:
        for p in blocking:
            print(f"[AUTO-007] {p}", file=sys.stderr)
        print(
            "[AUTO-007] REFUSE release: nothing written; TASKS.md left "
            "unchanged",
            file=sys.stderr,
        )
        return 1

    if released and not args.dry_run:
        # [AUTO-009] explicit_human_gate — drift check: the pool must be
        # byte-identical to what we parsed, otherwise refuse.
        current = tasks_file.read_text(encoding="utf-8")
        if current != text:
            print(
                "[AUTO-007] REFUSE release: tasks file changed during the "
                "run (drift); nothing written",
                file=sys.stderr,
            )
            return 1
        _write_text_atomic(tasks_file, new_text)

    for line in skip_lines:
        print(line)
    for tid in released:
        print(f"[AUTO-007] RELEASED {tid} -> ready")
    if not released:
        print("[AUTO-007] no downstream tasks to release")
    return 0


def cmd_dry_run(args: argparse.Namespace) -> int:
    tasks_file = Path(args.tasks_file)
    text = tasks_file.read_text(encoding="utf-8")
    tasks = parse_tasks(text)
    done_ids = collect_done_ids(tasks)

    print("# AUTO-007 Dependency-Aware Dry-Run Report")
    print(f"- tasks parsed: {len(tasks)}")
    print(f"- done ids: {len(done_ids)}")
    print()

    missing = find_missing_deps(tasks)
    if missing:
        print("## Missing dependencies (BLOCKING)")
        for tid, deps in sorted(missing.items()):
            print(f"- `{tid}` references unknown: {', '.join(deps)}")
        print()

    cycles = detect_cycles(tasks)
    if cycles:
        print("## Circular dependencies (BLOCKING)")
        for cyc in cycles:
            print(f"- {' -> '.join(cyc)}")
        print()

    claimable: list[Task] = []
    blocked_report: list[tuple[Task, str]] = []
    for task in order_candidates(tasks):
        ok, reason = is_claimable(task, done_ids)
        if ok:
            claimable.append(task)
        elif task.status_kind in ("ready", "blocked_auto"):
            blocked_report.append((task, reason))

    print("## Claimable tasks (in pick order)")
    if not claimable:
        print("- (none)")
    for task in claimable:
        deps = ", ".join(task.depends_on) if task.depends_on else "—"
        print(f"- `{task.task_id}` [{task.priority}] deps: {deps}")
    print()

    print("## Active tasks blocked by dependencies")
    if not blocked_report:
        print("- (none)")
    for task, reason in blocked_report:
        miss = unsatisfied_deps(task, done_ids)
        if miss:
            print(
                f"- `{task.task_id}` [{task.priority}] status={task.status_kind} "
                f"reason={reason} missing={','.join(miss)} auto_release={task.auto_release}"
            )
        else:
            print(
                f"- `{task.task_id}` [{task.priority}] status={task.status_kind} "
                f"reason={reason} auto_release={task.auto_release}"
            )
    print()

    release_candidates = [
        t for t in tasks
        if t.status_kind == "blocked_auto"
        and t.auto_release
        and t.human_gate is False
        and not t.issues
        and not unsatisfied_deps(t, done_ids)
    ]
    print("## Auto-release candidates (would flip to ready after a dep finishes)")
    if not release_candidates:
        print("- (none)")
    for task in release_candidates:
        print(f"- `{task.task_id}` [{task.priority}] deps satisfied")
    print()

    # [AUTO-009] explicit_human_gate — read-only gate report (never writes).
    problems = gating_problems(tasks)
    print("## Blocking problems (claim / release would stop)")
    if not problems:
        print("- (none)")
    for p in problems:
        print(f"- {p}")
    print()

    invalid_cards = [t for t in tasks if t.issues]
    print("## Metadata-invalid cards")
    if not invalid_cards:
        print("- (none)")
    for t in invalid_cards:
        print(f"- `{t.task_id}` [{','.join(t.issues)}]")
    print()

    # [AUTO-009] explicit_human_gate — r12 A2：done 卡附属文字里的历史字段
    # 行（只提示；不是这张卡的字段，不影响任何判定）。
    tail_cards = [t for t in tasks if t.tail_field_lines]
    print(
        "## Done cards with field-looking lines after the card section "
        "(history; not card fields)"
    )
    if not tail_cards:
        print("- (none)")
    for t in tail_cards:
        print(f"- `{t.task_id}` [{','.join(t.tail_field_lines)}]")
    print()

    missing_gate = [
        t.task_id
        for t in tasks
        if t.human_gate is None and not t.issues and t.status_kind != "proposed"
    ]
    print(
        "## Cards without human_gate (read-only display; not claimable, "
        "not usable as a done dependency)"
    )
    if not missing_gate:
        print("- (none)")
    for tid in missing_gate:
        print(f"- `{tid}`")
    print()

    return 0


# ── [AUTO-009] explicit_human_gate — migration audit ─────────────────────────

_MIGRATE_KIND_TO_GATE: dict[str, tuple[str, str]] = {
    "done": ("false", "explicit_done_prefix"),
    "ready": ("false", "explicit_ready_prefix"),
    "blocked_auto": ("false", "explicit_blocked_auto_prefix"),
    "blocked_human": ("true", "explicit_blocked_human_prefix"),
}

# Basis codes for kinds a mechanical rule cannot decide.
_UNRESOLVED_BASIS: dict[str, str] = {
    "proposed": "unresolved_proposed",
    "in_progress": "unresolved_in_progress",
    "unknown": "unresolved_unknown_status",
}

# [AUTO-009] explicit_human_gate — ONLY used by migrate, ONLY to refuse
# writing a field for a non-done card whose status prose declares a human
# gate, and to name done cards that carry such history. Never used to grant
# anything.
#
# r9 B：词表收敛到 12 个两两互不包含的词（needs_human / need_human 被
# human 包含、孟复核 / 待复核被复核包含、孟拍板 / 待拍板被拍板包含、
# 战略暂停被暂停包含，冗余项已删）；r4 加的「复核」「用户确认」保留。
_GATE_MARKERS: tuple[str, ...] = (
    "人工", "human", "等孟", "孟确认", "待确认", "拍板", "strategic",
    "门禁", "暂停", "搁置", "复核", "用户确认",
)


def _status_prose(task: Task) -> str:
    """Status text AFTER the explicit prefix (lower-cased), for the migrate
    marker scan only."""
    s = task.status.strip().lower()
    prefix = _status_prefix(task.status)
    if prefix is None:
        return s
    return s[len(prefix):]


def _gate_markers_in(task: Task) -> list[str]:
    prose = _status_prose(task)
    return [m for m in _GATE_MARKERS if m in prose]


def _insert_human_gate(text: str, task_id: str, value: str) -> tuple[str, bool]:
    """Insert ``- **human_gate**：<value>`` on the line directly after the
    first status line of ``task_id`` (same leading-top-level-list rule as
    parsing, rule: ``_card_header_lines`` — a fenced example never decides
    the insert position). All other bytes stay untouched."""
    # [AUTO-009] explicit_human_gate — r9 F：与解析器一致，锚定行首；
    # r12 C：标题与 ID 同一行、空白只认空格与制表符。
    section_re = re.compile(
        r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",
        re.DOTALL | re.MULTILINE,
    )
    m = section_re.search(text)
    if not m:
        return text, False
    section = m.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        return text, False
    lines = section.split("\n")
    lines.insert(status_li + 1, f"- **human_gate**：{value}")
    new_section = "\n".join(lines)
    new_text = text[: m.start()] + new_section + text[m.end():]
    return new_text, True


def _migrate_rows(
    tasks: list[Task], duplicates: set[str]
) -> list[dict[str, str | list[str] | None]]:
    """Mechanical per-card migration plan. No vocabulary for granting: the
    marker table below is only consulted to REFUSE writing a field for a
    non-done card whose status prose declares a human gate, and to name done
    cards that carry such history. First the existing-field / unresolved
    checks, then the explicit-prefix table. An existing legal ``human_gate``
    line is NEVER rewritten or removed."""
    rows: list[dict[str, str | list[str] | None]] = []
    for t in tasks:
        row: dict[str, str | list[str] | None] = {
            "task_id": t.task_id,
            "action": None,
            "value": None,
            "basis": None,
            "gate_markers": None,
        }
        markers = _gate_markers_in(t)
        if t.task_id in duplicates:
            row["action"], row["basis"] = "unresolved", "unresolved_duplicate_id"
        elif t.issues:
            row["action"], row["basis"] = (
                "unresolved",
                "unresolved_metadata_invalid",
            )
        elif t.human_gate is not None:
            # Exactly one field line with a legal value (duplicates and
            # illegal values are caught by the issues branch above).
            row["action"] = "keep"
            row["value"] = "true" if t.human_gate else "false"
            row["basis"] = "existing_field_kept"
            # [AUTO-009] explicit_human_gate — r4 补 1：迁移过的池再跑，
            # done + 字段 false + 状态说明带门禁字样的 keep 行也要进点名
            # 一节（与迁移前 write 行的点名幂等一致）。done + true 会因
            # human_gate_conflict 落到 unresolved，不会进入本分支。
            if t.status_kind == "done" and t.human_gate is False and markers:
                row["gate_markers"] = markers
        elif t.status_kind in ("ready", "blocked_auto") and markers:
            # [AUTO-009] explicit_human_gate — A3 review fix: migrate must
            # not clear a gate the prose still declares.
            row["action"], row["basis"] = (
                "unresolved",
                "unresolved_gate_in_status_text",
            )
        elif t.status_kind in _MIGRATE_KIND_TO_GATE:
            value, basis = _MIGRATE_KIND_TO_GATE[t.status_kind]
            row["action"], row["value"], row["basis"] = "write", value, basis
            if t.status_kind == "done" and markers:
                row["gate_markers"] = markers
        else:
            # proposed / in_progress / unknown (incl. missing status line):
            # never guessed, listed as unresolved.
            row["action"] = "unresolved"
            row["basis"] = _UNRESOLVED_BASIS.get(
                t.status_kind, f"unresolved_{t.status_kind}"
            )
        rows.append(row)
    return rows


def cmd_migrate(args: argparse.Namespace) -> int:
    """[AUTO-009] explicit_human_gate — migration audit (ADR-008).

    Read-only by default; ``--apply`` inserts the planned ``human_gate``
    line directly under each write-card's status line. Existing legal
    fields are kept verbatim (a ``true`` is never cleared), ambiguous cards
    are never written, and a pre-write drift check refuses stale writes.
    """
    tasks_file = Path(args.tasks_file)
    text = tasks_file.read_text(encoding="utf-8")
    tasks = parse_tasks(text)
    _, duplicates = _index(tasks)
    rows = _migrate_rows(tasks, duplicates)

    print("| task | status prefix(kind) | action | human_gate | basis | status line (<=80 chars) |")
    print("|---|---|---|---|---|---|")
    write_count = keep_count = unresolved_count = 0
    for t, row in zip(tasks, rows):
        prefix = _status_prefix(t.status) or "—"
        gate_display = row["value"] if row["value"] is not None else "—"
        # Escape pipes so a status line containing "|" cannot break the
        # Markdown table column layout.
        status_display = (t.status[:80] if t.status else "—").replace("|", "｜")
        action = row["action"]
        if action == "write":
            write_count += 1
        elif action == "keep":
            keep_count += 1
        else:
            unresolved_count += 1
        print(
            f"| {row['task_id']} | {prefix}({t.status_kind}) | {action} | "
            f"{gate_display} | {row['basis']} | {status_display} |"
        )
    print(
        f"- tasks parsed: {len(tasks)}; write: {write_count}; "
        f"keep: {keep_count}; unresolved: {unresolved_count}"
    )

    # [AUTO-009] explicit_human_gate — A3 + r4 补 1: done cards whose prose
    # carries human-handling notes get field=false (ADR-008 contract 4 keeps
    # the history) but are named here so the audit is explicit — for write
    # rows AND keep rows alike, so an already-migrated pool reports the same
    # cards (idempotent naming).
    named = [
        (t, row) for t, row in zip(tasks, rows)
        if row["gate_markers"]
    ]
    print(
        "## Done cards whose status text carries human-handling notes "
        "(kept as history; field=false per ADR-008 contract 4)"
    )
    if not named:
        print("- (none)")
    for t, row in named:
        markers = ", ".join(row["gate_markers"])  # type: ignore[arg-type]
        status_display = (t.status[:80] if t.status else "—").replace("|", "｜")
        print(f"- `{t.task_id}` | markers: {markers} | {status_display}")

    if not args.apply:
        return 0

    new_text = text
    for t, row in zip(tasks, rows):
        if row["action"] != "write":
            continue
        new_text, ok = _insert_human_gate(new_text, t.task_id, row["value"] or "")
        if not ok:
            print(
                f"[AUTO-009] REFUSE migrate: no writable status line for "
                f"{t.task_id}; nothing written",
                file=sys.stderr,
            )
            return 1
    if new_text != text:
        current = tasks_file.read_text(encoding="utf-8")
        if current != text:
            print(
                "[AUTO-009] REFUSE migrate: tasks file changed during the "
                "run (drift); nothing written",
                file=sys.stderr,
            )
            return 1
        _write_text_atomic(tasks_file, new_text)
    # Nothing to write → idempotent no-op, still exit 0.
    return 0


# ── [AUTO-009] explicit_human_gate — status write protocol (single copy) ─────

def cmd_write_status(args: argparse.Namespace) -> int:
    """[AUTO-009] explicit_human_gate — A5 review fix: the status write +
    human_gate sync protocol lives ONLY here (the shell loop's
    ``update_task_status`` is a thin wrapper), so field-line recognition is
    literally the same code as claim/release.

    Behaviour (unchanged from the former shell heredoc, messages included):
    the card is located by section; its first leading-list status line is
    rewritten to the given status text; then, on the NEW text, a
    ``blocked-human`` status forces exactly one explicit ``human_gate``
    ``true`` line (rewrite in place or insert directly under the status
    line), while every other status requires exactly one explicit ``false``
    line. Any refusal exits 1 without writing; success writes atomically.
    """
    tasks_file = Path(args.tasks_file)
    text = tasks_file.read_text(encoding="utf-8")
    target_id = args.task_id
    status_text = args.status

    # [AUTO-009] explicit_human_gate — r9 F：与解析器一致，锚定行首；
    # r12 C：标题与 ID 同一行、空白只认空格与制表符。
    section_pattern = re.compile(
        r"(^###[ \t]+" + re.escape(target_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)",
        re.DOTALL | re.MULTILINE,
    )
    match = section_pattern.search(text)
    if not match:
        print(f"TASKS.md: task {target_id} not found", file=sys.stderr)
        return 1

    section = match.group(1)
    status_li, status_sm = _status_line_of_section(section)
    if status_sm is None:
        print(f"TASKS.md: status line for {target_id} not found", file=sys.stderr)
        return 1

    lines = section.split("\n")
    line = lines[status_li]
    # prefix(- **状态**：)+ <status_text> — everything up to the old value
    # is preserved verbatim.
    lines[status_li] = line[: status_sm.start(1)] + status_text
    new_section = "\n".join(lines)

    # [AUTO-009] explicit_human_gate — human_gate sync on the NEW section:
    # blocked-human carries/forces an explicit true; every other write
    # requires exactly one field line with the exact value false.
    gate_hits: list[tuple[int, str]] = []
    for li, gline in _card_header_lines(new_section, has_title=True):
        if _HUMAN_GATE_RE.match(gline) is not None:
            gate_hits.append((li, gline))
    if status_text.startswith("blocked-human"):
        if len(gate_hits) > 1:
            print(
                f"TASKS.md: refuse to write '{status_text}' for {target_id}: "
                f"multiple human_gate lines",
                file=sys.stderr,
            )
            return 1
        if gate_hits:
            li, gline = gate_hits[0]
            rm = _GATE_LINE_REPLACE_RE.match(gline)
            if rm is None:
                print(
                    f"TASKS.md: refuse to write '{status_text}' for {target_id}: "
                    f"multiple human_gate lines",
                    file=sys.stderr,
                )
                return 1
            lines[li] = rm.group(1) + "true"
        else:
            lines.insert(status_li + 1, "- **human_gate**：true")
    else:
        if len(gate_hits) > 1:
            print(
                f"TASKS.md: refuse to write '{status_text}' for {target_id}: "
                f"multiple human_gate lines",
                file=sys.stderr,
            )
            return 1
        gate_match = None
        if len(gate_hits) == 1:
            gate_match = _HUMAN_GATE_RE.match(gate_hits[0][1])
        if gate_match is None or gate_match.group(1).strip() != "false":
            print(
                f"TASKS.md: refuse to write '{status_text}' for {target_id}: "
                f"human_gate must be explicit false",
                file=sys.stderr,
            )
            return 1

    new_section = "\n".join(lines)
    new_content = text[: match.start()] + new_section + text[match.end():]
    # [AUTO-009] explicit_human_gate — r9 G：写入前漂移检查（与 release、
    # migrate 同一口径）：读与写之间文件被并发修改就拒绝，绝不覆盖别人的
    # 改动。
    current = tasks_file.read_text(encoding="utf-8")
    if current != text:
        print(
            f"TASKS.md: refuse to write '{status_text}' for {target_id}: "
            f"tasks file changed during the run (drift)",
            file=sys.stderr,
        )
        return 1
    _write_text_atomic(tasks_file, new_content)
    print(f"TASKS.md: {target_id} -> {status_text}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="[AUTO-007] dependency-aware task picker & auto-release",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_claim = sub.add_parser("claim", help="Print the next claimable task")
    p_claim.add_argument("--tasks-file", default="docs/TASKS.md")
    p_claim.add_argument("--run-dir", default=None, help="Optional archive dir")
    p_claim.set_defaults(func=cmd_claim)

    p_release = sub.add_parser(
        "release", help="Auto-release downstream blocked tasks after --task-id finishes",
    )
    p_release.add_argument("--tasks-file", default="docs/TASKS.md")
    p_release.add_argument("--task-id", required=True)
    p_release.add_argument("--dry-run", action="store_true")
    p_release.set_defaults(func=cmd_release)

    p_dry = sub.add_parser("dry-run", help="Print a dependency report without modifying TASKS.md")
    p_dry.add_argument("--tasks-file", default="docs/TASKS.md")
    p_dry.set_defaults(func=cmd_dry_run)

    p_migrate = sub.add_parser(
        "migrate",
        help="Migration audit for the explicit human_gate field (read-only unless --apply)",
    )
    p_migrate.add_argument("--tasks-file", default="docs/TASKS.md")
    p_migrate.add_argument(
        "--apply", action="store_true",
        help="Insert the planned human_gate lines (write cards only)",
    )
    p_migrate.set_defaults(func=cmd_migrate)

    p_ws = sub.add_parser(
        "write-status",
        help="Write a task's status line with the human_gate sync protocol",
    )
    p_ws.add_argument("--tasks-file", default="docs/TASKS.md")
    p_ws.add_argument("--task-id", required=True)
    p_ws.add_argument("--status", required=True)
    p_ws.set_defaults(func=cmd_write_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
