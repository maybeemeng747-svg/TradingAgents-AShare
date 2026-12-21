# UPSTREAM-1208-005-R1 实现工派发说明（第 2 轮：第 1 轮复审 FAIL 后的返工）

发出：2026-12-21，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005-R1`。

## 你要做的

工作树里现在是第 1 轮候选。第 1 轮独立复审判了 FAIL（一条 P2、六条 P3），主会话在仓库外副本上做了第 2 轮候选，现在要把它落到工作树：provider 用补丁脚本改一段注释，测试文件整份换成第 2 轮版本，conftest 不动。然后核对三个文件的指纹、跑三批测试、前后取受保护文件快照、如实回报。代码已经写好并在副本里跑过，你的工作是落盘、核对指纹、跑测试、如实回报。任何一步与预期不符，就停下，把原文带回来；不要自行改设计，不要改既有测试，不要绕过。

## 范围：只许动这两处

1. `tradingagents/dataflows/providers/cn_astock_provider.py` —— 只用补丁脚本改（它只替换东财节流块里“Any other status from 400 up…”那一段注释的后两行，代码不动）。
2. `tests/test_upstream_1208_005_em_throttle.py` —— 整份替换成第 2 轮版本。

`tests/conftest.py` 这次不动（它已是第 1 轮候选，指纹不变）。

不许动：`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/reviews/`（都只读，不改不删）、其它任何源文件或测试文件、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库（`tradingagents.db*`、`tradeflow.db*`）、`.env*`、`logs/`、`eval_results/`、`tradingagents/prompts/`。**唯一许写的目录是 `docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/`（存三批测试的完整输出）**，外加 `mktemp -d` 的临时目录。不重启后端或调度器。不调用任何模型。不访问网络。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。**每一条跑 pytest 的命令里都把 `PYTHONPATH=…` 写在命令前面，不要用 `export`**（Bash 工具的两次调用之间不保留环境变量）。

0. `git status --short --branch`。预期恰好十行（分支一行、` M` 五行、`??` 四行），没有别的：

   ```
    M docs/DEVLOG.md
    M docs/TASKS.md
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
   ?? docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md
   ?? docs/reviews/session-archive-20261207-knowledge-tushare-hairui-status-check.md
   ?? docs/reviews/session-archive-20261207-score005a-auto009.md
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/
   ```

   不是这样就停下报告。`git rev-parse HEAD` 应为 `4b51f235421fa7efbcecbf1cca2cc6e1d677a13e`。再核对三个文件还是第 1 轮候选（第 1c 轮之后）的版本：

   ```bash
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   ```

   预期（与 `$RUN/round1/target-sha256-r1c.txt` 逐行一致）：

   ```
   54f227135d4366f904459e8658716eebb1d733328d9f7966674017dadf2aae37  tradingagents/dataflows/providers/cn_astock_provider.py
   0543774a8711f9f1eabc99816849e32e0b643358b5d33c0216cd63fdd2b44f20  tests/test_upstream_1208_005_em_throttle.py
   0ae4788c7f1b55f64dd9fdde9496e654d5b4d4058b361dc1a2d372e1597672d0  tests/conftest.py
   ```

1. `T=$(mktemp -d)`，把档案里的两份文本拷成可用的文件：

   ```bash
   RUN=docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507
   cp "$RUN/proto/patch_r2.py.txt" "$T/patch_r2.py"
   cp "$RUN/proto/test_upstream_1208_005_em_throttle_r2.py.txt" "$T/test_r2.py"
   shasum -a 256 "$T/patch_r2.py" "$T/test_r2.py"
   ```

   预期：

   ```
   5813a966c4905b20ff5cfde9c7743b5d66e818be2d2e77e271c31146d92b74ee  …/patch_r2.py
   58f280866495f47c201bb69f3046ac32d143ee153d6989e8a061e5f91574ec9c  …/test_r2.py
   ```

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0，25 行）。

3. 落盘（从工作树根目录运行，参数用绝对路径）：

   ```bash
   .venv/bin/python "$T/patch_r2.py" /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py
   .venv/bin/python "$T/patch_r2.py" /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py --check
   cp "$T/test_r2.py" tests/test_upstream_1208_005_em_throttle.py
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   ```

   补丁脚本第一次打印 `applied`，带 `--check` 再跑打印 `already applied`（退出码 0）。三个文件的指纹预期（与 `$RUN/round2/target-sha256.txt` 逐行一致）：

   ```
   9abe570420778185a195b41983284e4c77c4fd260d87b4cd1be8c6394d9c991b  tradingagents/dataflows/providers/cn_astock_provider.py
   58f280866495f47c201bb69f3046ac32d143ee153d6989e8a061e5f91574ec9c  tests/test_upstream_1208_005_em_throttle.py
   0ae4788c7f1b55f64dd9fdde9496e654d5b4d4058b361dc1a2d372e1597672d0  tests/conftest.py
   ```

4. `git status --short`：应与第 0 步逐行相同（三个文件本来就在改动列表里，没有新增路径）。`git diff --check`：应为空（退出码 0）。

5. 跑三批测试（命令见下一节），每批完整输出存进 `$RUN/round2/`，每批带回护栏两行与汇总行原文。三批不要并发。

6. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `cmp "$T/protected-before.txt" "$T/protected-after.txt"`，应当没有输出、退出码 0。不一致就停下带回两份原文，不要自行判断、不要重跑到一致为止。结束后删除 `$T`。

## 测试命令

都在工作树根目录、经隔离脚本、带 socket 级离线护栏。护栏由 `-p nonet_plugin` 加载，它封掉 `socket.socket.connect`、`connect_ex`、`create_connection`、`getaddrinfo`，**不放行回环地址**，导入时自测；不依赖 `sitecustomize`。不访问网络，不得访问任何模型厂商。不要跑全量 `tests/`。

```bash
# 第一批：测试文件本身（219 条）
PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_upstream_1208_005_em_throttle.py -q --no-header --tb=short -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-newfile.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-newfile.txt

# 第二批：卡的门禁（16 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/gate-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-gate.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-gate.txt

# 第三批：相关回归（81 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/related-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin -rf > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-related.txt 2>&1; echo "exit=$?"; tail -8 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round2/worker-related.txt
```

三条命令各自带 `PYTHONPATH=`，照抄即可（`xargs` 会把它传给子进程）。每份输出里要有 `TA_NONET_GUARD: effective` 与 `TA_NONET_GUARD: blocked attempts = N` 两行，把这两行原文带回。

预期（主会话 2026-12-21 01:50 前后在仓库外副本上实测；工作树上的数字应当相同，拦下的次数两次运行之间可能差几次）：

- 第一批 `219 passed in 2s` 左右，拦下 0 次，退出码 0。
- 第二批 `1099 passed, 2 skipped in 43s` 左右，拦下 28 次，退出码 0。
- 第三批 `3 failed, 4016 passed, 2 skipped` 左右，拦下 64 次，退出码 1；三条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`——干净 HEAD 上同样失败，属既有，不要去修。

## 带回什么

- 每一步的命令与退出码；
- 第 0、1、3 步的指纹原文，第 4 步的 `git status --short` 原文；
- 三批测试的汇总行与护栏两行原文，退出码；有预期之外的失败的话带失败用例全名与 `--tb` 原文；
- 测试前后 `protected` 是否逐字节相同；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑测试；主会话在你返回前不会动工作树里的任何文件。
