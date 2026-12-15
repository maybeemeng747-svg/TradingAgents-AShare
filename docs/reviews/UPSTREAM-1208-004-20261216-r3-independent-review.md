FAIL

UPSTREAM-1208-004 第 3 轮独立复审。本机时间 2026-12-16 00:30 前后开始、约 01:20 结束，不在每天 14:00 到 18:00 的时段内；派发说明第七节那段授权是主会话的转述，我没有拿它当依据。对象是相对 HEAD `fd6231f` 未提交的五个路径。结论：第 2 轮点名的“英文边界收得过紧”已经收口，历史去重、节点用例、已知弱点的标注、份数更正都核实成立；但英文边界这一处仍有一类真实动作词相对改动前被读丢，卡、代码注释和 81 行表都没有写到，所以判 FAIL。发现共两条：一条 P2、一条 P3。主会话的说明与运行档案（含 `proto/`）没有当作证据使用。

## 门禁

全部在 `mktemp -d` 的临时副本里跑，跑完已删除。`after` 是工作区的逐字节副本，五个路径的 sha256 前 8 位与仓库相同（`3e5badc9`、`db8ab7c2`、`d3d3db23`、`1f79ec0b`、`2b01ae0c`）；`before` 是把四个源码文件换成 `git show HEAD:路径`、删掉新测试文件的副本；`PYTHON` 指向仓库的 `.venv/bin/python`。探针脚本把副本路径放在 `sys.path` 最前，并断言导入到的 `tradingagents.graph.signal_processing` 来自副本。

