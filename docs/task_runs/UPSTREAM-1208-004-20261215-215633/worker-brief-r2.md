# 实现工派发说明 r2 —— UPSTREAM-1208-004 第 1 轮复审 FAIL 之后的收窄

## 一、背景

第 1 轮独立复审判 FAIL（一条 P1、四条 P2、四条 P3）：评级解析那一半里我加的四处中文侧识别会把叙述句读成动作（`**卖出**压力较大` 变 SELL、`评级由买入下调至中性` 由 HOLD 变 BUY、`没有强烈买入` 变 BUY），而真实结论里没有这些写法。返工把这四处全部收掉：这张卡只保留辩论历史去重与英文动作词边界。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification-r2.txt`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：两个文件，整体替换

1. `tradingagents/graph/signal_processing.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round2/signal_processing.py.txt`
2. `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（覆盖现在那份）← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round2/test_upstream_1208_004_debate_and_rating_parsing.py.txt`

另外三个文件（`debate_utils.py`、`bull_researcher.py`、`bear_researcher.py`）不动，它们与第 1 轮落地的内容相同。

相对现在的工作树改了什么（供你读 diff 时对照，不是让你自由发挥）：

- `signal_processing.py`：去掉第 1 轮加的四处中文侧识别（语境词“评级”、“强烈买入”“强烈卖出”、只有星号的前缀按句首处理、标签列表里的评级）；只剩英文动作词的右边界 `(?!\*{0,2}[A-Z0-9_-])` 与四行注释。相对 HEAD 只差这一行与注释。
- 测试文件 109 条：边界表 71 行（3 行变了，都是英文的收尾星号；68 行不变，含第 1 轮复审员点名的叙述句与卡上点名的中文评级语句）；表自检只认那三条英文行变了；变了的三行三层语义与决策一致；评级语句与加粗动作词仍过系统动作、门禁与持仓层；英文边界 13 条；历史去重 6 条；真实的多头、空头节点（中文与英文模板）渲染出的提示词里最新一条发言只出现一次，节点返回的状态仍带着完整的历史。

## 三、自检

1. `shasum -a 256` 五个文件，与 `round2/target-sha256.txt` 逐行一致（其中三个与第 1 轮相同）。
2. 卡的门禁命令（与第 1 轮说明相同，14 个测试文件），预期 `2 failed, 855 passed`，两条失败是既有的（`test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`）——把末行原文、退出码与失败用例名原样带回。命令单独跑、输出重定向到临时文件并紧跟 `echo rc=$?`。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有五个路径（与第 1 轮落地后相同，没有新增）。

## 四、约束

与第 1 轮相同：只做上面两次复制，不手改任何文件；不暂存、不提交；不跑 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`docs/` 下的任何文件不要改；不运行 `docs/task_runs/` 下的脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、五个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
