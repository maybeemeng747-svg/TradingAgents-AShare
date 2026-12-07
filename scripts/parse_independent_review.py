#!/usr/bin/env python3
# [ZCODE-GUARD independent-review-parser]
"""Mechanically classify an independent-review report. Fail closed.

An independent-reviewer subagent must start its report with a standalone
verdict line — exactly ``PASS``, ``FAIL`` or ``UNKNOWN`` on the first
non-empty line — followed by one-line findings. Findings are recognized in
two shapes:

  - bracketed: every ``[P0]``–``[P3]`` tag anywhere in the line is counted
    (case-insensitive, inner whitespace tolerated), so ``1. [P1] ...``,
    ``**[P1]** ...``, ``- [p1] ...`` and ``- [P3] ...；[P2] ...`` all count,
    and a line may carry several findings at once;
  - bare: a line starting with ``P0``–``P3`` (case-insensitive) after at
    most 6 non-word characters and an optional ordinal prefix (``1.``,
    ``1)``, ``1、``), not followed by an ASCII letter or digit — e.g.
    ``### P2-1 ...``, ``**P1** ...``, ``- P3：...`` or ``1. P2 ...``. At most
    one bare finding per line, and only when the line carries no bracketed
    tag (which already counted).

Known limitation: a severity written as prose in the MIDDLE of a line
(``严重：...``, ``P1：0 条`` mid-sentence) is NOT recognized — only the
line start counts for the bare shape, and the bracketed shape needs real
``[Pn]`` tags. Reviewers must use ``- [P1]`` style tags for findings.

A ``PASS`` verdict is only honored when the report has real content
(fail closed against a bare ``PASS``):

  - at least one 门禁/gate(s), one 发现, and one 未覆盖/uncovered section
    heading (compared after stripping leading ``#``/``*`` characters,
    ordinal prefixes and whitespace; English aliases case-insensitive);
  - at least 8 non-empty lines;
  - at least 400 non-whitespace characters.

Otherwise the verdict is ``UNKNOWN reason=incomplete_report``. FAIL and
UNKNOWN verdicts have no completeness requirement.

Fail-closed corollary for reviewers: in the report, apart from finding
lines, NO line may start with ``P0``–``P3`` — ``P0：0 条`` or ``P0–P2 均未
发现`` are counted as P0 findings and turn the verdict into FAIL. Chinese
characters are word characters, so a mid-sentence mention like "优先级 P1"
never matches.

This parser turns that contract into an exit code
so the orchestrating session does not have to "read and judge" free text:

  - any P0/P1/P2 finding  -> ``FAIL`` (exit 1), no matter what the verdict
    line says (a reviewer who writes PASS but lists blocking findings is
    treated as FAIL, never the other way round);
  - verdict ``PASS`` with no P0/P1/P2 findings AND a complete report ->
    ``PASS`` (exit 0); a bare PASS without the required sections, line
    count or length is ``UNKNOWN`` (exit 2), never auto-proceed;
  - verdict ``FAIL`` without blocking findings -> ``FAIL`` (fail closed:
    the reviewer explicitly rejected the change);
  - verdict ``UNKNOWN``, an unrecognized verdict line, an empty report or
    an unreadable file -> ``UNKNOWN`` (exit 2, never auto-proceed).

P3 findings are advisory: they are counted but never block.

Stdout is exactly one line:

  PASS
  FAIL P0=0 P1=2 P2=1 P3=3
  UNKNOWN reason=<empty_report|unrecognized_verdict|verdict_unknown|incomplete_report|unreadable_report>
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_UNKNOWN = 2

VALID_VERDICTS = ("PASS", "FAIL", "UNKNOWN")

# Reviewer convention, shape 1: every ``[P0]``–``[P3]`` tag anywhere in a
# line counts (case-insensitive; ``1. [P1]``, ``**[P1]**``, ``- [p1]`` and a
# second tag later in the same line are all found by scanning the whole line).
_BRACKET_TAG_RE = re.compile(r"\[\s*p([0-3])\s*\]", re.IGNORECASE)

# [ZCODE-GUARD loose-finding-line]
# Shape 2 (fail-closed against paraphrased findings): reviewers sometimes
# write ``### P2-1 ...``, ``**P1** ...``, ``- P1：...`` or ``1. P2 ...``.
# Count a line as one finding when it starts with P0–P3 (case-insensitive)
# after at most 6 non-word characters and an optional ordinal prefix
# (``1.``, ``1)``, ``1、``), the level not followed by an ASCII letter/digit
# (so ``P10`` never matches). Chinese is a word character, hence a line like
# "优先级 P1 的任务" cannot match; only line starts count. Skipped entirely
# for lines that already carry a bracketed tag (counted by shape 1).
_LOOSE_FINDING_RE = re.compile(
    r"^\W{0,6}(?:\d{1,2}\s*[.、)]\s*)?p([0-3])(?![0-9A-Za-z])",
    re.IGNORECASE,
)

# [ZCODE-GUARD pass-completeness]
# A bare PASS must not auto-proceed. A real report carries 门禁/发现/未覆盖
# sections, enough lines, and enough body text. Leading ``#``/``*``/ordinal
# noise is stripped before comparing; English aliases match case-insensitively.
_SECTION_NOISE_RE = re.compile(r"^(?:[#*\s]|\d{1,2}\s*[.、)])+")
_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "gate": ("门禁", "gate", "gates"),
    "findings": ("发现",),
    "uncovered": ("未覆盖", "uncovered"),
}
_MIN_NONEMPTY_LINES = 8
_MIN_BODY_CHARS = 400


def parse_finding_counts(text: str) -> dict[str, int]:
    """Count findings per severity, returning ``{"P0": n, ..., "P3": n}``."""
    counts = {f"P{level}": 0 for level in range(4)}
    for line in text.splitlines():
        bracketed = [match.group(1) for match in _BRACKET_TAG_RE.finditer(line)]
        if bracketed:
            # Every bracketed tag on the line counts; the bare shape is
            # skipped so the same finding is never counted twice.
            for level in bracketed:
                counts[f"P{level}"] += 1
            continue
        match = _LOOSE_FINDING_RE.match(line)
        if match:
            counts[f"P{match.group(1)}"] += 1
    return counts


def _strip_section_noise(line: str) -> str:
    stripped = line.strip()
    while True:
        removed = _SECTION_NOISE_RE.sub("", stripped, count=1)
        if removed == stripped:
            return removed
        stripped = removed


def _report_has_required_sections(text: str) -> bool:
    found: set[str] = set()
    for line in text.splitlines():
        normalized = _strip_section_noise(line)
        if not normalized:
            continue
        lowered = normalized.lower()
        for slot, aliases in _SECTION_ALIASES.items():
            if slot in found:
                continue
            if any(lowered.startswith(alias.lower()) for alias in aliases):
                found.add(slot)
    return len(found) == len(_SECTION_ALIASES)


def _pass_report_is_complete(text: str) -> bool:
    nonempty_lines = sum(1 for line in text.splitlines() if line.strip())
    body_chars = sum(1 for ch in text if not ch.isspace())
    return (
        _report_has_required_sections(text)
        and nonempty_lines >= _MIN_NONEMPTY_LINES
        and body_chars >= _MIN_BODY_CHARS
    )


def first_nonempty_line(text: str) -> str:
    """First line with visible content, stripped; ``""`` when none exists."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def classify_review(text: str) -> tuple[str, dict[str, int], str]:
    """Return ``(status, counts, reason)``.

    ``status`` is ``PASS`` / ``FAIL`` / ``UNKNOWN``; ``reason`` is only set
    (non-empty) for ``UNKNOWN``.
    """
    counts = parse_finding_counts(text)
    has_blocking = any(counts[f"P{level}"] for level in range(3))

    verdict = first_nonempty_line(text)
    if not verdict:
        return "UNKNOWN", counts, "empty_report"
    if verdict not in VALID_VERDICTS:
        return "UNKNOWN", counts, "unrecognized_verdict"
    if has_blocking:
        # Blocking findings override whatever the verdict line claims.
        return "FAIL", counts, ""
    if verdict == "UNKNOWN":
        return "UNKNOWN", counts, "verdict_unknown"
    if verdict == "PASS" and not _pass_report_is_complete(text):
        # A PASS without sections/lines/length carries no evidence; fail
        # closed instead of letting a bare "PASS" auto-proceed.
        return "UNKNOWN", counts, "incomplete_report"
    # verdict is PASS (complete report) or FAIL with no P0/P1/P2 findings; a
    # bare FAIL verdict still fails closed (the reviewer rejected outright).
    return verdict, counts, ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mechanically classify an independent-review report (fail closed).",
    )
    parser.add_argument(
        "review_file",
        type=Path,
        help="path to the review report; first non-empty line must be PASS/FAIL/UNKNOWN",
    )
    args = parser.parse_args(argv)

    try:
        text = args.review_file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print("UNKNOWN reason=unreadable_report")
        print(f"cannot read {args.review_file}: {exc}", file=sys.stderr)
        return EXIT_UNKNOWN

    status, counts, reason = classify_review(text)
    if status == "FAIL":
        print(
            f"FAIL P0={counts['P0']} P1={counts['P1']} "
            f"P2={counts['P2']} P3={counts['P3']}"
        )
        return EXIT_FAIL
    if status == "UNKNOWN":
        print(f"UNKNOWN reason={reason}")
        return EXIT_UNKNOWN
    print("PASS")
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