1. 卡的门禁：`scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，`after` 副本：退出码 1，最后一行 `2 failed, 890 passed in 35.84s`。两条失败是 `tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 和 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，与派发说明所说的两条既有失败相同。
2. 同一组文件去掉新测试文件（13 个），`before` 副本：退出码 1，最后一行 `2 failed, 746 passed in 25.31s`，失败的是同样两条。本卡没有新增失败。
3. 新测试文件单跑，`after` 副本：退出码 0，最后一行 `144 passed in 1.29s`。
4. `git diff --check`（仓库，只读）：退出码 0，无输出。
5. 五个 Python 文件逐个 `python -m py_compile`（字节码缓存指向临时目录，仓库里没有写入）：5 个都是退出码 0，无输出。
6. `git diff --quiet HEAD -- tradingagents/prompts`（仓库）：退出码 0，提示词模板没有被碰。
7. 相关回归：`tests/` 下 import 了 `signal_processing` 的 20 个文件（名单附在本节末尾）。`before` 副本最后一行 `8 failed, 802 passed in 25.30s`，`after` 副本最后一行 `8 failed, 802 passed in 27.98s`，两边失败集合逐条相同：`test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`test_decision_replay.py::TestReplay603256::test_semantics`、`test_hy008_half_year_e2e_acceptance.py` 的 5 条（`test_e2e_half_year_knowledge_chain_consistency` 的 s1、s2、s3 三个参数，`test_rebuttal_alerts_route_to_daily_digest_without_priority_reminder`，`test_supported_facts_route_to_fact_update_daily_digest`）、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。`TA_PYTEST_PROD_DB_GUARD` 在三份日志里命中 0 次。
8. 复审结束时仓库状态：HEAD 仍是 `fd6231f`，暂存区为空，五个路径的指纹与复审开始时相同。我没有写入仓库里的任何文件，没有碰数据库文件、`eval_results/`、`logs/` 和两个 `session-archive-20261207-*.md`。

相关回归的 20 个文件：`test_c001_position_validation_gate.py`、`test_c003_short_strategy_filter.py`、`test_c005_delta_check.py`、`test_decision_replay.py`、`test_decision_semantics.py`、`test_e_series_fixes.py`、`test_fund006a_provider_replay.py`、`test_hy004_half_year_report_block.py`、`test_hy008_half_year_e2e_acceptance.py`、`test_p0_p1_acceptance.py`、`test_p11_has_position.py`、`test_report_ux002_semantics_audit.py`、`test_report_ux003_wait_reason_codes.py`、`test_report_ux004_local_knowledge_replay.py`、`test_report_ux005_knowledge_action_semantics_replay.py`、`test_trading_graph_multi_horizon.py`、`test_upstream_1208_003_llm_resilience.py`、`test_upstream_1215_002_truncated_plan_downgrade.py`、`test_upstream_v081_absorption.py`、`test_v006_decision_e2e_replay.py`。

“必须做的检查”逐条的结果（都是我自己跑的）：

- 检查 1，第 2 轮的 P2 是否收口：已收口。第 1、2 轮的 129 句评级探针，改动前后只有 8 句不同，全是英文词（`SELL*condition`、`**Buy**back announced`、`**Sell**-off`、`**SELL**-off`、`**SELL**-off 后观望`、`SELL*-off`、`BUY*Note`、`建议：**Sell**-off risk remains elevated`），其余 121 句（否定句、条件句、名词短语、第 1 轮点名的叙述句）读数不变；第 2 轮的形状与本轮在这 129 句上读数相同。第 2 轮点名的 `**SELL**-退出`、`建议：**SELL**-退出`、`最终建议：**SELL**-减仓离场`、`**BUY**-限价`、`最终建议：**BUY**-分批`、`**HOLD**-继续观察` 本轮与改动前逐项相同，决策与三层语义一致。系统动作、门禁、截断计划那组 93 句和最终结论那组 38 句，改动前后 0 句不同。反例：有，就是第一条发现里的那 16 句，它们不在表里四行“变了”的行里。
- 检查 3，前瞻的推导：我自己枚举了 3214578 个串（22 种前缀；全部 95 个可打印 ASCII 字符做后缀、长度到 2；15 个字符的字母表、长度到 4；0 到 5 个星号接 0 到 3 个连字符再接 13 种结尾），先像生产代码一样转大写再比。相对 HEAD 的形状：新增匹配 0 个；被去掉的匹配全部落在“动作词 + 1 到 2 个星号 +（词字符，或连字符加字母数字）”这一类里，类外 0 个。按类分：星号后接字母 18492、接数字 16332、接下划线 7824；星号后接连字符再接字母 1152、再接数字 1104。三个以上的星号仍读作动作，与改动前相同。新用例那条逐字符对照：参照形状是改动前的那一个（测试第 334 行），判据没有写错，不是空转——把边界改回 HEAD、改回第 2 轮的形状、去掉 `(?!-)`、去掉连字符分支、`{0,2}` 改 `{0,3}`、去掉左边界、把判据里的类放宽，它都会变红。派发说明写的是 11 个字符的字母表、43920 个串，文件里实际是 9 个字符（`*-_A0退，()`）、24600 个串；不影响结论。
- 检查 4，变异（每个变异单独起一份新副本）：11 个指定变异全部变红——英文边界改回 HEAD：15 条红；改回第 2 轮收得过紧的形状：15 条红（含 `test_rating_table` 的 `建议：**SELL**-退出`、`**BUY**-限价`、`最终建议：**BUY**-分批`、`最终建议：**SELL**-减仓离场`、`**最终交易决策：**SELL**-离场（已持仓按减仓处理）**` 五行）；去掉 `(?!-)`：5 条红；去掉连字符分支：9 条红；`{0,2}` 改 `{0,3}`：1 条红（`test_longer_suffixes[***-off]`）；去掉左侧边界：2 条红；空头节点不去重：2 条红（`test_bear_prompt`、`test_english_template_shows_it_once_too` 的空头参数）；空头节点把去重后的历史写回状态：1 条红（`test_the_node_still_returns_the_full_history` 的空头参数）；多头节点不去重：3 条红；多头节点写回去重后的历史：1 条红；`history_without_current` 原样返回：8 条红。另外把第 1 轮否掉的四处改动分别加回去，分别是 20、11、14、6 条红。测试自身数据的变异：把某一行“不变”的标记翻成“变了”1 条红；把某一行“不变”的期望改错 1 条红；把 `建议：**SELL**-退出` 的期望改错 2 条红；把代码里的连字符分支改回只认字母而测试不动，只有逐字符对照那 1 条变红。
- 检查 5，已知弱点：三行在改动前的树上就是现在这个读数（`建议：SELL-退出` 读不出动作；`前期建议买入。` 换行接 `最终评级：卖出` 读成买入；`长期看多，但当前建议减持` 决策路径 SELL、三层语义 BUY），不是本卡造成的。81 行在持仓为 None 和 True 时逐行比对两条路径，只有那一行打架，且已标明；持仓为 False 时决策路径统一答 WAIT、三层语义仍给方向，这是空仓的既定设计，不是打架，两棵树相同。把打架的那一行从集合里拿掉，1 条变红；拿掉另外两行，0 条变红，与主会话的自述一致。
- 检查 6，表的可信度：81 行在改动前的树上逐行核对，77 行“不变”的期望全部等于改动前的读数；4 行“变了”的标记与两棵树的实际差异一一对应；本轮树上 81 行的实际读数全部等于期望。
- 检查 7，两个节点：新增的英文模板用例和“返回完整历史”用例跑的是真实节点（见检查 4 的四个节点变异，空头、多头各有变红的用例）。
- 检查 8，范围与知情：`signal_processing.py` 相对 HEAD 只差注释和前瞻那一处（8 行），没有中文侧的残余（语境词、复合动作词、标签列表、前缀处理都不在了）；更正记录写明了两次范围变动和“提交时要孟知情”，本轮五个路径没有再变；卡与 DEVLOG 写的都是 45 份，磁盘上可见的 `delta_log` 结论文件也是 45 个。
- 检查 9，既有约束与既有失败：见上面第 7 条；否定句、条件句的读数没有变。
- 检查 10，三个视角：实现者——diff 与卡的实现要点一致，只有历史去重的小函数、两个研究员节点的调用点和英文边界一处，没有超范围的代码改动，新用例跑的是真实节点；问题是测试把“去掉以数字开头的说明”也写成了预期（见发现）。用户操作——45 条可见的真实历史结论加那条隐藏记录回放，改动前后 0 条变化，决策路径全是 HOLD、三层语义的执行动作全是 HOLD；它们里面没有一句含加粗动作词、星号或连字符接动作词的写法。空历史、第一轮、`current_response` 为空、历史末尾不是当前发言、末尾带空白这几种情况，去重函数都原样返回历史。手写的常见写法里有读丢的，见发现。风控与数据真实性——全程离线，没有调用模型，没有写任何数据库；diff 没有碰评分和门禁的计算；读丢的方向是失败关闭（UNKNOWN，落到 HOLD 或 WAIT），没有失败开放的路径；相对 HEAD 没有新增匹配。
- 检查 2 与检查 11：检查 2 的结果就是下面两条发现；检查 11 已遵守。

## 发现

- [P2] tradingagents/graph/signal_processing.py:231 — 新前瞻把“1 到 2 个收尾星号后面是 ASCII 字母或数字（可以直接接，也可以隔一个连字符）”一律当成更长的英文词去掉，其中有一类其实是真实动作词后面直接跟说明文字，本轮相对改动前由读出变成读不出，卡、代码注释和 81 行表都没有写到：以数字开头的说明（`最终建议：**SELL**-5%止损`、`**BUY**2成仓`、`建议：**SELL**5%止损`、`最终建议：**BUY**-20日线上方分批`、`**HOLD**-3个月`）和以英文字母开头的中文说明（`最终建议：**SELL**-ATR止损`、`最终建议：**BUY**-MA20上方`、`动作：**BUY**-A股`、`**HOLD**-Q3财报后`）；卡上把代价只写成 `**BUY**-limit` 这一种“与 `**Sell**-off` 靠规则分不开”的写法，DEVLOG 和测试只写了规则、没写这个后果，测试文件头第 12 到 13 行“加粗动作词后面直接接连字符和说明文字的，改动前后都读作动作”因此不成立；证据：本轮树上 `最终建议：**SELL**-5%止损` 决策路径由 SELL 变 UNKNOWN，持仓时三层语义由 偏空/REDUCE/SELL 变 中性/HOLD/HOLD（条件减仓变成持有）；`最终建议：**SELL**-5%止损，减仓离场` 决策 UNKNOWN、三层语义仍是 偏空/REDUCE/SELL，改动前两者一致；`## 风控结论` 换行接 `**最终交易决策：**SELL**-ATR止损（已持仓按减仓处理）**` 这一句由 SELL、条件减仓 变 UNKNOWN、持有，和表里保留的那一行只差说明文字；77 句探针里相对改动前变了 35 句，19 句是英文词和英文注释（预期之内），另外 16 句就是这一类；表里没有一行这样的句子，把代码里的连字符分支改回只认字母而测试不动，只有逐字符对照那一条变红，说明测试把去掉数字开头的说明当成了预期；verified
- [P3] tradingagents/graph/signal_processing.py:231 — `**BUY**-limit` 这一类（收尾星号和连字符后面是纯英文或纯 ASCII 的注释，如 `**SELL**-exit`、`**BUY**-to-cover`、`**BUY**-T+1`）确实没有不含词表的规则能与 `**Sell**-off` 分开，接受为已入表的取舍；但卡上没写它的一个后果：这类句子里只要另有词让三层语义读出方向，决策路径与三层语义就在本卡之后开始互相矛盾，而表自检只查表里的 81 行；证据：`最终建议：**SELL**-exit，减仓离场` 改动前决策 SELL、三层语义 偏空/REDUCE/SELL，本轮决策 UNKNOWN、三层语义不变；verified

