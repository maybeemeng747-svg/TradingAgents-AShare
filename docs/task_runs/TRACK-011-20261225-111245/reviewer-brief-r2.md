# 独立复审派发说明 r2 —— TRACK-011（第 2 轮复审：第 1 轮 FAIL 后的返工）

第 2 轮复审。第 1 轮 FAIL：报告 `docs/reviews/TRACK-011-20261225-r1-independent-review.md`（P2=1、P3=3）。规则是复审 FAIL 后修复再审、最多两轮修复；这次送审的是用掉第 1 轮修复名额之后的候选，你是全新上下文。只改前端。

现在是本机时间 12:41（2026-12-25，周五，交易日盘中）。不在每天 14:00 到 18:00 的时段内。孟本人可能随时在网页上用 TA（跑分析）：你的运行都要轻、都带超时，不要让任何进程留到你返回之后。

**全程不联网**。前端测试只读本地文件。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（`mutate*.py` 会改它所在副本里的文件）。

## 一、复审对象

相对 HEAD（`526705d`）的未提交 diff，两个路径：

- `frontend/src/components/TrackingBoardV2Panel.tsx`（`1f769c4c…`）：与第 1 轮复审看的字节相同，一个字节都没有改。10 行增 4 行减，只有 `HoldingsRow` 里“没有报告”的那一支。
- `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx`（`9fc97934…`）：相对第 1 轮的字节（`204d3883…`，留在 `proto/TrackingBoardV2Panel.holdings.test.tsx.txt`）整个重写了，175 行，6 条用例。第 2 轮的成品留在 `proto/TrackingBoardV2Panel.holdings_r2.test.tsx.txt`，与工作树里的文件逐字节相同。

范围指纹 `scope-before-review-r2.txt`。

文档（相对第 1 轮都改过）：`docs/TASKS.md` 的 `TRACK-011` 卡（实现要点、验收方式、复审记录、状态行）与新增的 proposed 卡 `TRACK-012`；`docs/DEVLOG.md` 最上面一条（`2026-12-25 | TRACK-011`）重写；运行档案 `task.md` 第 5 至 7 节（`task.md` 是主会话的自述，不是证据；`worker-brief-*.md`、`round*/worker-return-*.txt` 是实现工的待核验声明；其余是守卫与主会话核验的记录）。第 1 轮的派发说明 `reviewer-brief-r1.md` 是历史记录，里面那句不实的“分析页预填代码”没有改，更正在 `task.md` 第 1 与 5 节。

`docs/TASKS.md` 里另有 `UPSTREAM-1208-005-R1` 卡的两处未提交变更（状态由 `blocked-human`、`human_gate：true` 改成 `in_progress`、`false`，复审记录补了一段），是另一张卡的，孟 2026-12-25 10:51 回“批”之后主会话改的，不在本卡范围；见第四节第 4 条怎么处理它。

工作树里另有未提交的、与本卡无关的改动，请你自己核实它们与本卡无关、也没有被本卡碰过：`tests/conftest.py`、`tests/test_upstream_1208_005_em_throttle.py`、`tradingagents/dataflows/providers/cn_astock_provider.py`（`UPSTREAM-1208-005-R1` 的候选，另案复审）、`docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/` 下的新文件、两个别的会话留下的 `docs/reviews/session-archive-20261207-*.md`。

