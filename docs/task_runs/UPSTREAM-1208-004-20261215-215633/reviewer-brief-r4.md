# 独立复审派发说明 r4 —— UPSTREAM-1208-004 孟特批第 3 轮修复之后的复审（辩论历史去重与英文动作词边界）

## 一、复审对象

相对 HEAD（`cd92cc3`）的未提交 diff，仍是五个路径：

- `tradingagents/graph/signal_processing.py`
- `tradingagents/agents/utils/debate_utils.py`
- `tradingagents/agents/researchers/bull_researcher.py`
- `tradingagents/agents/researchers/bear_researcher.py`
- `tests/test_upstream_1208_004_debate_and_rating_parsing.py`（新文件，195 条）

相对你第 3 轮复审的内容：`debate_utils.py` 与两个研究员节点没有变（指纹相同）；`signal_processing.py` 只改了前瞻那一处与注释——由 `(?!\*{{0,2}}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)` 改成 `(?![A-Z0-9_])(?!\*{{0,2}}(?:[A-Z_]|(?=-[A-Z])(?!-[A-Z0-9]*[^\x00-\x7F])))(?!-)`，就是你第 3 轮在副本上试过的形状；测试文件重写。任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-004:`，复审记录里有第 3 轮的结论与孟的授权原话。前三轮报告：`docs/reviews/UPSTREAM-1208-004-20261215-r1-independent-review.md`、`…-r2-…`、`docs/reviews/UPSTREAM-1208-004-20261216-r3-independent-review.md`。本任务运行档案 `docs/task_runs/UPSTREAM-1208-004-*/`（主会话的自述，不是证据）。

这一轮的来历：第 3 轮 FAIL 之后两轮修复名额用完，卡标了 `NEEDS_HUMAN`；孟 2026-12-16 19:1x 说“004 的话，你再修一轮嘛”，特批一轮。被豁免的只是轮数上限，你第 3 轮的 FAIL 结论没有改判，两条发现都要修。本轮 PASS 就入库；再 FAIL 仍停下交孟。

## 二、第 3 轮的结论与本轮做了什么（供定位，不是证据）

1. **P2，以数字或英文字母开头的说明文字让加粗动作词读丢**：前瞻换成你验证过的形状。主会话用同一份探针跑改动前、第 3 轮候选、本轮三棵树（运行档案 `proto/rating-before-r4.txt`、`rating-r3.txt`、`rating-after-r4.txt`）：你点名的句子本轮与改动前逐项相同。
2. **P3，纯英文注释这一类取舍的后果没写进卡**：卡上写明了；并在表里用一行钉住——`最终建议：**SELL**-exit(减仓离场)`：改动前决策路径 SELL、持仓语义偏空/REDUCE/SELL，本轮决策路径 UNKNOWN、三层语义仍是偏空/REDUCE/SELL。这一行标在 `TRADEOFF_TEXTS` 里，有用例断言“两条路径不一致”这件事本身（`proto/tradeoff-probe-r4.txt`）。
3. 测试文件 195 条：表 100 行——8 行变了（3 行更长的英文单词，5 行纯英文、纯 ASCII 的注释，含上面那一行），92 行不变，其中 22 句是加粗动作词后面直接跟说明文字的（含你第 3 轮点名的）；表自检改成“每一行变了当且仅当落在去掉的那一类里”，判据 `REMOVED_AFTER_KEYWORD` 与逐字符对照共用；逐字符对照的字母表加了小写字母与 ASCII 标点（12 个字符），更长后缀 22 种；英文边界 23 条。
4. 主会话自己出过、被探针或用例抓到的两处错，请你重点复核：(a) rf-string 是原义字符串，第一版把 `[^\x00-\x7F]` 写成了源码里的双反斜杠，正则意义完全不同——请自己读文件里那一行，确认正则就是声称的那一个；(b) 测试判据第一版写成 `[A-Z0-9]*(?![^\x00-\x7F])`，回溯会绕过“后面不是汉字”，现在改成两个否定前瞻。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_004_debate_and_rating_parsing.py tests/test_decision_semantics.py tests/test_v006_decision_e2e_replay.py tests/test_report_ux002_semantics_audit.py tests/test_p0_p1_acceptance.py tests/test_p11_has_position.py tests/test_price_intent_contract.py tests/test_report_ux003_wait_reason_codes.py tests/test_c001_position_validation_gate.py tests/test_c005_delta_check.py tests/test_c003_short_strategy_filter.py tests/test_trading_graph_multi_horizon.py tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 941 passed、2 failed，两条是既有失败）
2. `git diff --check`
3. 五个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 3 轮的 P2 是否真的收口**：把你第 3 轮的探针（129 句评级、77 句边界那一组）在本轮的树上重跑，与改动前逐句比较；相对改动前变了的句子，是否全部落在“更长的英文单词、纯英文或纯 ASCII 的注释”这一类里，有没有哪一句真实动作词仍然被读丢。
2. **前瞻的推导与枚举**：`(?![A-Z0-9_])(?!\*{{0,2}}(?:[A-Z_]|(?=-[A-Z])(?!-[A-Z0-9]*[^\x00-\x7F])))(?!-)` 自己推一遍；用你自己的字母表枚举（小写字母、连字符后面接数字、ASCII 这一串后面接各种非 ASCII 字符、三个以上的星号、星号后面直接接下划线或数字），确认“不新增”成立、被去掉的恰好是“动作词 + 1 到 2 个星号 +（字母或下划线 | 连字符、字母和一串 ASCII 字母数字，且这一串后面是 ASCII 字符或行尾）”。
3. **取舍该不该接受**：现在仍然相对改动前读不出的，是不是只有“更长的英文单词”与“纯英文、纯 ASCII 的注释”；这两类靠规则分不开的说法成立吗（有没有不含词表的分法）；代价的例句与卡的写法是否准确。你认为不该接受，就算发现。
4. **变异**：至少——英文边界改回 HEAD；改回第 3 轮与第 2 轮的形状；去掉 `(?!-)`；数字算回词的一部分；连字符后接数字也算；去掉“后面不是汉字”的条件；`{0,2}` 改 `{0,3}`；去掉左侧边界；把 `\x00` 写成双反斜杠；空头与多头节点各不去重、各把去重后的历史写回状态；`history_without_current` 原样返回。逐个确认有变红的用例并报出是哪条。
5. **表与两条路径**：8 行“变了”的期望是否等于本轮的实际读数、且与改动前不同；92 行“不变”的期望对照改动前的树抽查；`TRADEOFF_TEXTS` 那一行是否真的两条路径不一致、改动前是否一致；表里有没有别的行两条路径打架却没标明（持仓 None、True、False 三种都比）。
6. **测试判据**：`REMOVED_AFTER_KEYWORD` 与 `_after_keyword` 是否准确表达“去掉的那一类”，会不会因为回溯或大小写出错；逐字符对照是不是空转（参照形状是不是改动前的、判据改了会不会红）。
7. **卡与孟的知情**：孟的授权原话是否记在卡上；范围与前几轮相比没有再变；P3 的后果是否写清楚；`tradingagents/prompts/` 没有被碰；真实结论的份数写的是 45。
8. **既有约束与既有失败**：否定句、条件句的既有用例不变；`tests/` 下 import 了 `signal_processing` 的测试文件改动前后失败集合相同（前三轮都是 8 条既有失败）。
9. 三个视角都要走一遍：实现者、用户操作（45 条可见的真实历史结论加那条隐藏记录回放；有没有哪种常见写法被读丢，读丢时界面会怎样显示）、风控与数据真实性（全程离线、无生产库写入、不碰评分与门禁的计算）。
10. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据；你前三轮报告里的结论可以引用，本轮的改动要自己重跑。

## 五、约束

与前三轮相同：只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。生产库文件（`tradeflow.db`、`tradingagents.db-wal`）的修改时间会随线上后端的请求变化（孟白天在网页上用 TradeFlow），与你无关，不要碰任何数据库文件。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录或复审记录、并写明另立卡或提交时交孟的事项（风险辩论一侧的重复注入、领卡后的范围变动、决策关键词路径的已知弱点、`delta_log` 里的孤儿记录、纯英文注释这一类的取舍），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 晚上，本机时间 19:45 前后，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断。
