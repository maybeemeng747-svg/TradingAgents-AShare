# UPSTREAM-1208-005 实现工派发说明（第 2 轮：第 1 轮独立复审 FAIL 后的返工）

发出：2026-12-20 12:20，主会话（GLM-5.4）。收件：flash-worker。硬规则与回报格式同 `worker-brief-r1.md`（不联网、每次 pytest 带护栏、不跑全量、不 git add/commit/stash、不改既有测试、不动 docs/ 与数据库等、不重启服务、不调用模型、临时文件只放 `mktemp -d`）。任何一步与预期不符就停下，把原文带回来。

## 这一轮改了什么（代码已在仓库外副本验证过，原样落盘即可）

第 1 轮独立复审判 FAIL（三条 P2），返工三处：

1. `tradingagents/dataflows/providers/cn_astock_provider.py`：`_em_wait` 改成循环——每次睡醒后重新读时钟与队列，睡早了或时钟跳变都不会挤在一起；`_em_get` 在 429/403 退避用尽后**抛** `requests.HTTPError`（原来是把被拒的响应原样交回去，调用方不看状态码，拒绝体是 JSON 时会被写成“正常无数据”）。用补丁脚本落盘（整块替换，两个小节标题必须各恰好出现一次）。
2. `tests/conftest.py`：夹具从“睡眠换成不睡”改成“虚拟时钟”——睡眠只推进假时钟。循环复查的写法配“不睡”会空转到真实时钟走过 1.3 秒为止。
3. `tests/test_upstream_1208_005_em_throttle.py`：整文件换成第 2 轮版本（84 条）：线程醒来仍按间隔放行、睡眠时锁是空的、睡早了补等；拒绝持续时抛错、13 个 provider 方法各自落回失败文案而不是“无数据”文案；AST 读法认所有能发请求的写法（含 `getattr`、`urllib`、`requests.request`、`requests.Session().get`、改名导入、`httpx`、AKShare 的 `_em` 接口），并有自测。

## 步骤（都在 /Users/maybee/TradingAgents-AShare 下）

0. `git status --short`：预期 9 行——` M docs/DEVLOG.md`、` M docs/TASKS.md`、` M tests/conftest.py`、` M tradingagents/dataflows/providers/cn_astock_provider.py`、`?? docs/reviews/UPSTREAM-1208-005-20261220-r1-independent-review.md`、两个别人的 `?? docs/reviews/session-archive-20261207-*.md`、`?? docs/task_runs/UPSTREAM-1208-005-20261220-102421/`、`?? tests/test_upstream_1208_005_em_throttle.py`。不是这样就停下报告。
1. `T=$(mktemp -d)`；`RUN=docs/task_runs/UPSTREAM-1208-005-20261220-102421`；拷四份文件并核对 sha256（与 `$RUN/round2/patch-sha256.txt` 一致）：

   ```bash
   cp "$RUN/proto/patch_r2.py.txt" "$T/patch_r2.py"
   cp "$RUN/proto/patch_r2_conftest.py.txt" "$T/patch_r2_conftest.py"
   cp "$RUN/proto/conftest_fixture_r2.py.txt" "$T/conftest_fixture_r2.py.txt"
   cp "$RUN/proto/test_upstream_1208_005_em_throttle_r2.py.txt" "$T/test_r2.py"
   shasum -a 256 "$T"/*.py
   ```

   ```
   e5d80536faf28743015082dc77aa04dbd31cdf7387a0db5890b27e9319e9d454  patch_r2.py
   b60e140a63513457f33ae93c4f6ef506753aa0b44b8d354fb71ea10ea88a554d  patch_r2_conftest.py
   0399cbcf4dd3a1a7d66f54a169897c9d2f704e6cbbae31c8c18add230fca5f5c  conftest_fixture_r2.py.txt
   94d0af70561ead5089121271036cbddda05accaa91c72d47ac88416bdc681cba  test_r2.py
   ```

2. 测试前快照：`.venv/bin/python scripts/subagent_guard.py protected > "$T/protected-before.txt"`。
3. 落盘：

   ```bash
   .venv/bin/python "$T/patch_r2.py" /Users/maybee/TradingAgents-AShare
   .venv/bin/python "$T/patch_r2_conftest.py" /Users/maybee/TradingAgents-AShare "$T/conftest_fixture_r2.py.txt"
   cp "$T/test_r2.py" tests/test_upstream_1208_005_em_throttle.py
   shasum -a 256 tradingagents/dataflows/providers/cn_astock_provider.py tests/conftest.py tests/test_upstream_1208_005_em_throttle.py
   ```

   预期（与 `$RUN/round2/target-sha256.txt` 逐行一致）：

   ```
   90be5e2f986e4e1ce84c6274fcb3875eb5b0eb43f78b5cd2314ea4b87229ffd7  tradingagents/dataflows/providers/cn_astock_provider.py
   d7835dfc800bc93ba3814bb0da6a2af638f9ff619f40f2833b7f1517e1149289  tests/conftest.py
   94d0af70561ead5089121271036cbddda05accaa91c72d47ac88416bdc681cba  tests/test_upstream_1208_005_em_throttle.py
   ```

4. `git status --short`：相对第 0 步没有新增路径。`git diff --check`：应为空。
5. 三批测试（命令同第 1 轮说明，一律带护栏；文件清单用 `xargs` 从档案读）：
   (1) 新测试文件：预期 **84 passed**，拦下 0 次；
   (2) 卡的门禁（`gate-files.txt`，15 个文件）：预期 **884 passed, 2 skipped**，拦下 28 次；
   (3) 相关回归（`related-files.txt`，58 个文件）：预期 **2 failed, 3064 passed, 2 skipped**，拦下 63 次；失败的是那两条既有用例（`tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`）。
6. 测试后快照，与第 2 步 cmp，应相同。`rm -rf "$T"`。

## 回报

同第 1 轮：两份 `git status --short`、两组 sha256、三批测试的退出码与护栏两行及汇总行（失败清单原文）、protected 前后、`git diff --stat`、你读 diff 时的疑点（不改）。
