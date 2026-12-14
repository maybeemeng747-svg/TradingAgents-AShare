# 独立复审派发说明 r1 —— UPSTREAM-081-002-R1

## 一、任务与复审范围

- 任务卡：`docs/TASKS.md` 里 `### UPSTREAM-081-002-R1:`（P1）。卡的内容已随提交 `c80005e` 入库，工作树里只有它的状态行被改成 in_progress。
- 复审对象：工作树里相对 HEAD（`c80005e`）未提交的两个路径：
  - `frontend/src/components/ChatCopilotPanel.tsx`
  - `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`（新文件、未跟踪）
- 不在复审范围、但 `git status` 里会看到的：`docs/TASKS.md` 的状态行、`docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/`（本任务档案）、两个 `docs/reviews/session-archive-20261207-*.md`（用户其它会话留下的）。

## 二、背景（供定位，不是证据）

用户在 TA 网页上遇到“智能分析”面板一直显示“分析中”、发送按钮被禁用、刷新无效。主会话查到的成因：浏览器 localStorage 里残留着一次分析的“分析中”状态，面板挂载时回查旧任务；页面走 vite 开发版（`React.StrictMode`，React 18.3.1），挂载副作用被“执行、清理、再执行”一遍，旧写法里清理中止了另一个副作用刚发起的回查、再执行又被 ref 守卫挡住，`isAnalyzing` 一直是 true。

修法：把“卸载时中止回查”和“挂载时回查”两个副作用合并成一个，控制器与中止放在同一个副作用里，去掉 `mountRecoveryRanRef`。

## 三、你自己要重跑的门禁

这是前端任务，门禁是 vitest 与 tsc，不是 pytest（`scripts/isolated_pytest.sh` 是给 pytest 用的，这里用不上）。用例在 jsdom 里跑，`api` 已打桩，不访问网络。

1. `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`（主会话跑出来是 5 加 14 共 19 条）
2. `cd frontend && npx tsc --noEmit`

不要跑全量 vitest，不要 `npm install`。

## 四、必须做的检查（缺陷优先）

1. diff 与任务卡是否一致，有没有超范围改动；`mountRecoveryRanRef` 是否去干净；`recoveryAbortRef`、`handleStop`、`handleSubmit`、`recoverInterruptedJob` 的其余逻辑有没有被顺带改掉。
2. StrictMode 的“执行、清理、再执行”序列：第一次执行被中止后，`recoverInterruptedJob` 在各个 `await` 之后会不会再改状态（读它内部每一条 `signal.aborted` 判断）；第二次执行是否真的重新读状态并发起回查；两次执行对 `recoveryAbortRef` 的赋值与 `finally` 里的清理会不会互相踩。
3. 真正卸载（不是 StrictMode 的模拟卸载）：轮询是否停、定时器是否清、运行状态是否保持 running 供下次挂载续查；生产构建（没有 StrictMode 的二次执行）下行为是否与改动前一致。
4. 与 `handleSubmit` 的交互：提交新分析时它会 `recoveryAbortRef.current?.abort()` 再建自己的控制器；新写法下这个引用在什么时刻是空的、什么时刻指向挂载恢复的控制器，有没有把新发起的回查误停掉、或者让旧的回查继续跑的可能。
5. 用例是否真的在测行为：`React.StrictMode` 是否包住了真的组件；断言放松了没有；有没有只在 fake timers 或真实计时器某一种下才成立的断言。请在仓库外副本里自己做变异（每个变异体先确认能编译），列出“改坏哪处、哪条用例变红”，并特别挑战认定为等价的三个变异（见下）。
6. 用户操作视角：残留 running 状态加旧任务已不存在、旧任务仍在运行、旧任务已完成、没有残留状态这四种情况下，面板最终是否可用、会不会重复发起昂贵分析、提示文案是否误导。
7. 主会话的说明不是证据。上面任何一条你都得自己跑出来。

## 五、主会话做过的变异抽查（供你对照与挑战，不是结论）

仓库外副本，脚本与结果在本档案目录的 `mutation_r1.py` 与 `mutation-r1-results.txt`：

| 变异 | 主会话跑出来的结果 |
|---|---|
| 去掉清理函数（卸载不中止） | 用例 c 变红 |
| 重新加回只执行一次的守卫 | 用例 a、c 变红 |
| 不调用回查 | 用例 a、c 变红 |
| 删掉“运行状态是 running”这个条件 | 用例 b2 变红 |
| 清理函数顺手把 `isAnalyzing` 置回 false | 用例 c 变红 |
| 删掉“有任务号”这个条件 | 存活。主会话认为等价：`recoverInterruptedJob` 开头有同一个判断 |
| 清理函数改用 `recoveryAbortRef.current?.abort()` | 存活。主会话认为等价 |
| 去掉 `finally` 里清 ref | 存活。主会话认为等价 |

## 六、在仓库外副本里做变异的办法

```
T="$(mktemp -d)"
rsync -a --exclude node_modules --exclude dist --exclude .vite /Users/maybee/TradingAgents-AShare/frontend/ "$T/frontend/"
ln -s /Users/maybee/TradingAgents-AShare/frontend/node_modules "$T/frontend/node_modules"
# 改 "$T/frontend/src/components/ChatCopilotPanel.tsx"，然后在 "$T/frontend" 里跑 npx vitest run <用例>
```

## 七、约束

- 只读：不改工作树里任何文件，不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口。
- 工作树里的组件文件一改，vite 开发服务器就会热更新到用户正在用的页面，所以任何实验都只能在临时副本里做。
- 不要运行 `scripts/auto_dev_loop.sh`、`codex review`。

## 八、报告格式

按你的定义里的格式：第一行只写 PASS、FAIL、UNKNOWN 之一；然后是门禁、发现、未覆盖三节。除发现行的行首标签外，报告里任何位置都不要出现方括号级别标签，非发现行不要以级别开头。每条发现写 `path:line`、一句话问题、可复现证据。你的任务是找失败，不是找批准。
