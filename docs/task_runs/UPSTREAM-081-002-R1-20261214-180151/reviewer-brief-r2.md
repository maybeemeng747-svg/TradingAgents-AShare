# 独立复审派发说明 r2 —— UPSTREAM-081-002-R1（第 2 轮，也是规则允许的最后一轮）

## 一、第 1 轮结论与本轮对象

第 1 轮判 FAIL（一条 P1、一条 P2、两条 P3），报告在 `docs/reviews/UPSTREAM-081-002-R1-20261214-r1-independent-review.md`。本轮请对**相对 HEAD（`c80005e`）的完整 diff** 重新下结论，不只是看增量：

- `frontend/src/components/ChatCopilotPanel.tsx`
- `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`（新文件）

任务卡 `docs/TASKS.md` 里 `### UPSTREAM-081-002-R1:` 的“实现要点 1”“验收方式”已按第 1 轮结论更正，并加了一条“复审记录”；工作树里它只有状态行与这几处未提交。

## 二、相对第 1 轮改了什么（供定位，不是证据）

- 组件：改成相对 HEAD 只删三行、加三行注释——原来那个始终注册的卸载副作用（卸载时 `recoveryAbortRef.current?.abort()`）原样保留；只去掉挂载回查副作用里的 `mountRecoveryRanRef` 守卫；挂载副作用不再自带清理函数。第 1 轮的 P1（卸载不再中止提交路径的回查）按这个方向修。
- 用例：新增 (d) StrictMode 下挂载回查进行中点“停止”，运行状态变 failed，之后不再调用 `getJobStatus`；(e) 不加 StrictMode、没有残留状态，提交后流无终态结束、任务仍在运行，回查进行中卸载，之后不再调用 `getJobStatus`。为此加了 `sseResponse`、`submitAndEnterRecovery`、`stopButton` 三个辅助函数，`beforeEach` 里加了 `clearSession()`。第 1 轮的 P2 按 (d) 补。
- 两条 P3 没有改：StrictMode 下系统提示出现两次（建议级，去重要动 `recoverInterruptedJob` 里提示的时机）；`getReports` 之后缺 `signal.aborted` 判断（改动前就如此，卡禁止改这段）。

## 三、你自己要重跑的门禁

1. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`（主会话跑出来是 7 加 14 共 21 条）
2. `cd frontend && npx tsc --noEmit`（注意第 1 轮你指出过它不检查测试文件，测试文件请照你上轮的办法单独查）

## 四、必须做的检查

1. 第 1 轮的四条发现逐条核对：P1、P2 是否真的修掉；两条 P3 的现状是否与“未改”的说法一致。
2. 你第 1 轮留下的 20 条探针与 18 个变异，请在最终代码上全部重跑；每个变异先过 tsc。
3. 新用例是否真的盖住第 1 轮的两个缺口：去掉卸载副作用、`finally` 无条件清 ref（你的 X9）、挂载副作用不写 ref（你的 X17）——各自应让哪条用例变红，请自己跑出来。
4. 完整 diff 相对改动前有没有新的行为变化：StrictMode 序列、真正卸载、与 `handleSubmit`/`handleStop` 的交互、生产构建下的挂载路径。
5. 主会话的说明不是证据。

## 五、约束

同一轮：只读；实验只在 `mktemp -d` 的临时副本里做（工作树里的组件文件一改，vite 就会热更新到用户正在用的页面）；不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量 vitest；不运行 `scripts/auto_dev_loop.sh`、`codex review`。

## 六、报告格式

同一轮：第一行只写 PASS、FAIL、UNKNOWN 之一；门禁、发现、未覆盖三节；除发现行的行首标签外，任何位置都不要出现方括号级别标签，非发现行不要以级别开头。你的任务是找失败，不是找批准。
