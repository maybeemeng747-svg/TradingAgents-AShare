# UPSTREAM-1208-005-R2 实现工派发说明（第 1 轮）

发出：2026-12-20，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005-R2`（八句失败文案不被识别为失败，P2）。

## 你要做的

把仓库外副本里已经验证过的候选**原样**落到真实工作树，共三个文件；然后跑两批测试，把输出原文带回来。代码已经写好并在副本里跑过，你的工作是落盘、核对指纹、跑测试、如实回报。任何一步与预期不符（断言失败、指纹不符、测试变红、`git status` 多出别的东西、受保护文件前后不一致），就停下，把原文带回来；不要自行改设计，不要改既有测试，不要绕过。

背景一句话：`cn_astock` 以文字返回的八句失败文案（`News unavailable for …` 等）以前被路由当成命中、被证据快照记成有数据；这张卡把它们登记进路由的两张清单，并让证据快照认它们。

## 范围：只许动这三处

1. `tradingagents/dataflows/interface.py` —— 用补丁脚本落盘。脚本里每一处替换都断言恰好匹配一次，任何一处不匹配就整体不写文件。
2. `tradingagents/graph/data_collector.py` —— 同一个补丁脚本。
3. `tests/test_upstream_1208_005_r2_failure_texts.py` —— 新文件。

不许动：`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/task_runs/`（只读，不改不删）、其它任何源文件或测试文件、`tradingagents/dataflows/providers/` 下的任何文件、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库（`tradingagents.db*`、`tradeflow.db*`）、`.env*`、`logs/`、`eval_results/`。不重启后端或调度器。不调用任何模型。不访问网络。临时文件只放在 `mktemp -d` 的目录里。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。

0. `git status --short --branch`。预期：分支行（`## local/tradingagents-custom...myfork/local/tradingagents-custom`，没有 ahead / behind）、` M docs/TASKS.md`、`?? docs/task_runs/UPSTREAM-1208-005-R2-20261220-204023/`、两个未跟踪的 `docs/reviews/session-archive-20261207-*.md`，没有别的。不是这样就停下报告。

1. `T=$(mktemp -d)`，把档案里的两份文本拷成可用的文件：

   ```bash
   RUN=docs/task_runs/UPSTREAM-1208-005-R2-20261220-204023
   cp "$RUN/proto/patch.py.txt" "$T/patch.py"
   cp "$RUN/proto/test_upstream_1208_005_r2_failure_texts_r1.py.txt" "$T/test_new.py"
   shasum -a 256 "$T/patch.py" "$T/test_new.py"
   ```

   预期：

   ```
   adf4390adf823b7c2f6c5ccabff36a4fe2505cc35ffcd9647d4e987a369e93a2  patch.py
   f27abefdba55a88b6fa2412b0238605cd62c730d9485332cb33641062184ab64  test_new.py
   ```

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0）。

3. 落盘：

   ```bash
   .venv/bin/python "$T/patch.py" /Users/maybee/TradingAgents-AShare
   cp "$T/test_new.py" tests/test_upstream_1208_005_r2_failure_texts.py
   shasum -a 256 tradingagents/dataflows/interface.py tradingagents/graph/data_collector.py tests/test_upstream_1208_005_r2_failure_texts.py
   ```

   预期（与 `$RUN/round1/target-sha256.txt` 逐行一致）：

   ```
   967a64a731767cd988bdc62f6820654d8807ef8490961f22ef1242c13c754417  tradingagents/dataflows/interface.py
   4af97a5dfb1ad02eeaa3d9a467515eb525a24acd50f200863c8c9180ea7b341a  tradingagents/graph/data_collector.py
   f27abefdba55a88b6fa2412b0238605cd62c730d9485332cb33641062184ab64  tests/test_upstream_1208_005_r2_failure_texts.py
   ```

4. `git status --short`：相对第 0 步只应多出 ` M tradingagents/dataflows/interface.py`、` M tradingagents/graph/data_collector.py`、`?? tests/test_upstream_1208_005_r2_failure_texts.py`。

5. `git diff --check`：应为空（退出码 0）。

6. 跑两批测试（命令见下一节），每批都带回护栏两行与汇总行原文。

7. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `cmp "$T/protected-before.txt" "$T/protected-after.txt"`，应当没有输出、退出码 0。线上后端与调度器在跑，它们会写生产库的 WAL 与日志；不一致就停下带回两份原文，不要自行判断、不要重跑到一致为止。

## 测试命令

都在工作树根目录、经隔离脚本、带 socket 级离线护栏。护栏由 `-p nonet_plugin` 加载（`PYTHONPATH` 指向档案里的 `guard/`），它封掉 `socket.socket.connect`、`connect_ex`、`create_connection`、`getaddrinfo`，**不放行回环地址**，导入时自测；不依赖 `sitecustomize`。不访问网络，不得访问任何模型厂商。不要在 `tests/` 之外的目录里跑，不要跑全量 `tests/`，不要并发跑两批。

```bash
export PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard

# 第一批：新文件与验收的两个文件
scripts/isolated_pytest.sh tests/test_upstream_1208_005_r2_failure_texts.py tests/test_data_p0_fund_route.py tests/test_data_collection_completion.py -q --tb=short -p nonet_plugin

# 第二批：相关回归（47 个文件）
xargs scripts/isolated_pytest.sh -q --tb=line -p nonet_plugin < docs/task_runs/UPSTREAM-1208-005-R2-20261220-204023/related-files.txt
```

输出里要有 `TA_NONET_GUARD: effective` 与 `TA_NONET_GUARD: blocked attempts = N` 两行，把这两行原文带回。

预期（主会话 2026-12-20 20:57 在仓库外副本上实测；工作树上的数字应当相同，拦下的次数两次运行之间可能差几次）：

- 第一批 `109 passed`（新文件 49、两个验收文件 60），拦下 1 次。
- 第二批 `2 failed, 2474 passed`，两条失败是 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`——干净 HEAD 上同样失败，属既有，不要去修。第二批拦下 37 次。

## 带回什么

- 每一步的命令与退出码；
- 第 1、3 步的指纹原文；
- 两批测试的汇总行与护栏两行原文；有失败的话带失败用例全名与 `--tb=short` 原文；
- 测试前后 `protected` 是否逐字节相同；最后的 `git status --short` 原文；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑测试。
