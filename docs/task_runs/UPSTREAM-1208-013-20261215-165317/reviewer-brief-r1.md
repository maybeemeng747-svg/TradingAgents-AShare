# 独立复审派发说明 r1 —— UPSTREAM-1208-013（DeepSeek 配置：解禁 TradeFlow 深度分析对 DeepSeek 的默认拦截）

## 一、复审对象

相对 HEAD（`76e9501`）的未提交 diff，共七个路径：

- `tradingagents/tradeflow/strategy_config.py`
- `tradingagents/tradeflow/gated_deep_ta.py`
- `tests/test_config_ds_schedule_r1.py`
- `tests/test_m006_gated_deep_ta.py`
- `tests/test_upstream_1208_013_deepseek_unblock.py`（新文件）
- `docs/LLM_API_USAGE.md`
- `docs/MODEL_API_CATALOG.md`

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-013:`。`docs/TASKS.md` 的修改只是状态行，不在本次 diff 的复审范围内；`docs/task_runs/UPSTREAM-1208-013-20261215-165317/` 是运行档案。

## 二、改了什么（供定位，不是证据）

孟 2026-12-15 定：TradeFlow 深度分析不再默认拦截 DeepSeek，两档预置都用 `deepseek-flash`。

- `strategy_config.py`：`deep_ta_blocked_models` 默认 `("deepseek",)` 改成 `()`；`deep_ta_deepseek_authorized` 默认 `False` 改成 `True`；注释改写。
- `gated_deep_ta.py`：`DeepTADispatcher.blocked_models` 默认改成 `()`、`deepseek_authorized` 默认改成 `True`；模块说明、两处注释改写。`from_config` 与闸门的代码逻辑一行没动。
- 两个旧测试文件：钉旧默认值的断言翻过来；原来靠“默认拦”覆盖拦截路径的用例改成显式撤销授权。
- 新测试文件 17 条：默认放行（含 `to_dict`、默认模型路径）；撤销授权的两条路径都拦；显式屏蔽表里的其它模型照旧拦。
- 两份文档：`LLM_API_USAGE.md` 加一段；`MODEL_API_CATALOG.md` 的 DeepSeek 行备注补一句。

预置（`tradingagents/llm_clients/model_catalog.py`、`frontend/src/pages/Settings.tsx`）没有改：两档本来就是 `deepseek-flash`。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_config_ds_schedule_r1.py tests/test_m006_gated_deep_ta.py tests/test_deepseek_v41_upgrade.py tests/test_upstream_1208_013_deepseek_unblock.py`（主会话在仓库外副本上跑出来是 135 条全过）
2. `scripts/isolated_pytest.sh tests/test_v003_tradeflow_acceptance_replay.py`（不在卡的门禁里；它也调用这道闸，主会话跑出来 84 条全过）
3. `git diff --check`
4. 五个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. 卡的“实现要点”五条逐条核对，“允许修改”与“禁止修改”逐项核对。
2. 默认值翻转后有没有漏掉的依赖方：全仓库找 `DeepTADispatcher`、`check_deep_ta_gate`、`record_deep_ta_dispatch`、`can_retry_deep_ta`、`deep_ta_blocked_models`、`deep_ta_deepseek_authorized`、`deepseek_authorized` 的所有引用，包括 Python 之外的文件、前端、配置。主会话的说法是“这道闸没有任何生产调用方，引用它的只有三个测试文件”，请自己核实。
3. 撤销授权是否真的还拦：自己写探针，至少覆盖——经 `StrategyConfig` 撤销；直接构造 `DeepTADispatcher` 且屏蔽表为空；默认模型路径（`model=""`、`default_model` 是 DeepSeek）；模型名大小写变体；撤销与显式屏蔽表同时存在。再把 `from_config` 的加回分支去掉、把闸门里的授权判断去掉，各自确认有变红的用例并报出是哪条。
4. 新用例有没有区分力：自己做变异，至少包括四个默认值各改回一次、去掉加回分支、去掉闸门授权判断、授权判断按原大小写匹配、`from_config` 不读授权开关、不把开关带到 dispatcher、不读屏蔽表、闸门里屏蔽表循环失效。逐个确认有变红的用例并报出是哪条。
5. “默认授权”带来的新边界：授权时显式写在屏蔽表里的 `deepseek` 会被 `from_config` 剔除（既有行为）。现在默认就是授权，这是否造成“想拦 DeepSeek 却拦不住”的坑？代码注释与两份文档写的“怎么重新拦”是否正确、可操作、三处一致？`from_config` 的 `getattr` 回退值（缺字段按未授权处理）与新默认值不一致，有没有实际影响？
6. 文档事实核对：两份文档新增的每一句都要对着代码核实，特别是“这道闸目前没有被任何生产路径调用”和“现在实际用不到 V4 Pro”（对照 `tradingagents/llm_clients/model_catalog.py` 的别名改写规则）。
7. 风控与数据真实性视角：这是把一道“付费模型保护”的默认值解开。确认：(a) 解开的只是 TradeFlow 这道闸，不涉及正在运行的智谱配置，不涉及模型切换；(b) 全程没有 live LLM 调用、没有生产库写入；(c) `git status --short` 里没有出现 `tradingagents/llm_clients/`、前端、`.env*`、任何 `.db` 文件。
8. 用户操作视角：孟想在 TradeFlow 里用 DeepSeek，现在还要做什么；不想用时怎么关；关的办法在代码注释和两份文档里是否说得清楚、彼此一致。
9. 主会话的说明不是证据；`docs/task_runs/UPSTREAM-1208-013-20261215-165317/` 下的记录（含 `proto/`）是主会话的自述，也不是证据。

## 五、约束

- 只读。实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；副本要带上 `frontend/` 源码但不要 `node_modules`，不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`）。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是孟其它会话留下的，不碰。
- 任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；叙述“某条建议未采纳”时把级别放在句子中间。
- 你的任务是找失败，不是找批准。

## 七、派发后的补记（17:4x，主会话）

派发之后 `docs/TASKS.md` 多了一处改动：孟 17:3x 指示“第五点需要单独立卡，优先级放最前面”，主会话新插了一张卡 `UPSTREAM-1215-002`（P0，ready，截断的交易方案一律降级为等待人工复核），并在 `UPSTREAM-1215-001` 的登记行补了一句指向它。这与本次复审的七个路径无关，`docs/TASKS.md` 仍然不在复审范围内；本机时间的高峰时段限制孟本人说今天特批解除，是否提前开始由你自己判断。
