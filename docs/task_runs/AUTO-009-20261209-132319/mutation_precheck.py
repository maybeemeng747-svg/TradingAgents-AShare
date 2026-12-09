#!/usr/bin/env python3
"""Read-only pre-check of a mutation list: every `old` must occur exactly once and the
mutant must parse. Reads the working tree, writes nothing there."""
import ast
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path("/Users/maybee/TradingAgents-AShare")


def main():
    spec_path = sys.argv[1]
    ns = {}
    exec(compile(Path(spec_path).read_text(encoding="utf-8"), spec_path, "exec"), ns)
    bad = 0
    for name, relpath, old, new, expect in ns["MUTATIONS"]:
        text = (SRC / relpath).read_text(encoding="utf-8")
        count = text.count(old)
        note = ""
        if count != 1:
            bad += 1
        else:
            mutated = text.replace(old, new)
            if mutated == text:
                note = "NO-OP"
                bad += 1
            elif relpath.endswith(".py"):
                try:
                    ast.parse(mutated)
                except SyntaxError as exc:
                    note = f"SYNTAX {exc.msg}"
                    bad += 1
            else:
                with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as fh:
                    fh.write(mutated)
                    tmp = fh.name
                p = subprocess.run(["bash", "-n", tmp], capture_output=True, text=True)
                Path(tmp).unlink()
                if p.returncode != 0:
                    note = "SYNTAX " + p.stderr.strip()[:80]
                    bad += 1
        print(f"{'OK ' if count == 1 and not note else 'BAD'} count={count} {name} {note}")
    print(f"\nmutations: {len(ns['MUTATIONS'])}; problems: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
