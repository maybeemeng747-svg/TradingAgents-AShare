# UPSTREAM-081-002-R2 运行档案（挂载恢复的三条建议级收尾）

## 1. 领卡（2026-12-17 02:18）

- 授权：孟 2026-12-15 指示立卡（“建议需要立卡”）；孟 2026-12-16 19:1x 说“……然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”UPSTREAM-1215-006 入库（`0abf1bd`、`b3d3e12`）之后领这张。全程在 14:00–18:00 之外；不 push。
- 换序说明：解析器的 pick order 里 `DATA-015-R1`（P2）排在这张前面。那张卡的验收里有一条“白天复跑三条核对命令”，夜里做不了；而它一旦领卡、候选留在工作树，后面的卡就没法做。所以本夜把它排到最后，先做这张（已在 `DATA-015-R1` 的登记里补记）。pick order 里还有一张 ready 的 `UPSTREAM-1208-005`，它与 `DATA-015-R1` 改同一个文件，要等那张卡入库之后才能做，本夜不动。
- `write-status` 记为 `in_progress — 2026-12-17 02:18 领卡（孟让连续领卡到 12-17 09:00；主会话把它排在 DATA-015-R1 之前，原因见那张卡的补记）`（先在临时副本上试跑，只改这一行）。没有用 `claim --run-dir`：它只按 pick order 选卡，会选到 `DATA-015-R1`；本卡是 ready、无未满足的依赖，直接记状态。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `b3d3e12`。
- 更正（第 1 轮复审指出）：本节原先把状态行写成 `in_progress — in_progress — …`（多写了一遍前缀），已改准。

## 2. 三条建议级与第 2 轮候选的修法（主会话，仓库外副本；主会话的自述，不是证据）

