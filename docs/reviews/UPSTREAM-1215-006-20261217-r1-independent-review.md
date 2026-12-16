FAIL

## 门禁

全部在 `mktemp -d` 的临时副本里跑。`copy-patched` 是工作树的 rsync 副本（两个测试文件 sha256 与工作树相同：`c9fafb40…`、`f32369ff…`），用副本自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库 `.venv`。比卡面命令多一个我自己的护栏插件 `-p ta_review_netguard`：进程内禁网、禁写真实仓库与知识库、开跑前断言 `tradingagents` 解析到副本，首步用回环地址自测。原因是下面第二条发现：按原样跑门禁会出网。

1. `scripts/isolated_pytest.sh tests/test_c003_short_strategy_filter.py` 连跑三次 — 退出码 0 / 0 / 0；末行 `55 passed in 1.68s`、`55 passed in 1.46s`、`55 passed in 1.46s`。
2. `scripts/isolated_pytest.sh "tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker"` — 退出码 0；末行 `1 passed in 1.42s`。
3. `scripts/isolated_pytest.sh tests/test_c005_delta_check.py tests/test_decision_replay.py` — 退出码 1；末行 `1 failed, 67 passed in 1.16s`；失败的是 `tests/test_decision_replay.py::TestReplay603256::test_semantics`（`assert 163.61 == 180.0 ± 1.8e-04`），与派发说明一致。
4. `git diff --check`（仓库工作树，只读）— 退出码 0，无输出。
5. `python -m py_compile tests/conftest.py` 与 `… tests/test_c003_short_strategy_filter.py`（`PYTHONPYCACHEPREFIX` 指向临时目录，不往工作树写 pyc）— 退出码 0 / 0。

补充证据，同在副本、同在 2026-12-17 跑完：

6. 根因复现（`copy-head`，只把两个测试文件换回 HEAD blob）：
   - 整文件 `1 failed, 53 passed`，失败在 HEAD 第 697 行 `assert "建议买入" not in tracker.messages[-1]`。
   - 只跑 `TestRiskManagerShortFilter` 加 `TestRiskManagerStreamNoLeak`：`1 failed, 1 passed`；单跑 `1 passed`；反过来先跑后一条 `2 passed`。
   - 整文件去掉 `TestRiskManagerShortFilter`：`53 passed`，同文件没有别的前序用例能让它红。
   - 清空 delta log 后：这一对 `1 failed, 1 passed`，整文件 `1 failed, 53 passed`，跑完目录里只有 `002837.SZ.json`。
   - 日志同时有 `[C-003-R1] risk short_stream_filter applied`、`[C-005] delta_check: 002837.SZ 结论翻转`、`[D-002] …入场门禁买入动作已降级为「等待基本面证据复核」`。
   - 探针跑两次节点（同一只股票、第二次翻转）：最终消息里“建议买入”只出现 1 次，在 C-005 块的“本版结论”里；可见正文没有；“做空”和"short"都没有。
7. 全量（`tests/ -q --tb=line -p no:cacheprovider`）：
   - 带补丁 `24 failed, 15692 passed, 21 skipped, 238 warnings in 413.93s`；HEAD `25 failed, 15690 passed, 21 skipped, 238 warnings in 317.34s`。
   - 两者只差本卡这一条。多出的 2 条是 `test_upstream_1215_002_truncated_plan_downgrade.py` 与 `test_upstream_1215_003_stream_gap_flags.py` 各一条 `TestNetworkGuard::test_name_resolution_and_create_connection_are_stopped`：我的护栏先替换了 `socket.create_connection`，它们的断言比对的是自家文案。与本卡无关。
   - 去掉这 2 条：带补丁 22 条，与主会话清单逐条相同；HEAD 23 条，与主会话基线逐条相同。
   - 带补丁全量跑完，副本里包目录下 delta log 的 46 项清单与修改时间不变。HEAD 全量跑完改写了 3 个文件：`002837.SZ.json`、`301200.SZ.json`、`600584.SH.json`。
