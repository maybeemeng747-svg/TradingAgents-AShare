"""Mutation spot-check on an out-of-tree copy of the frontend. Usage: mutate_r1.py <repo-root> <work-dir>"""
import shutil, subprocess, sys, re
from pathlib import Path

repo, work = Path(sys.argv[1]), Path(sys.argv[2])
COMP = "src/components/ChatCopilotPanel.tsx"
TEST = "src/components/ChatCopilotPanel.mountRecovery.test.tsx"
FIXED = (repo / "frontend" / COMP).read_text(encoding="utf-8")
CLEANUP = "        return () => {\n            controller.abort()\n        }\n"
CALL = ("        void recoverInterruptedJob(controller.signal).finally(() => {\n"
        "            if (recoveryAbortRef.current === controller) {\n"
        "                recoveryAbortRef.current = null\n            }\n        })\n")
GUARD = "        if (!currentJobId || analysisRunState !== 'running') return\n"
EFFECT = "    useEffect(() => {\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n"
assert FIXED.count(CLEANUP) == 1 and FIXED.count(CALL) == 1 and FIXED.count(GUARD) == 1 and FIXED.count(EFFECT) == 1

def rep(s, old, new):
    assert s.count(old) == 1, old[:50]
    return s.replace(old, new)

MUTANTS = {
    "M1 cleanup removed (no abort on unmount)": rep(FIXED, CLEANUP, ""),
    "M2 once-guard reintroduced": rep(FIXED, EFFECT, "    const ranRef = useRef(false)\n" + rep(EFFECT, "    useEffect(() => {\n", "    useEffect(() => {\n        if (ranRef.current) return\n        ranRef.current = true\n")),
    "M3 run-state condition dropped": rep(FIXED, GUARD, "        if (!currentJobId) return\n"),
    "M4 job-id condition dropped": rep(FIXED, GUARD, "        if (analysisRunState !== 'running') return\n"),
    "M5 cleanup aborts via the ref": rep(FIXED, CLEANUP, "        return () => {\n            recoveryAbortRef.current?.abort()\n        }\n"),
    "M7 cleanup also resets isAnalyzing": rep(FIXED, CLEANUP, "        return () => {\n            controller.abort()\n            useAnalysisStore.setState({ isAnalyzing: false })\n        }\n"),
    "M10 finally (ref clearing) dropped": rep(FIXED, CALL, "        void recoverInterruptedJob(controller.signal)\n"),
    "M12 recovery never called": rep(FIXED, CALL, "        void Promise.resolve(false)\n"),
}
if work.exists():
    shutil.rmtree(work)
work.mkdir(parents=True)
subprocess.run(["rsync", "-a", "--exclude", "node_modules", "--exclude", "dist", "--exclude", ".vite", str(repo / "frontend") + "/", str(work / "frontend") + "/"], check=True)
(work / "frontend" / "node_modules").symlink_to(repo / "frontend" / "node_modules")

def run(label, source):
    (work / "frontend" / COMP).write_text(source, encoding="utf-8")
    p = subprocess.run(["npx", "vitest", "run", TEST], cwd=work / "frontend", capture_output=True, text=True)
    out = p.stdout + p.stderr
    m = re.search(r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", out)
    failed = re.findall(r"×\s+\((\w)\)", out)
    verdict = "RED" if p.returncode != 0 else "SURVIVES"
    print(f"{label:<48} {verdict:<9} failed_cases={sorted(set(failed))} summary={m.group(0).strip() if m else out[-200:]}")

run("baseline (fixed code as returned)", FIXED)
for label, src in MUTANTS.items():
    run(label, src)
