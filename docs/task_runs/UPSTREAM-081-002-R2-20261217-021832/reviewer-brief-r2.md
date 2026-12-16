# 独立复审派发说明 r2 —— UPSTREAM-081-002-R2（挂载恢复的三条建议级收尾）

这是第 2 轮复审，也是规则允许的最后一轮：第 1 轮判了 FAIL，这是返工之后的候选。PASS 就入库（本地提交，不 push）；再 FAIL 就停下标 `NEEDS_HUMAN`，报孟。你没有读过第 1 轮的报告也可以照常工作——该核实的东西都在下面；想看的话它在 `docs/reviews/UPSTREAM-081-002-R2-20261217-r1-independent-review.md`，里面的事实同样要你自己再得一遍。

## 一、复审对象

相对 HEAD（`b3d3e12`）的未提交 diff。代码两个路径，都是前端文件：

- `frontend/src/components/ChatCopilotPanel.tsx`（指纹 `5dd6e7d1…`。相对 HEAD：`recoverInterruptedJob` 多一个参数 `notify = true`，提示改成 `if (notify) pushSystem(…)`，仍是同步发；组件里多一个 `recoveryNotifiedRef`；挂载副作用里多两行，把 `notify` 传成 `!recoveryNotifiedRef.current`；已完成分支里 `getReports` 之后与它的 `catch` 里各一条 `if (signal.aborted) return false`）
- `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`（指纹 `a6da4361…`，7 条变 18 条）

