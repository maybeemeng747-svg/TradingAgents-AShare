PASS

**门禁**

所有 Python 测试都在 mktemp -d 的临时副本里跑（副本不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist，PYTHON 指向仓库的 .venv/bin/python，用副本自己的 scripts/isolated_pytest.sh，跑完已删除）。探针确认 `tradingagents.llm_clients.openai_client` 与 `tradingagents.agents.utils.delta_check` 是从副本加载的。仓库工作树里我没有运行任何 Python 测试、没有写任何文件：复审开始与结束各核对一次 `git status --short`、diff 指纹、八个相关文件的 sha256、包目录下 delta_log 的文件清单与修改时间，全部一致；HEAD 仍是 ff7c8f0，暂存区为空。本机时间 22:17 至 22:49，不在 14:00 到 18:00 之内。三个文件的指纹与派发说明一致：openai_client.py 1dce5d64…、trade_setup.py 06d54802…（与第 1 轮相同）、新测试文件 5867e73c…（与 round2/target-sha256.txt 相同）。

1. 六文件门禁：`PYTHON=…/.venv/bin/python scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py -q`，退出码 0，末行 `515 passed in 11.28s`；又跑三次，`515 passed in 10.88s`、`515 passed in 11.50s`、`515 passed in 12.82s`。日志里 `TA_PYTEST_PROD_DB_GUARD` 0 次。
2. `git diff --check`（仓库，只读）：退出码 0，无输出。新测试文件是未跟踪文件，`git diff --no-index --check /dev/null` 也没有空白问题输出。
3. 三个文件各自 `python -m py_compile`（副本里跑，字节码目录指到临时目录）：退出码各 0，无输出。
4. 附加：新文件 `--co` 得 `69 tests collected`；新文件单独跑四次都是 `69 passed`。
5. 附加，全量套件（副本）：`PYTHON=… scripts/isolated_pytest.sh tests/ -q --tb=line -p no:cacheprovider`，退出码 1，末行 `23 failed, 15634 passed, 21 skipped, 236 warnings in 341.03s (0:05:41)`。失败集合与运行档案 `proto/full-suite.txt` 的 23 条逐条相同（diff 为空；第 1 轮我已确认那份清单与我自己在 HEAD 上跑出的集合相同），无一落在门禁六个文件；护栏触发 0 次。
6. 附加：`scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（副本）退出码 0，Blocking problems 为 none，UPSTREAM-1215-003 与新立的 UPSTREAM-1216-004 都不在诊断里。
7. 附加：`git status --short` 里已跟踪的改动只有 docs/DEVLOG.md、docs/LLM_API_USAGE.md、docs/TASKS.md、运行档案 task.md 与两个源文件；`tradingagents/prompts/`、`rate_limiter.py`、两个既有测试文件没有改。

**发现**

共 3 条，全部是建议级；阻断级、高危级、行为偏差级没有发现。第 1 轮那条行为偏差级发现已经收口，见下一节。

- [P3] /Users/maybee/TradingAgents-AShare/docs/DEVLOG.md:13 — 返工后的变异数字写错：这里写“26 个变异 24 个变红”，运行档案 /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1215-003-20261215-190318/task.md:100 与派发说明也是这两个数，而 proto/mutation-r2.txt 与 proto/mutate_r2.py.txt 里只有 25 个变异（M01 至 M07、M09 至 M26，没有 M08），23 个变红、2 个存活；不影响结论，但入库前应改正；证据：`grep -c "^M[0-9][0-9]" proto/mutation-r2.txt` 得 25，KILLED 行 23、SURVIVED 行 2；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_003_stream_gap_flags.py:8 — 模块 docstring 第 2 条把“流里出现过 finish_reason（正常结束、截断、别的收尾）”也归到“只打 WARNING，正文不动”，与实测和同文件的用例相反：正常结束一条日志都不打，截断打的是 [LLM Truncation] 且正文会追加截断标注；这一句从第 1 轮沿用至今，本轮改准“没有正文”的说法时没有一并改；证据：副本里走真实库回放“正文加 finish_reason: stop”输出 ENDED、logs=[]，加 length 输出正文末尾带“【输出被截断】…”且日志只有 [LLM Truncation]；同文件 test_finish_reason_seen_is_not_flagged 断言正常结束后没有 [LLM Interruption]；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:946 — “全局隔离留给 UPSTREAM-1215-006”只写在本卡复审记录和运行档案里，006 的卡面（/Users/maybee/TradingAgents-AShare/docs/TASKS.md:980 至 994）没有提 delta log，它允许改 tests/conftest.py 的条件是“仅当污染源是 fixture 泄漏”，验收只要求 test_c003_short_strategy_filter.py 通过；接手的会话不读本卡复审记录就接不到这件事，而门禁里另外两个文件每在工作树里跑一次就改写一次线上 C-005 读的两个文件；证据：副本里跑整个门禁，全树 3,808 个文件里只有包目录下 delta_log 的 002837.SZ.json 与 301200.SZ.json 被改写，分别来自 tests/test_upstream_1215_002_truncated_plan_downgrade.py（单跑 104 passed 后该文件时间戳变）与 tests/test_trade_setup.py（单跑 187 passed 后变）；工作树里这两个文件的修改时间是 2026-12-16T22:15:05，晚于返工落地，对应运行档案 task.md:85 记的“工作树里卡的门禁 515 passed”；建议在 006 卡上补一行交接，或另立卡；verified

**第 1 轮那条行为偏差级发现是否收口（已核实收口）**

- 三种空响应走真实库：空正文、只有 `[DONE]`、只有空行，各自抛 `ValueError: No generation chunks were returned`，日志只有一条 `[LLM Retry] Non-retryable error`，没有 `[LLM Interruption]`。真实交易员节点与真实市场分析师节点拿到同样的响应时原样抛出，不返回空报告。首批字节之前的连接失败（ConnectError、ReadError、ReadTimeout）是重试一次后抛出，日志只有两条 `[LLM Retry]`。
- 没有哪条路径把这种失败变成一份看着完整的报告：15 处 `llm.astream` 调用点都没有包 try；api/main.py 多周期路径 3216 至 3221 行再抛、3243 行汇总后抛、落到 3657 行写 failed 并 mark_report_failed；单周期路径 3532 行吞掉异常后 3537 或 3541 行再抛，同样落到 3657 行；scheduler/main.py:367 行看到 failed 就记失败、不发通知。
- 哪一种只打 WARNING：有至少一个分片但没有正文的流（只有 role 分片、只有空 content、只有推理分片、choices 为空数组、ping 事件、没有 choices 键），都是干净结束、正文为空、一条“正文为空”的 WARNING，分析不失败。卡 945 行、docs/LLM_API_USAGE.md:52、DEVLOG 本卡条目与新测试文件 docstring 里关于“没有正文”的说法与此一致。
- 用户操作视角的两点观察（既有行为，api/main.py 不在本卡范围，不计发现）：单周期路径给用户看的失败原因是 `KeyError: 'final_trade_decision'` 或 `graph returned empty final state`，库的真实原因只在服务端日志；`_ANALYSIS_ERROR_HINTS` 里没有对应这种失败的可操作提示。
- 空串 finish_reason：模拟“未来的库把空串放进 metadata”，`test_empty_string_finish_reason_is_not_surfaced_by_the_library` 变红；把机制断言去掉后同一模拟下 280 条照绿，说明这条断言就是钉子。模拟“未来的库保留 delta 为 null 的收尾分片”，另一条变红。DEVLOG“两条都有钉现状的用例”现在属实。

**新测试文件的自保（已核实成立）**

- 副本里只跑这个文件，跑前跑后全树快照逐行相同：这个文件不再写任何地方，包目录下 delta_log 的清单与修改时间也不变。
- 真实链路那条“结论落在临时目录”的断言不是空转：把 autouse fixture 去掉，`TestRealStreamToFinalDecision::test_cut_stream_ends_in_waiting_for_human_review` 变红（1 failed, 279 passed）。把 fixture 和这条断言一起去掉则 280 条照绿——自保只有这一根绊线。
- 没有找到别的没还原的状态：全仓库只有 delta_check.py 引用 DELTA_LOG_DIR，且是调用时读模块全局；风险经理与交易员节点不加日志 handler、不写环境变量。fixture 顺带让 check_delta 不再读线上记录，用例不再依赖线上数据。

**新增用例是否空转（已核实不空转）**

- 内容块数组那条：真实库把分段数组原样当 list 吐出（第一条断言过），末尾追加了中断标注（第二条断言过）。把 has_text 改成只认字符串，这条变红，拦住的是第二条断言。
- userinfo 那一行钉的是范围外，我认这个处置，见下一节；它确实拦住了“范围放宽”的变异（两种放宽写法都变红）。
- 日志级别与单条：去掉级别断言，“日志升到 ERROR”的变异漏掉；去掉单条断言，“同一次断流打两条”的变异漏掉。

**已记为卡的处置、核实后成立的事项（不重复计成发现）**

- 断流 WARNING 原样打印 base_url：接受。与既有构造客户端的 print 是同一个地址，不是新增的暴露面；以后顺手做一次脱敏更好。
- 范围的几种写法与 OPENAI_BASE_URL：接受。实测 userinfo、显式端口、http、裸域名带查询串、尾点域名都判范围外；设了 OPENAI_BASE_URL 后 `openai_api_base` 是 None、请求实际发往 https://api.deepseek.com/v1/，不标注只告警。.env.example 第 2 行确实写明兼容该变量；default_config.py:16 从 TA_BASE_URL 取默认地址，base_url 留空的情况少见。这一条只有卡面记录、没有用例，文档可能悄悄过时，属很小的缺口。带 userinfo、显式 443、尾点域名语义上是同一家提供方，以后按 URL 解析规范化更好，本轮不动码可以接受。
- 别的收尾值不标注不告警：接受。与第 1 轮我自己的建议一致，另立的 UPSTREAM-1216-004 卡面内容与事实相符：启用地址上 sensitive、content_filter、network_error、insufficient_system_resource 四种值都是不标注、不打日志、方案不降级。这张卡转 ready 之前这个口子一直开着。
- 两个存活的变异（中断标注改一个字、去掉开头的两个换行）：接受。用例按常量比对，前端与解析代码都不按文字认标注，前导换行只影响排版。
- 断流二、已持仓且方案不完整时的离场口径、质检条目文案沿用“被截断”：与第 1 轮结论相同。

**对抗探针与变异（证据摘要，均在临时副本里做）**

- 变异共 41 个运行（新文件加 002、1208-003 两个文件共 280 条）。派发说明点名的六个：去掉 fixture，变红的是 test_cut_stream_ends_in_waiting_for_human_review；去掉空串那条的机制断言，现库下照绿、未来的库下也照绿（即它是唯一的钉子）；has_text 只认字符串，变红的是 test_text_sent_as_content_blocks_counts_as_text；范围放宽到带 userinfo 的地址，变红的是 test_scope_is_decided_by_base_url[deepseek-userinfo]；日志级别改成 ERROR，变红的是 test_warning_is_logged 与 test_reasoning_only_answer_stays_empty；把库换成“零分片且不抛异常”，变红的是三条 test_response_without_any_generation_fails_loudly（新文件共 25 条变红），新用例钉住了真实路径。
- 我自己的 41 个里：源码 25 个，21 个变红（分支去掉、不管正文就标注、范围不管、带 userinfo 放宽、按主机名放宽、不带路径边界、不去空白、不转小写、日志打两条、级别升 ERROR、级别降 INFO、文案与尾注错、标注不带 metadata、只在标注时打日志、按最后分片认 finish_reason、质检只认一种标注、不 strip、按关键词认）；存活 4 个：两个是已接受的那条，一个 `elif not finish_reason:` 是等价变异。库侧 3 个全变红（零分片不抛、零分片吐一个空分片、未来的库保留 delta 为 null 分片）；未来的库保留空串那个也变红。
- 流的形状（启用地址）：正文后既无 finish_reason 也无 [DONE]、有 [DONE] 无 finish_reason、正文后空 delta 再断、正文后 keep-alive 再断、[DONE] 后跟垃圾，都标注；正文后跟 error 对象、RemoteProtocolError、ReadTimeout 原样抛出；finish 之后再到异常不抛；stop 之后再出现 length 按截断。会误标的方向只有一个：提供方若用“delta 为 null 加 finish_reason: stop”收尾，每次都会被标成中断。
- 真实链路里“有分片但没正文”的两种：交易员的流只有 role 分片，方案为空，最终是“执行模式：人工复核、Buy Level 0”；风控经理的流没正文，最终决策开头是“风控裁决机读块解析失败，已按拒绝处理”，但质检块仍照抄交易员方案的入场区间与止损价。两者都是既有行为，卡上写明只打 WARNING。

**未覆盖**

- 没有访问网络与真实模型接口。启用范围内两家在长度上限、内容审核、别的模型、长输出下的收尾形状仍只有各一份样本；“正常结束一定发 finish_reason”是从那两份推出来的，这类误标只能靠线上 [LLM Interruption] 日志观察。
- 前端没有启动，标注与失败任务在界面上的渲染没有看；单周期路径的失败文案是从代码读出来的，没有跑真实的 LangGraph 全图验证（需要数据采集），“分析失败”的结论来自真实节点加代码走读。
- 全量套件只在副本里跑（不带 .env、.git），23 条既有失败没有逐条在工作树里核对；主会话说的“其中 2 条在工作树里也核对过是红的”我没有复核。
- 主会话的 25 个变异没有逐个重跑，只重跑了与之等价的自己的变异；002、1208-003、trade_setup、mimo、market_analyst 几个既有测试文件只当回归跑。
- Anthropic、Google、MiMo 客户端本身没有深入。
- 主会话转述的授权（孟让连续领卡到 12-17 09:00）我没有途径核实；本次复审只读。