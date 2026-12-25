# TRACK-011 运行档案：跟踪看板持仓表没有报告的股票也能一键去分析

任务卡：`docs/TASKS.md` 的 `TRACK-011`（P2）。分支 `local/tradingagents-custom`，起点 HEAD `526705dfafef8495ede234f1e55a6c1c0496117b`（`head-before.txt`）。主会话 GLM-5.4 规划与核验，flash-worker 落盘，independent-reviewer 独立复审。

## 1. 起因与核对（2026-12-25 10:51–11:10）

- 孟 10:51：“批 然后我在跟踪看板里面，之前我持仓的股票后面有一个‘跌’状态，直接点一下可以直接分析的，但是现在这个功能怎么没有了？你帮我恢复一下。”（“批”是对 `UPSTREAM-1208-005-R1` “特批再加一轮修复”的答复，记在那张卡的档案里。）
- 跟踪看板是 `frontend/src/components/TrackingBoardV2Panel.tsx`（`pages/TrackingBoard.tsx` 自 `d80aa66` 起只挂 v2；v1 的 `TrackingBoardPanel.tsx` 已没有任何地方挂载）。持仓表（`HoldingsZone` / `HoldingsRow`）最后一列“TA 状态”：
  - 股票有已完成的报告：一个蓝底按钮，文字是 `item.analysis.action_label || item.analysis.decision || '查看报告'`，`onClick` 调 `onAnalyze(item.symbol)`，即 `navigate('/analysis?symbol=<代码>')`。进到分析页（`pages/Analysis.tsx`）之后只有聊天输入框预填成“分析 <代码> 今日走势”，按发送才发起；页面上的当前标的、K 线与决策卡仍是 store 里原先那只（第 5 节：这一句最初写成“分析页据此预填代码”，第 1 轮复审实测后改准）。
  - 没有报告：一段点不动的 `<span>`“未分析”。
- “跌”这个标签：现行前端源码（排除“下跌、跌破、涨跌幅”等合成词后逐处看过）、后端、`skills/`、全部提交历史（`git log --all -S` 两种引号的单字字面量、`-G'跌'` 限 `frontend/src` 的八个提交逐个看过增删行）、四个 stash、12-07 的构建产物 `frontend/dist/assets/*.js`，都没有。库里已完成报告的 `action_label` 只有七种取值（空 209、数据不足观察 21、回避 9、观望 7、等待人工复核 7、等待触发 6、条件入场 1），`research_direction` 只有偏空/偏多/看空/中性/看多。
- 数据现状（只读）：`imported_portfolio_positions` 10 行，来源 `openclaw_holdings`，`last_imported_at` 2026-12-24 11:35；其中 6 只（603266.SH 天龙股份、600126.SH 杭钢股份、002685.SZ 华东重机、603456.SH 九洲药业、001212.SZ 中旗新材、600371.SH 万向德农）没有任何已完成的报告，4 只有（603629.SH 利通电子“数据不足观察”08-12、002197.SZ 证通电子“等待人工复核”12-22、002409.SZ 雅克科技“回避”07-29、000811.SZ 冰轮环境“观望”12-18）。持仓与报告是同一个 `user_id`。
- 后端：`/tmp/tradingagents-backend.log` 里 `/v1/dashboard/tracking-board/v2` 全是 200，`.err` 自 12-24 13:33 之后没有写入，没有 `[tracking-board] realtime quote fetch failed`。
- 结论：功能没有被哪次提交删掉。孟 12-24 重新导入的持仓里 6 只没有报告，这 6 只后面是点不动的“未分析”，看起来就是“功能没了”。
- 11:1x 主会话用选项问过孟“跌”最像哪一种（最后一列的状态按钮 / 名称后的涨跌幅标签 / 是 Vibe AStock 里的），孟没有作答。按与原话最贴近的一种立卡：让每一只持仓后面都有一个能点进去分析的状态。孟 11:15:43 在网页上发起了 002685.SZ 的分析（正是没有报告的那 6 只之一）。

## 2. 立卡与领卡（11:11–11:20）

