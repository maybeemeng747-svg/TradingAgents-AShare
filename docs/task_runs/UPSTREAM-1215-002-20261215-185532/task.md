# UPSTREAM-1215-002 运行档案

- **任务**：截断的交易方案一律降级为等待人工复核——截断标注参与系统动作（P0）
- **开工**：2026-12-15 18:55。孟当天 17:3x 说“第五点，这个需要单独立卡，优先级放最前面嘛，因为这是影响决策的。万一我整篇分析没有看，只看了他最后的决策操作错了”，18:4x 说“好了，那你开始做吧”。
- **允许修改**（按卡）：`tradingagents/agents/utils/trade_setup.py`、`tradingagents/agents/managers/risk_manager.py`、`tradingagents/agents/utils/readiness_score.py`（第 1 轮复审 FAIL 之后更正加上，只限 `format_readiness_score` 与 `format_execution_block` 两个格式化函数的展示）、`tests/test_trade_setup.py`、新增 `tests/test_upstream_1215_002_truncated_plan_downgrade.py`、`docs/task_runs/UPSTREAM-1208-003-20261215-105737/probes/`（立卡时已入库）、本任务运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- **禁止修改**：`tradingagents/llm_clients/`（标注文案与截断判定）、prompts、强动作门禁与风险等级的计算、`api/` 与前端的接口、生产数据库、调度配置。
- **验收命令**：`scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`

## 1. 开工前核对（18:55）

- HEAD `146f7f9`，与 `myfork` 同步；工作树只有两个孟其它会话留下的未跟踪文件 `docs/reviews/session-archive-20261207-*.md`，不碰。UPSTREAM-1208-013 已于 18:35 入库（`51e9fdb`），立卡记录在 `c6362ed`、`146f7f9`。
- 孟是否在用 TA：后端访问日志 18:25 有持仓导入的页面请求，没有分析在跑。孟本人说今天特批、没有 14:00–18:00 的限制。
- `claim` → `UPSTREAM-1215-002`（P0，解析器顺序里的第一张）；`write-status` 写成 in_progress。
- `protected` 快照 25 行：`protected-before-worker.txt`；`git status --short`：`status-before-worker.txt`。

## 2. 立卡依据与读代码看到的事实（17:20 至 17:35）

1. **页面上的决策先读系统动作。** `SignalProcessor._extract_decision_keyword`（`tradingagents/graph/signal_processing.py`）先取最后一个应用自己追加的“系统执行结论”区块里的“系统动作”：ENTER → BUY，REDUCE/EXIT → SELL，其余 HOLD/WAIT；只有读不到时才退到模型正文的关键词。api 的 `action_label`/`execution_action`（`_extract_decision_semantics`）与前端 `DecisionCard` 读的 `report.decision` 都跟着它。
2. **系统动作只有一个产出点**：`tradingagents/agents/managers/risk_manager.py` 的 `_format_visible_execution_summary`，输入是执行质检 `build_trade_quality_check`（`tradingagents/agents/utils/trade_setup.py`）的结果。执行质检看的是三段文本：investment_plan、trader_plan（`state["trader_investment_plan"]`）、final_decision（风控经理自己的正文 `cleaned_response`）。它不知道输出有没有被截断。`format_execution_block` 只给等级和标签，不给动作。
3. **标注能到执行质检。** 交易员节点把流式分片的正文拼成 `trader_investment_plan`（`tradingagents/agents/trader/trader.py:66-80`），003 补的标注分片就在末尾；风控经理直接读这个字段。`build_trade_quality_check` 的输入不做会去掉标注的清洗。
4. **探针**（立卡时入库到 `docs/task_runs/UPSTREAM-1208-003-20261215-105737/probes/`）：强动作门禁通过、Buy Level 2、Risk Level 0、空仓时，手写的条件入场方案截在止损价之后——系统动作“ENTER/条件入场”、决策 BUY；完整方案因为带了“不交易情形”，入场意图被判为否，系统动作“WAIT/观察”。也就是截断可能把“观察”变成“条件入场”。标注文案本身不改变任何一项检查。
5. **已知边界**：下游模型在正文里照抄标注（例如交易员复述一份被截断的投资方案）也会被当成截断处理，偏安全的误判，本卡不区分。

