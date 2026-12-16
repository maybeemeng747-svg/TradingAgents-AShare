# 独立复审派发说明 r2 —— UPSTREAM-1215-006（做空措辞过滤用例的执行顺序污染：C-005 delta log 的测试隔离）

这是第 2 轮复审，也是规则允许的最后一轮：第 1 轮判了 FAIL，这是返工之后的候选。PASS 就入库（本地提交，不 push）；再 FAIL 就停下标 `NEEDS_HUMAN`，报孟。你没有读过第 1 轮的报告也可以照常工作——该核实的东西都在下面；想看的话它在 `docs/reviews/UPSTREAM-1215-006-20261217-r1-independent-review.md`，里面的事实同样要你自己再得一遍。

## 一、复审对象

相对 HEAD（`68d622f`）的未提交 diff。代码两个路径，都是测试文件：

- `tests/conftest.py`（加 `import pytest` 与文件末尾的 autouse fixture `_isolated_delta_log`，指纹 `c9fafb40…`——第 1 轮复审的就是这一版，返工没有动它）
- `tests/test_c003_short_strategy_filter.py`（指纹 `1c3c9d48…`，55 条变 57 条。相对 HEAD：导入里加 `import socket` 与 `from pathlib import Path`；导入之后加 autouse fixture `_no_network`；`TestRiskManagerStreamNoLeak` 之前依次是 `TestDeltaLogIsolation`（一条）、`TestNetworkGuard`（两条）。相对第 1 轮候选多出来的是 `_no_network`、`TestNetworkGuard`、`TestDeltaLogIsolation` 类说明里的后两句）

