# 实现工派发说明 r1 —— UPSTREAM-1215-005（历史报告回放样本冻结：新建五个样本文件，换一个测试文件）

## 一、要做的事：五次复制加一次整体替换

1. `mkdir -p tests/fixtures/decision_replay`
2. 把 `docs/task_runs/UPSTREAM-1215-005-20261217-031846/round1/` 下的五个样本复制进去（文件名不变）：
   - `tests/fixtures/decision_replay/002138.SZ.json` ← `round1/002138.SZ.json`
   - `tests/fixtures/decision_replay/002709.SZ.json` ← `round1/002709.SZ.json`
   - `tests/fixtures/decision_replay/300750.SZ.json` ← `round1/300750.SZ.json`
   - `tests/fixtures/decision_replay/600584.SH.json` ← `round1/600584.SH.json`
   - `tests/fixtures/decision_replay/603256.SH.json` ← `round1/603256.SH.json`
3. `tests/test_decision_replay.py` ← `docs/task_runs/UPSTREAM-1215-005-20261217-031846/round1/test_decision_replay.py.txt`

相对 HEAD 的变化（供你读 diff 时对照）：测试文件把样本目录从运行时的 `tradingagents/portfolio/analysis/delta_log` 改成 `tests/fixtures/decision_replay`；模块 docstring 写明冻结的来历；`TestReplay603256` 的触发价期望从 180.0 改成 163.61；新增 `TestFrozenFixtures`（一条用例）。其余四份样本的用例没有改。

## 二、自检

1. `shasum -a 256` 六个文件（五个样本与新测试文件），与 `round1/target-sha256.txt` 逐行一致（清单用裸文件名，样本那一行对应 `tests/fixtures/decision_replay/` 里的文件）。
2. `scripts/isolated_pytest.sh tests/test_decision_replay.py`：末行 `6 passed`（主会话在副本里是这个数）。把末行原文原样带回；有失败就把失败用例名原样带回，不要改任何文件去让它通过。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有一个 ` M`（测试文件）和一个 `??`（`tests/fixtures/decision_replay/`）。

## 三、约束

只做这几步复制；不手改任何文件，不运行任何脚本（除了上面点名的命令与 `shasum`、`git status`、`git diff --check`）；不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`；不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`；`tradingagents/portfolio/` 下的任何文件不删、不改（样本只从运行档案里复制）；`docs/` 下的任何文件不要改；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰。

## 四、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、六个文件的 sha256、门禁的末行原文与失败用例名、`git status --short` 的原文。返回是待核验的声明。
