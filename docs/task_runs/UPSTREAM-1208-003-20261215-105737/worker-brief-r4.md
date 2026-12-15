# 实现工派发说明 r4 —— UPSTREAM-1208-003（一处收尾：真实库用例改走生产的构造参数）

r3 的返回主会话核验过。之后主会话自查发现两条“走真实库”的用例有个验证漏洞：它们构造模型实例时没带 `max_retries=0`，而生产里 `OpenAIClient.get_llm()` 是带的。不带的话 openai SDK 自带的重试（缺省 2 次）会替我们把 429 重试掉，用例通过并不能证明重试是我们这层做的。已在仓库外副本上修正并重跑，请落下去。

## 一、要做的事

把 `tests/test_upstream_1208_003_llm_resilience.py` 整体替换为 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round4/test_upstream_1208_003_llm_resilience.py.txt` 的内容（`cp` 一次写到位，目标路径不带 `.txt`）。

相对 r3 的差别（`diff round3 round4` 可见）：

- `_FakeProvider` 多了 `LLM_KWARGS`（与 `OpenAIClient.get_llm()` 在生产里传的参数一致，含 `max_retries=0`），`llm()` 用它构造。
- 新增 `test_the_test_double_is_built_like_the_production_client`：拿真正的 `OpenAIClient(...).get_llm()` 与用例里的替身逐项比对。
- `test_streamed_answer_is_retried_and_flagged` 多一条断言：重试是我们这层做的（`asyncio.sleep` 恰好被调用一次、参数 1.0）。

两个模块文件不要动。

## 二、自检

1. `shasum -a 256 tradingagents/llm_clients/rate_limiter.py tradingagents/llm_clients/openai_client.py tests/test_upstream_1208_003_llm_resilience.py`：测试文件的指纹与 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round4/target-sha256.txt` 相同；两个模块文件的指纹仍是 `479aedcd…` 与 `92c0db8a…`（见 `round3/target-sha256.txt`）。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`，预期 215 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径。

## 三、约束

同前：只动这一个文件；`docs/` 不要动；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、用例数。返回是待核验的声明。
