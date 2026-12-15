FAIL

## 门禁

测试都在 `mktemp -d /tmp/ta-review-1208-004.6CNSBJ/` 建的临时副本里重跑（rsync 排除 .git、.venv、node_modules、*.db*、.env*、logs、eval_results、dist、__pycache__ 等；用副本自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；跑完已删除）。副本与工作区逐文件比对 3561 个文件（已跟踪加未跟踪可见），只有两个 `.env.example` 因排除规则不在副本里；仓库是 editable 安装且 `tradingagents` 是命名空间包，已确认副本里各模块的 `__file__` 都落在副本路径下。复审在本机时间 22:25 到 22:56 进行，在 18:00 之后，不需要用到派发说明第七节转述的授权，我也没有把它当作任何事情的同意。

1. 门禁 1，卡的 14 个文件：退出码 1；最后一行 `2 failed, 816 passed in 15.65s`。失败的是派发说明点名的两条既有失败：`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
2. 同一组里的 13 个既有文件在“改动前”副本上（四个源文件换回 HEAD 内容，去掉新用例文件）：退出码 1；最后一行 `2 failed, 746 passed in 18.00s`；失败的是同两条。新用例文件单独跑：退出码 0；最后一行 `70 passed in 1.08s`。
3. 门禁 2，仓库里 `git diff --check`：退出码 0，无输出。
4. 门禁 3，五个文件各跑 `python -m py_compile`（`PYTHONPYCACHEPREFIX` 指向临时目录，仓库里不落 .pyc）：退出码都是 0；五个文件与副本逐字节相同。
5. 第四节第 4 项，相关回归：`tests/` 下提到 signal_processing 的 16 个既有文件，加 test_c003_short_strategy_filter.py、test_fund006a_provider_replay.py、test_trading_graph_multi_horizon.py、test_report_ux002_semantics_audit.py，共 20 个文件，改动前后各跑一遍：退出码都是 1；改动前最后一行 `8 failed, 802 passed in 18.64s`，改动后 `8 failed, 802 passed in 18.04s`；失败集合完全相同（c003 一条、decision_replay 一条、multi_horizon 一条、test_hy008_half_year_e2e_acceptance.py 五条），路径和时间归一化后两份日志逐行相同；日志里 `TA_PYTEST_PROD_DB_GUARD` 出现 0 次。
6. 探针与变异不是测试：探针脚本放在临时目录里，把副本路径放到 `sys.path` 最前，带隔离的库路径、空知识库和占位密钥，同一份脚本分别对“改动前”和“改动后”两棵树跑再比对输出；变异是每次用 APFS 克隆出一份新的“改动后”副本，做恰好一次的字符串替换，再经副本的 `scripts/isolated_pytest.sh` 只跑新用例文件。
7. 仓库状态：复审前后 HEAD 都是 fd6231f，暂存区为空，`git status --short` 与开始时一致，五个复审文件的 sha 与我 22:26 取的副本相同；我没有改仓库里任何文件。

## 发现

- [P1] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:308 — 新增的“只有星号的前缀按句首处理”让收尾星号绕过了名词短语保护：动作词被加粗、后面紧跟名词时判成动作，改动前这些文本读不出动作；证据：同一探针在两棵树上跑 `_extract_decision_keyword`（has_position 为 None 和 True）与 `_extract_decision_semantics`（持仓），`**卖出**压力较大` 由 UNKNOWN 变 SELL、持仓语义由 中性/HOLD/HOLD 变 偏空/REDUCE/SELL，`**清仓**压力` 由 UNKNOWN 变 SELL，`**买入**信号尚未出现` 与 `**买入**机会不大` 由 UNKNOWN 变 BUY；不加粗的对照 `卖出压力较大`、`买入信号尚未出现`、`买入机会不大` 改动前后都是 UNKNOWN；机理是第 303 行的 suffix 以 `**` 开头、第 314 行的 noun_suffix 匹配不上，第 308 行又把前缀清空；新用例只钉了不加粗的 `卖出压力较大`（变异 M08 去掉第 308 到 309 行只让 `**买入**`、`**卖出**` 两行变红）；这类标记在 45 条真实历史结论和仓库已存文本里都没有出现，属于潜在路径；在抛弃式副本里把 suffix 先去掉收尾星号再做名词检查，上面四条回到 UNKNOWN，新用例 70 条仍全过；verified
- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:293 — “评级”作为语境词在自由文本里开了 16 个字符的窗口，评级下调和评级机构的叙述句被读成动作，其中三条是从正确的 HOLD 翻成 BUY；证据：`评级由买入下调至中性` 由 HOLD 变 BUY，`评级从买入下调至中性` 由 HOLD 变 BUY，`分析师评级由买入下调至中性，维持观望` 由 HOLD 变 BUY（这三条的持仓语义也由 中性/HOLD/HOLD 变 偏多/HOLD/BUY），`评级机构预计买入放缓` 由 UNKNOWN 变 BUY，`评级下调引发机构减持` 由 UNKNOWN 变 SELL（持仓语义 偏空/REDUCE/SELL），`评级下调后散户买入` 由 UNKNOWN 变 BUY；对照 `评级：由买入下调至中性` 的关键词路径仍是 HOLD，语义路径却翻成 偏多/BUY；变异 M03（去掉语境词“评级”）在新用例里只让 `评级上调至买入`、`评级下调至卖出` 两行变红，带冒号的标签行并不依赖它；verified
- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:924 — “强烈买入”“强烈卖出”（第 911、924 行）按复合动作处理，任何前缀都算动作，否定句、降级叙述和新闻报道口吻都判成 BUY 或 SELL；证据：`没有强烈买入`、`无法强烈买入`、`近期强烈买入的机构减少` 由 UNKNOWN 变 BUY，`大股东强烈卖出被警示` 由 UNKNOWN 变 SELL，对照 `没有买入`、`无法买入`、`近期买入的机构减少`、`大股东卖出被警示` 改动前后都是 UNKNOWN；`评级：从强烈买入下调至中性`、`评级从强烈买入下调至中性` 由 HOLD 变 BUY，`强烈买入评级被下调` 由 UNKNOWN 变 BUY；`某券商给予强烈买入评级`、`新闻：高盛首次覆盖给予强烈买入评级，目标价30元`、`北向资金强烈买入` 都由 UNKNOWN 变 BUY，也就是把第三方评级和资金叙述当成了本系统的决策；同类弱点在既有复合词上本来就有（`没有建仓`、`无法增持` 改动前就是 BUY），这次扩到了新词，任务卡要求的“否定句不触发”在上面几句不成立；verified
- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:987 — 新标签用 re.search 取第一处“评级：”，前面泛指的或过期的评级压过后面的最终评级，与 `最终建议` 取最后一处的既有优先级不一致；证据：`评级：买入\n目标价 12 元\n最终评级：卖出` 由 UNKNOWN 变 BUY，`上次评级：买入\n最终评级：卖出` 由 UNKNOWN 变 BUY，`信用评级：AAA\n评级：买入\n最终评级：持有` 由 HOLD 变 BUY；对照 `最终建议：买入\n正文若干\n最终建议：卖出` 改动前后都是 SELL（`_latest_explicit_recommendation` 取最后一处）；变异 M04c（标签只留 `最终评级|投资评级`）新用例 70 条全绿、0 条变红，裸“评级”这个分支没有任何用例，而它正是让“上次评级”“分析师评级”“一致评级”命中标签的原因；在抛弃式副本里把标签收窄到这两个分支后，上面三条的关键词路径分别是 SELL、SELL、HOLD；verified
- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:438 — 标签优先级和两个新词只加在 `_extract_decision_keyword`，同文件的语义路径没有同步（第 438 到 445 行 `_infer_research_direction` 的标签表、第 354 到 372 行 `_classify_research_direction` 的词表、第 473 到 477 行 `_latest_explicit_recommendation`），同一文本的 decision 与三层语义互相矛盾，改动前两者一致；证据：`前期建议买入。\n最终评级：卖出` 的 process_signal 由 BUY 变 SELL，`_extract_decision_semantics` 仍是 偏多/HOLD/BUY；`评级：持有\n方向：看多` 的 decision 由 BUY 变 HOLD，语义仍是 偏多/HOLD/BUY；`评级：买入\n方向：看空` 的 decision 由 SELL 变 BUY，语义仍是 偏空/REDUCE/SELL（持仓）；`强烈买入` 的 decision 由 UNKNOWN 变 BUY，语义仍是 中性/HOLD/HOLD；两个调用方是 api/main.py:3541（decision）和 api/services/report_service.py:1443（缺三层语义的行兜底补算）；新用例只断言关键词路径；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/agents/risk_mgmt/aggressive_debator.py:43 — 风险辩论一侧有同样的重复注入且没有修，不在本卡范围（卡只写多头、空头，允许修改也不含这三个风控辩论节点），建议另立卡；证据：真实节点渲染两轮（zh、en 各一遍），改动前后结果相同：第一轮 conservative 的提示词里 ARG_AGGRESSIVE_1 出现 2 次，第一轮 neutral 里 ARG_AGGRESSIVE_1 与 ARG_CONSERVATIVE_1 各 2 次，第二轮 aggressive 里 ARG_CONSERVATIVE_1 与 ARG_NEUTRAL_1 各 2 次；多头空头一侧同一探针改动后每轮每条发言都是 1 次（改动前最新一条 2 次）；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:659 — 任务卡在领卡之后由主会话自行扩大了允许修改并改写了实现要点和验收方式，提交前需要孟知情；证据：未提交 diff 里 docs/TASKS.md 第 652、658、659、661 行被改，第 664 行新增更正记录“领卡后（21:56 至 22:15）：允许修改加上两个研究员节点文件”；改动内容与“去重只能落在节点把 history 传给模板的那一处”相符，两个节点文件各只有一行 import 和一行调用；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_004_debate_and_rating_parsing.py:94 — 两条“表自检”用例只断言表里自己写的 changed 标记，不对照改动前的行为，任何实现都能过；节点用例只看提示词，不断言节点返回的 state.history 仍含全部发言；证据：第 94 到 101 行只比较 CHANGED_CASES 与 KEPT_CASES 的长度和标记；我在两棵树上实跑这 38 行，17 行确实不同、21 行相同（结论成立，但不是这两条用例证明的）；变异 M06、M06b 只让提示词计数用例变红；我的探针里多头、空头两个节点连跑三轮，各轮返回的 history 都等于完整历史；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:650 — 评级解析这一半在本地真实数据上没有可观察的收益，新增的误判面却落在叙述句上，卡上描述也有一处与事实不符；证据：工作区里 45 条真实历史结论（tradingagents/portfolio/analysis/delta_log/*.json）改动前后回放，decision 与语义 0 条变化（45 条都是 HOLD/HOLD/WAIT），其中含“评级”0 条、含“强烈买入”或“强烈卖出”0 条、含加粗动作词 0 条；tradingagents/prompts/ 里没有任何提示词要求输出“评级”“强烈买入”“强烈卖出”；仓库已存文本里 `**买入**`、`**卖出**` 只出现在本任务的测试与运行档案里；卡上写 `清仓` 原先返回 UNKNOWN，实跑改动前就是 SELL（新用例表也标成未变）；verified

已做且没有发现问题的部分（供定位，不是结论）：

- 辩论历史：真实的多头、空头节点连跑三轮（zh、en 各一遍），改动后每轮提示词里每条发言恰好 1 次，改动后 state.history 每轮都等于完整历史；`current_response` 为空、与历史末尾不同、历史末尾带空白、研究经理把 `current_response` 设成自己的全文这四种情形，传给模板的行为与改动前相同，调用方的历史字符串没有被改。
- 新词不绕过门禁：用真实的 `build_trade_quality_check` 与 `_format_visible_execution_summary` 拼出带诊断块的文本，系统动作为 WAIT 或 等待人工复核、方案带截断标注、旧式 `Strong Action Gate：未通过`、`系统动作：等待人工复核`、空仓、VERDICT 与标签冲突，正文换成 `最终评级：买入`、`强烈买入`、`**买入**`、`评级：清仓`、`强烈卖出`、`**卖出**` 六种，共 54 组；除 VERDICT 为看空的 7 组按 VERDICT 读出 SELL（改动前后相同）外，其余 47 组的 decision 改动前后都是 HOLD 或 WAIT。
- 否定与条件：`不建议买入`、`暂不买入，等待回调`、`不建议强烈买入`、`最终评级：不建议买入`、`最终评级：不宜买入`、`最终评级：暂不买入`、`若放量突破则买入`、`回调后可考虑买入` 读出来与改动前相同；`分析师称"**买入**"`、`所谓**买入**时机未到`、`不建议**买入**`、`禁止**买入**`、`**不建议买入**` 都没有被新规则判成动作。
- 英文边界：`**Sell**-off` 与 `SELL**-off` 无匹配，`**Sell**` 在偏移 2，`SELL*condition` 无匹配，`SELL**` 在偏移 0，`a-SELL` 无匹配；写成先消耗星号的错误形式（M02）与把边界改回去（M01）各让 6 条用例变红（表里三条加边界表里三条）。
- 其余变异：M04 去掉整行标签让 2 条变红；M05 去掉两个强烈词让 3 条变红（只去掉买 2 条，只去掉卖 1 条）；M07 让 `history_without_current` 原样返回让 6 条变红；M09 去掉行中守卫、M10 去掉末尾空白容忍各让 1 条变红。

## 未覆盖

- 三条门禁没有在真实工作区里跑，是在逐字节相同的临时副本里跑的；副本没有 `.env`、`.git`、数据库、logs、eval_results，数字与派发说明的预期一致，但不是仓库内直跑的结果。
- 没有跑 `scripts/subagent_guard.py protected` 的红线快照比对（主会话的职责）；我只核对了 HEAD、暂存区、`git status --short`、五个复审文件的内容和 .pyc 的修改时间在复审期间没有变化。
- 没有联网查看上游参考代码（simonlin1212 的 rating.py），英文边界“依据上游”这一说法没有独立核实，只核实了行为本身。
- 没有读生产数据库和报告表；历史回放只覆盖工作区里 45 条 delta_log JSON 和仓库自带的回放用例。
- 没有跑全量测试，只跑了卡的 14 个文件和 20 个相关文件。
- 没有看真实模型的输出；上面几条误判在真实报告里会不会出现，目前只有“45 条里 0 条”这一个数据点。
- 前端没有看：decision 与三层语义矛盾时界面怎么显示没有核实。
- 新用例只覆盖 zh 模板；en 模板的历史去重只有我的探针覆盖，没有用例。