## 3. 方案与取舍

- 只在两个函数里各加几行：`build_trade_quality_check` 识别标注（按 `openai_client.TRUNCATED_NOTICE` 常量比对，函数内惰性 import，不让这个轻量文本工具模块在导入时拉进模型库），命中就把 `TRUNCATED_PLAN_BLOCKER` 放到 `do_not_trade_if` 最前面并把 `action` 置为“等待人工复核”；`_format_visible_execution_summary` 在原有分支之前加一个分支，带这条时系统动作一律“WAIT/等待人工复核”。
- 降级排在 Risk Level 4（立即清仓）之前，是孟的要求：“截断时不能给出任何可操作的决策”。代价是一个确实需要离场的持仓，方案被截断时从“立即清仓”变成“等待人工复核”；报告里 Risk Level 那一行照旧显示，禁止交易条件那一行写明原因。
- 没有做的：不走结构化标志（要改模型客户端与各节点之间的契约）；不隐藏交易员正文里那句“最终交易建议：买入”（靠段末标注与最终交易决策区块说明）；两种漏标的断流另立卡（`UPSTREAM-1215-003`）。

## 4. 主会话在仓库外副本上的预先验证（17:36 至 17:46，领卡之前）

副本 `/tmp/ta-proto013.yl6SRx`（HEAD `76e9501` 的工作树加 013 的改动；013 入库后仓库代码与它相同）。改动由 `proto/patch_proto.py` 落下去，新测试文件单独复制。详细记录在 `proto/verification.txt`，要点：

- 卡的门禁八个文件加新文件 1228 条全过。
- 新测试文件在 HEAD 的两个模块上无法导入（没有 `TRUNCATED_PLAN_BLOCKER`），整文件收集失败；改动前的行为另由两条途径对照：不带标注的六个截断位置写成用例（`test_unmarked_results_match_the_probe`、`test_complete_plan_check_is_unchanged`），真实交易员节点探针改动前后各跑一次。
- 变异 11 个全部变红。第一轮 M05（禁止交易条件追加到末尾）存活，补了 `test_blocker_comes_before_the_reasons_it_causes` 之后变红。
- 真实交易员节点走真实库（`httpx.MockTransport`，替身按生产参数构造）：改动前系统动作“ENTER/条件入场”、决策 BUY；改动后“WAIT/等待人工复核”、决策 HOLD；完整方案前后相同。
- 额外跑了十一个相关测试文件：509 条里 2 条失败，改动前同样失败（`test_decision_replay.py` 的样本被运行时覆盖；`test_c003_short_strategy_filter.py` 的用例间污染），已另立 `UPSTREAM-1215-005`、`UPSTREAM-1215-006`。

## 5. 实现工 r1 与主会话核验（18:56 至 19:01）

- 派发前（18:56）：HEAD `146f7f9`、暂存区为空、`protected` 与开工快照逐行一致；后端访问日志只有持仓导入的页面请求。派发说明 `worker-brief-r1.md`：三次复制，目标内容与指纹来自第 4 节的副本。
- 实现工 18:58 返回 PASS：三个文件的指纹与 `round1/target-sha256.txt` 一致，卡的门禁 1228 passed，`git diff --check` 无输出，`docs/` 之外只有三个路径。
- 主会话核验：HEAD 仍是 `146f7f9`，暂存区为空；`git status --short` 只多出三个路径与本档案目录；`shasum -a 256 -c` 三个文件 OK；`protected` 与开工快照逐行一致（`protected-after-worker-r1.txt`）；工作树里重跑卡的八个文件加 `tests/test_upstream_1208_003_llm_resilience.py` 共 1335 passed，跑前跑后 `protected` 一致；三个文件 `py_compile` 通过；`git diff --check` 无输出；`git diff --stat HEAD`：两个源文件 29 行新增、1 行删除。
- 范围指纹（复审前）：`scope-before-review-r1.txt`，三个路径，摘要 `d829d1d2…`。
- DEVLOG 条目在派发复审之前先写入（013 的复审员指出规则第 7 步要求这样做），复审结论的两处留了占位，报告回来后补。

## 6. 第 1 轮独立复审 FAIL 与返工（19:01 至 20:20）

