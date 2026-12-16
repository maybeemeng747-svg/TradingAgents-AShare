# 独立复审派发说明 r1 —— UPSTREAM-1215-006（做空措辞过滤用例的执行顺序污染：C-005 delta log 的测试隔离）

## 一、复审对象

相对 HEAD（`68d622f`）的未提交 diff。代码两个路径，都是测试文件：

- `tests/conftest.py`（加 `import pytest` 与文件末尾的 autouse fixture `_isolated_delta_log`，指纹 `c9fafb40…`）
- `tests/test_c003_short_strategy_filter.py`（加 `from pathlib import Path` 与 `class TestDeltaLogIsolation`，54 条变 55 条，指纹 `f32369ff…`）

生产代码没有改（`tradingagents/` 下没有任何文件被改——请用 `git status` 核实）。文档：`docs/TASKS.md`（本卡的状态与登记补记、TEST-HYGIENE-001 与 TEST-HYGIENE-002 的补记）、`docs/DEVLOG.md`（本卡条目，第 1 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/UPSTREAM-1215-006-20261217-003457/`（主会话的自述，不是证据；`task.md` 记根因、归类、修法与核对，`round1/` 是两个文件的副本，`proto/` 里是复现与变异的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-006:`。这是第 1 轮复审：PASS 就入库（本地提交，不 push），FAIL 就返工再复审（最多两轮）。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **现象**：`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 单独跑通过、和同文件其它用例一起跑失败（整文件 54 条里这 1 条），HEAD 的代码上同样如此，从 2026-12-07 的全量清点起在既有失败里。
2. **根因**：污染源在磁盘上。`tradingagents/agents/utils/delta_check.py` 的 `DELTA_LOG_DIR` 是按包目录算出的绝对路径（`tradingagents/portfolio/analysis/delta_log/`，线上 C-005 读的目录）；风控经理节点每次运行都做结论翻转检测并保存本次结论（`tradingagents/agents/managers/risk_manager.py` 里的 `check_delta`、`format_delta_warning`、`save_conclusion`）。同文件里排在前面的 `TestRiskManagerShortFilter::test_risk_manager_filters_short_text` 对 002837.SZ 写了一份结论；轮到后面那条用例（同一只股票）时 `check_delta` 判成翻转，把 `[C-005] 同股票结论翻转警告` 追加到最终消息里，警告块带着“建议买入”，第 697 行的断言就红。主会话说：从空的 delta log 起步也能复现，这一对跑完后目录里新增的只有 `002837.SZ.json`（`proto/repro-head-*.txt`）。
3. **归类**：测试没有隔离磁盘状态，不是过滤器缺陷——风控经理的清洗在两种顺序下都生效，红的是追加进来的 C-005 警告。
4. **修法**：`tests/conftest.py` 加 autouse fixture，把 `delta_check.DELTA_LOG_DIR` 指到每个用例自己的 `tmp_path / "delta_log"`；c003 文件里加一条隔离用例。原有 54 条用例一条没改，`readiness_score.py` 与 `risk_manager.py` 没有动。
5. **顺带的效果**：同一个根因让别的测试文件在跑真实风控经理节点时把测试正文写进线上 C-005 读的那两个文件（`002837.SZ.json`、`301200.SZ.json`）；全局 fixture 一并堵住。
6. **不在本卡范围**：`tests/test_upstream_1215_003_stream_gap_flags.py` 自己的局部 fixture 与 docstring（现在与全局 fixture 重复）；包目录下 delta log 里已有的测试正文怎么清理待孟定；TEST-HYGIENE-001 要不要因此收窄待孟定。
7. **顺带看到、与本卡无关**：主会话的全量第一次跑过了午夜，比基线多红 11 条，全部在 `tests/test_tf_obs_002_observe_auto_run.py`、`test_tf_obs_003_observe_paper_sync.py`、`test_tf_obs_004_observe_refresh_alert_queue.py`——这三个文件在模块顶层写 `TODAY = datetime.now()…`，收集在 12-16、执行已到 12-17；单独跑这三个文件不带补丁与带补丁都是 81 passed（`proto/tf_obs-*-after-midnight.txt`）。已另立 proposed 卡 `TEST-HYGIENE-004`。你自己跑全量时要在同一个日期内跑完。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次，每次末行 `55 passed`
2. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"`，末行 `1 passed`
3. `scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py`（主会话在副本里是 1 failed, 67 passed——那 1 条是既有失败 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（UPSTREAM-1215-005 的事），不是这次改动造成的）
4. `git diff --check`
5. 两个文件各自 `python -m py_compile`

