# 实现工派发说明 r3 —— DATA-015-R1（白天核对后的返工：换三个文件）

白天（2026-12-18 11:09 至 11:34）对真实接口核对的结果推翻了第 2 轮候选里的一条规则：push2ex 的 `qdate` 任何日期都返回它最新可用的一天，而 `pool` 是所请求那一天的池子（12-17 回 48 只、12-16 回 32 只、12-15 回 40 只……各不相同；同一只股票的连板数逐日递增）。第 2 轮候选把“请求日早于 `qdate` 且池非空”判成失败，等于把合法数据当失败。另外实测接口只保留最近约 15 个交易日（最早 11-30），候选里按 31 个自然日写的保留窗口偏大。所以第 3 轮回到卡面的口径，改动都在主会话做好的整文件里。

## 一、要做的事：三次整体替换

从 `docs/task_runs/DATA-015-R1-20261217-044318/round3/` 复制（文件名去掉 `.txt`），不手改任何内容：

1. `tradingagents/dataflows/providers/cn_astock_provider.py` ← `round3/cn_astock_provider.py.txt`
2. `tests/test_data015_zt_pool.py` ← `round3/test_data015_zt_pool.py.txt`
3. `tradingagents/dataflows/fixture_replay.py` ← `round3/fixture_replay.py.txt`

工作树里现在是第 2 轮候选（五个文件未提交）。这次只换上面三个；`tradingagents/graph/data_collector.py` 与 `tradingagents/dataflows/live_smoke.py` 不动（它们应与 `round3/` 里的同名副本逐字节相同）。

相对第 2 轮候选的变化（供你读 diff 时对照）：

- `cn_astock_provider.py`：`get_zt_pool` 删掉“请求日早于 `qdate` 且池非空 → 失败”与保留窗口两段分支，删掉模块级的 `_ZT_POOL_RETENTION_DAYS`；请求日早于 `qdate` 时池子照常返回，表头的数据日写请求日期；空池统一成一句不猜原因的文案（非交易日、早于接口保留范围的日期、当日确实没有涨停股，接口都返回空池）。请求日期校验、请求形状、`rc` 与 `data` 的判断、`qdate` 读不出就失败、`pool` 不是列表或有不是对象的项就失败、“请求日晚于 `qdate` → 当日数据未更新”都和第 2 轮一样。
- `tests/test_data015_zt_pool.py`：`TestProviderZtPool` 里改 6 处断言与名字、参数化分类用例加两行，删掉钉 31 天常量的 `test_retention_window_edge`，“别的日子的池子不当成当天”那条换成“过去交易日的池子按请求日期显示”。
- `fixture_replay.py`：空池夹具的示例文字与描述。

## 二、自检（按这个顺序；**全程不许联网，每条 pytest 都带离线护栏**）

1. 三次复制之后 `shasum -a 256` 三个文件，与 `round3/target-sha256.txt` 里对应的行一致（清单用裸文件名加 `.txt`）。另外核对 `data_collector.py`、`live_smoke.py` 与 `round3/` 里的同名副本一致。
2. 卡的门禁（本身离线，照例带护栏）：
   `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`
   输出里应有 `TA_NONET_GUARD: effective`，末行 `249 passed`，之后一行 `TA_NONET_GUARD: blocked attempts = 0`。
3. 冒烟清单文件**必须带离线护栏**（这个文件里有一条既有的联网用例，不带护栏会真的请求东财等公开端点）：
   `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`
   输出里应有 `TA_NONET_GUARD: effective`，末行 `76 passed`，最后一行 `TA_NONET_GUARD: blocked attempts = 27`。
   把这两条命令里护栏的三行原文都带回。没有 `effective` 那一行就不要继续，返回 BLOCKED。
4. `git diff --check` 无输出。
5. `git status --short`：`docs/` 之外只有五个路径（都是 ` M`）。

不要跑相关 26 个文件（主会话已经在副本里带护栏跑过：1786 passed 加 2 条既有失败，拦下 62 次）。

## 三、约束

只做这三次复制；不手改任何文件，不运行其它脚本；**不访问网络**——不要去掉护栏跑冒烟清单文件，不要跑 `curl`、`scripts/run_live_smoke.py`、`proto/` 下的任何脚本或任何会真实请求数据端点的东西；要存中间输出就先 `W=$(mktemp -d)`，只写进那个目录，不要直接往 `/tmp` 根目录建文件，用完删掉；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一（四选一，照格式写），然后是每条命令与退出码、五个文件的 sha256、两条 pytest 的末行原文与护栏三行原文、失败用例名（如有）、`git status --short` 的原文。返回是待核验的声明。