- 第 1 轮：复审员 19:01 至 19:45，报告 `docs/reviews/UPSTREAM-1215-002-20261215-r1-independent-review.md`，解析器判定 FAIL（P0=0、P1=0、P2=1、P3=6）。它自己重跑了两条门禁（1228 条、107 条全过），用真实库加 `httpx.MockTransport` 跑了真实的研究总监、交易员、风控经理三个节点，做了 22 个变异（21 个被杀，1 个等价）。
- 那条 P2：降级只落在“系统动作”上。空仓 + Buy Level 2 + Risk Level 0 + 门禁通过、交易员方案带标注时，系统动作已是“WAIT/等待人工复核”，同一份文本的执行就绪度区块仍印“允许动作：观察， 条件试仓”，执行等级区块仍印“条件候选：Buy Level 2（条件试仓）”，改动前这两个区块与“ENTER/条件入场”本来是自洽的。六条建议级：推送与持仓看板仍从截断的正文摘可执行口径；anthropic 与 google 客户端不追加标注；标注落进未闭合的机读注释时前端不渲染；原因码没有截断项；新用例没有一条从真实节点带标注跑到执行质检；正文为空的截断没有标注、不降级。
- 处置（规则允许两轮修复，这是第一轮）：
  - P2 返工：两个等级区块跟着降级（见下）。建议级的第五条补真实链路用例。其余四条记为卡的已知边界，其中推送与看板、原因码两条在 `api/` 与前端、`signal_processing.py`，不在本卡范围，另立 proposed 卡交孟。
  - 主会话自己另改的一处：`_is_truncated_plan` 由 `TRUNCATED_NOTICE in text` 改成用 `TRUNCATED_NOTICE.strip()` 比对。写真实节点用例时发现 `strip_tagged_json` 去掉一段闭合的机读注释时会连带吃掉标注前面的换行，标注紧跟在一段闭合注释后面时原比对会漏。
  - 卡的更正：允许修改加上 `tradingagents/agents/utils/readiness_score.py`（只限 `format_readiness_score` 与 `format_execution_block` 两个格式化函数的展示）；实现要点补第 (6)(7) 条；已知边界补四条；加“更正记录”“复审记录”。解析器在临时副本上 dry-run：无阻塞问题。
- 返工内容：
  - `format_readiness_score`、`format_execution_block` 各加默认 False 的参数 `plan_truncated`；`risk_manager.py` 由禁止交易条件算出 `plan_truncated` 并传给两处调用。
  - 就绪度区块在方案被截断时不授权任何入场动作，结构照既有的门禁分支分两种：确定空仓只允许“观察”、禁止持仓动作；已持仓或持仓未知只从允许动作里去掉入场类动作，离场动作照旧，提示写“离场动作仍按 Risk Level 执行”。中途改过一次取舍：最初对所有持仓状态都只允许“观察”，读到 `get_allowed_actions` 的表之后发现这会把持仓用户的“止损触发、减仓触发”从允许动作里拿掉。
  - 执行等级区块在方案被截断时顶部加“⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论”，空仓与持仓未知的 Buy Level 行改成“当前动作 WAIT/等待人工复核 | 参考等级”。
  - 测试由 56 条加到 89 条：等级区块、真实风控经理节点、真实模型客户端（假 HTTP）到真实交易员节点再到风控经理节点、标注穿过清洗函数。
- 主会话在仓库外副本上的验证（`proto/verification-r2.txt`）：卡的门禁八个文件 1261 条全过；加 `tests/test_upstream_1208_003_llm_resilience.py` 与十一个相关文件共 1875 passed、2 failed（两条既有失败）；新测试文件放到返工前的代码上 29 条变红、60 条通过；24 个变异全部变红——“调用 `format_readiness_score` 时不传 `plan_truncated`”第一次存活，原因是真实节点用例只断言了“允许动作：观察”，而那份状态的 Buy Level 是 0、门禁未通过，不带降级时允许动作本来就是“观察”；补了就绪度区块自己的两处标记之后变红。
- 复审员在第 1 轮报告里留下的两处工作树变化，只读归因：
  - `tradingagents.db-shm` 的 mtime 变成 19:24:17（之前停在 12-14 09:58）。`-shm` 是 WAL 索引的共享内存文件，读事务的读标记回写也会改它的 mtime。主库与 `-wal` 的大小自 19:03:07 起没有再变，`user_tokens.last_used_at` 也停在 19:03:07（UTC 11:03:07，孟在网页上做持仓导入试跑时运行中的后端写的），所以 19:24:17 不是新的写入。具体是哪一个读请求没有定位到（后端访问日志没有时间戳）。
  - 19:04:39 出现的 `docs/task_runs/UPSTREAM-1215-003-*` 与 `docs/TASKS.md` 里 1215-003 的改动，是主会话在复审期间做的采流记录与卡片收窄，与本卡的三个文件无关。第 2 轮复审期间主会话不改本卡范围内的任何文件。
