# 实现工派发说明 r3 —— UPSTREAM-1208-004 第 2 轮复审 FAIL 之后的修正

## 一、背景

第 2 轮独立复审判 FAIL（一条 P2、三条 P3）。P2：上一轮的英文边界收得过紧——`**SELL**-退出` 这种“加粗动作词后面直接接连字符和说明文字”的真实动作词也被判丢，决策与三层语义重新矛盾。返工把英文边界换成复审员验证过的形状：收尾星号后面的连字符只有再接字母数字时才算词的一部分。P3 的三条（空头节点缺完整历史断言、已知弱点没标明、份数写错）一并处理。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification-r3.txt`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：两个文件，整体替换

1. `tradingagents/graph/signal_processing.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round3/signal_processing.py.txt`
2. `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（覆盖现在那份）← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round3/test_upstream_1208_004_debate_and_rating_parsing.py.txt`

另外三个文件（`debate_utils.py`、`bull_researcher.py`、`bear_researcher.py`）不动，它们与第 1 轮落地的内容相同。

相对现在的工作树改了什么（供你读 diff 时对照，不是让你自由发挥）：

- `signal_processing.py`：`_iter_keyword_occurrences` 里的前瞻由 `(?!\*{{0,2}}[A-Z0-9_-])` 改成 `(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)`（写成两个 rf-string 拼接），注释加两行。相对 HEAD 仍只差这一处与注释。
- 测试文件 144 条（原 109 条）：边界表 81 行（4 行变了：原三条英文行，加 `最终建议：不建议**BUY**-limit`；77 行不变，其中 8 行是加粗动作词接连字符或括号说明，3 行标为已知弱点）；加粗动作词接连字符的 8 句断言决策与三层语义一致；一条相对改动前形状的逐字符对照（不新增匹配，去掉的恰好是一类）；英文模板与“节点返回完整历史”改成多头、空头两个节点各跑一遍。

## 三、自检

1. `shasum -a 256` 五个文件，与 `round3/target-sha256.txt` 逐行一致（其中三个与第 2 轮相同）。
2. 卡的门禁命令（与第 2 轮说明相同，14 个测试文件），预期 `2 failed, 890 passed`，两条失败是既有的（`test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`）——把末行原文、退出码与失败用例名原样带回。命令单独跑、输出重定向到临时文件并紧跟 `echo rc=$?`。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有五个路径（与第 2 轮落地后相同，没有新增）。

## 四、约束

与前两轮相同：只做上面两次复制，不手改任何文件；不暂存、不提交；不跑 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/analysis/delta_log/`；`docs/` 下的任何文件不要改；不运行 `docs/task_runs/` 下的脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、五个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