来源：`docs/reviews/UPSTREAM-081-002-R1-20261214-r2-independent-review.md` 的三条建议级，复审员当时的探针在 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/probes/`。

1. **开发构建下恢复提示出现两条**（`frontend/src/components/ChatCopilotPanel.tsx` 的 `recoverInterruptedJob`）：提示是进入函数时同步发的；StrictMode 把挂载副作用执行、清理、再执行一遍，两次执行各发一条。修法：提示仍然同步发（与改动前一样，排在任何收口提示之前），函数多一个参数 `notify`（默认为真）；挂载副作用里用 `recoveryNotifiedRef` 记住本次挂载是否已经提示过，第二遍执行把 `notify` 传成假。提交路径的两个调用点不带这个参数，照常发。这是卡面实现要点第 1 条举的做法之一（“在副作用里记住本次挂载是否已经提示过”）。StrictMode 下多发出的那一次状态查询没有处理：那是 R1 去掉“只执行一次”守卫的直接结果，卡面写的是让第一次执行不留下提示。
2. **已完成分支里 `getReports` 之后没有卸载判断**：成功分支与它的 `catch` 里各补一条 `if (signal.aborted) return false`。卸载或点“停止”恰好落在取历史报告的窗口时，无论它成功还是失败，都不再把运行态写成 completed、不再推入完成提示；运行态留给下次挂载续查（与 R1 的“卸载只中止轮询、不判失败”一致）。失败那条分支是第 1 轮复审的 P2（见第 5 节）。成功分支上的判断放在 `setStructuredData` 之前，卸载后不往 store 写结构化数据。`setReport`、`setCurrentSymbol`、`onSymbolDetected` 在取历史报告之前已经写过，这个窗口之前已有判断，没有改。
3. **用例**（`frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`，7 条变 18 条）：(a) 收紧为“任务状态已失效”的收口提示恰好一条；(f) 服务端已是 failed 时失败提示与恢复提示各恰好一条，恢复提示在前；(g) 任务仍在运行时恢复提示恰好一条；(h) 取历史报告挂起时卸载，之后成功或失败，运行态仍是 running、没有完成提示；(i) 卸载后重新挂载并跑新任务，旧任务迟到的取历史报告失败不能把新任务收口；(j) 取历史报告挂起时点“停止”，之后成功或失败都保持已停止、没有完成提示；(k) 不带 StrictMode 时恢复提示恰好一条；(l) 提交路径回查时仍发恢复提示；(m) 取任务结果挂起时卸载，之后成功或失败都不写完成。R1 的七条用例没有放松（只改了 (a) 的断言强度）。(m) 与取任务结果之后那一处判断是 R1 的，第 1 轮候选没有给它的用例；这次一并钉住，不改代码。

## 3. 第 1 轮候选与它的验证（已被第 2 轮候选取代）

- 修法：提示推到下一个宏任务再发（`window.setTimeout(…, 0)`，回调先看 `signal.aborted`）；取历史报告之后只在成功分支加了卸载判断；用例 10 条（(a) 收紧，新增 (f) (g) (h)，(g) 用假定时器、先断言“此刻 0 条”再推进定时器）。
- 目标文件：`round1/`（`ChatCopilotPanel.tsx.txt` 指纹 `bcdc0305…`、测试文件指纹 `5b3d2e39…`），由 `proto/patch_proto_r1.py.txt` 对 HEAD 的两个文件做整段替换得到。
- 验证（副本，HEAD `b3d3e12`；`proto/gate-copy-r1.txt`、`proto/gate-copy-b.txt`）：门禁改动前 `21 passed`、改动后 `24 passed`；`tsc --noEmit` 退出码 0；前端全量 234 条全过。新用例放到未改组件的副本里 (f)、(g)、(h) 红（`proto/new-tests-on-head.txt`）。变异 5 个全部变红（`proto/mutation-r1.txt`，`proto/mutate_r1.py.txt`）：去掉 `getJobStatus` 之后的卸载判断 → (f)；去掉 catch 里的卸载判断 → (a)；去掉 `getReports` 之后新加的判断 → (h)；提示改回同步发 → (f)、(g)；去掉延迟回调里的 `signal.aborted` 判断 → (f)、(g)。
- 更正（第 1 轮复审指出）：本节原先引用的 `proto/tsc-copy-r1.txt` 不存在，tsc 的结果记在 `proto/gate-copy-r1.txt` 里。

## 4. 第 1 轮候选的实现工落地（02:20 至 02:21）与派复审前的核对（主会话）

- 实现工（`SendMessage`）按 `worker-brief-r1.md` 两次 `cp` 整体替换，返回通过：门禁 24 passed、`tsc --noEmit` 退出码 0、前端全量 234 passed、`git diff --check` 无输出。派发说明里的源路径原先写成了重复前缀（`docs/task_runs/docs/task_runs/…`，主会话填占位符时的错），实现工按派发消息与本目录实存的路径执行；说明里的路径在派复审前已改正。DEVLOG 里同样的笔误没有改到，被第 1 轮复审指出，返工时改准。
- 主会话核对（02:21）：HEAD 仍是 `b3d3e12`、暂存区为空、两个文件的指纹与 `round1/target-sha256.txt` 相同、受保护文件前后一致（`protected-after-worker-r1.txt`）、`git status` 只多了这两个路径。
- 工作树里卡的门禁（`proto/worktree-gate-r1.txt`）：门禁 `Tests  24 passed (24)`，`tsc --noEmit` 退出码 0，前端全量 `Tests  234 passed (234)`；`git diff --check` 无输出。
- 范围指纹 `scope-before-review-r1.txt`（DIGEST `1b5ba62d…`）。派复审时本机时间 02:22，后端没有已建立的连接。

## 5. 第 1 轮独立复审与返工

- 报告 `docs/reviews/UPSTREAM-081-002-R2-20261217-r1-independent-review.md`（02:22 至 02:39），解析器原文 `FAIL P0=0 P1=0 P2=1 P3=4`。复审返回后主会话核对（02:41）：HEAD 仍是 `b3d3e12`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r1.txt`）、受保护文件与 `git status` 前后相同。
- 发现：
  1. P2，`ChatCopilotPanel.tsx:268`：新加的卸载判断只挡住 `getReports` 成功返回这一条分支，`catch` 吞掉异常后直接往下走。卸载落在同一窗口而取历史报告随后失败时，仍把运行态写成 completed 并推入完成提示；卸载后重新挂载并提交新任务，旧任务那次挂起的请求这时失败，会把新任务的运行态改成 completed、`isAnalyzing` 变假、多推一条完成提示，刷新后还原成“没有任务”，仍在运行的任务不再被跟踪、提交重新放开。先点“停止”再失败，同样被改写成 completed。用例 (h) 只放行成功分支。
  2. P3，`ChatCopilotPanel.tsx:231`：提示改到 0 毫秒定时器后，“先提示、后收口”不再由代码保证；恢复在提示发出前就结束时，卸载不再中止那个信号，定时器回调仍往 store 写入。“浏览器对后台标签页的定时器节流”这一触发条件是复审员的推理，没有在真实浏览器实测。
  3. P3，测试文件第 183 行：(g) 断言“推进定时器之前为 0 条”，把“提示必须异步发”写死成了要求，会误杀卡面举的另一种做法。
  4. P3，`docs/DEVLOG.md:12`：运行档案路径写成了重复前缀。
  5. P3，本档案第 20 行：引用了不存在的 `proto/tsc-copy-r1.txt`；第 7 行的状态行多写了一遍前缀。
