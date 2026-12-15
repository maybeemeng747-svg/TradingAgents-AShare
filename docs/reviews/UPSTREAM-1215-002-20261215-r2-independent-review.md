FAIL

## 门禁

复审时间 20:24–21:02（本机时间），在 18:00 之后，不触发高峰时段条款；派发说明第七节那段转述我用不上，也没有当作依据。工作区 `/Users/maybee/TradingAgents-AShare`，分支 local/tradingagents-custom，HEAD `146f7f909c057cbb940c81bc8559cf3828a441d9`，开始与结束相同，暂存区为空。实验全部在 `mktemp -d` 的 `/tmp/ta-review-1215-002-r2.ul2FET` 里做（after / before=三个源文件换成 HEAD 版 / mut），rsync 排除 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist；四个副本跑完已删，探针脚本、日志与结果留在该目录的 `probes/`、`plugins/`、`*.log`、`*.json`。结束时的核对：`git status --short` 与开始逐行相同，六个文件 sha256 相同（trade_setup.py f9e7a0cd…、readiness_score.py 79c557f9…、risk_manager.py c9071357…、新测试 6bf87250…、TASKS.md fc0ee868…、DEVLOG.md 25ac5f2a…），`subagent_guard.py protected --against` 与 `scope --against` 都是退出码 0，工作树里自 20:24 起没有任何文件被改。`/tmp` 下有 11 个 12:02–12:44 留下的 `ta-isolated.*` 目录，不是我的，没碰。

重跑的门禁。两条测试门禁我没有在工作树里跑，而是在字节相同的临时副本里跑（副本里四个文件的 sha256 与上面一致）：第 1 条门禁会改写所在树的 `tradingagents/portfolio/analysis/delta_log/002837.SZ.json` 与 `301200.SZ.json`（第 1 轮报告也记了这条既有副作用），工作树里这两个文件的 mtime 停在 20:23:40，是我开始之前主会话留下的。

1. `PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py -q`，退出码 0，末行 `1261 passed in 15.78s`，日志里 `TA_PYTEST_PROD_DB_GUARD` 0 次。
2. 同上，`tests/test_upstream_1208_003_llm_resilience.py -q`，退出码 0，末行 `107 passed in 2.48s`，守卫 0 次。
3. `git diff --check`（工作树，只读），退出码 0，无输出。
4. 四个文件各自 `PYTHONPYCACHEPREFIX=<临时目录> .venv/bin/python -m py_compile <文件>`，退出码都是 0，工作树里没有新增 pyc。

新测试文件 `--co` 收集到 89 条，与派发说明一致。

自己补的证据（都在临时副本里，进程内封掉 socket，全程没有外网访问）：