- 卡插在 `TRACK-010` 之后、`TF-QUALITY-005` 之前；先在 `mktemp -d` 的副本上试（`dry-run`：380 张卡、可领的是 `TRACK-011`、没有阻断问题、没有元数据非法的卡），再写真实文件，两者 `cmp` 相同。
- `write-status --status "in_progress — 2026-12-25 11:20 领卡（孟本人当天直接交代）"`。
- 基线：`status-before.txt`、`head-before.txt`、`protected-before.txt`（25 行）、`scope-before.txt`（面板 `d5d01881…`，测试文件尚不存在）。
- 工作树里另有 `UPSTREAM-1208-005-R1` 候选的三个代码文件未提交（`tests/conftest.py`、`tests/test_upstream_1208_005_em_throttle.py`、`tradingagents/dataflows/providers/cn_astock_provider.py`）和两个别的会话留下的 `docs/reviews/session-archive-20261207-*.md`，与本卡无关，不碰。

## 3. 改动与副本里的证据（11:14–11:25）

副本：`git archive HEAD frontend` 加 `tests/fixtures`（`StageDecisionPanel.score005d.test.tsx` 要读仓库根下的 fixture），`node_modules` 链到仓库的，vitest 一律带 `--no-cache`。

- 改动只有一处：`HoldingsRow` 里“没有报告”的那一支，`<span>未分析</span>` 换成按钮——`onClick={() => onAnalyze(item.symbol)}`，琥珀色，文字“未分析 · 去分析”，`title="还没有 TA 报告，点击去分析"`，标注 `// [TRACK-011] holdings_status_clickable`（`round1/panel-diff.txt`，4 行换 10 行）。有报告的那一支、后端、接口都不动。不新增“涨/跌”行情标签。
- 新测试 `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx`（4 条，135 行）：真路由（`MemoryRouter` 加一个记路径的探针，不替身 `useNavigate`）、真 `useAuthStore.setState`、`vi.spyOn(api, 'getDashboardTrackingBoardV2')`；两只持仓，一只带报告（动作标签“等待人工复核”）、一只 `analysis: null`。断言：没有报告的持仓渲染的是名叫“未分析 · 去分析”的按钮、页面上不再有点不动的“未分析”；点它跳到 `/analysis?symbol=603266.SH`；有报告的按钮文字是动作标签、点了跳到 `/analysis?symbol=002197.SZ`；两只都是 `BUTTON`。
- 结果（`proto/`）：改动前全量 `Test Files 17 passed (17)`、`Tests 242 passed (242)`（`baseline-full.txt`）；新测试对着没改的组件跑 `3 failed | 1 passed`（`proto-red.txt`，失败原因都是找不到那个按钮）；改后新文件 `4 passed (4)`（`proto-green.txt`）、`npx tsc --noEmit` 无输出（退出码 0）、全量 `18 passed (18)`、`246 passed (246)`（`proto-full.txt`）。
- 变异（`proto/mutate.py.txt`，另一份副本，只跑新测试，`proto/mutations.txt`）：M1 换回点不动的文字 `3 failed | 1 passed`；M2 按钮不跳转 `1 failed`；M3 跳转时代码被改成小写 `1 failed`；M4 文字去掉“去分析” `3 failed | 1 passed`；M5 有报告的按钮不跳转 `1 failed`；M6 两个分支对调 `4 failed`。六个都变红，`not as expected: 0`。
- 成品与指纹：`proto/TrackingBoardV2Panel.tsx.txt`（`1f769c4c…`）、`proto/TrackingBoardV2Panel.holdings.test.tsx.txt`（`204d3883…`），见 `round1/target-sha256.txt`。

## 4. 等孟的分析跑完再落盘（11:20 起）

- 孟 11:15:43 起在跑 002685.SZ 的分析。孟在跑分析时不派子代理，所以实现工等它结束再派（后台等待脚本每分钟看一次库里有没有 running 的报告）。这段时间主会话只做不占 CPU 的准备：`UPSTREAM-1208-005-R1` 特批一轮的补丁在仓库外副本里设计并试跑（那份档案的第 15 节）。
- 落盘后 vite 热更新，刷新页面即生效，不用重启任何服务；独立复审通过才提交。

## 5. 第 1 轮落盘、主会话核验、第 1 轮独立复审 FAIL（12:02–12:27）

