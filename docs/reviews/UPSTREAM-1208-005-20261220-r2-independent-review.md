PASS

## 门禁

全部在 `mktemp -d` 的仓库外副本里跑，按派发说明第三节配方复制工作树（带候选）。副本里三个文件的 sha256 与 `round2/target-sha256.txt` 逐字一致（provider `90be5e2f…`、conftest `d7835dfc…`、新测试 `94d0af70…`），范围指纹三个文件与 `scope-before-review-r2.txt` 相同，HEAD `1b52baa`，暂存区为空。每次运行输出里都有 `TA_NONET_GUARD: effective` 那一行；探针启动时先 import 护栏并断言 `cn_astock_provider.__file__` 落在副本内（第一次被断言拦下：脚本放在子目录，包解析到真仓库，只发生了导入、没有执行探针，把副本根前置到 `PYTHONPATH` 后重跑）。

| 命令（副本内，均经 `scripts/isolated_pytest.sh … -q --no-header -p no:cacheprovider -p nonet_plugin`） | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 新文件 `tests/test_upstream_1208_005_em_throttle.py` | 0 | `84 passed in 5.44s`，`TA_NONET_GUARD: blocked attempts = 0` |
| 卡的门禁，`xargs … -rf < gate-files.txt`（15 个文件） | 0 | `884 passed, 2 skipped in 44.18s`，`blocked attempts = 28` |
| 相关回归，`xargs … -rf < related-files.txt`（58 个文件） | 1 | `2 failed, 3064 passed, 2 skipped, 12 warnings in 100.14s`，`blocked attempts = 63` |
| 全量，候选第 1 次，两层断网（`nonet_plugin` 加 `sandbox-exec` 禁网，沙箱自检对 127.0.0.1:1 得 `PermissionError`） | 未单独记录（后台脚本） | `24 failed, 15854 passed, 21 skipped, 238 warnings in 439.89s`，`blocked attempts = 643` |
| 全量，候选第 2 次（重建副本），同上 | 未单独记录（后台脚本） | `23 failed, 15855 passed, 21 skipped, 238 warnings in 533.18s`，`blocked attempts = 643` |
| 全量，干净 HEAD 导出（`git archive HEAD`），同上 | 未单独记录（后台脚本） | `23 failed, 15771 passed, 21 skipped, 238 warnings in 529.40s`，`blocked attempts = 643` |
| `tests/test_v010_small_cap_trial_v2_acceptance.py` 单独跑，候选 3 次、干净 HEAD 3 次 | 均 0 | `35 passed`，各 `blocked attempts = 1`（该文件既有的一次被拦尝试） |
| `git diff --check`（工作树，只读） | 0 | 无输出 |
| `python -m py_compile` 三个文件（副本内，产物进临时前缀） | 均 0 | 三个文件各自退出码 0 |
| `scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（副本内） | 0 | Blocking problems 与 Metadata-invalid 两节都是 `(none)` |
| `scripts/subagent_guard.py protected`（工作树，只读）对比 `round2/protected-after-main-verify-r2.txt` | 0 | `diff` 无输出，25 行逐行相同 |

- 相关回归的两条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，同两条既有失败，都在我跑的干净 HEAD 全量基线里。
- 全量：候选第 2 次与我自己的干净 HEAD 基线的失败集合逐条相同，也与 `proto/full-candidate-r2-proto.failed.txt` 逐条相同；15855 等于 15771 加新文件 84；两次都是 643。候选第 1 次多出的一条是 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`，失败机制是 pytest 的 unraisable-exception 收集（`RecursionError`），不涉及本卡三个文件；同一副本同一命令重跑、干净 HEAD 全量、单独跑 6 次都不再出现，见“未覆盖”。
- 离线性：候选新增或改动的用例在我所有运行里被拦次数与主会话数字相同（新文件 0、门禁 28、相关 63、全量 643），没有新增外连尝试。
- 时序用例稳定性：新文件安静 2 次、10 个占负载进程下 3 次，每次都是 `84 passed`（4.29 到 4.91 秒）、拦下 0；`TestTheRealClock` 那条负载下 0.42 秒（下限 0.1、上限 5）。
- 仓库工作树里没有跑任何测试；结束时 HEAD、暂存区、三个文件指纹、`git status`（与 `status-before-review-r2.txt` 相同）、受保护快照与开始时一致，没有往仓库写任何文件；四份临时副本、探针脚本与输出、四次被强杀运行遗留的 `/tmp/ta-isolated.*` 已删除。

