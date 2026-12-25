# UPSTREAM-1208-005-R1 实现工派发说明（r4：孟特批的一轮修复）

发出：2026-12-25 13:23，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005-R1`。

## 你要做的

工作树里现在是第 3 轮复审看过的版本（r3）：测试文件 `ff23fefa…`、conftest `a5df6cd8…`、provider `382ae868…`。它没有通过第 3 轮独立复审（FAIL，P2=2、P3=4，六条都在测试文件与测试夹具里）；两轮修复名额用完之后标了 NEEDS_HUMAN，孟 2026-12-25 10:51 回“批”，特批再加一轮修复。主会话在仓库外副本上做好了这一轮的改动（r4），现在要把它落到工作树：测试文件只用补丁脚本 `patch_r4.py` 改，provider 与 conftest 一个字节都不动。然后核对指纹、跑三批测试、前后取受保护文件快照、如实回报。代码已经写好并在副本里跑过，你的工作是落盘、核对指纹、跑测试、如实回报。任何一步与预期不符，就停下，把原文带回来；不要自行改设计，不要改既有测试，不要绕过。

## 范围：只许动这一处

1. `tests/test_upstream_1208_005_em_throttle.py` —— 只用补丁脚本 `patch_r4.py` 改（它做十一处整段替换，每处都断言恰好匹配一次；任何一处对不上就在写文件之前停下）。

不许动：`tradingagents/dataflows/providers/cn_astock_provider.py`、`tests/conftest.py`（这两个文件的指纹必须保持不变）、`frontend/`、`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/reviews/`、其它任何源文件或测试文件、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库（`tradingagents.db*`、`tradeflow.db*`）、`.env*`、`logs/`、`eval_results/`、`tradingagents/prompts/`。**唯一许写的目录是 `docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/` 里名字以 `worker-` 开头的文件（存三批测试的完整输出）与 `round4/worker-return-*.txt`（你的返回原文，可选）**，外加 `mktemp -d` 的临时目录。不跑全量 `tests/`。不重启后端或调度器。不调用任何模型。不访问网络。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。**每一条跑 pytest 的命令里都把 `PYTHONPATH=…` 写在命令前面，不要用 `export`**（Bash 工具的两次调用之间不保留环境变量）。

```bash
RUN=docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507
```

0. `git status --short --branch`。预期恰好 15 行（分支一行、` M` 5 行、`??` 9 行），没有别的：

   ```
   ## local/tradingagents-custom...myfork/local/tradingagents-custom [ahead 5]
    M docs/TASKS.md
    M docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/task.md
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
   ?? docs/reviews/session-archive-20261207-knowledge-tushare-hairui-status-check.md
   ?? docs/reviews/session-archive-20261207-score005a-auto009.md
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutate_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutation-t08-detail.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/mutations-r4.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/patch_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/proto/test_upstream_1208_005_em_throttle_r4.py.txt
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/worker-brief-r4.md
   ```

   （除本卡的三个代码文件、`docs/TASKS.md` 与本档案下的文件之外，两个 `session-archive-20261207-*.md` 是别的会话留下的，与本卡无关，不要碰。`TRACK-011` 已在 `a33fb8c` 入库，`frontend/` 下没有未提交的改动。）不是这样就停下报告。`git rev-parse HEAD` 应为 `0b1d94f6e2267ffad4a8c48df15f973ebed0192f`。再核对三个文件还是上一次落盘后的版本：

   ```bash
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   ```

   预期（与 `$RUN/round2/target-sha256-r2b.txt` 逐行不同，与下面三行一致）：

   ```
   382ae868a4b6c6b05360aa50fe96e9b8590bdffee4abc8c5ed89ee0765317a84  tradingagents/dataflows/providers/cn_astock_provider.py
   ff23fefa9cbdd5145c33aeee6089a3c99c9936b855bc12f6fab37e95169e7f85  tests/test_upstream_1208_005_em_throttle.py
   a5df6cd8f06a507c21754319546a2eeeef7c2e7ecdb601dee7a1f59286c12ab4  tests/conftest.py
   ```

   （第二行的指纹以 `$RUN/round3/target-sha256.txt` 为准，是 `ff23fefa…` 开头。）

1. `T=$(mktemp -d)`，把档案里的补丁脚本拷成可用的文件：

   ```bash
   cp $RUN/proto/patch_r4.py.txt "$T/patch_r4.py"
   shasum -a 256 "$T/patch_r4.py"
   ```

   预期：`7e6fc85953ae7de780424a295843f067cb0ace9513556643a3df5ff656a3fc0d  …/patch_r4.py`。

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0，25 行）。

3. 落盘（从工作树根目录运行，参数用绝对路径；顺序不能换）：

   ```bash
   .venv/bin/python "$T/patch_r4.py" /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py
   .venv/bin/python "$T/patch_r4.py" /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py --check
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   cmp $RUN/proto/test_upstream_1208_005_em_throttle_r4.py.txt tests/test_upstream_1208_005_em_throttle.py
   ```

   第一条打印 `applied` 与 `sha256 134e5e773d97ad75bd5e7f1b955874efefa2245b753a0981f9ae065fbddb7c23`，退出码 0；带 `--check` 的那条打印 `already applied`，退出码 0。三个文件的指纹预期（与 `$RUN/round4/target-sha256.txt` 逐行一致）：

   ```
   382ae868a4b6c6b05360aa50fe96e9b8590bdffee4abc8c5ed89ee0765317a84  tradingagents/dataflows/providers/cn_astock_provider.py
   134e5e773d97ad75bd5e7f1b955874efefa2245b753a0981f9ae065fbddb7c23  tests/test_upstream_1208_005_em_throttle.py
   a5df6cd8f06a507c21754319546a2eeeef7c2e7ecdb601dee7a1f59286c12ab4  tests/conftest.py
   ```

   `cmp` 应当没有输出、退出码 0。补丁脚本的任何一条断言失败都会在改文件之前停下——那时测试文件应当还是第 0 步的指纹，停下报告。

4. `git status --short`：应与第 0 步逐行相同（本卡的测试文件本来就在已改之列，不会多出行）。`git diff --check`：应为空（退出码 0）。

5. 跑三批测试（命令见下一节），每批完整输出存进 `$RUN/round4/`，每批带回护栏两行与汇总行原文。三批不要并发。

6. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `diff "$T/protected-before.txt" "$T/protected-after.txt"`。只有 `tradingagents.db`、`tradingagents.db-wal`、`tradingagents.db-shm` 三行的大小或修改时间不同，把不同的那几行原文带回即可（线上服务在写）；其它文件不一致就停下带回两份原文，不要自行判断、不要重跑到一致为止。结束后删除 `$T`。

## 测试命令

都在工作树根目录、经隔离脚本、带 socket 级离线护栏。护栏由 `-p nonet_plugin` 加载，它封掉 `socket.socket.connect`、`connect_ex`、`create_connection`、`getaddrinfo`，**不放行回环地址**，导入时自测；不依赖 `sitecustomize`。不访问网络，不得访问任何模型厂商。不要跑全量 `tests/`。

```bash
# 第一批：测试文件本身（258 条）
PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_upstream_1208_005_em_throttle.py -q --no-header --tb=short -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-newfile.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-newfile.txt

