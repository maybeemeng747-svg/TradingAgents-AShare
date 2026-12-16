# UPSTREAM-1215-006 运行档案（做空措辞过滤用例的执行顺序污染：C-005 delta log 的测试隔离）

## 1. 领卡（2026-12-17 00:35）

- 授权：孟 2026-12-15 18:4x 听完解释后说“立卡是可以的”（当天立卡，从 TEST-HYGIENE-002 拆出）；孟 2026-12-16 19:1x 说“……然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”UPSTREAM-1215-004 入库（`3d0a65f`、`68d622f`）之后按队列领这张。全程在 14:00–18:00 之外；不 push。
- `claim --run-dir` 选中本卡（pick order 第一张），`write-status` 记为 `in_progress — 2026-12-17 00:35 领卡（孟让连续领卡到 12-17 09:00）`（先在临时副本上试跑，只改这一行）。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `68d622f`。

## 2. 根因与归类（主会话的只读核实与副本复现，2026-12-16 晚至 12-17 凌晨；主会话的自述，不是证据）

- **现象**：`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 单独跑通过，和同文件其它用例一起跑失败（整文件 54 条里这 1 条）；HEAD 的代码上同样如此，从 2026-12-07 的全量清点起在既有失败里（TEST-HYGIENE-002）。
- **最小前序集合**（二分）：同文件里排在前面的 `TestRiskManagerShortFilter::test_risk_manager_filters_short_text` 一条就够。在仓库外副本里用 HEAD 的代码（`proto/repro-head-*.txt`）：整文件 `1 failed, 53 passed`；只跑 `-k TestRiskManager`（按文件顺序正好是这一对）`1 failed, 1 passed`；只跑 `-k TestRiskManagerStreamNoLeak` `1 passed`。失败的那次日志里有 `[C-005] delta_check: 002837.SZ 结论翻转, possible_noise=True`，单跑的那次没有。
- **没还原的那一处状态**：磁盘上的文件。`tradingagents/agents/utils/delta_check.py` 的 `DELTA_LOG_DIR` 是按包目录算出的绝对路径（`tradingagents/portfolio/analysis/delta_log/`，线上 C-005 读的目录）；风控经理节点每次运行都在 `tradingagents/agents/managers/risk_manager.py` 里 `check_delta`，翻转时把 `format_delta_warning` 的结果追加到 `final_response`，然后 `save_conclusion`。前一条用例的 `company_of_interest` 也是 002837.SZ，它把结论写进 `delta_log/002837.SZ.json`；后一条用例同一只股票，`check_delta` 读到它，判成 72 小时内翻转，把 `[C-005] 同股票结论翻转警告` 追加进最终消息。警告块里带着结论原文的摘要，其中有“建议买入”；正文里的“建议买入”已被强动作降级换成“等待基本面证据复核”（日志里的 `[D-002] sanitize_forbidden_strong_actions`），只有警告块里还留着它，第 697 行 `assert "建议买入" not in tracker.messages[-1]` 就红。
- **不依赖仓库里已有的文件**：把副本里的 delta log 清空后只跑这一对，第二条照样红（`proto/repro-head-pair-empty-log.txt`）；这一对跑完后目录里新增的只有 `002837.SZ.json`。整文件跑完前后，目录里变的只有这一个文件（`proto/repro-listing-before.txt`、`proto/repro-listing-after.txt`）。
- **归类**：测试没有隔离磁盘状态，不是过滤器缺陷——风控经理的清洗在两种顺序下都生效（日志 `[C-003-R1] risk short_stream_filter applied`），红的是追加进来的 C-005 警告文案。`readiness_score.py` 与 `risk_manager.py` 没有改。
- **还有谁在往这个目录写**（2026-12-17 01:33 补，第 1 轮复审后；`proto/writers-unpatched.txt`，原始输出 `proto/writers-unpatched.raw.txt`）：在未打补丁的副本里清空 delta log、把提到 `create_risk_manager` 的 10 个测试文件（`grep -rlE "create_risk_manager" tests --include='*.py'`；第 1 轮复审员按它自己的模式数出 7 个）每个单独跑一次，看目录里多出什么。写出文件的是六个：`tests/test_c003_short_strategy_filter.py`、`tests/test_f001_report_execution_fixes.py`、`tests/test_upstream_1215_002_truncated_plan_downgrade.py` 写 `002837.SZ.json`；`tests/test_readiness_score.py`、`tests/test_trade_setup.py` 写 `301200.SZ.json`；`tests/test_g008_valuation_sanity.py` 写 `600584.SH.json`。没有写出的四个是 `test_g007_fund_lhb_provenance.py`、`test_price_intent_contract.py`、`test_trading_graph_multi_horizon.py`、`test_upstream_1215_003_stream_gap_flags.py`（最后一个文件里有自己的局部隔离 fixture）。三份文件、六个测试文件。主会话在第 1 轮复审前写的“两个文件、来自两个测试文件”不实，已在卡面与 DEVLOG 里更正。其中 `600584.SH.json` 是测试文本（复审员核实：与 `tests/test_g008_valuation_sanity.py:219` 的假 LLM 输出逐字相同），是 `tests/test_decision_replay.py` 回放的五份样本之一——更正记录补在 UPSTREAM-1215-005 的卡上。

## 3. 修法与原型验证（主会话，仓库外副本；主会话的自述，不是证据）

### 3.1 第 1 轮候选（00:35 定稿）

- `tests/conftest.py`：加 `import pytest` 与文件末尾的 autouse fixture `_isolated_delta_log`，把 `tradingagents.agents.utils.delta_check.DELTA_LOG_DIR` 指到每个用例自己的 `tmp_path / "delta_log"`。`_get_delta_log_path`、`_ensure_delta_log_dir` 每次调用时读模块里的这个值，所以改属性就够；`tests/test_c005_delta_check.py` 已有逐条 patch 这个属性的先例。
- `tests/test_c003_short_strategy_filter.py`：在 `class TestRiskManagerStreamNoLeak:` 之前加 `class TestDeltaLogIsolation`，一条用例 `test_each_test_gets_its_own_delta_log_outside_the_repo`：(1) 路径等于本用例的 `tmp_path / "delta_log"`；(2) 它不在仓库目录之内；(3) 开始时没有 002837.SZ 的上一版结论；(4) 保存之后文件落在临时目录里。它排在 `TestRiskManagerShortFilter` 之后——那个用例刚对 002837.SZ 存过结论，所以“开始时没有上一版结论”这一条能抓住“所有用例共用一个目录”的写法。原有 54 条用例一条没改。
- 目标文件：`round1/`（`conftest.py.txt` 指纹 `c9fafb40…`、`test_c003_short_strategy_filter.py.txt` 指纹 `f32369ff…`），由 `proto/patch_proto_r1.py.txt` 对 HEAD 的两个文件做整段替换得到（每处断言旧文恰好出现一次）。
- 验证（副本）：
  - 卡的门禁 `tests/test_c003_short_strategy_filter.py` 整文件连跑三次，每次 `55 passed`；单跑那条 `1 passed`（`proto/gate-copy-r1.txt`）。
  - 邻居 `tests/test_c005_delta_check.py`、`tests/test_decision_replay.py`：`1 failed, 67 passed`——那 1 条是 `tests/test_decision_replay.py::TestReplay603256::test_semantics`，基线里就是红的（UPSTREAM-1215-005 的事，`proto/neighbors-copy-r1.txt`）。
  - 变异（`proto/mutation-r1.txt`，`proto/mutate_r1.py.txt`）：6 个全部变红——去掉 fixture、去掉 `autouse=True`、所有用例共用一个目录、把 delta log 指到仓库之内（这四个都是新增的隔离用例与本卡那条用例各红一次）；改错属性名（55 条全部在 setup 阶段报错）；把 `_sanitize_short_selling_text` 改成原样返回（29 条变红，含本卡这条——隔离之后这个文件仍然守得住清洗函数）。
  - 全量（`proto/full-suite-summary.txt`）：带补丁、在含 UPSTREAM-1215-004 第 2 轮候选的工作树副本上跑，`22 failed, 15694 passed, 21 skipped`，失败集合正好是基线的 23 条去掉本卡这一条，没有新增；改动前的基线是 HEAD `ff7c8f0` 时的 23 条（`docs/task_runs/UPSTREAM-1215-003-20261215-190318/proto/full-suite.txt`）。全量跑完前后副本里 delta log 的清单与修改时间相同（`proto/full-listing-before.txt`、`proto/full-listing-after.txt`）。
- 复现与验证用的副本取自 HEAD `8892d10` 加 UPSTREAM-1215-004 第 2 轮候选时的工作树（与本卡无关的文件）。领卡后在 HEAD `68d622f` 的干净副本上重新生成了 `round1/` 的两个文件，与验证时的副本逐字节相同。

### 3.2 返工后的候选（第 2 轮，01:29 定稿；见第 5 节）

- `tests/conftest.py` 不变（与 `round1/` 逐字节相同）。
- `tests/test_c003_short_strategy_filter.py` 在第 1 轮候选上多三处：
  - autouse fixture `_no_network`：封住 `socket.getaddrinfo`、`socket.create_connection`、`socket.socket.connect`、`socket.socket.connect_ex`。带本机代理变量时 httpx 走 asyncio 的非阻塞 `socket.connect`，不经 `getaddrinfo` 与 `create_connection`，所以要封到 socket 这一层。
  - `class TestNetworkGuard`：两条用例，用回环地址 `127.0.0.1:1` 自测——`connect` 与 `connect_ex` 被拦；`getaddrinfo` 与 `create_connection` 被拦。放在 `TestRiskManagerStreamNoLeak` 之前。
  - `TestDeltaLogIsolation` 的类说明加两句：它必须排在 `TestRiskManagerShortFilter` 之后；挪到文件开头时，在“目录经符号链接共用”的变异下它照样通过。
- 目标文件：`round2/`（`conftest.py.txt` 指纹 `c9fafb40…`、`test_c003_short_strategy_filter.py.txt` 指纹 `1c3c9d48…`），由 `proto/patch_proto_r2.py.txt` 对 HEAD 的文件做整段替换得到（每处断言旧文恰好出现一次）。
- 验证（副本，HEAD `68d622f` 的干净副本加第 2 轮候选；`proto/gate-copy-r2.txt`）：
  - 卡的门禁整文件连跑三次，每次 `57 passed`（第 1 轮候选的 `55` 加 2 条护栏自测；三次是 4.3、1.4、1.4 秒，第 1 轮候选不带护栏时是 12.8、9.6、42.7 秒，差的是等网络的时间）；单跑本卡那条 `1 passed`、隔离用例 `1 passed`、护栏自测 `2 passed`。
  - 邻居 `tests/test_c005_delta_check.py`、`tests/test_decision_replay.py`：`1 failed, 67 passed`，同上。
  - 变异（`proto/mutation-r2.txt`，`proto/mutate_r2.py.txt`）：10 个全部变红。第 1 轮候选上的 6 个照旧；另加 4 个——护栏不再是 autouse（自测 2 条红，整文件 9.5 秒）、护栏漏掉 `socket.connect`（自测 1 条红）、路径仍等于 `tmp_path/delta_log` 但目录经符号链接共用（原位置 2 条红，隔离用例死在第 3 条断言）、同上并把 `TestDeltaLogIsolation` 挪到文件开头（隔离用例通过，本卡那条红；这就是类说明里写的那个情况）。
  - 相关 13 个测试文件（凡提到 `create_risk_manager`、`managers.risk_manager`、`delta_check`、`DELTA_LOG_DIR` 或 `delta_log` 的；清单与结果在 `proto/related-13-files-r2.txt`）：`2 failed, 1790 passed`，两条都是既有失败（`tests/test_decision_replay.py::TestReplay603256::test_semantics`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`）；跑完前后副本里 delta log 的清单不变（`proto/rel-listing-before.txt`、`proto/rel-listing-after.txt`）。第 1 轮复审前本文写的“623 条相关回归”没有定义集合，已换成这一组。
  - 全量没有在第 2 轮候选上重跑：它比第 1 轮候选多的只是同一个测试文件里的 2 条用例和一个禁网 fixture，整文件 57 条全过。

