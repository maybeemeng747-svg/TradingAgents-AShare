# UPSTREAM-1208-005-R1 实现工派发说明（r3：第 2 轮独立复审 FAIL 后的返工，最后一轮修复名额）

发出：2026-12-21 12:41，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005-R1`。

## 你要做的

工作树里现在是上一次落盘的版本（r2b）。它没有通过第 2 轮独立复审（FAIL，P2=2、P3=4），主会话在仓库外副本上做了返工候选（r3 加一次补充 r3b），现在要把它落到工作树：测试文件用两个补丁脚本先后改，conftest 的一个夹具用同一个补丁脚本改，provider 只改一段注释的最后一句。然后核对三个文件的指纹、跑三批测试、前后取受保护文件快照、如实回报。代码已经写好并在副本里跑过，你的工作是落盘、核对指纹、跑测试、如实回报。任何一步与预期不符，就停下，把原文带回来；不要自行改设计，不要改既有测试，不要绕过。

说明：03:15 机器重启过，`/tmp` 被清空，后端与调度器由 launchd 在 10:31 自动拉起（现在的 pid 是 1541 与 1532）。这不影响你要做的事；照常不碰 launchd、不重启任何服务。

## 范围：只许动这三处

1. `tests/test_upstream_1208_005_em_throttle.py` —— 只用两个补丁脚本先后改（`patch_r3.py`、`patch_r3b.py`）。
2. `tests/conftest.py` —— 只用补丁脚本 `patch_r3.py` 改（它只替换 `_em_throttle_does_not_wait` 夹具的 docstring 末尾一句与夹具体）。
3. `tradingagents/dataflows/providers/cn_astock_provider.py` —— 只用补丁脚本 `patch_r3c.py` 改一段注释的最后一句（第 2 轮复审指出那句话对排在链尾的方法不准确；语法树不变，主会话核对过）。

不许动：`docs/TASKS.md`、`docs/DEVLOG.md`、`docs/reviews/`（都只读，不改不删）、其它任何源文件或测试文件、git 暂存区与提交（不 `git add`、不 `git commit`、不 `git stash`、不 `git checkout`、不 `git reset`、不 `git clean`）、任何数据库（`tradingagents.db*`、`tradeflow.db*`）、`.env*`、`logs/`、`eval_results/`、`tradingagents/prompts/`。**唯一许写的目录是 `docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/`（存三批测试的完整输出）**，外加 `mktemp -d` 的临时目录。不重启后端或调度器。不调用任何模型。不访问网络。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。**每一条跑 pytest 的命令里都把 `PYTHONPATH=…` 写在命令前面，不要用 `export`**（Bash 工具的两次调用之间不保留环境变量）。现在是交易日白天，14:00 之前做完；如果开始时已经过了 13:50，就停下报告，什么都不要改。

0. `git status --short --branch`。预期恰好十一行（分支一行、` M` 五行、`??` 五行），没有别的：

   ```
    M docs/DEVLOG.md
    M docs/TASKS.md
    M tests/conftest.py
    M tests/test_upstream_1208_005_em_throttle.py
    M tradingagents/dataflows/providers/cn_astock_provider.py
   ?? docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md
   ?? docs/reviews/UPSTREAM-1208-005-R1-20261221-r2-independent-review.md
   ?? docs/reviews/session-archive-20261207-knowledge-tushare-hairui-status-check.md
   ?? docs/reviews/session-archive-20261207-score005a-auto009.md
   ?? docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/
   ```

   注意这里列了**两个**复审报告（r1、r2），所以 `??` 是五行、连分支一行共十一行。不是这样就停下报告。`git rev-parse HEAD` 应为 `4b51f235421fa7efbcecbf1cca2cc6e1d677a13e`。再核对三个文件还是上一次落盘后的版本：

   ```bash
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   ```

   预期（与 `$RUN/round2/target-sha256-r2b.txt` 逐行一致）：

   ```
   9abe570420778185a195b41983284e4c77c4fd260d87b4cd1be8c6394d9c991b  tradingagents/dataflows/providers/cn_astock_provider.py
   55171ca38d217290f25bd084fdbc242a445a3366ee2600fd8adfc94322a28c11  tests/test_upstream_1208_005_em_throttle.py
   0ae4788c7f1b55f64dd9fdde9496e654d5b4d4058b361dc1a2d372e1597672d0  tests/conftest.py
   ```

1. `T=$(mktemp -d)`，把档案里的三个补丁拷成可用的文件：

   ```bash
   RUN=docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507
   cp "$RUN/proto/patch_r3.py.txt" "$T/patch_r3.py"
   cp "$RUN/proto/patch_r3b.py.txt" "$T/patch_r3b.py"
   cp "$RUN/proto/patch_r3c.py.txt" "$T/patch_r3c.py"
   shasum -a 256 "$T/patch_r3.py" "$T/patch_r3b.py" "$T/patch_r3c.py"
   ```

   预期：

   ```
   a05cf8bd966c0ce08985a24013c64c7f8d3ed5890520bb16ac7c3d59f7a79394  …/patch_r3.py
   52768f3d04a4c0da9e3d34fe59366dafcdd1867767cc317d16508a176e38c35d  …/patch_r3b.py
   2f17be875ffda4d6c6a517679fc61f38648236625a55aac492af60b02df88db9  …/patch_r3c.py
   ```

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`（退出码 0，25 行）。

