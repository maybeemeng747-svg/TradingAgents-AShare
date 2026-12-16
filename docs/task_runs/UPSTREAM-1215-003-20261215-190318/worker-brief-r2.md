# 实现工派发说明 r2 —— UPSTREAM-1215-003（第 1 轮复审 FAIL 后的返工：只换新测试文件）

第 1 轮独立复审 FAIL（P2=1、P3=6）。返工不动两个源文件，只换新测试文件；文档主会话已经改好。

## 一、要做的事：一次整体替换

`tests/test_upstream_1215_003_stream_gap_flags.py` ← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round2/test_upstream_1215_003_stream_gap_flags.py.txt`

相对 r1c 的变化（供你读 diff 时对照）：61 条变 69 条。

- 去掉：`test_no_chunk_at_all_logs_a_warning`（它把 `astream_with_retry` 换成空的异步生成器，真实库走不到这条路径）。
- 新增：三种空响应（空正文、只有 `[DONE]`、只有空行）断言库抛 `ValueError`、不打 `[LLM Interruption]`（3 条）；正文是内容块数组时照样标注（1 条）；范围表加六行（五类“算范围外”的写法与带 userinfo 的地址）（6 条）。
- 改：`test_warning_is_logged` 与推理分片那条断言日志级别是 WARNING；空串 `finish_reason` 那条补“没有任何分片的 metadata 带空串”的断言；真实链路用例断言结论落在本用例的临时 delta log；新增 autouse fixture `_isolated_delta_log`（把 `delta_check.DELTA_LOG_DIR` 指到 `tmp_path`）；去掉不再用到的两个导入；模块 docstring 与类说明改准。

## 二、自检

1. `shasum -a 256` 三个文件：`openai_client.py`、`trade_setup.py` 与 `round1/target-sha256.txt` 里的两行一致（没变），新测试文件与 `round2/target-sha256.txt` 一致。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`，主会话在副本里跑出来是 `515 passed`。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径（两个 ` M`、一个 `??`）。

## 三、约束

与前三轮相同：只做这一次复制；不手改任何文件，不运行任何脚本；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；`docs/reviews/UPSTREAM-1215-003-20261216-r1-independent-review.md` 是复审报告原文，不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