- **真实链路**：三个节点都挂 `OpenAIClient(model="glm-5.4", base_url=…).get_llm()` 造出来的同一个 `UnifiedChatOpenAI` 实例（断言 model_name、temperature 0.0、max_retries 0、request_timeout 300.0），只把 OpenAI SDK 客户端内部的 httpx 传输换成 `httpx.MockTransport`。23 个场景：空仓、持仓、持仓未知 × 截在“不交易情形”行中间 × 门禁通过、Buy Level 2、Risk Level 0；不带标注的同输入；完整方案；持仓与持仓未知 × Risk Level 2/3/4；研究总监截断；风控经理截在 RISK_JUDGE 的 JSON 中间；交易员截在未闭合的 VERDICT 注释里；截在止损价之后、仓位一处；门禁未通过；不钉等级的四个；交易员正文为空。另加六个边界场景（正文为空而研究方案带完整入场条件、正文只有空白、`delta: null` 收尾分片、交易员照抄标注、风控经理截在闭合标签之后、紧挨闭合标签截断）。
- **不带标注逐字节不变**：真实链路里不带标注的五个场景（不带标注的截断、完整方案、持仓 Risk Level 4 完整方案、不钉等级的完整方案、空正文）改动前后最终决策全文相同（只归一了“报告生成时间”“后端启动时间”两行）。函数层面：三个持仓状态 × 数据完整度 × 置信度 × Buy Level 0–4 与 None × Risk Level 0–4 与 None × 门禁，加执行等级区块的意图、周期、估值、持仓上下文、短中线信号各组合，HEAD 版 27,000 组与改动后默认调用 27,000 组零差异；改动后 `plan_truncated` 取 False、None、0、空串与缺省零差异，取 1 与非空字符串与 True 零差异，没有第三种分支。
- **带标注时的不变量**（216,000 组）：就绪度区块被截断改写的 1,080 组里，允许动作不含任何入场类动作、入场类动作全在禁止动作里、报告等级一行带“· 交易方案被截断，待人工复核”且其余部分不变；空仓的允许动作恒为“观察”且不出现“离场动作”；持仓与持仓未知不丢任何非入场动作、不新增任何非入场禁止动作、提示带“离场动作仍按 Risk Level 执行”。执行等级区块被截断改写的 25,920 组里，只有第 5 行新增说明行、空仓与持仓未知的 Buy Level 行改写，其余行逐字不变，已持仓的 Buy Level 行不变。
- **真实节点的不变量**：截断时空仓、持仓、持仓未知乘 Risk Level 0–4、门禁通过与未通过都是“WAIT/等待人工复核”；持仓与持仓未知的允许动作保留“持有/持有处理、止损触发、减仓触发、观察”；`process_signal` 空仓得 WAIT、持仓得 HOLD；`resolve_report_fields` 得 execution_action WAIT、action_label 等待人工复核。
- **第 7 条（忽略开头空白）确有必要**：风控经理写完闭合的 RISK_JUDGE 后立刻撞长度上限时，`strip_tagged_json` 吃掉换行，标注紧贴在“最终交易建议：…”后面；现版本识别，改成严格比对则同一场景是“ENTER/条件入场”、BUY。这个改法没有带来新的误判类别：多认出来的只有“标注文字前没有换行”这一种写法，落在卡上已记的“下游照抄标注”边界里。
- **变异 26 个**，见“发现”一节的表。
- **网络护栏实验四组**，见发现里第一条。
- **相关回归 13 个文件**（test_b002_openclaw_callback、test_bark_notification_service、test_c001_position_validation_gate、test_email_report_service、test_execution_schema、test_m010_notification_confirmation、test_track002_tracking_board_v2、test_track_notify001_notification_draft、test_v006_decision_e2e_replay、test_wecom_notification_service、test_g001_three_layer、test_decision_replay、test_c003_short_strategy_filter，共 433 条）：改动前后都是 2 失败、431 通过，失败集合相同，即 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（`assert 163.61 == 180.0`）与 `tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`（与同文件的用例一起跑才失败，单独跑两棵树都通过）。两条都与本卡无关。
- **前端切分**：用仓库自带的 TypeScript 把 `frontend/src/utils/reportText.ts` 离线转译到临时目录，喂真实最终决策文本：默认可见的正文只有风控经理正文加“系统执行结论”四行；就绪度与执行等级两个区块（含新文案）都落在折叠的诊断区。
- **范围**：`git diff --stat HEAD` 只有 risk_manager.py（+12/-1）、readiness_score.py（+37/-1）、trade_setup.py（+25）、`docs/TASKS.md`、`docs/DEVLOG.md`，加未跟踪的新测试；`tradingagents/llm_clients`、prompts、`api`、`frontend`、`scheduler` 相对 HEAD 无差异、无未跟踪文件；readiness_score.py 的四个 hunk 都落在 `format_execution_block`（1141–1311）与 `format_readiness_score`（1314–1462）两个函数里；两个格式化函数在仓库里的调用点只有 risk_manager.py:775 与 :843，两处都传了参数；强动作门禁与风险等级的计算没被碰；代码标注两处源文件各 3 处与 2 处、trade_setup.py 2 处都在。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:382 — 新文件里那个 autouse 的网络护栏在本机的实际环境里拦不住真实客户端：它只替换了 `socket.getaddrinfo` 与 `socket.create_connection`，而复审进程（以及跑门禁的同一套环境）继承了指向本机 IP 字面量 7897 端口的 http_proxy/https_proxy/all_proxy，httpx 走 httpcore 的 `http_proxy.py` 代理路径，asyncio 用非阻塞的 `socket.connect` 直连代理，既不解析域名也不走 `create_connection`；文件不碰网只是因为 MockTransport 接在 HTTP 层，护栏本身在正常门禁里一次都不触发，一旦有人去掉或写坏那两个参数（第 486–487 行），用例会对本机代理发起真实连接、经代理去连 `example.invalid`，与文件头和卡上“全程离线”的承诺相反；证据：临时副本里只删掉传 `http_async_client`/`http_client` 的两行，带一个补在 socket 层的第二道护栏（`-p` 插件，把 `socket.getaddrinfo`、`socket.create_connection` 与 `socket.socket.connect/connect_ex/sendto` 都换成记数后抛错）运行该文件，两条真实链路用例失败，失败原因全是 `RuntimeError: OUTER GUARD`，栈在 `httpcore/_async/http_proxy.py:288` 与 `selector_events.py:659 sock.connect(address)`，第二道护栏记到 4 次 `socket.connect`，整份日志里没有“network blocked by test”；同一份改动过的文件去掉代理环境变量再跑，失败原因变成 `RuntimeError: network blocked by test`，第二道护栏零命中，说明护栏本身在无代理路径上是好的；未改动的文件在正常环境下第二道护栏零命中、89 条全过；建议把 `socket.socket.connect`/`connect_ex`（或事件循环的 `sock_connect`/`create_connection`）也封掉，或者给被测客户端显式关掉代理；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:296 — 第 1 轮那条 P2 的修法在执行等级区块里只被空仓一条用例锁住，卡上实现要点第 (6) 条点名的“持仓未知的 Buy Level 行写成当前动作 WAIT/等待人工复核 | 参考等级”没有任何用例断言，把它改回去全套测试照样全绿；证据：把 readiness_score.py:1198 的条件 `position_status in ("no_position", "unknown") and plan_truncated` 改成只认 `no_position`，新文件 89 条全绿，门禁八个文件加 test_g001_three_layer.py 共 1317 条全绿；同一变异下跑真实三个节点（持仓未知、交易员方案截断、门禁通过、Buy Level 2、Risk Level 0），执行等级区块印出“- Buy Level：当前动作 WAIT/观察 | 条件候选：Buy Level 2（条件试仓）”，系统动作仍是“WAIT/等待人工复核”，正是第 1 轮那条 P2 的原文；现有用例的盲区很具体：`LEVELS` 的 position_status 写死 no_position（第 233 行），`test_execution_block_says_reference_only` 与 `test_execution_block_unchanged_without_truncation` 都只用它，两条真实节点用例的 `current_position` 都是 0；持仓未知是没有给持仓信息时的默认状态（`get_position_status` 对空的 user_context 返回 unknown），定时分析就走这条分支；现版本的输出是对的（上面的 216,000 组与真实节点探针都证实），缺的只是回归锁，建议把 `test_execution_block_says_reference_only` 按三个持仓状态参数化，持仓未知断言新文案与“不含条件候选”，已持仓断言该行除说明行外逐字不变；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:296 — 同一个文件里还有三处卡上写明的行为没有被锁住，另外派发说明点名的“已持仓一侧的提示丢了截断说明”这一条也没有变红的用例；证据（都只在新文件 89 条里跑，前三条另跑了 1317 条同样全绿）：把 readiness_score.py:1198 的条件放宽成 `if plan_truncated:`，已持仓的 Buy Level 行也变成“当前动作 WAIT/等待人工复核 | 参考等级”，全绿；把说明行从区块顶部挪到区块末尾（卡上写的是“顶部加一行”），全绿；把截断分支里空仓的禁止动作缩成只剩入场类动作、丢掉“HOLD, REDUCE, EXIT, 减仓， 清仓， 止损”（卡上写的是“确定空仓时…禁止持仓动作”），全绿；把已持仓与持仓未知的提示里“交易方案被截断，结论不完整”删掉只留“需人工复核”，全绿——这一条对卡上的文字是等价的，卡只要求提示写需人工复核、截断说明由报告等级一行承担，而那一行被 20 条用例锁着，要不要锁住提示的原话由主会话定；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/agents/utils/readiness_score.py:1189 — 持仓一侧在折叠的诊断区里对 Risk Level 有三种说法：执行等级区块的说明行说“以下等级与门禁结果仅供人工复核，不构成可执行结论”，同一份报告的就绪度区块说“离场动作仍按 Risk Level 执行”，执行等级区块自己又印“Risk Level：Risk Level 4（立即清仓）”与“主输出为 Risk Level”，已持仓的读者要问“到底能不能按 Risk Level 4 离场”只能靠默认可见的系统动作一行回答；这是卡第 (2) 条（系统动作盖过 Risk Level 4）与第 (6) 条（离场动作不进禁止动作）放在一起的必然结果，结构上与 HEAD 既有的“门禁未通过 + 已持仓”分支同形，不是新的矛盾类别，但说明行的“不构成可执行结论”对持仓一侧说过了头，建议对已持仓改成“入场相关等级仅供参考，离场动作仍按 Risk Level”，或者由孟明确截断时离场也要等人工复核并同步改就绪度那一句；证据：真实三个节点，已持仓、Risk Level 4 钉死、交易员方案截断，改动后系统动作“WAIT/等待人工复核”（改动前“立即清仓”）、`process_signal` 由 SELL 变 HOLD、就绪度允许动作“持有， 止损触发， 减仓触发， 观察”、Bark 由“结论：立即清仓…动作：EXIT”变成“结论：等待人工复核…动作：WAIT”且推送里没有风险等级；verified