8. 变异（整文件，十个全部被杀死）：

   | 变异 | 结果 |
   |---|---|
   | 去掉 fixture | 2 failed |
   | 去掉 `autouse=True` | 2 failed |
   | 改成会话级共用目录 | 2 failed |
   | 路径仍等于 `tmp_path/"delta_log"`、目录经符号链接共用 | 2 failed，隔离用例死在第 3 条断言 |
   | 同上并把 `TestDeltaLogIsolation` 挪到文件开头 | 1 failed，隔离用例通过 |
   | 指回包目录 | 2 failed |
   | 属性名写错 | 55 errors |
   | `_get_delta_log_path` 改用导入时记下的路径 | 2 failed |
   | `_sanitize_short_selling_text` 原样返回 | 29 failed，含本卡那条 |

9. `.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md` — 退出码 0，无 blocking、无 metadata-invalid。
10. 原有 54 条用例文本：工作树文件去掉新增的 1 行导入与 20 行类之后，与 HEAD blob 逐字节相同（`3d590ab1…`）。没有 xfail、skip 或 pytest 配置改动。`tradingagents/`、`api/`、`scripts/`、`frontend/` 无改动；自 00:30 起被改的非 docs 文件只有两个测试文件。

对派发说明第二节七条结论的核对：

1. 现象：成立。
2. 根因：成立。
3. 归类：成立，做空清洗在两种顺序下都生效。
4. 修法：成立。
5. 顺带堵住：机制成立，清单不成立，见第一条发现。
6. 不在本卡范围的三项：处置成立，见下面单独一节。
7. 跨午夜多红 11 条：静态数字成立（模块顶层取 `TODAY` 的文件 11 个，即 3 加 8；三个文件共 81 条，同日全过）。归因我没能复现，见“未覆盖”。

## 发现

- [P2] docs/TASKS.md:997 — 登记写“把测试正文写进线上 C-005 读的那两个文件（002837.SZ.json、301200.SZ.json，来自 test_upstream_1215_002… 与 test_trade_setup.py）”，docs/DEVLOG.md:9 与 :10 同样写“那两个文件”“两份测试正文”，实际是三份、六个测试文件在写；少算的 600584.SH.json 也是测试正文，而且是 tests/test_decision_replay.py 回放的五份“真实样本”之一（TestReplay600584 现在回放的是测试输出）。证据：真实文件 461 字节、timestamp 2026-12-07T23:16:00，conclusion 以“建议持有。假设约25.30元”开头，与 tests/test_g008_valuation_sanity.py:219 的假 LLM 输出逐字相同；不带补丁的副本里单跑该文件，600584.SH.json 被改写，除 timestamp 外与真实文件逐字段相同；逐文件对照，写这个目录的还有 test_readiness_score.py（301200.SZ）、test_f001_report_execution_fixes.py（002837.SZ）和 c003 文件本身；HEAD 副本全量跑完改写的正是这三个文件，带补丁副本全量跑完该目录不变；孟要定的清理范围和 UPSTREAM-1215-005“从当前的 delta_log 复制样本冻结”都会按这份不完整的清单做；verified
- [P3] tests/test_c003_short_strategy_filter.py:343 — 本卡的门禁没有离线：这一条和第 710 行那条用例跑真实风控经理节点，每趟向外发起 3 次请求，经本机代理 127.0.0.1:7897，异常被 except 吞掉；结果与联网与否无关，但测试并不封闭。证据：risk_manager.py:692 进 readiness_score.py:185 取 akshare 上市列表，risk_manager.py:232 进 trade_calendar.py:30 取新浪交易日历；带护栏的副本里整文件连跑四趟，每趟拦截记录都是 3 条；拦下后仍是 55 passed；1215-003 的测试文件已给自己加了禁网 fixture（第 77 至 95 行），c003 没有；verified
- [P3] tests/test_c003_short_strategy_filter.py:620 — TestDeltaLogIsolation 的第 3 条断言（`load_last_conclusion` 为 None）只有排在 TestRiskManagerShortFilter 之后才抓得住“所有用例共用一个目录”，这个位置依赖没有写进注释。证据：把 fixture 改成经符号链接共用会话级目录（路径仍等于 `tmp_path/"delta_log"`），原位置 2 failed，把类挪到文件开头后隔离用例通过、只剩 1 failed；建议注明必须排在其后，或改成自带前置写入的写法；verified

## 不在本卡范围的事项（核实结果，不计发现）

