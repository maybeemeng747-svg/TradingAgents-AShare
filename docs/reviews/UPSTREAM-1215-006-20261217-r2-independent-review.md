PASS

## 门禁

全部在 `mktemp -d` 的临时副本里跑（rsync 工作树，不带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），用副本自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库 `.venv`。两个文件在副本里的指纹与工作树相同：`c9fafb40…`、`1c3c9d48…`。

1. `scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次 — 退出码 0 / 0 / 0；末行 `57 passed in 1.48s`、`57 passed in 1.41s`、`57 passed in 1.41s`。
2. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"` — 退出码 0；末行 `1 passed in 1.36s`。
3. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestNetworkGuard"` — 退出码 0；末行 `2 passed in 0.95s`。
4. `scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py` — 退出码 1；末行 `1 failed, 67 passed in 1.06s`；失败的是 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（`assert 163.61 == 180.0 ± 1.8e-04`）。
5. `git diff --check`（仓库工作树，只读）— 退出码 0，无输出。
6. `python -m py_compile tests/conftest.py` 与 `… tests/test_c003_short_strategy_filter.py`（`PYTHONPYCACHEPREFIX` 指向临时目录）— 退出码 0 / 0。

补充证据，同在副本、同在 2026-12-17 跑完。凡是可能走到 HTTP 的进程，我都加了一个审计钩子层的护栏插件 `-p ta_review_guard`：在 C 层拦 `socket.connect`、`socket.getaddrinfo`、`gethostbyname` 等，低于任何 Python 级替换；首步用回环地址自测，并断言 `tradingagents`、`api` 解析到副本。

