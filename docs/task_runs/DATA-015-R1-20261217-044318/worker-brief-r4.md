# 实现工派发说明 r4 —— DATA-015-R1（第 3 轮复审 FAIL 后的返工：换三个文件）

第 3 轮独立复审（2026-12-18 11:48 至 12:31）判 FAIL：一条 P2 是用例缺口——真实接口返回的 `qdate` 是 JSON 整数，而用例里的 `qdate` 夹具全是字符串，把 `_zt_pool_day` 改成只认字符串卡的门禁仍全绿；另有两条建议级（表头总数与只列 30 行没有用例；docstring 把没有观察到的情形写成事实），以及第 2 轮留下的一条建议级（`pool` 里的项没有代码时仍返回有数据）。这一轮把它们一起补上。孟 12:1x 说高峰期停止开发，14:00–18:00 停工，18:05 之后续工。

## 一、要做的事：三次整体替换

从 `docs/task_runs/DATA-015-R1-20261217-044318/round4/` 复制（文件名去掉 `.txt`），不手改任何内容：

1. `tradingagents/dataflows/providers/cn_astock_provider.py` ← `round4/cn_astock_provider.py.txt`
2. `tests/test_data015_zt_pool.py` ← `round4/test_data015_zt_pool.py.txt`
3. `tradingagents/dataflows/fixture_replay.py` ← `round4/fixture_replay.py.txt`

工作树里现在是第 3 轮候选（五个文件未提交）。这次只换上面三个；`tradingagents/graph/data_collector.py` 与 `tradingagents/dataflows/live_smoke.py` 不动（它们应与 `round4/` 里的同名副本逐字节相同）。

相对第 3 轮候选的变化（供你读 diff 时对照）：

- `cn_astock_provider.py`：(1) `get_zt_pool` 在“项都是对象”的检查之后加一条检查——`pool` 里有任何一项的代码（`c`）不是六位数字，就返回失败文案“响应里的 pool 有读不出代码的项”；(2) 空池文案改成“接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。”；(3) docstring 与空池分支上的注释只写实测到的事（空池出现在周末与 11-30 之前；11-30 是当时最早还有池子的一天，往回数第 15 个交易日）。其余与第 3 轮相同。
- `tests/test_data015_zt_pool.py`：新增七个测试函数——`test_qdate_as_a_json_number_is_read`（参数化六行）、`test_zt_pool_day_reads_the_number_the_endpoint_sends`、`test_item_shaped_like_the_real_answer_is_listed`（用存档响应里的一项原文）、`test_header_counts_the_whole_pool_and_rows_stop_at_thirty`（35 行的池子）、`test_pool_item_without_a_readable_code_is_a_failure`（参数化八行）、`test_one_item_without_a_code_fails_the_whole_pool`、`test_a_code_sent_as_a_number_is_accepted`；参数化分类用例加两行；类 docstring 加一句；空池文案相关的四处断言与样例同步成新文案。
- `fixture_replay.py`：空池夹具的示例文字同步成新文案。

## 二、自检（按这个顺序；**全程不许联网，每条 pytest 都带离线护栏**）

1. 三次复制之后 `shasum -a 256` 三个文件，与 `round4/target-sha256.txt` 里对应的行一致（清单用裸文件名加 `.txt`）。另外核对 `data_collector.py`、`live_smoke.py` 与 `round4/` 里的同名副本一致。
2. 卡的门禁（本身离线，照例带护栏）：
   `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`
   输出里应有 `TA_NONET_GUARD: effective`，末行 `270 passed`，之后一行 `TA_NONET_GUARD: blocked attempts = 0`。
3. 冒烟清单文件**必须带离线护栏**（这个文件里有一条既有的联网用例，不带护栏会真的请求东财等公开端点）：
   `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`
   输出里应有 `TA_NONET_GUARD: effective`，末行 `76 passed`，最后一行 `TA_NONET_GUARD: blocked attempts = 27`。
   把这两条命令里护栏的三行原文都带回。没有 `effective` 那一行就不要继续，返回 BLOCKED。
4. `git diff --check` 无输出。
5. `git status --short`：`docs/` 之外只有五个路径（都是 ` M`）。

不要跑相关 26 个文件（主会话已经在副本里带护栏跑过：1807 passed 加 2 条既有失败，拦下 62 次）。

## 三、约束

只做这三次复制；不手改任何文件，不运行其它脚本；**不访问网络**——不要去掉护栏跑冒烟清单文件，不要跑 `curl`、`scripts/run_live_smoke.py`、`proto/` 下的任何脚本或任何会真实请求数据端点的东西；要存中间输出就先 `W=$(mktemp -d)`，只写进那个目录，不要直接往 `/tmp` 根目录建文件，用完删掉；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一（四选一，照格式写），然后是每条命令与退出码、五个文件的 sha256、两条 pytest 的末行原文与护栏三行原文、失败用例名（如有）、`git status --short` 的原文。返回是待核验的声明。
