# 实现工派发说明 r5 —— UPSTREAM-1208-003（第 1 轮独立复审 FAIL 之后的返工）

## 一、为什么返工

第 1 轮独立复审判 FAIL（P1=1、P3=7），报告在 `docs/reviews/UPSTREAM-1208-003-20261215-r1-independent-review.md`。

- P1：模型在思考阶段就把输出额度用完时，正文是空的。改动前空报告会被研究总监跳过（`if not text: continue`）；改动后“空的正文 + 标注”成了一段非空文本，被 `extract_verdict` 读成“中性”、算进共识块——把失败写成了中性。
- P3（本次改动引入）：异步信号量创建时没有把解析出的上限记回 `_max_concurrent`，之后线程信号量可能读到另一个值，两个信号量不一致（改动前恒一致）。
- P3（本次改动引入）：`astream_with_retry` 与 `astream` 缺 `# [UPSTREAM-1208-003] llm_resilience` 标注。
- P3（建议）：走真实库的用例只覆盖“429 一次后截断”，补一组错误矩阵。

## 二、要做的事：三个文件，整体替换

目标内容已由主会话在仓库外副本上验证过（七个测试文件 234 条全过；新用例放到上一轮复审的模块上，恰好“正文为空”的四条与信号量一致性的一条变红；五个针对性变异全部变红）。`cp` 一次写到位，目标路径不带 `.txt`：

1. `tradingagents/llm_clients/rate_limiter.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round5/rate_limiter.py.txt`
2. `tradingagents/llm_clients/openai_client.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round5/openai_client.py.txt`
3. `tests/test_upstream_1208_003_llm_resilience.py` ← `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round5/test_upstream_1208_003_llm_resilience.py.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `openai_client.py`：`_mark_truncated` 只在正文非空时追加标注，正文为空就保持为空；`_log_truncation` 多一个 `marked` 参数，日志写明“已在正文末尾标注”还是“未在正文标注（正文为空或不是纯文本）”；`astream` 记录是否出现过正文（`has_text`），被截断且写过正文才补标注分片；`astream` 上方加标注注释。
- `rate_limiter.py`：`_get_async_semaphore` 在锁里创建信号量，并把解析出的上限记回 `_max_concurrent`；`astream_with_retry` 上方加标注注释。
- 测试文件：新增 `TestTruncatedEmptyAnswer`（四条：`invoke` 保持为空、`astream` 不补标注、走真实库的“只有思考没有正文”、真实市场分析师节点拿到空报告时研究总监不算票）；新增 `TestRealLibraryErrors`（瞬时状态码重试、4xx 不重试、连接错误重试、首个分片之后断流不重试）；新增信号量一致性一条；`_FakeProvider` 支持 `first_status` 与 `thinking_only`；措辞用例里把“标注单独出现时读成中性”的断言换成“带不带标注解析结果相同”。

## 三、自检

1. `shasum -a 256 tradingagents/llm_clients/rate_limiter.py tradingagents/llm_clients/openai_client.py tests/test_upstream_1208_003_llm_resilience.py`，与 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/round5/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`，预期 234 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这三个路径。

## 四、约束

同前：只改这三个路径；`docs/` 不要动（任务卡主会话已经更新）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、用例数。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
