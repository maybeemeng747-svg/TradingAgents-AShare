PASS

## 门禁

全部命令在 `mktemp -d` 的临时副本里跑：副本 1 `/tmp/ta-review-1215-001.NViNzZ`，副本 2 `/tmp/ta-review-1215-001-mut.OTvKwl`，按说明里的 rsync 配方建立。副本里两个测试文件与 `tradingagents/llm_clients/openai_client.py`、`rate_limiter.py` 的 sha256 与工作树逐个相同（`fbbcd801…`、`726c487e…`、`1dce5d64…`、`0ce5dbf5…`）。跑完两个副本都已删除。

1. 门禁 1（副本 1）：`PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX=$COPY/pyc bash scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_upstream_1215_001_llm_resilience_followup.py -q --no-header -p no:cacheprovider`，退出码 0，末行 `160 passed in 40.62s`。
2. 同一条命令加我自己的两个 pytest 插件（`-v -p nonet_plugin -p state_probe_plugin`；前者导入时先自测 socket 级护栏，不生效就中止），退出码 0，末行 `160 passed in 37.36s`；`NONET_GUARD: network attempts after the self-test = 0`；`REVIEW_STATE_PROBE {"final_delta": {}, "n_teardown_checks": 160, "n_with_semaphore_set_after_teardown": 0, "n_with_max_concurrent_set_after_teardown": 37}`。那 37 条全在 `tests/test_llm_rate_limiter.py`，是它自己的 fixture 把 `_max_concurrent` 置 3；本卡两个文件里每条用例 teardown 后三个模块变量都是 None，`asyncio.Semaphore`、`threading.Semaphore` 是原对象，没有多出线程。
3. 门禁 2：副本里对两个文件 `python -m py_compile`，各退出码 0；工作树文件用 `py_compile.compile(src, cfile=<副本>/work/….pyc, doraise=True)` 编译，各退出码 0、输出 `compiled OK`（产物只落临时目录）。之后 `find . -newermt '2026-12-17 03:56:28'`（排除 .git、.venv、node_modules）为空，复审期间工作树没有任何文件被写。
4. 门禁 3：`git diff --check` 退出码 0、无输出；`git diff --cached --check` 退出码 0。未跟踪的新文件 git 不查，另查结果是行尾空白 0 行、制表符 0 行、以换行结尾。
5. 只动了测试：`git status --short -- tradingagents/` 与 `git ls-files --others --exclude-standard -- tradingagents/` 都为空，`openai_client.py`、`rate_limiter.py` 与 HEAD 的 blob 哈希相同。旧测试文件 HEAD 对工作树做 AST 比较：两边各 68 个函数，只有 `test_truncated_empty_report_is_not_a_vote_for_the_research_manager` 变了，新增 2 句断言、删除 0 句、装饰器不变；diff 只有一个 hunk（`@@ -284,4 +284,16 @@`）。
6. 改动前基线（副本 1，把旧测试文件换成 HEAD 版本、把新文件挪走）：两文件门禁退出码 0，末行 `144 passed in 37.24s`。收集数：旧文件 107、限流器 37、新文件 16（走真实库 8、异步并发 1、线程侧 2、分块正文 2、裸文本 3），与文档的 144、160、16 一致。
7. 卡面前提：HEAD 版本的旧共识断言确实没有区分力。HEAD 测试文件去掉 `assert report == ""` 再加下面的 R01，`test_truncated_empty_report_is_not_a_vote_for_the_research_manager` 通过；换成候选文件（同样去掉那一句）则变红。
8. 变异（我自己的脚本 `mutate_review.py`，副本 2；每个变异先要求替换串恰好命中一次，再跑三文件门禁，然后还原并校验 sha256）。共 17 个，16 个变红，1 个是挂起探针：
   - R01 `astream` 截断分支 `if has_text` 改恒真：3 条红，本卡改的那条红在第 282 行 `assert report == ""`。
   - R02 等于 R01 再删掉 `assert report == ""`：该用例仍红，红在第 300 行（原 301 行）`assert None == '<!-- CONSENSUS_WEIGHT…'`。
   - R03 等于 R01 再删掉末尾的共识等式：仍红，红在第 282 行。R03b 把三句共识断言全删，结果同 R03。
   - R04 `_get_async_semaphore` 去锁：1 条红，`TestAsyncSemaphoreFirstUse::test_simultaneous_first_use_gives_every_thread_the_one_semaphore`。
   - R05 异步去写回：9 条红，新文件 2 条（异步并发、两侧同时）、旧文件 3 条、限流器 4 条。
   - R06 异步去锁内二次判断：1 条红，异步并发。
   - R07 `configure_semaphore` 去锁：2 条红，`TestThreadSemaphoreFirstUse` 两条。
   - R08 线程侧去二次判断：3 条红，线程侧两条加旧文件 `test_env_var_only_counts_before_the_semaphore_exists`。
   - R09a、R09b `invoke` 对分块列表也标注（前者 `marked = bool(content)`，后者正经往列表里追加一块）：各 2 条红，`TestTruncatedBlockContent` 两条。
   - R10 `astream` 不把空白算作已写出正文：1 条红，`test_bare_text_is_flagged_and_reads_the_same[whitespace]`。
   - R11 超时不再重试：10 条红，新文件 5 条（四种超时参数化加 `test_timeout_twice_gives_up_after_the_one_retry`），旧文件 `TestClassifyError` 4 个参数加 `test_total_retry_time_is_bounded`。
   - R12 `openai.APIError` 变成可重试：1 条红，`test_error_event_as_the_first_event_is_raised_as_is`。
   - R13 异步信号量写死默认上限：4 条红，全在旧文件与限流器，新文件的异步并发用例没红（见发现）。
   - R14 异步侧不把解析值记进 `_max_concurrent`：2 条红，旧文件 `test_async_and_thread_semaphores_share_one_limit` 与新文件异步并发。
   - R15 `ValueError` 变成可重试：1 条红，`test_empty_stream_body_is_raised_as_is`。
   - R16 超时预算从 1 次改成 2 次：1 条红，`test_timeout_twice_gives_up_after_the_one_retry`。
   - R17 挂起探针，`_get_async_semaphore` 把不可重入的锁拿两次：用例判失败但进程不退出（见发现）。
