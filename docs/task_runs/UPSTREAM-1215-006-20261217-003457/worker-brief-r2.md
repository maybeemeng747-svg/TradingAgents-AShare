# 实现工派发说明 r2 —— UPSTREAM-1215-006 返工（只换一个测试文件）

## 一、要做的事：一次整体替换

1. `tests/test_c003_short_strategy_filter.py` ← `docs/task_runs/UPSTREAM-1215-006-20261217-003457/round2/test_c003_short_strategy_filter.py.txt`

`tests/conftest.py` 这次不动——它应当与 `round2/conftest.py.txt` 逐字节相同（指纹 `c9fafb40…`），不要重新复制它。

相对第 1 轮（也就是现在工作树里的版本）的变化，供你读 diff 时对照：

- 导入里 `import asyncio` 之后加 `import socket`。
- 导入之后加一个 autouse fixture `_no_network`（把 `socket.getaddrinfo`、`socket.create_connection`、`socket.socket.connect`、`socket.socket.connect_ex` 换成抛 `RuntimeError` 的函数，带 docstring）。
- `class TestDeltaLogIsolation` 的类说明加两句（它必须排在 `TestRiskManagerShortFilter` 之后的原因）。
- 在 `class TestRiskManagerStreamNoLeak:` 之前插入 `class TestNetworkGuard`（两条用例 `test_connect_is_stopped`、`test_name_resolution_and_create_connection_are_stopped`）。
- 原有 54 条用例一条不改；第 1 轮加的 `TestDeltaLogIsolation` 那条用例的断言不改。

## 二、自检（按这个顺序）

1. 先记一次 `ls -lT tradingagents/portfolio/analysis/delta_log/`（存到你自己的临时文件，不要放在仓库里）。
2. 复制之后 `shasum -a 256 tests/conftest.py tests/test_c003_short_strategy_filter.py`，与 `round2/target-sha256.txt` 逐行一致（清单里是裸文件名加 `.txt`）。
3. 卡的门禁：`scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次，每次末行都应是 `57 passed`（第 1 轮是 55，多出的 2 条是护栏自测；主会话在副本里三次都是 57）。把三次的末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
4. 单跑本卡那条：`scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"`，末行 `1 passed`。
5. 护栏自测：`scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestNetworkGuard"`，末行 `2 passed`。
6. 邻居：`scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py`，末行原文带回（主会话在副本里是 1 failed, 67 passed；那 1 条是既有失败 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（UPSTREAM-1215-005 的事），不是这次改动造成的）。
7. 再记一次 `ls -lT tradingagents/portfolio/analysis/delta_log/`，与第 1 步的清单 `diff`，应当没有差别；把 diff 的结果带回。
8. `git diff --check` 无输出。
9. `git status --short`：`docs/` 之外只有两个路径（都是 ` M`）。

## 三、约束

只做这一次复制；不手改任何文件，不运行任何脚本（除了上面点名的命令与 `shasum`、`ls`、`diff`、`git status`、`git diff --check`）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`tradingagents/portfolio/analysis/delta_log/` 里的任何文件不删、不改；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、三次门禁、单跑、护栏自测的末行原文、邻居的末行原文与失败用例名、delta log 前后清单的 diff 结果、`git status --short` 的原文。返回是待核验的声明。