对第一条发现的说明：

- 复现：在副本上把副本路径放到 `sys.path` 最前，调用 `tradingagents.graph.signal_processing._extract_decision_keyword("最终建议：**SELL**-5%止损", has_position=True)`，改动前的树返回 `SELL`，本轮的树返回 `UNKNOWN`；`_extract_decision_semantics` 用同一句，改动前 `偏空/REDUCE/SELL`，本轮 `中性/HOLD/HOLD`。其余句子方法相同。对照组：`建议：**SELL** - 5%止损`（连字符后有空格）、`建议：**SELL**-５%止损`（全角数字）、`建议：**SELL**（5%止损）` 本轮仍读 SELL；不加粗的 `建议：SELL-5%止损` 两棵树都读不出（既有的读不出，不是本卡造成的）。
- 为什么算问题而不是取舍：去掉这一类没有对应的收益。英文复合词没有以数字开头的；以字母开头的中文说明里，ASCII 那一段后面跟的是汉字，而 `Sell-off`、`Buyback`、`BUY-limit` 后面跟的是空格、行尾或 ASCII 字符，靠“ASCII 这一段后面是不是汉字”分得开。卡上“靠规则分不开”只对纯英文、纯 ASCII 的注释成立。
- 实际影响可能很小，如实说明：本机 45 份真实结论里没有这类写法，提示词模板也不要求输出英文动作词；读丢的方向是失败关闭。但卡与测试写出来的规则不是代码实际做的事，而且修法很小。
- 我在丢弃的副本里验证过一个修法（只供返工参考）：前瞻写成 `(?![A-Z0-9_])(?!\*{{0,2}}(?:[A-Z_]|(?=-[A-Z])(?!-[A-Z0-9]*[^\x00-\x7F])))(?!-)`，即数字不再算词的一部分，连字符分支只去掉“ASCII 这一段后面不是汉字”的；逐字符对照里的类相应改成 `^\*{1,2}(?:[A-Z_]|-(?=[A-Z])(?![A-Z0-9]*[^\x00-\x7F])[A-Z0-9]*)`。结果：新文件加 `test_decision_semantics.py` 194 条全过；同样的 3214578 个串相对 HEAD 新增 0；16 句里的 15 句回到改动前的读数（`**BUY**-T+1` 是纯 ASCII 的注释，仍读不出）；四行“变了”的行、`**SELL**-exit` 仍是 UNKNOWN；否定句 `最终建议：不建议**BUY**-MA20追入`、`最终建议：不建议**BUY**-2成仓追高` 仍是 HOLD。注意不能简单把 `[A-Z0-9_]` 改成 `[A-Z_]`：那样 `BUY5` 这类会新增匹配（我枚举出 262224 个）。
- 复审自身的遗漏，如实说明：`-[A-Z0-9]` 这个形状是我在第 2 轮报告里建议的，当时没有试以数字开头的说明；星号后直接接数字的那一支从第 1 轮起就在卡里，我前两轮也没有把它当问题。这不改变它是本卡相对改动前的行为倒退。