后端、Python、`useAnalysisStore`、`jobLifecycle.ts` 没有改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡的状态、登记、复审记录、`DATA-015-R1` 登记里关于换序与 `UPSTREAM-1208-005` 的补记）、`docs/DEVLOG.md`（本卡条目已按第 2 轮候选重写，第 2 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/`（主会话的自述，不是证据；`task.md` 第 2 节是第 2 轮候选的修法，第 3、4 节是已被取代的第 1 轮候选及其验证，第 5 节是第 1 轮复审与返工，第 6 节是返工后的验证；`round1/`、`round2/` 是两轮目标文件的副本；`proto/` 里是两轮的门禁、变异与“新用例在改动前是红的”的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-081-002-R2:`；三条建议级的原文在 `docs/reviews/UPSTREAM-081-002-R1-20261214-r2-independent-review.md`，复审员当时的探针在 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/probes/`。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **第 1 轮的 P2 与返工**：第 1 轮候选只在 `getReports` 成功返回之后加了卸载判断，它的 `catch` 吞掉异常后照样往下写——卸载落在同一窗口而取历史报告随后失败时仍把运行态写成 completed；卸载后重新挂载并提交新任务，旧任务迟到的失败会把新任务收口，刷新后还原成“没有任务”。第 2 轮候选在 `catch` 里补了同一条判断。主会话没有采用第 1 轮复审员试过的“把判断挪到 try/catch 之后”：那样成功分支上卸载后还会先往 store 写一次结构化数据（`setStructuredData`），现在成功分支上的判断仍在它之前。
2. **第 1 轮的 P3（定时器）与返工**：提示不再放进 `window.setTimeout`，改回进入 `recoverInterruptedJob` 时同步发，排在任何收口提示之前（与 HEAD 一样）；`recoverInterruptedJob` 多一个参数 `notify`（默认为真）。挂载副作用里用 `recoveryNotifiedRef` 记住本次挂载是否已经提示过，StrictMode 的第二遍执行把 `notify` 传成假。提交路径的两个调用点不带这个参数，照常发。这是卡面实现要点第 1 条举的做法之一（“在副作用里记住本次挂载是否已经提示过”）。主会话说：没有定时器之后，先后顺序重新由代码保证，卸载后不再有回调往 store 写提示。
3. **第 1 轮的其余三条 P3**：(g) 不再用假定时器、不再断言“此刻为 0 条”，只断言恰好一条；(f) 多一句“恢复提示排在失败提示之前”；DEVLOG 里运行档案路径的重复前缀、运行档案里不存在的 `proto/tsc-copy-r1.txt` 引用与多写一遍前缀的状态行，都已改准。
4. **用例**（18 条）：(a) 收紧为恰好一条收口提示；(f) 服务端已是 failed 时失败提示与恢复提示各恰好一条、恢复提示在前；(g) 任务仍在运行时恢复提示恰好一条；(h) 取历史报告挂起时卸载，之后成功或失败，运行态仍是 running、没有完成提示；(i) 卸载后重新挂载并跑新任务，旧任务迟到的取历史报告失败不能把新任务收口；(j) 取历史报告挂起时点“停止”，之后成功或失败都保持已停止、没有完成提示；(k) 不带 StrictMode 时恢复提示恰好一条；(l) 提交路径回查时仍发恢复提示；(m) 取任务结果挂起时卸载，之后成功或失败都不写完成。(m) 与 `getJobResult` 之后那一处判断是 R1 的，第 1 轮候选没有给它的用例，这次一并钉住，不改代码。R1 的七条用例除 (a) 的断言强度外没有改。
5. **原型里的数字**：卡的门禁改动前 `21 passed`、第 2 轮候选 `32 passed` 连跑三次；`tsc --noEmit` 退出码 0；前端全量 242 条全过；测试文件单独连跑 20 次全过。把第 2 轮候选的测试文件放到未改组件的副本里，(f)、(g)、(h) 两条、(i)、(j) 两条共 7 条红；(k)、(l)、(m) 两条在改动前后都是绿的。9 个变异全部变红：去掉 `getJobStatus` 之后的卸载判断 → (f)；去掉 `catch` 里的卸载判断 → (a)；去掉取历史报告成功分支的判断 → (h)、(j) 的成功那两种；去掉失败分支的判断 → (h)、(i)、(j)；挂载副作用每一遍都发提示 → (f)、(g)；挂载永远不发提示 → (f)、(g)、(k)；卸载时把“已提示过”忘掉 → (f)、(g)；去掉 `getJobResult` 之后的卸载判断 → (m) 的成功那一种；提交路径不再发提示 → (l)。
6. **没有处理的**（第 1 轮复审员列过、这次仍成立）：StrictMode 下状态查询仍是两次；`setReport`、`setCurrentSymbol`、`onSymbolDetected` 在取历史报告之前已经写过，重新挂载会各再写一次（同一标的、幂等）；离开页面落在取历史报告窗口时，运行态保持 running 直到再次进入分析页，期间 Dashboard 状态卡显示“分析中”（卡面实现要点第 3 条要求的语义）。另有一条主会话自己想到、没有在真实浏览器验证的：开发模式热更新（Fast Refresh）会重跑副作用并保留 ref，所以改代码热更新之后不会再发一条恢复提示——HEAD 上这种情况会重发。你认为其中哪一条不该这样处置，就算发现。

## 三、你自己要重跑的门禁

前端测试要 `node_modules`。实验副本里不要带 `node_modules`，用符号链接指向仓库的（只读使用，不要 `npm install`、不要 build）：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=.zcode /Users/maybee/TradingAgents-AShare/ "$COPY/"
ln -s /Users/maybee/TradingAgents-AShare/frontend/node_modules "$COPY/frontend/node_modules"
cd "$COPY/frontend"
npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts   # Tests  32 passed (32)
npx tsc --noEmit                                                                                      # 退出码 0
```

1. 上面两条 vitest 与 tsc。
2. `npx vitest run`（前端全量，主会话在副本里是 17 个文件 242 条全过）。
3. `git diff --check`。

## 四、必须做的检查

