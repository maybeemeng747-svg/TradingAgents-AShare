FAIL

## 门禁

全部在 `mktemp -d` 的仓库外副本里跑（候选 = 工作树 rsync；干净 HEAD = 同一副本把五个已改文件换回 `git show HEAD:`），副本内运行，经 `scripts/isolated_pytest.sh … -q --no-header -p no:cacheprovider -p nonet_plugin -rf`，外加 `sandbox-exec` 禁网作第二层。每条命令都写 `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard`。每次输出都有 `TA_NONET_GUARD: effective` 那一行；沙箱自检对 127.0.0.1:7897 建连得 `PermissionError`；第一步断言 `cn_astock_provider.__file__` 落在副本内，另用一个只在副本里的 pytest 插件在 pytest 进程内再断言一次。

候选副本三个文件的 sha256 与 `round1/target-sha256-r1c.txt` 逐字一致（provider `54f22713…`、测试 `0543774a…`、conftest `0ae4788c…`），范围指纹与 `scope-before-review-r1.txt` 相同。HEAD `4b51f235`，暂存区 0 个文件。

| 命令 | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 新文件 `tests/test_upstream_1208_005_em_throttle.py`（候选） | 0 | `204 passed in 2.71s`，`blocked attempts = 0` |
| 卡的门禁，`gate-files.txt` 16 个文件（候选） | 0 | `1084 passed, 2 skipped in 44.75s`，`blocked attempts = 28` |
| 卡的门禁，16 个文件（干净 HEAD） | 0 | `964 passed, 2 skipped in 46.91s`，`blocked attempts = 28` |
| 相关回归，`related-files.txt` 81 个文件（候选） | 1 | `3 failed, 4016 passed, 2 skipped, 26 warnings in 118.77s (0:01:58)`，`blocked attempts = 64` |
| 相关回归，81 个文件（干净 HEAD） | 1 | `3 failed, 4016 passed, 2 skipped, 26 warnings in 118.58s (0:01:58)`，`blocked attempts = 64` |
| 全量，候选，两层断网，副本不带 `.venv` | 1 | `24 failed, 16054 passed, 21 skipped, 238 warnings in 482.12s (0:08:02)`，`blocked attempts = 647` |
| 全量，干净 HEAD，同上 | 1 | `23 failed, 15935 passed, 21 skipped, 238 warnings in 481.36s (0:08:01)`，`blocked attempts = 647` |
| `tests/test_v010_small_cap_trial_v2_acceptance.py` 单独跑：候选 3 次、干净 1 次、另一份同字节副本 1 次 | 均 0 | `35 passed`，各 `blocked attempts = 1` |
| `git diff --check`（工作树，只读） | 0 | 无输出 |
| `python -m py_compile` 三个文件（产物进临时前缀） | 均 0 | 各自退出码 0 |
| `scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（候选副本内） | 0 | Blocking problems 与 Metadata-invalid 两节都是 `(none)` |

- 相关回归的三条失败两边逐条相同：`test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
- 全量：候选比干净 HEAD 多一条 `test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`，机制是 pytest 收集 unraisable 异常时自身 `RecursionError`（GC 时机），与上一张卡复审员第 1 次全量遇到的是同一条；那趟全量与我的变异批次并行。该文件单独跑 5 次都是 `35 passed`。passed 数 16054 = 15935 + 120 − 1。我的候选全量是 24 而 MAIN 会话是 23，差的就是这一条。
- 工作树：结束时 HEAD、暂存区、三个文件指纹、`git status`（与 `status-before-review-r1.txt` 相同）与开始时一致；`find -newer` 没有任何工作树文件在我运行期间被写；没有在工作树里跑测试，没有读 `.env`，没有碰数据库、`eval_results/`、`logs/`。临时副本、脚本、被强杀运行留下的 2 个 `/tmp/ta-isolated.*` 已删除。

上一张卡第 2 轮九条建议级，逐条用我自己的变异与探针重做（变异都只跑新文件，护栏行齐全）：

