# 实现工派发说明 —— UPSTREAM-1208-003 模型调用韧性（llm_resilience）

## 一、任务

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1208-003:`，2026-12-15 已更正，请读“实现要点”“允许修改”“验收方式”“更正记录”四项。

要做的事：让模型调用在输出被截断时明确标注、在瞬时错误时按同一套判据重试（包括 agents 实际使用的流式路径 `astream`），并让非流式调用的并发上限可以用环境变量 `TA_MAX_CONCURRENCY` 配置。

## 二、四个文件，整体替换

目标内容已由主会话在仓库外副本上验证过：七个测试文件 208 条全过，25 个变异全部被杀。**每个文件一次写到位**（用 `cp`，不要分段编辑）：

1. `tradingagents/llm_clients/rate_limiter.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/target/rate_limiter.py.txt`
2. `tradingagents/llm_clients/openai_client.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/target/openai_client.py.txt`
3. 新增 `tests/test_upstream_1208_003_llm_resilience.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/target/test_upstream_1208_003_llm_resilience.py.txt`
4. `.env.example` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/target/env.example.txt`（它只是模板，没有密钥；相对原文件只多了三行说明与一个注释掉的 `# TA_MAX_CONCURRENCY=3`）

`cp` 之后目标路径不要带 `.txt` 后缀。

## 三、改动内容（供你读 diff 时对照，不是让你自由发挥）

`rate_limiter.py`：

- 并发上限：新增常量 `DEFAULT_MAX_CONCURRENT`（3）与 `ENV_MAX_CONCURRENCY`（`"TA_MAX_CONCURRENCY"`）；`_max_concurrent` 缺省改为 `None`（表示没有显式设置过）；新增 `_parse_max_concurrency`、`_resolve_max_concurrent`；`get_semaphore()` 与 `_get_async_semaphore()` 创建信号量前都走 `_resolve_max_concurrent()`。显式调用 `set_max_concurrent`/`configure_semaphore` 优先于环境变量，缺省 3，空白视为未设置，非正整数回退缺省并打 WARNING。
- 重试分类 `_classify_error`：有整数 `status_code` 时只看状态码（408、409 → `connection`；429 → `429`；5xx → `5xx`；其余直接 `None`）；没有状态码时先按异常类型（超时类 → `timeout`，连接类 → `connection`），再按错误文案（原有模式不动，新增一组连接类文案）。
- `RETRY_CONFIG` 新增 `connection` 类别：重试 1 次、等 2 秒。
- 重试判断抽成 `_plan_retry`，同步、异步、流式三个循环共用；`_fresh_counters()` 按 `RETRY_CONFIG` 生成计数器。
- 新增 `astream_with_retry`：只在拿到首个分片之前重试，之后照原样抛；不接入并发信号量。

`openai_client.py`：

- 新增 `TRUNCATED_NOTICE`、`_is_truncated`、`_log_truncation`、`_mark_truncated`；`invoke`/`ainvoke` 拿到结果后调用 `_mark_truncated`。
- `UnifiedChatOpenAI` 新增 `astream` 重写：转发给 `astream_with_retry`，逐片记录 `finish_reason` 并合并元数据，流结束后若 `finish_reason` 是 `length`/`max_tokens`/`token_limit`，补一个带合并元数据、正文为 `TRUNCATED_NOTICE` 的分片，并打 WARNING `[LLM Truncation]`。

## 四、自检（都从仓库根目录出发）

1. `shasum -a 256 tradingagents/llm_clients/rate_limiter.py tradingagents/llm_clients/openai_client.py tests/test_upstream_1208_003_llm_resilience.py .env.example`，与 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/target/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`，预期 208 passed，退出码 0。测试只能经这个脚本跑，不要直接 `pytest`。
3. `git diff --check` 无输出；`git status --short` 里除 `docs/` 之外只应有上面四个路径（其中两个是修改、一个是新增、`.env.example` 是修改）。

## 五、约束

- 只改这四个路径。`docs/TASKS.md`、`docs/DEVLOG.md`、运行档案由主会话维护，你不要动。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；不访问网络或真实模型接口；不读 `.env`（真实密钥文件），只碰 `.env.example`。
- 后端与调度器由 launchd 管着，不要重启或操作它们。
- 不修改 `tradingagents.db*`、`tradeflow.db*`、`eval_results/`、`logs/`、`tradingagents/prompts/`。

## 六、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、四个文件的 sha256、用例数。读 diff 时如果看到与第三节对不上的地方，单独列出来。返回是待核验的声明。
