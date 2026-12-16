# 实现工派发说明 r1 —— DATA-015-R1（涨停池 cn_astock 兜底失效补修：换五个文件）

## 一、要做的事：五次整体替换

1. `tradingagents/dataflows/providers/cn_astock_provider.py` ← `DATA-015-R1-20261217-044318/round1/cn_astock_provider.py.txt`
2. `tradingagents/graph/data_collector.py` ← `DATA-015-R1-20261217-044318/round1/data_collector.py.txt`
3. `tradingagents/dataflows/live_smoke.py` ← `DATA-015-R1-20261217-044318/round1/live_smoke.py.txt`
4. `tradingagents/dataflows/fixture_replay.py` ← `DATA-015-R1-20261217-044318/round1/fixture_replay.py.txt`
5. `tests/test_data015_zt_pool.py` ← `DATA-015-R1-20261217-044318/round1/test_data015_zt_pool.py.txt`

相对 HEAD 的变化（供你读 diff 时对照）：

- `cn_astock_provider.py`：`class CnAstockProvider` 之前加 `_ZT_POOL_RETENTION_DAYS = 31` 与 `_zt_pool_day`；`get_zt_pool` 整个方法重写（直接走 push2ex，请求参数换成本卡注释里写明的那一组，按 `rc`、`data`、`qdate`、`pool` 分四种返回）。其余方法不动。
- `data_collector.py`：`_infer_source_status` 里 `MARGIN_HAS_DATA` 那个判断之后加三个判断（`ZT_POOL_NORMAL_NO_DATA`、`ZT_POOL_FAILED`、`ZT_POOL_HAS_DATA`）。其余不动。
- `live_smoke.py`：`_smoke_single_endpoint` 里判断 `LHB_NORMAL_NO_DATA` 的那一行，条件加上 `ZT_POOL_NORMAL_NO_DATA`。其余不动。
- `fixture_replay.py`：涨停池 fallback 成功与失败两份夹具的示例文字（`raw`）改成 push2ex 的形状。其余不动。
- `tests/test_data015_zt_pool.py`：`TestProviderZtPool` 整类替换；`TestLiveSmokeZtPool` 里加一条用例。其它类不动。

## 二、自检（按这个顺序）

1. 五次复制之后 `shasum -a 256` 五个文件，与 `round1/target-sha256.txt` 逐行一致（清单用裸文件名）。
2. 卡的门禁：`scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py`，末行应是 `225 passed`（主会话在副本里改动前是 211、改动后是 225）。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py`，末行应是 `76 passed`（冒烟清单另一个端点的用例，确认那一行改动没有碰坏它）。
4. `git diff --check` 无输出。
5. `git status --short`：`docs/` 之外只有五个路径（都是 ` M`）。

## 三、约束

只做这五次复制；不手改任何文件，不运行其它脚本；要存中间输出（指纹清单、门禁输出）就先 `W=$(mktemp -d)`，只写进那个目录，不要直接往 `/tmp` 根目录建文件，用完删掉；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；**不访问网络**（这张卡的联网核对由主会话白天做，你不要做——不要跑 `curl`、`scripts/run_live_smoke.py` 或任何会真实请求数据端点的东西）；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/portfolio/`；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、五个文件的 sha256、两条 pytest 的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
