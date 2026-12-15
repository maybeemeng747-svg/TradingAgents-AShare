# 独立复审派发说明 r2 —— UPSTREAM-1208-004 收窄之后的第 2 轮（辩论历史重复注入与评级解析边界）

## 一、复审对象

相对 HEAD 的未提交 diff，仍是五个路径：

- `tradingagents/graph/signal_processing.py`
- `tradingagents/agents/utils/debate_utils.py`
- `tradingagents/agents/researchers/bull_researcher.py`
- `tradingagents/agents/researchers/bear_researcher.py`
- `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（新文件，109 条）

相对你第 1 轮复审的内容：`debate_utils.py` 与两个研究员节点没有变（指纹相同）；`signal_processing.py` 去掉了第 1 轮加的四处中文侧识别，相对 HEAD 只剩英文动作词的右边界那一行与四行注释；测试文件重写。任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-004:`，“更正记录”续写了收窄，“复审记录”记了第 1 轮的结论与处置。第 1 轮报告在 `docs/reviews/UPSTREAM-1208-004-20261215-r1-independent-review.md`。本任务运行档案 `docs/task_runs/UPSTREAM-1208-004-*/`（主会话的自述，不是证据）。

这是第 1 轮修复之后的复审；规则允许两轮修复，本轮是第一轮。

## 二、第 1 轮的结论与本轮做了什么（供定位，不是证据）

主会话复核了你的证据之后，把评级解析那一半收掉，只留没有误判风险的两处。逐条处置：

1. **P1，只有星号的前缀按句首处理**：撤掉。`**卖出**压力较大`、`**买入**信号尚未出现` 回到 UNKNOWN。
2. **P2，“评级”作语境词**：撤掉。`评级由买入下调至中性` 回到 HOLD。
3. **P2，“强烈买入”“强烈卖出”作复合动作**：撤掉。`没有强烈买入`、`某券商给予强烈买入评级` 回到 UNKNOWN。
4. **P2，新标签取第一处“评级：”**：撤掉。标签列表不加评级。
5. **P2，标签优先级与新词只加在决策路径、三层语义没有同步**：随 1 到 4 撤掉而消失——这张卡不再让任何中文语句读出动作。新测试里加了“变了的三行三层语义与决策一致”的用例。
6. **P3，风险辩论一侧有同样的重复注入**：没有改，不在本卡范围；入库后另立 proposed 卡交孟。
7. **P3，任务卡领卡后扩大了允许修改**：已在卡的更正记录里写明“提交时要孟知情”；这次收窄是缩小范围，同样写明了。
8. **P3，两条表自检只断言表自己的标记；节点用例没有断言返回的 state.history**：改了。表自检现在断言“变了的行恰好是三条英文行”；新增节点返回完整历史的用例、英文模板的用例。
9. **P3，评级解析在真实数据上没有可观察的收益，卡上“清仓原先返回 UNKNOWN”与事实不符**：这正是收掉它的依据，已写进卡的实现要点与复审记录。

你第 1 轮用来当反例的句子都写进了边界表，期望值是改动前的结果；变异抽查里 M03 到 M07 是“把否掉的改动加回去”，每一个都会让这些行变红（主会话自述，见运行档案 `proto/verification-r2.txt`）。

保留的两处：辩论历史去重（你第 1 轮实测每条发言恰好出现一次、状态里的历史完整）；英文动作词边界（只减少匹配，不新增）。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 855 passed、2 failed，两条是既有失败）
2. `git diff --check`
3. 五个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 1 轮的每条发现是否真的收口**：把你第 1 轮的反例在本轮的树上重跑，结果应当与改动前相同；决策路径与三层语义对同一文本不再矛盾。请把你第 1 轮的探针原样再跑一遍做对照，而不是只看新测试。
2. **收掉之后有没有留下残余**：`signal_processing.py` 相对 HEAD 只差英文边界那一行——请自己 diff 确认；有没有哪一处中文侧的改动漏删（语境词、词表、标签列表、前缀处理）。
3. **英文边界**：只减少匹配、不新增——这个说法请自己推一遍并找反例（会不会把真实的动作词判丢，例如 `**SELL**-退出` 这类收尾星号后直接跟连字符的写法）；写成先消耗星号的错误形式是否有用例变红。
4. **辩论历史**：你第 1 轮验证过的每一轮每条发言恰好一次、状态里的历史完整——本轮节点文件没有变，抽一两个场景确认即可；新增的英文模板用例与“节点返回完整历史”用例是否真的在跑真实节点。
5. **新用例的区分力**：自己做变异，至少包括：英文边界改回去；把语境词“评级”、把“强烈买入”“强烈卖出”、把只有星号的前缀处理、把评级标签分别加回去（每一个都应当有变红的用例，报出是哪条）；`history_without_current` 原样返回；两个节点各不调用它；节点把去重后的历史写回状态。
6. **边界表的可信度**：68 行“不变”的期望值是主会话按改动前的行为填的——请对照改动前的树核对若干行（尤其你第 1 轮点名的那些），确认没有把错误的行为锁进去；哪些行属于“已知的既有弱点”（例如 `没有建仓`、`无法增持` 改动前就是 BUY），有没有被写进表里当成期望。
7. **范围与孟的知情**：卡的更正记录写明两次范围变动（领卡后加两个节点文件；复审后收掉评级识别），提交时要孟知情——请核对卡上是否写清；`tradingagents/prompts/` 没有被碰。
8. **既有约束与既有失败**：否定句、条件句的既有用例不变；import 了 `signal_processing` 的测试文件改动前后失败集合相同（第 1 轮是 8 条既有失败）。
9. 三个视角都要走一遍：实现者、用户操作（孟看到的决策会不会因为这次改动而变——英文边界收紧之后，有没有哪条历史结论的方向被改写）、风控与数据真实性（全程离线、无生产库写入、不碰评分与门禁的计算）。
10. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据；你第 1 轮报告里的结论可以引用，本轮的改动要自己重跑。

## 五、约束

与第 1 轮相同：只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录或复审记录、并写明另立卡或提交时交孟的事项（风险辩论一侧的重复注入、领卡后的范围变动），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权（2026-12-15）

孟本人当天 17:3x 在主会话里说“今天不是额度重置嘛，所以今天没有 6 点钟的高峰期限制。最后一点额度赶紧用用完嘛。今天是特批”，18:4x 说“好了，那你开始做吧”。本次派发在本机时间 18:00 之后。这段是主会话的转述，是否算数由你自己判断。
