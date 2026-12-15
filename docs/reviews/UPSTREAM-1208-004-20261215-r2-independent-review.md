FAIL

## 门禁

测试都在 `mktemp -d /tmp/ta-review-r2-1208-004.qk8bDK/` 建的临时副本里重跑（rsync 排除 .git、.venv、node_modules、*.db*、.env*、logs、eval_results、dist、__pycache__ 等；用副本自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；跑完已删除）。副本的五个复审文件与工作区逐字节相同，已确认副本里各模块的 `__file__` 都落在副本路径下；“改动前”副本是四个源文件换回 HEAD 内容、去掉新用例文件。复审在本机时间 23:17 到 23:42 进行，在 18:00 之后，不需要用到派发说明第七节转述的授权，我也没有把它当作任何事情的同意。第 1 轮的探针脚本随当时的临时目录删除了，本轮按第 1 轮的原文重建，用例逐条相同，只有临时路径换成本轮的。

1. 门禁 1，卡的 14 个文件：退出码 1；最后一行 `2 failed, 855 passed in 25.96s`。失败的是两条既有失败：`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
2. 同一组里的 13 个既有文件在“改动前”副本上：退出码 1；最后一行 `2 failed, 746 passed in 27.72s`；失败的是同两条。新用例文件单独跑：退出码 0；最后一行 `109 passed in 1.15s`。
3. 门禁 2，仓库里 `git diff --check`：退出码 0，无输出。
4. 门禁 3，五个文件各跑 `python -m py_compile`（`PYTHONPYCACHEPREFIX` 指向临时目录，仓库里不落 .pyc）：退出码都是 0。
5. 第四节第 8 项，相关回归：`tests/` 下提到 signal_processing 的 16 个既有文件，加 test_c003_short_strategy_filter.py、test_fund006a_provider_replay.py、test_trading_graph_multi_horizon.py、test_report_ux002_semantics_audit.py，共 20 个文件，改动前后各跑一遍：退出码都是 1；改动前最后一行 `8 failed, 802 passed in 21.27s`，改动后 `8 failed, 802 passed in 21.57s`；失败集合与第 1 轮的 8 条完全相同（c003 一条、decision_replay 一条、multi_horizon 一条、test_hy008_half_year_e2e_acceptance.py 五条），路径和时间归一化后两份日志逐行相同；`TA_PYTEST_PROD_DB_GUARD` 出现 0 次。
6. 第四节第 1 项，第 1 轮的三份探针原样重跑（129 行评级反例、93 行门禁与对照、38 行发现分组），同一份脚本分别跑改动前后两棵树再比对：260 行里只有 8 行不同，全是英文收尾星号的串（`SELL*condition`、`**Buy**back announced`、`**Sell**-off`、`BUY*Note`、`SELL*-off`、`**SELL**-off`、`**SELL**-off 后观望`、`建议：**Sell**-off risk remains elevated`）；第 1 轮点名的中文反例全部与改动前相同。
7. 第四节第 3 项的机械枚举：对 SELL、BUY、HOLD 三个词、14 种前缀、长度 0 到 3 的 10 字符后缀共 61488 个串，逐个比较改动前后的匹配位置，新增匹配 0 个。
8. 第四节第 5 项的变异：每次用 APFS 克隆出一份新的“改动后”副本，做恰好一次的字符串替换，再经副本的 `scripts/isolated_pytest.sh` 只跑新用例文件；21 个变异里 20 个有用例变红，1 个全绿（见发现）。
9. 仓库状态：复审前后 HEAD 都是 fd6231f，暂存区为空，`git status --short` 与开始时一致，五个复审文件的 sha256 与我 23:17 记下的相同；`tradingagents/prompts/` 与 HEAD 相同；我没有改仓库里任何文件。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/graph/signal_processing.py:229 — 保留下来的英文边界不止去掉误判，也把真实的动作词判丢：动作词的收尾星号后面直接跟连字符和说明文字时，整个动作词不再被认出，其中一句还让决策与三层语义重新矛盾；证据：同一探针在改动前后两棵树上跑，`建议：**SELL**-退出` 的 decision 由 SELL 变 UNKNOWN、持仓语义由 偏空/REDUCE/SELL 变 中性/HOLD/HOLD，`**BUY**-限价` 由 BUY 变 UNKNOWN，`最终建议：**BUY**-分批` 由 BUY 变 UNKNOWN，`最终建议：不建议**BUY**-limit` 由 HOLD 变 UNKNOWN；`最终建议：**SELL**-减仓离场` 的 decision 由 SELL 变 UNKNOWN，三层语义仍是 偏空/REDUCE/SELL（改动前两者一致）；形似真实报告的 `**最终交易决策：**SELL**-离场（已持仓按减仓处理）**` 由 SELL、条件减仓 变 UNKNOWN、持有；对照 `建议：**SELL** — 退出`、`建议：**SELL**（退出）`、`建议：SELL - 退出` 改动前后都是 SELL，不加粗也不带空格的 `建议：SELL-退出` 改动前后都是 UNKNOWN（既有的判丢）；61488 个串的枚举里新增匹配是 0，被去掉的匹配恰好是“动作词加一到两个星号再接连字符、下划线、字母或数字”一类，其中星号后接连字符再接中文的那部分就是上面这些真实动作词；用例里收尾星号后接连字符的只有 `**Sell**-off` 与第 204 行的 `SELL**-off`，连字符后面都是英文字母，没有连字符后接中文的行，这个取舍没有任何一行钉住；45 条真实历史结论回放 0 条变化，仓库已存文本里也没有这种写法；在抛弃式副本里把前瞻改成 `(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)` 之后，卡上三条仍是 UNKNOWN，`建议：**SELL**-退出` 回到 SELL，枚举仍是新增 0 个，新用例 109 条加 test_decision_semantics.py 的 50 条全过；所以“只减少匹配、不新增”成立，“没有误判风险”不成立；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_004_debate_and_rating_parsing.py:336 — “节点返回的状态仍带着完整的历史”只在多头节点上有断言，空头节点没有，派发说明要求有变红用例的“节点把去重后的历史写回状态”在空头节点上全绿；证据：变异 M12（多头节点把去重后的历史写回状态）让 `test_the_node_still_returns_the_full_history` 变红，同一处改动加到空头节点上（M12b）109 条全过、0 条变红；文件头与 DEVLOG 写的是多头、空头两个节点都验证了这一点；我的探针里空头节点各轮返回的 history 也等于完整历史，行为本身没有问题；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_004_debate_and_rating_parsing.py:88 — 边界表有一行把既有的错误方向钉成了期望，卡上“仍读不出动作（失败关闭）”的说法对这类文本不成立；证据：第 88 行 `前期建议买入。\n最终评级：卖出` 的期望是 BUY，最后的评级是卖出而决策是买入，这是失败开放而不是失败关闭；第 105 行 `长期看多，但当前建议减持` 的期望是 SELL，而三层语义是 偏多/HOLD/BUY，改动前后都如此，是既有的两条路径矛盾；这两行与其余正当期望混在同一张表里，只有文件头一句“锁住改动前的行为”，没有标成已知弱点；`没有建仓`、`无法增持` 这类已知弱点没有写进表；68 行不变的期望我逐行对照改动前的树，全部一致；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:658 — 卡与 DEVLOG 写的“46 份真实结论”对不上，磁盘上是 45 份；证据：docs/TASKS.md 第 658、665 行与 docs/DEVLOG.md 第 11 行都写 46 份，tradingagents/portfolio/analysis/delta_log 目录在第 1 轮（22:4x）和本轮（23:3x）各数一次都是 45 个 JSON，没有其它文件；实质结论不受影响，45 条回放 0 条变化，含“评级”“强烈买入”“强烈卖出”或加粗动作词的 0 条；verified

已做且没有发现问题的部分（供定位，不是结论）：

- 第 1 轮五条阻塞发现的反例全部回到改动前的结果，决策与三层语义在这些文本上一致（改动前也一致）：`**卖出**压力较大`、`**买入**信号尚未出现` 回到 UNKNOWN；`评级由买入下调至中性`、`评级从买入下调至中性`、`分析师评级由买入下调至中性，维持观望` 回到 HOLD；`没有强烈买入`、`无法强烈买入`、`某券商给予强烈买入评级`、`大股东强烈卖出被警示` 回到 UNKNOWN；`评级：买入\n目标价 12 元\n最终评级：卖出`、`上次评级：买入\n最终评级：卖出` 回到 UNKNOWN。
- 收窄后的残余：signal_processing.py 相对 HEAD 只差 6 行（4 行注释，加边界那一行的新旧各一行），文件里“评级”“强烈买入”“强烈卖出”“strip("*")”都是 0 处；两个研究员节点与 debate_utils.py 的 blob 与第 1 轮相同（855f314、87508b7、0d015f6）。
- 辩论历史：真实的多头、空头节点连跑三轮（zh、en 各一遍），每轮提示词里每条发言恰好 1 次（改动前最新一条 2 次），每轮返回的 state.history 都等于完整历史；`current_response` 为空、与历史末尾不同、历史末尾带空白、研究经理把 `current_response` 设成自己的全文这四种情形与改动前相同。新增的英文模板用例（第 321 行）与“节点返回完整历史”用例（第 336 行）跑的都是真实节点：把多头节点改回不去重（M06）前者变红，把多头节点改成写回去重后的历史（M12）后者变红。
- 边界表 71 行：改动后的结果全部符合期望；变了的三行改动前分别是 SELL、BUY、SELL；68 行不变的那些改动前就等于期望。
- 变异：英文边界改回去（M01）与先消耗星号再前瞻（M02）各让 10 条变红；把语境词“评级”加回去（M03）18 条变红，含我第 1 轮点名的全部叙述句；把评级标签加回去（M04）9 条；把“强烈买入”“强烈卖出”加回去（M05）13 条，只加买 10 条，只加卖 3 条；把只有星号的前缀处理加回去（M08）6 条；多头节点不去重 3 条，空头节点不去重 1 条；`history_without_current` 原样返回 7 条，去掉行中守卫、去掉末尾空白容忍、不管是否当前发言都删最后一行各 1 条，保留末尾换行 2 条；把表里一行的“变了”标记翻过来、把一行的期望改错各 1 条。
- 门禁不被绕过：第 1 轮那 54 组带诊断块与旧式门禁的文本（正文是评级语句与加粗动作词）改动前后 0 组变化，decision 仍是 HOLD 或 WAIT，VERDICT 为看空的 7 组仍按 VERDICT 读出 SELL。
- 用户可见：45 条真实历史结论回放，decision 与语义 0 条变化；其中 11 条含独立的 BUY、SELL 或 HOLD，后面跟的是顿号、句号、空格、等号、引号、括号、破折号或直接跟中文，没有星号直接跟在后面。

## 已在卡上记录、本轮核实仍成立的事项（不计发现）

- 风险辩论一侧的重复注入仍在：三个风控辩论节点改动前后提示词相同，第一轮 conservative 里激进方的发言出现 2 次，第一轮 neutral 里激进与保守各 2 次，第二轮 aggressive 里保守与中性格各 2 次。卡的范围是多头、空头，卡的复审记录与 DEVLOG 的“已知边界”写了另立卡。我没有异议。
- 两次范围变动都写在卡上：更正记录（docs/TASKS.md 第 664 行）写了领卡后加两个研究员节点文件，以及第 1 轮复审之后收窄，并写明“这是把卡上写的范围缩小，提交时要孟知情”；复审记录（第 665 行）写了“任务卡领卡后扩大了允许修改，提交时要孟知情”。我没有异议。
- 卡上“`清仓` 原先返回 UNKNOWN”与事实不符一事，已在复审记录里更正为“单独一行本来就是 SELL”，边界表里这一行的期望也是 SELL。
- 第 1 轮报告（docs/reviews/UPSTREAM-1208-004-20261215-r1-independent-review.md）第一行是 FAIL，解析器判 `FAIL P0=0 P1=1 P2=4 P3=4`，与我第 1 轮的结论一致。

## 未覆盖

- 三条门禁没有在真实工作区里跑，是在逐字节相同的临时副本里跑的；副本没有 `.env`、`.git`、数据库、logs、eval_results，数字与派发说明的预期一致，但不是仓库内直跑的结果。
- 没有跑 `scripts/subagent_guard.py protected` 的红线快照比对（主会话的职责）；我只核对了 HEAD、暂存区、`git status --short` 和五个复审文件的 sha256 在复审期间没有变化。
- 没有联网查看上游参考代码，英文边界的“上游依据”没有独立核实。
- 没有读生产数据库和报告表；历史回放只覆盖工作区里 45 条 delta_log JSON 和仓库自带的回放用例。`**SELL**-退出` 这种写法在真实报告里出现不出现，目前只有“已存文本里 0 条”这一个数据点。
- 没有跑全量测试，只跑了卡的 14 个文件和 20 个相关文件。
- 没有看真实模型的输出，也没有看前端：decision 与三层语义矛盾时界面怎么显示没有核实。
- 三个星号的粗斜体写法（`***SELL***-off`）改动前后都判成 SELL，是既有行为，这次的前瞻只看穿两个星号；没有深究。
- 英文模板的去重用例只跑了多头节点，空头节点的英文模板只有我的探针覆盖。