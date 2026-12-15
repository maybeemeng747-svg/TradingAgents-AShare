# 独立复审派发说明 r1 —— UPSTREAM-1215-002（截断的交易方案一律降级为等待人工复核）

## 一、复审对象

相对 HEAD 的未提交 diff，共三个路径：

- `tradingagents/agents/utils/trade_setup.py`
- `tradingagents/agents/managers/risk_manager.py`
- `tests/test_upstream_1215_002_truncated_plan_downgrade.py`（新文件）

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-002:`。立卡时入库的探针脚本与结果在 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/probes/`（`main_truncated_decision_probe.py` 与它的结果；主会话的自述，不是证据）。本任务运行档案 `docs/task_runs/UPSTREAM-1215-002-*/`。

## 二、改了什么（供定位，不是证据）

孟 2026-12-15：交易方案被截断时不能给出可操作的决策。UPSTREAM-1208-003 之后，被截断的报告正文末尾有“【输出被截断】…”标注，但系统动作由风控经理按执行质检（`build_trade_quality_check`）算出来，不看这个标注。

- `trade_setup.py`：新增常量 `TRUNCATED_PLAN_BLOCKER` 与 `_is_truncated_plan`（函数内惰性 import `openai_client.TRUNCATED_NOTICE`，按常量比对）；`build_trade_quality_check` 里三段文本（investment_plan、trader_plan、final_decision）任一带标注，就把这条加到 `do_not_trade_if` 最前面，并把 `action` 置为“等待人工复核”。
- `risk_manager.py`：`_format_visible_execution_summary` 在原有分支之前加一个分支：带这条时系统动作一律“WAIT/等待人工复核”，盖过空仓入场、Risk Level 4（立即清仓）、Risk Level 2/3、持仓未知。
- 新测试文件 56 条。
- 没有改：`tradingagents/llm_clients/`、prompts、`api/`、前端；`SignalProcessor.process_signal` 与 `_extract_decision_semantics` 读“系统动作”得到 HOLD/WAIT 是既有行为。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 1228 条全过）
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py`（标注的来源；主会话跑出来 107 条全过）
3. `git diff --check`
4. 三个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. 卡的“实现要点”五条逐条核对，“允许修改”与“禁止修改”逐项核对。
2. 标注真的能到执行质检吗：读交易员、研究总监、风控经理三个节点，确认三段文本从模型输出到 `build_trade_quality_check` 之间的每一步（清洗、过滤、拼接、记忆）会不会把标注弄丢或改掉；自己用真实库（`httpx.MockTransport`，替身按 `OpenAIClient.get_llm()` 的生产参数构造，含 `max_retries=0`）跑真实交易员节点，流在长度上限处结束，做改动前后的对照。
3. 有没有别的出口：除了“系统动作”，还有没有别的地方给出可操作的决策——`format_execution_block`、`_extract_decision_semantics`、`api/` 里的 `action_label`/`execution_action`、前端 `DecisionCard` 的 `parseDecision`、`api/services/backtest_service.py`。截断的方案从这些出口读出来各是什么。
4. 降级分支排在 Risk Level 4（立即清仓）之前，是孟的要求（“截断时不能给出任何可操作的决策”）。核对“持仓 + Risk Level 4 + 截断”确实是“WAIT/等待人工复核”，并把分支挪到后面确认有用例变红。同时请评估这个取舍：一个确实需要离场的持仓，方案被截断时从“立即清仓”变成“等待人工复核”，报告里还有没有足够的提示让孟注意到风险（Risk Level 那一行、禁止交易条件那一行）。
5. 误判的两个方向：正向（下游模型照抄标注、研究总监复述了被截断的分析师报告）会触发降级，偏安全，卡上记为已知边界；反向——标注在文本里但执行质检没看到（被 sanitize 掉、被拼接内容隔开、只出现在流式分片而没进状态）——请自己找，找到就是发现。
6. 新用例有没有区分力：自己做变异，至少包括检测恒为假、只看三段中的一段、按关键词“截断”匹配、不把 `action` 置为“等待人工复核”、禁止交易条件加到末尾、去掉降级分支、降级让位 Risk Level 4、只在空仓降级、把标注文案照抄进实现。逐个确认有变红的用例并报出是哪条。
7. 完整方案不被误伤：卡上写的“完整方案逐项不变”要自己用改动前的模块跑一遍对照（`test_complete_plan_check_is_unchanged`、`test_unmarked_results_match_the_probe` 里的字面值是否真的是改动前的值）。
8. 风控与数据真实性视角：全程离线、没有 live LLM 调用、没有生产库写入；`tradingagents/llm_clients/`、prompts、`api/`、前端没有被碰；既有失败（`tests/test_decision_replay.py::TestReplay603256::test_semantics`、`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`）与本卡无关，请确认它们在改动前也失败。
9. 用户操作视角：孟只看最后的决策时看到的是什么——页面上的决策、最终交易决策区块里的系统动作、执行质检里的禁止交易条件那一行；交易员正文里那句“最终交易建议：买入”照旧显示，这样够不够。
10. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据。

## 五、约束

- 只读。实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；副本要带上 `frontend/` 源码但不要 `node_modules`，不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`）。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是孟其它会话留下的，不碰。
- 任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 你的任务是找失败，不是找批准。

## 七、时间与授权（2026-12-15）

孟本人当天 17:3x 在主会话里说“今天不是额度重置嘛，所以今天没有 6 点钟的高峰期限制。最后一点额度赶紧用用完嘛。今天是特批”，18:4x 又说“好了，那你开始做吧”。本次派发在本机时间 18:00 之后。这段是主会话的转述，是否算数由你自己判断。
