FAIL

**门禁**（全部在 `mktemp -d` 的临时副本里跑，`frontend/node_modules` 用符号链接指向仓库的；跑完已删除。仓库工作树上只做了只读操作；复审前后 HEAD `b3d3e12`、暂存区为空、`git status --short` 相同，两个文件的指纹仍是 `bcdc0305…` 与 `5b3d2e39…`）

- `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts` — 退出码 0 — 最后一行 `Duration  647ms (transform 75ms, setup 0ms, import 174ms, tests 239ms, environment 205ms)`；`Tests  24 passed (24)`。
- `cd frontend && npx tsc --noEmit` — 退出码 0 — 无输出。
- `cd frontend && npx vitest run`（前端全量）— 退出码 0 — 最后一行 `Duration  887ms (transform 676ms, setup 0ms, import 1.57s, tests 625ms, environment 1.38s)`；`Test Files  17 passed (17)`、`Tests  234 passed (234)`。
- `git diff --check` — 退出码 0 — 无输出。
- HEAD 的两个文件跑同一条门禁 — 退出码 0 — `Tests  21 passed (21)`（21 变 24 属实）。
- HEAD 的组件配候选的测试文件 — 退出码 1 — (f)、(g)、(h) 红，其余 21 条绿。
- 候选的组件配 HEAD 的测试文件 — 退出码 0 — `Tests  7 passed (7)`。测试文件的 diff 里原有断言只有 (a) 从 `some(...).toBe(true)` 收紧为 `toHaveLength(1)`，没有删掉的断言。
- 候选的测试文件连跑 20 次 — 200 条通过、0 条失败；(f) 依赖真实定时器，没有观察到抖动。
- 任务池只读检查（副本里 `scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`）— 退出码 0 — Blocking problems (none)，Metadata-invalid cards (none)；pick order 第一张是 `DATA-015-R1`（P2），补记的说法属实。
- eslint 不在门禁内，只作对照：两个文件在 HEAD 与候选上都是同样的 5 个既有错误，测试文件 0 个。
- 过程披露：有一次命令拼接出错，`npx vitest` 在仓库根目录执行了一次，退出码 1，没有写入任何文件（根目录 `node_modules` 的修改时间仍是 8 月 12 日，npx 缓存没有新条目）；`claim` 子命令在副本里多跑了一次，只打印、文件未变。

探针差分（同一组探针分别跑 HEAD 的两个文件与候选；探针文件只存在于副本）：

| 场景 | HEAD | 候选 |
|---|---|---|
| StrictMode，任务已 404（A1） | 恢复提示 2 条、状态查询 2 次 | 恢复提示 1 条、状态查询 2 次 |
| StrictMode，任务已失败（A4） | 失败提示 1 条、恢复提示 2 条 | 1 条、1 条 |
| StrictMode，已完成（A2） | 恢复提示 2 条、完成提示 1 条 | 1 条、1 条 |
| 取历史报告挂起时卸载，随后放行（A3、A3p） | completed、完成提示 1 条 | running、0 条 |
| 取历史报告挂起时卸载，随后拒绝（A3r、A3pr） | completed、完成提示 1 条 | completed、完成提示 1 条 |
| 非 StrictMode，404 / 已完成 / 运行中（B1 至 B3） | 恢复提示同步发出 1 条、排最前 | 1 条，定时器触发后才出现 |
| 提交路径两处调用，含流在 job.created 后出错（C1 至 C4） | 1 条 | 1 条 |
| 定时器触发前卸载（D1） | 1 条 | 0 条，无报错 |
| 定时器触发前点“停止”（D2、D3） | 2 条 / 1 条 | 0 条，状态 failed，之后 0 次轮询 |
| 停止后 getReports 放行（F1） | 被改写成 completed、完成提示 1 条 | 保持 failed、0 条 |
| 停止后 getReports 拒绝（F1r） | 被改写成 completed、1 条 | 被改写成 completed、1 条 |
| 取历史报告时卸载再回来（E1） | 首次已 completed，不再回查 | 回查 1 次，完成提示共 1 条，报告与结构化数据齐全 |

