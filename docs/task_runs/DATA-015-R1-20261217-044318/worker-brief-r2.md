# 实现工派发说明 r2 —— DATA-015-R1（第 1 轮复审 FAIL 后返工：换三个文件）

## 一、要做的事：三次整体替换

从 `docs/task_runs/DATA-015-R1-20261217-044318/round2/` 复制（文件名去掉 `.txt`），不手改任何内容：

1. `tradingagents/dataflows/providers/cn_astock_provider.py` ← `round2/cn_astock_provider.py.txt`
2. `tradingagents/graph/data_collector.py` ← `round2/data_collector.py.txt`
3. `tests/test_data015_zt_pool.py` ← `round2/test_data015_zt_pool.py.txt`

工作树里现在已经是第 1 轮候选（五个文件未提交）。这次只换上面三个；`tradingagents/dataflows/live_smoke.py` 与 `tradingagents/dataflows/fixture_replay.py` 与第 1 轮相同，不动（它们应与 `round2/` 里的同名副本逐字节相同）。

相对第 1 轮候选的变化（供你读 diff 时对照）：

- `cn_astock_provider.py`：`get_zt_pool` 改成认不出就失败——请求日期不是纯日期写法、`qdate` 读不出来、`pool` 不是列表或有不是对象的项，都返回 `ZT_POOL_FAILED`；只有 `qdate` 等于请求日期才返回 `ZT_POOL_HAS_DATA`；请求日期早于 `qdate` 而池非空按失败处理；`_zt_pool_day` 认带钟点的写法（只取开头八位日期）。
- `data_collector.py`：`build_raw_evidence` 给 `zt_pool` 加一个分支，有当前提供方的结果时 vendor 写实际命中的那一家（四个参数行，带 `[DATA-015-R1]` 注释）。
- `tests/test_data015_zt_pool.py`：删掉 `test_missing_qdate_still_answers`，新增一组用例与 `TestRawEvidenceNamesTheVendorThatAnswered`；参数化分类用例加两行。

## 二、自检（按这个顺序；**全程不许联网**）

1. 三次复制之后 `shasum -a 256` 三个文件，与 `round2/target-sha256.txt` 里对应的行一致（清单用裸文件名加 `.txt`）。另外核对 `live_smoke.py`、`fixture_replay.py` 与 `round2/` 里的同名副本一致。
2. 卡的门禁（本身离线）：`scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider`，末行应是 `248 passed`。
3. 冒烟清单文件**必须带离线护栏**（这个文件里有一条既有的联网用例，不带护栏会真的请求东财等公开端点）：
   `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`
   输出里应有 `TA_NONET_GUARD: effective`，末行 `76 passed`，最后一行 `TA_NONET_GUARD: blocked attempts = 27`。把这三行原文带回。没有 `effective` 那一行就不要继续，返回 BLOCKED。
4. `git diff --check` 无输出。
5. `git status --short`：`docs/` 之外只有五个路径（都是 ` M`）。

不要跑相关 26 个文件（主会话与复审员在副本里带护栏跑）。

## 三、约束

只做这三次复制；不手改任何文件，不运行其它脚本；**不访问网络**——不要去掉护栏跑冒烟清单文件，不要跑 `curl`、`scripts/run_live_smoke.py` 或任何会真实请求数据端点的东西；要存中间输出就先 `W=$(mktemp -d)`，只写进那个目录，不要直接往 `/tmp` 根目录建文件，用完删掉；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一（四选一，照格式写），然后是每条命令与退出码、三个文件的 sha256、两条 pytest 的末行原文与失败用例名、护栏的三行原文、`git status --short` 的原文。返回是待核验的声明。