数字核对：新文件 84、拦下 0；门禁 884 与 2、拦下 28；相关 2 与 3064 与 2、拦下 63；全量候选 23 与 15855 与 21、基线 23 与 15771 与 21、都是 643。除候选第 1 次全量多一条偶发噪声外全部复现。`git diff --numstat`（DEVLOG 15/0、TASKS 3/2、conftest 22/0、provider 80/13）与新文件 759 行同档案所记。

第 1 轮三条 P2 与三条 P3 是否收口（我第 1 轮的探针与变异重做）：

- 退避用尽后原样交回：收口。桩恒回 403 与 429 且 `json()` 返回 `{"code":403,"message":"forbidden"}`，干净 HEAD 上落“无数据”的 10 个方法（研报、评级、个股龙虎榜、全市场龙虎榜、融资融券、回购、热门股、全球快讯、个股资金流所在的 K 线之外的各条）在候选上都落回各自既有的失败文案，17 个入口无一再落“无数据”；把拒绝到底的响应原样交回去的变异红 29 条，与主会话的数一致。
- 睡醒后不复查：收口。真实线程探针：间隔 1.1、抖动 0、8 线程各 2 次，最小放行间隔 1.1004 秒（第 1 轮量到 1.0902）；6 个线程槽位相隔 0.2 秒、时钟跳 10 秒后一同醒来，按各自读到的时钟在 10.0、10.2、10.4、10.6、10.8 依次放行，不再挤在同一瞬间；第 1 轮写法的 `_em_wait` 变异红 23 条。
- AST 只认一种写法：收口。第 1 轮六种绕过写法各做一个变异，全部变红（含在已列出的热门股函数背后加一行）。
- 睡眠在锁外：收口，持锁睡恰好红 1 条。打桩文件数目：卡上登记现在是 6 个加 2 个，我自己数的结果相同。DEVLOG 的 300 秒：已改成整轮一个截止时间，与 `data_collector.py` 一致。

对“返回内容契约”的判断：不算改契约，应由本卡做。既有文案一个没改；变的只是“东财持续 429/403 且响应体是合法 JSON 字典”这一失败输入，从“无数据”文案变成各方法既有的失败文案。经 `route_to_vendor`（单 vendor 探针）对外：5 个带结构化标记的方法由“无数据”变成返回其 FAILED 文案，其余方法走 fallback 链，与“非 JSON 拒绝体”时完全相同的既有路径，链尾的 `RuntimeError` 由 `data_collector._safe` 兜成失败文案。这是把一个既有的 fail-open 改成 fail-closed，已在卡上登记 (5) 报孟知悉。

抛错后有没有漏出的路径：逐个走过 11 个东财函数的调用方（`_fetch_hist_df`、`get_fundamentals`、五个走 `_eastmoney_datacenter` 的方法）与每个公开方法，都有 `except Exception`；`route_to_vendor` 与 `_safe_with_vendor` 再各兜一层。把其中 5 个调用方的 except 改窄，对应用例都变红。

## 发现

