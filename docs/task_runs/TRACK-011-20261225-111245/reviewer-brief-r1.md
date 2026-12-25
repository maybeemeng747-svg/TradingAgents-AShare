# 独立复审派发说明 —— TRACK-011（第 1 轮）

任务卡 `TRACK-011`（`docs/TASKS.md`，P2）：跟踪看板持仓表没有报告的股票也能一键去分析——点不动的“未分析”换成可点的“未分析 · 去分析”。这是第 1 轮复审，你是全新上下文。只改前端。

现在是本机时间 12:06（2026-12-25，周五，交易日盘中）。不在每天 14:00 到 18:00 的时段内。孟本人可能随时在网页上用 TA（跑分析）：你的运行都要轻、都带超时，不要让任何进程留到你返回之后。

**全程不联网**。前端测试只读本地文件。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（`mutate.py` 会改它所在副本里的文件）。

## 一、复审对象

相对 HEAD（`526705d`）的未提交 diff，两个路径：

- `frontend/src/components/TrackingBoardV2Panel.tsx`（`1f769c4c…`）：10 行增 4 行减，只有 `HoldingsRow` 里“没有报告”的那一支。
- `frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx`（`204d3883…`）：新文件，135 行，4 条用例。

范围指纹 `scope-before-review-r1.txt`（DIGEST `7207d5f7…`）。

文档：`docs/TASKS.md` 的 `TRACK-011` 卡（同一文件里 `UPSTREAM-1208-005-R1` 卡的几行改动是另一张卡的，与本卡无关）、`docs/DEVLOG.md` 最上面一条（`2026-12-25 | TRACK-011`）、运行档案 `docs/task_runs/TRACK-011-20261225-111245/`（`task.md` 是主会话的自述，不是证据；`worker-brief-r1.md`、`round1/worker-return-r1.txt` 是实现工的待核验声明；其余是守卫与主会话核验的记录）。

工作树里另有未提交的、与本卡无关的改动，请你自己核实它们与本卡无关、也没有被本卡碰过：`tests/conftest.py`、`tests/test_upstream_1208_005_em_throttle.py`、`tradingagents/dataflows/providers/cn_astock_provider.py`（另一张卡 `UPSTREAM-1208-005-R1` 的候选，另案复审）、`docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/` 下的新文件、两个别的会话留下的 `docs/reviews/session-archive-20261207-*.md`。

