# 实现工派发说明 r1 —— UPSTREAM-1215-003（流式输出漏标补齐：结束标记之前断开的流）

## 一、背景

流式输出的答案如果连接在 `[DONE]` 之前断开，库不报错、流直接结束，流里一次 `finish_reason` 都没出现。此前的 UPSTREAM-1208-003 只认 `finish_reason` 为 `length` 一类的截断，这种断流没有任何标注，下游把它当成完整报告。本卡补两处：(1) 模型客户端对采过真实流样本的两家提供方（智谱 coding 端点、DeepSeek）在正文末尾追加一个中断标注分片并打 WARNING，其余地址只打 WARNING；(2) 执行质检认中断标注，带它的交易方案降级为“等待人工复核”。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `task.md` 第 3 节与 `proto/`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：三个文件，整体替换

1. `tradingagents/llm_clients/openai_client.py` ← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round1/openai_client.py.txt`
2. `tradingagents/agents/utils/trade_setup.py` ← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round1/trade_setup.py.txt`
3. `tests/test_upstream_1215_003_stream_gap_flags.py`（新文件）← `docs/task_runs/UPSTREAM-1215-003-20261215-190318/round1/test_upstream_1215_003_stream_gap_flags.py.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `openai_client.py`：`TRUNCATED_NOTICE` 之后新增 `INTERRUPTED_NOTICE`、启用范围 `_INTERRUPTION_FLAG_BASE_URLS`、`_flags_interruption(base_url)`、`_log_interruption(...)`；`UnifiedChatOpenAI.astream` 的 docstring 加一句，截断分支之后加 `elif finish_reason is None:` 一支——已经吐出过正文且地址在启用范围内时，末尾追加一个带 `INTERRUPTED_NOTICE` 的分片（带最后一个分片的 metadata），否则只打 WARNING `[LLM Interruption]`。其余不动（`invoke`、重试、截断标注都没改）。
- `trade_setup.py`：只改 `_is_truncated_plan`——同时比对截断标注与中断标注（都按常量、都去掉开头空白）。其余不动。
- 新测试文件 60 条，全程离线（真实库 `langchain-openai`，HTTP 走 `httpx.MockTransport`，断网护栏封 socket）。

## 三、自检

1. `shasum -a 256` 三个文件，与 `round1/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`，主会话在副本里跑出来是 `506 passed`。把末行原文原样带回；如果有失败，把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这三个路径（其中两个是 ` M`、一个是 `??`）。

## 四、约束

- 只做上面三次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`。
- `docs/` 下的任何文件不要改（`docs/TASKS.md` 里已有的改动是主会话写的，也不要动）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
