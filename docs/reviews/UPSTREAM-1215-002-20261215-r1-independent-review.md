FAIL

## 门禁

工作区 `/Users/maybee/TradingAgents-AShare`，分支 local/tradingagents-custom，HEAD 146f7f909c057cbb940c81bc8559cf3828a441d9（开始与结束相同），暂存区为空。复审时间 19:01–19:45，在 18:00 之后，不触发高峰条款，派发说明第七节的转述用不上。实验全部在 `mktemp -d` 的 `/tmp/ta-review-1215-002.uHEBEO` 里做（after / before=两个源文件换成 HEAD 版 / after2 / before2，rsync 排除项按派发说明），四个副本跑完已删，探针脚本与记录留在该目录的 `probes/`、`*.jsonl`、`*.log`。我没有改仓库里任何文件。

重跑的门禁（工作树内，只经 `scripts/isolated_pytest.sh`）：
1. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，退出码 0，末行 `1228 passed in 19.45s`，日志里 `TA_PYTEST_PROD_DB_GUARD` 0 次。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py`，退出码 0，末行 `107 passed in 2.59s`，守卫 0 次。
3. `git diff --check`，退出码 0，无输出。
4. 三个文件各自 `python -m py_compile`（`PYTHONPYCACHEPREFIX` 指向临时目录，不往工作树写 pyc），退出码都是 0。

工作树完整性：
- 三个复审文件 mtime 都是 18:57:24，结束时与开始时取的副本逐字节相同（trade_setup.py 28c66cac…、risk_manager.py dde720e7…、测试 08579e7a…）。`scripts/subagent_guard.py protected` 在两条门禁跑完后与开始快照一致。
- 结束时的快照有两处不同，都不是我造成的。其一，`tradingagents.db-shm` 的 mtime 变成 19:24:17（大小不变，`tradingagents.db` 与 `-wal` 自 19:03:07 起未变）；那一刻我在跑临时副本里的隔离测试和 rsync，我在工作树里唯一一次不带隔离的导入在 19:28 前后且只读常量；来源请主会话按守卫流程查。其二，19:04:39 新出现未跟踪目录 `docs/task_runs/UPSTREAM-1215-003-20261215-190318/`（内有 `live-stream-samples/`、`task.md`），`docs/TASKS.md` 同时被改，说明复审期间同一工作树里有别的工作在进行；不在复审范围内，复审文件没受影响。
- 第 1 条门禁按既有副作用重写了两个 git 忽略的文件 `tradingagents/portfolio/analysis/delta_log/301200.SZ.json` 与 `002837.SZ.json`（19:03）。

自己补的证据（都在临时副本里）：

- **标注能否到执行质检**：真实 langchain-openai 1.1.9 + `httpx.MockTransport`，替身按 `OpenAIClient.get_llm()` 的生产参数构造（断言 model_name / temperature / max_retries=0 / request_timeout / openai_api_base 与 `get_llm()` 一致），跑真实的研究总监、交易员、风控经理三个节点，进程内封掉 socket。交易员方案按 0–5 行截、`finish_reason=length`：
  - 带标注的 1–5 行，改动后空仓、持仓、持仓未知乘 Risk Level 0–4 全是“WAIT/等待人工复核”；改动前空仓 RL0 是“ENTER/条件入场”，持仓 RL4 是“立即清仓”，持仓 RL2 是“条件减仓”。
  - 不带标注的（`finish=stop`）改动前后完全相同。
  - 研究总监截断、风控经理截在 RISK_JUDGE 的 JSON 中间、三处各自截在未闭合的机读注释里，改动后都识别，改动前都是“ENTER/条件入场”。
  - 两种已知漏标里复现了 `delta: null` 收尾分片：改动前后都识别不出，属 UPSTREAM-1215-003。
- **卡的探针场景对照**（三个等级函数钉成门禁通过、Buy Level 2、Risk Level 0，其余照真实节点跑）：交易员方案截在“不交易情形”行中间，改动前 `process_signal`=BUY、execution_action=ENTER、action_label=条件入场，改动后 WAIT、WAIT、等待人工复核；完整方案前后相同；持仓 + Risk Level 4 + 截断，改动前“立即清仓 / SELL / EXIT”，改动后“WAIT/等待人工复核 / HOLD / WAIT”。
- **两条既有失败**（delta_log 基线相同的干净副本）：`tests/test_decision_replay.py::TestReplay603256::test_semantics` 改动前后都失败（163.61 != 180.0）。`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 改动前后第一次都失败、紧接着第二次都通过；它依赖 delta_log 里 72 小时内上一版结论的方向，是顺序相关的失败，与本卡无关。
- **完整方案不变**：用 HEAD 版模块跑 `test_complete_plan_check_is_unchanged` 的字面值与 `test_unmarked_results_match_the_probe` 的六个结果，13 条全过，字典逐项相同。
- **新用例的区分力**：把新文件放到 HEAD 版模块上跑（只补一个常量让它能导入），56 条里 40 条变红。16 条绿的是“不带标注结果不变”“模型自己写截断不算”这类用例，外加持仓 + 门禁未通过 + Risk Level 0/1 两条，旧分支本来就给“WAIT/等待人工复核”。
- **变异 22 个，21 个被杀**。只跑新文件；其中 5 个加跑了卡的整套门禁文件，同样只有新文件变红。