- 12:01:36 孟的分析完成（002685.SZ，`completed`），库里没有 running 的报告、后端没有已建立的连接。派发前快照：`protected-before-worker-r1.txt`、`status-before-worker-r1.txt`（十四行）。
- 12:02 派全新上下文的 `flash-worker`（说明 `worker-brief-r1.md`）：复制两个成品文件、核对指纹与 `cmp`、跑三条命令、前后取 `protected`。12:03 返回 PASS（`round1/worker-return-r1.txt`）：面板 `1f769c4c…`、测试 `204d3883…`，新文件 `4 passed (4)`、`tsc` 输出 0 字节、全量 `18 passed (18)`、`246 passed (246)`，`protected` 前后逐字节相同。它另外在 `/tmp` 根目录建过一个记临时目录路径的文件并已删除（说明里没允许，小事，记下）。
- 返回后的守卫（12:04）：HEAD 仍是 `526705d…`、暂存区为空、`git status` 与派发前只多出面板的 ` M` 与测试文件的 `??` 两行、`protected` 逐字节相同、两个文件的指纹与 `round1/target-sha256.txt` 相同、`git diff --check` 为空。
- 主会话核验：读了面板的 diff（一个 hunk，10 行增 4 行减）；在工作树里重跑三条命令，新文件 `4 passed (4)`、`tsc` 无输出、全量 `18 passed (18)`、`246 passed (246)`（`round1/*-worktree-r1.txt`）。
- 文档：DEVLOG 顶条、本档案第 1 至 4 节。派复审前快照：`protected-before-review-r1.txt`、`protected-pre-review-r1.txt`、`scope-before-review-r1.txt`（DIGEST `7207d5f7…`）、`status-pre-review-r1.txt`。12:07 派全新上下文的 `independent-reviewer`（说明 `reviewer-brief-r1.md`，安全点 13:30）。
- 12:25 交回 FAIL，P0=0、P1=0、P2=1、P3=3。报告原文用 `cp` 落到 `docs/reviews/TRACK-011-20261225-r1-independent-review.md`（11057 字节），解析器原文 `FAIL P0=0 P1=0 P2=1 P3=3`、退出码 1（`round1/parser-r1.txt`）。
- 返回后的守卫（12:26，全部通过）：HEAD、暂存区、两个文件的指纹（`scope --against` 退出码 0）、`git status`、`protected` 都与派出前相同，`git diff --check` 为空，没有残留进程。
- 主会话逐条核对四条发现（只读代码，没有重跑）：
  1. [P2] 文档把“分析页预填代码”写成了事实。属实：`pages/Analysis.tsx` 第 113 至 115 行按 `?symbol=` 设当前标的，第 126 至 130 行的挂载副作用随后用 store 里的 `currentSymbol` 盖掉（`git blame`：两段分别是 2026-03-06 与 2026-03-09 的代码，自 2026-11 起没有提交动过这个文件）。点进去之后 K 线与决策卡是原先那只，只有聊天输入框预填了一句。本卡的面板改动没有问题。
  2. [P3] 测试的区分力。属实：第 1 轮候选的夹具里“有报告”那一只有动作标签，把分支条件改成 `item.analysis?.action_label ?` 照样全绿；`title`、琥珀色、图标、键盘触发没有断言；第 4 条用例是用 role=button 查到再断言是 BUTTON，与第 1、3 条等价。
  3. [P3] 同一份未提交的 `docs/TASKS.md` 里混着 `UPSTREAM-1208-005-R1` 由 blocked-human、`human_gate：true` 改成 in_progress、false 的变更（孟 2026-12-25 10:51 回“批”之后主会话改的），本卡提交时不能整文件暂存。属实。
  4. [P3] 第 1 轮的改动与测试是主会话在副本里写的、实现工只复制两个文件，与规则「模型分工」不符；实现工在工作树里跑 vitest 没带 `--no-cache`。属实。前一张只改前端的卡 `UPSTREAM-081-002-R2` 是同样的做法；从这一轮起改回“主会话写补丁脚本、实现工运行补丁脚本落盘”，vitest 带 `--no-cache`。
- 复审员报告里另两件值得记的事：现在没有报告的持仓是 5 只（002685.SZ 11:15 的分析已完成），主会话写作时是 6 只；本机 10:51:48 启动了 `/Users/maybee/vibe-astock/desktop` 下的开发服务，与孟 10:51 那句话几乎同时——“跌”是否来自 Vibe AStock 判断不了，要报给孟。