对派发说明第四节其余几项的结论（没有立发现）：

- **第 1 轮那条 P2 是否收口**：行为上收口。同一场景（空仓、门禁通过、Buy Level 2、Risk Level 0、交易员方案截在“不交易情形”行中间、带标注）改动后全文里不再有“允许动作：观察， 条件试仓”与“条件候选：Buy Level 2（条件试仓）”：就绪度区块是“允许动作：观察”“禁止动作：买入， 加仓， 追涨， 条件试仓， 确认建仓， 积极建仓， HOLD, REDUCE, EXIT, 减仓， 清仓， 止损”与“⚠️ 交易方案被截断，结论不完整，需人工复核；不可据以入场。”，报告等级一行带“· 交易方案被截断，待人工复核”；执行等级区块第 5 行是说明行，Buy Level 行是“当前动作 WAIT/等待人工复核 | 参考等级：Buy Level 2（条件试仓）”。企业微信正文前 900 字里依次是“动作：等待人工复核”“动作码：WAIT”、执行质检的“系统动作：等待人工复核”“禁止交易条件：交易方案被截断，结论不完整，需人工复核。”、就绪度的“允许动作：观察”与那句 ⚠️ 提示、末尾“系统动作：WAIT/等待人工复核”；剩下的可执行口径只有风控经理正文自己的“最终交易建议：仅限条件试仓，等待明确触发”和记录这次改写的 D-002 说明行，属于卡上“不做”里写明的正文那一句。
- **短线时点层与“Strong Action Gate：通过”够不够**：够。说明行在同一区块第 5 行，对“以下”一整段生效；默认可见的只有系统执行结论四行；这两处是等级名不是动作。要再稳一点可以把短线时点层那一行也加上前缀，属建议，没有列发现。
- **持仓一侧的 Buy Level 行没改**：与系统动作并排读不自相矛盾。“Buy Level 3（确认建仓）”是等级名，同一份报告的禁止动作里有“确认建仓”，上方说明行又先说了不构成可执行结论；空仓与持仓未知加前缀是因为对它们“当前动作 WAIT”是事实，对已持仓不是（离场仍按 Risk Level），这个不对称是有意的。
- **新文案会不会被别处读出动作**：三句新文案各自单独、接在看多正文后、接在旧的“条件候选”行后，喂给 `_extract_decision_keyword`、`_extract_decision_semantics`、`_extract_generated_execution_action`、`compute_wait_reason_codes`、`resolve_report_fields`，与不加时结果逐项相同；没有可信区块时“Buy Level 2（条件试仓）”这段文字会被方向分类读成偏多，旧行“条件候选：Buy Level 2（条件试仓）”完全一样，而生产里这两行永远在诊断标记之后，`_semantic_model_scope` 会整段剥掉。真实最终决策文本上：关键词决策 HOLD、`_extract_generated_execution_action` 得（WAIT, 等待人工复核）、`process_signal` 空仓 WAIT 持仓 HOLD、`resolve_report_fields` 得 WAIT/等待人工复核。`DecisionCard.parseDecision` 先读后端的 decision 与 action_label，读到的是“等待人工复核 / WAIT”（静态阅读，没起浏览器）。`reportText.ts` 的切分见门禁。企业微信与 Bark 见上一条发现里的证据和下面的边界核实。
- **真实链路用例是不是真的**：替身挂在 HTTP 层（`httpx.MockTransport` 传给 `http_async_client` 与 `http_client`），`max_retries=0`，构造参数与 `get_llm()` 对 glm-5.4 的生产参数一致（model、temperature 0、timeout 300、max_retries 0、base_url、api_key）；把 `UnifiedChatOpenAI.astream` 里补标注的判断关掉，`TestRealStreamToFinalDecision::test_cut_stream_ends_in_waiting_for_human_review` 变红，说明没有绕过真实的 astream。整份文件不碰网（第二道护栏零命中），但文件自带的护栏拦不住，见第一条发现。
- **调用点、默认值、第三种取值**：见门禁，没有漏。
- **三个视角**：实现者视角见范围与逐字节不变两条；用户操作视角——网页默认可见“等待人工复核”徽标、“WAIT”标签、风控经理正文与“系统动作：WAIT/等待人工复核”，交易员方案一段以“【输出被截断】…”结尾，就绪度与执行等级两个区块折叠；企业微信靠结构化的“动作：等待人工复核 / 动作码：WAIT”开头，正文超过约 900 字时摘要里看不到截断那一行；Bark 标题与结论行是“等待人工复核 / WAIT”。风控与数据真实性——全程离线、没有生产库写入、完整方案不被误伤、截断方案不授权入场也不拦离场，四条都有上面的证据。
- **主会话与运行档案的说法**：没有当证据。DEVLOG 写“24 个变异全部变红”，我这边派发说明点名的十个里九个变红、一个存活（见建议级第一条）。