- 复审员独立做的：同一组探针分别跑 HEAD 与第 1 轮候选；HEAD 上删掉 catch 里的卸载判断与删掉 `getJobStatus` 之后的判断，R1 的七条用例仍然全绿；主会话列的 5 个变异与变红用例逐条一致；另试了四个变异，其中“判断挪到 try/catch 之后”是更完整的修法、其余三个与候选等价；候选测试文件连跑 20 次 200 条全过；eslint 只作对照（两个文件在 HEAD 与候选上都是同样的 5 个既有错误）。核对后没有成为发现的：定时器触发时任务号是否是旧的（回调用的是进入函数时读到的任务号，面板挂载期间没有路径能在这个窗口里改掉它）；定时器触发前卸载或点“停止”（不发提示、不报错）；卡面禁区；数字。
- 复审员自己报告的过程偏差：有一次命令拼接出错，`npx vitest` 在仓库根目录执行了一次，退出码 1，没有写入任何文件；`claim` 子命令在副本里多跑了一次，只打印、文件未变。
- 复审员在“未覆盖”里指出的：没有真实浏览器，没有跑 `npm run build`；后台标签页的定时器节流、热更新下副作用重跑都只有按代码的推理；`DATA-015-R1` 登记补记里那张卡的原型说法无法核实，排序清单没有列 `UPSTREAM-1208-005`（已在卡上补上）；越过 pick order 直接记状态是否符合流程没有评估；离开页面落在取历史报告窗口时运行态保持 running 直到再次进入分析页，期间 Dashboard 状态卡显示“分析中”（卡面要求的语义）。
- 返工（规则允许的第 1 轮修复；修复后重新派复审是第 2 轮，也是最后一线）：
  - 换掉定时器方案：提示同步发，挂载副作用里用 `recoveryNotifiedRef` 记住本次挂载是否已经提示过；`recoverInterruptedJob` 加参数 `notify`（第 2 节第 1 条）。这样做同时收口第 2、3 两条发现：没有定时器，先后顺序又由代码保证，卸载后不再有回调往 store 写；用例 (g) 不再断言异步。
  - 取历史报告的 `catch` 里补同一条卸载判断（第 2 节第 2 条）。没有采用复审员试过的“把判断挪到 try/catch 之后”：那样成功分支上卸载后还会先往 store 写一次结构化数据。
  - 用例 10 条变 18 条（第 2 节第 3 条）。
  - 文档：卡面补复审记录与 `UPSTREAM-1208-005` 的排序说明；DEVLOG 条目重写并改正路径；本档案第 1 节的状态行与第 3 节的文件引用改准。