# 第二批：卡的门禁（16 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/gate-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-gate.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-gate.txt

# 第三批：相关回归（81 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/related-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin -rf > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-related.txt 2>&1; echo "exit=$?"; tail -8 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round4/worker-related.txt
```

每份输出里要有 `TA_NONET_GUARD: effective` 与 `TA_NONET_GUARD: blocked attempts = N` 两行，把这两行原文带回。

预期（主会话 2026-12-25 11:53（新文件）与 13:20 至 13:22（门禁与相关回归） 在仓库外副本上对同一份文件实测）：

- 第一批 `258 passed` 左右（两秒多），拦下 0 次，退出码 0。
- 第二批 `1138 passed, 2 skipped in 43.96s`，拦下 28 次，退出码 0。
- 第三批 `3 failed, 4016 passed, 2 skipped, 26 warnings in 120.44s`，拦下 64 次，退出码 1；三条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`——干净 HEAD 上同样失败，属既有，不要去修。

## 带回什么

- 每一步的命令与退出码；
- 第 0、1、3 步的指纹原文，第 3 步 `cmp` 的结果，第 4 步的 `git status --short` 原文；
- 三批测试的汇总行与护栏两行原文，退出码；有预期之外的失败的话带失败用例全名与 `--tb` 原文；
- 测试前后 `protected` 是否逐字节相同（只差生产库三行的修改时间或大小的话，把不同的行原文带回，不要自行判断）；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑测试；主会话在你返回前不会动工作树里的任何文件，也不跑测试。
