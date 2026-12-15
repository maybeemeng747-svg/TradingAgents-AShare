# UPSTREAM-081-002-R1 运行档案

- **任务**：挂载恢复在 React StrictMode 下被打断，面板卡在“分析中”（P1）
- **开工**：2026-12-14 18:01。孟 17:2x 指示“下午 6 点钟开始修”；这个会话属于 12-09 的定时任务，建不了新的定时任务，改用会话内后台计时到 18:00 唤醒。
- **允许修改**：`frontend/src/components/ChatCopilotPanel.tsx` 中挂载恢复的副作用；必要时在 `frontend/src/hooks/` 下新增一个小 hook；新增一个 `frontend/src/` 下的测试文件；此任务卡、`docs/DEVLOG.md`、此任务档案。
- **禁止修改**：后端、状态机的其它逻辑、`useAnalysisStore`、`recoverInterruptedJob` 的收口规则；不重构，不改其它组件。
- **验收命令**：`cd frontend && npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`；`cd frontend && npx tsc --noEmit`。

## 1. 背景与成因

2026-12-14 17:0x 孟报“TA 为什么不能分析了”。服务端事实：后端 16:59 起只有页面加载类请求，每次页面加载一次 `GET /v1/jobs/086c686e…`（404），没有 `POST /v1/chat/completions`；`reports` 表没有当天的行；模型配置仍是智谱 `glm-5.3-flash` / `glm-5.4`。

成因：浏览器 localStorage（键 `tradingagents-analysis`）里残留着 12-08 那次 600156.SH 分析的“分析中”状态。`ChatCopilotPanel` 挂载时回查这个任务，但开发构建开着 `React.StrictMode`（React 18.3.1），挂载副作用被“执行、清理、再执行”一遍：清理（前一个副作用）中止了后一个副作用刚发起的回查，`recoverInterruptedJob` 在 `if (signal.aborted) return false` 处返回，`isAnalyzing` 仍是 true、状态仍是 running 并被持久化；再执行被 `mountRecoveryRanRef` 挡住。面板一直“分析中”，发送按钮禁用，刷新无效。

与后端重启无关（重启只是让旧任务号变成 404：回查在取到结果前就被中止了），与当天的三个提交无关（都不在前端）。

## 2. 开工前核对（18:01）

- `git status --short --branch`：干净，HEAD `f8d9376`，本地领先 11 个；只有两个未跟踪文件 `docs/reviews/session-archive-20261207-*.md`（孟其它会话留下的，不碰）。
- 孟是否在用 TA：后端日志自 17:03 之后没有新活动，`reports` 最近一行仍是 12-08。没有在用。
- 立卡：`UPSTREAM-081-002-R1`（P1，ready，`human_gate：false`），紧跟 `### UPSTREAM-081-002:`；先在任务池副本上用解析器读过（355 张卡零诊断，`claim` 第一张就是它），再写入并做纯文档提交 `c80005e`。之后 `claim` 第一张是它，`write-status` 写成 in_progress。
- 排期经过：`CronCreate` 报错“Cannot create a scheduled task inside a session that already belongs to a scheduled task”，改用会话内后台计时等到 18:00。

## 3. 修法定案与主会话的预先实测（18:02 至 18:04，仓库外副本）

修法：把“卸载时中止回查”和“挂载时回查”两个副作用合并成一个，控制器与中止放在同一个副作用里，去掉 `mountRecoveryRanRef`。StrictMode 的第二次执行重新读状态、重新发起回查；真正卸载时仍中止回查、状态保持 running 供下次挂载续查。

- 把挂载恢复这段副作用的写法照抄成一个最小组件的一次性测试（没留在仓库里）：不加 StrictMode 时 404 把状态收成 failed；加了停在 running。
- 用真的 `ChatCopilotPanel` 写回归用例原型（没留在仓库里，副本在仓库外 `/tmp/ta-stage/r1/proto.test.tsx`）：**旧代码**上 (a) 红（`isAnalyzing` true、状态 running、`getJobStatus` 1 次、没有“任务状态已失效”提示）、(b) 绿、(c) 红（挂载后 1 次，推进 3.5 秒仍是 1 次——回查已被中止，没有在轮询）。
- 在仓库外副本上加修复后：三条全绿；(a) `getJobStatus` 2 次、2 条 system 消息、出现“任务状态已失效”提示；(b) 0 次；(c) 挂载后 2 次、3.5 秒后 3 次、卸载后再推进 10 秒仍是 3 次。`src/utils/jobLifecycle.test.ts` 14 条全绿。
- 踩到的坑：jsdom 没有实现 `Element.scrollTo`，组件在消息变化时会调用它，用例里要打桩；fake timers 下不要用 `waitFor`，用 `act` 加 `advanceTimersByTimeAsync`。