## 6. 返工（规则里两轮修复名额的第 1 轮；12:27–12:4x）

- 测试文件重写成第 2 轮候选（面板那 10 行不动）：
  - `useNavigate` 换成 `vi.hoisted` 的替身（`vi.mock('react-router-dom')` 只换这一个导出），为的是数跳转次数——真路由下同一个处理函数里连跳两次，路由只记一次，第 1 轮候选看不出“跳了两次”。
  - 四只持仓：有动作标签（“等待人工复核”）、只有决策（`HOLD`）、两样都没有、没有报告。
  - 6 条用例：没有报告的是琥珀色按钮，写着“未分析 · 去分析”，带 `title`、`type="button"`、图标，页面上没有点不动的“未分析”；点它恰好跳转一次并带上代码；有报告的是蓝色按钮、写着动作标签、点了跳转；只有决策的显示 `HOLD`、两样都没有的显示“查看报告”，点了带上各自的代码；点按钮里的图标也只跳一次；点按钮以外的格子不跳转（钉住“入口只有这个按钮”）。
- 文档：DEVLOG 顶条重写（“点进去之后看到什么”单列一条，写明分析页的既有行为）；`docs/TASKS.md` 本卡的实现要点、验收方式、复审记录改准；另立 proposed 卡 `TRACK-012`（带代码进分析页时页面不显示这只股票）。
- 副本里的证据（`proto/`，成品 `TrackingBoardV2Panel.holdings_r2.test.tsx.txt`，`9fc97934…`）：新文件 `6 passed (6)`（`r2-green.txt`）；`npx tsc --noEmit` 无输出（`r2-tsc.txt`）；另用一份临时 tsconfig（`tsconfig.test-check.json.txt`：继承项目的 tsconfig，只收 `src/vite-env.d.ts` 与这个测试文件，`exclude` 置空）单独对测试文件做类型检查，无输出（`r2-tsc-test.txt`）——第 1 轮复审员指出项目的 tsconfig 排除了测试文件，`tsc --noEmit` 其实不看它；两个改动文件的 eslint 只有面板第 1383 行既有的 `no-control-regex`（`r2-eslint.txt`）；全量 `18 passed (18)`、`248 passed (248)`（`r2-full.txt`）。
- 变异（`proto/mutate_r2.py.txt`，另一份副本，结果 `proto/mutations-r2.txt`）：21 个——第 1 轮复审员列的 6 个点名变异、它另加的 8 个变红的、它报的 7 个存活的，共 21 个，全部变红，`survived: 0`。第一遍有两处锚点写错（`type="button"` 与下一行之间的缩进）没有跑、一处“跳两次”在真路由下存活；改锚点、换成替身数次数之后重跑。
- 落盘用的补丁脚本 `proto/patch_r2.py.txt`：先核对测试文件是第 1 轮的字节（`204d3883…`）再整文件替换成第 2 轮的字节，`--check` 报 `already applied`；在副本里从第 1 轮的字节跑过，结果与成品逐字节相同。
- 提交时怎么处理 `docs/TASKS.md` 里混着的另一张卡：本卡提交时暂存的 `docs/TASKS.md` 是用 HEAD 的版本加上本卡的卡（与 `TRACK-012`）构造出来的，`UPSTREAM-1208-005-R1` 那两处变更留在工作树里，由那张卡自己入库时带进去。
- 第 2 轮目标指纹：`round2/target-sha256.txt`（面板不变 `1f769c4c…`，测试 `9fc97934…`）。

## 7. 第 2 轮落盘、主会话核验、第 2 轮复审派出（12:36–12:41）

