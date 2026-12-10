"""SCRATCH PROBE (main session, fix round 5, 2026-12-10 21:5x) — not product code.
Reads the working tree read-only. Loads the scratch prototype `proto_resolver_strict.py`
next to this file only for its opener-aware `_card_header_lines` (the shipped rule adds
the done-card tail tolerance; see task.md section 18).
"""
"""Read-only probe: region = card heading .. next card heading (or EOF)."""
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path("/Users/maybee/TradingAgents-AShare")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cand = load("cand", REPO / "scripts/task_dependency_resolver.py")
proto = load("proto", Path(__file__).resolve().parent / "proto_resolver_strict.py")   # for _is_block_opener + opener-aware header scan
text = (REPO / "docs/TASKS.md").read_text(encoding="utf-8")

NAMES = r"(?P<name>status|状态|depends_on|auto_release|human_gate)"
RX_MARKER = re.compile(rf"^(?:[-*+]|\d{{1,9}}[.)])\s*\*{{0,2}}\s*{NAMES}\*{{0,2}}(?:$|[\s：:,（(])", re.IGNORECASE)
RX_NOMARKER = re.compile(rf"^(?:[-*+]|\d{{1,9}}[.)])?\s*\*{{0,2}}\s*{NAMES}\*{{0,2}}(?:$|[\s：:,（(])", re.IGNORECASE)

matches = list(proto._SECTION_RE.finditer(text))
print("cards:", len(matches))
hits = {"marker": [], "nomarker_only": []}
kinds = {}
for i, m in enumerate(matches):
    region_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
    body = m.group(3)
    run_idx = {li for li, _ in proto._card_header_lines(body)}
    n_body = len(body.split("\n"))
    region = text[m.start(3):region_end]
    for li, ln in enumerate(region.split("\n")):
        if li in run_idx:
            continue
        s = ln.strip()
        if RX_MARKER.match(s):
            zone = "section" if li < n_body else "tail"
            hits["marker"].append((m.group(1), zone, li - n_body, s[:60]))
        elif RX_NOMARKER.match(s):
            zone = "section" if li < n_body else "tail"
            hits["nomarker_only"].append((m.group(1), zone, li - n_body, s[:60]))
for k, v in hits.items():
    c = Counter((x[0], x[1]) for x in v)
    print(f"{k}: lines={len(v)} cards/zones={dict(c)}")
    for x in v[:14]:
        print("     ", x)