### 3.3 跨午夜多红 11 条（与本卡无关）

- 全量的第一次（2026-12-16 23:58 开始）跑过了午夜，比基线多红 11 条，全部在 `tests/test_tf_obs_002/003/004_*.py`。单独跑这三个文件，不带补丁与带补丁的副本都是 81 passed（`proto/tf_obs-*-after-midnight.txt`）；同一天内跑完的两次全量里它们也全过。
- 原因没有查明。主会话原先写的归因是“这三个文件在模块顶层取 `TODAY`，收集在 12-16、执行已到 12-17”；第 1 轮复审员把收集阶段的时钟拨到 2026-12-16T23:58、执行留在 12-17，三个文件单跑 81 条全过（确认它们的 `TODAY` 已变成 12-16），没能复现；全量同样拨钟的那次连带造成 122 failed、89 errors，不是干净的模拟。另立 proposed 卡 `TEST-HYGIENE-004`，卡面写明“原因未查明”。

## 4. 实现工落地（00:38 至 00:40）与派复审前的核对（主会话）

- 实现工（`SendMessage` 接前几张卡那位）按 `worker-brief-r1.md` 两次 `cp` 整体替换，返回 PASS：三次门禁末行都是 `55 passed`、单跑 `1 passed`、邻居 `1 failed, 67 passed`（那条是既有的 `tests/test_decision_replay.py::TestReplay603256::test_semantics`），delta log 前后清单无差别。
- 主会话核对（00:40）：HEAD 仍是 `68d622f`、暂存区为空、`docs/` 之外只有两个路径（都是 ` M`）、两个文件的指纹与 `round1/target-sha256.txt` 相同（`c9fafb40…`、`f32369ff…`）、受保护文件前后一致（`protected-after-worker-r1.txt`）。
- 工作树里卡的门禁（`proto/worktree-gate-r1.txt`）：整文件连跑三次每次 `55 passed`，单跑 `1 passed`，邻居 `1 failed, 67 passed`；`git diff --check` 无输出，两个文件 `py_compile` 通过。门禁前后包目录下 delta log 的清单与修改时间相同——修好之后在工作树里跑这个文件不再往那里写（修好之前会，所以复现与“去掉修复”的实验都只在副本里做）。
- 范围指纹 `scope-before-review-r1.txt`（DIGEST `eecc62d1…`）。派复审时本机时间 00:41，后端没有已建立的连接。

