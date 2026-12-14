FAIL

**门禁**（工作树上重跑；日志、副本、探针都在仓库外的 `/tmp/ta-review-081r1.jqbHBC/`）

- `cd /Users/maybee/TradingAgents-AShare/frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts` — 退出码 0 — 最后一行 `Duration  1.08s (transform 99ms, setup 0ms, import 306ms, tests 206ms, environment 517ms)`，`Tests  19 passed (19)`。
- `cd /Users/maybee/TradingAgents-AShare/frontend && npx tsc --noEmit` — 退出码 0 — 无输出。`frontend/tsconfig.json` 排除了 `src/**/*.test.tsx`，这条门禁不检查新用例文件；我在副本里用临时 tsconfig 把测试文件纳入单独查过，新用例文件 0 个类型错误。
- `git diff --check -- frontend/src/components/ChatCopilotPanel.tsx` — 退出码 0；`git diff --cached` 为空；复审前后 HEAD 均为 `c80005e`，两个复审路径的 sha256 与档案 `scope-before-review.txt` 一致。
- 仓库外副本里同一道 vitest 门禁 — 退出码 0 — `Tests  19 passed (19)`。
- 组件换回 HEAD 版再跑新用例文件 — 退出码 1 — `Tests  2 failed | 3 passed (5)`，(a) 与 (c) 变红，任务卡“改动前必须失败”成立。
- 差分探针 20 条（`npx vitest run src/components/zzReviewProbe.test.tsx`，断言写的是 HEAD 的行为，文件只在副本里）：
  - HEAD 版组件 — 退出码 1 — `Tests  5 failed | 15 passed (20)`，变红的 5 条全是 StrictMode 场景。
  - 工作树版组件 — 退出码 1 — `Tests  8 failed | 12 passed (20)`，变红的 8 条全是提交路径（S1、S1b、S2、S2b、S3、S4、S5、S6）。
- 变异抽查 18 个，每个先过 `npx tsc --noEmit`（全部退出码 0）再跑门禁，结果见发现一节的表。

**发现**

