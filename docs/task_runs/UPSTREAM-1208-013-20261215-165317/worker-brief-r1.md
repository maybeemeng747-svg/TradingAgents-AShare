# 实现工派发说明 r1 —— UPSTREAM-1208-013（DeepSeek 配置：解禁 TradeFlow 深度分析对 DeepSeek 的默认拦截）

## 一、背景

孟 2026-12-15 定：TradeFlow 深度分析不再默认拦截 DeepSeek，两档预置都用 `deepseek-flash`。预置部分不用改代码；要改的是 `StrategyConfig` 与 `DeepTADispatcher` 的两个默认值、钉着旧默认值的测试，以及两份文档。`from_config` 的“失败关闭”逻辑和闸门的判断都不动，只改注释。

## 二、要做的事：七个文件，整体替换

目标内容已由主会话在仓库外副本上验证过（卡的门禁四个文件 135 条全过；新用例放到改动前的源文件上 20 条变红；12 个变异全部变红，记录在 `docs/task_runs/UPSTREAM-1208-013-20261215-165317/proto/verification.txt`）。`cp` 一次写到位，目标路径不带 `.txt`：

1. `tradingagents/tradeflow/strategy_config.py` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/strategy_config.py.txt`
2. `tradingagents/tradeflow/gated_deep_ta.py` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/gated_deep_ta.py.txt`
3. `tests/test_config_ds_schedule_r1.py` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/test_config_ds_schedule_r1.py.txt`
4. `tests/test_m006_gated_deep_ta.py` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/test_m006_gated_deep_ta.py.txt`
5. `tests/test_upstream_1208_013_deepseek_unblock.py`（新文件）← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/test_upstream_1208_013_deepseek_unblock.py.txt`
6. `docs/LLM_API_USAGE.md` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/LLM_API_USAGE.md.txt`
7. `docs/MODEL_API_CATALOG.md` ← `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/MODEL_API_CATALOG.md.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `strategy_config.py`：`deep_ta_blocked_models` 默认 `("deepseek",)` 改成 `()`；`deep_ta_deepseek_authorized` 默认 `False` 改成 `True`；上方注释写明这是孟 2026-12-15 的授权、要重新拦就把开关设为 False。
- `gated_deep_ta.py`：模块说明里两处“默认拦 DeepSeek”改成现状；`DeepTADispatcher` 的 `blocked_models` 默认改成 `()`、`deepseek_authorized` 默认改成 `True`；`from_config` 里一行注释的“(default)”改成“(switch False)”；闸门里授权判断上方加两行注释。代码逻辑没有改动。
- `tests/test_config_ds_schedule_r1.py`：P1 两个类的默认值断言翻过来（默认放行），新增经配置撤销授权后闸门拦、直接构造默认放行两条。
- `tests/test_m006_gated_deep_ta.py`：默认值断言翻过来；原来钉“默认拦 DeepSeek”的三条改成“默认放行”，并各补一条“撤销授权后拦”的用例，拦的路径不丢。
- `tests/test_upstream_1208_013_deepseek_unblock.py`（新，17 条）：默认放行（含 `to_dict`、默认模型路径）；撤销授权的两条路径都拦（经 `StrategyConfig`、直接构造，屏蔽表为空也拦）；显式屏蔽表里的其它模型照旧拦，授权开关只管 DeepSeek。
- 两份文档：`docs/LLM_API_USAGE.md` 在 DeepSeek 备选配置后加一段记下孟的两个决定；`docs/MODEL_API_CATALOG.md` 的 DeepSeek 行备注补一句。

## 三、自检

1. `shasum -a 256 tradingagents/tradeflow/strategy_config.py tradingagents/tradeflow/gated_deep_ta.py tests/test_config_ds_schedule_r1.py tests/test_m006_gated_deep_ta.py tests/test_upstream_1208_013_deepseek_unblock.py docs/LLM_API_USAGE.md docs/MODEL_API_CATALOG.md`，与 `docs/task_runs/UPSTREAM-1208-013-20261215-165317/round1/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_config_ds_schedule_r1.py tests/test_m006_gated_deep_ta.py tests/test_deepseek_v41_upgrade.py tests/test_upstream_1208_013_deepseek_unblock.py`，预期 135 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有 `tradingagents/tradeflow/strategy_config.py`、`tradingagents/tradeflow/gated_deep_ta.py`、`tests/test_config_ds_schedule_r1.py`、`tests/test_m006_gated_deep_ta.py`、`tests/test_upstream_1208_013_deepseek_unblock.py`（新文件）这五个路径。`docs/` 下会看到 `docs/TASKS.md`、`docs/LLM_API_USAGE.md`、`docs/MODEL_API_CATALOG.md` 三个修改，以及未跟踪的 `docs/task_runs/UPSTREAM-1208-013-20261215-165317/` 和两个 `docs/reviews/session-archive-20261207-*.md`（孟其它会话留下的，不碰）。

## 四、约束

- 只做上面七次复制；不手改任何文件，不运行任何脚本（`proto/patch_proto.py` 是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/llm_clients/`、前端。
- 跑测试只经 `scripts/isolated_pytest.sh`。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、七个文件的 sha256、用例数、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
