# 实现工派发说明 r1 —— UPSTREAM-081-002-R2（挂载恢复的三条建议级收尾：换两个前端文件）

## 一、要做的事：两次整体替换

1. `frontend/src/components/ChatCopilotPanel.tsx` ← `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/round1/ChatCopilotPanel.tsx.txt`
2. `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx` ← `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/round1/ChatCopilotPanel.mountRecovery.test.tsx.txt`

相对 HEAD 的变化（供你读 diff 时对照）：

- `ChatCopilotPanel.tsx`（`recoverInterruptedJob`）：恢复提示从进入函数时同步发，改成放在 `window.setTimeout(…, 0)` 里发，回调先看 `signal.aborted`（带三行注释）；已完成分支 `await api.getReports(...)` 之后加 `if (signal.aborted) return false`（带一行注释）。其余不动，状态机的收口规则没有改。
- 测试文件：加一个辅助函数 `recoveryNotices`；(a) 里“任务状态已失效”的收口提示从“存在”改成“恰好一条”；文件末尾加 (f)、(g)、(h) 三条。原有七条用例的其它断言不变。

## 二、自检

1. `shasum -a 256` 两个文件，与 `round1/target-sha256.txt` 逐行一致（清单用裸文件名）。
2. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`：末行 `Tests  24 passed (24)`（主会话在副本里改动前是 21、改动后是 24）。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `cd frontend && npx tsc --noEmit`：无输出、退出码 0。
4. `cd frontend && npx vitest run`：末行 `Tests  234 passed (234)`（主会话在副本里是这个数）。
5. `git diff --check` 无输出。
6. `git status --short`：`docs/` 之外只有两个路径（都是 ` M`）。

## 三、约束

只做这两次复制；不手改任何文件；不运行其它脚本（`npm install`、build、lint 之类都不要跑）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑 Python 测试（这张卡没有）；不访问网络（vitest 与 tsc 都只读本地文件）；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、两条 vitest 与 tsc 的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