生产代码没有改（`tradingagents/` 下没有任何文件被改——请用 `git status` 核实）。文档：`docs/TASKS.md`（本卡的登记更正与复审记录、TEST-HYGIENE-001/002 的补记、改写过的 `TEST-HYGIENE-004`、新立的 `TEST-HYGIENE-005`、`UPSTREAM-1215-005` 的更正记录）、`docs/DEVLOG.md`（本卡条目，第 2 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/UPSTREAM-1215-006-20261217-003457/`（主会话的自述，不是证据；`task.md` 第 2 节是根因与写入方对照，第 3 节是两轮候选与验证，第 5 节是第 1 轮复审与返工；`round1/`、`round2/` 是两轮目标文件的副本；`proto/` 里是复现、写入方对照、变异的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-006:`。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **现象与根因**（第 1 轮复审核实过，请你自己再得一次）：`…::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 单独跑通过、和同文件其它用例一起跑失败，HEAD 上同样如此。污染源在磁盘上：`tradingagents/agents/utils/delta_check.py` 的 `DELTA_LOG_DIR` 是按包目录算出的绝对路径（线上 C-005 读的目录）；风控经理节点每次运行都做结论翻转检测并保存本次结论。同文件排在前面的 `TestRiskManagerShortFilter::test_risk_manager_filters_short_text` 对 002837.SZ 写了一份结论；后面那条用例同一只股票，`check_delta` 判成翻转，把带着“建议买入”的警告块追加进最终消息，第 697 行的断言就红。归类：测试没有隔离磁盘状态，不是过滤器缺陷。
2. **修法**：`tests/conftest.py` 的 autouse fixture 把 `DELTA_LOG_DIR` 指到每个用例自己的 `tmp_path / "delta_log"`。原有 54 条用例一条没改；`readiness_score.py` 与 `risk_manager.py` 没有动。
3. **第 1 轮的 P2 与返工**：主会话原先写“两个文件、来自两个测试文件”，不实。实际是三份文件、六个测试文件在写——`002837.SZ.json`（`tests/test_c003_short_strategy_filter.py`、`tests/test_f001_report_execution_fixes.py`、`tests/test_upstream_1215_002_truncated_plan_downgrade.py`）、`301200.SZ.json`（`tests/test_readiness_score.py`、`tests/test_trade_setup.py`）、`600584.SH.json`（`tests/test_g008_valuation_sanity.py`）。做法（`proto/writers-unpatched.txt`，原始输出 `proto/writers-unpatched.raw.txt`）：未打补丁的副本里清空 delta log，把提到 `create_risk_manager` 的 10 个测试文件（`grep -rlE "create_risk_manager" tests --include='*.py'`）每个单独跑一次，看目录里多出什么；没有写出的四个是 `test_g007_fund_lhb_provenance.py`、`test_price_intent_contract.py`、`test_trading_graph_multi_horizon.py`、`test_upstream_1215_003_stream_gap_flags.py`。返工把卡面登记、DEVLOG、`UPSTREAM-1215-005` 的卡都改成了这份清单。
4. **第 1 轮的 P3 之一（门禁没有离线）与返工**：c003 文件里加 autouse fixture `_no_network`，把 `socket.getaddrinfo`、`socket.create_connection`、`socket.socket.connect`、`socket.socket.connect_ex` 换成抛 `RuntimeError` 的函数；加 `TestNetworkGuard` 两条用例，用回环地址 `127.0.0.1:1` 自测这四个入口都被拦住。主会话在副本里的数字：整文件三次 4.3、1.4、1.4 秒（第 1 轮候选不带护栏时是 12.8、9.6、42.7 秒）。变异“护栏不再是 autouse”→ 整文件 9.5 秒、自测两条红；“护栏漏掉 `socket.connect`”→ 只有自测一条红、其余 56 条照过、整文件 1.5 秒。后一个结果主会话的解读（是解读，不是查实）：这个文件里现有的两条真实节点用例，请求在 `getaddrinfo` 或 `create_connection` 那一层就被拦住了，封到 socket 这一层是照 `tests/test_upstream_1215_003_stream_gap_flags.py` 里那个护栏的做法（那份说明写的是 httpx 带着本机代理变量时走 asyncio 的非阻塞 `connect`），在这个文件里只有自测用例走到它。你认为这条说明或这个解读不成立，就算发现。
5. **第 1 轮的 P3 之二（位置依赖没写明）与返工**：`TestDeltaLogIsolation` 的类说明加了两句——它必须排在 `TestRiskManagerShortFilter` 之后，挪到文件开头时在“目录经符号链接共用”的变异下它照样通过。复审员当时给的另一个方向是“改成自带前置写入的写法”，主会话没有选：那样隔离用例就要自己先写一份 002837.SZ 的结论，它就不再检验“用例开始时目录是空的”。变异“路径仍等于 `tmp_path/delta_log`、目录经符号链接共用”在原位置 2 条红（隔离用例死在第 3 条断言），把类挪到文件开头后只剩本卡那条红。
6. **相关 13 个测试文件**（第 1 轮复审指出“623 条”没有定义集合，返工后给了清单重跑）：凡提到 `create_risk_manager`、`managers.risk_manager`、`delta_check`、`DELTA_LOG_DIR` 或 `delta_log` 的测试文件（`grep -rlE 'create_risk_manager|managers\.risk_manager|delta_check|DELTA_LOG_DIR|delta_log' tests`），清单与结果在 `proto/related-13-files-r2.txt`：返工后的候选上 `2 failed, 1790 passed`，两条都是既有失败（`tests/test_decision_replay.py::TestReplay603256::test_semantics`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`），跑完前后副本里 delta log 的清单不变。
7. **全量**：返工后的候选没有重跑全量——它比第 1 轮候选多的只是同一个测试文件里的 2 条用例和一个禁网 fixture。第 1 轮候选的全量数字见第 1 轮报告（带补丁 22 条、HEAD 23 条，只差本卡这条）。你要不要自己跑一次返工后的全量，由你判断；要跑就在临时副本里、同一个日期内跑完。
8. **跨午夜多红 11 条**：第 1 轮复审没能复现主会话的归因，返工把 `TEST-HYGIENE-004` 的卡面改成“原因未查明”，实现要点改成先复现再定改法，DEVLOG 与运行档案里的同一处说法一并更正（`proto/full-suite-summary.txt` 末尾加了更正说明）。`TEST-HYGIENE-005` 是按第 1 轮报告“未覆盖”里的一条新立的 proposed 卡（带护栏的全量一趟拦下 636 次外连尝试）。
9. **不在本卡范围**：`tests/test_upstream_1215_003_stream_gap_flags.py` 自己的局部 fixture 与说明（现在与全局 fixture 重复）；包目录下 delta log 里已有的测试正文怎么清理待孟定；TEST-HYGIENE-001 要不要收窄待孟定；`.zcode/rules/tradingagents-development.md:104` 仍写副本全量会往 delta log 写 3 个 JSON（第 1 轮复审指出的，不在本卡允许修改的路径内，报孟）。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次，每次末行 `57 passed`
2. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"`，末行 `1 passed`
3. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestNetworkGuard"`，末行 `2 passed`
4. `scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py`（主会话在副本里是 1 failed, 67 passed——那 1 条是既有失败 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（UPSTREAM-1215-005 的事），不是这次改动造成的）
5. `git diff --check`
6. 两个文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 1 轮的三条发现是否真的收口**（这是本轮的重点）：
   - 文档：卡面登记、复审记录、DEVLOG 本卡条目、`task.md`、`UPSTREAM-1215-005` 的更正记录、`TEST-HYGIENE-001/002` 的补记——还有没有哪里把写入方说成两个文件、把 `600584.SH.json` 说成真实报告、把“623 条”当成数字引用、把跨午夜的 11 条归因到模块顶层取日期。写入方清单请你自己再得一次（方法见第二节第 3 点，或任何你认为可靠的方法），看主会话的六个文件、三份文件对不对——有没有漏掉的测试文件（包括不调用 `create_risk_manager`、但别的路径会走到 `save_conclusion` 的）。
   - 离线：返工后的候选在卡的门禁里是不是真的没有外连尝试——用你自己的护栏数一数（预期 0）；`_no_network` 封的四个入口是不是够——把这个文件里两条真实节点用例实际走的代码路径找出来（`risk_manager.py` 进 `readiness_score.py` 与 `trade_calendar.py`），看它们用的是哪个 HTTP 库、经不经本机代理、最后落在哪个 socket 入口上。`TestNetworkGuard` 的两条用例是否真的逐个入口都有区分力（只去掉四个入口之一，对应的自测是否变红）。
   - 位置依赖：类说明里写的那个情况（挪到文件开头后在“符号链接共用”的变异下隔离用例照样通过）是不是属实；选“写明原因”而不是“自带前置写入”这个处置，你若认为不该这样，就算发现。
