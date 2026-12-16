PASS

**门禁**（全部在 `mktemp -d` 的临时副本里跑，`frontend/node_modules` 用符号链接指向仓库的，跑完已删除；仓库工作树上只做了 `git status`、`git diff`、`git show`、`shasum`、`grep` 这类只读操作。复审前后 HEAD `b3d3e12`、暂存区为空、`git status --short` 的校验值相同，两个文件的指纹仍是 `5dd6e7d1…` 与 `a6da4361…`）

与派发配方的一处差别：vitest 默认把结果缓存写到 `<root>/node_modules/.vite/vitest/da39a3ee…/results.json`，经符号链接会落进仓库的 `node_modules`（该文件 02:54 的修改时间就是工作树里跑门禁留下的）。为了不写仓库，我给每条 vitest 命令加了 `--no-cache`，跑哪些用例、怎么跑不变；全程结束后该文件的校验值仍是 `be907248…`，`node_modules` 的修改时间仍是 9 月 12 日。

- `cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts --no-cache` — 退出码 0 — 最后一行 `Duration  1.09s (transform 82ms, setup 0ms, import 182ms, tests 678ms, environment 203ms)`；`Test Files  2 passed (2)`、`Tests  32 passed (32)`（18 + 14）。
- `cd frontend && npx tsc --noEmit` — 退出码 0 — 无输出。
- `cd frontend && npx vitest run --no-cache`（前端全量）— 退出码 0 — 最后一行 `Duration  1.35s (transform 665ms, setup 0ms, import 1.66s, tests 1.04s, environment 1.28s)`；`Test Files  17 passed (17)`、`Tests  242 passed (242)`。
- `git diff --check`（仓库里，只读）— 退出码 0 — 无输出。

差分与变异（同一副本；HEAD 的两个文件用 `git show HEAD:…` 取出）：

- HEAD 的两个文件跑卡的门禁 — 退出码 0 — `Tests  21 passed (21)`。
- HEAD 的组件配候选的测试文件 — 退出码 1 — `Tests  7 failed | 11 passed (18)`，红的正是 (f)、(g)、(h) 两条、(i)、(j) 两条；(k)、(l)、(m) 两条在 HEAD 上是绿的。
- 候选的组件配 HEAD 的测试文件 — 退出码 0 — `Tests  7 passed (7)`。测试文件相对 HEAD 的 diff 只有一行被替换（(a) 的 `some(...).toBe(true)` 收紧为 `toHaveLength(1)`，168 行新增、1 行删除），没有删掉的断言。
- HEAD 两个文件的前端全量 — HEAD 自己的 17 个测试文件 231 条全绿（242 = 231 + 11 条新用例）；这次是和我的探针文件同跑的，失败的全部来自探针。
- 我自己的 41 条探针 — 候选上退出码 0，41 条全过；HEAD 组件上退出码 1，20 条红、21 条绿，差分成立。
- 候选的测试文件单独连跑 20 次 — 20 次全过，每次 `Tests  18 passed (18)`，输出里没有 React、act 或未处理异常的警告。
- 9 个指定变异（逐个改候选组件，只跑卡的测试文件，每个之后指纹还原为 `5dd6e7d1…`）：

| 变异 | 退出码 | 变红的用例 |
|---|---|---|
| 去掉 `getJobStatus` 之后的判断 | 1 | (f) |
| 去掉外层 `catch` 里的判断 | 1 | (a) |
| 去掉取历史报告成功分支的判断 | 1 | (h) 放行那一种、(j) 放行那一种 |
| 去掉取历史报告失败分支的判断 | 1 | (h) 拒绝那一种、(i)、(j) 拒绝那一种 |
| 挂载副作用每一遍都发提示 | 1 | (f)、(g) |
| 挂载永远不发提示 | 1 | (f)、(g)、(k) |
| 卸载时把“已提示过”忘掉 | 1 | (f)、(g) |
| 去掉 `getJobResult` 之后的判断 | 1 | (m) 放行那一种 |
| 提交路径两处都不发提示 | 1 | (l) |

