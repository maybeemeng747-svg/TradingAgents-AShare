# 独立复审派发说明 r3 —— UPSTREAM-1208-004 第 2 轮复审之后的第 3 轮（辩论历史去重与英文动作词边界）

## 一、复审对象

相对 HEAD 的未提交 diff，仍是五个路径：

- `tradingagents/graph/signal_processing.py`
- `tradingagents/agents/utils/debate_utils.py`
- `tradingagents/agents/researchers/bull_researcher.py`
- `tradingagents/agents/researchers/bear_researcher.py`
- `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（新文件，144 条）

相对你第 2 轮复审的内容：`debate_utils.py` 与两个研究员节点没有变（指纹相同）；`signal_processing.py` 只改了前瞻那一处——由 `(?!\*{{0,2}}[A-Z0-9_-])` 改成 `(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)`（写成两个 rf-string 拼接），注释加两行；测试文件重写。任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-004:`，“更正记录”与“复审记录”续写了第 2 轮。前两轮报告：`docs/reviews/UPSTREAM-1208-004-20261215-r1-independent-review.md`、`docs/reviews/UPSTREAM-1208-004-20261215-r2-independent-review.md`。本任务运行档案 `docs/task_runs/UPSTREAM-1208-004-*/`（主会话的自述，不是证据）。

规则允许两轮修复，这是第 2 轮修复之后的复审；再判 FAIL，这张卡就停下交给孟。

## 二、第 2 轮的结论与本轮做了什么（供定位，不是证据）

1. **P2，英文边界收得过紧**：改成你在副本上试过的形状。主会话用同一份探针跑改动前、第 2 轮、本轮三棵树：`建议：**SELL**-退出`、`**BUY**-限价`、`最终建议：**BUY**-分批`、`最终建议：**SELL**-减仓离场`、`**最终交易决策：**SELL**-离场（已持仓按减仓处理）**` 的决策与三层语义，本轮与改动前逐项相同。
2. **这个形状的代价，如实入表**：`最终建议：不建议**BUY**-limit` 由 HOLD 变 UNKNOWN——星号、连字符后面是英文字母的写法与 `**Sell**-off` 靠规则分不开。它是表里第 4 行“变了”的行；三层语义三种持仓状态下都是 中性/WAIT 或 HOLD/HOLD。请你自己判断这个取舍该不该接受。
3. **相对改动前形状的逐字符对照**：新用例把改动前的形状当参照写在用例里，对 3 个词 × 10 种前缀 × 长度 0 到 3 的后缀（11 个字符的字母表）共 43920 个串，加 7 种更长后缀，断言“新形状的匹配是改动前的子集”且“被去掉的恰好是动作词 + 1 到 2 个星号 + （词字符 | 连字符加字母数字）”。
4. **P3，空头节点缺完整历史断言**：英文模板与“节点返回完整历史”两条用例改成多头、空头各跑一遍。
5. **P3，已知弱点没有标明**：`KNOWN_WEAK_TEXTS` 三行——你点名的两行，加 `建议：SELL-退出`（不加粗、不带空格的同一句，改动前就读不出，本轮也不新增匹配，所以仍然读不出）。表自检加了一条：决策路径与三层语义打架的行必须在这个集合里（主会话逐行比对 81 行的持仓 None 与 True，只有 `长期看多，但当前建议减持` 一行打架）。
6. **P3，份数**：卡与 DEVLOG 更正为 45 份。差异的原因：主会话按 `find` 计数多算了一个隐藏文件 `tradingagents/portfolio/analysis/delta_log/.json`（stock_code 为空，2026-05-13 生成）；`delta_check.py` 按 stock_code 拼路径取文件，不列目录。那条孤儿记录没有动，留给孟定。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 890 passed、2 failed，两条是既有失败）
2. `git diff --check`
3. 五个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 2 轮的 P2 是否真的收口**：把你第 2 轮的探针在本轮的树上重跑，那些“加粗动作词接连字符和说明文字”的句子应当与改动前相同，决策与三层语义一致。第 2 轮点名的 `**SELL**-退出` 这类之外，再找反例：有没有哪一句真实动作词，本轮相对改动前读数变了，却不在表里那四行“变了”的行里。
2. **`**BUY**-limit` 这一类的代价**：`(?:[A-Z0-9_]|-[A-Z0-9])` 把“星号后接连字符再接英文字母”整个去掉了。除了 `不建议**BUY**-limit`，还有哪些写法会因此从“读出动作”变成“读不出”？其中有没有该读出来的？主会话的说法是“靠规则分不开”，请你找有没有分得开的办法，或者确认没有。
3. **前瞻的推导**：`(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)` 自己推一遍，自己枚举（主会话的枚举用的是 11 个字符的字母表，换一套字母表、更长的后缀、三个以上的星号、词前后带别的东西，看“不新增”是否仍然成立）。新用例里那条逐字符对照，参照形状是不是改动前的那一个、判据有没有写错、是不是空转。
4. **变异**：至少——英文边界改回 HEAD；改回第 2 轮收得过紧的形状；去掉 `(?!-)`（会新增匹配）；去掉连字符分支；`{0,2}` 改 `{0,3}`；去掉左侧边界；空头节点不去重；空头节点把去重后的历史写回状态；多头节点同上两处；`history_without_current` 原样返回。逐个确认有变红的用例并报出是哪条。
5. **已知弱点**：`KNOWN_WEAK_TEXTS` 的三行是否真的是本卡之前的弱点而不是本卡造成的（对照改动前的树）；表里其余行有没有“两条路径打架”或“失败开放”却没标明的——尤其是持仓为 False 的那条路径，主会话只比对了 None 与 True；把某一行从集合里拿掉，有没有用例变红（主会话自述：拿掉“打架”的那一行会红，拿掉另外两行不会红，因为那两行只是标注）。
6. **表的可信度**：本轮新加的 10 行，期望值是否等于改动前的读数；77 行“不变”的期望，对照改动前的树抽查若干行。
7. **两个节点**：新增的多头、空头英文模板用例与“返回完整历史”用例是否真的在跑真实节点（把空头节点改回不去重、或改成写回去重后的历史，看哪条红）。
8. **范围与孟的知情**：卡的更正记录写明两次范围变动，本轮没有再变；`tradingagents/prompts/` 没有被碰；份数更正为 45。
9. **既有约束与既有失败**：否定句、条件句的既有用例不变；`tests/` 下 import 了 `signal_processing` 的测试文件改动前后失败集合相同（前两轮都是 8 条既有失败）。
10. 三个视角都要走一遍：实现者、用户操作（孟看到的决策会不会因为这次改动而变——45 条真实历史结论回放，以及有没有哪种常见写法被读丢）、风控与数据真实性（全程离线、无生产库写入、不碰评分与门禁的计算）。
11. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据；你前两轮报告里的结论可以引用，本轮的改动要自己重跑。

## 五、约束

与前两轮相同：只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。生产库 `tradingagents.db-wal` 的修改时间会随线上后端的请求变化（00:06 有持仓导入的请求），与你无关，不要碰任何数据库文件。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录或复审记录、并写明另立卡或提交时交孟的事项（风险辩论一侧的重复注入、领卡后的范围变动、决策关键词路径的三条已知弱点、`delta_log` 里的孤儿记录），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 凌晨，本机时间 00:30 前后，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-15 18:4x 在主会话里说“好了，那你开始做吧”，让主会话按队列连续开发；他 12-15 对高峰时段的特批只对 12-15 有效，本次派发没有用到它。这段是主会话的转述，是否算数由你自己判断。