- [P3] tests/test_upstream_1208_005_em_throttle.py:547 — AST 读法把对象名任意位置含 request、session、opener、http、client、urllib、aiohttp 子串的 `.get`、`.post`、`.open` 都当成请求，以后正常改动会被它拦住，最省事的修法是把假项加进清单；证据：在 `get_news` 里加 `http_headers.get("User-Agent")`、`request_params.get("cb")`、`client_info.get("a")`、`urllib_opts.get("a")` 四个变异各自让 `test_nothing_reaches_a_transport_outside_the_entry_but_the_eight_listed_requests` 变红，对照 `params.get` 与 `plain_headers.get` 仍 84 passed；直接调 `TRANSPORT_NAME.search` 对 `client_id`、`http_status`、`session_state`、`opener_args` 都为真；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:540-543 — 读法有漏报，文件头的边界声明大体属实但有两处与“防普通笔误”不符：`http.client.HTTPConnection(...).request(...)` 不认，而头里写着认 a client library；AKShare 只认 `import akshare as ak` 下的 `*_em`，不带 `_em` 的东财接口（如 `ak.stock_zh_a_hist`）是自然写法却放行；证据：新增函数分别写 `functools.partial(requests.get)(url)`、`importlib.import_module("requests").get(url)`、`__import__("requests").get(url)`、`getter = requests.get; getter(url)`、`http.client.HTTPConnection(...).request("GET", ...)`、`ak.stock_zh_a_hist(...)`、`import akshare as aks; aks.stock_zt_pool_em(...)`、`from akshare import stock_zt_pool_em` 直接调用、`requests.get.__call__(url)`，以及在已列出的研报函数里 `_probe = session.get; _probe(url)`，十个变异全部仍 84 passed（import 齐全）；`from urllib.request import urlopen as uo`、`PoolManager().request`、`build_opener().open`、新函数里 `requests.Session()` 都被拦；建议把这几类写进文件头或在自测旁列为已知不认，并补上不带 `_em` 的东财接口；verified
- [P3] docs/TASKS.md:682 — “复审记录”写“AST 读法认所有能发请求的写法并加自测”，与文件头自己声明的“防普通笔误，不防故意绕过”和上条的实测不符，是把没做到的事写进了任务真源；`docs/DEVLOG.md:10` 的“字典的 `.get` 不算”对上上条那四类名字也不成立；证据：同前两条的变异结果；verified
- [P3] docs/DEVLOG.md:10 — 写“13 个 provider 方法在拒绝体是 JSON 的 429/403 下各自落回失败文案”，代码里 `REFUSED_CALLS` 是 12 个（各 429 与 403 一遍，共 24 条），`get_global_news` 是另一条只在 403 下、断言也不同；运行档案 `task.md:104` 同句；派发说明 r2 第 25 行写的是 12 个，与代码一致；证据：`grep -c` 该列表 12 行，84 条用例逐类相加为 7+4+11+4+28+1+1+28；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:102-109 — `_em_wait` 的循环对“睡眠不推进时钟”没有任何防护，时钟与睡眠一旦不配套就忙等挂死而不是失败，pytest 没有逐条超时；证据：把 `wait <= 0` 改成 `wait < 0`，新测试文件挂死 45 秒被杀（虚拟时钟下睡醒后等待恰为 0.0 是常态）；conftest 夹具的睡眠换成不推进假时钟的空函数，一条不用 `clock` 夹具的拒绝用例挂死 45 秒被杀；线上出厂是 `time.sleep` 加 `time.monotonic`，时钟回拨 5 秒与一个 ulp 的等待两个探针都正常返回，不触发；建议给循环加最大轮数或给节流测试加超时；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:412-425 — `_eastmoney_stock_info` 被持续拒绝时 `get_fundamentals` 的兜底没有用例钉住，是 11 个东财函数里唯一没有的那条；证据：把 `get_fundamentals` 东财分支的 `except Exception` 改成 `except ValueError`，新文件仍 84 passed，而同样改 `get_zt_pool`、`get_global_news`、`_fetch_hist_df`、`get_lhb_detail`、`get_research_report` 各红 1 到 2 条；探针里该路径落回 `errors` 列表（`eastmoney push2: HTTPError`），不把拒绝当数据；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:126-127 — 入口只把 429 与 403 当拒绝，其它错误状态码配 JSON 字典体仍原样交回，调用方照样写成“正常无数据”，文档只写了“封禁响应只认 429 与 403”，没写这条会怎样；证据：桩回 500、502、503、404 配 `{"code":"503","message":"service unavailable"}`，候选上研报、评级、股东变动、个股龙虎榜、融资融券、回购、热门股、全球快讯、个股资金流、板块资金流各 1 次请求后落无数据文案，只有涨停池落失败；干净 HEAD 上同形，卡面未要求，属既有路径，建议写进文档或另立卡；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:5-6 — 文件头仍写 conftest 已把睡眠换成 no-op，是第 1 轮夹具的描述，与第 2 轮的虚拟时钟夹具不符；证据：`tests/conftest.py:166-168` 睡眠推进假时钟；verified
- [P3] docs/task_runs/UPSTREAM-1208-005-20261220-102421/task.md:39 — “整轮取数的预算是每个数据源 300 秒”是第 1 轮发现点名的错句，本轮 DEVLOG 改准了，但本档案第 108 行只说 DEVLOG 改了，没有按档案自己的规则另起一行更正这一句；证据：`data_collector.py:70-74` 与 726-728 行对所有 future 用同一个 deadline；verified

不构成发现的核实结果，供主会话核对：