## 4. 派发前基线（18:04）

- HEAD `c80005e`，暂存区为空。
- `protected` 快照 25 行：`protected-before-worker.txt`。
- `git status --short`：`status-before-worker.txt`（`docs/TASKS.md` 的 in_progress 状态、两个未跟踪归档、本档案目录）。

## 5. 实现工派发（r1）

- 派发说明：`worker-brief-r1.md`（任务与范围、成因、组件改动的前后代码、参考用例、自检命令、返回格式）。
- 派发时间：18:1x。

## 6. 暂停（18:05 至 18:08，派发前）

- 18:05:05 后端收到 `POST /v1/chat/completions` 200：孟开始用 TA（面板已经能发出请求，说明“点停止”的办法生效）。随后这次分析以异常结束，孟去设置页点预热，`POST /v1/config/warmup` 回 400。
- 原因在模型侧：18:05:18 至 18:05:33 TA 发往智谱的 9 个请求全部是 `429`，错误码 `1302`“您的账户已达到速率限制”（`glm-5.3-flash` 与 `glm-5.4` 都有，预热各重试 3 次用完）。智谱 Coding Plan 的额度池与 ZCode 共用，当时主会话正在同一个池子里工作（长上下文的请求）。两个原因没能区分：主会话占用了速率，或账户另有限流来源。
- 处置：不派实现工与复审员（会抢额度，也会让 TA 继续 429）；也暂不改工作树里的组件文件（vite 会热更新到孟正在用的页面，改动删了一个 hook，热更新会重挂载面板，可能打断他正在跑的分析）。18:07 起后端没有新活动，`reports` 表没有 18:00 之后的行。等孟说“继续修”再接着做；在那之前主会话保持空闲，把额度让给 TA。

## 7. 恢复与实现工派发（18:18）

- 孟 18:18 回复“继续修”。派发前核对：后端应用日志自 18:05:33 之后没有新行，访问日志停在 18:14:40（页面请求），没有进行中的连接，`reports` 没有 18:00 之后的行——孟没有在跑分析，改组件文件不会打断他。工作树与第 4 节的基线一致，HEAD `c80005e`。
- 18:19 派 `flash-worker`，派发说明 `worker-brief-r1.md`。主会话在它返回前不改这两个前端路径，也不跑前端测试。

## 8. 实现工 r1 返回与主会话核验（18:19 至 18:2x）

- **返回**：第一行是中文“通过”（没按约定写英文状态词，照例自己核验后再采信）。声明：组件按派发说明原样替换（6 行新增、8 行删除）；新增用例文件照参考实现；vitest 3 加 14 共 17 条全过；tsc 退出码 0。约 16 万 token、11 次工具调用、53 秒。
- **守卫**：HEAD `c80005e` 未变；暂存区为空；`git status --short` 与基线相比只多了两个前端路径；`git diff --check` 通过。`protected` 快照前后不一致，差异只有一行：`tradingagents.db-wal` 的修改时间从 12-09 19:04 变成 12-14 18:14:40，大小没变。归因：18:14:40 是后端访问日志最后一次被写入的时刻（孟打开页面），早于实现工派发的 18:19，属于线上服务自己的写入，不是测试或实现工写的。
- **主会话读 diff 与重跑**：组件改动与派发说明逐字相同，`mountRecoveryRanRef` 的声明与使用都已去掉，`recoveryAbortRef` 其余用法未动。`npx vitest run …mountRecovery.test.tsx src/utils/jobLifecycle.test.ts` → 17 passed；`npx tsc --noEmit` → 退出码 0、无输出。
- **变异抽查**（仓库外副本，脚本 `/tmp/ta-stage/r1/mutate_r1.py`，跑在实现工返回的代码上）：

| 变异 | 结果 |
|---|---|
| 去掉清理函数（卸载不中止） | 变红（c） |
| 重新加回只执行一次的守卫 | 变红（a、c） |
| 不调用回查 | 变红（a、c） |
| 删掉“运行状态是 running”这个条件 | **存活**——用例缺口 |
| 删掉“有任务号”这个条件 | 存活——等价：`recoverInterruptedJob` 开头自己就有同一个判断 |
| 清理函数顺手把 `isAnalyzing` 置回 false | **存活**——用例缺口 |
| 清理函数改用 ref 去中止 | 存活——等价 |
| 去掉 `finally` 里清 ref | 存活——等价 |