- 返工中主会话自己抓到的一处：把新用例的放行值改成统一的一张表之后，(h)、(j) 的成功那两种放行的是错的值（放成了数组，取历史报告一进 `catch` 就被失败分支的新判断拦住），变异“去掉成功分支的判断”因此不变红；改回放行 `{ reports: [] }` 之后变红。记录留在这里，提醒自己每改一次用例都要重跑变异。

## 6. 返工后的验证、实现工落地与派第 2 轮复审前的核对（主会话）

- 目标文件：`round2/`（`ChatCopilotPanel.tsx.txt` 指纹 `5dd6e7d1…`、测试文件指纹 `a6da4361…`），由 `proto/patch_proto_r2.py.txt` 对 HEAD 的两个文件做整段替换得到（每处断言旧文恰好出现一次）。
- 验证（副本 `/tmp/ta-proto081r2g.Qzs0CX`，HEAD `b3d3e12` 加第 2 轮候选；`proto/gate-copy-r2.txt`）：
  - 卡的门禁 `npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts`：`Tests  32 passed (32)` 连跑三次；`npx tsc --noEmit` 退出码 0；前端全量 17 个文件 `Tests  242 passed (242)`；测试文件单独连跑 20 次全过。
  - 新用例放到未改组件的副本里（`proto/new-tests-on-head-r2.txt`）：(f)、(g)、(h) 两条、(i)、(j) 两条共 7 条红；(k)、(l)、(m) 两条在改动前后都是绿的。
  - 变异（`proto/mutation-r2.txt`，`proto/mutate_r2.py.txt`），9 个全部变红：去掉 `getJobStatus` 之后的卸载判断 → (f)；去掉 catch 里的卸载判断 → (a)；去掉取历史报告成功分支的判断 → (h)、(j) 的成功那两种；去掉失败分支的判断 → (h)、(i)、(j)；挂载副作用每一遍都发提示 → (f)、(g)；挂载永远不发提示 → (f)、(g)、(k)；卸载时把“已提示过”忘掉 → (f)、(g)；去掉 `getJobResult` 之后的卸载判断 → (m) 的成功那一种；提交路径不再发提示 → (l)。
- 实现工落地、守卫与范围指纹：见下一节。

## 7. 第 2 轮候选的实现工落地、守卫与派复审前的核对（主会话）

- 实现工（同一位，`SendMessage`）按 `worker-brief-r2.md` 两次 `cp` 整体替换，返回 PASS：门禁 `Tests  32 passed (32)`、`tsc --noEmit` 退出码 0、前端全量 `Tests  242 passed (242)`、`git diff --check` 无输出；逐项核对了相对 HEAD 的 diff 与 18 条用例的计数（7 + 1 + 1 + 2 + 1 + 2 + 1 + 1 + 2）。
- 主会话核对（02:54）：HEAD 仍是 `b3d3e12`、暂存区为空、两个文件的指纹与 `round2/target-sha256.txt` 相同（`5dd6e7d1…`、`a6da4361…`）、受保护文件前后一致（`protected-after-worker-r2.txt`）、`git status` 前后相同（`status-after-worker-r2.txt`）。
- 工作树里卡的门禁（`proto/worktree-gate-r2.txt`）：门禁 `Tests  32 passed (32)`，`tsc --noEmit` 退出码 0，前端全量 `Tests  242 passed (242)`；`git diff --check` 无输出。
- 范围指纹 `scope-before-review-r2.txt`（DIGEST `32c89436…`）。派复审时本机时间 02:55，后端没有已建立的连接。
- 第 2 轮复审的结论与入库：见下一节。

