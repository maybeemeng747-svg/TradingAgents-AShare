"""Round-2 independent-review mutation driver. Runs only inside the out-of-tree copy.
usage: review_mutants_r2.py <work-dir> <final-component-source>"""
import re, subprocess, sys
from pathlib import Path

work = Path(sys.argv[1])
fixed_src = Path(sys.argv[2]).read_text(encoding="utf-8")
COMP = "src/components/ChatCopilotPanel.tsx"
GATE = ["src/components/ChatCopilotPanel.mountRecovery.test.tsx", "src/utils/jobLifecycle.test.ts"]
PROBE = "src/components/zzReviewProbe.test.tsx"
front = work / "frontend"

UNMOUNT = ("    // [UPSTREAM-081-002] 卸载时中止回查，避免离开页面后继续轮询。\n"
           "    useEffect(() => () => {\n        recoveryAbortRef.current?.abort()\n    }, [])\n")
MOUNT_HEAD = "    useEffect(() => {\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n"
GUARD = "        if (!currentJobId || analysisRunState !== 'running') return\n"
ASSIGN = "        recoveryAbortRef.current = controller\n"
CALL = ("        void recoverInterruptedJob(controller.signal).finally(() => {\n"
        "            if (recoveryAbortRef.current === controller) {\n"
        "                recoveryAbortRef.current = null\n            }\n        })\n")
CLEAR = "            if (recoveryAbortRef.current === controller) {\n                recoveryAbortRef.current = null\n            }\n"
DEPS = "        // eslint-disable-next-line react-hooks/exhaustive-deps\n    }, [])\n"
ABORT_CHECK = "                const status = await api.getJobStatus(currentJobId)\n                if (signal.aborted) return false\n"
CATCH_CHECK = "            } catch (error) {\n                if (signal.aborted) return false\n"
MOUNT_BLOCK = MOUNT_HEAD + GUARD + "        const controller = new AbortController()\n" + ASSIGN + CALL + DEPS
for frag in (UNMOUNT, MOUNT_HEAD, GUARD, ASSIGN, CALL, CLEAR, DEPS, ABORT_CHECK, CATCH_CHECK, MOUNT_BLOCK):
    assert fixed_src.count(frag) == 1, frag[:70]

def rep(s, old, new):
    assert s.count(old) == 1, old[:70]
    return s.replace(old, new)

def unmount(body, deps=None):
    tail = "    }, [])\n" if deps is None else "    }, [" + deps + "])\n"
    return "    useEffect(() => () => {\n" + body + tail