变异表（只跑新文件；数字是变红的用例数）：

| 变异 | 结果 | 变红的用例 |
|---|---|---|
| 就绪度区块的降级整体关掉 | 23 | `test_readiness_block_authorizes_no_entry` 18、`test_flat_account_may_only_observe`、`test_exit_actions_of_a_position_that_may_exist_are_kept` 2、`TestRealRiskManagerNode::test_truncated_plan_is_downgraded_everywhere`、`TestRealStreamToFinalDecision::test_cut_stream_ends_in_waiting_for_human_review` |
| 执行等级的说明行关掉 | 2 | `test_execution_block_says_reference_only`、`TestRealRiskManagerNode::test_truncated_plan_is_downgraded_everywhere` |
| Buy Level 行不改 | 3 | `test_execution_block_says_reference_only` 与上面两条真实节点用例 |
| 就绪度那处调用少传 `plan_truncated` | 2 | 两条真实节点用例 |
| 执行等级那处调用少传 `plan_truncated` | 2 | 两条真实节点用例 |
| `plan_truncated` 恒为 False | 2 | 两条真实节点用例 |
| 标注比对改回严格比对 | 1 | `TestNoticeSurvivesTheNodePath::test_closed_tagged_json_is_stripped_but_the_notice_stays` |
| 确定空仓的分支扩到持仓与持仓未知 | 2 | `test_exit_actions_of_a_position_that_may_exist_are_kept` 2 |
| 已持仓一侧只去掉买入、加仓 | 10 | `test_readiness_block_authorizes_no_entry` 9、`test_exit_actions_…[unknown]` |
| 已持仓一侧的提示丢了截断说明 | 存活 | 无（对卡上文字等价） |
| Buy Level 行的条件候选文案回来 | 3 | `test_execution_block_says_reference_only` 与两条真实节点用例 |
| 另加：报告等级一行的截断后缀去掉 | 20 | `test_readiness_block_authorizes_no_entry` 18 与两条真实节点用例 |
| 另加：空仓仍允许条件试仓 | 9 | `test_readiness_block_authorizes_no_entry` 6、`test_flat_account_may_only_observe` 与两条真实节点用例 |
| 另加：截断分支挪到门禁分支之前 | 11 | `test_readiness_block_authorizes_no_entry` 9 与两条真实节点用例 |
| 另加：持仓一侧禁止动作不并入入场类动作 | 3 | `test_readiness_block_authorizes_no_entry` 3 |
| 另加：持仓一侧允许动作不过滤入场类动作 | 5 | `test_readiness_block_authorizes_no_entry` 3、`test_exit_actions_…` 2 |
| 另加：持仓一侧提示去掉“离场动作仍按 Risk Level 执行” | 2 | `test_exit_actions_…` 2 |
| 另加：空仓提示去掉截断说明 | 1 | `TestRealRiskManagerNode::test_truncated_plan_is_downgraded_everywhere` |
| 另加：说明行文案弱化成“仅供参考” | 2 | `test_execution_block_says_reference_only`、`TestRealRiskManagerNode::…` |
| 另加：截断行去掉“等待人工复核” | 3 | `test_execution_block_says_reference_only` 与两条真实节点用例 |
| 另加：去掉系统动作的降级分支 | 26 | `test_every_combination_waits_for_human_review` 20、`test_marked_cut_is_downgraded` 4 与两条真实节点用例 |
| 另加：真实 astream 不补标注 | 1 | `TestRealStreamToFinalDecision::test_cut_stream_ends_in_waiting_for_human_review` |
| 另加：Buy Level 行只对空仓改（持仓未知不改） | 存活 | 无，1317 条也全绿 |
| 另加：Buy Level 行对已持仓也改 | 存活 | 无，1317 条也全绿 |
| 另加：说明行挪到区块末尾 | 存活 | 无 |
| 另加：空仓禁止动作丢掉持仓动作 | 存活 | 无，1317 条也全绿 |