对第二条发现的说明：建议在卡的实现要点里补一句，或把这类句子作为已知弱点入表；修不修由孟定。

## 卡上已记录、本轮不重复计的事项

- 风险辩论一侧的重复注入：仍成立。三个风控辩手的节点文件本轮没有改，前一位辩手的最新发言在激进、保守、中性的提示词里各出现 2 次（中文、英文模板都试了，改动前后相同）；卡上写的是另立卡。截至复审时 `docs/TASKS.md` 里还没有对应的 proposed 卡，只有本卡和 DEVLOG 里的“另立卡”字样。
- 领卡后的两次范围变动：卡的更正记录写明了，并写了“提交时要孟知情”；本轮没有再变。我认为这样处置没有问题。
- 决策关键词路径的三条已知弱点：对照改动前的树，三条都是本卡之前就有的，读数没有被本卡改动；卡与 DEVLOG 写的是另立 proposed 卡交孟，同样还没有立。
- `delta_log` 里的孤儿记录：`tradingagents/portfolio/analysis/delta_log/.json`（3936 字节，2026-05-13 生成）存在；`delta_check.py` 按 stock_code 拼路径取文件，不列目录，所以不影响读取；记录没有被动过，待孟定。

## 未覆盖

- 门禁只在仓库外的逐字节副本上跑，没有在仓库工作区里直接跑（约束如此）。
- 没有跑全量 `tests/`；20 个相关文件之外的既有失败没有评估。
- 没有调用真实模型，也没有真实模型的输出样本：探针里的句子都是我手写的；真实结论只有本机 `delta_log` 里那 45 份。历史去重后提示词里每条发言只出现一次，这对辩论质量的影响没有评估。
- 只探到解析函数（`_iter_keyword_occurrences`、`_extract_decision_keyword`、`_extract_decision_semantics`、`process_signal`）和多头、空头两个节点；接口层与前端怎样展示“决策 UNKNOWN、三层语义偏空”没有跟。
- 英文报告里的英文注释（`**BUY**-limit`、`**SELL**-exit`）没有不含词表的分法，本轮没有设计词表方案。
- 三个以上星号的写法（`***SELL***-off`）仍读作动作，改动前也如此；新用例把 `{0,2}` 钉住了，它不会被无意改回，但这个问题本身没有解决。
- 逐字符对照那一条用例的两个断言各自是所在性质唯一的守卫（删掉任何一个，144 条仍全绿）；`HYPHEN_EXPLANATION_TEXTS` 里拿掉一行也不会有用例变红（143 条全绿，该句的决策仍由表钉着，丢的只是三层语义一致那条断言）。这些是测试自身分辨力的边界，不是代码缺陷，没有计成发现。
- 主会话自述的 26 个变异我没有照着复现，只跑了自己列的 27 个（21 个变红，6 个存活，存活的都是上面说的测试自身数据的变异）。
- `git status --short` 在复审结束时是 12 项（6 个已跟踪文件有改动、暂存区为空，其余是未跟踪的两份复审报告、运行档案目录、两个 session-archive 文件和新测试文件），都不是我写的；我记录的复审开始时是 11 项，多出的是哪一项没有查清，五个路径的指纹没有变。