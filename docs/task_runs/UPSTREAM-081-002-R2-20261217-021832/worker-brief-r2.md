# 实现工派发说明 r2 —— UPSTREAM-081-002-R2 返工（只换两个前端文件）

## 一、要做的事：两次整体替换

1. `frontend/src/components/ChatCopilotPanel.tsx` ← `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/round2/ChatCopilotPanel.tsx.txt`
2. `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx` ← `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/round2/ChatCopilotPanel.mountRecovery.test.tsx.txt`

相对第 1 轮（现在工作树里的版本）的变化，供你读 diff 时对照：

- `ChatCopilotPanel.tsx`：
  - 恢复提示不再放进 `window.setTimeout`，改回进入 `recoverInterruptedJob` 时同步发，但多了一个参数 `notify = true`，只有 `notify` 为真才发（带三行注释）。
  - 组件里多一个 `const recoveryNotifiedRef = useRef(false)`（在 `recoveryAbortRef` 那一行之后）。
  - 挂载副作用里调用 `recoverInterruptedJob` 之前多两行：`const notify = !recoveryNotifiedRef.current`、`recoveryNotifiedRef.current = true`，调用时把 `notify` 传进去（带一行注释）。
  - 已完成分支里 `await api.getReports(symbol, 0, 10)` 之后仍有一处 `if (signal.aborted) return false`（带一行注释）；它的 `catch` 里也多了一处同样的判断（带两行注释）。
- 测试文件：10 条变 18 条。新增辅助函数 `doneNotices`、常量 `JOB_DONE`、`LATER`，辅助函数 `completedJobOnTheServer`、`heldRequest`；(f) 多一句“恢复提示排在失败提示之前”的断言；(g) 不再用假定时器、不再断言“此刻为 0 条”；(h) 变成成功与失败两种；(i) 新增：卸载后重新挂载并跑新任务，旧任务迟到的取历史报告失败不能把新任务收口；(j) 新增：取历史报告挂起时点“停止”，之后成功或失败都保持已停止；(k) 新增：不带 StrictMode 时恢复提示恰好一条；(l) 新增：提交路径回查时仍发恢复提示；(m) 新增：取任务结果挂起时卸载，成功或失败都不写完成。R1 的七条用例除 (a) 收紧外没有改。

## 二、自检（按这个顺序）

1. 两次复制之后 `shasum -a 256` 两个文件，与 `round2/target-sha256.txt` 逐行一致（清单用裸文件名）。
2. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`：`Tests  32 passed (32)`（主会话在副本里三次都是 32）。把含 `Tests` 的那一行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `cd frontend && npx tsc --noEmit`：无输出、退出码 0。
4. `cd frontend && npx vitest run`：`Tests  242 passed (242)`（主会话在副本里是这个数）。
5. `git diff --check` 无输出。
6. `git status --short`：`docs/` 之外只有两个路径（都是 ` M`）。

## 三、约束

只做这两次复制；不手改任何文件；不运行其它脚本（`npm install`、build、lint 之类都不要跑）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑 Python 测试（这张卡没有）；不访问网络（vitest 与 tsc 都只读本地文件）；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、两条 vitest 与 tsc 的结果行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
