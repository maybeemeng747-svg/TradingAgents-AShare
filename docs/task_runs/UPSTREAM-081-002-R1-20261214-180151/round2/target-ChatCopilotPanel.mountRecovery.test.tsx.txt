// @vitest-environment jsdom
// [UPSTREAM-081-002-R1] 挂载恢复在 StrictMode 下的回归：浏览器残留 running 状态时，
// 面板挂载后必须能回查并收口，不能一直停在“分析中”。
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'

import ChatCopilotPanel from '@/components/ChatCopilotPanel'
import { api } from '@/services/api'
import { useAnalysisStore } from '@/stores/analysisStore'

function seedRun(jobId: string | null) {
    useAnalysisStore.setState({
        currentJobId: jobId,
        analysisRunState: jobId ? 'running' : 'idle',
        isAnalyzing: Boolean(jobId),
        analysisRunError: null,
        analysisOvertimeNotice: null,
    })
}

// 提交路径：接口返回一段没有终态事件的流，流结束后组件会回查同一个任务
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
    beforeEach(() => {
        localStorage.clear()
        useAnalysisStore.getState().clearSession()
        // jsdom 没有实现 Element.scrollTo，组件在消息变化时会调用它
        Object.defineProperty(Element.prototype, 'scrollTo', { value: vi.fn(), configurable: true, writable: true })
    })
    afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers() })

    it('(a) persisted running job that no longer exists -> run ends and the panel is usable', async () => {
        const spy = vi.spyOn(api, 'getJobStatus').mockRejectedValue(new Error('job not found'))
        seedRun('job-404')
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(useAnalysisStore.getState().isAnalyzing).toBe(false) })
        const state = useAnalysisStore.getState()
        expect(state.analysisRunState).toBe('failed')
        expect(state.chatMessages.some(m => m.role === 'assistant' && m.content.includes('任务状态已失效'))).toBe(true)
        expect(spy).toHaveBeenCalled()
    })

    it('(b1) nothing to recover when there is no job id', async () => {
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

    it('(c) unmount while a job is still running stops the polling', async () => {
        vi.useFakeTimers()
        const spy = vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-running', status: 'running' } as never)
        seedRun('job-running')
        const view = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { await Promise.resolve(); await Promise.resolve() })
        const afterMount = spy.mock.calls.length
        await act(async () => { await vi.advanceTimersByTimeAsync(3500) })
        const afterOnePoll = spy.mock.calls.length
        expect(afterOnePoll).toBeGreaterThan(afterMount)
        view.unmount()
        await act(async () => { await vi.advanceTimersByTimeAsync(10000) })
        expect(spy.mock.calls.length).toBe(afterOnePoll)
        // 卸载只中止轮询，不把仍在运行的任务判成失败：状态留给下次挂载续查
        const state = useAnalysisStore.getState()
        expect(state.isAnalyzing).toBe(true)
        expect(state.analysisRunState).toBe('running')
        expect(state.currentJobId).toBe('job-running')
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
            'event: job.created\ndata: {"job_id":"job-submitted","symbol":"000001.SZ"}\n\n',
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