2. **修法仍然成立**：把 fixture 去掉、去掉 `autouse=True`、改成会话级共用目录、指回包目录、路径仍等于 `tmp_path/delta_log` 但经符号链接共用——本卡那条与隔离用例是否变红；把 `_sanitize_short_selling_text` 改成原样返回，本卡那条是否变红。
3. **全局 fixture 的副作用**：有没有哪个用例原本依赖包目录下的真实 delta log 才通过、或原本在往那里写而现在悄悄不写了却没人发现。`tests/test_decision_replay.py` 读这个目录里的文件、自己拼路径——核实它没被 fixture 挡掉、也没往那里写。`tests/test_c005_delta_check.py` 逐条 patch 这个路径，与全局 fixture 的先后关系对不对。
4. **没有放宽断言**：原有 54 条用例的文本相对 HEAD 一条没改；没有 `xfail`、`skip`、改 pytest 配置或 `scripts/isolated_pytest.sh`；`TestDeltaLogIsolation` 那条用例的断言相对第 1 轮没有变。
5. **文档与数字**：54、55、57、三次、相关 13 个文件 1790 条、两次全量的数字，与你自己跑出来的、读到的对不对得上；`task.md` 第 5 节对第 1 轮报告的转述有没有走样。
6. **既有约束**：`tradingagents/`、`api/`、`scripts/`、`frontend/` 下没有任何文件被改；`tradingagents/prompts/`、当前运行的智谱配置、`.env*`、生产数据库没被碰；全程离线。
7. 三个视角再走一遍：实现者；用户操作（这张卡不改线上行为——确认 C-005 在线上读写的目录与路径没有被改动）；风控与数据真实性（第 1 点的写入方清单、第 3 点）。
8. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，这条要落实到探针的每一行**：凡是会走到 HTTP 的代码路径，探针里必须先把会发请求的客户端替换成假的，或者直接在脚本里替换 socket 的 `getaddrinfo`、`create_connection`、`connect`、`connect_ex`；**探针脚本的第一步是断言护栏已经生效**（检查这几个入口已不是原函数，并用回环地址自测），不成立就中止，不要依赖 `sitecustomize` 自动加载（Homebrew 的 Python 自带另一个 `sitecustomize`，可能先被加载）。不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里——不要用 `mkdir -p` 或 `tempfile.mkdtemp` 在它之外建目录或文件（第 1 轮复审员自己报告过几次这样的偏差）；跑完删掉。副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；探针进程开跑前断言 `tradingagents` 解析到副本，不要让真实仓库成为会写文件进程的工作目录。
- **在仓库工作树里不要跑任何测试**：工作树里现在是带补丁的版本，跑 c003 文件不往包目录下写，但别的文件会——HEAD 的代码一跑风控经理节点，就往包目录下线上 C-005 读的 `tradingagents/portfolio/analysis/delta_log/` 里写。那个目录里的任何文件不删、不改。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑，并且只在临时副本里跑；不碰任何数据库文件；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“不在本卡范围”的事项（第二节第 9 点），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 第 1 轮已经提过、返工没有改、主会话也没有承诺要改的事项，放在“未覆盖”里，不重复计成发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 01:45，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；其中前半句“004 的话，你再修一轮嘛”说的是 UPSTREAM-1208-004，与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。本轮是规则里“FAIL 后返工再复审，最多两轮”的第 2 轮。