- **处置**：18:2x 给同一个实现工发补充说明——用例 (b) 拆成三条（没有任务号；有任务号但运行状态已结束；状态是 running 但没有任务号），用例 (c) 在卸载后断言 `isAnalyzing` 仍是 true、运行状态仍是 running、任务号未变。主会话先在仓库外副本上验证过：补完之后 5 加 14 共 19 条全绿，上面两个缺口对应的变异会变红。

## 9. 独立复审第 1 轮：FAIL（2026-12-14 19:03 返回）

- **派发**：18:24 派 `independent-reviewer`，派发说明 `reviewer-brief-r1.md`。派发前快照：HEAD `c80005e`、暂存区为空、`scope` 指纹 `cabf4d66…`（两个前端路径）、`protected` 25 行、孟没有在用 TA。
- **守卫**：HEAD 未变、暂存区为空、`scope` 指纹未变、`git status` 未变、`protected` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出：`docs/reviews/UPSTREAM-081-002-R1-20261214-r1-independent-review.md`（sha256 `6ed064ef…`）。`parse_independent_review.py` 判 `FAIL P0=0 P1=1 P2=1 P3=2`，退出码 1。约 318 万 token、63 次工具调用、39 分钟。
- **复审员自己做的**：门禁 19 条与 tsc 与主会话一致（它另指出 `frontend/tsconfig.json` 排除了测试文件，tsc 这条门禁不检查新用例，于是用临时 tsconfig 单独查过，0 个类型错误）；把组件换回 HEAD 版再跑新用例，(a)、(c) 变红；20 条差分探针（断言写 HEAD 的行为，HEAD 版与工作树版对照）；18 个变异，每个先过 tsc。
- **主会话逐条复核**（在仓库外副本里重跑复审员留下的探针 `zzReviewProbe.test.tsx`），全部认可：

| # | 级别 | 发现 | 主会话核对 | 状态 |
|---|---|---|---|---|
| 1 | P1 | 真正卸载不再中止提交路径的回查：合并后的副作用在没有残留 running 状态时提前返回，清理函数不注册；删掉的那个独立卸载副作用中止的是 `recoveryAbortRef.current`，提交期间它指向 `handleSubmit` 的控制器。离开页面后轮询继续，之后会出现两条循环、两条提示、停止后被改回 completed、旧任务完成时盖掉新任务、刷新后不再续查等后果（S1–S6） | 工作树版跑探针 8 条失败（S1、S1b、S2、S2b、S3、S4、S5、S6），HEAD 版只失败 5 条 StrictMode 探针。认。根因是卡里的修法——主会话定方案时只想着挂载路径，忘了那个卸载副作用同时管着提交路径 | 返工 |
| 2 | P2 | 没有“挂载回查进行中点停止”的用例；让停止生效的两处（把控制器记入 ref、`finally` 里的同一性判断）各改坏一行，门禁仍全绿（X9、X17），且不等价 | 读代码核对：StrictMode 下被中止的第一次执行的 `finally` 若无条件清 ref，`handleStop` 就中止不了第二次执行的回查。认 | 返工 |
| 3 | P3 | StrictMode 下“分析流中断，正在回查任务状态”出现两次、多一次状态查询；只在开发构建出现，但用户用的正是开发版 | 探针 P12、strict-404 复现。认。不改：建议级，要去重就得动 `recoverInterruptedJob` 里提示的时机，超出最小改动 | 未改 |
| 4 | P3 | 既有行为：`await api.getReports(...)` 之后没有 `signal.aborted` 判断，卸载恰好落在这个窗口时仍会写成 completed | 探针 unmount-during-getReports，HEAD 版与工作树版输出相同。认。卡禁止改这段 | 未改 |

- 复审员对主会话变异抽查的两处更正，都认：主会话的脚本没有先过 tsc，删条件的两个变异体按原样写法过不了 `noUnusedLocals`（它加了 `void` 保住变量后重跑，结论相同）；结果里的用例名正则只认一个字符，`(b2)` 这类名字会被漏记。主会话认定的三个等价变异，它判定两个等价成立、“清理函数改用 ref”不等价——正是第 1 条发现的信号。