- 两个临时副本（反向验证用）跑完已删；原型副本留着等第 2 轮复审结束后删。

## 7. 实现工 r2 与主会话核验（20:20 至 20:29）

- 派发前（20:20）：HEAD `146f7f9`、暂存区为空；`protected` 与开工快照只差已归因的两行（`-wal` 19:03:07、`-shm` 19:24:17），见第 6 节；后端访问日志停在 19:03 的持仓导入试跑，没有分析在跑。快照 `protected-before-worker-r2.txt`、`status-before-worker-r2.txt`。派发说明 `worker-brief-r2.md`：四次复制，目标内容与指纹来自 `round2/`。
- 实现工 20:22 返回 PASS：四个文件的指纹与 `round2/target-sha256.txt` 一致，卡的门禁 1261 passed（跑了两次，第一次没取到退出码，第二次退出码 0），`git diff --check` 无输出，`docs/` 之外只有四个路径，`tests/test_trade_setup.py` 无改动；它另读了 r1 到 r2 的增量，与派发说明第二节逐项对得上。
- 主会话核验：HEAD 仍是 `146f7f9`，暂存区为空；`git status --short` 只多出 `tradingagents/agents/utils/readiness_score.py` 一个路径（`status-after-worker-r2.txt`）；四个文件按 `round2/target-sha256.txt` 重算指纹一致；`protected` 与派发前逐行一致（`protected-after-worker-r2.txt`）；工作树里重跑卡的八个文件加 `tests/test_upstream_1208_003_llm_resilience.py` 共 1368 passed，跑前跑后 `protected` 一致；四个文件 `py_compile` 通过；`git diff --check` 无输出；`git diff --stat HEAD`：三个源文件 74 行新增、2 行删除。
- 范围指纹（复审前）：`scope-before-review-r2.txt`，四个路径，摘要见文件末行。

## 8. 第 2 轮独立复审 FAIL 与第二轮修复（21:02 至 21:20）

- 第 2 轮：复审员 20:24 至 21:02，报告 `docs/reviews/UPSTREAM-1215-002-20261215-r2-independent-review.md`，解析器判定 FAIL（P0=0、P1=0、P2=2、P3=2）。复审员确认第 1 轮那条 P2 在行为上收口（不带标注的方案 27,000 组参数下与改动前逐字节相同；带标注时 216,000 组里不授权任何入场、持仓与持仓未知不丢离场动作），工作树在复审期间没有任何文件被改（主会话复核：`scope --against` 退出码 0，`protected` 与 `git status` 同派发前快照逐行相同）。
- 两条 P2 都在测试文件里：(a) 断网护栏只封了域名解析与 `create_connection`，本机环境里有指向本机端口的代理变量，httpx 走代理路径时用非阻塞的 `socket.connect` 直连代理，护栏拦不住；(b) 持仓未知时执行等级区块的新文案没有用例断言。两条建议级：另有三处卡上写明的行为没有被用例锁住；已持仓时折叠的诊断区里对 Risk Level 有三种说法。
- 轮次的更正：第 2 轮的派发说明里主会话写过“这是规则允许的最后一轮”，数错了。规则第 55 行是“判 FAIL：修复后重新测试、重新派发复审，最多两轮”——第 1 轮 FAIL 之后的修复与第 2 轮复审是第一轮，本轮是第二轮。再不通过就停止并标记 `NEEDS_HUMAN`。
- 处置：两条 P2 与第一条建议级按复审员的建议修，只动测试文件（护栏加封 `socket.socket.connect` 与 `connect_ex`、去掉多余的 `create_connection`、补护栏自己的三条用例；执行等级与就绪度两个区块的用例按三种持仓状态补齐；真实节点补持仓未知）。第二条建议级是风险口径（孟要求系统动作一律等待人工复核；返工时选了离场动作不进禁止动作），主会话不自行改，记为卡的已知边界，两种收口方式请孟定，定下来之前维持现状。
- 主会话在仓库外副本上的验证（`proto/verification-r3.txt`）：卡的门禁八个文件 1276 条全过；二十个文件 1890 passed、2 条既有失败；33 个变异全部变红，其中五个是复审员点名存活的；复审员的护栏场景已复现并收口（`proto/guard-scenario-r3.txt`）。