9. 并发可靠性（副本 1，每轮一个进程）：三条并发用例各单独连跑 20 次，`ok=20 bad=0`；新文件单独 5 次都是 `16 passed`；其余 13 条在前、并发三条在后，5 次全过；并发三条在前、其余在后，5 次全过（收集顺序已核对）；四种跨文件顺序各 3 次，依次是限流器、旧文件、新文件 `160 passed`，新文件、旧文件、限流器 `160 passed`，限流器、并发三条、其余 `53 passed`，新文件、旧文件 `123 passed`；三条并发用例同进程连跑 20 次，全是 `3 passed`。
10. 相关回归（副本 1）：除门禁三个文件外，引用 llm_clients 或两条标注的测试文件共 11 个，我跑了其中 10 个（没跑 `tests/test_hy008_half_year_e2e_acceptance.py`），带着我的断网护栏一起跑，`2 failed, 762 passed`，那 2 条失败是 `tests/test_upstream_1215_002_truncated_plan_downgrade.py` 与 `tests/test_upstream_1215_003_stream_gap_flags.py` 各自的 `TestNetworkGuard::test_name_resolution_and_create_connection_are_stopped`，原因是我的护栏先于它们的自测把 `socket.create_connection` 换掉了；这两个文件不带我的插件重跑，退出码 0，末行 `173 passed in 1.90s`。
11. 走真实库的探针（`probe_retry_origin.py`，第一步断言护栏生效，第二步断言 `rate_limiter` 是从副本导入的），退出码 0。四种超时各一次：请求数 2、sleep 1 次、延迟 2.0，调用栈自下而上是 `rate_limiter.py:319 astream_with_retry`、`openai_client.py:151 astream`，栈上没有 openai SDK 的帧，llm、同步、异步三处 `max_retries` 都是 0。反事实（同一个客户端把 `max_retries` 设成 2）：请求数 6、sleep 5 次，其中 4 次来自 openai SDK。error 事件在首条与流中、空响应体：请求数都是 1、sleep 0 次，分别抛 `openai.APIError` 与 `ValueError: No generation chunks were returned`，日志有 `Non-retryable error`。
12. 任务解析器（只读）：`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`，退出码 0，`Blocking problems` 与 `Metadata-invalid cards` 都是空。

## 发现

建议级 6 条，没有阻断级。

- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_001_llm_resilience_followup.py:204 — 被测代码真的死锁时，这条“无死锁”断言会让用例判失败，但进程退不出去，门禁表现为挂起而不是变红：工作线程是非守护线程（第 198 行；线程侧第 243 至 246 行、两侧第 288 至 289 行同样），join 超时后断言失败，解释器退出时要等它们结束；证据：把 `_get_async_semaphore` 改成 `with _semaphore_lock, _semaphore_lock:` 后单独跑这条用例，pytest 在第 123 秒打印 `test_upstream_1215_001_llm_resilience_followup.py:204: assert not True` 与 `1 failed in 122.82s (0:02:02)`，第 615 秒我列进程时它还在，约第 631 秒被我杀掉；不带 `-s` 的两次同样在 200 秒、290 秒内不退出；未变异时同一文件 `16 passed in 2.2s`；建议让直接调用的线程成为守护线程且不经默认执行器（执行器的线程在解释器退出时也会被等待），使死锁时进程能以失败退出；修复方式我没有实测；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_001_llm_resilience_followup.py:209 — 异步侧并发用例只断言 `rl._max_concurrent == 4`，没有断言异步信号量本身的许可数，“上限一致”在这一侧只落到了模块变量上；证据：把 `_get_async_semaphore` 改成 `asyncio.Semaphore(DEFAULT_MAX_CONCURRENT)` 后跑三文件门禁，变红的 4 条全在别处（`tests/test_llm_rate_limiter.py::TestAsyncSemaphoreContention::test_async_semaphore_serial_order`，旧文件 `TestMaxConcurrencyEnv` 三条），本用例仍是绿的；线程侧那条有连续拿四次、第五次拿不到的断言，异步侧缺对应的一句；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_001_llm_resilience_followup.py:405 — 用例把“只有空白或标点的截断正文在研究总监计票里算一票（中性）”钉成了现状，但这条现状没有像三条已知边界那样写进 DEVLOG 留给孟定：一个没写出任何有效内容的回答仍在共识里占一票，和 UPSTREAM-1208-003 修掉的“空报告算一票”是同一类问题；证据：第 405 行 `assert with_notice != without_report  # the bare text is a vote of its own`，类说明第 374 至 378 行写明 these still count as a vote，计票处 `/Users/maybee/TradingAgents-AShare/tradingagents/agents/managers/research_manager.py:68-73` 非空即计票；DEVLOG 本卡条目“三条已知边界的现状”里没有这一条；卡面描述第 (4) 点自己写了“它们仍被研究总监计票并触发基本面门禁，改动前就如此”；建议补进已知边界或另立卡；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1215-001-20261217-035225/task.md:19 — 运行档案第 3 节把“改动后三个文件 160 passed（新文件 16 条）”记在 `proto/gate-copy-r1.txt` 名下，该文件实际记的是 `158 passed, 1 warning in 37.44s`，新文件单独那一行是 14 个点；证据：读 `proto/gate-copy-r1.txt` 原文；160 出自 `proto/gate-copy-d.txt` 与 `proto/gate-copy-e.txt`，我自己跑出 144 变 160，数字本身成立，只是引用错位；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1215-001-20261217-035225/task.md:20 — 第 3 节称“变异（`proto/mutation-r1.txt`、`proto/mutate_r1.py.txt`），10 个全部变红”，但 `mutation-r1.txt` 只有 M01 至 M08 八个，线程侧两个（M09、M10）的结果只在 `proto/mutation-d.txt`（HEAD b3d3e12 那次），归档的 r1 输出与归档的脚本对不上；证据：两份输出里以 M 开头的条目分别是 8 个与 10 个，`mutate_r1.py.txt` 的变异表是 10 项；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1215-001-20261217-035225/reviewer-brief-r1.md:38 — 派发说明四.8 说 UPSTREAM-1215-002、UPSTREAM-1215-003 的用例“都在这个旧文件里”，不成立；证据：`grep -c "UPSTREAM-1215-002\|UPSTREAM-1215-003" tests/test_upstream_1208_003_llm_resilience.py` 得 0，这两张卡的用例在 `tests/test_upstream_1215_002_truncated_plan_downgrade.py` 与 `tests/test_upstream_1215_003_stream_gap_flags.py`；我改按这两个文件跑了回归，见门禁第 10 项；verified

## 未覆盖

