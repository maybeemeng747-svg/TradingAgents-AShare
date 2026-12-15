# 独立复审派发说明 r1 —— UPSTREAM-1208-004（辩论历史重复注入与评级解析边界）

## 一、复审对象

相对 HEAD 的未提交 diff，共五个路径：

- `tradingagents/graph/signal_processing.py`
- `tradingagents/agents/utils/debate_utils.py`
- `tradingagents/agents/researchers/bull_researcher.py`
- `tradingagents/agents/researchers/bear_researcher.py`
- `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（新文件，70 条）

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-004:`（2026-12-08 立卡；2026-12-15 领卡后有更正：允许修改加上两个研究员节点文件，实现要点细化，验收方式写成具体命令，见卡上“更正记录”）。本任务运行档案 `docs/task_runs/UPSTREAM-1208-004-*/`（主会话的自述，不是证据）。上游参考：simonlin1212/TradingAgents-astock 的 `tradingagents/agents/utils/rating.py`（GitHub 公开仓库，只读查看；它把收尾星号放在前瞻内部的写法是本卡英文边界的依据）。

## 二、改了什么（供定位，不是证据）

- **辩论历史重复注入**：多头、空头的提示词模板同时有 `{history}` 和 `{current_response}`，而 `update_debate_state_with_payload` 已把最新一条发言追加进 `history`。改法是在代码侧：`debate_utils.py` 新增 `history_without_current(history, current_response)`，两个研究员节点传给模板时调用它。提示词模板没有改（改模板要走审批）。
- **评级解析**：(1) `_iter_keyword_occurrences` 英文动作词的右边界由 `(?![A-Z0-9_-])` 改成 `(?!\*{0,2}[A-Z0-9_-])`——星号在前瞻内部，不先消耗。(2) `_has_non_negated_action_keyword` 的语境词加“评级”；只有星号的前缀按句首处理。(3) `_extract_decision_keyword` 里 `classify` 的动作词表加“强烈买入”“强烈卖出”；标签列表加 `最终评级`、`投资评级`、`评级`。
- 主会话的边界表 38 条：17 条的结果变了（新认出来的），21 条不变（否定句、条件句、名词短语、词内出现的英文动作词、单独加粗的英文动作词）。清单在运行档案 `proto/cases.py.txt`，改动前后的输出在 `proto/rating-before.txt`、`proto/rating-after.txt`。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 816 passed、2 failed，两条是既有失败）
2. `git diff --check`
3. 五个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. 卡的“实现要点”“允许修改”“禁止修改”逐项核对；`tradingagents/prompts/` 没有被碰。
2. **辩论历史**：读两个研究员节点与 `update_debate_state_with_payload`，确认改法之后每一轮发言在提示词里恰好出现一次——第一轮（历史为空）、第二轮、第三轮（历史里已有两条、当前是第二条）、`current_response` 为空或与历史末尾不同的情形；`history` 在状态里的内容没有被改（研究总监、`bull_history`/`bear_history` 等其它读 `history` 的地方不受影响）；风险辩论那一侧有没有同样的重复注入，有的话是不是本卡范围之外（卡上只写了多头、空头）。
3. **评级解析的误判方向**：新认出来的词会不会把不该算动作的句子算成动作——自己找反例，至少试：`评级` 作为语境词的 16 个字符窗口内出现的名词短语与否定句；`强烈买入`/`强烈卖出` 出现在新闻报道口吻里；`**买入**` 出现在引用或否定句里；标签 `最终评级` 与前文动作词冲突时的优先级（本卡让标签优先）是否合理、与 `最终建议` 的既有优先级是否一致；`最终评级：不建议买入` 这类否定值。反向——不该丢的信号还有没有丢、该丢的有没有被新认出来（`SELL*condition`、`**Buy**back`）。
4. **既有约束不变**：否定句、条件句的既有用例（`tests/test_decision_semantics.py`、`test_report_ux002_semantics_audit.py`、`test_v006_decision_e2e_replay.py` 等）逐条对照改动前后；`tests/` 下 import 了 `signal_processing` 的测试文件（约 16 个）在改动前后各跑一遍，失败集合应当相同（主会话在副本上看到 8 条既有失败：c003 一条、decision_replay 一条、multi_horizon 一条、`test_hy008_half_year_e2e_acceptance.py` 五条）。
5. **新认出来的词不绕过门禁**：带截断标注的方案、系统动作为 WAIT、强动作门禁未通过、空仓——这几种情形下 `最终评级：买入`、`强烈买入` 读出来必须还是 HOLD/WAIT；自己构造文本验证，别只信新文件里的四条。
6. **英文边界**：`(?!\*{0,2}[A-Z0-9_-])` 这个写法自己推一遍——`**Sell**-off`、`**Sell**`、`SELL*condition`、`SELL**`、`a-SELL`、`SELL**-off`；把它写成先消耗星号的错误形式确认有用例变红（主会话的 M02）。
7. **新用例的区分力**：自己做变异，至少包括：英文边界改回去、语境词去掉评级、标签列表去掉评级、动作词表去掉强烈买入/强烈卖出、节点不调用 `history_without_current`、`history_without_current` 原样返回。逐个确认有变红的用例并报出是哪条。
8. **真实节点用例的真实性**：`_render_researcher_prompt` 是不是跑了真实的节点与真实的提示词模板（不是自己拼的文本），`get_config` 被替换成了什么、会不会让模板走错语言。
9. 风控与数据真实性视角：全程离线、没有 live LLM 调用、没有生产库写入；改动只影响提示词的拼装与文本解析，不碰评分、门禁与风险等级的计算。
10. 用户操作视角：孟看到的决策会不会因为这次改动而变——例如历史报告重放（`tests/test_v006_decision_e2e_replay.py`、`test_decision_replay.py`）里有没有哪条结论的方向被改写。
11. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据。

## 五、约束

- 只读。实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；副本要带上 `frontend/` 源码但不要 `node_modules`，不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`），跑完删掉副本。注意 venv 里仓库是 editable 安装：仓库外的脚本 `import tradingagents` 读到的是仓库的代码，做对照实验时要把副本路径放到 `sys.path` 最前。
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

孟本人当天 17:3x 在主会话里说“今天不是额度重置嘛，所以今天没有 6 点钟的高峰期限制。最后一点额度赶紧用用完嘛。今天是特批”，18:4x 说“好了，那你开始做吧”。本次派发在本机时间 18:00 之后。这段是主会话的转述，是否算数由你自己判断。
