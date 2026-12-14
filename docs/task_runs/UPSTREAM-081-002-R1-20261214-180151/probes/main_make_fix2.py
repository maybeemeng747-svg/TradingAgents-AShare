"""Fix variant (ii): keep HEAD's always-registered unmount cleanup, drop only the once-guard. Usage: make_fix2.py <HEAD component> <out>"""
import sys
from pathlib import Path

s = Path(sys.argv[1]).read_text(encoding="utf-8")
OLD = """    const mountRecoveryRanRef = useRef(false)
    useEffect(() => {
        if (mountRecoveryRanRef.current) return
        mountRecoveryRanRef.current = true
        const { currentJobId, analysisRunState } = useAnalysisStore.getState()
"""
NEW = """    // [UPSTREAM-081-002-R1] 这里不加“只执行一次”的守卫：开发模式的 StrictMode 会把副作用
    // 执行、清理、再执行一遍，上面的卸载清理会中止第一次发起的回查，第二次执行必须能重新
    // 发起，否则面板会一直停在“分析中”。
    useEffect(() => {
        const { currentJobId, analysisRunState } = useAnalysisStore.getState()
"""
assert s.count(OLD) == 1
Path(sys.argv[2]).write_text(s.replace(OLD, NEW), encoding="utf-8")
print("written", sys.argv[2])