- HEAD 上删掉 catch 里的卸载判断：“任务状态已失效”2 条而 R1 的七条仍绿；删掉 `getJobStatus` 之后的判断：“分析失败”2 条而七条仍绿。R1 第 3 条建议级复现。候选上这两处各由 (a)、(f) 把守。
- 候选测试文件里的日志没有 React 警告。

变异（候选组件，逐个跑卡的门禁与 `tsc --noEmit`）：

| 变异 | 门禁 | 变红的用例 |
|---|---|---|
| 去掉 `getJobStatus` 之后的卸载判断 | 退出码 1 | (f) |
| 去掉 catch 里的卸载判断 | 退出码 1 | (a) |
| 去掉 `getReports` 之后新加的判断 | 退出码 1 | (h) |
| 提示改回同步发 | 退出码 1 | (f)、(g) |
| 去掉延迟回调里的 `signal.aborted` 判断 | 退出码 1 | (f)、(g) |
| 延时改成 60000 毫秒 | 退出码 1 | (f)、(g) |
| 完全不发提示 | 退出码 1 | (f)、(g) |
| 改成微任务延迟 | 退出码 0 | 存活，等价 |
| 判断挪到 try/catch 之后 | 退出码 0 | 存活，是更完整的修法 |
| `getReports` 之后改 `return true`、回调改读 store 的任务号 | 退出码 0 | 存活，等价 |

主会话列的 5 个变异与变红用例和我得到的逐条一致；tsc 除“完全不发提示”因未使用变量报错外都是 0。

**发现**

- [P2] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:268 — 新加的卸载判断只挡住 `getReports` 成功返回这一条分支，279 至 281 行的 catch 吞掉异常后直接往下走，没有任何 `signal.aborted` 判断：卸载落在同一窗口而 `getReports` 随后拒绝（接口 500、网络错误）时，仍把运行态写成 completed 并推入完成提示，卡面实现要点第 2 条“卸载后不再写状态”在这一分支不成立，代码注释 267 行、DEVLOG 第 9 行、task.md 第 14 行的说法同样不成立，用例 (h) 只放行成功分支（测试文件 206 行），拒绝分支无用例而门禁全绿；证据：把 (h) 的放行改成 `reject(new Error('HTTP error! status: 500'))` 的用例在候选上变红（expected 'completed' to be 'running'），探针 A3r（StrictMode）与 A3pr（非 StrictMode）在候选上得到 runState=completed、isAnalyzing=false、完成提示 1 条，成功分支 A3、A3p 得到 running、true、0 条；同一路径先点“停止”再拒绝（F1r）得到 completed、完成提示 1 条且排在“已停止本次分析。”之后（F1 成功分支保持 failed、0 条）；更重的后果（L1r）：卸载后重新挂载并提交新任务 job-new（运行中），旧的那次挂起的 `getReports` 这时拒绝，旧循环把 job-new 的运行态改成 completed、isAnalyzing=false 并多推一条完成提示（doneNotices=2，成功分支 L1 保持 running、true、1 条），按 analysisStore.ts 570 至 577 行的还原逻辑，这种持久化状态刷新后还原成 jobId=null、runState=idle（探针 M1），仍在运行的任务不再被跟踪、提交重新放开；HEAD 上两条分支都是旧行为，运行档案全文没有提到拒绝分支；把同一行判断挪到 try/catch 之后，上述替换用例通过、L1r 恢复为 running，门禁 24 条全过；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:231 — 恢复提示改到 0 毫秒定时器后，“先提示、后收口”的先后不再由代码保证，取决于定时器是否先于状态查询返回：定时器被推迟时恢复提示落在收口提示之后，“只晚一个宏任务、状态查询再慢也照常先提示”的说法（代码注释 228 至 230 行、task.md 第 13 行、DEVLOG 第 8 行）在这种情况下不成立；证据：jsdom 副本里用假定时器、只冲刷微任务（探针 B1、B2），任务已失效与已完成两种情形都是收口提示先到、恢复提示 0 条，推进定时器后恢复提示才出现并排在最后，HEAD 上恢复提示同步发出、总在最前；恢复在提示发出前就结束时，349 至 353 行的 finally 已把 recoveryAbortRef 清空，此后卸载不再中止该信号，定时器回调仍往 store 写入（探针 J1：卸载后 recovery 由 0 变 1）；前台标签页下“恰好一条、晚一个宏任务、位置不变”成立（B3、C1 至 C4）；触发条件“浏览器对后台标签页的定时器节流”是推理，没有在真实浏览器实测；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx:183 — (g) 在推进定时器之前先断言恢复提示为 0 条，把“提示必须异步发”写死成了要求，而卡面要的是恰好一条，卡面举的另一种做法（记住本次挂载是否已提示过、同步发）会被这条断言误杀；证据：把提示改成同步发并用 ref 记住已提示过，探针 A1、A2 下恢复提示恰好 1 条、(f) 通过，门禁只有 (g) 变红（断言信息为 to have a length of +0 but got 1）；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/DEVLOG.md:12 — 运行档案路径写成重复前缀 `docs/task_runs/docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/proto/`，按这个路径找不到文件（task.md 第 28 行说派发说明里的同类笔误已改正，DEVLOG 里这处没有改）；证据：`grep -n "docs/task_runs/docs/task_runs" docs/DEVLOG.md` 命中第 12 行，仓库里不存在 `docs/task_runs/docs/` 目录；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/task.md:20 — 引用的 `proto/tsc-copy-r1.txt` 在运行档案里不存在（tsc 的结果实际记在 `proto/gate-copy-r1.txt` 里），第 7 行引用的状态行多写了一遍前缀（档案写 `in_progress — in_progress — …`，`docs/TASKS.md` 第 542 行实际是 `in_progress — 2026-12-17 02:18 领卡…`）；证据：`ls` 该目录 `proto/` 共 8 个文件、没有 `tsc-copy-r1.txt`，`gate-copy-r1.txt` 里有 tsc 一节、rc=0；verified