## 四、必须做的检查

1. **根因是不是它**：在副本里用 HEAD 的代码（不带本卡的补丁）复现——整文件红、只跑 `TestRiskManagerShortFilter` 与 `TestRiskManagerStreamNoLeak` 那一对红、单跑绿；从空的 delta log 起步也红；跑之前之后比对包目录下 delta log 的清单与修改时间。同文件里还有没有别的前序用例也能让它红（主会话只确认了这一条；二分法的结论由你自己再得一次）。
2. **修法是不是真的堵住**：带补丁整文件连跑三次；把 fixture 去掉、或去掉 `autouse=True`，看那条用例与新增的隔离用例是不是变红；把 fixture 改成指向仓库之内的目录、或所有用例共用一个目录，看新增的隔离用例能不能发现。
3. **全局 fixture 的副作用**（它对整个套件的每个用例都生效）：有没有哪个用例原本依赖包目录下的真实 delta log 才通过、或原本在往那里写而现在悄悄不写了却没人发现——全量套件改动前后的失败集合对比（主会话：HEAD `ff7c8f0` 时 23 条红，带补丁 `22 failed, 15694 passed, 21 skipped`，失败集合正好是基线的 23 条去掉本卡这一条，没有新增，差的应当正好是本卡这一条；清单在 `proto/full-suite-summary.txt`、`proto/full-after-r1-run2.failed.txt` 与 `docs/task_runs/UPSTREAM-1215-003-20261215-190318/proto/full-suite.txt`）。`tests/test_decision_replay.py` 读的是这个目录里的历史报告、自己拼路径——核实它没被 fixture 挡掉、也没往那里写。`tests/test_c005_delta_check.py` 逐条 patch 这个路径，与全局 fixture 的先后关系对不对。
4. **隔离用例是否空转**：`TestDeltaLogIsolation` 那条的每个断言各自钉住什么；它被放在 `TestRiskManagerShortFilter` 之后是不是有讲究（换到文件开头还抓不抓得住“共用目录”的变异）。
5. **没有放宽断言**：原有 54 条用例的文本相对 HEAD 一条没改（diff 里只应多出导入与一个新的类）；没有 `xfail`、`skip`、改 pytest 配置或 `scripts/isolated_pytest.sh`。
6. **过滤器仍然被守住**：这张卡修的是测试的隔离，不能让“做空措辞清洗失效”这类缺陷漏掉——在副本里把清洗函数改成原样返回（例如 `tradingagents/agents/utils/` 里的 `_sanitize_short_selling_text`，先找到它），看这条用例是否变红。
7. **文档**：卡的状态与登记补记、DEVLOG、TEST-HYGIENE-001/002 的补记与事实是否一致；数字（54、55、三次、全量的数字）对不对；第 5 点“顺带堵住”的说法在副本里核实。
8. **既有约束**：`tradingagents/`、`api/`、`scripts/`、`frontend/` 下没有任何文件被改；`tradingagents/prompts/`、当前运行的智谱配置、`.env*`、生产数据库没被碰；全程离线。
9. 三个视角再走一遍：实现者；用户操作（这张卡不改线上行为——确认 C-005 在线上读写的目录与路径没有被改动）；风控与数据真实性（第 3、6 两点）。
10. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，这条要落实到探针的每一行**：凡是会走到 HTTP 的代码路径，探针里必须先把会发请求的客户端替换成假的，或者直接在脚本里替换 socket 的 `getaddrinfo`、`connect`、`connect_ex`；**探针脚本的第一步是断言护栏已经生效**（例如检查 `socket.socket.connect` 已不是原函数，并用回环地址自测），不成立就中止，不要依赖 `sitecustomize` 自动加载（上一张卡的复审员就因为 Homebrew 的 Python 自带了另一个 `sitecustomize`，护栏没加载而做了一次 DNS 解析）。
- 只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前。
- **在仓库工作树里不要跑任何测试**：HEAD 的代码一跑风控经理节点，就往包目录下线上 C-005 读的 `tradingagents/portfolio/analysis/delta_log/` 里写。那个目录里的任何文件不删、不改。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑全量测试（要跑就在临时副本里跑，并且在同一个日期内跑完——原因见第二节第 7 点）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑，并且只在临时副本里跑；不碰任何数据库文件。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“不在本卡范围”的事项（1215-003 测试文件里重复的局部 fixture、包目录下已有测试正文的清理、TEST-HYGIENE-001 要不要收窄），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 00:40，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；其中前半句“004 的话，你再修一轮嘛”说的是 UPSTREAM-1208-004，与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。