- 1215-003 测试文件的局部 fixture 与 docstring 仍与全局 fixture 重复（tests/test_upstream_1215_003_stream_gap_flags.py:97-105），无害，处置成立。
- 包目录下已有测试正文的清理待孟定，处置本身成立，但清单见第一条发现。供决策参考的事实：`301200.SZ.json` 存的结论方向判为 bullish（timestamp 2026-12-16T22:15:05），在 2026-12-19 22:15 之前线上分析 301200.SZ 若结论偏空，会被判成翻转并引用这段测试正文；另两份方向是中性，不触发。
- TEST-HYGIENE-001 要不要收窄待孟定，成立；“写 3 个 JSON”这一项在带补丁的全量里确实消失。
- C-005 警告块引用降级前的结论原文是既有设计：前端把它归入诊断区，signal_processing 剔除 C-005 行。本卡隔离之后，套件里不再有“翻转加门禁未通过”这条路径的用例。

## 过程说明（复审员自身偏差，如实记录）

- 开头用 `mkdir -p` 建过 `/tmp/ta-review-006/` 和 `/tmp/ta-review-006-root.txt`，不到一分钟，内容已挪进 mktemp 目录并删除。这违反了“探针只用 mktemp -d”。
- 有一次预检命令括号放错位置，Python 进程的工作目录是真实仓库；它只导入包，没有跑测试。护栏在该进程里是开着的：拦截记录 0 次真实出网、0 次写入。随后比对真实 delta log 的清单与 sha256、`git status`、自 00:41 起被改的非 docs 文件数（0），均无变化。
- 我的工具出过几次错：护栏第一版有重入死锁（一个自检进程挂住，已 kill）；两个自检或探针脚本因我写错而中途报错，改正后重跑；一次参数没拆分、一次用 python 执行 shell 脚本，均即时改正。都在副本或 mktemp 目录里。
- 一个探针用 `tempfile.mkdtemp` 在系统临时目录下建过一个 `probe-delta-log-*` 目录，不在我的 mktemp 根下，已删除。
- 所有临时目录已删除。`/tmp` 下 12-14 至 12-16 的 `ta-review-*`、`ta-isolated.*` 不是我的，没动。
- 没有读 `.env`，没有碰数据库、launchd、git 写操作，没有调用模型。

## 未覆盖

- 授权：孟的原话是主会话转述，我无法核实。
- TEST-HYGIENE-004 的归因没能复现。把收集阶段的时钟拨到 2026-12-16T23:58、执行留在 12-17：三个文件单跑 81 条全过（确认它们的 `TODAY` 已变成 2026-12-16）。全量同样拨钟的那次，tf_obs 失败 0 条，但那次拨钟连带造成 122 failed、89 errors，不是干净的模拟。那 11 条变红另有条件，我没有找到；“模块顶层取当天日期所致”目前是推断。
- 主会话自述的“13 个测试文件、623 条相关回归”无法复核，集合没有定义。按 grep：调用 `create_risk_manager` 的测试文件 7 个，提到 risk_manager 的 15 个，提到风控经理或 delta log 的 18 个。
- 主会话的基线在 HEAD `ff7c8f0`；我的对照是自己跑的 HEAD `68d622f`。
- 我的护栏只管进程内。测试起的子进程只靠 `PYTHONPATH` 指向副本和次级 sitecustomize，`python -I` 或 `-S` 的子进程不覆盖；C 层 socket（如 curl_cffi）不在护栏内。我没有证据表明发生过这类访问，但排除不了。
- 不受护栏的全量会真的出网：我的两次全量各拦下 636 次尝试（635 次经代理 127.0.0.1:7897，1 次 localhost:6379），对真实仓库与知识库的写入 0 次。这是套件层面的既有问题。
- 函数级 autouse fixture 覆盖不到模块级、类级、会话级 fixture 和收集期代码。这次全量跑完包目录下 delta log 没变，说明当前套件里没有这样的写入，但没有用例钉住。
- 规则文档 `.zcode/rules/tradingagents-development.md:104` 仍写副本全量会往 delta log 写 3 个 JSON，带补丁后已不成立；它不在本卡允许修改的路径内。
- 没有搜索 Time Machine 或其它备份里 `600584.SH.json` 的原始版本；delta log 被 git 忽略，没有历史。
- 前端没有运行；本卡不改线上行为，C-005 线上读写的目录与路径没有变。