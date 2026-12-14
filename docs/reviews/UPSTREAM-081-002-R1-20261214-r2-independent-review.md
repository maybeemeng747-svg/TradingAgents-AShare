PASS

**门禁**（工作树上重跑；副本、探针与日志在仓库外 `/tmp/ta-review-081r1-r2.WCnVgS/`）

- `cd /Users/maybee/TradingAgents-AShare/frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts` — 退出码 0 — 最后一行 `Duration  1.01s (transform 96ms, setup 0ms, import 301ms, tests 220ms, environment 445ms)`，`Tests  21 passed (21)`（7 加 14）。连跑五次都是 21 条通过，输出里没有 React 警告。
- `cd /Users/maybee/TradingAgents-AShare/frontend && npx tsc --noEmit` — 退出码 0 — 无输出。
- 测试文件单独类型检查（副本里临时 tsconfig 把测试文件纳入）— 新用例文件与探针文件 0 个错误；其它旧测试文件共 24 个既有错误，与本任务无关。
- 范围核对：`git diff --check` 退出码 0，暂存区为空，HEAD 为 `c80005e`；两个路径的 sha256 与档案 `scope-before-review-r2.txt` 一致（组件 `3c4186a1…`、用例 `6a9fbb65…`）；复审前后工作树状态相同。
- 组件相对 HEAD 的完整 diff：`3 3`，即删掉 `mountRecoveryRanRef` 的声明和两行守卫，加三行注释；327–330 行的卸载副作用与 HEAD 逐字节相同。
- 任务卡文本的只读检查：`.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md` — 退出码 0 — Blocking problems (none)，Metadata-invalid cards (none)，与 HEAD 的任务池相同。
- 仓库外副本里三个版本的组件跑同一套用例：

| 组件版本 | 门禁 21 条 | 第 1 轮 20 条探针 | 本轮补充 3 条探针 |
|---|---|---|---|
| HEAD | 退出码 1，(a)(c) 变红 | `Tests  5 failed | 15 passed (20)` | `2 failed | 1 passed` |
| 第 1 轮 | 退出码 1，(e) 变红（`expected 12 to be 2`） | `Tests  8 failed | 12 passed (20)` | 未重跑 |
| 最终代码 | `Tests  21 passed (21)` | `Tests  20 passed (20)` | `Tests  3 passed (3)` |

- 变异：最终代码上 24 个变异体（第 1 轮 18 个按新结构重新锚定，另加 6 个），每个先过 `npx tsc --noEmit`，全部退出码 0。驱动脚本第一版有两处构造错误（生成的依赖数组写成嵌套数组、X2 丢了一行），修正后重跑，下面的数字全部来自修正后的版本。

**发现**

- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:228 — 与第 1 轮相同、未改：StrictMode 下两次执行都跑完第一个 await 之前的同步前缀，系统提示“分析流中断，正在回查任务状态：<任务号>”在对话里出现两次并多发一次状态查询，只在开发构建出现；证据：最终代码上探针 strict-404 得到 `getJobStatus` 2 次、DOM 里该提示 2 条、“任务状态已失效”1 条，探针 strict-completed 得到状态查询 2 次、`getJobResult` 1 次、完成提示 1 条，非 StrictMode 各 1 次；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:261 — 与第 1 轮相同、未改，HEAD 亦如此，任务卡禁止改这段：`await api.getReports(...)` 之后没有 `signal.aborted` 判断，真正卸载落在这个窗口时回查仍会把运行态写成 completed 并推入完成提示（结果本身没错）；证据：探针 unmount-during-getReports 在最终代码与 HEAD 版输出相同，卸载时 running，放行后 completed、`isAnalyzing` false、完成提示 1 条；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx:63 — 用例 (a) 只断言提示“出现”（`some`），没有断言只出现一次；最终代码在 StrictMode 下跑两次回查，“被中止的第一次不重复写”全靠 `recoverInterruptedJob` 里两个未改动的 `signal.aborted` 判断（245、300 行），各删一处后用户最初那个场景会出现两条相同的收口提示，而门禁仍全绿；证据：变异体 X15（删 300 行的判断）可编译、门禁 21 条通过，探针 strict-404 在其上得到“任务状态已失效”2 条（最终代码 1 条）；变异体 X14（删 245 行的判断）可编译、门禁 21 条通过，StrictMode 下旧任务已失败的探针得到“分析失败”2 条（最终代码 1 条）；把 (a) 的断言收紧为恰好一条即可杀掉 X15；verified

上轮四条发现的核对结果：

- 上轮第一条（卸载不再中止提交路径的回查）：已修掉。卸载副作用原样保留，提交路径的 7 条探针在最终代码上全部通过，数值与 HEAD 逐项相同。
  - 轮询中卸载：`getJobStatus` 2→2（第 1 轮是 2→12）。
  - 流未结束时离开、流随后无终态结束：0 次、状态 running（第 1 轮 11 次）。
  - 离开再回来：30 秒 10 次轮询、1 条完成提示（第 1 轮 20 次、2 条）；任务变 404 时 1 条失效提示。
  - 回来后点“停止”：之后 0 次轮询，保持 failed。
  - 回来、停止、提交新分析后旧任务完成：保持 running、标的仍是新任务的、0 条提示（第 1 轮被改成 completed 并切回旧标的）。
  - 模拟刷新后：10 秒回查 4 次、发送禁用（第 1 轮 0 次、可点）。