## 已知边界核实（不计发现）

逐条重跑或核对过，都与卡上的记录相符，没有哪一条的后果比卡上写的更重：

- 正文为空的截断：交易员正文是空串、`finish_reason=length`，研究方案带完整入场条件，空仓、门禁通过、Buy Level 2、Risk Level 0，改动前后都是“ENTER/条件入场”、`process_signal` BUY，交易员方案一段是空的。卡上写的就是这个后果。提醒一句：003 的设计说明里点名“模型在思考阶段就把输出额度用完”这种情形，当前模型默认带思考，这类截断未必比写出半截的少见；卡名是“一律”，孟确认时要看着这一条。在允许修改的路径里加一句“交易员方案为空时不给 ENTER”就能补上，但那不是截断标注的事，另立卡合适。
- 推送与持仓看板：Bark 标题与结论行已是“等待人工复核 / WAIT”，“要点”仍从正文摘；持仓、Risk Level 4、截断时 Bark 里没有任何风险等级，改动前是“立即清仓 / EXIT”；这次改动的报告等级后缀会被 Bark 的“风险：”一行带到（“风险等级限制开仓 · 交易方案被截断，待人工复核”）。持仓看板“交易员建议”本轮没有重跑，引用第 1 轮。卡上写的是“另立卡”，到 21:01 `docs/TASKS.md` 里还没有对应的卡（1215-005、006 是另外两件），收口前要立出来，否则第 1 轮的两条建议级只剩一句“另立卡”。
- anthropic 与 google 客户端不追加标注：`grep` 只在 openai_client.py 与 trade_setup.py 命中标注逻辑，与卡一致；生产当前用哪家我没核实。
- 标注落进未闭合的机读注释：交易员截在 VERDICT 注释里，执行质检仍识别，改动后三处口径一致；前端渲染不出来这一条引用第 1 轮，本轮没重跑。
- 观察原因码没有截断项：钉死等级时是 CONFLICT，门禁未通过时多一个 GATE_BLOCKED，不钉等级时是 DATA_MISSING、GATE_BLOCKED、CONFLICT；那个 CONFLICT 来自执行质检自己的“冲突检查：未发现明显执行时点冲突”一行命中了冲突正则，改动前就有。
- 下游照抄标注：交易员在完整方案里照抄了标注文字，改动后是“WAIT/等待人工复核”，改动前是“ENTER/条件入场”；偏安全的误判，与卡一致。
- `delta: null` 收尾分片：我的探针里这种收尾分片的 `finish_reason` 被库保留、标注照常追加、降级生效，与第 1 轮报告里“识别不出”的说法不同；属 UPSTREAM-1215-003 的范围，没有深究。