1. **第 1 轮的 P2 是否真的收口**：把第 1 轮复审员用的那几个场景在候选上重跑——卸载落在取历史报告的窗口、随后拒绝（StrictMode 与非 StrictMode）；同一路径先点“停止”再拒绝；卸载后重新挂载并跑新任务、旧任务那次挂起的 `getReports` 这时拒绝（新任务的运行态必须仍是 running、`isAnalyzing` 为真、没有多出的完成提示，刷新后的还原也不能变成“没有任务”）；停止后放行与拒绝。再逐条确认 completed 分支里每个 `await` 之后都有卸载判断（`getJobStatus`、`getJobResult`、`getReports` 的成功与失败），以及 `catch` 里那一条判断在 `signal.aborted` 为假时确实不拦（历史报告回填失败照旧保留主报告正文并收口）。
2. **提示**：StrictMode 下任务已失效、已失败、已完成、仍在运行四种情况恢复提示各恰好一条（第 1 轮复审员数到的是两条）；非 StrictMode 下同步发出、排在最前；提交路径的两个调用点（`recoverInterruptedJob` 的另外两个调用处）照常各一条；真实卸载再挂载会再提示一次（那是一次新的挂载）；定时器相关的几个场景（定时器触发前卸载、定时器触发前点“停止”、恢复在提示发出前就结束）现在不再有定时器——确认没有任何回调会在卸载后往 store 写提示；恢复提示在收口提示之前这一先后由代码保证；(g) 不再把“必须异步”写死。
3. **`recoveryNotifiedRef` 的语义**：它什么时候置真、会不会在同一实例上被重置；有没有“该提示而没有提示”的路径（同一次挂载里再次进入挂载恢复、热更新、`recoverInterruptedJob` 因没有任务号而提前返回的那一次）与“不该提示而提示”的路径；提交路径的两个调用点有没有被它影响。
4. **用例是否空转**：第二节第 5 条列的 9 个变异你要自己得一遍，逐个确认变红的用例与主会话说的一致；(i)、(j)、(k)、(l)、(m) 各自钉住什么；(m) 两条与 (k)、(l) 在改动前后都是绿的——确认它们钉的是 R1 既有的判断与生产行为，不是空转（去掉 `getJobResult` 之后的判断、把 `notify` 的默认值改掉，各自要变红）。
5. **R1 的七条用例没有放松**：测试文件相对 HEAD 的 diff 里，原有断言只有 (a) 那一处变严，没有删掉的断言。
6. **卡面禁区**：状态机的收口规则（什么情况下算 completed、failed）、`useAnalysisStore`、`jobLifecycle.ts`、后端没有改；没有重构。
7. **文档**：卡的登记与复审记录、`DATA-015-R1` 登记里的补记、DEVLOG、`task.md` 的说法与事实是否一致；数字（18 条、21 变 32、234 变 242、7 条红、9 个变异）对不对；第 1 轮复审指出的三处文档笔误（DEVLOG 里运行档案路径的重复前缀、`task.md` 里不存在的 `proto/tsc-copy-r1.txt` 与多写一遍前缀的状态行）是否都改了，还是只改了其中几处；卡面复审记录对第 1 轮报告的转述有没有走样。
8. **既有约束**：后端、Python 没有任何文件被改；全程离线。
9. 三个视角再走一遍：实现者；用户操作（开发版面板刷新后看到几条提示、先后顺序；离开页面再回来；任务在取历史报告或取结果时离开又回来；在这两个窗口点“停止”）；风控与数据真实性（这张卡不碰交易逻辑；确认不会出现“无报告的完成”、重复提交昂贵分析，或仍在运行的任务不再被跟踪）。
10. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络**：不 `npm install`、不 build、不请求任何接口；vitest 与 tsc 只读本地文件。探针脚本如果用到定时器或网络相关的替身，先确认不会走到真实网络（需要 `api.getReports` 之类时一律替换成假的）。
- 只读；实验只在 `mktemp -d` 的临时副本里做（配方见第三节），跑完删掉；`frontend/node_modules` 用符号链接，不要复制、不要修改仓库里的 `node_modules`。临时文件也只放在那个目录里——不要用 `mkdir -p` 或 `tempfile.mkdtemp` 在它之外建目录或文件。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑 Python 测试（这张卡没有 Python 改动；仓库工作树里也不要跑 `pytest`）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。
- 在仓库工作树里不要跑任何测试；只读核对用 `git status`、`git diff`、`shasum` 就够。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围”的事项（第二节第 6 条），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 第 1 轮已经提过、返工没有改、主会话也没有承诺要改的事项，放在“未覆盖”里，不重复计成发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 02:55，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。本轮是规则里“FAIL 后返工再复审，最多两轮”的第 2 轮。
