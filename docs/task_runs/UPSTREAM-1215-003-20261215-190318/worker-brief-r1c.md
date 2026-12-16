# 实现工派发说明 r1c —— UPSTREAM-1215-003（只换新测试文件，去掉没用到的东西）

r1b 之后主会话自查新测试文件，发现两处没用到的东西，只换这一个文件，其余不动。

## 一、要做的事：一次整体替换

`tests/test_upstream_1215_003_stream_gap_flags.py` ← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round1/test_upstream_1215_003_stream_gap_flags.py.txt`

相对 r1b 的变化：去掉没有用到的导入 `_format_visible_execution_summary`、`format_trade_quality_check` 与常量 `MARKER`；模块 docstring 第 6 条补上空串 `finish_reason` 那条已知边界；一处多余空行。用例仍是 61 条，用例本身没有改。

## 二、自检

1. `shasum -a 256` 三个文件，与 `round1/target-sha256.txt` 逐行一致（清单已更新，`openai_client.py` 与 `trade_setup.py` 的指纹不变）。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`，主会话在副本里跑出来是 `507 passed`。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径（两个 ` M`、一个 `??`）。

## 三、约束

与前两次相同：只做这一次复制；不手改任何文件，不运行任何脚本；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`docs/` 下的任何文件不要改（主会话还会继续往里写，不要动）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