阻断级 1 条，建议级 4 条。

核对后没有成为发现的关注点：

- 定时器触发时任务号是否是旧的（K1）：回调用的是进入函数时读到的任务号，和循环实际回查的是同一个值；面板挂载期间没有路径能在这个窗口里改掉 store 的任务号（`setCurrentJobId` 只在流解析里调用，而提交路径是在流结束之后才调用回查；`reset` 只在提交入口，`isAnalyzing` 已同步置真；`clearSession` 只来自禁用的清空按钮和登录态变化）。
- 定时器触发前卸载或点“停止”（D1 至 D3）：不发提示、不报错。
- 禁区：代码改动只有这两个前端文件；`useAnalysisStore`、`jobLifecycle.ts`、后端没有改，没有重构。
- 数字：7 变 10、21 变 24、234、5 个变异全部属实。

**未覆盖**

- 没有真实浏览器，没有跑 `npm run build`（派发说明不要求）。后台标签页的定时器节流、热更新下副作用重跑，都只有按代码的推理。
- `DATA-015-R1` 登记补记里那张卡的原型说法（门禁 211 到 225、26 个测试文件 2 条既有失败、10 个变异、两处超出卡面字面的改动）无法核实：原型在仓库外，属另一张卡。解析器的 pick order 里本卡之后还有 `UPSTREAM-1208-005`，补记的排序清单没有列它。
- 主会话列为未处理、核实后成立、不计成发现的两项：StrictMode 下状态查询仍是 2 次（A1、A2、A4），卡面实现要点只要求不留下第二条提示；`setReport`、`setCurrentSymbol`、`onSymbolDetected` 在卸载窗口之前已写入（A3：report 已设置、detected=1），重新挂载会各再写一次（E1），同一标的、幂等。
- 离开页面落在取历史报告窗口时，运行态保持 running 直到再次进入分析页，期间 Dashboard 状态卡显示“分析中”（`frontend/src/pages/Dashboard.tsx` 第 96 行），页面外没有解除办法。这是卡面实现要点第 3 条要求的语义，与轮询中离开一致。
- 卡面“时机不变”的措辞与卡面自己举的例子（挪到第一次状态查询返回之后）不一致，没有据此计发现。
- 越过 pick order 直接记状态是否符合流程没有评估，只核对了 `DATA-015-R1` 确在 pick order 第一、任务池无阻断与元数据错误。
- 连续领卡到 09:00 的授权是主会话转述，无法核实；复审时本机 02:22 至 02:39，不在 14:00 到 18:00。