| 变异 | 变红的用例 |
|---|---|
| 检测恒为假 | 40 条：`test_notice_in_any_report_downgrades_the_check` 三段、`test_blocker_comes_before_the_reasons_it_causes`、`test_quality_section_lists_the_blocker_first`、`test_detection_follows_the_notice_constant`、`test_every_combination_waits_for_human_review` 28 条、`test_marked_cut_is_downgraded` 4 条、`TestDecisionFollowsTheSystemAction` 2 条 |
| 只看 trader_plan | 2 条：`test_notice_in_any_report_downgrades_the_check[investment_plan]`、`[final_decision]` |
| 只看 investment_plan，或只看 final_decision | 各 39 条（同上四类） |
| 各少看一段 | 各 1 条，对应的 `test_notice_in_any_report_downgrades_the_check[…]` |
| 按关键词“截断”匹配 | 3 条：`test_model_words_about_truncation_do_not_count` 2 条、`test_detection_follows_the_notice_constant` |
| 不把 action 置为“等待人工复核” | 5 条：三段的 `test_notice_in_any_report_downgrades_the_check`、`test_quality_section_lists_the_blocker_first`、`test_detection_follows_the_notice_constant` |
| 禁止交易条件加到末尾，或放到第二条 | 各 1 条：`test_blocker_comes_before_the_reasons_it_causes` |
| 去掉降级分支 | 24 条：`test_every_combination_waits_for_human_review` 20 条（空仓与持仓未知）、`test_marked_cut_is_downgraded` 4 条 |
| 降级让位 Risk Level 4 | 4 条：`test_every_combination_waits_for_human_review[gate_passed-4-no_position]`、`[gate_passed-4-unknown]`、`[gate_failed-4-no_position]`、`[gate_failed-4-unknown]` |
| 只在空仓降级 | 10 条：`test_every_combination_waits_for_human_review` 的 unknown 组合 |
| 把标注文案照抄进实现 | 1 条：`test_detection_follows_the_notice_constant` |
| 常量在模块顶层绑定 | 1 条：`test_detection_follows_the_notice_constant` |
| 降级文案写成 WAIT/观察 | 34 条 |
| action 写成“人工复核” | 5 条 |
| 降级挪到持仓未知之后 | 14 条 |
| 只置 action 不加禁止交易条件 | 37 条 |
| 检测恒为真 | 14 条（不带标注的用例全红） |
| 降级挪到整条链最后 | 56 条全绿，等价变异，最终结果与放最前相同，不算漏网 |

