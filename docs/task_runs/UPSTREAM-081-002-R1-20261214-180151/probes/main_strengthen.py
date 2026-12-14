"""Build the strengthened test file from the worker's version. Usage: strengthen.py <in test.tsx> <out test.tsx>"""
import sys
from pathlib import Path

s = Path(sys.argv[1]).read_text(encoding="utf-8")
OLD_B = """    it('(b) nothing to recover when the persisted run is not running', async () => {
        const spy = vi.spyOn(api, 'getJobStatus')
        seedRun(null)
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 50)) })
        expect(spy).not.toHaveBeenCalled()
    })
"""
NEW_B = """    it('(b1) nothing to recover when there is no job id', async () => {
        const spy = vi.spyOn(api, 'getJobStatus')
        seedRun(null)
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 50)) })
        expect(spy).not.toHaveBeenCalled()
    })

    it('(b2) nothing to recover when the persisted run has already ended', async () => {
        const spy = vi.spyOn(api, 'getJobStatus')
        useAnalysisStore.setState({
            currentJobId: 'job-ended',
            analysisRunState: 'failed',
            isAnalyzing: false,
            analysisRunError: null,
            analysisOvertimeNotice: null,
        })
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 50)) })
        expect(spy).not.toHaveBeenCalled()
        expect(useAnalysisStore.getState().isAnalyzing).toBe(false)
    })

    it('(b3) nothing to recover when the state says running but no job id is stored', async () => {
        const spy = vi.spyOn(api, 'getJobStatus')
        useAnalysisStore.setState({
            currentJobId: null,
            analysisRunState: 'running',
            isAnalyzing: true,
            analysisRunError: null,
            analysisOvertimeNotice: null,
        })
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 50)) })
        expect(spy).not.toHaveBeenCalled()
    })
"""
OLD_C = """        expect(spy.mock.calls.length).toBe(afterOnePoll)
    })
"""
NEW_C = """        expect(spy.mock.calls.length).toBe(afterOnePoll)
        // 卸载只中止轮询，不把仍在运行的任务判成失败：状态留给下次挂载续查
        const state = useAnalysisStore.getState()
        expect(state.isAnalyzing).toBe(true)
        expect(state.analysisRunState).toBe('running')
        expect(state.currentJobId).toBe('job-running')
    })
"""
assert s.count(OLD_B) == 1 and s.count(OLD_C) == 1
Path(sys.argv[2]).write_text(s.replace(OLD_B, NEW_B).replace(OLD_C, NEW_C), encoding="utf-8")
print("written", sys.argv[2])