- 虚拟时钟夹具：全仓库只有 conftest 与新测试碰 `_em_*` 四个名字，没有用例依赖 provider 里的节流真实时间；`_rate_limit` 与研报评级翻页的 `time.sleep(0.3)` 仍走真实时间，夹具不碰。`TestTheRealClock` 仍在走真实路径：把出厂的睡眠接成 `time.monotonic` 或把时钟接成 `time.time`，各恰好只有这一条变红。去掉夹具里的 `_em_next_at` 置 0，新文件仍 84 passed，这行不改变可观察行为，属防御性代码。夹具换回第 1 轮的“真时钟加空睡”：那条用例空转约 5 秒后变红，与主会话的说法一致。
- 循环复查：没有空转或死循环的线上输入。`wait` 为一个 ulp 时睡一次即返回；抖动为 0 时恰在 1.000000 秒后放行。公平性：16 线程各 5 次、间隔缩到 0.05 秒，80 次全部放行、16 个线程全部完成，没有线程一直抢不到，但没有排队，最长的连续等待是 37 次别人的放行，完成时间分散 3.11 秒；线上总时长只由槽数决定，文档没提这个方差。
- 残余（放行后被拖晚）：实测仍在，线程 A 放行后拖 1.15 秒发出、B 在 1.3 秒放行即发，两次实际发送相隔 0.153 秒。我认可不改码的处置：放行速率上限是每 1.1 秒一个，任意窗口内的请求数不会超过窗口长度除以 1.1，偶发挨得近形不成卡面引用的每秒 5 次；要堵只能持锁发请求，等于把东财请求串行化。provider 注释、docstring、conftest、卡、DEVLOG、task.md 的说法口径一致（都写放行时刻）。
- 下游按文字消费：新文案里的 `HTTPError`、`*_FAILED`、“获取失败”在 `_is_failure_result`、`_infer_source_status`、`fund_lhb_health`、`source_freshness_report` 下的分类，与同一方法在“非 JSON 拒绝体”下的既有失败文案相同；429 的文案还会被 `source_freshness_report` 标成限流。没有下游从 raw 文本里正则抽取 URL。
- 变异合计约 60 个：第一批 20 个、第二批里行为 9 个、AST 与夹具 25 个、修正运行器后重跑 9 个，除上面点名的存活者与 B27 外全部变红；运行器处理多处编辑时曾后一处覆盖前一处，受影响的 9 个已重跑，结论以重跑为准。

## 未覆盖

- 候选第 1 次全量多出的那条（`test_v010…::test_review_carries_next_day_feedback`）：机制是 GC 时机决定归属的 unraisable-exception 噪声，重跑不复现，不涉及本卡文件；我没有定位那个 unraisable 异常的来源，不能完全排除 conftest 夹具改变了对象分配节奏、从而移动了噪声落点的可能。
- 在途请求数没有上限：核实成立，东财响应接近超时时在途可到十几个，高于卡面引用的并发 10；一个上限为 10 的信号量就能低成本补上，卡面验收未要求。
- 被持续拒绝后没有全局冷却、不读 `Retry-After`、跨进程各算各的：核实成立。整轮超时后被遗弃的取数线程仍占槽位、下一轮的东财请求排在它们后面，只读了 `data_collector.py`。
- 既有缺口（不在本卡范围，本卡没有改变）：`get_news` 与 `get_insider_transactions` 的失败文案（`News unavailable`、`Insider transactions unavailable`）既不在 `_FAILURE_RESULT_PATTERNS` 里，也不被 `_infer_source_status` 识别为失败，在候选与干净 HEAD 上都以 `HAS_DATA` 进入证据快照；`get_stock_data` 的失败字符串同样不被 `route_to_vendor` 当失败、不会 fallback。
- AST 读法不防故意绕过（`functools.partial`、`importlib`、`__import__`、`__call__`、赋值再调）：文件头已声明，核实成立，建议写明即可。
- 复用 Keep-Alive 会话不做、`cn_eastmoney_financial_provider.py` 不在本卡范围、后端与调度器没有重启：认可，未审、未动。
- 全量 23 条失败只确认了集合与干净 HEAD 及主会话记录逐条相同、没有一条涉及本卡文件，没有逐条追根因。
- 线上实际行为没有实测：不联网，真实东财的拒绝体是 JSON 还是 HTML 未知；Tushare 不可用时一轮多等多久只有读代码的推算（十几次东财调用乘 1.3 秒，远低于 300 秒）。
- 探针脚本与输出都放在已删除的副本里，没有另存；本报告里的数字是运行时记下的。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/interface.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py`
- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-20261220-102421/task.md`

完成于本机 13:35 之前，在安全点之前，全程不在 14:00 到 18:00。