- **范围**：`git diff --stat HEAD` 只有 risk_manager.py（+7/-1）、trade_setup.py（+22）、`docs/TASKS.md`、`docs/DEVLOG.md`，加未跟踪的新测试。`tradingagents/llm_clients`、prompts、`api`、`frontend`、`scheduler`、`readiness_score.py` 相对 HEAD 无差异、无未跟踪文件。代码标注在两处源文件（3 处、1 处）与测试文件头都在。卡上“实现要点”五条与“允许修改”逐条核对无出入，“禁止修改”逐项未被碰。
- **逐个出口读截断方案**（改动后）：`_extract_decision_semantics` 与 `_extract_decision_keyword` 读到 WAIT、等待人工复核、HOLD；`api` 的 `resolve_report_fields` 给 decision=WAIT、execution_action=WAIT、action_label=等待人工复核；前端 `DecisionCard.parseDecision` 先读后端的 `decision` 与 `action_label`，读到的是“等待人工复核 / WAIT”；`backtest_service` 经 `process_signal` 得 HOLD，不进交易记录；`format_execution_block`、推送与看板见下面发现。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/agents/managers/risk_manager.py:137 — 降级只落在“系统动作”上，同一份最终决策里别的可执行口径没有跟着走：空仓 + Buy Level 2 + Risk Level 0 + 门禁通过、交易员方案带截断标注时，系统动作已是“WAIT/等待人工复核”，但同一份文本的执行就绪度区块（risk_manager.py:772 调 `format_readiness_score`）仍印“- 允许动作：观察， 条件试仓”“- 报告等级：…质量报告”，执行等级区块（risk_manager.py:839 调 `format_execution_block`）仍印“条件候选：Buy Level 2（条件试仓）”“Buy Level: 2（条件试仓）”“Strong Action Gate：通过”；改动前同一场景是“ENTER/条件入场”配“允许动作：观察， 条件试仓”，本来就自洽，本改动只改了一侧，报告变成自相矛盾，与卡的头一句要求（截断时不能给出任何可操作的决策）不符，卡的“不做”“已知边界”与 DEVLOG 都没列这条，新用例也没有一条碰这两段；证据：临时副本里跑真实三个节点（真实 langchain-openai 1.1.9 + httpx.MockTransport，替身按 `OpenAIClient.get_llm()` 的生产参数、max_retries=0，三个等级函数钉成卡的探针值），交易员方案截在“不交易情形”行中间、finish_reason=length，改动前 process_signal=BUY、execution_action=ENTER、action_label=条件入场，改动后 WAIT、WAIT、等待人工复核，两版最终决策都含“- 允许动作：观察， 条件试仓”和“- Buy Level：当前动作 WAIT/观察 | 条件候选：Buy Level 2（条件试仓）”，改动后企业微信正文（`build_report_message`，取前 900 字）里也带着这一行；`grep -c "允许动作\|format_execution_block\|format_readiness_score" tests/test_upstream_1215_002_truncated_plan_downgrade.py` 得 0；网页上这两段默认折叠在“系统审计详情”里（`frontend/src/utils/reportText.ts:35-83` 只把系统执行结论提进正文），决策卡与系统执行结论是对的；risk_manager.py 在本卡允许路径内，钉住 plan_truncated 时给这两段加说明或改允许动作即可收口，否则应由孟定为准许的已知边界写进卡里；verified
- [P3] /Users/maybee/TradingAgents-AShare/api/services/bark_notification_service.py:164 — 推送与持仓看板仍从被截断的正文里摘可执行口径（`api/` 与前端是本卡禁止修改的范围，记为残余出口，建议另立卡）：Bark 推送标题与“结论”行已是“等待人工复核 / 动作：WAIT”，但“要点”仍是从交易员正文摘的“风控：买入”，并带“止损价：9.2”；持仓 + Risk Level 4 + 截断时 Bark 推送里没有任何风险等级（改动前是“立即清仓 / EXIT”），只看 Bark 的人看不到离场提示；持仓看板“交易员建议”卡是 `tracking_board_service.py:187` 从方案正文正则摘的“最终交易建议：”那一行，不带段末标注；截在数字中间时“止损价：9.”被 `report_service.py:1402` 解析成 stop_loss_price=9.0，进了推送与看板“低位”；证据：同一真实节点探针，改动后 Bark body 为“结论：等待人工复核，方向：中性，动作：WAIT / 止损价：9.2 / 要点：- 风控：买入”（改动前“结论：条件入场…动作：ENTER / 止损价：9.2 / 要点：- 风控：买入”），持仓 Risk Level 4 截断场景改动前“结论：立即清仓…动作：EXIT”、改动后“结论：等待人工复核…动作：WAIT / 止损价：9 / 要点：- 风控：减仓 / - 触发：放量跌破 9.50 元”；`tracking_board_service.py:191-200` 的正则链在不导入项目的情况下复跑，截断方案摘到“买入**”，不含标注，渲染位置 `frontend/src/components/TrackingBoardPanel.tsx:995-998`。报告网页里风险提示是够的：系统执行结论“- Risk Level：4”紧贴系统动作且默认可见，执行等级与持仓执行层仍印“Risk Level 4（立即清仓）”，就绪度区块仍印“持仓风控动作仍按 Risk Level 执行”（`readiness_score.py:1369`）；企业微信靠正文前 900 字，我这份短样本里刚好带进了“- Risk Level：4”，正文一长就会截掉；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/anthropic_client.py:60 — “一律降级”的前提是标注存在，而标注只有 UnifiedChatOpenAI 会追加：`NormalizedChatAnthropic.astream` 只做正文归一化，`google_client.py` 的包装类同理，provider 选 anthropic 或 google 时（`factory.py:31-35` 可选）三段文本的截断不带标注，本卡的检测不会触发；这是 003 留下的范围缺口（003 的允许修改只有 openai_client.py 与 rate_limiter.py），本卡禁止改 `tradingagents/llm_clients/`，但卡上没记这条边界；证据：`grep -rn "TRUNCATED_NOTICE\|_mark_truncated\|_is_truncated" tradingagents api scheduler` 只命中 openai_client.py 与 trade_setup.py；MiMo 与 openai、ollama、openrouter、xai 都走 UnifiedChatOpenAI，不受影响；生产当前用的提供方我没有核实（不读 .env）；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/openai_client.py:127 — 标注直接接在正文后面，截断点落在未闭合的机读注释里时标注落进未闭合的 HTML 注释，前端渲染不出来：交易员提示词要求正文之后追加机读摘要（`tradingagents/prompts/zh.py:363`，末尾是 VERDICT 注释），风控经理末尾是 RISK_JUDGE 注释，截在这几处时交易员正文里只剩“最终交易建议：买入”，卡上“靠段末的截断标注提示”在这个位置不成立；执行质检与系统动作不受影响（按子串比对）；证据：用前端自己的解析器（`frontend/node_modules` 的 remark-parse + remark-gfm，即 `ReportViewer.tsx:173` 的插件组合，无 rehype-raw）解析“最终交易建议：买入”换行后接未闭合的 VERDICT 注释再加 TRUNCATED_NOTICE，标注落在 html 节点里（react-markdown 不渲染），截在普通行或表格里时落在 text 节点；真实节点探针确认这种截断下执行质检仍识别，改动后三处都是 WAIT/等待人工复核；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:54 — 截断降级后 wait_reason_codes 没有对应的原因码，决策卡 `frontend/src/components/DecisionCard.tsx:203` 的“观察原因”芯片显示的是 CONFLICT、DATA_MISSING、GATE_BLOCKED 或兜底的 NORMAL_NO_DATA，不提“方案被截断”；证据：真实节点探针里 `resolve_report_fields` 返回 wait_reason_codes 为 CONFLICT（门禁通过、Buy Level 2、Risk Level 0、截断），不钉等级的链路里是 DATA_MISSING、GATE_BLOCKED、CONFLICT；`compute_wait_reason_codes` 没有截断分支，常量表（signal_processing.py:14-20）里也没有；该接口属本卡禁止修改的范围，另立卡即可；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:65 — 新用例全是手工拼的文本（`_final_response` 自己按“风控经理会拼出的样子”拼），没有一条从真实节点带标注跑到执行质检；标注要穿过研究总监的 ShortSellingStreamFilter、风控经理的 `strip_tagged_json` 与 `_sanitize_short_selling_text` 才到 `build_trade_quality_check`，这段没有用例锁住，将来谁在节点里把标注清洗掉，56 条照样全绿；证据：`grep -c "create_risk_manager\|create_trader\|create_research_manager\|MockTransport"` 该文件得 0；我用真实库在临时副本跑通了（交易员、研究总监、风控经理各自截断，含截在注释里的三种，改动后都是 WAIT/等待人工复核），所以这是覆盖缺口不是行为错误；`docs/DEVLOG.md` 写的“没验证到的：真实的风控经理节点没有端到端跑”这里补上了；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/agents/utils/trade_setup.py:946 — 正文为空的截断没有标注（003 的设计），本卡也就不会降级：交易员一个字没写就撞长度上限时 trader_investment_plan 是空串，执行质检只读研究总监方案与风控经理正文，空仓 + Buy Level 2 + Risk Level 0 + 门禁通过下系统动作是“ENTER/条件入场”，改动前后相同；卡上写的是“正文为空的截断显示另议”，决策后果没有记；证据：真实交易员节点（MockTransport，流只有角色分片与空正文、finish_reason=length）后直接进执行质检与 `_format_visible_execution_summary`，0 行那一组 notice_in_plan=False，改动前后都是“- 系统动作：ENTER/条件入场”，而 1 行带标注的同一套输入改动后是“WAIT/等待人工复核”；verified