没有改的（请你自己核实）：后端、`frontend/` 下的其它文件、`frontend/src/pages/Analysis.tsx`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`。

## 二、第 1 轮四条的返工（主会话的说法；请你在代码里核实）

1. **P2 文档把“分析页预填代码”写成了事实**：`docs/DEVLOG.md` 本卡条目、`docs/TASKS.md` 本卡的实现要点、`task.md` 第 1 节都改成了如实的说法——进 `/analysis?symbol=<代码>` 之后只有聊天输入框预填成“分析 <代码> 今日走势”，按发送才发起分析；页面上的当前标的、K 线与决策卡仍是 store 里原先那只，原因是 `pages/Analysis.tsx` 第 126 至 130 行的挂载副作用盖掉了 URL 里的代码，是 2026-03 就有的既有行为（`git blame`：第 113 至 115 行是 2026-03-06、第 126 至 130 行是 2026-03-09 的代码；自 2026-11 起没有提交动过这个文件）。DEVLOG 里单列了一条“点进去之后看到什么”。另立 proposed 卡 `TRACK-012`（带代码进分析页时页面不显示这只股票，拟 P2，范围与优先级由孟定）。`pages/Analysis.tsx` 没有改。主会话没有在真实浏览器里复现第 1 轮复审员的实测，是读了代码认下这条的——请你再实测一次。
2. **P3 测试的区分力**：测试文件重写。
   - `useNavigate` 换成 `vi.hoisted` 的替身（`vi.mock('react-router-dom')` 只换这一个导出），数跳转次数——真路由下同一个处理函数里连跳两次只记一次。
   - 四只持仓：有动作标签（“等待人工复核”）、只有决策（`HOLD`，动作标签为空）、两样都没有、没有报告。
   - 6 条用例：没有报告的是琥珀色按钮（`className` 含 `bg-amber-50`、不含 `bg-blue-50`），写着“未分析 · 去分析”，带 `title`、`type="button"`、图标（`svg`），页面上没有点不动的“未分析”；点它恰好跳转一次并带上代码；有报告的是蓝色按钮、写着动作标签、点了恰好跳转一次；只有决策的显示 `HOLD`、两样都没有的显示“查看报告”，点了带上各自的代码；点按钮里的图标也只跳一次；点按钮以外的格子（按钮上方那行“TA 状态”标签）不跳转。
   - 键盘触发仍然没有实测（jsdom 不为 Enter 或空格合成 click），只断言了它是 `type="button"` 的原生按钮；如实写在 DEVLOG 的“没有做的”里。
3. **P3 `docs/TASKS.md` 里混着另一张卡的状态变更**：本卡提交时不整文件暂存——暂存的 `docs/TASKS.md` 是用 HEAD 的版本加上本卡的卡（含 `TRACK-012` 这张新卡）构造出来的，`UPSTREAM-1208-005-R1` 那两处变更留在工作树里，由那张卡自己入库时带进去（见第四节第 4 条）。
4. **P3 实现与测试是主会话写的、实现工只复制成品；实现工的 vitest 没带 `--no-cache`**：第 2 轮起，测试文件的改动由主会话写成补丁脚本 `proto/patch_r2.py.txt`（先核对文件是第 1 轮的字节，再整文件替换），实现工运行它落盘并跑五条命令，vitest 一律带 `--no-cache`（`worker-brief-r2.md`、`round2/worker-return-r2.txt`）。测试文件的内容仍然是主会话在仓库外副本里写的。前一张只改前端的卡 `UPSTREAM-081-002-R2` 是同样的做法，卡面的复审记录里如实写了这一点；算不算违规由你判断。

## 三、主会话自己跑的（全部在仓库外副本里；落盘后在工作树里实现工与主会话各跑一遍）

副本配方与第 1 轮相同（`git archive HEAD frontend tests/fixtures`，加上工作树里的两个文件，`node_modules` 链到仓库的，vitest 带 `--no-cache`）：

1. 新文件 `6 passed (6)`；`npx tsc --noEmit` 无输出；另用一份临时 tsconfig（继承项目的 tsconfig，只收 `src/vite-env.d.ts` 与这个测试文件，`exclude` 置空；副本在 `proto/tsconfig.test-check.json.txt`）单独对测试文件做类型检查，无输出——第 1 轮复审员指出项目的 tsconfig 排除了测试文件；两个改动文件的 `npx eslint` 只有面板第 1383 行既有的 `no-control-regex`（TRACK-010 的正则，不在本卡 diff 里）；全量 `Test Files 18 passed (18)`、`Tests 248 passed (248)`（`proto/r2-*.txt`）。工作树里的结果相同（`round2/worker-*.txt`、`round2/*-worktree-r2.txt`）。
2. 变异（`proto/mutate_r2.py.txt`，另一份副本，只跑新测试，结果 `proto/mutations-r2.txt`）：21 个——第 1 轮复审员点名的 6 个、它另加的 8 个变红的、它报的 7 个存活的（去掉 `title`、分支条件改成要求 `action_label`、琥珀换蓝、去掉 `type="button"`、点击挪到不可聚焦的外层格子、去掉图标、点击跳转两次），全部变红，`survived: 0`。变异跑在与现在相同的字节上（面板 `1f769c4c…`、测试 `9fc97934…`）。
3. 补丁脚本 `proto/patch_r2.py.txt` 在副本里从第 1 轮的字节跑过，结果与成品逐字节相同。

## 四、必须做的检查

1. **第 1 轮四条逐条用你自己的探针与变异重做**，报收口与否：
   - 分析页：从持仓表点进 `/analysis?symbol=…` 之后页面上是什么（请实测，两种起始状态：新开页面、刚分析过别的股票）；文档（DEVLOG 本卡条目、TASKS.md 本卡、`task.md` 第 1、5、6 节）里现在还有没有把不是事实的话写成事实的。
   - 测试的区分力：把第 1 轮报的 7 个存活变异重做；再做几个主会话没想到的（例如改 `title` 的文字、把琥珀换成别的颜色名、图标换成别的元素、跳转的目标多一个参数、`onAnalyze` 之外再加一个副作用）。请判断用 `className` 断言颜色、用 `querySelector('svg')` 断言图标是不是太脆（值不值得钉），以及用 `useNavigate` 的替身代替真路由有没有丢掉什么该测的东西。
   - `TRACK-012` 这张 proposed 卡的描述、原因与范围能不能从代码对上。
2. **返工新引入的风险**，尤其：
   - `vi.mock('react-router-dom')` 是文件级的：它会不会漏到别的测试文件、会不会把别的导出弄坏；`vi.hoisted` 与 `vi.restoreAllMocks()` 的先后（`restoreAllMocks` 会不会把 `vi.fn()` 的替身重置掉、下一次 `mockReset` 是否足够）。
   - 第 4 条用例里连点两个按钮各断言一次 `mock.calls`，中间 `mockReset()`：断言有没有依赖顺序、会不会漏掉多出来的调用。
   - “点按钮以外的格子不跳转”钉住的是不是一件值得钉的事（把点击绑到外层格子在用户看来有什么差别）。
   - 没有报告的持仓现在有 5 只（002685.SZ 11:15 的分析已完成）：文档里“立卡时 6 只、之后 5 只”的写法准不准。
3. **三个视角**再走一遍（实现者；用户操作——孟有 10 只持仓，点“未分析 · 去分析”之后到底发生什么、按发送之后分析的是哪只；风控与数据真实性——有没有任何路径不经确认就发起分析）。第 1 轮复审员已经走过的部分可以引用它的结论再抽查。
4. **提交计划请核**：主会话打算这样提交本卡——`git add` 面板、测试文件、第 1、2 轮复审报告、运行档案、`docs/DEVLOG.md`（相对 HEAD 只有本卡的条目）；`docs/TASKS.md` 不整文件暂存，而是用“HEAD 的 `docs/TASKS.md` 加上 `TRACK-011` 卡（现状）与 `TRACK-012` 卡”构造一个版本写进暂存区（`git hash-object -w` 加 `git update-index --cacheinfo`）。请你自己构造一遍这个版本，核对它与工作树里的文件只差 `UPSTREAM-1208-005-R1` 卡的那两处，并判断这样做够不够、有没有更稳妥的做法。`git diff --cached` 之后用 `scripts/subagent_guard.py index --against scope-before-review-r2.txt --allow-extra <每个暂存的文档文件> -- <两个代码文件>` 把关。
5. **文档与事实**：DEVLOG 本卡条目、TASKS.md 本卡的几行、`task.md` 第 5 至 7 节里的说法与数字，能不能从原始输出与代码对上。
6. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰；没有 push、没有重启任何服务；仓库 `node_modules/.vite` 没有被写。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean，不写暂存区；不操作 launchd；不读 `.env` 与密钥；不读 `user_tokens` 表；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件的写入与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件（`node_modules` 里也不要写：副本里的 vitest 带 `--no-cache`）。可能挂死的运行一律加超时，不要让一个进程留到你返回之后。结束时核对 HEAD、暂存区、两个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。第 1 轮四条逐条报收口与否；没收口的算这一轮的发现。卡面与 DEVLOG 列的“没有做的”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-25 12:41（周五），不在每天 14:00 到 18:00 的时段内；如果到 13:45 还没做完，停在安全点，把做到哪一步写清楚交回来；不要开始任何会跨进 14:00 的步骤。孟本人在主会话里与这张卡有关的话只有 2026-12-25 10:51 那一句（原话见第 1 轮派发说明第二节第 1 条）；主会话问过“跌”最像哪一种，孟没有作答；孟后来只说了“好了”（12:02，在他那份分析跑完的时候）。授权来自孟本人的这句直接交代。