## 9. 实现工 r3 与主会话核验（21:17 至 21:23）

- 派发前（21:16）：HEAD `146f7f9`、暂存区为空；`protected` 与第 2 轮实现工之后逐行一致；`git status --short` 比那时只多出第 2 轮的复审报告。快照 `protected-before-worker-r3.txt`、`status-before-worker-r3.txt`。派发说明 `worker-brief-r3.md`：一次复制，续用第 2 轮的那个实现工。
- 实现工 21:19 返回 PASS：测试文件指纹与 `round3/target-sha256.txt` 一致，三个源文件与 `round2/target-sha256.txt` 的前三行一致，卡的门禁 1276 passed（第一次经管道没取到退出码，重跑退出码 0），`git diff --check` 无输出，`git status --short` 与派发前逐行一致；它读了 r2 到 r3 的增量，与派发说明第二节逐项对得上。
- 主会话核验：HEAD 仍是 `146f7f9`，暂存区为空；`git status --short` 与派发前逐行一致（`status-after-worker-r3.txt`）；四个文件按 `round3/`、`round2/` 的指纹重算一致；`protected` 与派发前逐行一致（`protected-after-worker-r3.txt`）；工作树里重跑卡的八个文件加 `tests/test_upstream_1208_003_llm_resilience.py` 共 1383 passed，跑前跑后 `protected` 一致；四个文件 `py_compile` 通过；`git diff --check` 无输出。
- 范围指纹（复审前）：`scope-before-review-r3.txt`，四个路径，摘要见文件末行。

## 10. 第 3 轮独立复审 PASS 与入库（21:19 至 22:00）

- 复审员 21:19 至 21:45，续用第 2 轮的那个复审员，报告 `docs/reviews/UPSTREAM-1215-002-20261215-r3-independent-review.md`，解析器判定 PASS（退出码 0），三条建议级。主会话复核：复审期间 `scope --against` 退出码 0，`protected` 与 `git status` 同派发前快照逐行相同。
- 复审员自己重跑了两条门禁（1276 条、107 条全过），并把第 2 轮的护栏实验重跑：删掉假 HTTP、代理环境变量原样继承时，三条真实链路用例因文件自带护栏抛的错变红，它的第二道护栏零命中；去掉代理变量时 104 条全过；护栏不是 autouse 时三条自测全部变红，不带第二道护栏跑两条连接自测，结果是 `ConnectionRefusedError`（回环地址 1 端口，没有任何请求离开本机）。它另发现风控经理节点里的 `_resolve_name_from_ticker` 会经 akshare 发真实请求，正常门禁里被护栏在域名解析那一步拦下、异常被节点吞掉——护栏在正常门禁里是实打实在工作的。第 2 轮点名存活的五个变异全部变红；第 2 轮的 89 条与现在的 104 条按语法树逐函数比对，没有被删的断言；第 2 轮的 23 个真实节点场景重跑，结果零差异。
- 三条建议级，都没有改码，记在卡的已知边界：
  1. 真实节点用例（以及既有的门禁文件）跑过之后会把测试结论写进运行时的翻转记录 `tradingagents/portfolio/analysis/delta_log/`，线上后端的 C-005 翻转检测读它。全套测试的既有行为，根因在隔离脚本与 conftest，归 proposed 卡 `TEST-HYGIENE-001`。复审员问 21:18 那次写入是谁跑的：是实现工 r3 的自检（派发说明第三节第 3 条要求它在工作树里跑卡的门禁，21:17 至 21:19），不是来源不明的写入；主会话 21:20 的核验门禁也在工作树里跑过同一条命令。工作树里 `002837.SZ.json`（21:18:47）与 `301200.SZ.json`（21:18:46）现在是测试正文，怎么处理待孟定。
  2. 两条持仓未知的真实节点用例没有把“持仓未知”这个状态钉住（把状态改成空仓，104 条也全绿）。
  3. 护栏自测里域名解析那一句的目标是保留域名 `example.invalid`，护栏一旦失效，后果是一次真实的域名查询；另外两句的目标是回环地址的 1 端口。
