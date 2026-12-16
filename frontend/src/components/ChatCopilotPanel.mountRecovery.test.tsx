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

// 挂载恢复的系统提示（“分析流中断，正在回查任务状态：…”）
function recoveryNotices(state: ReturnType<typeof useAnalysisStore.getState>) {
    return state.chatMessages.filter(m => m.role === 'system' && m.content.includes('分析流中断，正在回查任务状态'))
}

// 回查到任务已完成时推入的完成提示
function doneNotices(state: ReturnType<typeof useAnalysisStore.getState>) {
    return state.chatMessages.filter(m => m.role === 'assistant' && m.content.includes('分析完成（已从中断连接恢复）'))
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
        // [UPSTREAM-081-002-R2] 收口提示恰好一条：开发模式下被中止的第一次执行不该再收口一次
        expect(state.chatMessages.filter(m => m.role === 'assistant' && m.content.includes('任务状态已失效'))).toHaveLength(1)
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

    it('(f) StrictMode: persisted job already failed on the server -> exactly one failure notice and one recovery notice, recovery first', async () => {
        vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-failed', status: 'failed', error: '模型 API Key 无效' } as never)
        seedRun('job-failed')
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(useAnalysisStore.getState().isAnalyzing).toBe(false) })
        const state = useAnalysisStore.getState()
        expect(state.analysisRunState).toBe('failed')
        const failures = state.chatMessages.filter(m => m.role === 'assistant' && m.content.startsWith('分析失败：'))
        expect(failures).toHaveLength(1)
        expect(recoveryNotices(state)).toHaveLength(1)
        // 恢复提示排在收口提示之前：先告诉用户在回查，再说结果
        expect(state.chatMessages.indexOf(recoveryNotices(state)[0])).toBeLessThan(state.chatMessages.indexOf(failures[0]))
    })

    it('(g) StrictMode: job still running -> the recovery notice appears exactly once', async () => {
        vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-running', status: 'running' } as never)
        seedRun('job-running')
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        expect(state.isAnalyzing).toBe(true)
        expect(recoveryNotices(state)).toHaveLength(1)
        expect(recoveryNotices(state)[0].content).toBe('分析流中断，正在回查任务状态：job-running')
    })

    // 服务端的任务已完成：回查会取结果，再去取历史报告
    const JOB_DONE = {
        job_id: 'job-done',
        status: 'completed',
        decision: 'BUY',
        result: { symbol: '000001.SZ', trade_date: '2026-12-12', research_direction: '看多', action_label: '买入' },
    }

    function completedJobOnTheServer() {
        return vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-done', status: 'completed' } as never)
    }

    // 一个挂起的请求：等测试放行（给一个值）或让它失败
    function heldRequest() {
        let release!: (value: unknown) => void
        let reject!: (reason: unknown) => void
        const held = new Promise((resolve, rejectFn) => { release = resolve; reject = rejectFn })
        return { held, release, reject }
    }

    const LATER: [string, unknown][] = [
        ['resolves', { history: { reports: [] }, job: JOB_DONE }],
        ['rejects', new Error('HTTP error! status: 500')],
    ]

    it.each(LATER)('(h) unmount while the completed branch is still fetching the report history, which %s afterwards -> nothing is written as completed', async (outcome, value) => {
        completedJobOnTheServer()
        vi.spyOn(api, 'getJobResult').mockResolvedValue(JOB_DONE as never)
        const { held, release, reject } = heldRequest()
        const reportsSpy = vi.spyOn(api, 'getReports').mockImplementation(() => held as never)
        seedRun('job-done')
        const view = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(reportsSpy).toHaveBeenCalled() })
        view.unmount()
        await act(async () => { (outcome === 'rejects' ? reject : release)((value as { history?: unknown }).history) })
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        // 卸载只中止回查：运行态留给下次挂载续查，不补一条完成提示；取历史报告成功或失败都一样
        expect(state.analysisRunState).toBe('running')
        expect(state.isAnalyzing).toBe(true)
        expect(doneNotices(state)).toHaveLength(0)
    })

    it('(i) a late report-history failure of an abandoned run must not finish the run that replaced it', async () => {
        const statusSpy = completedJobOnTheServer()
        vi.spyOn(api, 'getJobResult').mockResolvedValue(JOB_DONE as never)
        const { held, reject } = heldRequest()
        vi.spyOn(api, 'getReports').mockImplementation(() => held as never)
        seedRun('job-done')
        const first = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(api.getReports).toHaveBeenCalled() })
        first.unmount()

        // 离开再回来，这时是另一个任务在跑
        statusSpy.mockResolvedValue({ job_id: 'job-new', status: 'running' } as never)
        seedRun('job-new')
        render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        expect(useAnalysisStore.getState().isAnalyzing).toBe(true)

        // 旧任务那次挂起的取历史报告这时才失败：不能把新任务收口
        await act(async () => { reject(new Error('HTTP error! status: 500')) })
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        expect(state.currentJobId).toBe('job-new')
        expect(state.analysisRunState).toBe('running')
        expect(state.isAnalyzing).toBe(true)
        expect(doneNotices(state)).toHaveLength(0)
    })

    it.each(LATER)('(j) 停止 during the report-history fetch, which %s afterwards -> the run stays stopped', async (outcome, value) => {
        completedJobOnTheServer()
        vi.spyOn(api, 'getJobResult').mockResolvedValue(JOB_DONE as never)
        const { held, release, reject } = heldRequest()
        const reportsSpy = vi.spyOn(api, 'getReports').mockImplementation(() => held as never)
        seedRun('job-done')
        const view = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(reportsSpy).toHaveBeenCalled() })
        const stop = stopButton(view)
        expect(stop).toBeDefined()
        await act(async () => { fireEvent.click(stop!) })
        expect(useAnalysisStore.getState().analysisRunState).toBe('failed')
        await act(async () => { (outcome === 'rejects' ? reject : release)((value as { history?: unknown }).history) })
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        expect(state.analysisRunState).toBe('failed')
        expect(state.isAnalyzing).toBe(false)
        expect(doneNotices(state)).toHaveLength(0)
    })

    it('(k) production build (no StrictMode): mount recovery still sends the notice, exactly once', async () => {
        vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-running', status: 'running' } as never)
        seedRun('job-running')
        render(<ChatCopilotPanel onSymbolDetected={() => {}} />)
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        expect(state.isAnalyzing).toBe(true)
        expect(recoveryNotices(state)).toHaveLength(1)
    })

    it('(l) the submit path still sends the recovery notice when it re-queries the job', async () => {
        vi.useFakeTimers()
        vi.spyOn(api, 'chatCompletion').mockResolvedValue(sseResponse([
            'event: job.created\ndata: {"job_id":"job-submitted","symbol":"000001.SZ"}\n\n',
        ]) as never)
        vi.spyOn(api, 'getJobStatus').mockResolvedValue({ job_id: 'job-submitted', status: 'running' } as never)
        await submitAndEnterRecovery(false)
        const notices = recoveryNotices(useAnalysisStore.getState())
        expect(notices).toHaveLength(1)
        expect(notices[0].content).toBe('分析流中断，正在回查任务状态：job-submitted')
    })

    it.each(LATER)('(m) unmount while the completed branch is still fetching the job result, which %s afterwards -> nothing is written as completed', async (outcome, value) => {
        completedJobOnTheServer()
        const { held, release, reject } = heldRequest()
        vi.spyOn(api, 'getJobResult').mockImplementation(() => held as never)
        // 这一步不该走到：真走到也不会发请求
        vi.spyOn(api, 'getReports').mockRejectedValue(new Error('must not be called after an unmount'))
        seedRun('job-done')
        const view = render(<StrictMode><ChatCopilotPanel onSymbolDetected={() => {}} /></StrictMode>)
        await waitFor(() => { expect(api.getJobResult).toHaveBeenCalled() })
        view.unmount()
        await act(async () => { (outcome === 'rejects' ? reject : release)((value as { job?: unknown }).job) })
        await act(async () => { for (let i = 0; i < 40; i++) await Promise.resolve() })
        const state = useAnalysisStore.getState()
        expect(state.analysisRunState).toBe('running')
        expect(state.isAnalyzing).toBe(true)
        expect(doneNotices(state)).toHaveLength(0)
        expect(api.getReports).not.toHaveBeenCalled()
    })
})