MUTANTS = {
  "X1  unmount effect removed": rep(fixed_src, UNMOUNT, ""),
  "X1b unmount effect aborts the wrong ref": rep(fixed_src, UNMOUNT, unmount("        abortControllerRef.current?.abort()\n")),
  "X2  once-guard reintroduced": rep(fixed_src, MOUNT_HEAD, "    const ranRef = useRef(false)\n    useEffect(() => {\n        if (ranRef.current) return\n        ranRef.current = true\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n"),
  "X3  run-state condition dropped": rep(fixed_src, GUARD, "        void analysisRunState\n        if (!currentJobId) return\n"),
  "X4  job-id condition dropped": rep(fixed_src, GUARD, "        void currentJobId\n        if (analysisRunState !== 'running') return\n"),
  "X5  unmount abort moved into mount effect (after early return, via ref)": rep(fixed_src, UNMOUNT, "").replace(CALL, CALL + "        return () => {\n            recoveryAbortRef.current?.abort()\n        }\n"),
  "X6  unmount effect also resets isAnalyzing": rep(fixed_src, UNMOUNT, unmount("        recoveryAbortRef.current?.abort()\n        useAnalysisStore.setState({ isAnalyzing: false })\n")),
  "X7  finally (ref clearing) dropped": rep(fixed_src, CALL, "        void recoverInterruptedJob(controller.signal)\n"),
  "X8  recovery never called": rep(fixed_src, CALL, "        void Promise.resolve(false)\n"),
  "X9  finally clears the ref unconditionally": rep(fixed_src, CLEAR, "            recoveryAbortRef.current = null\n"),
  "X10 recovery bound to an unrelated signal": rep(fixed_src, "recoverInterruptedJob(controller.signal).finally", "recoverInterruptedJob(new AbortController().signal).finally"),
  "X11 guard also blocks while the ref is occupied": rep(fixed_src, GUARD, "        if (!currentJobId || analysisRunState !== 'running' || recoveryAbortRef.current) return\n"),
  "X12 unmount effect also fails the run": rep(fixed_src, UNMOUNT, unmount("        recoveryAbortRef.current?.abort()\n        finalizeFailedRun('unmounted')\n")),
  "X13 mount effect deps [isAnalyzing]": rep(fixed_src, DEPS, "    }, [isAnalyzing])\n"),
  "X14 (unchanged code) abort check after getJobStatus removed": rep(fixed_src, ABORT_CHECK, "                const status = await api.getJobStatus(currentJobId)\n"),
  "X15 (unchanged code) abort check in catch removed": rep(fixed_src, CATCH_CHECK, "            } catch (error) {\n"),
  "X16 ref assigned only after the call returns": rep(fixed_src, ASSIGN + CALL, CALL + ASSIGN),
  "X17 ref never assigned in the mount effect": rep(fixed_src, ASSIGN + CALL, CALL),
  "X18 unmount abort on next macrotask": rep(fixed_src, UNMOUNT, unmount("        window.setTimeout(() => recoveryAbortRef.current?.abort(), 0)\n")),
  "Z1  unmount effect declared after the mount effect": rep(fixed_src, UNMOUNT, "").replace(MOUNT_BLOCK, MOUNT_BLOCK + "\n" + UNMOUNT),
  "Z2  unmount effect also clears the ref": rep(fixed_src, UNMOUNT, unmount("        recoveryAbortRef.current?.abort()\n        recoveryAbortRef.current = null\n")),
  "Z3  unmount effect deps [chatMessages]": rep(fixed_src, UNMOUNT, unmount("        recoveryAbortRef.current?.abort()\n", "chatMessages")),
  "Z4  mount effect skips when the job id is unchanged": rep(fixed_src, MOUNT_HEAD, "    const lastJobRef = useRef<string | null>(null)\n    useEffect(() => {\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n        if (lastJobRef.current === currentJobId) return\n        lastJobRef.current = currentJobId\n"),
}

def vitest(files):
    p = subprocess.run(["npx", "vitest", "run", *files, "--reporter=verbose"], cwd=front, capture_output=True, text=True)
    out = p.stdout + p.stderr
    red = sorted(set(m.group(1) for m in re.finditer(r"^\s*×\s+\S+\s+>\s.+?>\s+(\S+)", out, flags=re.M)))
    m = re.search(r"Tests\s+(?:(\d+) failed \| )?(\d+) passed", out)
    return p.returncode, red, (m.group(0).strip() if m else out[-160:])

def tsc():
    p = subprocess.run(["npx", "tsc", "--noEmit"], cwd=front, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip().splitlines()[:2]

def run(label, src, is_base=False):
    assert "[[]]" not in src, label + ": malformed deps"
    assert is_base or src != fixed_src, label + ": no-op mutant"
    changed = [i + 1 for i, (a, b) in enumerate(zip(fixed_src.splitlines() + [""] * 40, src.splitlines() + [""] * 40)) if a != b]
    (front / COMP).write_text(src, encoding="utf-8")
    t = tsc()
    g = vitest(GATE)
    pr = vitest([PROBE])
    print(f"{label:<66} {'ok' if t[0]==0 else 'ERR '+str(t[1]):<9} {'RED' if g[0] else 'GREEN':<6} gate-red={','.join(g[1]) or '-':<12} probes-failing={','.join(pr[1]) or '-'} [{g[2]}] lines~{changed[:1]}..{changed[-1:]}")

print(f"{'mutant':<66} {'tsc':<9} {'gate':<6} gate-red       probes-failing")
run("BASE final component", fixed_src, is_base=True)
for label, src in MUTANTS.items():
    run(label, src)
(front / COMP).write_text(fixed_src, encoding="utf-8")
