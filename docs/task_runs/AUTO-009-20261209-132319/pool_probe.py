"""Read-only probe of docs/TASKS.md for AUTO-009 round 4 design. Writes nothing."""
import re
import sys
from collections import Counter, defaultdict

REPO = sys.argv[1]
sys.path.insert(0, REPO + "/scripts")
import task_dependency_resolver as R  # noqa: E402

text = open(REPO + "/docs/TASKS.md", encoding="utf-8").read()
tasks = R.parse_tasks(text)
print("tasks parsed:", len(tasks))

kinds = Counter(t.status_kind for t in tasks)
print("status_kind:", dict(kinds))

# first token of raw status
first = Counter()
for t in tasks:
    tok = re.split(r"[\s—–\-:：,，;；(（]+", t.status.strip(), maxsplit=1)[0].lower() if t.status.strip() else "<empty>"
    first[(t.status_kind, tok)] += 1
print("\n(kind, first token):")
for k, v in sorted(first.items(), key=lambda kv: (-kv[1], str(kv[0]))):
    print(f"  {v:4d}  {k}")

HG = re.compile(r"-\s+\*\*human_gate\*\*\s*[：:,]+\s*(.*?)(?:\n|$)", re.IGNORECASE)
FIELD = {
    "status": R._STATUS_RE,
    "depends_on": R._DEPENDS_ON_RE,
    "auto_release": R._AUTO_RELEASE_RE,
    "status_line_loose": re.compile(r"-\s+\*\*(?:status|状态)\*\*", re.IGNORECASE),
    "depends_line_loose": re.compile(r"-\s+\*\*depends_on\*\*", re.IGNORECASE),
    "ar_line_loose": re.compile(r"-\s+\*\*auto_release\*\*", re.IGNORECASE),
}
print("\nfield line counts per card (loose):")
for name, rx in FIELD.items():
    c = Counter(len(rx.findall(t.body)) for t in tasks)
    print(f"  {name}: {dict(sorted(c.items()))}")

print("\nhuman_gate lines:")
for t in tasks:
    hits = HG.findall(t.body)
    if hits:
        print(f"  {t.task_id}: {hits} | status={t.status[:70]!r}")

ids = Counter(t.task_id for t in tasks)
print("\nduplicate IDs:", {k: v for k, v in ids.items() if v > 1})

# loose vs strict mismatch for auto_release (illegal values)
print("\nauto_release lines with non-strict value:")
for t in tasks:
    for m in re.finditer(r"-\s+\*\*auto_release\*\*\s*[：:,]+\s*(.*?)(?:\n|$)", t.body, re.IGNORECASE):
        v = m.group(1).strip()
        if v.lower() not in ("true", "false"):
            print(f"  {t.task_id}: {v!r}")

by_id = {}
for t in tasks:
    by_id.setdefault(t.task_id, t)

def closure(root):
    seen, stack = set(), [root]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        t = by_id.get(cur)
        if t:
            stack.extend(t.depends_on)
    return seen

missing = R.find_missing_deps(tasks)
cycles = R.detect_cycles(tasks)
done_ids = R.collect_done_ids(tasks)
print("\nmissing deps owners:", len(missing), " total missing refs:", sum(len(v) for v in missing.values()))
mk = Counter(by_id[a].status_kind if a in by_id else "<dup?>" for a in missing)
print("  by owner kind:", dict(mk))
print("cycles:", cycles)

print("\ncandidates (ready / blocked_auto+auto_release) and closure checks:")
for t in sorted(tasks, key=lambda x: (x.priority_rank, x.body_offset)):
    ok, reason = R.is_claimable(t, done_ids)
    if t.status_kind in ("ready", "blocked_auto"):
        cl = closure(t.task_id)
        miss_in = {c: missing[c] for c in cl if c in missing}
        cyc = any(set(c) & cl for c in cycles)
        print(f"  {t.task_id} [{t.priority}] kind={t.status_kind} ok={ok} reason={reason} ar={t.auto_release} deps={t.depends_on} closure={len(cl)} missing_in_closure={miss_in_in if (miss_in_in:=miss_in) else '{}'} cycle={cyc}")

print("\ndone cards whose declared deps are not done (current semantics):")
n = 0
for t in tasks:
    if t.status_kind == "done":
        nd = [d for d in t.depends_on if d not in done_ids]
        if nd:
            n += 1
            print(f"  {t.task_id}: not-done deps {nd} -> {[(d, by_id[d].status_kind if d in by_id else 'MISSING') for d in nd]}")
print("  total:", n)

WORDS = re.compile(r"人工|NEEDS_HUMAN|needs_human|human|等孟|孟|闭环|复核|拍板|等待|blocked|blocked-human|战略|strategic|暂停|搁置|待定|待确认|授权", re.IGNORECASE)
print("\nstatus lines with gate-ish words by kind (non-done first):")
for t in tasks:
    if t.status_kind != "done" and WORDS.search(t.status):
        print(f"  {t.task_id} [{t.status_kind}]: {t.status[:150]!r}")
print("\ndone cards with gate-ish words:")
for t in tasks:
    if t.status_kind == "done" and WORDS.search(t.status):
        print(f"  {t.task_id}: {t.status[:170]!r}")

print("\ntitle exclusion hits among ready/blocked_auto/in_progress:")
for t in tasks:
    if t.status_kind in ("ready", "blocked_auto", "in_progress", "proposed", "unknown") and not R._is_dev_task(t.task_id, t.title):
        print(f"  {t.task_id} [{t.status_kind}]: {t.title[:100]!r}")