- 其它错误状态码被写成无数据：收口。干净 HEAD 副本上 404、500、503 配 JSON 体，12 个方法里 10 个落无数据文案（涨停池、个股新闻落失败文案）；候选上 404、500、503、429、403 全部 12 个落失败文案，前三种只问 1 次。把新抛错改回原样交回：`74 failed`。
- 在途无上限：机制收口（整个去掉名额 `2 failed`；名额挪到排节流之后 `1 failed`；12 个占 CPU 的进程压着仍然 `2 failed`，0.3 秒的否定断言没有假通过）。线上接线没有用例，见发现第一条。
- `_em_wait` 空转：收口。`wait <= 0` 改成 `< 0`：`140 failed, 64 passed in 15.86s`，不再挂死；conftest 睡眠换成不推进时钟的空函数：`29 failed in 2.39s`；`_EM_MAX_STALLED_SLEEPS` 改成 3：`1 failed`。真时钟下 `now > slept_from` 每次睡醒都成立，不会误报。
- AST 子串误报：收口。`TRANSPORT_WORD` 改回子串匹配 `3 failed`；`http_headers.get`、`sort(key=headers.get)`、`r.request.url` 都不算。
- AST 漏报：卡面点名的七种写法都认了（`_akshare_call` 恒返回 `None` `6 failed`；`named_transport_method` 恒返回 `False` `4 failed`；去掉 `Connection`、去掉改名导入的根名、去掉 `MODULE_PATHS` 例外各红）。真实 provider 文件的读出结果与 `OUTSIDE_THE_ENTRY`（9 处）、`ENTRY_CALLS`（11 个函数）逐条相同。残余见发现。
- `get_fundamentals` 没用例：收口。东财分支 `except Exception` 改成 `except ValueError`：`2 failed`。两条用例对腾讯、巨潮的打桩完整，新文件全程拦下 0 次。
- 文件头与 conftest docstring：收口。conftest 夹具整个去掉时 `test_without_a_clock_the_entry_does_not_sleep_for_real` `1 failed in 6.08s`（整份文件会超过 120 秒，是真等待不是挂死）。
- 没有排队、等待有方差：`_em_wait` docstring 115 至 118 行写明，不实现先来先服务。
- 上一张卡入库时已改的三处文档：本卡没有再动。本卡 DEVLOG 的“12 个里有 10 个”与我干净 HEAD 的探针一致。

其它探针：

- 名额与节流的先后（真实线程、真时钟、`python -S`，间隔 0.05 秒、抖动 0、16 线程各 5 次、每个应答 0.6 秒，三次）：出厂顺序 `sends=80 peak_in_flight=10 min_gap=50.0/50.0/50.1ms`、低于间隔的 0 次；换成先排节流再取名额：`min_gap=29.3/40.8/38.4ms`、低于间隔的各 18 次。docstring 里那句有探针支撑。
- 持续 403、16 线程各问一次、出厂退避（2 秒、4 秒）：16 个全部以 `HTTPError` 结束，共 48 次发送，最先 6.10 秒、最后 13.00 秒结束，结束后名额 10 个全空，没有死锁或漏还。
- 新文案的下游分类：503、404、500 的各方法文案、`Global news unavailable: eastmoney: HTTPError`、基本面的 `NotImplementedError` 文案、空转 `RuntimeError` 落回的文案，`_is_failure_result` 为真，`_infer_source_status` 为 FAILED，`classify_source_status` 为 FAILED 且 `_detect_rate_limited` 为假；429 的文案被标成限流。没有被误判成限流或无数据的。
- 状态码类型：`np.int64(500)`、`"500"`、`None`、`True`、`503.0` 原样交回，`503` 抛错、`399` 交回，与卡面“只认 int”一致。

## 发现