- [P1] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:342 — 真正卸载不再中止提交路径的回查：清理函数只中止挂载恢复自己的控制器，没有残留 running 状态时副作用在 334 行提前返回、清理函数根本不注册；HEAD 被删掉的独立卸载副作用中止的是 `recoveryAbortRef.current`，提交期间它指向 `handleSubmit` 的 `recoveryController`（794–795 行，801、819 行在用）。离开页面后提交路径的回查于是继续轮询，留下一个新挂载的实例够不着的循环；329 行注释“卸载时中止回查，避免离开页面后继续轮询”和任务卡“真正卸载时仍中止回查”对提交路径不再成立；证据：仓库外副本、非 StrictMode（等同生产构建）、同一组探针跑 HEAD 版与工作树版——轮询中卸载，其后 30 秒 `getJobStatus` 调用数 HEAD 2→2、工作树 2→12（S1）；流未结束时离开、流随后无终态结束，HEAD 0 次、工作树 11 次（S4）；离开再回来，HEAD 30 秒 10 次轮询 1 条完成提示，工作树 20 次 2 条（S2），任务变 404 时 HEAD 1 条失效提示、工作树 2 条（S2b）；回来后点“停止”，HEAD 之后 0 次轮询且保持 failed，工作树轮询继续并被改回 completed（S3）；回来、停止、提交新分析 J2（流保持打开），旧任务 J1 完成时工作树把运行态写成 completed、`isAnalyzing` 置 false、`currentSymbol` 与报告切到 J1 的标的并推入 1 条“分析完成（已从中断连接恢复）”，HEAD 保持 running、标的仍是 J2、0 条（S5）；此时 localStorage 是 completed + J2，模拟刷新（重置模块图、store 从 localStorage 重新水合）后 10 秒 HEAD 回查 4 次、发送禁用，工作树 0 次、运行态 idle、输入后发送按钮可点，而后端 J2 仍在运行（S6）；门禁 19 条全绿，说明没有用例覆盖卸载时的提交路径回查。实现与任务卡“实现要点 1”的字面要求一致，问题在卡给的修法本身；verified
- [P2] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx:78 — 没有用例覆盖“挂载回查进行中点停止”，改动块里让停止生效的两处（组件 336 行把控制器记入 ref、338–340 行 finally 里的同一性判断）各改一行后门禁仍全绿，而且不是等价变异：StrictMode 下被中止的第一次执行的 finally 会把指向第二次执行的 ref 清空（或 ref 里压根没有控制器），`handleStop`（843 行）就中止不了回查，停止后循环继续跑到终态再改写状态；证据：变异体 X9（finally 改成无条件清 ref）与 X17（删掉 336 行赋值）都先过 `npx tsc --noEmit`（退出码 0），门禁 `Tests  19 passed (19)`；探针 strict-stop（StrictMode、任务保持 running、挂载后点“停止”再走 10 秒）在工作树代码上停止后 0 次轮询，在 X9 与 X17 上各 3 次（断言 expected 6 to be 3）；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:228 — StrictMode 下两次执行都会跑完第一个 await 之前的同步前缀，系统提示“分析流中断，正在回查任务状态：<任务号>”在对话里出现两次并多发一次状态查询；只在开发构建出现，但用户用的正是 vite 开发版；证据：探针 strict-404 与 dom-notice-count（StrictMode、残留 running、`getJobStatus` 抛 job not found）得到 `getJobStatus` 调用 2 次、DOM 里该提示 2 条、“任务状态已失效”1 条；探针 strict-completed 是状态查询 2 次、`getJobResult` 1 次、完成提示 1 条；非 StrictMode 的 prod-404 与 prod-completed 各 1 次；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:261 — 既有行为，HEAD 相同，非本次引入，任务卡也禁止改这段：`await api.getReports(...)` 之后没有 `signal.aborted` 判断，真正卸载恰好落在这个窗口时回查仍会把运行态写成 completed 并推入完成提示，“卸载后运行状态保持 running 供下次挂载续查”在这个窗口不成立（结果本身没错，任务确实已完成）；证据：探针 unmount-during-getReports（非 StrictMode、任务已完成、`getReports` 挂起时卸载再放行）卸载时 running、放行后 completed、`isAnalyzing` false、完成提示 1 条，HEAD 版与工作树版输出相同；verified

第一条的修法方向，已在副本里验证（门禁 19 条、探针 20 条全过）：保留合并后的副作用，另加一个始终注册的卸载清理。

```ts
useEffect(() => () => {
    recoveryAbortRef.current?.abort()
}, [])
```

对照成立、未列为发现的部分：

- 范围与任务卡一致：diff 只有一个改动块（327–346 行），`mountRecoveryRanRef` 在 `frontend/src` 下无残留，`recoveryAbortRef`、`handleStop`、`handleSubmit`、`recoverInterruptedJob` 的其余代码逐行未动；`docs/TASKS.md` 只改了状态行。
- StrictMode 序列：第一次执行在任何 await 返回前就被同步中止，停在 245 行或 300 行的判断，之后没有再写状态；第二次执行重新读状态并发起回查（挂载时 2 次调用，之后每 3 秒 1 次，只有一条循环在跑）；两次执行对 ref 的赋值与清理没有互相覆盖。
- 真正卸载（挂载恢复路径）：轮询停（1→1）、待处理定时器 0 个、状态保持 running 供下次挂载续查、重新挂载恰好一条循环（30 秒 10 次）；真实计时器下在途请求返回后也没有后续动作（2→2）。
- 生产构建下的挂载路径与改动前一致：404、已完成、卸载续查三条探针在 HEAD 版与工作树版输出相同。
- 用例在测行为：StrictMode 包住真的组件，断言没有放松，(a)(b) 用真实计时器、(c) 用假计时器，各自独立成立。
- 与 `handleSubmit` 的交互：挂载回查期间 `isAnalyzing` 为 true 挡住提交；finally 的同一性判断保证旧回查结算时不会清掉新提交的控制器，没有误停新回查的路径。
- 四种用户场景的终态：旧任务不存在 → failed 加 1 条失效提示；仍在运行 → 持续回查，可停止；已完成 → 1 条完成提示；无残留 → 不发请求。没有任何路径自动重新提交分析。