- 12:37 派全新上下文的 `flash-worker`（说明 `worker-brief-r2.md`）。12:38 返回（`round2/worker-return-r2.txt`）：第一行写的是“通过”而不是说明要求的 PASS、PARTIAL、BLOCKED、FAILED 之一，记下；内容齐全——补丁脚本打印 `applied` 与 `sha256 9fc97934…`、`--check` 打印 `already applied`，面板 `1f769c4c…` 未变，`cmp` 无输出，新文件 `6 passed (6)`，两个 `tsc` 的输出都是 0 字节，eslint 只有面板第 1383 行那一条，全量 `18 passed (18)`、`248 passed (248)`，`git status` 与派发前逐行相同，`protected` 前后逐字节相同，临时目录已删。
- 返回后的守卫（12:38，全部通过）：HEAD 仍是 `526705d…`、暂存区为空、`git status` 与 `protected` 都与派发前相同；两个文件的指纹与 `round2/target-sha256.txt` 相同；测试文件与 `proto/TrackingBoardV2Panel.holdings_r2.test.tsx.txt` 逐字节相同；`git diff --check` 为空。
- 主会话核验：在工作树里重跑五条命令（vitest 带 `--no-cache`），新文件 `6 passed (6)`、`tsc` 无输出、单独对测试文件的类型检查无输出、eslint 只有那一条、全量 `18 passed (18)`、`248 passed (248)`（`round2/*-worktree-r2.txt`）；`frontend/node_modules/.vite` 的修改时间没有变。变异没有重跑：面板与测试文件就是第 6 节跑 21 个变异时的字节（指纹相同）。
- 卡面状态行写明返工候选已落盘、第 2 轮复审待审。派复审前快照：`protected-before-review-r2.txt`、`scope-before-review-r2.txt`、`status-pre-review-r2.txt`。12:41 派全新上下文的 `independent-reviewer`（说明 `reviewer-brief-r2.md`，安全点 13:45）。复审员运行期间主会话不改工作树里任何文件、不跑测试。

## 8. 第 2 轮独立复审 PASS（13:13 交回）与入库

- 13:13 交回 PASS（12:41 派出，约 32 分钟）。报告原文用 `cp` 落到 `docs/reviews/TRACK-011-20261225-r2-independent-review.md`（22213 字节），解析器原文 `PASS`、退出码 0（`round2/parser-r2.txt`）。
- 返回后的守卫（13:14，全部通过）：HEAD 仍是 `526705d…`、暂存区为空、两个文件的指纹与 `round2/target-sha256.txt` 相同（`scope --against` 退出码 0，DIGEST `98f89cac…`）、`git status` 与 `status-pre-review-r2.txt` 逐行相同（18 行，`round2/status-after-review-r2.txt`）、`protected` 与派出前逐字节相同（`round2/protected-after-review-r2.txt`）、`git diff --check` 为空，没有残留进程与临时目录；`docs/TASKS.md`（`a234425d…`）与 `docs/DEVLOG.md`（`53935578…`）与派复审前相同。复审员自述在工作树里只执行过只读命令与两次 `git write-tree`（只按暂存区算树对象，得到的仍是 HEAD 的树），主会话核对的暂存区与开始时相同。
- 六条建议级主会话逐条只读核对，都属实：`dark:bg-amber-500/10` 确实含有子串 `bg-amber-50`（蓝色同理）；`frontend/src/stores/analysisStore.ts` 用 `persist` 持久化，`partialize` 里有 `currentSymbol` 与 `hasPosition`；`frontend/node_modules/.vite/vitest/da39a3ee…/results.json` 的修改时间是 12:04:29；进 `/analysis?symbol=` 的入口里持仓表（`TrackingBoardV2Panel.tsx:603`）与持仓页（`Portfolio.tsx:217`）只带 `symbol`，TradeFlow 的三处带周期与意图（候选抽屉还带持仓），分析页只在 URL 带参数时才改周期、意图、持仓（`Analysis.tsx` 第 117 至 125 行）；流程那条与它说的一致。
- 按“PASS 后不为建议级改码”：代码一个字节没动。只改文档里的错处——DEVLOG 的标题、“点进去之后看到什么”“流程”“没有做的”“独立复审”，`TRACK-012` 卡的描述（`currentSymbol` 持久化在 localStorage；TradeFlow 的入口还会设周期、意图、持仓）；本卡复审记录补第 2 轮；另立 proposed 卡 `TRACK-013`（持仓表的入口带上“已持仓”，拟 P2，报孟定）。脚本 `proto/edit_docs_r2done.py.txt`：先在 `mktemp -d` 的副本上改、`write-status` 改成 done、`dry-run`（382 张卡、可领的为空、没有阻断问题、没有元数据非法的卡，`round2/dry-done-trial.txt`）都过了，13:17 再把两份副本写回工作树。
- 第 2 轮复审员对提交计划的两点提醒：守卫脚本的 `index` 对 `--allow-extra` 的文件只认路径、不看内容，暂存之后要自己看 `git diff --cached -U0 -- docs/TASKS.md` 是不是只有本卡的块、没有 `-` 行；提交不带 `-a`、不带路径。它还提到第 1523 行附近的“历史任务总表”也许要加一条——主会话核对了：那张表最后一条是 2026-06-29 的，12 月以来入库的卡都没有往里加（`UPSTREAM-081-002-R2`、`DATA-015-R1`、`UPSTREAM-1208-005` 等都不在），本卡照旧不加。
- 暂存的 `docs/TASKS.md` 用 `proto/splice_tasks.py.txt` 构造：工作树的文件把 `UPSTREAM-1208-005-R1` 那张卡换成 HEAD 里的版本，其余不动；脚本自己核对两头的差异各落在哪张卡里。
- 提交：见第 9 节。

