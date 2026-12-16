# 实现工派发说明 r1 —— UPSTREAM-1215-001（LLM 调用韧性的用例缺口：换一个测试文件，新建一个测试文件）

## 一、要做的事：一次整体替换，一次新建

1. `tests/test_upstream_1208_003_llm_resilience.py` ← `UPSTREAM-1215-001-20261217-035225/round1/test_upstream_1208_003_llm_resilience.py.txt`
2. `tests/test_upstream_1215_001_llm_resilience_followup.py` ← `UPSTREAM-1215-001-20261217-035225/round1/test_upstream_1215_001_llm_resilience_followup.py.txt`（新文件）

相对 HEAD 的变化（供你读 diff 时对照）：旧文件只改了一条用例 `test_truncated_empty_report_is_not_a_vote_for_the_research_manager` 里“另外六份报告”的取值与断言（三份偏多、两份偏空、一份中性，加两句前置断言，带 `[UPSTREAM-1215-001]` 注释），其它一字不动；新文件 16 条用例，分四类：走真实库的超时、流中途的 error 事件与空响应体；信号量首次创建的并发（异步侧一条、线程侧与两侧同时两条）；分块列表正文；只有空白、标点或 VERDICT 注释的截断。只补用例，不改 `tradingagents/` 下任何文件。

## 二、自检

1. `shasum -a 256` 两个文件，与 `round1/target-sha256.txt` 逐行一致（清单用裸文件名）。
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_upstream_1215_001_llm_resilience_followup.py`：末行 `160 passed`（主会话在副本里改动前两个文件是 144 passed、改动后三个文件是 160 passed）。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有一个 ` M`（旧测试文件）和一个 `??`（新测试文件）。

## 三、约束

只做这两步复制；不手改任何文件，不运行任何脚本（除了上面点名的命令与 `shasum`、`git status`、`git diff --check`）；要存中间输出（指纹清单、门禁输出）就先 `W=$(mktemp -d)`，只写进那个目录，不要直接往 `/tmp` 根目录建文件，用完删掉；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口（用例走的是假传输）；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`tradingagents/` 下任何文件不改；`docs/` 下的任何文件不要改；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
