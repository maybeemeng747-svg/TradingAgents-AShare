"""Build test v2 = current repo test file + helpers + cases (d) and (e). Usage: make_test_v2.py <in> <out>"""
import sys
from pathlib import Path

s = Path(sys.argv[1]).read_text(encoding="utf-8")

def rep(s, old, new):
    assert s.count(old) == 1, old[:60]
    return s.replace(old, new)

s = rep(s, "import { act, cleanup, render, waitFor } from '@testing-library/react'\n",
        "import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react'\n")
s = rep(s, "describe('ChatCopilotPanel mount recovery under StrictMode', () => {\n",
        """// 提交路径：接口返回一段没有终态事件的流，流结束后组件会回查同一个任务
function sseResponse(blocks: string[]) {
    const encoder = new TextEncoder()
    const stream = new ReadableStream<Uint8Array>({
        start(controller) {
            for (const block of blocks) controller.enqueue(encoder.encode(block))
            controller.close()
        },
    })
    return { body: { getReader: () => stream.getReader() } }
}

async function submitAndEnterRecovery(strict: boolean) {
    const panel = <ChatCopilotPanel onSymbolDetected={() => {}} />
    const view = render(strict ? <StrictMode>{panel}</StrictMode> : panel)
    fireEvent.change(view.container.querySelector('input')!, { target: { value: '分析平安银行' } })
    await act(async () => { fireEvent.submit(view.container.querySelector('form')!) })
    for (let i = 0; i < 40; i++) await act(async () => { await Promise.resolve() })
    return view
}

function stopButton(view: { container: HTMLElement }) {
    return [...view.container.querySelectorAll('button')].find(button => button.textContent?.trim() === '停止')
}

describe('ChatCopilotPanel mount recovery under StrictMode', () => {
""")
s = rep(s, "        localStorage.clear()\n        // jsdom 没有实现 Element.scrollTo",
        "        localStorage.clear()\n        useAnalysisStore.getState().clearSession()\n        // jsdom 没有实现 Element.scrollTo")
s = rep(s, """        expect(state.currentJobId).toBe('job-running')
    })
})
""", """        expect(state.currentJobId).toBe('job-running')
    })

    it('(d) StrictMode: 停止 during mount-recovery polling stops the polling for good', async () => {
        vi.useFakeTimers()
        const spy = vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-running', status: 'running' } as never)
        seedRun('job-running')
        const view = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await Promise.resolve(); await Promise.resolve() })
        await act(async () => { await vi.advanceTimersByTimeAsync(3500) })
        const beforeStop = spy.mock.calls.length
        expect(beforeStop).toBeGreaterThan(0)
        const stop = stopButton(view)
        expect(stop).toBeDefined()
        await act(async () => { fireEvent.click(stop!) })
        const stopped = useAnalysisStore.getState()
        expect(stopped.isAnalyzing).toBe(false)
        expect(stopped.analysisRunState).toBe('failed')
        await act(async () => { await vi.advanceTimersByTimeAsync(10000) })
        expect(spy.mock.calls.length).toBe(beforeStop)
    })

    it('(e) leaving the page while the submit path is re-querying a running job stops the polling', async () => {
        vi.useFakeTimers()
        vi.spyOn(api, 'chatCompletion').mockResolvedValue(sseResponse([
            'event: job.created\\ndata: {"job_id":"job-submitted","symbol":"000001.SZ"}\\n\\n',
        ]) as never)
        const spy = vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-submitted', status: 'running' } as never)
        const view = await submitAndEnterRecovery(false)
        const afterSubmit = spy.mock.calls.length
        expect(afterSubmit).toBe(1)
        await act(async () => { await vi.advanceTimersByTimeAsync(3500) })
        const beforeUnmount = spy.mock.calls.length
        expect(beforeUnmount).toBeGreaterThan(afterSubmit)
        view.unmount()
        await act(async () => { await vi.advanceTimersByTimeAsync(30000) })
        expect(spy.mock.calls.length).toBe(beforeUnmount)
    })
})
""")
Path(sys.argv[2]).write_text(s, encoding="utf-8")
print("written", sys.argv[2])
