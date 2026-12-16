# 实现工派发说明 r1 —— UPSTREAM-1215-006（C-005 delta log 的测试隔离：换两个测试文件）

## 一、要做的事：两次整体替换

1. `tests/conftest.py` ← `docs/task_runs/UPSTREAM-1215-006-20261217-003457/round1/conftest.py.txt`
2. `tests/test_c003_short_strategy_filter.py` ← `docs/task_runs/UPSTREAM-1215-006-20261217-003457/round1/test_c003_short_strategy_filter.py.txt`

相对 HEAD 的变化（供你读 diff 时对照）：

- `tests/conftest.py`：`from pathlib import Path` 之后空一行、加 `import pytest`；文件末尾加一个 autouse fixture `_isolated_delta_log`（把 `tradingagents.agents.utils.delta_check.DELTA_LOG_DIR` 指到本用例的 `tmp_path / "delta_log"`，带 docstring）。其余不动。
- `tests/test_c003_short_strategy_filter.py`：导入里加 `from pathlib import Path`；在 `class TestRiskManagerStreamNoLeak:` 之前插入 `class TestDeltaLogIsolation`（一条用例 `test_each_test_gets_its_own_delta_log_outside_the_repo`）。原有 54 条用例一条不改。

## 二、自检（按这个顺序）

1. 先记一次 `ls -lT tradingagents/portfolio/analysis/delta_log/`（存到你自己的临时文件，不要放在仓库里）。
2. 两次复制之后 `shasum -a 256` 两个文件，与 `round1/target-sha256.txt` 逐行一致（清单用裸文件名）。
3. 卡的门禁：`scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次，每次末行都应是 `55 passed`（主会话在副本里三次都是）。把三次的末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
4. 单跑：`scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"`，末行 `1 passed`。
5. 邻居：`scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py`，末行原文带回（主会话在副本里是 1 failed, 67 passed；那 1 条是既有失败 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（UPSTREAM-1215-005 的事），不是这次改动造成的）。
6. 再记一次 `ls -lT tradingagents/portfolio/analysis/delta_log/`，与第 1 步的清单 `diff`，应当没有差别（这张卡修好之后，跑测试不该再往那里写）；把 diff 的结果带回。
7. `git diff --check` 无输出。
8. `git status --short`：`docs/` 之外只有两个路径（都是 ` M`）。

## 三、约束

只做这两次复制；不手改任何文件，不运行任何脚本（除了上面点名的命令与 `shasum`、`ls`、`git status`、`git diff --check`）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`tradingagents/portfolio/analysis/delta_log/` 里的任何文件不删、不改；`docs/` 下的任何文件不要改（主会话还会继续往里写）；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、两个文件的 sha256、三次门禁与单跑的末行原文、邻居的末行原文与失败用例名、delta log 前后清单的 diff 结果、`git status --short` 的原文。返回是待核验的声明。
