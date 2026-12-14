# 实现工派发说明 r2 —— 第 1 轮独立复审 FAIL 之后的返工

## 一、为什么返工

第 1 轮独立复审判 FAIL（P1=1、P2=1、P3=2），两条阻断级都是 r1 派发说明（也就是任务卡原先的实现要点）的问题，不是实现工的偏差：

- P1：按 r1 的修法把两个副作用合并、在挂载副作用自己的清理函数里中止之后，没有残留 running 状态时挂载副作用提前返回，清理函数根本不注册；而被删掉的独立卸载副作用原本中止的是 `recoveryAbortRef.current`——提交分析期间它指向 `handleSubmit` 的回查控制器。于是离开页面后，提交路径的回查继续轮询，是相对改动前的回归。
- P2：没有用例覆盖“挂载回查进行中点停止”。让停止生效的两处（把控制器记入 ref、`finally` 里的同一性判断）各改坏一行，原有用例仍是绿的。

## 二、要做的事

两个文件都是整体替换。目标内容已由主会话在仓库外副本上逐字验证过：21 条门禁用例全绿，复审员的 20 条探针全绿，四个针对性变异全部变红。

1. 把 `frontend/src/components/ChatCopilotPanel.tsx` 的内容整体替换为 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/round2/target-ChatCopilotPanel.tsx.txt` 的内容。相对改动前，它只去掉了 `mountRecoveryRanRef` 的声明与两行守卫、加了三行注释；原来那个始终注册的卸载副作用原样保留。一次写到位（vite 会热更新到用户的页面）。
2. 把 `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx` 的内容整体替换为 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/round2/target-ChatCopilotPanel.mountRecovery.test.tsx.txt` 的内容。它在原有五条之外新增两条用例与三个辅助函数，`beforeEach` 里加了 `clearSession()`：
   - (d) StrictMode 下挂载回查进行中点“停止”，运行状态变 failed，之后不再调用 `getJobStatus`。
   - (e) 不加 StrictMode、没有残留状态：提交一次分析，接口返回一段没有终态事件的流，任务仍在运行；回查进行中卸载组件，之后不再调用 `getJobStatus`。

## 三、自检（都从仓库根目录出发）

1. `shasum -a 256 frontend/src/components/ChatCopilotPanel.tsx frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`，与 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/round2/target-sha256.txt` 一致。
2. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`，预期 7 加 14 共 21 条全过，退出码 0。
3. `cd frontend && npx tsc --noEmit`，预期退出码 0。
4. `git status --short`：前端只应有这两个路径。

## 四、约束

同 r1：只改这两个前端路径；不暂存、不提交，不改 `docs/` 或别的文件，不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试，不访问网络或真实模型接口。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、用例数。返回是待核验的声明。
