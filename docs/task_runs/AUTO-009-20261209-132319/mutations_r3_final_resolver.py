"""Resolver mutants of round 3, re-run on the final tree (the resolver has not
changed since r4; the test files have grown in r5-r8). Shell mutants are not
repeated here: see mutations_r3c.py."""
import sys
from pathlib import Path


def _load(fn):
    here = Path(globals().get("__file__") or sys.argv[1]).resolve().parent
    ns = {}
    exec(compile((here / fn).read_text(encoding="utf-8"), fn, "exec"), ns)
    return ns["MUTATIONS"]


MUTATIONS = [m for m in _load("mutations_r3.py") if m[1].endswith(".py")]
assert len(MUTATIONS) == 34, len(MUTATIONS)