- 三条已知边界（卡面写明只记不改），逐条核实仍成立：
  - 服务端在 `[DONE]` 之前干净关闭连接：`tradingagents/llm_clients/openai_client.py:32-35` 的启用地址只有智谱 coding 端点与 `https://api.deepseek.com`，其它地址走 `_log_interruption`（同文件第 49 至 58 行）只告警不标注。与 DEVLOG 所写一致。
  - 收尾分片被库丢弃：确切条件是 `choice["delta"] is None`（langchain-openai 1.1.9 的 `chat_models/base.py:1125`，DEVLOG 引的行号准确），`delta: {}` 不丢。我的探针：`delta {}` 加 `finish_reason=length` 得到 TRUNCATED_NOTICE；`delta null` 时在 `https://example.invalid/v1` 没有标注、只有 `[LLM Interruption]` 告警，在 `https://api.deepseek.com` 得到的是 INTERRUPTED_NOTICE，也就是一次截断被标成了中断。UPSTREAM-1215-003 留下的两段真实流样本，收尾分片的 delta 都是对象（`{"role": …, "content": ""}` 与 `{"content": "", "reasoning_content": null}`），采样到的两个提供方不受影响。建议 DEVLOG 把“delta 为空”写准为“delta 为 JSON null”；孟定这条边界时，把启用地址上“截断被标成中断”的情况一并考虑。
  - 截断的最终决策仍按正文解析：UPSTREAM-1215-002 是 done、UPSTREAM-1215-007 是 proposed（`docs/TASKS.md` 第 911、1003 行），与 DEVLOG 一致；前者的用例我跑了回归，通过。
- 检查项 5（error 事件作为首条事件时不重试）：用户看到的是分析失败，属于 fail-closed，不会产出错误结论；但同一个上游错误以 HTTP 500 返回时会重试一次、以流内 error 事件返回时一次都不重试，两者不一致。我认为值得在本卡之外另立一张卡由孟定，不算本卡缺陷。提醒一点：新用例 `test_error_event_as_the_first_event_is_raised_as_is` 把这个现状钉住了，将来若改成首条是 error 事件也重试，要同时改这条用例。
- 越过 pick order：本卡领卡时是 ready、`human_gate: false`、依赖 UPSTREAM-1208-003 已 done，dry-run 没有 Blocking problems，状态是经 `write-status` 写的，规则里没有要求人工会话必须领 pick order 的第一张，换序在卡面登记与 `DATA-015-R1` 的登记里都写了。我没看到违规之处；越过一张优先级为 P2 的 `DATA-015-R1` 是否可接受，以及没用 `claim --run-dir` 少掉的锁与运行目录记录要不要补，由孟定。
- 授权：说明第七节引的那句话是主会话的转述，我无法核实。本次复审在本机 03:56 至 04:38 之间进行，不在 14:00 至 18:00 内。
- 没做或做不了的：
  - 没跑全量 `tests/`（按约束）；相关回归的 11 个文件里 `tests/test_hy008_half_year_e2e_acceptance.py` 没跑。
  - 没有重拍 `scripts/subagent_guard.py protected` 快照，改用元数据扫描：`tradingagents/prompts`、`tradingagents/portfolio`、`eval_results`、`logs` 下 12-17 03:50 之后没有文件被写，`.env*` 的修改时间都在几个月前，`tradeflow.db` 是 12-16 16:21，`tradingagents.db` 是 09-30。是否被读过，元数据判断不了。
  - 分块用例里的 `pytest.warns(UserWarning, match="Pydantic serializer warnings")` 把用例耦合在库自己发的那条警告上：库升级后若不再发这条警告，用例会以 DID NOT WARN 变红，而被钉的行为（分块正文原样、不标注）并没有变。我没能模拟出这种升级（pydantic-core 的警告不经过 Python 层的 `warnings.warn`，拦不到），只记为未验证的风险，不算发现。
  - 并发用例的 20 次循环只在本机、中等负载下跑过（负载均值约 1.5 至 2），没有做极端的 CPU 饥饿。
  - 实现工的返回没有评（按约定不作为证据）。`task.md` 自述已删的 `/tmp/ta001_w.txt`，我核对过现在不存在。
- 范围外的观察（与本卡 diff 无关，供主会话参考）：
  - `tests/test_llm_rate_limiter.py` 自己的 fixture 在每条用例后把 `_max_concurrent` 留成 3，是既有行为；本卡的新旧两个文件各有 autouse fixture 在用例前重置，不受执行顺序影响。
  - 相关回归里 `tests/test_price_intent_contract.py` 会对 `127.0.0.1:7897` 做 2 次 `getaddrinfo`（像是读到了本机的代理设置），被我的护栏拦下后用例照常通过。
  - `/tmp` 下还留着主会话的四个原型副本 `/tmp/ta-proto1215-001b`、`c`、`d`、`e` 和 11 个 12-15 的 `ta-isolated.*` 目录；我自己三次被杀的运行留下的三个 `ta-isolated.*` 已删。