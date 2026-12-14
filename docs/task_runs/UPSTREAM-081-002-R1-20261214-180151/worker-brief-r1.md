# 实现工派发说明 r1 —— UPSTREAM-081-002-R1 挂载恢复在 React StrictMode 下被打断

## 一、任务与范围

只改下面两处，别的一律不动：

- `frontend/src/components/ChatCopilotPanel.tsx`（挂载恢复的副作用）
- 新增 `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`

不要暂存、不要提交，不要改 `docs/`、别的源码或别的测试，不要运行 `git stash`、`git checkout`、`git reset`、`git clean`。`docs/TASKS.md` 与 `docs/task_runs/` 下的未提交改动是主会话的，不要碰。

vite 开发服务器直接服务工作树，用户的浏览器会热更新：组件文件一次改到位，不要留下语法错误的中间状态。

## 二、成因（主会话已查明并实测）

浏览器 localStorage 里残留着一次分析的“分析中”状态（`analysisRunState` 是 `running`，带着旧任务号）时，`ChatCopilotPanel` 挂载后会回查这个任务（`recoverInterruptedJob`）。现在有两个副作用：前一个只在卸载时执行 `recoveryAbortRef.current?.abort()`；后一个用 `mountRecoveryRanRef` 守卫、只执行一次。页面走 vite 开发版（`src/main.tsx` 开着 `React.StrictMode`，React 18.3.1），挂载副作用会被“执行、清理、再执行”一遍：清理把刚发出的回查中止，`recoverInterruptedJob` 在 `if (signal.aborted) return false` 处直接返回，`isAnalyzing` 仍是 true、状态仍是 running 并被持久化；再执行被守卫挡住。于是面板永远显示“分析中”，发送按钮被禁用。

## 三、改动一：组件

把下面这段（在 `recoverInterruptedJob` 定义之后，约第 327–348 行）原样替换。

当前代码：

```tsx
    // [UPSTREAM-081-002] 卸载时中止回查，避免离开页面后继续轮询。
    useEffect(() => () => {
        recoveryAbortRef.current?.abort()
    }, [])

    // [UPSTREAM-081-002] 刷新恢复：挂载时若存在仍在运行的 job，回查同一任务
    // 而不是让用户重新提交。running 态下 isAnalyzing=true 已阻止重复提交。
    const mountRecoveryRanRef = useRef(false)
    useEffect(() => {
        if (mountRecoveryRanRef.current) return
        mountRecoveryRanRef.current = true
        const { currentJobId, analysisRunState } = useAnalysisStore.getState()
        if (!currentJobId || analysisRunState !== 'running') return
        const controller = new AbortController()
        recoveryAbortRef.current = controller
        void recoverInterruptedJob(controller.signal).finally(() => {
            if (recoveryAbortRef.current === controller) {
                recoveryAbortRef.current = null
            }
        })
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])
```

改成：

```tsx
    // [UPSTREAM-081-002] 刷新恢复：挂载时若存在仍在运行的 job，回查同一任务
    // 而不是让用户重新提交。running 态下 isAnalyzing=true 已阻止重复提交。
    // [UPSTREAM-081-002-R1] 卸载时中止回查，避免离开页面后继续轮询。控制器与中止放在
    // 同一个副作用里：开发模式的 StrictMode 会把副作用执行、清理、再执行一遍，第二次
    // 执行要能重新发起回查，否则面板会一直停在“分析中”。
    useEffect(() => {
        const { currentJobId, analysisRunState } = useAnalysisStore.getState()
        if (!currentJobId || analysisRunState !== 'running') return
        const controller = new AbortController()
        recoveryAbortRef.current = controller
        void recoverInterruptedJob(controller.signal).finally(() => {
            if (recoveryAbortRef.current === controller) {
                recoveryAbortRef.current = null
            }
        })
        return () => {
            controller.abort()
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])
```

要点：`mountRecoveryRanRef` 整个去掉（声明也去掉），文件里不留对它的引用；`handleStop`、`handleSubmit` 对 `recoveryAbortRef` 的用法不变；`recoverInterruptedJob` 本身不改。

## 四、改动二：回归用例

新增 `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`。文件头照既有组件测试的写法：第一行 `// @vitest-environment jsdom`，第二行起是 `[UPSTREAM-081-002-R1]` 标注与一两句说明。至少三条用例：

- (a) `React.StrictMode` 包住真的 `ChatCopilotPanel`，预置 running 状态与任务号，让 `api.getJobStatus` 拒绝并抛 `new Error('job not found')`：挂载后 `isAnalyzing` 为 false、`analysisRunState` 为 `failed`，并且出现内容含“任务状态已失效”的 assistant 消息。这一条在改动前必须失败。
- (b) 预置状态不是 running（没有任务号）时挂载，`getJobStatus` 一次都不被调用。
- (c) 任务仍在运行（`getJobStatus` 返回 `{ status: 'running' }`）时用假计时器推进 3.5 秒，调用次数增加；然后卸载组件，再推进 10 秒，调用次数不再增加。

下面这份参考实现已在仓库外副本上实测：旧代码上 (a)、(c) 红、(b) 绿；加上第三节的修复后三条全绿。可以照抄，注释、变量名、用例描述可以调整，断言不能放松。

```tsx
// @vitest-environment jsdom
// [UPSTREAM-081-002-R1] 挂载恢复在 StrictMode 下的回归：浏览器残留 running 状态时，
// 面板挂载后必须能回查并收口，不能一直停在“分析中”。
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, waitFor } from '@testing-library/react'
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

describe('ChatCopilotPanel mount recovery under StrictMode', () => {
    beforeEach(() => {
        localStorage.clear()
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

    it('(b) nothing to recover when the persisted run is not running', async () => {
        const spy = vi.spyOn(api, 'getJobStatus')
        seedRun(null)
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
    })
})
```

修好之后的实测数字（供对照）：(a) `getJobStatus` 被调用 2 次（第一次被 StrictMode 的清理中止，第二次收口），(b) 0 次，(c) 挂载后 2 次、推进 3.5 秒后 3 次、卸载后再推进 10 秒仍是 3 次。

## 五、自检（都从仓库根目录出发）

1. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`，预期 3 加 14 共 17 条全过，退出码 0。
2. `cd frontend && npx tsc --noEmit`，预期退出码 0。如果出现与本次改动无关的既有报错，原样摘录报错，不要去修别的文件。
3. `git status --short`：除了 `docs/TASKS.md`、`docs/task_runs/` 和两个 `docs/reviews/session-archive-20261207-*.md`（都是主会话或用户其它会话的），只应出现上面两个前端路径。

不要跑全量测试，不要访问网络或真实模型接口（用例里 `api` 已打桩）。

## 六、返回内容

第一行写 `PASS`、`PARTIAL`、`BLOCKED`、`FAILED` 之一。然后列出：改了哪些文件；每条命令与退出码；vitest 的用例数；tsc 的结果；任何偏离本说明的地方与风险。返回内容是待核验的声明，主会话会自己重跑。
