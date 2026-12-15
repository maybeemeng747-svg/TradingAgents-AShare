# 独立复审派发说明 r2 —— UPSTREAM-1215-002 返工后的第 2 轮（截断的交易方案一律降级为等待人工复核）

## 一、复审对象

相对 HEAD 的未提交 diff，共四个路径（比第 1 轮多了 `readiness_score.py`）：

- `tradingagents/agents/utils/trade_setup.py`
- `tradingagents/agents/utils/readiness_score.py`
- `tradingagents/agents/managers/risk_manager.py`
- `tests/test_upstream_1215_002_truncated_plan_downgrade.py`（新文件，89 条）

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-002:`，第 1 轮之后有更正：允许修改加上 `readiness_score.py`（只限两个格式化函数的展示），实现要点补第 (6)(7) 条，已知边界补四条，见卡上的“更正记录”“复审记录”。第 1 轮的报告在 `docs/reviews/UPSTREAM-1215-002-20261215-r1-independent-review.md`。本任务运行档案 `docs/task_runs/UPSTREAM-1215-002-*/`（主会话的自述，不是证据）。

这是第 2 轮，也是规则允许的最后一轮：再不通过就停下标记 `NEEDS_HUMAN`，交孟决定。

## 二、第 1 轮的结论与本轮做了什么（供定位，不是证据）

第 1 轮 FAIL，一条 P2 加六条建议级。逐条的处置：

1. **P2，降级只落在“系统动作”上**（`risk_manager.py:137`）：改了。`format_readiness_score` 加参数 `plan_truncated`，方案被截断时不授权任何入场动作——确定空仓只允许“观察”、禁止持仓动作（与既有的门禁分支同一种结构和同一组动作）；已持仓或持仓未知只从允许动作里去掉入场类动作，离场动作（止损触发、减仓触发、卖出、持有）照旧，不进禁止动作，提示写“离场动作仍按 Risk Level 执行”；报告等级一行加“交易方案被截断，待人工复核”。`format_execution_block` 加同名参数，顶部加一行“⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论”，空仓与持仓未知的 Buy Level 行由“当前动作 WAIT/观察 | 条件候选”改成“当前动作 WAIT/等待人工复核 | 参考等级”。`risk_manager.py` 由禁止交易条件算出 `plan_truncated` 并传给两处调用。
2. **建议级，推送与持仓看板仍摘可执行口径、持仓 + Risk Level 4 的推送里没有风险等级**（`api/` 与前端，本卡禁止修改）：没有改，记为卡的已知边界，主会话另立 proposed 卡交孟。
3. **建议级，anthropic 与 google 客户端不追加标注**：没有改，记为已知边界（003 留下的范围缺口）。
4. **建议级，标注落进未闭合的机读注释时前端渲染不出来**：没有改，记为已知边界，并加用例锁住“这种情况下执行质检仍识别”。
5. **建议级，`wait_reason_codes` 没有截断项**（`signal_processing.py`，本卡禁止修改）：没有改，记为已知边界，与第 2 条一起另立卡。
6. **建议级，新用例没有一条从真实节点带标注跑到执行质检**：补了。真实的风控经理节点配假模型；真实模型客户端（`httpx.MockTransport`，`max_retries=0`）→ 真实交易员节点 → 真实风控经理节点，流在长度上限处结束，断言 `trader_investment_plan` 以标注结尾、禁止交易条件、系统动作、允许动作、Buy Level 行、关键词决策；标注穿过 `strip_tagged_json` 与 `ShortSellingStreamFilter` 的用例。
7. **建议级，正文为空的截断没有标注、不降级**：没有改，决策后果写进卡的已知边界（空仓 + Buy Level 2 + Risk Level 0 时系统动作仍是“ENTER/条件入场”）。

另有一处第 1 轮没有提、主会话返工时自己改的：`_is_truncated_plan` 改成用 `TRUNCATED_NOTICE.strip()` 比对（卡上实现要点第 (7) 条）。理由是 `strip_tagged_json` 去掉一段闭合的机读注释时会连带吃掉标注前面的换行，标注紧跟着一段闭合注释时原比对会漏。请你独立判断这个改法有没有引入误判。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 1261 条全过）
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py`（标注的来源；主会话跑出来 107 条全过）
3. `git diff --check`
4. 四个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 1 轮那条 P2 是否真的收口**：自己用真实库（`httpx.MockTransport`，替身按 `OpenAIClient.get_llm()` 的生产参数构造，含 `max_retries=0`）跑真实的研究总监、交易员、风控经理三个节点，把第 1 轮的场景重放一遍，读最终决策全文与 `build_report_message` 的前 900 字：还有没有哪一行在说“可以入场”。短线时点层里仍有“- Buy Level: 2（条件试仓）”、“Strong Action Gate：通过”，上方有“仅供人工复核”的说明行——这样够不够，请你判断并给理由。
2. **返工有没有带来新问题**：不带标注的方案，三种持仓状态 × Buy Level × Risk Level × 门禁，两个等级区块相对 HEAD 是否逐字节不变；带标注时已持仓与持仓未知的离场动作是否仍被允许、没有被列进禁止动作；确定空仓是否只允许观察；`plan_truncated` 是否只可能是 True 或缺省，有没有第三种取值让两个格式化函数走进别的分支。
3. **新文案会不会被别处读出动作**：`_extract_decision_keyword`、`_extract_decision_semantics`、`_extract_generated_execution_action`、`compute_wait_reason_codes`、`resolve_report_fields`，前端 `DecisionCard.parseDecision` 与 `reportText.ts`，企业微信与 Bark 的文本构造函数——读“参考等级：Buy Level 2（条件试仓）”“⚠️ 交易方案被截断：…”“· 交易方案被截断，待人工复核”这几句时各得到什么。持仓一侧的 Buy Level 行没有改（仍是“Buy Level N（标签）”），与系统动作“WAIT/等待人工复核”并排读是否自相矛盾。
4. **新用例有没有区分力**：自己做变异，至少包括：就绪度区块的降级整体关掉；执行等级的说明行关掉；Buy Level 行不改；两处调用各少传一个 `plan_truncated`；`plan_truncated` 恒为 False；标注比对改回严格比对；确定空仓的分支扩到持仓与持仓未知（离场动作被禁）；已持仓一侧只去掉“买入、加仓”（持仓未知仍允许条件试仓）；已持仓一侧的提示丢了截断说明；Buy Level 行的条件候选文案回来。逐个确认有变红的用例并报出是哪条。
5. **真实链路用例是不是真的**：`TestRealStreamToFinalDecision` 里的替身是不是挂在 HTTP 层（`MockTransport`）、`max_retries` 是不是 0、有没有绕过 `UnifiedChatOpenAI.astream`；整份测试文件有没有碰网络（文件里有一个拦截网络的 autouse fixture，请确认它拦得住，而不是没触发）。
6. **范围**：卡的“允许修改”与“禁止修改”逐项核对，`readiness_score.py` 里除了两个格式化函数有没有别的改动；`tradingagents/llm_clients/`、prompts、`api/`、前端、`scheduler` 相对 HEAD 无差异、无未跟踪文件。
7. **卡上新增的四条已知边界**是否属实、决策后果有没有写清，有没有哪一条其实应该是发现而不是边界。
8. 两条既有失败（`tests/test_decision_replay.py::TestReplay603256::test_semantics`、`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`）仍与本卡无关。
9. 三个视角都要走一遍：实现者（边界、默认值、调用点有没有漏——`format_readiness_score` 与 `format_execution_block` 的全部调用点）、用户操作（孟只看最后的决策时，网页、企业微信、Bark 各看到什么）、风控与数据真实性（全程离线、无生产库写入、完整方案不被误伤、截断方案不授权入场也不拦离场）。
10. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据；第 1 轮报告里的结论可以引用，但本轮的改动要自己重跑。

