# UPSTREAM-1208-005 实现工派发说明（第 1 轮）

发出：2026-12-20，主会话（GLM-5.4）。收件：flash-worker。任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005`（东财请求统一节流，P3）。

## 你要做的

把仓库外副本里已经验证过的候选**原样**落到真实工作树，共三个文件；然后跑三批测试，把输出原文带回来。代码已经写好并在副本里跑过，你的工作是落盘、核对指纹、跑测试、如实回报。任何一步与预期不符（断言失败、指纹不符、测试变红、`git status` 多出别的东西），就停下，把原文带回来；不要自行改设计，不要改既有测试，不要绕过。

## 范围：只许动这三处

1. `tradingagents/dataflows/providers/cn_astock_provider.py` —— 用补丁脚本落盘。脚本里每一处替换都断言恰好匹配一次，任何一处不匹配就整体不写文件。
2. `tests/conftest.py` —— 只在文件末尾追加一段夹具，不改既有内容。
3. `tests/test_upstream_1208_005_em_throttle.py` —— 新文件。

不许动：`docs/TASKS.md`、`docs/DEVLOG.md`、其它任何源文件或测试文件、git 暂存区与提交、任何数据库、`.env*`、`logs/`、`eval_results/`。不重启后端或调度器。不调用任何模型。不访问网络。

## 步骤

都在 `/Users/maybee/TradingAgents-AShare` 下执行。

0. `git status --short --branch`。预期：分支行（`ahead 20`）、` M docs/TASKS.md`、`?? docs/task_runs/UPSTREAM-1208-005-20261220-102421/` 与两个未跟踪的 `docs/reviews/session-archive-20261207-*.md`，没有别的。不是这样就停下报告。
1. `T=$(mktemp -d)`，把档案里的三份文本拷成可用的文件：

   ```bash
   RUN=docs/task_runs/UPSTREAM-1208-005-20261220-102421
   cp "$RUN/proto/patch_proto_r1.py.txt" "$T/patch.py"
   cp "$RUN/proto/conftest_fixture_r1.py.txt" "$T/conftest_fixture.py"
   cp "$RUN/proto/test_upstream_1208_005_em_throttle_r1.py.txt" "$T/test_new.py"
   shasum -a 256 "$T/patch.py" "$T/conftest_fixture.py" "$T/test_new.py"
   ```

   预期：

   ```
   ec2dfdb8d435b3bfd0221d950e94ed1480ddb4b3d948ae67599ab01a01490648  patch.py
   d86066d095d47929ae60810a56d5070a5421f964230b0d7de3bf545089a06a90  conftest_fixture.py
   07e0619bf1d7665c0335d47341dbd9f00829d711e3d4ce98be53bd6c338d9e53  test_new.py
   ```

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`。
3. 落盘：

   ```bash
   .venv/bin/python "$T/patch.py" /Users/maybee/TradingAgents-AShare
   cat "$T/conftest_fixture.py" >> tests/conftest.py
   cp "$T/test_new.py" tests/test_upstream_1208_005_em_throttle.py
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/conftest.py tests/test_upstream_1208_005_em_throttle.py
   ```

   预期（与 `$RUN/round1/target-sha256.txt` 逐行一致）：

   ```
   87c91513b066c98145b0be08dab0fd09a2807348f982ac446638df02e24eaed0  tradingagents/dataflows/providers/cn_astock_provider.py
   a6ed809aaba1ccd8c9e076228a407887977c1b7950a465939103469ba64991e9  tests/conftest.py
   07e0619bf1d7665c0335d47341dbd9f00829d711e3d4ce98be53bd6c338d9e53  tests/test_upstream_1208_005_em_throttle.py
   ```

4. `git status --short`：相对第 0 步只应多出 ` M tradingagents/dataflows/providers/cn_astock_provider.py`、` M tests/conftest.py`、`?? tests/test_upstream_1208_005_em_throttle.py`。
5. `git diff --check`：应为空。
6. 跑三批测试（命令见下一节），每批都带回护栏两行与汇总行原文。
7. 测试后快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-after.txt"`，与第 2 步的文件 `cmp`，应相同。把两份快照的原文都带回来。
8. `git diff --stat` 与 `git diff`（provider 与 conftest 两处）原文带回来。
9. `rm -rf "$T"`。

## 测试命令

一律经 `scripts/isolated_pytest.sh`；一律带 `-p nonet_plugin` 与 `PYTHONPATH`。文件清单用 `xargs` 从档案里读，不要手工拼（zsh 不按空格拆变量）。

```bash
G=docs/task_runs/DATA-015-R1-20261217-044318/guard
RUN=docs/task_runs/UPSTREAM-1208-005-20261220-102421

# (1) 新测试文件。预期 28 passed，blocked attempts = 0
PYTHONPATH="$G" bash scripts/isolated_pytest.sh tests/test_upstream_1208_005_em_throttle.py -q --no-header -p no:cacheprovider -p nonet_plugin

# (2) 卡的门禁（新文件 + 13 个引用 cn_astock_provider 的既有测试文件 + 冒烟清单文件，共 15 个）。
#     预期 828 passed, 2 skipped，blocked attempts = 28
xargs env PYTHONPATH="$G" bash scripts/isolated_pytest.sh -q --no-header -p no:cacheprovider -p nonet_plugin -rf < "$RUN/gate-files.txt"

# (3) 相关回归（58 个文件）。预期 2 failed, 3064 passed, 2 skipped，blocked attempts = 63；
#     失败的应是两条既有的 tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run 与
#     tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run（HEAD 上就红）
xargs env PYTHONPATH="$G" bash scripts/isolated_pytest.sh -q --no-header -p no:cacheprovider -p nonet_plugin -rf < "$RUN/related-files.txt"
```

每个数字都是主会话 2026-12-20 上午在仓库外副本与真实工作树上量出来的。差一个都要原样报告，不要解释过去。

## 硬规则

- **不访问网络。** 护栏不放行回环地址（本机 `127.0.0.1:7897` 是代理，放行回环等于放行出网）。每次 pytest 都带护栏；输出里没有 `TA_NONET_GUARD: effective` 就不算跑过。不得访问任何模型厂商。
- 不跑全量 `tests/`（主会话已在仓库外副本跑过）。不跑任何会发真实请求的脚本。不做 live LLM 调用。
- 临时文件只放在 `mktemp -d` 目录里，结束时删掉。
- 不 `git add` / `commit` / `stash` / `checkout` / `reset` / `clean`。
- 不改既有测试文件（“既有 provider 测试不变”是卡的验收条件）。
- 读一遍你落盘后的 diff：看到任何你觉得不对的地方（逻辑、边界、注释与代码不符）都列出来报告，但不要自己改——那是独立复审的事。

## 回报格式

1. 第 0 步与第 4 步的 `git status --short` 原文。
2. 三份源文件与三个落盘文件的 sha256 原文。
3. 每条测试命令、退出码、`TA_NONET_GUARD: …` 两行与汇总行原文（`passed` / `failed` 那一行），失败清单原文。
4. `protected` 前后两份原文与 `cmp` 结果。
5. `git diff --stat` 原文。
6. 你读 diff 时的疑点清单（没有就写没有）。