3. 落盘（从工作树根目录运行，参数用绝对路径；顺序不能换）：

   ```bash
   .venv/bin/python "$T/patch_r3.py" test /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py
   .venv/bin/python "$T/patch_r3b.py" /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py
   .venv/bin/python "$T/patch_r3.py" conftest /Users/maybee/TradingAgents-AShare/tests/conftest.py
   .venv/bin/python "$T/patch_r3c.py" /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py
   .venv/bin/python "$T/patch_r3.py" test /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py --check
   .venv/bin/python "$T/patch_r3b.py" /Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py --check
   .venv/bin/python "$T/patch_r3.py" conftest /Users/maybee/TradingAgents-AShare/tests/conftest.py --check
   .venv/bin/python "$T/patch_r3c.py" /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py --check
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/test_upstream_1208_005_em_throttle.py tests/conftest.py
   ```

   前四条各打印 `applied`，带 `--check` 的四条各打印 `already applied`（退出码都是 0）。三个文件的指纹预期（与 `$RUN/round3/target-sha256.txt` 逐行一致）：

   ```
   382ae868a4b6c6b05360aa50fe96e9b8590bdffee4abc8c5ed89ee0765317a84  tradingagents/dataflows/providers/cn_astock_provider.py
   ff23fefa9cbdd5145c33aeee6089a3c99c9936b855bc12f6fab37e95169e7f85  tests/test_upstream_1208_005_em_throttle.py
   a5df6cd8f06a507c21754319546a2eeeef7c2e7ecdb601dee7a1f59286c12ab4  tests/conftest.py
   ```

   再核对落下来的就是档案里那三份：`cmp "$RUN/proto/test_upstream_1208_005_em_throttle_r3b.py.txt" tests/test_upstream_1208_005_em_throttle.py`、`cmp "$RUN/proto/conftest_r3.py.txt" tests/conftest.py`、`cmp "$RUN/proto/cn_astock_provider_r3c.py.txt" tradingagents/dataflows/providers/cn_astock_provider.py`，都应当没有输出、退出码 0。补丁脚本的任何一条断言失败都会在改文件之前停下——那时三个文件应当都还是第 0 步的指纹，停下报告。

4. `git status --short`：应与第 0 步逐行相同。`git diff --check`：应为空（退出码 0）。

5. 跑三批测试（命令见下一节），每批完整输出存进 `$RUN/round3/`，每批带回护栏两行与汇总行原文。三批不要并发。

6. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，再 `cmp "$T/protected-before.txt" "$T/protected-after.txt"`，应当没有输出、退出码 0。不一致就停下带回两份原文，不要自行判断、不要重跑到一致为止。结束后删除 `$T`。

## 测试命令

都在工作树根目录、经隔离脚本、带 socket 级离线护栏。护栏由 `-p nonet_plugin` 加载，它封掉 `socket.socket.connect`、`connect_ex`、`create_connection`、`getaddrinfo`，**不放行回环地址**，导入时自测；不依赖 `sitecustomize`。不访问网络，不得访问任何模型厂商。不要跑全量 `tests/`。

```bash
# 第一批：测试文件本身（237 条）
PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_upstream_1208_005_em_throttle.py -q --no-header --tb=short -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-newfile.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-newfile.txt

# 第二批：卡的门禁（16 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/gate-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-gate.txt 2>&1; echo "exit=$?"; tail -3 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-gate.txt

# 第三批：相关回归（81 个文件）
tr '\n' '\0' < docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/related-files.txt | PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard xargs -0 scripts/isolated_pytest.sh -q --no-header --tb=line -p nonet_plugin -rf > docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-related.txt 2>&1; echo "exit=$?"; tail -8 docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/round3/worker-related.txt
```

三条命令各自带 `PYTHONPATH=`，照抄即可（`xargs` 会把它传给子进程）。每份输出里要有 `TA_NONET_GUARD: effective` 与 `TA_NONET_GUARD: blocked attempts = N` 两行，把这两行原文带回。

预期（主会话 2026-12-21 12:3x 在仓库外副本上对同一份文件实测）：

- 第一批 `237 passed in 2s` 左右，拦下 0 次，退出码 0。
- 第二批 `1117 passed, 2 skipped in 43s` 左右，拦下 28 次，退出码 0。
- 第三批 `3 failed, 4016 passed, 2 skipped` 左右，拦下 64 次，退出码 1；三条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`——干净 HEAD 上同样失败，属既有，不要去修。

## 带回什么

- 每一步的命令与退出码；
- 第 0、1、3 步的指纹原文，第 3 步三个 `cmp` 的结果，第 4 步的 `git status --short` 原文；
- 三批测试的汇总行与护栏两行原文，退出码；有预期之外的失败的话带失败用例全名与 `--tb` 原文；
- 测试前后 `protected` 是否逐字节相同（`tradingagents.db-shm` 一行的修改时间若不同，把两行原文带回来，不要自行判断）；
- 你注意到的任何异常、风险或与说明不符之处（没有就写没有）。

不要自行下“通过”的结论，不要省略不利的输出。主会话会自己读 diff、重跑测试；主会话在你返回前不会动工作树里的任何文件，也不跑测试。