我的变异表（18 个全部可编译）：

| 变异 | 门禁 | 备注 |
|---|---|---|
| X1 删掉清理函数 | (c) 变红 | |
| X2 加回只执行一次的守卫 | (a)(c) 变红 | |
| X3 删掉“运行状态是 running”条件 | (b2) 变红 | |
| X4 删掉“有任务号”条件 | 存活 | 等价：225 行在 pushSystem 之前就返回，探针 0 次调用 0 条提示 |
| X5 清理函数改用 ref | 存活 | 不等价，见下 |
| X6 清理函数顺手把 isAnalyzing 置回 false | (c) 变红 | |
| X7 去掉 finally | 存活 | 等价：全部探针与基线一致 |
| X8 不调用回查 | (a)(c) 变红 | |
| X9 finally 无条件清 ref | 存活 | 不等价，第二条发现 |
| X10 回查绑定到另一个 signal | (c) 变红 | |
| X11 守卫加“ref 已占用则跳过” | (a)(c) 变红 | |
| X12 清理函数把运行判成失败 | (a)(c) 变红 | |
| X13 依赖数组改成 isAnalyzing | 存活 | 读代码判断实际等价，未逐场景探针 |
| X14、X15 删掉未改动代码里的 abort 判断 | 存活 | 未改动代码，仅记录 |
| X16 ref 赋值挪到调用之后 | 存活 | 等价 |
| X17 挂载副作用不写 ref | 存活 | 不等价，第二条发现 |
| X18 abort 推到下一个宏任务 | 存活 | 实际等价 |

主会话认定为等价的三个存活变异，我的结论：

- 删“有任务号”条件：等价成立。
- 去掉 finally：等价成立。
- 清理函数改用 ref：不等价。它在“挂载回查跑过之后再提交”（S1b）恢复 HEAD 行为，而提交的代码继续轮询；在“没有残留状态”（S1、S2–S4）它同样救不回来，因为提前返回后没有清理函数。它存活说明门禁看不出提交路径卸载行为的回退，这正是第一条发现的信号。
- 另外两点：主会话脚本里删条件的两个变异体原样写法过不了 `noUnusedLocals`（被留下的解构变量未使用），我加了 `void` 保住变量后再跑，结论相同；它的用例名正则只认一个字符，(b2) 这类名字会被漏记（结果文件里 M3 一行 failed_cases 为空）。

**未覆盖**

- 没有在真实浏览器、vite 开发服务器和热更新（Fast Refresh）下验证；全部证据来自 jsdom 加打桩的 `api`。S6 的“刷新”是模块图重置，不是真实页面重载。
- 没有跑 `npm run build`（不在本卡门禁内）。
- 任务卡“组件文件一次改到位、不留中间状态”是过程要求，从最终工作树无法核实。
- 按派发说明没有跑全量 vitest。
- eslint 不在门禁内：组件在 HEAD 与工作树上都是同样 5 个既有错误，测试文件 0 个，本次没有新增。
- `docs/DEVLOG.md` 尚未更新，不在复审范围，未审。
- 副本的 `node_modules` 是指向工作树的软链（派发说明第六节的做法），副本里的 vitest 会把结果缓存写进工作树的 `frontend/node_modules/.vite/`（被 `.gitignore` 忽略）；受跟踪文件前后逐字节一致。
- 探针与驱动脚本留在 `/tmp/ta-review-081r1.jqbHBC/` 供复核或改作回归用例：`copy/frontend/src/components/zzReviewProbe.test.tsx`、`review_mutants.py`。