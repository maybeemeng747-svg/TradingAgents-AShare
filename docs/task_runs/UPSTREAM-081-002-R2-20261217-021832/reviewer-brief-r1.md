# 独立复审派发说明 r1 —— UPSTREAM-081-002-R2（挂载恢复的三条建议级收尾）

## 一、复审对象

相对 HEAD（`b3d3e12`）的未提交 diff。代码两个路径，都是前端文件：

- `frontend/src/components/ChatCopilotPanel.tsx`（`recoverInterruptedJob` 里两处，指纹 `bcdc0305…`）
- `frontend/src/components/ChatCopilotPanel.mountRecovery.test.tsx`（7 条变 10 条，指纹 `5b3d2e39…`）

后端、Python、`useAnalysisStore`、`jobLifecycle.ts` 没有改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡状态与登记、`DATA-015-R1` 登记里关于换序的补记）、`docs/DEVLOG.md`（本卡条目，第 1 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/UPSTREAM-081-002-R2-20261217-021832/`（主会话的自述，不是证据；`task.md` 第 2 节是三条建议级与修法，第 3 节是原型验证，`round1/` 是两个文件的副本，`proto/` 里是门禁、变异与“新用例在改动前是红的”的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-081-002-R2:`；三条建议级的原文在 `docs/reviews/UPSTREAM-081-002-R1-20261214-r2-independent-review.md`，复审员当时的探针在 `docs/task_runs/UPSTREAM-081-002-R1-20261214-180151/probes/`（可以改作回归用例）。这是第 1 轮复审：PASS 就入库（本地提交，不 push），FAIL 就返工再复审（最多两轮）。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **建议级 1（开发构建下恢复提示出现两条）**：提示原来进入 `recoverInterruptedJob` 时同步发；StrictMode 把挂载副作用执行、清理、再执行一遍，两次各发一条。修法是把提示推到下一个宏任务再发（`window.setTimeout(…, 0)`），回调里先看 `signal.aborted`。主会话说：生产构建下提示仍只出现一次，只是晚一个宏任务；状态查询再慢也照常先提示。没有采用卡面举的另两种做法，理由写在 `task.md` 第 2 节（查询挂住时看不到提示；挂载级的 ref 会压掉提交路径的提示）。StrictMode 下多发出的那一次状态查询没有处理。
2. **建议级 2（`getReports` 之后没有卸载判断）**：补了 `if (signal.aborted) return false`。卸载落在取历史报告的窗口时，不再把运行态写成 completed、不再推入完成提示；运行态留给下次挂载续查。`setReport`、`setCurrentSymbol`、`onSymbolDetected` 在这之前已经写过，卡面与 R1 的设计都是这样，没有改。
3. **建议级 3（用例）**：(a) 收紧为收口提示恰好一条；新增 (f)、(g)、(h)。R1 的七条用例没有放松。
4. **原型里的数字**：卡的门禁改动前 21 passed、改动后 24 passed；`tsc --noEmit` 退出码 0；前端全量 234 条全过；新用例放到未改组件的副本里 (f)、(g)、(h) 红；5 个变异全部变红。

## 三、你自己要重跑的门禁

前端测试要 `node_modules`。实验副本里不要带 `node_modules`，用符号链接指向仓库的（只读使用，不要 `npm install`、不要 build）：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=.zcode /Users/maybee/TradingAgents-AShare/ "$COPY/"
ln -s /Users/maybee/TradingAgents-AShare/frontend/node_modules "$COPY/frontend/node_modules"
cd "$COPY/frontend"
npx vitest run src/components/ChatCopilotPanel.mountRecovery.test.tsx src/utils/jobLifecycle.test.ts   # 24 passed
npx tsc --noEmit                                                                                      # 退出码 0
```

1. 上面两条 vitest 与 tsc。
2. `npx vitest run`（前端全量，主会话在副本里是 17 个文件 234 条全过）。
3. `git diff --check`。

## 四、必须做的检查

1. **三条建议级是否真的收口**：在副本里用 HEAD 的两个文件复现——StrictMode 下恢复提示两条；已完成分支取历史报告挂起时卸载，放行后运行态被写成 completed 并推入完成提示；两处 `signal.aborted` 判断各删一处时出现两条相同的收口提示而门禁仍绿。再换上本卡的文件确认三件事都不再发生。
2. **延迟发提示的后果**：(a) 生产构建（不包 StrictMode）下提示仍只出现一次，位置与时机相对改动前只差一个宏任务；(b) 提交路径的两处调用（`ChatCopilotPanel.tsx` 里 `recoverInterruptedJob` 的另外两个调用点，约 803、821 行）提示照常出现；(c) 定时器触发前组件已卸载、或用户已点“停止”时，回调不发提示也不报错；(d) 定时器触发时 `currentJobId` 已被另一次运行替换——回调里用的是调度时捕获的 `currentJobId`，提示里的任务号会不会是旧的；(e) 卸载后 `window.setTimeout` 的回调在真实浏览器里会不会撞上已卸载组件的 store 写入。
3. **新加的卸载判断的后果**：卸载落在取历史报告的窗口时，`setReport` 已经写过而运行态仍是 running——下次挂载续查会不会重复写、重复推完成提示；`onSymbolDetected` 被调用过一次之后会不会再被调用；有没有哪条路径让运行态永远停在 running（用户点“停止”能不能解除）。
4. **用例是否空转**：变异至少——去掉 `getJobStatus` 之后的卸载判断；去掉 catch 里的卸载判断；去掉 `getReports` 之后新加的判断；提示改回同步发；去掉延迟回调里的 `signal.aborted` 判断。逐个确认有变红的用例并报出是哪条。主会话的结果在 `proto/mutation-r1.txt`，你要自己得一遍。
5. **R1 的七条用例没有放松**：测试文件相对 HEAD 的 diff 里，原有断言只有 (a) 那一处变严，没有删掉的断言。
6. **卡面禁区**：状态机的收口规则（什么情况下算 completed、failed）、`useAnalysisStore`、`jobLifecycle.ts`、后端没有改；没有重构。
7. **文档**：卡的登记（含给 `DATA-015-R1` 的换序补记）、DEVLOG、`task.md` 的说法与事实是否一致；数字（7 变 10、21 变 24、234、5 个变异）对不对。
8. 三个视角再走一遍：实现者；用户操作（开发版面板刷新后看到几条提示；离开页面再回来；任务在取历史报告时离开又回来）；风控与数据真实性（这张卡不碰交易逻辑；确认不会出现“无报告的完成”或重复提交昂贵分析）。
9. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络**：不 `npm install`、不 build、不请求任何接口；vitest 与 tsc 只读本地文件。探针脚本如果用到定时器或网络相关的替身，先确认不会走到真实网络。
- 只读；实验只在 `mktemp -d` 的临时副本里做（配方见第三节），跑完删掉；`frontend/node_modules` 用符号链接，不要复制、不要修改仓库里的 `node_modules`。临时文件也只放在那个目录里——不要用 `mkdir -p` 或 `tempfile.mkdtemp` 在它之外建目录或文件。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑 Python 测试（这张卡没有 Python 改动；仓库工作树里也不要跑 `pytest`）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围”的事项（StrictMode 下多发出的一次状态查询、`setReport` 在卸载窗口之前已写入），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 02:22，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。