没有改的（请你自己核实）：后端（`api/`、`tradingagents/`、`scheduler/`）、`frontend/` 下的其它文件、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`。

## 二、主会话的说法（请你在代码与数据里核实）

1. **起因**：孟 2026-12-25 10:51：“我在跟踪看板里面，之前我持仓的股票后面有一个‘跌’状态，直接点一下可以直接分析的，但是现在这个功能怎么没有了？你帮我恢复一下。”
2. **没有哪次提交删过功能**：持仓表最后一列“TA 状态”，有已完成的报告时是蓝底按钮（`item.analysis.action_label || item.analysis.decision || '查看报告'`，`onClick` 调 `onAnalyze(item.symbol)`，即 `navigate('/analysis?symbol=<代码>')`），没有报告时是点不动的 `<span>`“未分析”。“跌”这个标签在现行源码、后端、`skills/`、全部提交历史、四个暂存、12-07 的构建产物里都没有。你可以抽查：`git log --all -S"'跌'"`、`git log --all --format=%h -G'跌' -- frontend/src`。
3. **为什么现在看不到**：孟 12-24 11:35 重新导入的 10 只持仓（`imported_portfolio_positions`，来源 `openclaw_holdings`）里 6 只没有已完成的报告，这 6 只后面都是点不动的“未分析”。只读核对可以用 `sqlite3 -readonly` 看 `imported_portfolio_positions` 与 `reports` 两张表（**不要读 `user_tokens` 表**，不要读 `.env`）。
4. **孟没有回答“跌”是哪一种**：主会话 11:1x 用三个选项问过孟（最后一列的状态按钮 / 名称后的涨跌幅小标签 / 是 Vibe AStock 里的），孟没有作答。这张卡是主会话按与原话最贴近的解读立的：让每一只持仓后面都有一个能点进去分析的状态。卡面与 DEVLOG 里都写明了这一点。
5. **改动**：`HoldingsRow` 里“没有报告”的那一支换成按钮——`onClick={() => onAnalyze(item.symbol)}`，琥珀色，文字“未分析 · 去分析”，`title="还没有 TA 报告，点击去分析"`，标注 `// [TRACK-011] holdings_status_clickable`。分析页（`pages/Analysis.tsx`）据 `?symbol=` 预填代码并把输入框预填成“分析 <代码> 今日走势”，不自动发起分析。有报告的那一支、后端、接口都不动；不新增“涨/跌”行情标签。
6. **新测试**：真路由（`MemoryRouter` 加一个用 `useLocation` 记路径的探针，不替身 `useNavigate`）、`useAuthStore.setState` 给一个用户、`vi.spyOn(api, 'getDashboardTrackingBoardV2')` 给两只持仓（一只带报告、动作标签“等待人工复核”；一只 `analysis: null`）。断言：没有报告的持仓渲染的是名叫“未分析 · 去分析”的按钮、页面上不再有点不动的“未分析”、点了跳到 `/analysis?symbol=603266.SH`；有报告的按钮文字是动作标签、点了跳到 `/analysis?symbol=002197.SZ`；两只都是 `BUTTON`。
7. **主会话自己跑的**：仓库外副本里改动前全量 `Test Files 17 passed (17)`、`Tests 242 passed (242)`；新测试对着没改的组件 `3 failed | 1 passed`；改后新文件 `4 passed (4)`、`npx tsc --noEmit` 无输出、全量 `18 passed (18)`、`246 passed (246)`。落盘后在工作树里实现工与主会话各跑一遍，结果相同（`round1/worker-*.txt`、`round1/*-worktree-r1.txt`）。变异 6 个（结果 `proto/mutations.txt`，运行器 `proto/mutate.py.txt`）都变红。
8. **主会话知道、没有改的**：后端“今日指引”的规则（日跌幅超过 1.5% 且有报告才进指引）不动；没有报告的持仓在“今日指引”里仍是一条“未分析”，名字本来就可点。前端是 vite 开发服务、从工作树热更新：这份改动落盘时起就已经在页面上了，早于你的复审（与前一张只改前端的卡 `UPSTREAM-081-002-R2` 相同）。

## 三、副本配方（主会话用过的，供参考）

```bash
C=$(mktemp -d)
cd /Users/maybee/TradingAgents-AShare && git archive HEAD frontend tests/fixtures | tar -x -C "$C"
cp frontend/src/components/TrackingBoardV2Panel.tsx "$C/frontend/src/components/"
cp frontend/src/components/TrackingBoardV2Panel.holdings.test.tsx "$C/frontend/src/components/"
ln -s /Users/maybee/TradingAgents-AShare/frontend/node_modules "$C/frontend/node_modules"
cd "$C/frontend" && npx vitest run --no-cache src/components/TrackingBoardV2Panel.holdings.test.tsx
npx tsc --noEmit
npx vitest run --no-cache
```

`tests/fixtures` 要一起导出：`StageDecisionPanel.score005d.test.tsx` 读仓库根下的 fixture，不带它全量会多一个失败的文件（与本卡无关）。`node_modules` 是指向仓库的链接，vitest 一律带 `--no-cache`（它会经链接往仓库写缓存）。**在仓库工作树里不跑任何测试。** 本卡没有 Python 测试要跑；后端没有改。结束后删除副本与那个链接。

## 四、必须做的检查