对派发说明第四节的其余几项，没有立发现的结论：

- **Risk Level 4 的取舍**：“持仓 + Risk Level 4 + 截断”确实是“WAIT/等待人工复核”，真实节点跑出。把分支挪到 Risk Level 4 之后有 4 条变红，但变红的是空仓与持仓未知的 Risk Level 4 组合；持仓 + Risk Level 4 的组合在去掉新分支后照样是“WAIT/等待人工复核”，因为禁止交易条件一加进去，原有的通用禁止条件分支就压过立即清仓。也就是说新分支真正改变的是空仓与持仓未知的文案，持仓一侧靠的是那条禁止交易条件。这个取舍在报告网页里够用（风险等级三处可见，其中一处默认展开），在 Bark 推送里不够，已写在上面的建议级里。
- **误判的两个方向**：正向（照抄标注）按卡是已知边界，复现了，确实降级。反向我找了这几处，都没丢：`"\n".join` 拼接、`_strip_generated_quality_section`（恒等）、`strip_tagged_json`（正则要求闭合，截在注释里不剥）、两处 ShortSellingStreamFilter 与 `finalize`、`filter_short_strategy`、`_sanitize_short_selling_text`、`sanitize_forbidden_strong_actions`（只动正文偏移之前）。`delta: null` 收尾分片与正文为空两处识别不出，前者属 003，后者见上面建议级。
- **用户操作视角**：只看最后决策的人，在网页决策卡、系统执行结论、报告列表、企业微信与 Bark 的标题行看到的都是“等待人工复核 / WAIT”，这句够了。不够的是展开“系统审计详情”之后和推送“要点”里残余的可执行口径，见上面两条。
- **主会话自述**：`docs/task_runs/` 下的 `proto/`、`probes/` 记录没有当证据用，以上都靠自己重跑。