- 复审员对“已持仓时对 Risk Level 的三种说法”这条边界的判断：记录属实、写得够，不该算发现；卡的 `human_gate` 是 false，解析器不会替孟把住这一条，收口时要把它单独摆到孟面前；选 (B) 会改行为，要另立卡，选 (A) 只改一句文案。
- 入库前的收口：DEVLOG 条目的两处占位已填；卡的状态写成 done；运行档案入库前去掉了 `round2/`、`round3/` 的整文件副本（两个目录各留一份 README 说明），指纹文件保留。`docs/TASKS.md` 只暂存本卡的块（1215-003 那张卡的改动另成提交）。

## 11. 入库记录（21:50 至 21:56）

- 提交 `f72a497`：三个源文件、新测试文件、`docs/DEVLOG.md`、三份复审报告、本运行档案，`docs/TASKS.md` 只带入本卡的块（按卡片块拼出只含本卡改动的整份文件，`git hash-object -w` 写成 blob 后 `git update-index --cacheinfo` 暂存，不碰工作树）。提交 `ce0456c`：UPSTREAM-1215-003 的卡片收窄与采流档案、UPSTREAM-1215-007 与 UPSTREAM-1215-008 两张 proposed 卡。两个提交都已推到 `myfork`（`146f7f9..ce0456c`），`origin` 没有动。
- 入库后核对：解析器对第 3 轮报告判 PASS（退出码 0）；暂存内容经 `index --against scope-before-review-r3.txt` 核对退出码 0，四个代码路径的指纹与复审前相同（摘要 `c048aa91…`），收口文档、三份复审报告与本档案逐个文件用 `--allow-extra` 豁免；`git diff --cached --check` 无输出；HEAD 的任务池在临时副本上 dry-run 无阻塞问题，本卡的状态是 done，`release` 退出码 0；`protected` 与实现工 r3 之前的快照逐行相同。
- 生效条件：**已满足**。孟 2026-12-15 18:4x 批准“入库之后，当然可以一起重启”。重启前只读核对：`reports` 表没有 running（completed 257、failed 17），`scheduled_analyses` 0 行。21:53:00 `launchctl kickstart -k gui/$(id -u)/com.tradingagents.backend`，约 18 秒后 `/openapi.json` 返回 200，启动日志 21:53:15 “Application startup complete”（新进程 pid 83925）；21:53:15 `launchctl kickstart -k gui/$(id -u)/com.tradingagents.scheduler`（新进程 pid 83951）。两个进程都在提交之后启动，加载的是新代码。前端服务（`com.tradingagents.frontend`）没有动。
- 留给孟定的事项：
  1. 已持仓 + 截断时离场口径的两种收法：(A) 离场仍按 Risk Level，说明行对已持仓改成“入场相关等级仅供参考，离场动作仍按 Risk Level”；(B) 离场也等人工复核，就绪度区块对已持仓也只允许观察（会改行为，要另立卡）。
  2. `UPSTREAM-1215-007`（残余出口：Bark 推送要点、持仓看板交易员建议、观察原因码、截断的止损价）与 `UPSTREAM-1215-008`（交易员方案为空时不给入场动作）两张 proposed 卡的范围与优先级。
  3. 工作树里 `tradingagents/portfolio/analysis/delta_log/002837.SZ.json` 与 `301200.SZ.json` 现在是测试正文（21:18 实现工自检时写入；此前多次测试运行也写过）：删掉，还是等 72 小时过期。留着的话，002837 在 72 小时内的真实翻转不会触发警告，301200 的真实看多结论会触发一次翻转警告并引用测试正文。隔离的根因归 proposed 卡 `TEST-HYGIENE-001`。