## 8. 第 2 轮独立复审与入库（主会话）

- 报告 `docs/reviews/UPSTREAM-081-002-R2-20261217-r2-independent-review.md`（02:55 至 03:15），解析器原文 `PASS P0=0 P1=0 P2=0 P3=2`（退出码 0）。复审返回后主会话核对（03:16）：HEAD 仍是 `b3d3e12`、暂存区为空、两个文件的指纹与 `round2/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r2.txt`，DIGEST `32c89436…`）、受保护文件与 `git status` 前后相同。
- 两条建议级，按规则没有改码（范围指纹一变结论就作废）：
  1. (h) 放行的那一种放的是空列表，钉不住“成功分支上卸载后不往 store 写结构化数据”。第 5 节里主会话用这条属性否定过“把判断挪到 try/catch 之后”，但卡的测试文件分辨不出两者的差别（复审员的探针能分辨）。下次动这个文件时把放行值换成带 risk_items 的报告并断言卸载后 riskItems 仍为空。
  2. 提交路径的第二个调用点（流出错后的 catch 分支）没有用例，只靠 `notify` 的默认值把守。

  两条下次动这两个文件时一并处理。
- 复审员独立做的、与主会话结论一致或补足的：41 条探针在候选上全过、在 HEAD 组件上 20 条红；第 1 轮那条 P2 的各种场景在候选上都成立（含按真实流程走一遍：卸载、回来、停止、提交新任务、旧请求这时拒绝，之后新任务照常被轮询）；completed 分支里每个 `await` 之后都有卸载判断，判断之后到写完状态之间没有 `await`；StrictMode 下四种任务状态恢复提示各恰好一条且排在收口提示之前（HEAD 上各两条）；非 StrictMode 下 `render` 返回时提示已在 store 里；`recoveryNotifiedRef` 没有找到“不该提示而提示”的路径；主会话列的 9 个变异与变红用例逐条一致，另加 4 个（3 个变红，“把失败分支的判断挪到 try/catch 之后”是等价修法）。
- 流程细节（复审员指出，记下）：vitest 默认把结果缓存写到 `<root>/node_modules/.vite/`，副本里的 `node_modules` 是指向仓库的符号链接，缓存会落进仓库的 `node_modules`；复审员给每条命令加了 `--no-cache`。以后给复审员的副本配方里写明。
- 未覆盖：热更新没有实测（React 18.3.1 下用 Suspense 隐藏再现模拟不出副作用重跑，只有按代码的推理）；任务已失效与已完成两种状态下“恢复提示恰好一条”没有用例断言，只有复审员的探针数到 1 条；没有真实浏览器，没有跑 `npm run build`。
- 复审员自己报告的过程偏差：探针里有一条断言起初写错（把 `clearSession()` 留下的欢迎消息也数了进去），改正后通过；变异脚本有两次匹配串没对上，断言在写文件之前触发，组件文件没有被写坏（每步之后都核对了指纹）。
- 入库：`write-status` 记为 done；`round1/`、`round2/` 的整文件副本去掉，只留指纹与说明。
- 入库记录：提交 `decc180`（本地，未 push；HEAD 比 `myfork/local/tradingagents-custom` 多 10 个提交）。暂存的两个前端文件与第 2 轮复审前的范围指纹逐字节相同（`subagent_guard.py index` 对照 `scope-before-review-r2.txt`，DIGEST `32c89436…`；其余 48 个暂存路径都是文档与运行档案，其中 `proto/` 下两份原始输出在入库前去掉了末尾的空行，内容没有别的改动）；`release` 无下游、未写入 TASKS.md。入库后只读核对：HEAD `decc180`，`git show HEAD:` 的两个文件指纹与复审时相同（`5dd6e7d1…`、`a6da4361…`），工作树里只剩两个别人留下的未跟踪文件（`status-after-landing.txt`）。前端：开发版在下一次热更新或刷新后生效，后端与调度器不受影响。
