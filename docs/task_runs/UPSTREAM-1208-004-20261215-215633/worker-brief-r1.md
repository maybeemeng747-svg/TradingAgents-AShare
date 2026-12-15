# 实现工派发说明 r1 —— UPSTREAM-1208-004（辩论历史重复注入与评级解析边界）

## 一、背景

两件事：(1) 多头、空头两个研究员节点的提示词同时注入“辩论历史”和“上轮对方观点”，而 `update_debate_state_with_payload` 已经把最新一条发言追加进了历史——除第一轮外每次发言被注入两遍。(2) 评级解析两处漏洞：`最终评级：买入`、`强烈买入` 这类评级语句读不出动作（失败关闭，丢信号）；英文动作词的边界没有跳过 markdown 收尾星号，`建议：**Sell**-off risk remains elevated` 被判成 SELL。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification.txt`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：五个文件，整体替换

1. `tradingagents/graph/signal_processing.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round1/signal_processing.py.txt`
2. `tradingagents/agents/utils/debate_utils.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round1/debate_utils.py.txt`
3. `tradingagents/agents/researchers/bull_researcher.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round1/bull_researcher.py.txt`
4. `tradingagents/agents/researchers/bear_researcher.py` ← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round1/bear_researcher.py.txt`
5. `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（新文件）← `docs/task_runs/UPSTREAM-1208-004-20261215-215633/round1/test_upstream_1208_004_debate_and_rating_parsing.py.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `debate_utils.py`：新增 `history_without_current(history, current_response)`——历史末尾就是当前这条发言时，从历史里去掉它，其余原样返回；只有整条（前面是换行或开头）才算，行中间碰巧相同的尾巴不算。
- `bull_researcher.py`、`bear_researcher.py`：import 多一个 `history_without_current`，传给模板的 `history=history_without_current(history, current_response)`，其余不动。
- `signal_processing.py` 四处：英文动作词的右边界由“后面不能是词字符”改成“后面不能是（0 到 2 个收尾星号再接词字符）”，星号在前瞻内部；`_has_non_negated_action_keyword` 的语境词加“评级”，只有星号的前缀按句首处理；`_extract_decision_keyword` 里 `classify` 的动作词表加“强烈买入”“强烈卖出”，标签列表加 `最终评级`、`投资评级`、`评级`。
- 新测试文件 70 条：边界表 38 条（17 条是本卡新认出来的，21 条不变）；表本身的检查；新认出来的词不绕过系统动作、门禁与持仓层（4 条）；英文边界 12 条；历史去重 6 条；真实的多头、空头节点渲染出的提示词里最新一条发言只出现一次（4 条）。

## 三、自检

1. `shasum -a 256` 五个文件，与 `round1/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，预期 `2 failed, 816 passed`，两条失败是既有的（`test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`），退出码不是 0 是因为这两条——把末行原文与失败用例名原样带回。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这五个路径。

## 四、约束

- 只做上面五次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。
- `docs/` 下的任何文件不要改；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、五个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
