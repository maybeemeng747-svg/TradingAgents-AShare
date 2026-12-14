"""Independent-review mutation driver. Runs only inside the out-of-tree copy.
usage: review_mutants.py <work-dir> <fixed-component-source>"""
import re, shutil, subprocess, sys
from pathlib import Path

work = Path(sys.argv[1])
fixed_src = Path(sys.argv[2]).read_text(encoding="utf-8")
COMP = "src/components/ChatCopilotPanel.tsx"
GATE = ["src/components/ChatCopilotPanel.mountRecovery.test.tsx", "src/utils/jobLifecycle.test.ts"]
PROBE = "src/components/zzReviewProbe.test.tsx"
front = work / "frontend"

CLEANUP = "        return () => {\n            controller.abort()\n        }\n"
CALL = ("        void recoverInterruptedJob(controller.signal).finally(() => {\n"
        "            if (recoveryAbortRef.current === controller) {\n"
        "                recoveryAbortRef.current = null\n            }\n        })\n")
CLEAR = "            if (recoveryAbortRef.current === controller) {\n                recoveryAbortRef.current = null\n            }\n"
GUARD = "        if (!currentJobId || analysisRunState !== 'running') return\n"
EFFECT = "    useEffect(() => {\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n"
DEPS = "        // eslint-disable-next-line react-hooks/exhaustive-deps\n    }, [])\n"
ABORT_CHECK = "                const status = await api.getJobStatus(currentJobId)\n                if (signal.aborted) return false\n"
for frag in (CLEANUP, CALL, CLEAR, GUARD, EFFECT, DEPS, ABORT_CHECK):
    assert fixed_src.count(frag) == 1, frag[:60]

def rep(s, old, new):
    assert s.count(old) == 1, old[:60]
    return s.replace(old, new)

MUTANTS = {
  "X1 cleanup removed": rep(fixed_src, CLEANUP, ""),
  "X2 once-guard reintroduced": rep(fixed_src, EFFECT, "    const ranRef = useRef(false)\n" + rep(EFFECT, "    useEffect(() => {\n", "    useEffect(() => {\n        if (ranRef.current) return\n        ranRef.current = true\n")),
  "X3 run-state condition dropped": rep(fixed_src, GUARD, "        void analysisRunState\n        if (!currentJobId) return\n"),
  "X4 job-id condition dropped": rep(fixed_src, GUARD, "        void currentJobId\n        if (analysisRunState !== 'running') return\n"),
  "X5 cleanup aborts through the ref": rep(fixed_src, CLEANUP, "        return () => {\n            recoveryAbortRef.current?.abort()\n        }\n"),
  "X6 cleanup also resets isAnalyzing": rep(fixed_src, CLEANUP, "        return () => {\n            controller.abort()\n            useAnalysisStore.setState({ isAnalyzing: false })\n        }\n"),
  "X7 finally (ref clearing) dropped": rep(fixed_src, CALL, "        void recoverInterruptedJob(controller.signal)\n"),
  "X8 recovery never called": rep(fixed_src, CALL, "        void Promise.resolve(false)\n"),
  "X9 finally clears the ref unconditionally": rep(fixed_src, CLEAR, "            recoveryAbortRef.current = null\n"),
  "X10 recovery bound to an unrelated signal": rep(fixed_src, "recoverInterruptedJob(controller.signal).finally", "recoverInterruptedJob(new AbortController().signal).finally"),
  "X11 guard also blocks while the ref is occupied": rep(fixed_src, GUARD, "        if (!currentJobId || analysisRunState !== 'running' || recoveryAbortRef.current) return\n"),
  "X12 cleanup also fails the run": rep(fixed_src, CLEANUP, "        return () => {\n            controller.abort()\n            finalizeFailedRun('unmounted')\n        }\n"),
  "X13 deps [isAnalyzing]": rep(fixed_src, DEPS, "    }, [isAnalyzing])\n"),
  "X14 (unchanged code) abort check after getJobStatus removed": rep(fixed_src, ABORT_CHECK, "                const status = await api.getJobStatus(currentJobId)\n"),
  "X15 (unchanged code) abort check in catch removed": rep(fixed_src, "            } catch (error) {\n                if (signal.aborted) return false\n", "            } catch (error) {\n"),
  "X17 ref never assigned in the mount effect": rep(fixed_src, "        recoveryAbortRef.current = controller\n" + CALL, CALL),
  "X18 cleanup aborts on next macrotask": rep(fixed_src, CLEANUP, "        return () => {\n            window.setTimeout(() => controller.abort(), 0)\n        }\n"),
  "X16 ref assigned only after the call returns": rep(fixed_src, "        recoveryAbortRef.current = controller\n" + CALL, CALL + "        recoveryAbortRef.current = controller\n"),
}

def vitest(files):
    p = subprocess.run(["npx", "vitest", "run", *files, "--reporter=verbose"], cwd=front, capture_output=True, text=True)
    out = p.stdout + p.stderr
    red = sorted(set(re.findall(r"^\s*×\s+\S+\s+>\s.+?>\s+(\S+)", out, flags=re.M)))
    m = re.search(r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", out)
    return p.returncode, red, (m.group(0).strip() if m else out[-160:])

def tsc():
    p = subprocess.run(["npx", "tsc", "--noEmit"], cwd=front, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip().splitlines()[:2]

print(f"{'mutant':<62} {'tsc':<4} {'gate':<9} red-in-gate      probes-failing")
def run(label, src):
    (front / COMP).write_text(src, encoding="utf-8")
    t = tsc()
    g = vitest(GATE)
    pr = vitest([PROBE])
    probes = ",".join(x.split(" ")[0] for x in pr[1])
    print(f"{label:<62} {'ok' if t[0]==0 else 'ERR':<4} {'RED' if g[0] else 'GREEN':<9} {','.join(g[1]):<16} {probes}  [{g[2]}]")

run("BASE fixed component", fixed_src)
for label, src in MUTANTS.items():
    run(label, src)
(front / COMP).write_text(fixed_src, encoding="utf-8")
