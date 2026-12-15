# 实现工派发说明 r3 —— UPSTREAM-1208-003（一处收尾）

r2 的返回主会话核验过：`.env.example` 已恢复为 HEAD 内容，测试文件更新到位，214 条全过。

主会话读完整 diff 时发现 `tradingagents/llm_clients/openai_client.py` 里有两处不该有的改动，已在仓库外副本上修正并重跑（214 条全过）。请把它落下去：

## 一、要做的事

把 `tradingagents/llm_clients/openai_client.py` 整体替换为 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round3/openai_client.py.txt` 的内容（`cp` 一次写到位，目标路径不带 `.txt`）。

相对 r2 的差别只有两处，都是恢复原样：

- `ainvoke` 的文档字符串改回 HEAD 的 `"""Async invoke with retry + concurrency control via rate_limiter."""`（r1 的目标里误写成了与 `invoke` 相同的一句）。
- `astream` 方法后面多出来的一个空行去掉，类里方法之间保持一个空行。

`rate_limiter.py` 与测试文件不动（指纹与 r2 相同）。

## 二、自检

1. `shasum -a 256 tradingagents/llm_clients/rate_limiter.py tradingagents/llm_clients/openai_client.py tests/test_upstream_1208_003_llm_resilience.py`，与 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round3/target-sha256.txt` 里的三行指纹逐个相同（那份文件里的路径不带 `.txt`）。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`，预期 214 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径（两个模块文件修改、测试文件新增）。

## 三、约束

同 r1、r2：只动这一个文件；`docs/` 不要动；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、用例数。返回是待核验的声明。