- **返工方案（主会话定，已在仓库外副本验证）**：保留 HEAD 那个始终注册的卸载副作用，只去掉挂载回查副作用里的 `mountRecoveryRanRef` 守卫——相对改动前的差异只有删三行、加三行注释。复审员验证过的另一种写法（合并的副作用另加一个始终注册的卸载清理）也跑过，结果相同；选差异更小的这种。验证结果：门禁 7 加 14 共 21 条全绿；复审员的 20 条探针全绿；四个针对性变异全部变红——去掉卸载副作用时 (c)(d)(e) 红，`finally` 无条件清 ref 时 (c)(d) 红，副作用不写 ref 时 (c)(d) 红，守卫加回来时 (a)(c) 红；r1 的代码上新用例 (e) 红。
- **新增两条用例**：(d) StrictMode 下挂载回查进行中点“停止”，之后不再轮询；(e) 不加 StrictMode、没有残留状态，提交后流无终态结束、任务仍在运行，回查进行中卸载，之后不再轮询（照复审员探针 S1 的做法，补了 `sseResponse`、`submitAndEnterRecovery`、`stopButton` 三个辅助函数，`beforeEach` 里加 `clearSession()`）。
- **任务卡更正**：`docs/TASKS.md` 里本卡的“实现要点 1”改成上面的方案并注明是第 1 轮复审的更正，“验收方式”加两条，加一条“复审记录”；任务池副本经解析器读取零诊断。
- **派发**：19:08 给同一个实现工发返工说明 `worker-brief-r2.md`——两个文件整体替换为主会话验证过的目标内容（副本与 sha256 在 `round2/` 下），自检 21 条、tsc、sha256。派发前核对孟没有在用 TA（后端日志停在 18:14:40）。

## 10. 实现工 r2 返回、主会话核验与第 2 轮复审派发（19:08 至 19:10）

- **返回**：第一行是中文“通过”。声明两个文件用 `cp` 整体替换为目标内容，sha256 与 `round2/target-sha256.txt` 一致，vitest 21 条全过，tsc 退出码 0。约 20 万 token、7 次工具调用、35 秒。
- **守卫**：HEAD `c80005e` 未变；暂存区为空；`git status` 前端只有这两个路径，另有主会话落盘的第 1 轮复审报告；`protected` 与第 1 轮复审后一致。
- **主会话核验**：两个文件的 sha256 与主会话验证过的目标逐字节相同（组件 `3c4186a1…`、用例 `6a9fbb65…`）；组件相对 HEAD 的差异是删三行（`mountRecoveryRanRef` 的声明与两行守卫）、加三行注释，`git diff --check` 通过；工作树里重跑 vitest → 21 passed，tsc → 退出码 0、无输出。
- **仓库外副本**：复审员第 1 轮的 20 条探针在最终代码上全绿；四个针对性变异每个先过 tsc（退出码 0）再跑 7 条用例——去掉卸载副作用时 (c)(d)(e) 红，`finally` 无条件清 ref 时 (c)(d) 红，挂载副作用不写 ref 时 (c)(d) 红，守卫加回来时 (a)(c) 红。
- **第 2 轮复审派发**（19:10，规则允许的最后一轮）：续派第 1 轮的复审员（它保留自己的探针与变异清单），派发说明 `reviewer-brief-r2.md`。派发前快照：HEAD `c80005e`、暂存区为空、`scope` 指纹 `62a1d12a…`、`protected` 25 行（`protected-before-review-r2.txt`）、孟没有在用 TA。复审期间主会话不改这两个前端路径，也不跑前端测试。

## 11. 独立复审第 2 轮：PASS（2026-12-14 19:39 返回）