- [P2] tests/test_upstream_1208_005_em_throttle.py:89 — 在途上限的线上接线没有任何用例钉住：`clock` 夹具（89 行）与 `TestInFlight._install`（415 行）都用自建的 `threading.Semaphore(provider._EM_MAX_IN_FLIGHT)` 顶掉模块级的 `_em_slots`，provider 第 96 行 `_em_slots = threading.Semaphore(_EM_MAX_IN_FLIGHT)` 改成任何容量都不红；证据：改成 `Semaphore(1000)`，新文件 `204 passed in 2.05s`，卡的门禁 16 个文件 `1084 passed, 2 skipped in 44.59s`；改成 `Semaphore(1)`，新文件 `204 passed in 2.07s`；对照探针（不替换 `_em_slots`，15 个线程、应答扣住不放，同一命令）：候选到传输层 10 个，两个变异分别是 15 个与 1 个；`_EM_MAX_IN_FLIGHT` 这个数有 `cap == 10` 钉着，钉不到线上那个对象，主会话的 44 个变异里名额一组只动了 `_em_get` 里的 `with` 行；时钟那一组专门加了 `TestTheRealClock` 防同类问题，名额没有对应的一条；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:157 — “退避的 2 秒、4 秒里名额不释放”在卡面与注释（88 行）里都写成有意的取法，但没有用例；证据：把 `_em_get` 改成每次发请求前取名额、退避睡眠前归还，新文件 `204 passed in 1.98s`；在途请求的上限在这个变异下仍成立，只是覆盖缺口；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:289 — 空转防护本身失效时新文件不是变红而是挂死：`_frozen` 的假睡眠没有次数上限，把 `slept_from = now` 改成 `None` 后计数永远清零，`test_sleeps_that_leave_the_clock_where_it_was_end_in_an_error` 空转不止；证据：该变异 90 秒被杀、没有任何失败输出（主会话档案里“时钟不动也算走动，表现为挂死”是同一类）；让假睡眠在 `_EM_MAX_STALLED_SLEEPS + 1` 次后抛错即可变红；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1142 — 读法有两处误报：`visit` 只认 `ast.FunctionDef`，`async def` 里的请求记在 `<module>` 名下；`requests.Session` 作为类型标注或出现在 `isinstance` 里也被记成一次请求（`named_transport_method`，1132 至 1139 行）；证据：`def fetch(s: requests.Session, url: str): return s.get(url)` 与只做标注不调用的 `def make(s: requests.Session): return s` 经 `_requests_made` 都多出一条 `('Session', None)`；`client = httpx.AsyncClient(); await client.get(url)`（在 `async def` 里）得到 `('<module>', 'get', None)`；真实 provider 文件现在没有 async 函数、没有这类标注，今天不触发；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:972 — 仍有自然的发请求写法读不到，也没列进 `KNOWN_NOT_SEEN`：`session.send(prepared)`（`send` 不在 `WAYS`）、小写的 `requests.session()`（`WAYS` 只有 `Session`）、`fn = getattr(requests, "get")` 再 `fn(url)`（只有当场调用的 getattr 才算）；证据：三段源码经 `_requests_made` 都是 `made=[]`，对照 `requests.Session()` 至少记一条 Session、`getattr(requests, "get")(url)` 记一条 get；现有四条 `KNOWN_NOT_SEEN` 逐条属实；verified
- [P3] docs/DEVLOG.md:13 — 数字与文件对不上：DEVLOG 第 13 行与运行档案 task.md 第 49 行写“自测从 16 + 9 条扩到 32 + 19 条，加 4 条”，文件里 `SENDING` 33 条、`NOT_SENDING` 17 条、`KNOWN_NOT_SEEN` 4 条；task.md 同一行写“时钟不动的 7 条”，收集到的是 8 条（DEVLOG 写 8 条，是对的）；证据：`--collect-only -q` 计数 33、17、4、8，用 AST 直接数列表长度相同；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:86 — 注释把没有联网实测过的东财行为写成事实：“调用方认得的无数据应答都是 200 加空结果，4xx 或 5xx 不是”，未实测这一点只写在运行档案 task.md 第 81 行；若东财在某条正常路径（代码不存在、退市、非交易日）用 4xx 表示无数据，这条路径会从无数据文案变成失败文案并降级到下一家（是 fail-closed，不是错数据）；证据：离线无法验证东财的真实应答，只能确认注释是陈述句、没有保留档案里的 caveat；verified

## 未覆盖

- 东财线上的真实行为没有实测（不联网）：无数据时回什么状态码、拒绝体是 JSON 还是 HTML、会不会带 `Retry-After`。发现里关于注释的那一条只能核实措辞，不能核实真伪。
- 全量 23 条既有失败只确认了集合与干净 HEAD 逐条相同、没有一条涉及本卡三个文件，没有逐条追根因；候选多出的那条只确认单跑不复现。
- 卡面与 DEVLOG 列的“没有做的”，核实仍成立，认可不计发现：5xx 不重试；被持续拒绝后没有全局冷却、不读 `Retry-After`；后端与调度器是两个进程，名额与节流各算各的，合计速率与在途数都可以到两倍；先来先服务不做；读法不防故意绕过；复用 Keep-Alive 会话不做；`cn_eastmoney_financial_provider.py` 不在范围。入口之外的五处请求（百度 K 线、新浪财报、财联社、同花顺北向、巨潮公告）同样不看状态码，既有、不在本卡范围。
- 0.3 秒否定断言只在 12 个占 CPU 进程的负载下核过，没有在真正饱和的机器上核。
- 持续 403 的线程探针用的是缩到 0.05 秒的间隔，不是出厂的 1.0 至 1.5 秒；300 秒整轮预算下被遗弃线程占名额的后果只读了代码（每个请求都有 10 至 30 秒超时，最坏多等一个超时加 6 秒退避），没有实测。
- 授权与流程：卡面优先级一行写着“领卡时再问孟要不要提级”，实际领卡时孟不在场、没有问，卡面与 DEVLOG 都写明了；`human_gate` 为 false、状态当时是 ready，孟 20:21 的“继续任务”是否涵盖这张卡我判断不了，提请孟确认。主会话在实现工运行期间写 DEVLOG 的失误记在 task.md 第 5 节，对 diff 没有影响（指纹一致）。
- 探针脚本与输出都放在已删除的副本里，没有另存；本报告里的数字是运行时记下的。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/interface.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/source_freshness_report.py`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/task.md`

完成于本机 01:25 之前，在安全点之前，全程不在 14:00 到 18:00。