7. 门禁是否离线：带护栏跑 c003 整文件 `57 passed in 2.41s`，护栏记录 0 次套接字事件、0 次 delta log 读写；邻居两文件同样 0 次网络事件、0 次写入、5 次读取（`test_decision_replay.py` 读五份样本）。
8. 真实节点用例走的路径：把 `_no_network` 的 `autouse` 去掉、只剩我的护栏，整文件 2 failed（两条自测）、55 passed，拦下 3 次尝试，全部是 `socket.getaddrinfo 127.0.0.1:7897`。库是 akshare 1.18.30 → `requests` 2.33.0 → `urllib3` 2.6.3；经本机代理（栈里有 `_prepare_proxy`）；最后落在 `urllib3/util/connection.py:60` 调 `socket.getaddrinfo`，没有一次走到 `socket.connect`。三条栈分别是 `risk_manager.py:692` → `readiness_score.py:185` → `stock_info_a_code_name`（两条用例各一次）和 `risk_manager.py:232` → `context_utils.py:131` → `trade_calendar.py:30` → `tool_trade_date_hist_sina`（一次，带 `lru_cache`）。文件里跑真实节点的用例正好这两条（`create_risk_manager(` 只有第 362、751 行两处）。
9. fixture 说明里关于 httpx 的说法：单独探针（同一条 URL、本机代理变量在）— `httpx.AsyncClient` 只落到 `socket.connect`，没有 `getaddrinfo` 事件；`httpx.Client` 落到 `socket.getaddrinfo`（经 `socket.create_connection`）。说明属实。
10. 相关 13 个测试文件（我自己按卡面 grep 得到同一份清单）在返工后的候选上 `2 failed, 1790 passed in 4.64s`；两条是 `TestReplay603256::test_semantics` 与 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，在 HEAD 测试代码上同样红。护栏记录 0 次写入，跑完前后副本 delta log 的 46 项清单、内容哈希、修改时间不变。
11. 根因复现（HEAD 的两个测试文件）：整文件 `1 failed, 53 passed`，红在 HEAD 第 697 行，日志有 `[C-005] delta_check: 002837.SZ 结论翻转`、`[C-003-R1] risk short_stream_filter applied`、`[D-002]`；只跑那一对 `1 failed, 1 passed`；颠倒顺序 `2 passed`；单跑（delta log 为基线状态）`1 passed`；去掉 `TestRiskManagerShortFilter` 后 `53 passed`；清空 delta log 后这一对照样 `1 failed, 1 passed`，跑完目录里只有 `002837.SZ.json`。
12. 写入方清单（我自己得的）：`save_conclusion` 在生产代码里只有 `risk_manager.py:491` 一处调用，节点只由 `create_risk_manager` 产生。在未打补丁的副本里清空 delta log，对 72 个测试文件（凡提到风控经理、图构建、`TestClient`、分析入口的，加上提到三只股票代码的；另补 `test_upstream081_timeout_recovery.py`，4145 条）跑一遍并记录每一次对 delta log 的写入：15 次写入全部带用例 id、全在 call 阶段，落在三份文件、六个测试文件 — `002837.SZ.json`（`test_c003_short_strategy_filter.py`、`test_f001_report_execution_fixes.py`、`test_upstream_1215_002_truncated_plan_downgrade.py`）、`301200.SZ.json`（`test_readiness_score.py`、`test_trade_setup.py`）、`600584.SH.json`（`test_g008_valuation_sanity.py`）。与主会话的清单一致，没有第七个。
13. 三份已有文件都是测试正文：`600584.SH.json` 461 字节、timestamp `2026-12-07T23:16:00`，开头与 `tests/test_g008_valuation_sanity.py:219` 相同；`002837.SZ.json` 开头“同意交易员方案。”与 `tests/test_upstream_1215_002_truncated_plan_downgrade.py:402` 相同；`301200.SZ.json` 开头与 `tests/test_trade_setup.py:947` 相同。用产品代码判方向：`301200.SZ.json` 是 bullish，另两份中性，与 DEVLOG 一致。
14. 变异（整文件，全部变红）：去掉 fixture、去掉 `autouse=True`、会话级共用目录、指回包目录 — 各 2 failed；路径仍等于 `tmp_path/delta_log` 但经符号链接共用 — 2 failed，隔离用例死在第 657 行（第 3 条断言）；同上并把 `TestDeltaLogIsolation` 挪到文件开头 — 隔离用例通过，`1 failed, 56 passed`，只剩本卡那条；属性名写错 — 57 errors；`_sanitize_short_selling_text` 原样返回 — 29 failed，含本卡那条；护栏不再是 autouse — 自测 2 条红；护栏漏掉 `connect` 或 `connect_ex` — 各只有自测 1 条红、56 passed，真实节点用例的 3 次尝试仍停在 `getaddrinfo`；护栏漏掉 `getaddrinfo` — 自测 1 条红。类说明里写的位置依赖属实。
15. 数字核对：HEAD 的 c003 文件收集 54 条，第 1 轮候选（档案 `round1/`）55 passed，返工后 57；三个 tf_obs 文件收集 81 条；相对 HEAD 的改动是纯新增（`18 0`、`63 0`），没有 skip、xfail 或 pytest 配置改动；`TestDeltaLogIsolation` 的断言相对第 1 轮没变；`.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（副本）— 退出码 0，372 张卡，无 blocking、无 metadata-invalid。
16. 范围：`git status` 只有四个已跟踪文件被改加未跟踪文档；`tradingagents/`、`api/`、`scripts/`、`frontend/`、`.zcode/` 无改动；HEAD 仍是 `68d622f`，暂存区为空；复审前后真实仓库 delta log 的 46 项清单、哈希、修改时间不变；`.env*` 与 `tradingagents/prompts/` 的修改时间都早于复审开始。

## 发现

- [P3] tests/test_c003_short_strategy_filter.py:679 — 自测对 `socket.create_connection` 这个入口没有区分力：把护栏第 43 行去掉后整文件仍是 `57 passed`，因为未替换的 `socket.create_connection` 内部先调被替换的 `socket.getaddrinfo`，抛的是同一句 `RuntimeError`；所以“两条用例自测四个入口都被拦住”对这一入口不成立（效果上仍被 `getaddrinfo` 拦住，另外三个入口各自去掉都变红）。证据：变异 `guard_miss_create_connection` → `57 passed in 1.47s`、护栏记录 0 次套接字事件；对照 `guard_miss_connect`、`guard_miss_connect_ex` → `1 failed, 56 passed`（第 671、673 行），`guard_miss_getaddrinfo` → `1 failed, 56 passed`（第 677 行）；verified
- [P3] tests/test_c003_short_strategy_filter.py:677 — 自测用的是 `socket.getaddrinfo("example.invalid", 443)`：护栏一旦失效，这一行会真的发一次 DNS 查询才变红；证据：变异 `guard_miss_getaddrinfo` 时我的审计层护栏拦下的正是来自该行的真实调用 `socket.getaddrinfo example.invalid:443`；换成回环字面量（如 `127.0.0.1`）可以在护栏失效时只变红、不出网；verified
- [P3] docs/TASKS.md:999 — 复审记录与 DEVLOG（docs/DEVLOG.md:12）写第 1 轮复审员“十个变异全部变红”，而那份报告第 8 项的表只列了九个（标题写“十个”是报告自身的不一致，这里照抄了标题）。证据：`docs/reviews/UPSTREAM-1215-006-20261217-r1-independent-review.md` 第 8 项表体九行：去掉 fixture、去掉 autouse、会话级共用目录、符号链接共用、同上并挪类、指回包目录、属性名写错、`_get_delta_log_path`、清洗函数原样返回；verified

## 未覆盖

- 没有跑全量。返工后的候选只比第 1 轮候选多同一个测试文件里的两条用例和一个文件内 fixture，`tests/conftest.py` 与第 1 轮逐字节相同，所以“全量 22 条、跑完 delta log 不变”仍是第 1 轮报告与主会话的数字，我只核对了算术（24 减护栏造成的 2 条等于 22）。写入方清单是用 72 个文件的子集加静态调用关系得出的，不是全量；与两份 HEAD 全量“只改写这三份”的自述一致，但我没有复现那两次。
- 函数级 autouse fixture 覆盖不到模块级、类级、会话级 fixture、收集期代码和测试起的子进程（第 1 轮已指出，返工未改）。这次的 15 次写入都带用例 id、全在 call 阶段，但有用例钉住。
- 隔离之后套件里不再有经风控经理节点走“结论翻转加门禁未通过”的用例（第 1 轮已指出，返工未改）；`test_decision_semantics.py`、`test_readiness_score.py` 只覆盖下游对 C-005 块的处理。
- 主会话列为不在本卡范围、我核实仍成立的：`.zcode/rules/tradingagents-development.md:104` 仍写副本全量会往 delta log 写 3 个 JSON；`tests/test_upstream_1215_003_stream_gap_flags.py` 的局部 fixture 与全局 fixture 重复；包目录下三份测试正文的清理与 TEST-HYGIENE-001 要不要收窄待孟定。
- 供 TEST-HYGIENE-005 参考（不计发现）：卡面写“已核实的来源只有一类”，我这趟在未打补丁的副本里还看到别的来源，全部经 `127.0.0.1:7897`、都被拦下 — `test_hk001_market_boundary.py` 33 次（数据采集器的 `get_ratings` → akshare 评级接口），`api/main.py:1140 _load_cn_stock_map` 取上市列表：`test_api_smoke.py` 4 次、`test_portfolio_import.py` 2 次、`test_track009_holdings_import.py` 2 次、`test_price_intent_contract.py` 1 次。
- 授权是主会话的转述，我无法核实；新立的 TEST-HYGIENE-004、005 是 proposed、不可领取（dry-run 的可领取清单里没有）。
- 没有搜索备份里 `600584.SH.json` 的原始版本；卡面“无法恢复”的理由只是 git 忽略、没有历史。
- 六条按卡面原样的门禁命令没带我的插件（第 1 至 4 项）；离线结论来自带插件的对照运行（第 7 项）。前端没有运行；本卡不改线上行为，`delta_check.py` 未改，C-005 线上读写的目录与路径不变。

## 过程说明

- 两次把临时文件写到了 mktemp 目录之外：一次在 `/tmp` 下建了两个清单文件（算子集时），一次建了 `/tmp/.x`（数文件时），都是当即删除。违反了“临时文件只放在 mktemp 目录里”。
- `scripts/isolated_pytest.sh` 自己把运行根固定在 `/tmp/ta-isolated.XXXXXX`，由脚本退出时删除；我跑前跑后该目录数量都是 11，没有留下我的。
- 一次序列失误：先在副本里跑了几趟 HEAD 的整文件再单跑本卡那条，读到前几趟留下的结论而失败；恢复 delta log 到基线后重跑是 `1 passed`。上面第 11 项写的是干净状态的结果。这恰好也说明在 HEAD 上单跑能否通过取决于包目录里 `002837.SZ.json` 当时的内容。
- 没有读 `.env` 内容（只看了文件修改时间），没有碰数据库、launchd、git 写操作，没有调用模型；所有临时目录已删除。