## 未覆盖

- 真实浏览器、真实模型、FastAPI 进程都没有跑。网页的结论来自静态阅读加用仓库的 TypeScript 离线转译 `reportText.ts` 跑真实文本；`DecisionCard.tsx`、`Reports.tsx`、持仓看板只读了代码。
- 企业微信与 Bark 只调了纯文本构造函数，没有发请求；企业微信只看了前 900 字，正文很长时摘要里看不到截断那一行这件事只在代码层面成立。
- 全量测试没跑（按约束）。卡的门禁与 13 个相关文件之外的回归没跑。风控经理打回重写的多轮循环没有跑真实图，只按代码阅读判断“当前方案带标注才降级”。
- 主会话与实现工自己跑的测试和探针是否离线、有没有写生产库，我保证不了，只能保证我自己跑的：红线快照前后一致。
- 生产当前用的提供方没有核实（不读 .env），anthropic 与 google 那条边界的实际影响面未确认。
- `docs/TASKS.md` 里 UPSTREAM-1215-003 那张卡的改动、`docs/task_runs/UPSTREAM-1215-003-*` 与 003 的真实采流记录不在本轮范围，没有审。`docs/DEVLOG.md` 只读了本卡那一段，里面两个占位符（复审标题与复审验证）要等这份报告。
- 英文提示词下的行为没看；标注是中文常量，按子串比对与提示词语言无关。
- 新测试文件放到 HEAD 版代码上跑不了（导入不到 `TRUNCATED_PLAN_BLOCKER`，收集阶段就报错），所以“整份新文件对 HEAD 的区分力”没有数字；第 2 轮新增用例的区分力由上面的变异表覆盖。