## 未覆盖

- 真实浏览器没有跑。前端的结论来自静态阅读（`DecisionCard.tsx`、`Reports.tsx`、`TrackingBoardPanel.tsx`、`reportText.ts`）和用前端自己的 remark 解析器做的离线解析，`api/` 的结论来自直接调用 `resolve_report_fields` 与两个推送的纯文本构造函数，没有起 FastAPI 进程、没有写库。
- 生产当前用的提供方没有核实（不读 `.env`），所以 Anthropic / Google 客户端那条建议级的实际影响面未确认。
- 主会话自己跑的测试与探针是否离线、有没有写生产库，我保证不了，只能保证我自己跑的：红线快照除 `-shm` 那一处外一致，`-shm` 那处不是我的命令造成的。
- 全量测试没跑（按约束）；卡的门禁八个文件与 003 的文件之外的回归没跑。风控经理打回重写（revise）的多轮循环没有跑真实图，只按代码阅读判断“当前方案带标注才降级”。
- 两种漏标的断流只复现了 `delta: null` 收尾分片这一种，`[DONE]` 之前干净断开那种没试，两者都属 UPSTREAM-1215-003。
- 正向误判（下游模型照抄标注）在真实模型下的发生率没法离线验证。
- 英文提示词（`en.py`）下的行为没看；标注文案是中文常量，按子串比对与提示词语言无关，但没有跑。
- `docs/TASKS.md` 与 `docs/DEVLOG.md` 的改动按派发说明不在范围内，只读了 DEVLOG 的“取舍与已知边界”一段用来确认上面几条没有被记成已知边界；`docs/TASKS.md` 里对 UPSTREAM-1215-003 卡片的改动没有审。