- **守卫**：HEAD `c80005e` 未变、暂存区为空、`scope` 指纹 `62a1d12a…` 未变、`git status` 未变、`protected` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出：`docs/reviews/UPSTREAM-081-002-R1-20261214-r2-independent-review.md`（sha256 `ddd137a8…`）。`parse_independent_review.py` 判 `PASS`，退出码 0（建议级 3 条）。约 487 万 token、34 次工具调用、29 分钟。
- **复审员自己做的**：门禁 21 条连跑五次都通过、没有 React 警告；tsc 退出码 0，测试文件用临时 tsconfig 单独查过 0 个错误；HEAD 版、第 1 轮版、最终版三个组件跑同一套用例——HEAD 版 (a)(c) 红、20 条探针里 5 条红，第 1 轮版 (e) 红、20 条探针里 8 条红，最终版门禁 21 条、探针 20 加 3 条全绿；24 个变异每个先过 tsc（它自己的驱动脚本第一版有两处构造错误，修正后重跑），17 个变红、5 个等价、2 个落在未改动的代码里（见下表第 3 条）。
- **上轮四条发现的核对**：P1 已修掉，提交路径的 7 条探针在最终代码上与 HEAD 逐项相同；P2 已补，(d) 能杀掉 X9、X17 和只有它能杀的 Y1（`handleStop` 不中止回查）；两条建议级的现状与“未改”一致。
- **本轮三条建议级**（都没有改码：PASS 后不为建议级改码，范围指纹一变结论就作废）：

| # | 位置 | 内容 | 处置 |
|---|---|---|---|
| 1 | `ChatCopilotPanel.tsx:228` | 与第 1 轮相同：StrictMode 下“分析流中断，正在回查任务状态”出现两次、多发一次状态查询，只在开发构建出现 | 未改 |
| 2 | `ChatCopilotPanel.tsx:261` | 与第 1 轮相同：`await api.getReports(...)` 之后没有 `signal.aborted` 判断，改动前就如此，卡禁止改这段 | 未改 |
| 3 | `ChatCopilotPanel.mountRecovery.test.tsx:63` | 用例 (a) 只断言提示“出现”，没断言恰好一条；未改动代码里两个 `signal.aborted` 判断（245、300 行）各删一处时用户最初的场景会出现两条相同的收口提示，而门禁仍绿；把 (a) 收紧为恰好一条即可杀掉其中一个 | 未改，留给下一张卡 |

- **复审员列的未覆盖**：热更新（Fast Refresh）没有实测——守卫去掉后挂载回查副作用在热更新时也会重新执行，这条路径只有按代码的推理；没有真实浏览器；没跑 `npm run build` 与全量 vitest。应用里没有 Suspense、懒加载或 Offscreen 包住面板，副作用被清理重建的场合只有 StrictMode 与热更新。
- **归档**：复审员两轮的探针与变异脚本、主会话的脚本都放在本档案的 `probes/` 下（测试文件副本带 `.txt` 后缀，免得被 vitest 或 tsc 捡到）；第 2 轮返工的目标文件与 sha256 在 `round2/`（组件全文的副本 `target-ChatCopilotPanel.tsx.txt` 入库时移除：它的内容就是提交里的组件文件，sha256 相同，留着会让 `git diff --check` 报组件里一处既有的行尾空白；用例文件的副本保留）。第 8 节与 `reviewer-brief-r1.md` 里提到的 `mutation_r1.py`、`mutation-r1-results.txt` 现在是 `probes/main_mutate_r1.py`、`probes/main-mutation-r1-results.txt`。

## 13. 入库记录

- 提交 `a8918ca`（2026-12-14 19:44，本地，未 push，本地领先远端 13 个）。范围：两个前端文件、任务卡（done）、`docs/DEVLOG.md`、两份复审报告、本档案。
- 暂存后核对：`scripts/subagent_guard.py index --against` 与第 2 轮复审前的 `scope` 快照逐字节一致（两个前端路径的指纹 `3c4186a1…`、`6a9fbb65…`），没有 `UNREVIEWED_STAGED`；收口文档、报告与档案文件逐个用 `--allow-extra` 豁免；`git diff --cached --check` 通过。
- 入库后：HEAD 的解析器读 HEAD 的任务池（临时副本）`dry-run` 退出码 0、无诊断，`claim` 回到 `UPSTREAM-1208-003`；在真实任务池上跑依赖释放检查 `release --task-id UPSTREAM-081-002-R1`，输出 `no downstream tasks to release`，退出码 0，没有写入；提交里的两个前端文件与复审时的指纹相同；`protected` 快照与复审后一致；工作树只剩两份别的会话留下的未跟踪归档文件。
- 用户侧：vite 开发服务器在 18:19（第 1 轮）与 19:08（返工）两次把组件热更新到页面，最终版就是 19:08 那次；没有在真实浏览器里验证。让孟刷新页面；如果面板仍显示“分析中”，点一次“停止”。
- **孟的确认（2026-12-15）**：“页面正常了”。三条建议级按孟的指示立了 `UPSTREAM-081-002-R2`（P3，ready）；孟同时授权这一轮开发做完之后 push。