与主会话列的逐条一致。我另加的：把 `notify` 的默认值改成假 → (l) 红；从不把 ref 置真 → (f)、(g) 红；取历史报告之后两处判断都去掉 → 5 条红；把失败分支的判断挪到 try/catch 之后 → 18 条全绿（等价修法）。另有两个变异存活，见发现。

- 任务池只读检查（副本里 `scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`，`PYTHONDONTWRITEBYTECODE=1`）— 退出码 0 — Blocking problems (none)，Metadata-invalid cards (none)；pick order 第一张是 `DATA-015-R1`，其后是 `UPSTREAM-1208-005`、`UPSTREAM-1215-001`、`UPSTREAM-1215-005`，换序的说法属实。
- eslint 不在门禁内，只作对照：组件文件 HEAD 5 个既有错误、候选 4 个（少的是挂载副作用里一处既有的报错，新参数让规则不再识别），测试文件 0 个；没有新增。
- 过程披露：我的探针里有一条断言起初写错（把 `clearSession()` 留下的欢迎消息也数了进去），改正后通过，与候选无关；变异脚本有两次匹配串没对上，断言在写文件之前触发，组件文件没有被写坏（每步之后都核对了指纹）。

**发现**

阻断级 0 条，建议级 2 条。

- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx:217 — (h) 放行的那一种放的是空列表，钉不住“成功分支上卸载后不往 store 写结构化数据”这条属性，而主会话正是用它来否定“把判断挪到 try/catch 之后”的：把成功分支的判断（组件 267 行）挪到 `setStructuredData` 之后，卡的测试文件全绿；证据：该变异跑卡的测试文件得到 `Tests 18 passed (18)`；同一变异跑我的探针 S4b（卸载后放行一份带 risk_items 的历史报告）riskItems 为 1 条，候选上为 0 条；把放行值换成带 risk_items 的报告并断言卸载后 riskItems 仍为空即可钉住；verified
- [P3] /Users/maybee/TradingAgents-AShare/frontend/src/components/ChatCopilotPanel.tsx:832 — 提交路径的第二个调用点（流出错后的 catch 分支）没有任何用例，卡面“生产构建下提示仍只出现一次、时机不变”在这一处只靠 `notify` 的默认值把守：(l) 和 R1 的 (e) 走的都是 814 行那一处；证据：只把 832 行改成传 `false` 的变异跑卡的测试文件得到 `Tests 18 passed (18)`；同一变异跑我的探针 N10（job.created 之后流出错）恢复提示为 0 条，候选上为 1 条；verified

核对后没有成为发现的：

