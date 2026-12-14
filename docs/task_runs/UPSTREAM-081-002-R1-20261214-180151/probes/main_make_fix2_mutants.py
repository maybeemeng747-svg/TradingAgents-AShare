"""Mutants on the fix2 component. Usage: make_fix2_mutants.py <fix2 component> <out dir>"""
import sys
from pathlib import Path

s = Path(sys.argv[1]).read_text(encoding="utf-8")
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
UNMOUNT = "    useEffect(() => () => {\n        recoveryAbortRef.current?.abort()\n    }, [])\n\n"
FINALLY = "        void recoverInterruptedJob(controller.signal).finally(() => {\n            if (recoveryAbortRef.current === controller) {\n                recoveryAbortRef.current = null\n            }\n        })\n"
REFSET = "        recoveryAbortRef.current = controller\n"
GUARD2 = "        if (mountRecoveryRanRef.current) return\n        mountRecoveryRanRef.current = true\n"
for name, old, new in [
    ("N1_unmount_effect_removed", UNMOUNT, ""),
    ("N2_finally_unconditional_clear", FINALLY, "        void recoverInterruptedJob(controller.signal).finally(() => {\n            recoveryAbortRef.current = null\n        })\n"),
    ("N3_effect_does_not_write_ref", REFSET, ""),
    ("N4_once_guard_back", "    useEffect(() => {\n        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n", "    const mountRecoveryRanRef = useRef(false)\n    useEffect(() => {\n" + GUARD2 + "        const { currentJobId, analysisRunState } = useAnalysisStore.getState()\n"),
]:
    assert s.count(old) == 1, name
    (out / f"{name}.tsx").write_text(s.replace(old, new), encoding="utf-8")
    print("mutant", name)
