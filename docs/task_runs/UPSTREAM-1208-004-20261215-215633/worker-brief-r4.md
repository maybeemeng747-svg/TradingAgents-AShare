# 实现工派发说明 r4 —— UPSTREAM-1208-004 孟特批的第 3 轮修复

## 一、背景

第 3 轮独立复审判 FAIL（一条 P2、一条 P3），两轮修复名额用完，卡一度标 `NEEDS_HUMAN`。孟 2026-12-16 19:1x 特批再修一轮（原话记在卡的复审记录里）。P2：上一版的英文边界把以数字或英文字母开头的说明文字（`**SELL**-5%止损`、`**SELL**-ATR止损`）也当成更长的英文词，真实动作词被读丢。本轮把前瞻换成复审员在副本上验证过的形状。P3：纯英文注释这一类取舍的后果没写进卡——本轮写进卡，并在表里用例句钉住。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification-r4.txt`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：两个文件，整体替换

1. `tradingagents/graph/signal_processing.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round4/signal_processing.py.txt`
2. `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（覆盖现在那份）← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round4/test_upstream_1208_004_debate_and_rating_parsing.py.txt`

另外三个文件（`debate_utils.py`、`bull_researcher.py`、`bear_researcher.py`）不动，它们与第 1 轮落地的内容相同。

相对现在的工作树改了什么（供你读 diff 时对照，不是让你自由发挥）：

- `signal_processing.py`：`_iter_keyword_occurrences` 里的前瞻由 `(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)` 改成 `(?![A-Z0-9_])(?!\*{{0,2}}(?:[A-Z_]|(?=-[A-Z])(?!-[A-Z0-9]*[^\x00-\x7F])))(?!-)`，注释改写。相对 HEAD 仍只差这一处与注释。
- 测试文件 195 条（原 144 条）：边界表 100 行（8 行变了：3 行更长的英文单词，5 行纯英文、纯 ASCII 的注释，其中 `最终建议：**SELL**-exit(减仓离场)` 钉住代价，标在 `TRADEOFF_TEXTS`；92 行不变，其中 22 句是加粗动作词后面直接跟说明文字的）；表自检改成“每一行变了当且仅当落在去掉的那一类里”，判据 `REMOVED_AFTER_KEYWORD` 与逐字符对照共用；英文边界 23 条。

## 三、自检

1. `shasum -a 256` 五个文件，与 `round4/target-sha256.txt` 逐行一致（其中三个与前几轮相同）。
2. 卡的门禁命令（与前几轮说明相同，14 个测试文件），预期 `2 failed, 941 passed`，两条失败是既有的（`test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`）——把末行原文、退出码与失败用例名原样带回。命令单独跑、输出重定向到临时文件并紧跟 `echo rc=$?`。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有五个路径（没有新增）。

## 四、约束

与前几轮相同：只做上面两次复制，不手改任何文件；不暂存、不提交；不跑 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/analysis/delta_log/`；`docs/` 下的任何文件不要改；不运行 `docs/task_runs/` 下的脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、五个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