## 五、约束

- 只读。实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；副本要带上 `frontend/` 源码但不要 `node_modules`，不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`）。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是孟其它会话留下的，不碰。`docs/task_runs/UPSTREAM-1215-003-*`（未跟踪）与 `docs/TASKS.md` 里 1215-003 那张卡的改动是主会话在复审之前做的采流记录与卡片收窄，不在本轮范围；`docs/TASKS.md` 的 diff 里属于本卡的部分在范围内。
- 复审期间主会话不派实现工、不改本卡范围内的文件。
- 任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 第 1 轮已记为已知边界、并且卡上写明另立卡或留待后续的几条（推送与看板的残余出口、anthropic 与 google 客户端、未闭合注释里不渲染、原因码没有截断项、空正文截断），如果本轮核实后仍然成立且卡上记清楚了，请放在“未覆盖”或单独一节里说明，不要重复计成发现；如果你认为其中某一条的决策后果比卡上写的更重、不该算边界，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权（2026-12-15）

孟本人当天 17:3x 在主会话里说“今天不是额度重置嘛，所以今天没有 6 点钟的高峰期限制。最后一点额度赶紧用用完嘛。今天是特批”，18:4x 说“好了，那你开始做吧”。本次派发在本机时间 18:00 之后。这段是主会话的转述，是否算数由你自己判断。
