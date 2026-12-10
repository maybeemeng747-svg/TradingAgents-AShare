"""All fix-round-5 mutation batches for the final tree (after r15), in one list.

Built from mutations_r5.py (64), mutations_r5b.py (18: its O2 entry was a
syntax error on the main session's side and is dropped; the corrected O2 is
in mutations_r5c.py) and mutations_r5c.py (5): 87 valid mutants.
"""
from pathlib import Path

_HERE = Path(globals().get("__file__", "/Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/mutations_r5_all.py")).parent
MUTATIONS = []
_ns = {}
for _name in ("mutations_r5.py", "mutations_r5b.py", "mutations_r5c.py"):
    exec(compile((_HERE / _name).read_text(encoding="utf-8"), _name, "exec"), _ns)
    for _m in _ns["MUTATIONS"]:
        if _name == "mutations_r5b.py" and _m[0].startswith("O2 "):
            continue
        MUTATIONS.append(_m)

if __name__ == "__main__":
    import sys
    stale = [m[0] for m in MUTATIONS if m[2] not in (Path("/Users/maybee/TradingAgents-AShare") / m[1]).read_text(encoding="utf-8")]
    names = [m[0] for m in MUTATIONS]
    dup = sorted({n for n in names if names.count(n) > 1})
    for name in stale:
        print("STALE " + name)
    print(f"mutations: {len(MUTATIONS)}; stale: {len(stale)}; duplicate names: {dup}")
    sys.exit(1 if stale or dup else 0)