## 5. 第 1 轮独立复审与返工

- 报告 `docs/reviews/UPSTREAM-1215-006-20261217-r1-independent-review.md`（00:41 至 01:28），解析器原文 `FAIL P0=0 P1=0 P2=1 P3=2`。复审返回后主会话核对（01:28）：HEAD 仍是 `68d622f`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r1.txt`）、受保护文件与 `git status` 前后相同（`protected-after-review-r1.txt`、`status-after-review-r1.txt`）。
- 发现：
  1. P2，`docs/TASKS.md:997` 与 `docs/DEVLOG.md`：登记写“两个文件、来自两个测试文件”，实际是三份、六个测试文件在写；少算的 `600584.SH.json` 也是测试文本，而且是回放样本之一。孟要定的清理范围和 UPSTREAM-1215-005 都会按这份不完整的清单做。
  2. P3，`tests/test_c003_short_strategy_filter.py:343`：本卡的门禁没有离线——跑真实风控经理节点的两条用例每趟经本机代理向外发 3 次请求（`risk_manager.py:692` 进 `readiness_score.py:185` 取上市列表，`risk_manager.py:232` 进 `trade_calendar.py:30` 取交易日历），异常被吞掉；结果与联网与否无关，但测试不封闭。
  3. P3，`tests/test_c003_short_strategy_filter.py:620`：`TestDeltaLogIsolation` 第 3 条断言只有排在 `TestRiskManagerShortFilter` 之后才抓得住“所有用例共用一个目录”，位置依赖没有写进说明。
- 复审员在“未覆盖”里指出的、不计发现：`TEST-HYGIENE-004` 的归因没能复现；“13 个测试文件、623 条”无法复核；不受护栏的全量会真的出网（两次各拦下 636 次尝试：635 次经代理 `127.0.0.1:7897`、1 次 `localhost:6379`）；函数级 autouse fixture 覆盖不到模块级、类级、会话级 fixture 与收集期代码（这次全量跑完包目录下 delta log 没变，说明当前套件里没有这样的写入，但没有用例钉住）；`.zcode/rules/tradingagents-development.md:104` 仍写副本全量会往 delta log 写 3 个 JSON（不在本卡允许修改的路径内，报孟）。
- 复审员自己报告的过程偏差（不涉及网络、密钥、数据库与 git 写操作）：见报告“过程说明”一节与 DEVLOG 本卡条目。
- 返工（规则允许的第 1 轮修复；修复后重新派复审是第 2 轮，也是最后一线）：
  - 文档：卡面登记、复审记录，`TEST-HYGIENE-002` 的补记，`TEST-HYGIENE-004` 改成“原因未查明”，新立 `TEST-HYGIENE-005`，UPSTREAM-1215-005 补更正记录；DEVLOG 本卡条目；本文第 2、3 节。
  - 代码：`tests/test_c003_short_strategy_filter.py` 加禁网 fixture、两条自测用例、位置依赖的说明（第 3.2 节）。`tests/conftest.py` 不变。
- 主会话对第 2 条的处置选择：复审员给的两个方向是“注明必须排在其后”或“改成自带前置写入的写法”。选了前者——后者要让隔离用例自己先写一份 002837.SZ 的结论，那样它就不再检验“用例开始时目录是空的”；类说明里把原因写明，变异 M10 记录了挪位置之后的后果。
- 返工后的实现工落地、守卫与派第 2 轮复审前的核对：见第 6 节。

## 6. 返工后的实现工落地、守卫与派第 2 轮复审前的核对（主会话）

- 实现工（同一位，`SendMessage`）按 `worker-brief-r2.md` 一次 `cp` 整体替换 `tests/test_c003_short_strategy_filter.py`，`tests/conftest.py` 不动，返回 PASS：三次门禁末行都是 `57 passed`、单跑 `1 passed`、护栏自测 `2 passed`、邻居 `1 failed, 67 passed`，delta log 前后清单无差别。
- 主会话核对（01:43）：HEAD 仍是 `68d622f`、暂存区为空、两个文件的指纹与 `round2/target-sha256.txt` 相同（`c9fafb40…`、`1c3c9d48…`）、受保护文件与 `git status` 前后相同（`protected-after-worker-r2.txt`、`status-after-worker-r2.txt`）、包目录下 delta log 的清单不变。
- 工作树里卡的门禁（`proto/worktree-gate-r2.txt`）：整文件连跑三次每次 `57 passed`，单跑 `1 passed`，护栏自测 `2 passed`，邻居 `1 failed, 67 passed`；`git diff --check` 无输出，两个文件 `py_compile` 通过；门禁前后 delta log 的清单相同。
- 范围指纹 `scope-before-review-r2.txt`（DIGEST `2c7b0143…`）。派复审时本机时间 01:45，后端没有已建立的连接。

## 7. 第 2 轮独立复审与入库（主会话）

- 报告 `docs/reviews/UPSTREAM-1215-006-20261217-r2-independent-review.md`（01:45 至 02:13），解析器原文 `PASS P0=0 P1=0 P2=0 P3=3`（退出码 0）。复审返回后主会话核对（02:13）：HEAD 仍是 `68d622f`、暂存区为空、两个文件的指纹与 `round2/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r2.txt`，DIGEST `2c7b0143…`）、受保护文件与 `git status` 前后相同、包目录下 delta log 的清单不变。
- 三条建议级，按规则没有改码（范围指纹一变结论就作废）：
  1. `TestNetworkGuard` 对 `socket.create_connection` 这个入口没有区分力：把护栏里替换它的那一行去掉后整文件仍是 57 条全过——没被替换的 `create_connection` 内部先调已替换的 `getaddrinfo`，抛的是同一句 `RuntimeError`。其余三个入口各自去掉都变红。
  2. 自测里 `getaddrinfo` 用的是主机名 `example.invalid`：护栏一旦失效，这一行会真的发一次 DNS 查询才变红；换成回环字面量可以只变红不出网。
  3. 卡面与 DEVLOG 写第 1 轮复审员“十个变异全部变红”，是主会话照抄了那份报告的标题；表体只列了九个。入库时改准。

  前两条下次动 `tests/test_c003_short_strategy_filter.py` 时一并处理。
- 复审员独立做的、与主会话结论一致或补足的：卡的门禁确实离线（审计钩子层护栏，0 次套接字事件）；真实节点用例的三次尝试全停在 `socket.getaddrinfo 127.0.0.1:7897`（akshare → requests → urllib3，经本机代理），没有一次走到 `socket.connect`——所以第 3.2 节里主会话对变异 M08 的解读成立；fixture 说明里关于 httpx 的那句话单独探针证实属实（`httpx.AsyncClient` 只落到 `socket.connect`，`httpx.Client` 落到 `getaddrinfo`）；写入方清单用 72 个测试文件（4145 条）加静态调用关系再得一次，15 次写入全带用例 id、全在 call 阶段，没有第七个；十二个变异全部变红（主会话的十个之外多“护栏漏掉 `connect_ex`”“护栏漏掉 `getaddrinfo`”两个）。
- 复审员自己报告的过程偏差：见报告“过程说明”一节与 DEVLOG 本卡条目。
- 入库：`write-status` 记为 done；`round1/`、`round2/` 的整文件副本去掉，只留指纹与说明。提交与入库后核对见下一条。
- 入库记录：提交 `0abf1bd`（本地，未 push；HEAD 比 `myfork` 多 8 个提交）。暂存的两个测试文件与第 2 轮复审前的范围指纹逐字节相同（`subagent_guard.py index` 对照 `scope-before-review-r2.txt`，DIGEST `2c7b0143…`；其余 69 个暂存路径都是文档与运行档案，其中 `proto/` 下六份原始输出在入库前去掉了行尾空白，内容没有别的改动）；`release` 无下游、未写入 TASKS.md。入库后只读核对：HEAD `0abf1bd`，`git show HEAD:` 的两个文件指纹与复审时相同（`c9fafb40…`、`1c3c9d48…`），工作树里只剩两个别人留下的未跟踪文件，包目录下 delta log 的清单不变（`status-after-landing.txt`）。只改测试，后端与调度器不需要为这张卡重启。规则文件 `.zcode/rules/tradingagents-development.md:104` 仍写副本全量会往 delta log 写 3 个 JSON，本卡入库后已不成立，报孟。