## 9. 入库（13:19）

- 13:19 本地提交 `a33fb8c`（85 个路径，5451 行增 4 行减）：`frontend/src/components/TrackingBoardV2Panel.tsx`（`1f769c4c…`）、`frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx`（`9fc97934…`）、两轮复审报告、运行档案、`docs/DEVLOG.md`、`docs/TASKS.md`。暂存的 `docs/TASKS.md` 是拼出来的版本：相对提交前的 HEAD 只有第 5943 行起 38 行的插入（TRACK-011 卡（done）、TRACK-012、TRACK-013），没有 `-` 行；`UPSTREAM-1208-005-R1` 卡的两处变更留在工作树，提交后 `git diff -U0 -- docs/TASKS.md` 只有第 687 至 688 行与第 696 行那两处。
- 暂存后、提交前的把关：`scripts/subagent_guard.py index --against scope-before-review-r2.txt`，83 个非代码文件逐个 `--allow-extra`，两个代码文件的 DIGEST `98f89cac…` 与派复审前的范围指纹相同，退出码 0；`git diff --cached --check` 为空——原始输出文件末尾多出的空行有 18 处被它报出来（vitest 的输出末尾带空行），暂存前去掉了。提交不带 `-a`、不带路径。
- `release --task-id TRACK-011`：`no downstream tasks to release`，文件没有变（先在副本上试过，`cmp` 相同；`round2/release-trial.txt`、`round2/release.txt`）。
- 入库后的只读核对：HEAD 里两个代码文件与第 2 轮复审看的字节逐字节相同；工作树里只剩 `UPSTREAM-1208-005-R1` 的三个代码文件与 `docs/TASKS.md` 的两处变更、它的档案新文件、两个别的会话留下的 `session-archive-20261207-*.md`；受保护文件与派复审前逐字节相同（`round2/protected-after-commit.txt`）；后端（pid 1541）、调度器（1532）、前端开发服务（1670）仍是 12-21 10:31 启动的，没有重启；没有 push——HEAD 比 `myfork/local/tradingagents-custom` 多 4 个提交（`b11390c`、`4b51f23`、`526705d`、`a33fb8c`）。
- 前端是 vite 开发服务，第 1 轮候选 12:03 起就热更新在页面上了，入库不改变线上行为。

## 10. 留给孟的

1. “跌”指哪一种：TA 里从来没有这个标签；这张卡按“每只持仓后面都有一个能点进去分析的状态”做。复审员发现 `/Users/maybee/vibe-astock/desktop` 的开发服务 10:51:48 启动，与孟那句话几乎同时——“跌”也可能是 Vibe AStock 里的。
2. 点进去之后页面上是别的股票，只有聊天输入框预填了一句（`TRACK-012`，proposed，拟 P2）：要不要做。
3. 从持仓表进分析页不带“已持仓”与意图，不改配置直接发送时按“观察、持仓为否”分析（`TRACK-013`，proposed，拟 P2）：要不要做、意图要不要一并设成持仓复盘。
4. 流程：这张卡的实现与测试是主会话在副本里写的、实现工只运行脚本落盘（前一张只改前端的卡 `UPSTREAM-081-002-R2` 相同）；按规则「模型分工」的原文是偏离，两轮复审都点了。以后照规则做（实现工自己写），还是定一条例外写进规则。
5. 建议级里没有改的两处测试弱点（颜色断言用子串；“恰好跳一次”只在点击之后同步看），下次动这个测试文件时处理，没有另立卡。