- 第 1 轮的阻断级已收口。取历史报告挂起时卸载、随后放行或拒绝，StrictMode 与非 StrictMode 四种组合都是运行态 running、`isAnalyzing` 为真、完成提示 0 条（HEAD 上四种都写成 completed 并多一条完成提示）；同一路径先点“停止”再放行或拒绝，四种组合都保持 failed、完成提示 0 条（HEAD 上被改写成 completed）；卸载后重新挂载并换上新任务，旧任务迟到的取历史报告放行或拒绝，新任务仍是 running、完成提示 0 条（HEAD 上被改成 completed），用新的模块实例按 localStorage 还原后仍是新任务在跑；按真实流程走一遍（卸载、回来、停止、提交新任务、旧请求这时拒绝）结果相同，之后 3.5 秒内新任务照常被轮询。
- completed 分支里每个 `await` 之后都有卸载判断：`getJobStatus`（249 行）、`getJobResult`（254 行）、取历史报告的成功分支（267 行）与失败分支（281 行），外加 `sleepUntilRetry`；判断之后到写完状态之间没有 `await`。`catch` 里那条在不曾卸载时不拦：取历史报告在挂载期间拒绝，StrictMode 与非 StrictMode 都照旧保留主报告正文并收口（完成提示 1 条）；返回体畸形时同样吞掉后收口，与 HEAD 一致。
- 提示。StrictMode 下任务已失效、已失败、已完成、仍在运行四种情况恢复提示各恰好 1 条且排在收口提示之前（HEAD 上各 2 条）；非 StrictMode 下 `render` 返回、不冲刷任何微任务时提示已在 store 里，用假定时器只冲刷微任务时三种状态的收口提示都已写入而恢复提示仍在前一条，先后由同步代码保证；真实卸载再挂载再提示 1 条，卸载后推进 60 秒提示数不变、不再有状态查询；任务已结束时卸载、挂载后立刻点“停止”，之后都没有提示写入；提交路径两处调用在两种构建下各 1 条，任务号正确。
- `recoveryNotifiedRef`。只在挂载副作用过了前置判断之后置真，同一实例上从不重置；StrictMode 第二遍不发、提交路径不受它影响（同一实例上挂载恢复、停止、再提交，第二条提示照常出现）；挂载时无任务可恢复则不置真，之后提交照常提示。没有找到“不该提示而提示”的路径。
- 卡面禁区：代码只有这两个前端文件，`git status` 里没有后端、Python、`useAnalysisStore`、`jobLifecycle.ts` 的改动，没有重构。三处文档笔误都已改正（DEVLOG 不再有重复前缀；`task.md` 里的文件名与状态行只剩“更正”说明里的引述）。卡面复审记录对第 1 轮报告的转述与原文一致；18 条、21 变 32、234 变 242、7 条红、9 个变异这些数字都对得上（234 是第 1 轮候选的全量数）。

**未覆盖**

- 主会话列为“没有处理”的四项，核实后仍成立，我认为按现状处置可以，不计数：StrictMode 下挂载时状态查询仍是 2 次；`setReport`、`setCurrentSymbol`、`onSymbolDetected` 在取历史报告之前已写过，重新挂载各再写一次（同一标的，探针里标的一直是同一个）；离开页面落在取历史报告窗口时运行态保持 running 直到再次进入分析页，期间 Dashboard 状态卡显示“分析中”，其余消费运行态的组件只做展示，没有别的阻塞；开发模式热更新后不再补一条恢复提示。
- 热更新没有实测。我试过用 Suspense 隐藏再重现来模拟“同一实例、保留 ref、副作用重跑”，React 18.3.1 下并不会重跑 passive 副作用（隐藏期间轮询照常、提示数不变，候选与 HEAD 相同），所以这一项只有按代码的推理：副作用重跑时 ref 为真，不发提示，但回查照常重新发起，不会停在“分析中”。没有真实浏览器，没有跑 `npm run build`。
- 任务已失效与已完成两种状态下“恢复提示恰好一条”没有用例断言，只有 (f)、(g)、(k) 钉了已失败、运行中与非 StrictMode；我的探针在这两种状态下各数到 1 条。
- 文档里的占位符（DEVLOG 条目标题与正文中的复审结论、入库内容、入库记录四处的花括号占位）要入库前填上，这是流程设计，不是缺陷。
- `DATA-015-R1` 登记里的补记改的是另一张卡的登记行，不在本卡“允许修改”的字面清单内；它不动机器字段，属主会话的任务池簿记，我没有计数。补记里能在仓库内核实的两点属实（`_infer_source_status` 没有涨停池标记的判断、`live_smoke._smoke_single_endpoint` 只认 `LHB_NORMAL_NO_DATA`），`UPSTREAM-1208-005` 确为 ready、改同一个文件的请求入口；原型数字（211 变 225、26 个测试文件、10 个变异）在仓库外，无法核实。
- 连续领卡到 12-17 09:00 的授权是主会话的转述，无法核实。复审时段 02:55 至 03:15，不在 14:00 到 18:00。