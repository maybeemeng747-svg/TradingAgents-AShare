# 实现工派发说明 r1b —— UPSTREAM-1215-003（只换新测试文件）

第 1 轮的三个文件你已经写到位。主会话之后给新测试文件加了一条用例（解析器对那三段决策文本不能都答同一个信号，否则“加不加标注结果相同”的比对说明不了什么），只换这一个文件，其余不动。

## 一、要做的事：一次整体替换

`tests/test_upstream_1215_003_stream_gap_flags.py` ← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round1/test_upstream_1215_003_stream_gap_flags.py.txt`

相对第 1 轮的变化：三段决策文本提成模块级常量 `DECISIONS`，`NoModel` 提成模块级的 `_NoModel`，新增一条用例 `TestNoticeIsInert::test_the_parser_does_not_answer_the_same_for_every_text`。文件从 60 条变成 61 条。

## 二、自检

1. `shasum -a 256` 三个文件，与 `round1/target-sha256.txt` 逐行一致（清单已更新，`openai_client.py` 与 `trade_setup.py` 的指纹不变）。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`，主会话在副本里跑出来是 `507 passed`。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有三个路径（两个 ` M`、一个 `??`）。

## 三、约束

与第 1 轮相同：只做这一次复制；不手改任何文件，不运行任何脚本；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`docs/` 下的任何文件不要改（主会话还会继续往里写，不要动）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