1. **diff 与说法一致**：面板的 diff 是否只有 `HoldingsRow` 那一处；有报告的那一支的行为是否一个字都没变（文字、样式、跳转）；`onAnalyze` 拿到的是 `item.symbol` 原样；有没有多出的 import 或改动。
2. **测试有没有区分力**：自己做变异，至少重做这六个并找主会话没想到的——换回点不动的 `<span>`；没有报告的按钮去掉 `onClick`；`onClick` 里把代码改成小写；按钮文字改回“未分析”；有报告的按钮去掉 `onClick`；两个分支的条件取反。另外请判断：`findByRole('button', { name: /未分析 · 去分析/ })` 会不会被页面上别的按钮碰巧满足；`screen.queryByText(/^未分析$/)` 那条断言在持仓页签下是否真的有区分力（别的页签没有渲染）；测试有没有依赖轮询间隔、定时器或真实时间；`cleanup` 与 `vi.restoreAllMocks` 是否足够（轮询的 `setInterval` 有没有留在后面的用例里）；`useAuthStore.setState({ user: null })` 的收尾对别的测试文件有没有影响。
3. **三个视角**再走一遍：
   - 实现者：这 10 行有没有更小的写法；琥珀色按钮与蓝底按钮并列时表头“TA 状态”的含义是否还成立；窄屏（`md:hidden` 的标签）下按钮是否仍可见可点；键盘可达性；深色模式的类名是否与文件里别处一致；文字被 `truncate` 截断时还能不能看出是按钮。
   - 用户操作：孟现在有 10 只持仓、6 只没有报告。点“未分析 · 去分析”之后到底发生什么（进分析页、预填代码与一句输入、不自动发起）——和点有报告的那只是不是同一个入口；分析页在 `?symbol=` 已填、输入框预填的情况下有没有任何自动提交的路径（请读 `pages/Analysis.tsx` 与 `initialChatInput` 的用法）；一只持仓正在被分析时再点一次会怎样。
   - 风控与数据真实性：有没有任何路径会不经确认就发起分析、消耗模型额度；按钮文案“未分析 · 去分析”会不会被读成已有结论；这份改动有没有碰任何数据写入、报告绑定或 `onAnalyze` 之外的回调。
4. **事实核对**：第二节第 2、3 条能不能由你自己的只读检索复现（代码与历史里没有“跌”；10 只持仓里 6 只没有已完成的报告）。
5. **文档与事实**：`docs/DEVLOG.md` 本卡条目、`docs/TASKS.md` 本卡的几行、`task.md` 第 1 至 4 节里的说法与数字，能不能从原始输出与代码对上。
6. **流程上的几件事**请知悉并自行判断影响：
   - 孟没有回答“跌”是哪一种；这张卡是主会话按最贴近的解读立的，孟的原话与“没有作答”都写进了卡面与 DEVLOG。请判断这样处置有没有风险——例如孟要的其实是别的（名称后的涨跌幅标签可点、或那是 Vibe AStock 里的功能），以及卡面有没有把不确定性如实写明。
   - 改动与测试是主会话在仓库外副本里写的，实现工只把两个成品文件复制进工作树并跑三条命令。
   - 改动在复审之前已经通过热更新上了页面。
7. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰；没有 push、没有重启任何服务。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不读 `user_tokens` 表；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件的写入与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件（`node_modules` 里也不要写：副本里的 vitest 带 `--no-cache`）。可能挂死的运行一律加超时，不要让一个进程留到你返回之后。结束时核对 HEAD、暂存区、两个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。卡面与 DEVLOG 列的“没有做的”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-25 12:06（周五），不在每天 14:00 到 18:00 的时段内；如果到 13:30 还没做完，停在安全点，把做到哪一步写清楚交回来；不要开始任何会跨进 14:00 的步骤。孟本人在主会话里与这张卡有关的话只有 2026-12-25 10:51 那一句（第二节第 1 条）；主会话问过“跌”最像哪一种，孟没有作答。授权来自孟本人的这句直接交代。
