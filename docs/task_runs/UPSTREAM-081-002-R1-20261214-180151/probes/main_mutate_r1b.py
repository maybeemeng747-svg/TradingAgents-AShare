"""Re-run the surviving mutants against the strengthened test file. Usage: mutate_r1b.py <repo-root> <work-dir> <strengthened test>"""
import subprocess, sys, re
from pathlib import Path

repo, work, strengthened = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
COMP = "src/components/ChatCopilotPanel.tsx"
TEST = "src/components/ChatCopilotPanel.mountRecovery.test.tsx"
FIXED = (repo / "frontend" / COMP).read_text(encoding="utf-8")
GUARD = "        if (!currentJobId || analysisRunState !== 'running') return\n"
CLEANUP = "        return () => {\n            controller.abort()\n        }\n"
(work / "frontend" / TEST).write_text(strengthened.read_text(encoding="utf-8"), encoding="utf-8")

def run(label, source):
    (work / "frontend" / COMP).write_text(source, encoding="utf-8")
    p = subprocess.run(["npx", "vitest", "run", TEST, "src/utils/jobLifecycle.test.ts"], cwd=work / "frontend", capture_output=True, text=True)
    out = p.stdout + p.stderr
    m = re.search(r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", out)
    failed = sorted(set(re.findall(r"×\s+\((\w+)\)", out)))
    print(f"{label:<44} {'RED' if p.returncode else 'SURVIVES':<9} failed_cases={failed} {m.group(0).strip() if m else out[-200:]}")

run("baseline (fixed code + strengthened tests)", FIXED)
run("M3 run-state condition dropped", FIXED.replace(GUARD, "        if (!currentJobId) return\n"))
run("M4 job-id condition dropped", FIXED.replace(GUARD, "        if (analysisRunState !== 'running') return\n"))
run("M7 cleanup also resets isAnalyzing", FIXED.replace(CLEANUP, "        return () => {\n            controller.abort()\n            useAnalysisStore.setState({ isAnalyzing: false })\n        }\n"))
run("M1 cleanup removed", FIXED.replace(CLEANUP, ""))