- 上轮第二条（没有“挂载回查进行中点停止”的用例）：已补上，(d) 确实盖住缺口。
  - 去掉卸载副作用：(c)(d)(e) 变红。
  - X9（finally 无条件清 ref）：(c)(d) 变红。
  - X17（挂载副作用不写 ref）：(c)(d) 变红。
  - 只有 (d) 能杀的变异 Y1（`handleStop` 不再中止回查，843 行）：(d) 变红，其余全绿。
- 上轮两条建议级：现状与“未改”一致，见上面前两条。
- (d) 在 HEAD 上是绿的：“点停止”这个手工办法在改动前本来就有效，(d) 盖的是“停止能停”，原始缺陷由 (a)(c) 把守。

变异表（最终代码，门禁 21 条加 20 条探针）：

| 变异 | 门禁结果 |
|---|---|
| X1 去掉卸载副作用 | (c)(d)(e) 变红 |
| X1b 卸载副作用中止错的 ref | (c)(d)(e) 变红 |
| X2 加回只执行一次的守卫 | (a)(c) 变红 |
| X3 删掉“运行状态是 running”条件 | (b2) 变红 |
| X5 卸载清理挪进挂载副作用（第 1 轮的结构） | (e) 变红 |
| X6 卸载副作用顺手把 isAnalyzing 置回 false | (c) 变红 |
| X8 不调用回查 | (a)(c)(d) 变红 |
| X9 finally 无条件清 ref | (c)(d) 变红 |
| X10 回查绑定到另一个 signal | (c)(d) 变红 |
| X11 守卫加“ref 已占用则跳过” | (a)(c) 变红 |
| X12 卸载副作用把运行判成失败 | (a)(c)(d) 变红 |
| X13 挂载副作用依赖改成 isAnalyzing | (e) 变红（提交后起了第二条循环，2 次调用） |
| X17 挂载副作用不写 ref | (c)(d) 变红 |
| X18 卸载时的 abort 推到下一个宏任务 | (c)(d) 变红 |
| Y1 `handleStop` 不中止回查 | (d) 变红 |
| Z3 卸载副作用依赖改成 chatMessages | (a)(c)(e) 变红 |
| Z4 挂载副作用按任务号去重 | (a)(c) 变红 |
| X4 删“有任务号”条件 | 存活，等价（探针 0 次调用 0 条提示） |
| X7 去掉 finally | 存活，等价 |
| X16 ref 赋值挪到调用之后 | 存活，等价 |
| Z1 卸载副作用挪到挂载副作用之后声明 | 存活，等价（探针全过） |
| Z2 卸载时顺手清 ref | 存活，等价（探针全过） |
| X14、X15 删未改动代码里的 abort 判断 | 存活，不等价，见第三条发现 |

完整 diff 相对改动前的行为变化：

- 生产构建（无 StrictMode）的挂载路径与 HEAD 一致：旧任务不存在时 1 次查询、1 条失效提示；已完成时 1 次查询、`getJobResult` 1 次、1 条完成提示；运行中卸载 1→1、状态保持 running。
- StrictMode 序列：已装的 react-dom 18.3.1 先跑完全部被动副作用的清理、再跑全部的建立（`commitDoubleInvokeEffectsInDEV`），卸载副作用的清理在第二次执行之前中止第一次的控制器。
- 第一次执行被中止后没有再写状态：404、已完成、旧任务已失败三种情况各只有 1 条收口提示；第一次请求还没返回就点“停止”，放行后 `getJobResult` 0 次、没有新轮询、保持 failed。
- 第二次执行重新发起且只有一条循环：挂载时 2 次调用，之后每 3 秒 1 次；卸载后待处理定时器 0 个；StrictMode 下的提交路径卸载后轮询停止（1→2→2）。
- 应用里没有 Suspense、懒加载或 Offscreen 包住面板，副作用被清理重建的场合只有 StrictMode 与热更新。

**未覆盖**

- 热更新（Fast Refresh）没有实测：改这个文件时 vite 会热更新用户正在用的页面，守卫去掉后挂载回查副作用在热更新时也会重新执行；这条路径只有按代码的推理，没有运行证据。
- 没有真实浏览器，没有跑 `npm run build`，按派发说明没有跑全量 vitest。
- 任务卡“组件文件一次改到位”是过程要求，从最终工作树无法核实。
- `docs/DEVLOG.md` 尚未更新，不在复审范围，未审。
- eslint 不在门禁内：组件仍是 HEAD 上那 5 个既有错误（行号相同），测试文件 0 个。
- 副本的 `node_modules` 是指向工作树的软链，vitest 结果缓存会写进被 `.gitignore` 忽略的 `frontend/node_modules/.vite/`；受跟踪文件前后逐字节一致。
- 探针与驱动留在 `/tmp/ta-review-081r1-r2.WCnVgS/`（`copy/frontend/src/components/zzReviewProbe.test.tsx`、`zzReviewProbeR2.test.tsx`、`review_mutants_r2.py`），第 1 轮的在 `/tmp/ta-review-081r1.jqbHBC/`。