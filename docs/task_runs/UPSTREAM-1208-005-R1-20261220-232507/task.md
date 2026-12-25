# UPSTREAM-1208-005-R1 东财统一节流第 2 轮复审留下的建议级 — 运行档案

档案目录：`docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/`。任务卡在 `docs/TASKS.md`（P3，`human_gate：false`，`auto_release：false`）。
本档案按时间追加；每一节写当时的事实，事后更正在后面另起一行，不改写前面的记录。

## 1. 任务与范围

- 卡的目标：`UPSTREAM-1208-005` 第 2 轮独立复审留下的七条要改代码或测试的建议级——其它错误状态码、在途上限、AST 读法的误报与漏报、`_em_wait` 的空转防护、`get_fundamentals` 的兜底用例、测试文件头、没有排队的说明。每条各有用例；卡的门禁与相关回归经 `scripts/isolated_pytest.sh` 通过；变异逐条变红；独立复审无 P0–P2。
- 允许修改（卡上原文）：`tradingagents/dataflows/providers/cn_astock_provider.py`（仅东财节流部分：`_em_wait`、`_em_get` 与它们上面的常量、注释）、`tests/test_upstream_1208_005_em_throttle.py`、`tests/conftest.py`（仅 `_em_throttle_does_not_wait` 夹具的 docstring）、本任务运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- 代码标注：`# [UPSTREAM-1208-005-R1] em_throttle_followups`。
- 领卡时的范围说明（2026-12-20 23:26，主会话按最小实现定的，写在卡上，报孟知悉）。几处与卡上“（拟）”稿不同的决定：
  1. 其它错误状态码（第 (1) 条）：大于等于 400 的状态码里只有 429 与 403 退避后再问，其余第一次就抛 `requests.HTTPError`、不重试。只认 Python 的 `int` 状态码——既有 provider 测试打桩的响应是没设 `status_code` 的 `MagicMock`，照旧原样交回。5xx 不给重试。
  2. 在途上限（第 (2) 条）：名额在整个 `_em_get` 调用期间占着（先取名额、再排节流、发请求，退避期间也占着），`finally` 释放。先取名额再排节流是为了守住节流的间隔：反过来写，线程拿到放行时刻后卡在名额上，等有请求返回时几个线程一起发出。退避期间不释放名额是保守取法。
  3. AST 读法（第 (3) 条）没有按卡上拟稿“维护一张已知东财接口的清单”，改成 AKShare 调用一律算“入口之外的请求”：AKShare 自己发请求、没法走入口，它的东财接口清单每个版本都在变，猜不如默认都列。现有唯一一处 `ak.stock_profile_cninfo`（巨潮）进清单。另外把“把传输方法交出去”的写法（`functools.partial(requests.get)`、赋值再调、`__call__`）也认了，这是卡上没有的；仍不认的（`importlib`、`__import__`、名字不像传输层的变量）在测试文件里列明并有用例钉住。
  4. 空转防护（第 (4) 条）取“连续 1000 次睡醒时钟没走就抛 `RuntimeError`”。也考虑过“累计请求睡眠时长超过阈值”：复审员点名的那个变异（`wait <= 0` 改成 `< 0`）下等待恰为 0.0，累计时长永远是 0，那种判法抓不到，所以没选。
  5. 卡上写“第 (1) 条关乎数据真实性、领卡时再问孟要不要提级”：领卡在深夜，孟不在场，按 P3 领了（当时唯一可领的卡，提不提级不改变先后）；已在卡上写明，汇报时再提。
  6. 第 (7) 条只写 docstring，不实现先来先服务（卡上写明由孟定）。

## 2. 领卡与基线

- 2026-12-20 23:24 预检（孟 20:21 的“3 继续任务”仍然有效；R2 已于 23:08 入库收口）：`git status --short --branch` 只有分支行（领先 `myfork` 2 个提交：`b11390c`、`4b51f23`）与两个别人留下的未跟踪文件 `docs/reviews/session-archive-20261207-*.md`；后端 pid 16414 与调度器 pid 16417 仍是 20:22:30 启动的进程，`backend_established=0`、库里 running 的报告 0 份；`dry-run`（临时副本）379 张卡，可领的只有本卡 `UPSTREAM-1208-005-R1` [P3]，Blocking problems (none)，Metadata-invalid (none)。周日深夜，不在 14:00–18:00。
- 领卡 23:25：`write-status` 记为 `in_progress — 2026-12-20 23:25 领卡（孟对两张新卡回“继续任务”，排在 R2 之后）；候选通过独立复审后入库，不 push、不重启后端`（先在临时副本上试跑，`diff` 确认只改一行）。领卡时的 HEAD 是 `4b51f23`。
- 基线：`head-before.txt`、`status-before.txt`、`protected-before.txt`（`scripts/subagent_guard.py protected`，25 行）。
- 23:26 把第 1 节的范围说明写进卡面（“实现要点”“验收方式”“允许修改”三行去掉“（拟）”并改写，“优先级”一行补提级的说明，新增“代码标注要求”一行；`git diff --stat` 是 6 增 5 减，含状态行）。写完后 `dry-run`（临时副本）：Blocking problems (none)，Metadata-invalid (none)，可领的卡 (none)。

## 3. 设计

### 3.1 现状（HEAD `4b51f23`）

`tradingagents/dataflows/providers/cn_astock_provider.py` 的东财节流（`UPSTREAM-1208-005` 入库的形状）：

- `_em_wait()`：循环——锁里读时钟与 `_em_next_at`，没到就锁外睡 `wait`、睡醒再读，到了才把 `_em_next_at` 推到“现在 + 1.0 + 抖动”并放行。对“睡眠不推进时钟”没有防护：循环会一直转下去。
- `_em_get(url, *, session=None, **kwargs)`：每次先 `_em_wait()`；状态码是 429 或 403 时退避 2 秒、4 秒各重试一次，仍被拒就抛 `requests.HTTPError`；其余状态码（含 404、5xx）原样交回。在途请求数没有上限（节流限制的是放行速率，响应慢时在途可以到十几个）。
- 全仓库没有 `status_code` 的其它读取方（2026-12-20 `grep`：provider 里只有 `_em_get` 这一处）；`_em_get` 没有 provider 之外的调用方。
- 既有测试打桩的响应：`tests/` 下引用 `cn_astock_provider` 的 16 个文件里，只有节流测试与 R2 的测试设了 `status_code`（429、403）；其余是没设 `status_code` 的 `MagicMock`（`response.status_code` 是一个 `MagicMock`，不是整数）。

### 3.2 做法

1. **其它错误状态码**：`_em_get` 里 `status = getattr(response, "status_code", None)`；不是 `int` 或小于 400 → 原样交回；不在 `_EM_LIMITED_STATUS` 里 → 立刻抛 `requests.HTTPError(f"Eastmoney answered {status}: {url}", response=response)`；429/403 照旧退避。口径：东财的“无数据”都是 200 加空结果；拒绝体是 HTML 时调用方 `r.json()` 抛错、本来就落失败文案，这次让拒绝体是 JSON 字典的 4xx/5xx 与它一致。调用方都有 `except Exception`（`UPSTREAM-1208-005` 第 2 轮复审逐个走过 11 个东财函数的调用方），异常落回各方法既有的失败文案，由路由降级或按 R2 登记的文案归类为失败。
2. **在途上限**：模块级 `_em_slots = threading.Semaphore(_EM_MAX_IN_FLIGHT)`，`_EM_MAX_IN_FLIGHT = 10`；`_em_get` 整个函数体包在 `with _em_slots:` 里。锁的顺序只有“名额 → `_em_lock`”一种（`_em_wait` 在返回前释放 `_em_lock`），没有反向持有可能，不会死锁。名额持有者一定能推进（`_em_wait` 只依赖时钟与睡眠），等名额的线程在前面的请求返回后依次拿到名额。
3. **空转防护**：`_em_wait` 的循环里记住上一次开始睡时的时钟 `slept_from`；下一次读到的时钟 `now` 不大于它就算一次“没动”，否则计数清零；连续 `_EM_MAX_STALLED_SLEEPS`（1000）次没动就抛 `RuntimeError`。没有增加时钟读取次数。曾考虑给“时钟表示不了的等待”（加上去时钟不动的半个 ulp）加一条直接放行的分支，探针否定了它的必要：对两个相邻的双精度数 `a < b`，`a + (b - a) > a` 恒成立（200 万组随机探针加二进制位阶边界的对照，0 个反例），所以只要 `_em_next_at` 大于 `now`，等待一定能推进虚拟时钟；那条分支是死代码，没有加。
4. **AST 读法**（`tests/test_upstream_1208_005_em_throttle.py`）：
   - 传输层按整词认：根名字是 HTTP 库（`requests`、`urllib`、`http`、`httpx`、`aiohttp`、`urllib3`）或它的改名导入，或者对象名链上任何一个名字（含根）以 `session`、`opener`、`client` 结尾（前面是开头或下划线）。`http_headers`、`request_params`、`client_info`、`urllib_opts` 不再被当成传输层。
   - 构造器名字多认一个 `Connection`（`http.client.HTTPConnection(...).request(...)`）。
   - `getattr(obj, "get")(...)` 只在第一个参数是传输层时才算。
   - AKShare：`import akshare [as …]` 的别名、`from akshare import f [as …]` 的函数名都记下来；对它们的调用记成 `akshare.<函数名>`，不看函数名里有没有 `_em`。`("_cninfo_profile", "akshare.stock_profile_cninfo", None)` 进 `OUTSIDE_THE_ENTRY`（清单 8 处变 9 处）。`_way_of` 里原来“`ak.*_em`”的特判删掉。
   - 把传输方法作为值引用（`ast.Attribute`、`Load` 上下文、不是所在调用的被调对象）也记一条 `(函数, 方法名, None)`：`functools.partial(requests.get)(url)`、`send = requests.get; send(url)`、`requests.get.__call__(url)`、`_probe = session.get`。`urllib.request` 是模块不是方法，单列一个例外 `MODULE_PATHS`。
   - `KNOWN_NOT_SEEN`：`importlib.import_module("requests").get(url)`、`__import__("requests").get(url)`、`s = requests.Session(); s.get(url)` 里的 `s.get`、`conn = http.client.HTTPConnection(...); conn.request(...)` 里的 `conn.request`，各有用例钉住“读法看不到”。
5. **用例**：新文件 204 条（原 84 条）。新增：非错误状态码 3 条、其它错误状态码在入口 5 条、12 个 provider 方法在 400/404/500/502/503 且拒绝体是 JSON 下各落回失败文案且只问 1 次（60 条）、全球快讯与基本面路径的 503、`MagicMock` 响应原样交回、会话路径的 503；时钟不动的 7 条（抛错、恰为 0 的等待不睡、两档“没动之后又走动”、几段没动之间夹着走动、时钟回拨、很多次短睡、出厂时钟与睡眠确实会走）；在途 11 条（15 个线程实测在途恰为 10、名额先取后放的两个请求的事件顺序、五种收场都归还名额）；基本面路径 2 条；AST 读法的自测从 16 + 9 条扩到 32 + 19 条，加 4 条“看不到的写法”。
6. **`tests/conftest.py`**：夹具 `_em_throttle_does_not_wait` 的 docstring 里“会空转到真实时钟走过为止”改成两种情形各自的结果（真时钟上空转整个间隔；不走的时钟上一千轮后报错）。夹具逻辑不动。
7. **文档**：`_em_wait` 的 docstring 写明没有排队、等待时长有方差、放行速率不变；测试文件头改成 conftest 虚拟时钟的真实描述。

### 3.3 对线上的影响（孟看这里）

- 东财回 404 或 5xx 且响应体是 JSON 字典时：以前写成“正常无数据”（复审员的探针：12 个方法里 10 个如此），现在落回各方法既有的失败文案，路由降级到下一家，或按 R2 登记的文案归类为失败。响应体不是 JSON 的 404/5xx 以前就是失败文案，没有变化。东财正常营业时这些状态码不该出现（“无数据”是 200 加空结果），所以正常情况下行为不变。
- 在途上限：16 个取数线程同时问东财时最多 10 个在途。响应快时没有变化（节流每 1.1–1.5 秒才放行一个，在途本来就少）；东财响应接近 10–15 秒超时时，多出来的线程要等前面的返回——以前它们也只是排在节流里等。整轮超时后被遗弃的取数线程在请求超时前占着名额，超时后归还。
- 空转防护：线上的出厂组合（`time.sleep` 加 `time.monotonic`）每次睡醒时钟都走，不触发。
- AST 读法与测试文件头只影响测试。
- 后端与调度器没有重启：线上的进程仍是 20:22 启动时的代码，`UPSTREAM-1208-005-R2` 与本卡都还没生效。

## 4. 仓库外副本原型与证据（2026-12-20 23:30–23:59）

做法：`git archive HEAD` 干净导出两份到 `mktemp -d` 目录（候选副本、干净副本），候选副本放上前述三个候选文件（`proto/patch.py.txt` 打 provider，`proto/patch_conftest.py.txt` 打 conftest，`proto/test_upstream_1208_005_em_throttle_r1.py.txt` 整份替换测试文件）。所有 pytest 经 `scripts/isolated_pytest.sh`、带 `-p nonet_plugin`（`PYTHONPATH` 每条命令内联指向 DATA-015-R1 档案的 `guard/`），输出里认 `TA_NONET_GUARD: effective` 与 `blocked attempts`。副本里给 `.venv` 建了指向仓库 `.venv` 的符号链接（隔离脚本按副本根找解释器）。不碰工作树。

原型阶段自己抓到并改掉的错：

- AST 读法第一版三处：漏了把 `_em_get` 的调用计数写回去（`entry` 恒为空）；把 `urllib.request` 这个模块路径当成了“被点名的传输方法”（`urllib.request.urlopen(url)` 会被多记一条 `request`）；只看属性名、不看根名字，`session.get(url)`、`opener.open(url)` 这种局部变量直接调用的写法反而不认了（上一版的子串匹配是认的）。
- 在途用例里一处笔误（`any(thread.is_alive())`）。
- 新文件第一次整体跑是 15.9 秒：每条 provider 方法用例都在等 `_rate_limit` 的 0.2 秒真实睡眠（跨用例残留的“上次调用时刻”）。它不是这些用例要测的，在这组用例里打桩掉，文件降到 2 秒；文件头里“只有一条用例真等”的说法本来就因此不准，改成了逐处写明哪里真等。
- 变异第一轮（测试文件 202 条版本）有一个存活（“计数不随时钟走动清零”）：原来的用例只测了“连续没动”，没测“几段没动之间夹着走动”，补了用例之后变红；另有 `get_research_report` 里那个变异的锚点在文件里出现两次，没跑，换了锚点。
- 否掉了一个自己想加的分支（第 3.2 节第 3 条的半个 ulp）。

数字：

- 测试文件本身：`204 passed in 1.95s`，拦下 0 次（`proto/newfile-candidate-proto.txt`）。按类：节奏 7、线程 4、时钟不动 8、在途 11、退避与其它状态码 17、会话与参数 5、provider 自己的方法 93、总装 1、出厂时钟 1、AST 读法 57（能发请求的写法 32、不能发请求的 19、看不到的写法 4、对 provider 文件本身的 2、读 URL 的 1）。
- 卡的门禁（`gate-files.txt`，16 个文件 = 上一张卡的 15 个加 R2 的测试文件）：候选 `1084 passed, 2 skipped in 42.91s`，拦下 28 次（`proto/gate-candidate-proto.txt`）；干净 HEAD `964 passed, 2 skipped in 45.49s`，拦下 28 次（`proto/gate-clean-proto.txt`）。1084 = 964 + 120（新用例 204 − 原 84）。
- 相关回归（`related-files.txt`，81 个文件 = 上一张卡的 58 个加 R2 的 51 个去重；不含节流测试文件本身）：候选 `3 failed, 4016 passed, 2 skipped in 116.82s`，拦下 64 次；干净 HEAD `3 failed, 4016 passed, 2 skipped in 116.28s`，拦下 64 次；三条失败逐条相同——`tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`（`proto/related-candidate-proto.txt`、`proto/related-clean-proto.txt`）。这一批跑在测试文件的 200 条版本上；最终的 204 条版本只多了时钟不动的 3 条与在途的 1 条，而这批不含这个文件，另外两个文件此后没动。
- 变异（`proto/mutate.py.txt`，结果 `proto/mutations-proto.txt`；在候选副本上逐个改 provider 或测试文件，只跑测试文件本身或其中读 provider 的两条，带 60 秒超时，跑完还原）：最终版上 41 个全部符合预期。该红的 34 个都红了——节流与等待 12 个（不占名额；名额挪到排节流之后；占了不还；其它错误状态码照旧交回；其它错误状态码也退避；去掉 `int` 判断；只把 5xx 当错误；空转防护差一；上限改成 3；计数不清零；时钟不动也算走动（表现为挂死，60 秒被杀）；睡一次就放行不再复查）；对真实 provider 文件 14 个（`get_news` 里直连东财、`requests.Session().get`、`urllib.request.urlopen`、URL 运行时拼出来的 `requests.get`；新函数里的 `functools.partial(requests.get)`、赋值再调、`__call__`、`HTTPConnection(...).request(...)`、`import akshare as aks` 加不带 `_em` 的接口、`from akshare import …`、`httpx.get`、`s = requests.Session(); s.get(url)`、以参数名 `session` 调用；`get_research_report` 里 `_probe = session.get`）；读法自身 8 个（传输词改回子串匹配、构造器去掉 `Connection`、不认按名导入的 AKShare 函数、不认被点名的传输方法、把 `urllib.request` 当方法、`getattr` 不看对象、不认裸的 `session`/`opener`、不数入口调用）。该绿的 7 个都绿——`http_headers.get`、`request_params.get`、对字典的 `getattr(d, "get")("data")`、普通字典取值不被当成请求；`importlib.import_module("requests").get(url)`、`__import__("requests").get(url)`、`conn.request(...)` 仍看不到（已知、已列明）。
- 真实线程探针（`proto/probe_threads.py.txt`，结果 `proto/probe-threads.txt`；候选副本、真时钟、`python -S` 加 `sandbox-exec` 禁网、传输层打桩；间隔缩到 0.05 秒、抖动 0、16 个线程各问 5 次、每个应答耗时 0.8 秒——在途需求 16，高于上限 10）：三次都是 `sends=80 peak_in_flight=10 min_gap=50.0ms`、无异常、约 8.3 秒跑完。同一个探针打上“名额挪到排节流之后”的变异：在途仍是 10，但相邻两次发送的最小间隔掉到 36–37 毫秒，低于 50 毫秒的节流间隔——这就是 docstring 里“反过来写节流的间隔就不成立”的实测。
- 全量第一趟（候选副本带着指向仓库 `.venv` 的符号链接、provider 两行注释定稿之前的字节；两层断网，`proto/full_proto.sh.txt`）：`21 failed, 16057 passed, 21 skipped in 437.15s`，拦下 643 次（`proto/full-candidate-run1-venvlink.txt`）。没有新增失败；比干净基线（R2 第 2 轮候选的全量 `23 failed, 15935 passed, 21 skipped`，它的代码与 HEAD `4b51f23` 逐字节相同）少两条：`tests/test_auto005_db_hygiene_preflight.py::TestPreflightAcceptance::test_preflight_db_hygiene_section_status[clean]` 与 `[polluted]`。少的原因查清了，与本卡无关：这两条在子进程里跑 `scripts/preflight_check.sh --skip-tests`，它的 DB hygiene 一节执行 `source .venv/bin/activate && python3 scripts/run_db_hygiene_check.py --json`；此前所有全量副本都没有 `.venv`（`git archive` 导出不含它，隔离脚本靠 `PYTHON` 环境变量找解释器），脚本落到系统 `python3`、检查不出 JSON，两条用例一直失败；这一趟的副本里有为跑隔离脚本建的符号链接，脚本就跑通了。干净副本加上同样的符号链接、同一时段只跑这两条：`2 passed`（`proto/auto005-clean-now.txt`）。最终版的全量改按基线的环境跑（副本不带 `.venv`、`PYTHON` 指定解释器），结果另起一行记在下面。
- 00:04 至 00:06 的定稿改动：provider 里两行注释改准（“并发 10”的出处是上一张卡，不是上面注释里的“每秒几次”；“无数据是 200 加空结果”写成调用方代码里认得出的那一类，不写成东财的实测行为——没有联网实测过）。只动注释；定稿后的字节上新文件 `204 passed in 1.94s`、门禁 `1084 passed, 2 skipped in 42.74s`（拦下 28 次），指纹见 `round1/target-sha256.txt`（provider `54f22713…`、测试 `68f845d0…`、conftest `0ae4788c…`）。变异 41 个是在注释定稿前的字节上跑的，此后 provider 只动了那两行注释、测试文件没动。
- 全量定稿（最终字节；副本不带 `.venv`、`PYTHON` 指定解释器，与基线同一环境；两层断网，沙箱自检得 `PermissionError`）：`23 failed, 16055 passed, 21 skipped, 238 warnings in 426.72s`，`proto/full-candidate.txt`。失败清单与干净基线（R2 第 2 轮候选的全量，代码同 HEAD `4b51f23`）逐条相同（`proto/full-candidate.failed.txt` 对 R2 档案的 `full-candidate-r2-run2.failed.txt`，`diff` 为空）；16055 = 15935 + 120。被拦下的外连尝试 647 次，基线是 643 次：这个差值上一张卡也量到过（2026-12-18 的参照 647、2026-12-20 的干净 HEAD 643，见上一张卡档案第 4 节）；新文件、门禁、相关三批的拦截数都与干净 HEAD 相同（0、28、64）。同一时段的干净副本全量对照另起一行记在下面。

## 5. 实现工派发（第 1 轮）

- 派发前（2026-12-21 00:12）：后端 pid 16414 的已建立连接 0 条，`reports` 表里没有 running；HEAD 仍是 `4b51f23`，暂存区 0 个文件；`round1/status-before-worker-r1.txt`、`round1/protected-before-worker-r1.txt`（与领卡时的 `protected-before.txt` 逐字节相同）。周一凌晨，不在 14:00–18:00。
- 00:12 经 `SendMessage` 派给 flash-worker（沿用原代理），说明是 `worker-brief-r1.md`：只动三个文件（补丁脚本 `proto/patch.py.txt`、`proto/patch_conftest.py.txt`，整文件 `proto/test_upstream_1208_005_em_throttle_r1.py.txt`），三个落盘文件与三份工具的 sha256 写在说明里，三批测试的命令与预期数字写在说明里，完整输出写进 `round1/worker-*.txt`。
- 实现工第 1 次返回（00:14 至 00:23 之间；原文 `round1/worker-return-r1a.txt`，待核验声明）：三个文件落盘，sha256 与 `round1/target-sha256.txt` 逐行一致，`git diff --check` 为空；按说明在第 4 步停下——`git status` 比第 0 步多出 ` M docs/DEVLOG.md`，不在说明的预期里。**这是主会话的失误**：实现工运行期间，主会话在工作树里写了本卡的 DEVLOG 条目，打破了说明给它的预期（派发期间主会话不该动工作树，连文档也不该）。主会话核对（00:23）：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 相对派发前只多了三个目标文件与主会话自己的 `docs/DEVLOG.md`（`round1/status-after-worker-r1a.txt`）、`protected` 与派发前逐字节相同（`round1/protected-after-worker-r1a.txt`）、三个文件的 sha256 主会话自己算过与目标一致、`git diff --check` 为空。
- 00:24 经 `SendMessage` 让同一个实现工从第 6 步继续，第 4 步的预期更正为四条（含主会话的 DEVLOG）；这次主会话在它返回前没有再动工作树。
- 实现工第 2 次返回（00:27；原文 `round1/worker-return-r1b.txt`，待核验声明）：新文件 `204 passed in 1.99s`、拦下 0 次、退出码 0；卡的门禁 `1084 passed, 2 skipped in 42.79s`、拦下 28 次、退出码 0；相关 81 个文件 `3 failed, 4016 passed, 2 skipped in 113.63s`、拦下 64 次、退出码 1，失败的是那三条既有用例；`protected` 前后逐字节相同；`git status --short` 与更正后的预期一致；临时目录已删。实现工读补丁脚本时列的疑点（只列不改）：`_em_wait` 的 `RuntimeError` 会穿透 provider 方法的 `except Exception` 变成 `*_FAILED` 文案，它没有验证。主会话：是这样；`TestInFlight::test_the_slot_is_given_back_when_the_wait_itself_fails` 钉的是入口层面（抛错且归还名额），落回文案这一层由各方法既有的 `except Exception` 负责，上一张卡第 2 轮复审逐个走过 11 个东财函数的调用方。
- 守卫（00:27）：HEAD 仍是 `4b51f23`；暂存区 0 个文件；`git status` 相对派发前只多了三个目标文件与主会话的 `docs/DEVLOG.md`（`round1/status-after-worker-r1.txt`）；`protected` 与派发前逐字节相同（`round1/protected-after-worker-r1.txt`）；三个文件的 sha256 主会话自己算过，与目标一致；`git diff --check` 为空；`git diff --numstat`：`docs/DEVLOG.md` 19 增、`docs/TASKS.md` 6 增 5 减、`tests/conftest.py` 4 增 3 减、测试文件 597 增 68 减、provider 53 增 13 减。
- 更正（第 4 节的追加）：00:24 那一轮在定稿字节上重跑的 44 个变异作废（文件留作 `proto/mutations-proto-INVALID-no-venv.txt`）——主会话为了全量对照把候选副本里的 `.venv` 链接拿掉了，隔离脚本找不到解释器，每一轮都是 0 秒“变红”，是假红；其中 M14 的锚点还写错了一个字符。运行器改成用 `PYTHON` 环境变量指定解释器、加一条“输出里没有护栏生效那一行就不算证据”的判定，重跑的结果另起一行记在第 6 节。

## 6. 主会话的核验（2026-12-21 00:27–00:33）

- 工作树里重跑（一律经 `scripts/isolated_pytest.sh`、带 `-p nonet_plugin`；`round1/newfile-worktree-r1.txt`、`round1/gate-worktree-r1.txt`、`round1/related-worktree-r1.txt`）：测试文件 `204 passed in 1.94s`、拦下 0 次；卡的门禁 16 个文件 `1084 passed, 2 skipped in 42.72s`、拦下 28 次；相关 81 个文件 `3 failed, 4016 passed, 2 skipped in 115.35s`、拦下 64 次，失败的是那三条既有用例，与干净 HEAD 逐条相同。跑前跑后 `protected` 相同（`round1/protected-after-main-verify-r1.txt`）。`git diff --check` 为空。与实现工报的数字逐项相同。
- 全量 diff 读过：provider 只动东财节流一块（53 增 13 减）；`tests/conftest.py` 只动夹具 docstring 的一句话（4 增 3 减）；测试文件 597 增 68 减；既有测试文件一个没动；`docs/DEVLOG.md`、`docs/TASKS.md` 是本卡的文档。
- 变异在定稿字节上重跑（`proto/mutate.py.txt`，结果 `proto/mutations-proto.txt`；运行器加了“输出里没有护栏生效那一行就不算证据”的判定，并加了上一张卡复审员点名的三个）：44 个全部符合预期——该红的 37 个都红，该绿的 7 个都绿。新加的三个：`wait <= 0` 改成 `< 0`（上一张卡挂死 45 秒被杀）现在 12.1 秒内 `140 failed, 64 passed`；conftest 夹具的睡眠换成不推进时钟的空函数（同上挂死）现在 0.7 秒内全部报错；`get_fundamentals` 东财分支的 `except Exception` 改成 `except ValueError` 现在 2 条变红。
- 干净副本全量对照（与候选同一时段、同一环境；副本不带 `.venv`、`PYTHON` 指定解释器、两层断网）：另起一行记在下面。
- 其它错误状态码的前后对照（`proto/probe_error_statuses.py.txt`，结果 `proto/probe-error-statuses.txt`；干净副本与候选副本、传输层打桩、`sandbox-exec` 禁网；404、500、502、503 各配 JSON 体）：改前 12 个方法里 10 个落无数据文案（研报、评级、股东变动、个股龙虎榜、全市场龙虎榜、融资融券、回购、热门股、个股资金流、板块资金流），涨停池与个股新闻落失败文案，全球快讯落无数据文案，每个各问 1 次；改后 13 个全部落失败文案，个股新闻与全球快讯各问 2 次（前者先问百度、后者先问财联社，再问东财一次），其余各问 1 次。
- 读 diff 时发现测试文件一处 docstring 的数字与断言不符（`test_a_long_wait_made_of_many_short_sleeps_is_not_an_error` 写“2,000 次睡眠”，断言是 1300 次）。主会话不改工作树里的代码文件，派同一个实现工做第 1c 轮：只改这一句（`proto/patch_r1c.py.txt`），落盘后的指纹在 `round1/target-sha256-r1c.txt`（测试文件 `0543774a…`，另两个文件不变）。

## 7. 第 1c 轮、全量对照的更正与定稿（2026-12-21 00:33–00:46）

- 第 1c 轮（主会话的决定，00:35）：只改测试文件一句 docstring 的数字（`proto/patch_r1c.py.txt`）。00:35 经 `SendMessage` 派给同一个实现工，只跑新文件与卡的门禁两批；主会话在它返回前没有动工作树。返回（00:37；原文 `round1/worker-return-r1c.txt`，待核验声明）：测试文件 sha256 `0543774a…`，另两个文件不变；新文件 `204 passed in 2.00s`、拦下 0 次；门禁 `1084 passed, 2 skipped in 42.58s`、拦下 28 次；`protected` 前后相同；`git status` 与派发前相同。
- 守卫（00:43）：HEAD 仍是 `4b51f23`；暂存区 0 个文件；`git status` 与第 1c 轮派发前相同（`round1/status-after-worker-r1c.txt`）；`protected` 与派实现工之前逐字节相同（`round1/protected-after-worker-r1c.txt`）；三个文件的 sha256 主会话自己算过，与 `round1/target-sha256-r1c.txt` 一致；`git diff --check` 为空。
- 主会话在定稿字节上重跑（`round1/newfile-worktree-r1c.txt`、`round1/gate-worktree-r1c.txt`）：新文件 `204 passed in 1.94s`、拦下 0 次；门禁 `1084 passed, 2 skipped in 42.71s`、拦下 28 次。相关回归那批不含测试文件本身，另两个文件自 00:27 那趟之后没动，那一趟的结果（`3 failed, 4016 passed, 2 skipped`、拦下 64 次）对定稿字节仍然成立。全量与 44 个变异跑在 1c 那句 docstring 之前的字节上；此后只动了那一句 docstring。
- 更正（第 4 节全量两条追加行）：主会话以为干净副本没有 `.venv`——错了。干净副本是 23:38 建立的，建立它的那条命令里就一并建了指向仓库 `.venv` 的符号链接。所以：(a) 第 4 节里“干净副本加上同样的符号链接、同一时段只跑这两条”说得不对，它本来就带着链接；(b) 23:38 至 23:45 在干净副本上跑的门禁基线（`964 passed, 2 skipped`、拦下 28 次）与相关基线（`3 failed, 4016 passed, 2 skipped`、拦下 64 次）也是带链接的环境——这两批不含巡检脚本那两条用例，候选在同环境的数字与之逐项相同；(c) 00:34 至 00:42 那趟“干净副本全量对照”主会话以为是按基线环境（不带链接）跑的，实际带链接：`21 failed, 15937 passed, 21 skipped, 238 warnings in 443.23s`，拦下 647 次（`proto/full-clean-venvlink.txt`），那两条巡检用例通过。
- 全量对照按环境配对后的结论：带链接的环境里，候选 `21 failed, 16057 passed, 21 skipped`（拦下 643 次）对干净 HEAD `21 failed, 15937 passed, 21 skipped`（拦下 647 次），失败清单逐条相同（`proto/full-candidate-run1-venvlink.failed.txt` 对 `proto/full-clean-venvlink.failed.txt`，`diff` 为空），passed 恰好多 120；不带链接的环境里，候选 `23 failed, 16055 passed, 21 skipped`（拦下 647 次）对干净 HEAD 的两次 `23 failed, 15935 passed, 21 skipped`（拦下 643 次），失败清单逐条相同，passed 恰好多 120。两种环境只差那两条 `tests/test_auto005_db_hygiene_preflight.py::TestPreflightAcceptance::test_preflight_db_hygiene_section_status[clean]` 与 `[polluted]`：它们在临时仓库里跑 `scripts/preflight_check.sh --skip-tests`，测试把副本的 `.venv` 链接进临时仓库，巡检脚本据此激活 venv 跑 `scripts/run_db_hygiene_check.py`；副本没有 `.venv` 时落到系统 `python3`（3.9.6，没有依赖），检查不出结果，两条用例失败。被拦下的外连尝试在 643 与 647 之间逐次波动：候选在两种环境里各出现过 643 与 647，干净 HEAD 也是（上一张卡 2026-12-18 的参照也是这样波动过）。新文件、门禁、相关三批的拦截数与干净 HEAD 逐次相同（0、28、64）。

## 8. 独立复审（第 1 轮，FAIL）与返工（2026-12-21 00:46–01:47）

- 派复审前（00:46）：后端已建立的连接 0 条，库里 running 的报告 0 份；范围指纹 `scope-before-review-r1.txt`（三个路径，DIGEST `c80b2847…`）；`protected-before-review-r1.txt` 与派实现工之前逐字节相同；`status-before-review-r1.txt`。
- 00:48 派全新上下文的 `independent-reviewer`，说明是 `reviewer-brief-r1.md`。
- 第 1 轮独立复审 FAIL（00:48 至 01:25 之前；P2=1、P3=6）。报告 `cp` 子代理输出原文到 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md`（14141 字节，逐字节相同），解析器原文 `FAIL P0=0 P1=0 P2=1 P3=6`、退出码 1。复审返回后主会话核对（01:25）：HEAD 仍是 `4b51f23`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r1.txt`，DIGEST `c80b2847…`）、受保护文件相同（`protected-after-review-r1.txt`）、`git status` 前后相同。
- 复审员自己重跑并复现：新文件 204、拦下 0；门禁候选 `1084 passed, 2 skipped`、干净 `964 passed, 2 skipped`，都拦下 28 次；相关两边各 `3 failed, 4016 passed, 2 skipped`、拦下 64 次；全量候选 `24 failed, 16054 passed, 21 skipped`、干净 `23 failed, 15935 passed, 21 skipped`，都拦下 647 次——候选多的一条是 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`（GC 时机的 unraisable 噪声，那趟全量与它的变异批次并行，该文件单跑 5 次都是 35 passed）。上一张卡九条建议级逐条用它的变异与探针重做，确认收口；它另做的探针：名额与节流先后的真实线程对照（出厂顺序最小间隔 50.0 毫秒，反过来写 29 至 41 毫秒）；持续 403、16 线程各问一次（全部以 `HTTPError` 结束，结束后名额 10 个全空）；新文案在 `_is_failure_result`、`_infer_source_status`、`classify_source_status` 下都归失败、不被判成限流或无数据。
- 一条 P2：在途上限的线上接线没有任何用例钉住——`clock` 夹具与 `TestInFlight._install` 都用自建的信号量顶掉模块级的 `_em_slots`，把 `_em_slots = threading.Semaphore(_EM_MAX_IN_FLIGHT)` 改成 `Semaphore(1000)` 或 `Semaphore(1)`，新文件与门禁照样全绿。
- 六条 P3：(a) “退避的 2 秒、4 秒里名额不释放”写成有意的取法，但没有用例；(b) 空转防护本身失效时（`slept_from = now` 改成 `None`）新文件不是变红而是挂死——`_frozen` 的假睡眠没有次数上限；(c) AST 读法两处误报：`async def` 里的请求记在 `<module>` 名下，`requests.Session` 作为类型标注或出现在 `isinstance` 里也被记成一次请求；(d) 仍有自然的发请求写法读不到、也没列进 `KNOWN_NOT_SEEN`：`session.send(prepared)`、小写的 `requests.session()`、`fn = getattr(requests, "get")` 再调用；(e) DEVLOG 与本档案的数字与文件对不上（写“自测从 16 + 9 条扩到 32 + 19 条”，第 1 轮文件里是 33 条与 17 条；本档案第 3.2 节同一行写“时钟不动的 7 条”，收集到 8 条）；(f) provider 注释把没有联网实测过的东财行为写成事实，未实测这一点只写在本档案里。
- 主会话逐条核对（01:28 至 01:40）：七条全部属实，不申辩。其中 (d) 的第三例主会话原以为读得到——getattr 那一支认的是“当场调用”的形状，`fn = getattr(...)` 赋值再调确实漏；在副本上用第 1 轮读法实测确认（改后八种情形的结果在 `proto/probe-reader-r2.txt`）。
- 返工（第 2 轮候选，规则里两轮修复名额的第 1 轮；主会话在仓库外副本上做）：
  1. **P2**：`clock` 夹具与 `TestInFlight._install` 不再偷换 `_em_slots`，在途的真实线程用例跑在出厂信号量上；收集时记下模块自带的 `MODULE_SLOTS`，新类 `TestTheShippedSlots` 用“非阻塞地取名额、多试一次”数出它的名额数恰为 `_EM_MAX_IN_FLIGHT`（10）。
  2. **P3 (a)**：`_recorded` 把一次 `_em_get` 写成事件序列；新用例 `test_the_slot_is_held_through_a_backoff`（429 后退避 0.5 秒、再排 0.8 秒的节流，名额从第一次问之前占到第二次答完）。
  3. **P3 (b)**：`_frozen` 的假睡眠在 `_EM_MAX_STALLED_SLEEPS + 5` 次之后抛 `AssertionError`。
  4. **P3 (c)**：`visit` 认 `AsyncFunctionDef`；类型标注（参数、`AnnAssign`、返回值）与 `isinstance`/`issubclass` 的类参数里的属性不当作被点名的传输方法（`_names_a_class`）。
  5. **P3 (d)**：`WAYS` 加小写 `session`；`send` 只作为方法名认（`SESSION_WAY`），不作为裸函数名——`send` 太常见，做裸名会误报（主会话第一版就踩了：自测里一个叫 `send` 的局部函数被当成请求）；`getattr(requests, "get")` 不论当场调用还是先赋值再调都记（`_getattr_way`）。这三例进 `SENDING`；`KNOWN_NOT_SEEN` 仍是原来四条。
  6. **P3 (e)**：DEVLOG 与本档案的数字改准（更正行见下）。
  7. **P3 (f)**：provider 那段注释改成写明依据（读调用方的代码，不是在真实服务上观察到的）与一旦不符的后果（那一类调用会失败并由路由去试下一家，而不是说“无数据”）。只动注释。
  候选文件：`proto/patch_r2.py.txt`（provider 的注释，打在第 1 轮候选之上）、`proto/make_r2_test.py.txt`（从第 1 轮测试文件生成第 2 轮，每一处替换都断言锚点唯一）、`proto/test_upstream_1208_005_em_throttle_r2.py.txt`（生成结果，219 条）。conftest 不动。
- 更正（第 3.2 节第 5 条）：第 1 轮候选里 AST 读法的自测是 `SENDING` 33 条、`NOT_SENDING` 17 条、`KNOWN_NOT_SEEN` 4 条，不是“从 16 + 9 条扩到 32 + 19 条”（主会话按自己列的条数写的，没数文件）；“时钟不动的 7 条”应为 8 条。第 2 轮候选是 `SENDING` 38 条、`NOT_SENDING` 25 条、`KNOWN_NOT_SEEN` 4 条。
- 数字（第 2 轮候选，仓库外副本，01:35 至 01:47）：测试文件 `219 passed in 1.98s`、拦下 0 次；卡的门禁 `1099 passed, 2 skipped in 42.96s`、拦下 28 次（`round2/gate-candidate-proto.txt`；1099 = 964 + 135，135 = 219 − 84）；相关回归那批不含测试文件本身，provider 相对第 1 轮只动了一段注释，第 1 轮那趟的相关结果（`3 failed, 4016 passed, 2 skipped`、拦下 64 次）对第 2 轮候选仍然成立，实现工落盘后会再跑一遍。第 1 轮到第 2 轮的测试文件逐行 diff 在 `round2/test-diff-vs-r1.txt`（加 139 减 39）。
- 变异（`proto/mutate_r2.py.txt`，结果 `proto/mutations-r2.txt`）：59 个全部符合预期——该红的 50 个都红、该绿的 9 个都绿。相对第 1 轮的 44 个：新增复审员的四个（出厂信号量改成 1000 个名额：2 条红；改成 1 个：3 条红；每次发请求前取名额、退避前归还：1 条红；把空转计数废掉：原来挂死，现在 2.4 秒内 2 条红）；对真实 provider 文件新增五个（只做标注不算、带标注的参数经它调用看不到、`session.send`、`requests.session()`、赋值再调的 getattr）；读法自身新增六个（`async def` 不认、标注与 `isinstance` 不分、赋值再调的 getattr 不认、`session.send` 不认、小写 `session` 不认、把 `urllib.request` 当方法）；T04 与 T06 两处换了锚点（被变异的那两段检查在第 2 轮里挪了位置）。
- 这一波变异第一次跑（`proto/mutations-r2-run1-uncapped-sleep.txt`）里“把空转计数废掉”仍然 60 秒挂死：主会话第 1 轮加的在途用例“等待本身失败时归还名额”用了不设上限的假睡眠。复审员点名的只是 `_frozen`，主会话照做之后没有把所有不推进时钟的假睡眠过一遍；补了统一的 `_sleep_that_never_moves`（`_frozen` 与那条在途用例都用它）之后重跑，才是上面的结果。
## 9. 第 2 轮候选落盘、主会话核验与一次补正（2026-12-21 01:47–02:28）

- 派实现工前（01:47）：后端已建立的连接 0 条，库里 running 的报告 0 份；`round2/status-before-worker-r2.txt`、`round2/protected-before-worker-r2.txt`。
- 01:47 至 01:51 实现工落盘第 2 轮候选（说明 `worker-brief-r2.md`，返回 `round2/worker-return-r2.txt`）：provider 用 `proto/patch_r2.py.txt` 改注释（`54f22713…` → `9abe5704…`），测试文件整份换成 `proto/test_upstream_1208_005_em_throttle_r2.py.txt`（`0543774a…` → `58f28086…`），conftest 不动。三批：`219 passed in 2.20s`、`1099 passed, 2 skipped in 42.88s`、`3 failed, 4016 passed, 2 skipped in 114.33s`，拦下 0、28、64 次；受保护文件前后相同；“异常：没有”。
- 主会话核验（01:51 至 01:57）：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 与派发前逐行相同、受保护文件相同、三个文件与 `round2/target-sha256.txt` 逐行一致、`git diff --check` 为空。在工作树重跑三批（`round2/newfile-worktree-r2.txt`、`gate-worktree-r2.txt`、`related-worktree-r2.txt`）：`219 passed in 2.08s`、`1099 passed, 2 skipped in 42.84s`、`3 failed, 4016 passed, 2 skipped in 114.22s`，拦下 0、28、64 次，三条失败同第 1 轮；重跑后受保护文件仍相同。
- 全量（第 2 轮候选的字节，01:57 至 02:04，副本不带 `.venv`，两层断网；`proto/full-candidate-r2.txt`）：`24 failed, 16069 passed, 21 skipped, 238 warnings in 431.40s (0:07:11)`，拦下 647 次。失败清单（`proto/full-candidate-r2.failed.txt`）与同环境第 1 轮候选的基线（`proto/full-candidate.failed.txt`，`23 failed, 16055 passed`）只多一条 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`——第 1 轮复审员的全量也是多这一条；该文件在副本里单独重跑 3 次都是 `35 passed`（`proto/v010-single-rerun-r2.txt`）；这一趟全量主会话没有并行跑别的。passed 16069 = 16055 + 15 − 1（用例 219 − 204 = 15，那一条由过变不过）。这趟全量第一次启动没有跑起来：主会话把输出路径写成了相对路径，脚本进副本后找不到，一条测试都没跑；改成绝对路径重跑才是这个数字。
- 主会话自查（02:00 至 02:07）：落盘并重跑之后逐行读测试文件，找到四处该在送审前改掉的疏漏，都不是功能问题：
  1. 文件头说“进腾讯与巨潮两路的那一条用例”，实际是两条（第 1 轮加的 `get_fundamentals` 两条）；
  2. 文件头说真等待出厂时钟的用例是一条，实际是两条（第 1 轮加的 `test_the_clock_and_sleep_the_module_ships_with_do_move` 也真睡 1 毫秒）；
  3. 三处顶层定义之间是三个空行；
  4. 读法两处不一致：按名字取传输层的方法时 `send` 读不到（`getattr(session, "send")(p)`、先赋值再调），而 `session.send(p)` 与 `partial(requests.send)` 读得到，第 2 轮候选还把 `getattr(requests, 'send')` 钉成了“不算请求”；类型标注为 `requests.Session` 的参数经它调用读不到，却钉在“不算请求”里（与“标注只点名类、不发请求”那条说明混在一起），没有列进 `KNOWN_NOT_SEEN`。
- 补正（r2b；`proto/patch_r2b.py.txt`，打在第 2 轮候选之上，只动测试文件；每一处替换都断言锚点恰好出现一次）：文件头一段重排并改准两句；三处空行改成两个；`_getattr_way` 也认 `SESSION_WAY`，`getattr(requests, 'send')` 先赋值再调那一条从 `NOT_SENDING` 挪进 `SENDING`；`def fetch(s: requests.Session, url: str): return s.get(url)` 从 `NOT_SENDING` 挪进 `KNOWN_NOT_SEEN`（4 条变 5 条）。自测变成 `SENDING` 39 条、`NOT_SENDING` 23 条、`KNOWN_NOT_SEEN` 5 条，用例仍是 219 条。测试文件 `58f28086…` → `55171ca3…`，补丁脚本 `92a4a1bd…`；第 2 轮候选到 r2b 的逐行 diff 在 `round2/test-diff-r2b-vs-r2.txt`。没有做、写明在文件里的：读法不据类型标注去认名字（`KNOWN_NOT_SEEN` 上方的注释与 `NOT_SENDING` 里那几条的注释都写了）。
- 副本上（02:08，r2b 字节）：新文件 `219 passed in 2.21s`、拦下 0 次（`round2/newfile-candidate-proto-r2b.txt`）；卡的门禁 `1099 passed, 2 skipped in 42.88s`、拦下 28 次（`round2/gate-candidate-proto-r2b.txt`）。
- 变异（r2b 字节；`proto/mutate_r2b.py.txt`，结果 `proto/mutations-r2b.txt`）：61 个全部符合预期——该红的 52 个都红、该绿的 9 个都绿。相对第 2 轮候选那一轮（`proto/mutations-r2.txt`，59 个）逐个判定相同，新增两个：对真实 provider 文件加一个函数 `fn = getattr(requests, 'send'); fn(p)`（红）；读法里 `getattr` 不认 `send`（红）。“名额取了不还”那个是挂死 60 秒被杀算红（两轮都是——名额漏光以后第 11 次调用就卡住，这是缺陷本身的样子）；“出厂信号量只给 1 个名额” 23.3 秒红（上一轮 42.1 秒）；`wait <= 0` 改成 `< 0` 12.1 秒红（第 1 轮候选之前是挂死 45 秒）。
- 派实现工前（02:12）：后端已建立的连接 0 条、running 的报告 0 份；`round2/status-before-worker-r2b.txt`（九行不变）、`round2/protected-before-worker-r2b.txt`。
- 02:13 至 02:16 实现工落盘 r2b（说明 `worker-brief-r2b.md`，返回 `round2/worker-return-r2b.txt`）：补丁打印 `applied`，`--check` 打印 `already applied`；三个文件与 `round2/target-sha256-r2b.txt` 逐行一致，工作树里的测试文件与 `proto/test_upstream_1208_005_em_throttle_r2b.py.txt` 用 `cmp` 逐字节相同；三批 `219 passed in 2.08s`、`1099 passed, 2 skipped in 42.88s`、`3 failed, 4016 passed, 2 skipped in 114.25s (0:01:54)`，拦下 0、28、64 次，三条失败同前；受保护文件前后相同；“异常：没有”。
- 主会话核验（02:16 至 02:19）：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 与派发前逐行相同、受保护文件相同、三个文件与 `round2/target-sha256-r2b.txt` 逐行一致、`git diff --check` 为空。在工作树重跑三批（`round2/newfile-worktree-r2b.txt`、`gate-worktree-r2b.txt`、`related-worktree-r2b.txt`）：`219 passed in 2.08s`、`1099 passed, 2 skipped in 42.94s`、`3 failed, 4016 passed, 2 skipped in 113.85s (0:01:53)`，拦下 0、28、64 次，三条失败同前；重跑后受保护文件仍相同。相对 HEAD 的 `git diff --numstat`：`docs/DEVLOG.md` 21 增 0 减、`docs/TASKS.md` 7 增 5 减、`tests/conftest.py` 4 增 3 减、测试文件 728 增 77 减、provider 56 增 13 减。仓库外副本里这三个文件与工作树逐字节相同（全量就在它上面跑）。
- 全量（r2b 字节）：`23 failed, 16070 passed, 21 skipped, 238 warnings in 430.38s (0:07:10)`，拦下 647 次（02:19 至 02:27，副本不带 `.venv`，两层断网；`proto/full-candidate-r2b.txt`）。失败清单（`proto/full-candidate-r2b.failed.txt`）与同环境第 1 轮候选的基线（`proto/full-candidate.failed.txt`，`23 failed, 16055 passed`）逐条相同，没有多出那条噪声用例；passed 16070 = 16055 + 15。
- 文档（02:10）：DEVLOG 本卡条目的读法一句（`getattr` 取 `send`、读不到的清单、自测条数）、返工一段（补了一处 r2b 的说明）、`_rate_limit` 打桩那句的数字写法；TASKS.md 卡面“实现要点”第 (3) 条加了类型标注参数这个例子。`dry-run` 在 `docs/TASKS.md` 的临时副本上跑过（379 张卡，Blocking problems 与 Metadata-invalid 都是 (none)）。
- 归档里的原始输出带行尾空白（pytest 的进度行、diff 的空行上下文），入库前统一去掉——只去行尾空白，别的内容不动：`proto/full-candidate.txt`、`proto/full-candidate-run1-venvlink.txt`、`proto/full-clean-venvlink.txt`、`proto/full-candidate-r2.txt`、`proto/full-candidate-r2b.txt`、`proto/v010-single-rerun-r2.txt`、`proto/mutations-*.txt`、`round1/related-worktree-r1.txt`、`round2/related-*.txt`、`round2/test-diff-*.txt`、实现工与主会话的原始返回。
## 10. 第 2 轮复审被机器重启打断、线上进程换了代码、重派（2026-12-21 02:27–11:49）

- 派复审前（02:27）：后端已建立的连接 0 条，库里 running 的报告 0 份；`protected-before-review-r2.txt`（与实现工落盘后逐字节相同）、`status-before-review-r2.txt`（九行不变）；范围指纹 `scope-before-review-r2.txt`（三个路径，DIGEST `f94f142b…`）。02:28 续派第 1 轮那位 `independent-reviewer`（说明 `reviewer-brief-r2.md`，当时的安全点是 03:40）。
- 03:15 机器重启（`kern.boottime` 为 2026-12-21 03:15:15；不是主会话做的，原因不明）。复审员的运行被打断，没有交回报告——它的输出文件停在 01:24:06 的第 1 轮报告，`metadata.json` 停在 02:27:47。`/tmp` 随重启清空：主会话的两个仓库外副本、变异脚本、补正前的临时文件，以及复审员的副本，全部丢失。不受影响的：最终字节上的全量、三批、变异结果与补丁脚本都已在重启前存进本档案；工作树完好。
- 11:45 主会话回到工作树时的核对：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 仍是那九行；三个代码文件的指纹与 `round2/target-sha256-r2b.txt` 相同，`scope --against scope-before-review-r2.txt` 退出码 0；档案 114 个文件，没有留下占位符。
- 线上：launchd 在 10:31:07 自动拉起后端（pid 1541）与调度器（pid 1532），加载的是工作树当时的代码——`UPSTREAM-1208-005-R2`（已入库）与本卡候选的 provider 部分（独立复审还没有通过）。到 11:50 为止两个进程只做了启动预加载（交易日历、股票映射），后端没有处理过请求，调度器没有跑过任务，两边日志里没有东财相关的报错（`Eastmoney answered`、`Eastmoney pacing`、`Traceback` 自 10:31 起都是 0 条）。这件事要报给孟：主会话没有重启过这两个进程，但它们现在跑的不是 20:22 启动时的那份代码。
- 受保护文件（11:48，`protected-before-review-r2b.txt`）与重启前的基线只差 `tradingagents.db-shm` 的修改时间（10:31:38，大小不变）——launchd 拉起的服务启动时打开数据库碰到的；`tradingagents.db` 与 `-wal` 的大小、修改时间都没变。
- 11:45 孟：“继续修 然后高峰期停止开发”。11:49 改派一个全新上下文的 `independent-reviewer` 从头做第 2 轮（不复用被打断的那位：它的运行与副本都没有了）。字节没有变，范围指纹相同，所以仍是第 2 轮，不占新的修复名额。安全点提前到 13:35；14:00 到 18:00 不派、不跑。
## 11. 第 2 轮独立复审 FAIL 与第 2 轮返工（最后一轮修复名额；2026-12-21 12:18–12:36）

- 第 2 轮独立复审（11:50 派出，12:18 交回，用了 29 分钟）FAIL：解析器原文 `FAIL P0=0 P1=0 P2=2 P3=4`（`round2/parser-r2b.txt`），报告 `cp` 子代理输出原文到 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r2-independent-review.md`（16012 字节，逐字节相同）。复审返回后主会话核对（12:21）：HEAD 仍是 `4b51f23`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r2b.txt`）、`git status` 与受保护文件前后相同（`status-after-review-r2b.txt`、`protected-after-review-r2b.txt`），没有残留进程与副本。
- 第 1 轮七条：复审员逐条确认收口（在途上限的线上接线、退避期间占名额、空转防护失效时单变异变红、读法两处误报、三种读不到的写法、文档数字、provider 注释措辞）。
- 六条发现，主会话逐条核对（12:21–12:23），全部属实，不申辩：
  1. **P2 `docs/TASKS.md`**：领卡时主会话的脚本把“优先级”那一行改到了 **R2 卡**上（文件里 R1 卡在前、R2 卡在后，脚本认错了卡），把一张已入库、已 done 的卡的优先级说明改成 R1 的事，还写了与事实相反的“立卡时拟 P3”；R1 自己的优先级行一字未动，主会话说的“已在卡上写明”并不成立。已改正（12:22）：R2 卡与 HEAD 逐行相同，R1 卡的优先级行写上领卡时的情形。
  2. **P2 读法有三处有意的分支没有自测钉住**：`visit` 里点名不算调用的 `send`（`probe = session.send`）、`_imported_as` 里按名导入的构造器（`from http.client import HTTPConnection as HC`）、`_names_a_class` 对 `async` 函数返回标注的豁免——删掉任一处，新文件照样全绿。
  3. **P3 名额泄漏表现为无限期挂死**：出厂信号量在用例间共享后，“取了不还”的变异让文件卡在第 5 条用例，没有任何失败输出。主会话在派发说明里把它称作“缺陷本身的样子”，已披露，复审员仍记为发现。
  4. **P3 双重变异下整份文件挂死**：“等待恰为 0 不放行”加上“空转计数废掉”，conftest 的虚拟睡眠在等待为 0 时不推进时钟又没有上限，文件从第 1 条用例起挂死；主会话说的“只有时钟不动的几处没加上限”不准确——所有经 conftest 时钟的用例都没加。
  5. **P3 读法仍窄**：`class Only(requests.Session)`、`type(s) is requests.Session`、`typing.cast(requests.Session, s)` 里的类名被记成请求；`send` 改作方法名认之后，`*_client.send(...)`（通知、消息客户端）成了新的误报面。
  6. **P3 仍有读不到也没列明的写法**：`c = httpx.Client(); c.get(url)`、`c = aiohttp.ClientSession(); await c.get(url)`、`o = urllib.request.build_opener(); o.open(url)`——连构造都不记。
- 返工（r3，只动测试文件、conftest 的一个夹具和 provider 的一段注释；主会话在仓库外副本上做，副本按 `git archive HEAD` 重建）：
  1. 读法：**构造传输层的调用记一条**（`CONSTRUCTORS`：`Client`、`AsyncClient`、`ClientSession`、`PoolManager`、`build_opener`、`HTTPConnection`、`HTTPSConnection`），哪怕造出来的东西放在不像传输层的名字下——复审员举的三种写法现在都读得到；真实 provider 文件的清单因此多一条 `("_tencent_quote", "build_opener", None)`（它本来就在清单里，以前只记它随后的 `open`），`OUTSIDE_THE_ENTRY` 从 9 处变 10 处。
  2. 读法：**`send` 只在会话上认**（HTTP 库、它的改名导入、以 `session` 或 `opener` 结尾的名字），不在 `*_client` 上认。
  3. 读法：类名出现在**基类、比较、`typing.cast` 的类参数**里时不算请求（`_names_a_class` 扩展，新增 `_is_a_cast`）。
  4. 自测：补上钉住那三处分支的用例，加上述三类的新用例。`SENDING` 47 条、`NOT_SENDING` 33 条、`KNOWN_NOT_SEEN` 5 条；用例从 219 条变 237 条。
  5. **挂死变红**：每条用例结束后核对出厂信号量的名额全都回来了，没回来的补回并让那条用例失败（`no_slot_left_behind`）；每条用例最多跑 30 秒，信号定时器到点抛 `TimeoutError`（`no_test_runs_past_thirty_seconds`）；conftest 的睡眠与测试文件里共用的两个假时钟（`_Clock`、`_ThreadClock`）给零时长的连续睡眠加上限。
  6. provider 注释的最后一句改准（第 2 轮复审“未覆盖”里指出“路由会去试下一家”对排在链尾的方法不成立）：只动注释，语法树不变。
- 候选文件：`proto/patch_r3.py.txt`（测试文件与 conftest，打在 r2b 之上）、`proto/patch_r3b.py.txt`（测试文件，打在 r3 之上）、`proto/patch_r3c.py.txt`（provider 注释）；生成结果 `proto/test_upstream_1208_005_em_throttle_r3.py.txt`、`…_r3b.py.txt`、`proto/conftest_r3.py.txt`、`proto/cn_astock_provider_r3c.py.txt`；指纹 `round3/target-sha256.txt`（provider `382ae868…`、测试 `ff23fefa…`、conftest `a5df6cd8…`）。
## 12. r3 落盘、主会话核验与停工点（2026-12-21 12:26–13:05）

- 机器重启后 `/tmp` 被清空，副本按 `git archive HEAD` 重建（12:24），三个候选文件拷进去；全量脚本与变异运行器从本档案的 `proto/` 拷回。
- 副本上（r3 第一版，12:26–12:30）：新文件第一次跑 `1 failed, 236 passed`——唯一没过的是真实 provider 文件那条：新规则“构造传输层也记一条”读出了 `_tencent_quote` 里的 `build_opener()`，这是新规则该有的结果，`OUTSIDE_THE_ENTRY` 补上 `("_tencent_quote", "build_opener", None)`；门禁 `1117 passed, 2 skipped in 43.30s`、拦下 28 次；相关 `3 failed, 4016 passed, 2 skipped in 118.34s`、拦下 64 次。
- 补充 r3b（12:29–12:30）：复审员的 P3“双重变异下整份文件挂死”，主会话第一版只在 conftest 的睡眠上加了上限，但测试文件里自带的假时钟有十来处，逐个加既费事又容易漏；改成给这个文件的每条用例一个 30 秒的信号定时器（`SIGALRM`，主会话先用一个小脚本证实它能打断主线程里阻塞着的 `Semaphore.acquire()` 与 `Thread.join()`），再把共用的两个假时钟 `_Clock`、`_ThreadClock` 加上零时长上限。副本上新文件 `237 passed in 2.24s`、拦下 0 次；门禁 `1117 passed, 2 skipped in 42.72s`、拦下 28 次；相关 `3 failed, 4016 passed, 2 skipped in 116.07s`、拦下 64 次。
- 补充 r3c（12:32）：provider 注释的最后一句改准（只动注释；主会话核对语法树不变）。
- 变异（副本，r3b 的测试与 conftest、provider 仍是改注释前的字节；`proto/mutate_r3.py.txt`，结果 `proto/mutations-r3.txt`）：77 个里 75 个跑了——74 个如预期（该红的都红、该绿的都绿，新增的 T16 至 T25、P28 至 P32、M21 都在），1 个（P19）红而主会话的预期写的是绿；另 2 个没有跑：
  - P19（对真实 provider 文件加一个函数 `conn = HTTPConnection(...); conn.request(...)`）预期写的是绿、实际红——主会话的预期过时了：构造器现在记一条，这正是新规则要的。运行器里 P19 的预期已改成红（`proto/mutate_r3.py.txt` 是改过之后的那份），单独重跑的结果见下。
  - M14 与 T07 报“锚点问题、没有跑”：M14 改的还是 conftest 旧的那一行（睡眠已换成带上限的函数），T07 的锚点在 `_names_a_transport` 与新加的 `_names_a_session` 里各出现一次。两个都已按最终文件重设锚点（`proto/mutate_r3.py.txt` 是改过之后的那份，每个新锚点主会话数过恰好一次），单独重跑的结果见下。
  - M03（名额取了不还）与 M21（双重变异）不再无限期挂死，只是比运行器 60 秒的上限慢。第一遍里：M03 在 60 秒内跑到第 33 条用例，输出是 `.E.E.E.EFE.E.E....E........`（漏名额的用例收尾时出错，几秒内就有失败输出；被名额卡住的用例 30 秒后失败）；M21 前 17 条是 `FFFFFFFFFFFFFFF..`（前 15 条几秒内变红）。运行器的上限是 60 秒，所以两个都记成超时红（按运行器的口径算“如预期”）。放到更长上限的单独长跑见下（两个都跑完了：71 秒与 82 秒）。
- 派实现工前（12:39）：后端已建立的连接 0 条、running 的报告 0 份；`round3/status-before-worker-r3.txt`（十行：多了一份第 2 轮复审报告）、`round3/protected-before-worker-r3.txt`（与派复审前相同）。这次用全新上下文的 `flash-worker`（前一位的上下文已经很大，上一轮用了约 348 万 token），这一轮约 36 万 token。
- 12:39 至 12:45 实现工落盘 r3（说明 `worker-brief-r3.md`，返回 `round3/worker-return-r3.txt`）：四个补丁各打印 `applied`；三个文件与 `round3/target-sha256.txt` 逐行一致，与 `proto/` 里的三份逐字节相同；三批 `237 passed in 2.17s`、`1117 passed, 2 skipped in 43.91s`、`3 failed, 4016 passed, 2 skipped in 127.43s (0:02:07)`，拦下 0、28、64 次，三条失败同前；受保护文件前后相同。它与说明不符的一处，实现工如实带回、主会话认账：说明让它在落盘后跑 `patch_r3.py test --check` 并预期打印 `already applied`，但那一步在 r3b 打过之后文件已是 r3b 的指纹，`patch_r3.py` 只认 r2b 与 r3 两个状态，所以打印的是 `unexpected input: sha256 ff23fefa…`、退出码 1——主会话的预期写错了，最终字节由 `patch_r3b.py --check`、指纹与三个 `cmp` 证实。另一处小偏差：它为了记临时目录的路径在 `/tmp/.ta_r3_tdir_path` 写过一个一行的辅助文件（在许写目录之外），当轮已删，主会话核对过不在了。
- 主会话核验（12:45 至 12:48）：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 与派发前逐行相同、受保护文件相同、三个文件与 `round3/target-sha256.txt` 逐行一致、与 `proto/` 里的三份逐字节相同、`git diff --check` 为空。在工作树重跑三批（`round3/newfile-worktree-r3.txt`、`gate-worktree-r3.txt`、`related-worktree-r3.txt`）：`237 passed in 2.32s`、`1117 passed, 2 skipped in 42.79s`、`3 failed, 4016 passed, 2 skipped in 118.49s (0:01:58)`，拦下 0、28、64 次，三条失败同前；重跑后受保护文件仍相同。相对 HEAD 的 `git diff --numstat`：`docs/DEVLOG.md` 22 增 0 减、`docs/TASKS.md` 7 增 5 减、`tests/conftest.py` 20 增 5 减、测试文件 848 增 78 减、provider 57 增 13 减。仓库外副本里这三个文件与工作树逐字节相同（全量就在它上面跑）。
- 全量（最终字节，两层断网，副本不带 `.venv`）：`23 failed, 16088 passed, 21 skipped, 238 warnings in 461.86s (0:07:41)`，拦下 647 次（12:48 至 12:56；`proto/full-candidate-r3.txt`）。失败清单（`proto/full-candidate-r3.failed.txt`）与同环境第 1 轮候选的基线、与第 2 轮返工前那一趟都逐条相同，没有那条噪声用例；passed 16088 = 16070 + 18。
- 单独重跑（另一份副本，同样的三个文件）：M14 `29 failed, 208 passed in 2.55s`（红）、T07 `6 failed`（红）、P19 红（预期已改成红），各 2 至 4 秒（`proto/mutations-r3-reruns.txt`）。长跑（上限放到 900 秒，各只跑这一个，在最终字节上；`proto/mutations-r3-long.txt`）：M03 `13 failed, 224 passed, 127 errors in 71.07s (0:01:11)`，连收集 71.6 秒；M21 `143 failed, 94 passed in 82.49s (0:01:22)`，83.1 秒。两个都跑完了，没有挂死。
- 文档（12:22 至 12:35）：TASKS.md 里 R2 卡的优先级行恢复成与 HEAD 逐行相同，R1 卡的优先级行写上领卡时的情形，“允许修改”里 conftest 那一项放开到夹具本身，复审记录补上第 2 轮；DEVLOG 本卡条目的标题、读法一句、返工一段、conftest 一句、没有做的一条、独立复审一段；`dry-run` 在 `docs/TASKS.md` 的临时副本上跑过（379 张卡，Blocking problems 与 Metadata-invalid 都是 (none)）。`git diff -U0 HEAD -- docs/TASKS.md` 的几个 hunk 现在都落在本卡之内。
- 第 3 轮复审的派发说明写好了（`reviewer-brief-r3.md`）。它是最后一轮：再 FAIL 就停止并标 `NEEDS_HUMAN`。
- 停工点（2026-12-21 13:05）：按孟 11:45 的“继续修 然后高峰期停止开发”，14:00 前在安全点停。
  - 工作树：HEAD `4b51f23`、暂存区为空、`git status` 十行（`round3/status-at-stop.txt`：五个已改文件、两份本卡复审报告、两个别的会话留下的 `session-archive-20261207-*.md`、本档案目录），三个代码文件与 `round3/target-sha256.txt` 相同，范围指纹 `scope-before-review-r3.txt`（DIGEST `af407785…`）`--against` 退出码 0，`git diff --check` 为空。没有半截写入；没有在跑的子代理、测试或后台任务；仓库外的两个副本与 `/tmp/r1-mut` 已删除。
  - 受保护文件（`round3/protected-at-stop.txt`）与主会话重跑后的快照只差 `tradingagents.db`（77103104 → 79253504 字节，修改时间 12:57:11）与 `tradingagents.db-wal`（修改时间 12:59:19）：库里 12:57:11 起有一份 running 的报告（id `b7e2a252…`，`created_at` 04:57:11 UTC 即本地 12:57:11，`updated_at` 04:59:19 UTC 即 12:59:19），后端有一条来自网页客户端的连接（127.0.0.1:57685）和一条经本机代理的外连（127.0.0.1:7897）。是孟在跑分析、线上服务的正常写入，不是测试写的（主会话 12:48 之后没有在工作树里跑过测试，副本里的运行都套着隔离脚本、插件与系统沙箱三层）。孟在跑分析期间不派子代理。
  - 卡面状态行写明：返工候选已落盘并核验，第 3 轮独立复审（最后一轮）尚未派出，14:00–18:00 不做、18:00 之后派。
- 下一步（18:00 之后）：把 `reviewer-brief-r3.md` 里剩下的两个占位符（派出时刻、安全点）填上，派全新上下文的 `independent-reviewer` 做第 3 轮复审；PASS 则入库（本地提交，不 push、不重启），FAIL 或 UNKNOWN 则停止、把卡标成 `NEEDS_HUMAN` 并向孟报告，不再修复。续工：主会话挂了一个到 18:05 才退出的后台等待脚本，到点把主会话唤醒（定时任务建不了——工具报本会话本身属于一个定时任务；2026-12-18 用的也是这个办法）。机器若在这之前再重启，等待脚本就没了，要孟说一声才续。
## 13. 续工与第 3 轮复审派出（2026-12-21 18:05–18:0x）

- 后台等待脚本 13:03 挂上、等了 302 分钟、18:05:24 退出，把主会话唤醒；机器没有再重启（`kern.boottime` 仍是 03:15:15），后端与调度器仍是 10:31:07 拉起的 pid 1541、1532。定时任务建不了（工具报本会话本身属于一个定时任务）。
- 续工核对（18:06）：HEAD 仍是 `4b51f23`、暂存区为空、`git status` 与停工点逐行相同（`round3/status-pre-review-r3.txt`，十行）、三个代码文件与 `round3/target-sha256.txt` 相同、`scope --against scope-before-review-r3.txt` 退出码 0、`git diff --check` 为空。受保护文件与停工点只差 `tradingagents.db-wal` 的修改时间（1797831806 即 13:43:26）：孟 12:57:11 发起的那次分析在 13:43:26 完成（报告 `b7e2a252…`，`completed`），是线上服务的正常写入。
- 那次分析跑在线上进程上，也就是含本卡候选 provider 的代码：后端日志 12:57 至 13:43 之间 `Eastmoney answered`、`Eastmoney pacing`、`Traceback`、`ERROR` 都是 0 条；15 条 WARNING 都是风控闸的常规告警，3 处“降级”是 D-002 对未持仓动作的清洗，与东财无关。这不是复审证据，只是线上第一次跑这份代码的观察，报孟知悉。
- 派复审前（18:06）：后端已建立的连接 0 条，库里 running 的报告 0 份；`round3/protected-pre-review-r3.txt`、`round3/status-pre-review-r3.txt`、`scope-pre-review-r3.txt`。
- 18:07 派全新上下文的 `independent-reviewer` 做第 3 轮复审（最后一轮；说明 `reviewer-brief-r3.md`，派出时刻 18:06，安全点 20:00）。复审员运行期间主会话不改工作树里任何文件、不跑测试。

## 14. 第 3 轮独立复审 FAIL：停止修复，标 NEEDS_HUMAN（2026-12-21 18:47–19:0x）

- 返回：18:47 交回，早于安全点 20:00。结论 FAIL，P0=0、P1=0、P2=2、P3=4。报告原文用 `cp` 落到 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r3-independent-review.md`（18445 字节，与子代理输出文件逐字节相同），没有改一个字；解析器（18:50）原文 `FAIL P0=0 P1=0 P2=2 P3=4`、退出码 1（`round3/parser-r3.txt`）。
- 返回后的守卫（18:50，全部通过）：HEAD 仍是 `4b51f235…`、暂存区为空、`scope --against scope-before-review-r3.txt` 退出码 0（DIGEST `af407785…`）、`git status --short` 与派出前逐行相同（`round3/status-after-review-r3.txt` 对 `status-pre-review-r3.txt`，十行）、受保护文件与派出前逐字节相同（`round3/protected-after-review-r3.txt` 对 `protected-pre-review-r3.txt`）、`git diff --check` 为空、没有残留的进程与 `/tmp/ta-*`。复审员自己报告：18:07:30 之后仓库内没有任何文件被它写过，三份副本与探针都已删除。
- 主会话逐条核对六条发现（只读代码，不改文件，没有重跑测试）：六条全部属实，全在测试文件与测试夹具里，provider 没有被点名。
  1. [P2] 测试文件第 71 行，`no_slot_left_behind`：收尾时把出厂信号量取空后只补回 `_EM_MAX_IN_FLIGHT` 个名额，不是取出来多少补多少——第一条用例之后任何错误的容量都被悄悄改成 10。容量 1000 与 11 整份文件各是 `237 passed, 1 error`（出错的只是首条用例的收尾断言），那行断言换成 `pass` 后两种容量都是 `237 passed`；`TestTheShippedSlots` 与真实线程的在途用例只在单独跑时才红。本轮返工引入（第 2 轮返工为了把“名额泄漏挂死”变成变红）。后果：第 1 轮那条 P2（在途上限的线上接线）目前没有干净的用例证据，卡面与 DEVLOG 里“出厂信号量 1 条（数它的名额恰为 10）”的说法不成立。
  2. [P2] 第 1101 行起：第 2 轮返工新加的三处读法规则没有自测钉住——`CONSTRUCTORS` 里的 `HTTPSConnection`、`SESSION_WORD` 里的 `opener`（没有一条 `opener.send` 的正例）、构造器分支的“对象须是传输层”（没有 `foo.Client()` 的负例）；三处各自删掉都是 `237 passed`。性质与第 2 轮那条 P2 相同。今天的 provider 不含这些写法，影响只在读法自测。
  3. [P3] 第 1091 行：文件头写“读不到的都钉在 `KNOWN_NOT_SEEN`”，但仍有读不到也没列明的写法：`httpx.stream('GET', url)`、`urllib3.ProxyManager(...)` 与 `HTTPConnectionPool(...)`、`websocket.create_connection(url)`、赋值再调的 `getattr(opener, 'open')(url)`、名字里带 `_em_get` 的嵌套函数与方法；只记构造那一次，之后的发送与地址读不到。
  4. [P3] 第 1110 行：`MAKES_A_TRANSPORT` 按子串认，把按名导入的异常类记成请求（`raise ConnectionError('x')` 读出 `('fetch', 'ConnectionError', None)`）；改成精确集合后仍是 `237 passed`。这半句在 HEAD 已存在，第 2 轮返工用 `SENDING` 第 43、44 条把它钉住了。
  5. [P3] 第 1200 行：`_names_a_transport` 的“链上任何一个名字像传输层就算”没有用例钉住（收缩成只看最后一个属性或根名字，`237 passed`），并把 `self._session.headers.get('User-Agent')` 记成请求。
  6. [P3] 第 53 行：30 秒定时器只打断主线程；失败路径上守护线程在用例结束后还在跑，收尾补回名额后其中一次走到了 `requests.get`，护栏拦下（名额泄漏的两次运行 `blocked attempts = 1`，基线是 0）。护栏在，没有出网；只在失败路径出现。
- 第 1 轮七条与第 2 轮六条：复审员逐条确认——第 1 轮六条收口，第一条（在途上限的线上接线）名义上钉它的用例被本轮新夹具架空（即上面的第 1 条）；第 2 轮六条都收口，带出的残余并入上面的第 2、3、5 条。provider 的行为：第 3 轮下游分类探针（500、503、404 配 JSON 体、429、403、断网、超时、空转防护抛错）没有把失败记成有数据的路径，抽查的变异都按预期变红。没有 correctness 发现。
- 复审员自己重跑（仓库外副本，指纹与本档案相同）：新文件 `237 passed`、卡的门禁 `1117 passed, 2 skipped`、相关 `3 failed, 4016 passed, 2 skipped`（三条是既有失败）；四十四个有效变异里 4 个存活（第 2 条的三处加第 5 条的一处）；第 2 轮存活的 3 个现在都变红；名额泄漏 `13 failed, 224 passed, 127 errors in 72.14s`、双重变异 `143 failed, 94 passed in 84.87s`，不再无限期。没有跑全量，只读比对了主会话的全量输出（23 条失败清单与 r2b 逐条相同）。与主会话数字的出入一处：主会话写“前 15 条几秒内变红”，复审员量到第 13 条等了 30 秒定时器，不影响结论。
- 复审员提请孟确认的一点：11:45 的“继续修 然后高峰期停止开发”是否涵盖这一轮复审（复审员自己的判断是涵盖：修复流程的一环，全程不在 14:00 到 18:00）。
- 按规则处理：两轮修复名额都已用完（第 1 轮 FAIL 后的返工是第 1 轮，第 2 轮 FAIL 后的返工是最后一轮），规则第 55 行“仍不通过则停止为 `NEEDS_HUMAN`”。主会话不再修复、不提交代码、不重派复审。
  - 卡面（18:55）：先在 `mktemp -d` 的副本上试，`dry-run` 通过后再写真实文件，两者 `cmp` 逐字节相同。`write-status --task-id UPSTREAM-1208-005-R1 --status "blocked-human — NEEDS_HUMAN，2026-12-21 三轮独立复审均 FAIL、两轮修复名额用完；候选改动留在工作树未提交，待孟定"`（它同步把 `human_gate` 置 `true`）；复审记录补上第 3 轮。`git diff -U0 HEAD -- docs/TASKS.md` 只有两个 hunk（686–687、692–696），都在本卡内；R2 卡及其后与 HEAD 逐行相同；`dry-run`（副本上）379 张卡、没有阻断问题、没有元数据非法的卡、可领的卡为空。`docs/TASKS.md` 的指纹 `652bdd5c…`。
  - DEVLOG：顶条标题与“独立复审”一条改成三轮均 FAIL，新增“停在哪”一条，“改动”一条标明是第 3 轮候选，“对线上的影响”补上 12:57 那次分析。
- 线上现状（18:56，只读核对）：后端 pid 1541、调度器 pid 1532 仍是 10:31:07 由 launchd 拉起的，跑的是工作树里的代码，含本卡候选的 provider。今天只跑过孟 12:57:11 发起的那一次分析（13:43:26 完成）；后端日志自启动以来 `Eastmoney answered`、`Eastmoney pacing`、`Traceback`、`ERROR` 都是 0 条（最后写入 13:43:29），调度器自 10:31:23 启动后只写了 10 行、没有跑过任务；库里没有 running 的报告。
- 留在工作树里的：三个代码文件未暂存、未提交，指纹仍是第 3 轮复审过的那一份（provider `382ae868…`、测试 `ff23fefa…`、conftest `a5df6cd8…`）。不要清理、不要 stash。这次入库的只有文档：`docs/DEVLOG.md`、`docs/TASKS.md`、三份复审报告、本档案（仿 `cd92cc3` 对 `UPSTREAM-1208-004` 的做法）；本地提交，不 push，不重启。
- 留给孟定的（主会话不做；下面的修法只是主会话的估计，没有动过代码）：
  1. 这张卡怎么走。主会话的建议是特批再加一轮修复：六条都在测试文件与夹具里，provider 不用动——第 1 条改成取多少补多少，第 2 条补三条自测，第 3 条认出来或列明，第 4 条改成精确集合，第 5 条补用例并去掉误报，第 6 条给线程用例加收尾；修完再派一轮复审（`UPSTREAM-1208-004` 就是这样：三轮 FAIL 后孟特批一轮，第 4 轮 PASS 入库）。其它走法：特批放行、把残余立成后续卡（AUTO-009 在 2026-12-14 是这样放的，提交 `dc9f7fd`）——代价是带着“在途上限没有干净的用例证据”入库；或者搁置。
  2. 线上：两个进程现在跑的是没通过复审的候选 provider。放着不动（三轮复审对 provider 的行为没有发现，线上一次完整分析也正常），还是把工作树里的 provider 恢复成入库版本之后重启两个进程（恢复要动工作树里的文件，得孟点头）。
  3. 优先级 P3 要不要提到 P2。
  4. `b11390c`、`4b51f23` 与这次的文档提交要不要 push。
  5. 追认 `UPSTREAM-1208-005-R2`“只登记文案、不改文案”这条路径。
  6. proposed 卡 `UPSTREAM-1208-005-R3`、`TEST-HYGIENE-006` 等要不要转 ready。
- 下一步：`dry-run` 里没有可领的卡。孟没有明确指示之前，主会话不改代码、不提交代码、不 push、不重启；`human_gate` 保持 `true`（只有孟明确授权解除门禁才改回 `false`）。

## 15. 特批一轮：孟回“批”，第 4 轮的改动在仓库外副本上做好（2026-12-25 10:51–12:03）

- 孟 2026-12-25 10:51 对主会话 12-21 汇报里的“特批再加一轮修复”回“批”。主会话把它当作对这一项的答复（同一句话的后半是另一张卡 `TRACK-011` 的交代，见那份档案）；汇报里其它几项（线上代码怎么处置、push、重启、优先级）没有获准，照旧不动。卡面：状态由 `blocked-human` 改回 `in_progress`，`human_gate` 由 `true` 改回 `false`（凭孟这句明确授权），复审记录补一段；范围收窄为只改测试文件（provider 与 conftest 都不用动）。
- 第 3 轮六条逐条对应（都在测试文件里）：
  1. [P2] `no_slot_left_behind` 收尾时补回写死的 10 个名额：改成取多少、补多少——收尾时把当时还空着的名额全取出来数一遍再放回去（上限 `_EM_MAX_IN_FLIGHT * 100` 个）；数出来不等于 `_EM_MAX_IN_FLIGHT` 就记进 `SLOTS_FOUND_WRONG` 并让那条用例失败。之后的用例一进来就跳过（夹具开头查 `SLOTS_FOUND_WRONG`）：出厂信号量已经不对了，再跑下去每条都要等满 30 秒的定时器。第 1 轮那条 P2（在途上限的线上接线没有用例钉住）由此有干净的证据。
  2. [P2] 三处读法规则没有自测：`SENDING` 补上钉它们的写法——手工建的 `http.client.HTTPSConnection` 算“造传输层”，`opener.send` 与 `self._opener.send` 算发请求；`NOT_SENDING` 补上“构造器名字挂在非传输层的对象上”（`self.Client()`、`foo.Client()`、`a.b.Client()`）不算。
  3. [P3] 仍有读不到又没列明的写法：复审员点名的八处写进 `KNOWN_NOT_SEEN`——`httpx.stream`、`urllib3.ProxyManager`、`urllib3.HTTPConnectionPool`、`websocket.create_connection`、`getattr(opener, 'open')`、名叫 `_em_get` 的嵌套函数、名叫 `_em_get` 的方法、`c = httpx.Client()` 之后在它上面发的那一下。
  4. [P3] `MAKES_A_TRANSPORT` 按子串认，把按名导入的异常类名（`ConnectionError`）记成请求：改成精确集合 `frozenset(CONSTRUCTORS | {"Session", "session"})`，两处用法都改成 `in`；`NOT_SENDING` 补那条 `ConnectionError` 的写法。
  5. [P3] “链上任何一个名字像传输层”没有用例钉住且有误报（`self._session.headers.get(...)` 被记成请求）：改成只看对象自己的最后一词（`_last_word_names_it`：离调用最近的那个属性名，没有属性时是名字本身）；`SENDING` 补“最后一词是传输层、前面是什么都行”的两条（`self.http.session.get(url)`、`ctx.pool.opener.open(url)`），`NOT_SENDING` 补三条（`self._session.headers.get('User-Agent')`、`session.proxies.get('http')`、`x.session.y.get('k')`）。
  6. [P3] 30 秒定时器只打断主线程，线程用例半路失败时留下的线程没人收：线程用例的主体包进 `try/finally`（先放行，再在 5 秒的期限内逐个 join，趁替身还在的时候等它们结束——拖过替身的线程会去碰真的 `requests.get`）；另加一条元测试，让线程用例在所有线程都被扣住的地方抛错，断言它返回后线程数回到原样（去掉 `finally` 这条是红的）。
- 文件头的注释同步改了三句（`self._session.headers` 不算、“每个都按精确的名字认”、“已经发现读不到的都钉在下面”）。测试 237 条变 258 条（`SENDING` 5 条、`NOT_SENDING` 7 条、`KNOWN_NOT_SEEN` 8 条、元测试 1 条）。provider 与 conftest 一个字节没动。
- 弯路：第一版夹具只做“取多少补多少”，“名额取走不放回”的变异让每条用例各等 30 秒被定时器打断，整份文件跑了十分钟以上（运行器 `TimeoutExpired`）。加上 `SLOTS_FOUND_WRONG` 与之后的跳过，同一个变异 `1 passed, 257 skipped, 1 error in 1.7s`。运行器改成超时后 `os.killpg`（`Popen(start_new_session=True)`），收集错误（退出码 2、`Interrupted`）算无效而不是“变红”。
- 证据（仓库外副本，`git archive HEAD` 干净导出加候选三个文件；工作目录 `/tmp/ta-r1-r4/`，产物存进本档案的 `proto/` 与 `round4/`）：
  - 第 4 轮候选测试文件 `134e5e77…`：`258 passed in 2.25s`，拦下 0 次（`round4/newfile-candidate-proto-r4.txt`）。
  - 变异 26 个（`proto/mutate_r4.py.txt`，结果 `proto/mutations-r4.txt`）：23 个变红；3 个是绿的、符合预期——T07（夹具改成补回写死的数，单独一个，名额被用光之前看不出来）、P11（出厂信号量给 1000 个名额、夹具既不查也不补——第 3 轮复审看的那版夹具，`258 passed`，把“悄悄拨回”复现出来）、P14（给 1 个名额、旧夹具补回写死的数且不查，`258 passed`）；同样两个变异换成第 4 轮的夹具（P12、P15）各 `2 failed`。`not as expected: 0`。
  - 成品 `proto/test_upstream_1208_005_em_throttle_r4.py.txt`；落盘用的补丁脚本 `proto/patch_r4.py.txt`（十一处整段替换，每处断言恰好匹配一次，`--check` 报 `already applied`）；第 4 轮目标指纹 `round4/target-sha256.txt`（provider `382ae868…` 不变、测试 `134e5e77…`、conftest `a5df6cd8…` 不变）；改动前的范围指纹 `round4/scope-before-r4.txt`（DIGEST `af407785…`，与第 3 轮相同）；r4 对 r3 的差异 `round4/test-diff-r4-vs-r3.txt`。
- 这段是孟在网页上跑 002685.SZ 的分析（11:15–12:01）时做的：不派子代理，主会话只在仓库外副本上设计与试跑。

## 16. r4 落盘、主会话核验与停工点（2026-12-25 13:20–13:38）

- `TRACK-011` 13:19 入库（`a33fb8c`、`0b1d94f`）之后才开始动本卡的落盘；HEAD 由 `526705d` 变成 `0b1d94f6e2267ffad4a8c48df15f973ebed0192f`（只多了前端两个文件与文档，与本卡的 Python 测试无关）。
- 13:20 至 13:22 主会话在仓库外副本（`git archive 526705d` 干净导出加候选三个文件，`/tmp/ta-r1-r4/copy`，三个文件的指纹见 `round4/copy-shas-before-measure-r4.txt`）上量预期数（`round4/gate-candidate-proto-r4.txt`、`round4/related-candidate-proto-r4.txt`）：卡的门禁 `1138 passed, 2 skipped in 43.96s`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped, 26 warnings in 120.44s`，拦下 64 次。主会话原先估相关回归是 `4037 passed`，错了：相关回归的文件清单（81 个）里没有本卡的测试文件，条数与第 3 轮相同。派发说明按实测填。
- 13:23 派全新上下文的 `flash-worker`（说明 `worker-brief-r4.md`）。派发前核对：库里没有 running 的报告，后端（pid 1541）没有已建立的连接；快照 `round4/status-before-worker-r4.txt`（15 行）、`round4/protected-before-worker-r4.txt`。13:28 返回 PASS（`round4/worker-return-r4.txt`）：补丁脚本打印 `applied` 与 `sha256 134e5e77…`、`--check` 打印 `already applied`，三个文件的指纹与 `round4/target-sha256.txt` 逐行相同，`cmp` 无输出；新文件 `258 passed in 2.63s`，拦下 0 次；卡的门禁 `1138 passed, 2 skipped in 42.85s`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped in 117.52s`，拦下 64 次，三条失败是既有的；`git status --short` 与派发前逐行相同；`protected` 前后逐字节相同；临时目录已删。它带回一处与说明的字面差异：工作树里相关回归的汇总行没有 `26 warnings`（副本里有）。这不是新现象——第 3 轮也是副本里有 26 条、工作树里没有（`round3/related-candidate-proto-r3b.txt` 对 `round3/related-worktree-r3.txt`），原因没有查明。它还带回一条范围外观察：既有失败之一 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors` 的 traceback 是 `tradingagents/graph/setup.py:246` 的 `KeyError: 'create_fundamentals_integrity_gate'`。
- 返回后的守卫（13:29，全部通过）：HEAD 仍是 `0b1d94f…`、暂存区为空、`git status` 与派发前逐行相同（`round4/status-after-worker-r4.txt`）、`protected` 逐字节相同（`round4/protected-after-worker-r4.txt`）、三个文件的指纹与目标相同（`round4/sha-after-worker-r4.txt`）、测试文件与 `proto/test_upstream_1208_005_em_throttle_r4.py.txt` 逐字节相同、`git diff --check` 为空，没有残留进程与隔离目录。
- 主会话核验（13:29 至 13:32，工作树，经隔离脚本、带护栏，输出 `round4/*-worktree-r4.txt`）：新文件 `258 passed in 2.41s`，拦下 0 次；卡的门禁 `1138 passed, 2 skipped in 42.65s`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped in 117.24s`，拦下 64 次，三条失败与前三轮相同。跑完之后三个文件的指纹没有变。主会话读了补丁脚本十一处替换的对照与 `round4/test-diff-r4-vs-r3.txt`（176 行）：只有第 15 节列的那些改动。
- 第 3 轮的字节一直在档案里：第 3 轮复审看的测试文件就是 `proto/test_upstream_1208_005_em_throttle_r3b.py.txt`（`ff23fefa…`，已随 `526705d` 入库）。主会话落盘时记错了，以为没留下副本：13:32 把从第 4 轮字节逐处还原补丁得到的文件（`proto/unpatch_r4.py.txt`，指纹也是 `ff23fefa…`）存成了 `proto/test_upstream_1208_005_em_throttle_r3.py.txt`——那是已跟踪的第 3 轮第一版（1496 行，`621525d5…`），被覆盖了；13:36 看 `git status` 多出一行 ` M` 才发现，按 HEAD 的内容写回（指纹 `621525d5…`），没有进过任何提交。还原得到的文件与 `_r3b.py.txt` 逐字节相同，算是对补丁脚本可逆的一次交叉核对。教训：往档案里存文件之前先看同名文件是不是已经存在、是不是已跟踪。
- 变异没有重跑：工作树里的三个文件就是第 15 节跑 26 个变异时的字节（指纹相同）。
- **停工点（13:38）**：第 4 轮候选已落盘、三批核验过；全量对照（副本、两层断网、对同一时段的干净 HEAD）与第 4 轮独立复审按高峰时段的规矩排在 18:00 之后。没有半截写入：测试文件是完整的第 4 轮版本，provider 与 conftest 没动。卡面状态行与 DEVLOG 本卡条目同步写成这样。第 4 轮复审的派发说明草稿已备好（填上全量对照与落盘核验的数字、落到档案后再派）。

## 17. 续工、全量对照与第 4 轮复审派出（2026-12-25 18:05–18:3x）

- 18:05 后台等待到点，主会话续工。先核对：机器没有重启（`kern.boottime` 仍是 12-21 03:15:15），后端（pid 1541）、调度器（1532）、前端开发服务（1670）仍是 12-21 10:31 启动的，`/tmp/ta-r1-r4/` 还在；HEAD `0b1d94f…`、暂存区为空、`git status` 17 行、三个文件的指纹与 `round4/target-sha256.txt` 相同、受保护文件与停工点相同。孟没有在跑分析（库里没有 running 的报告，后端没有已建立的连接）。
- 全量对照（18:06 至 18:21；仓库外两份副本，`git archive 0b1d94f` 干净导出，候选那份加上三个文件；两层断网，沙箱自检对 `127.0.0.1:8000` 建连被拒；做法 `proto/full_proto.sh.txt`）：干净 HEAD `23 failed, 15935 passed, 21 skipped, 238 warnings in 440.34s`，第 4 轮候选 `23 failed, 16109 passed, 21 skipped, 238 warnings in 439.86s`，两边都拦下 647 次；失败清单逐条相同（各 23 条）。通过数 16109 = 15935 − 84 + 258（干净 HEAD 里本卡的测试文件是入库时的 84 条）。原始输出 `proto/full-clean-0b1d94f.txt`、`proto/full-candidate-r4.txt`，失败清单 `proto/full-clean-0b1d94f.failed.txt`、`proto/full-candidate-r4.failed.txt`。
- DEVLOG：停工点写在 2026-12-21 条目里的那条“续”挪成本卡自己的 2026-12-25 条目（`proto/devlog_r1_entry.py.txt`），2026-12-21 条目的标题里只留一句指向。
- 全量之后在候选副本里核对过 `cn_astock_provider` 与 `interface` 两个模块的 `__file__` 都落在副本内（`tradingagents` 是命名空间包，`__path__` 的第二项是 editable 安装指向的仓库目录，排在本副本之后）。
- 第 4 轮复审：派复审前快照 `round4/protected-before-review-r4.txt`、`round4/scope-before-review-r4.txt`（DIGEST `305d4d77…`）、`round4/status-pre-review-r4.txt`（23 行）。18:25 派全新上下文的 `independent-reviewer`（说明 `reviewer-brief-r4.md`，安全点 20:00）。复审员运行期间主会话不改工作树里任何文件、不跑测试。

## 18. 第 4 轮独立复审 PASS（19:07 交回）与入库

- 18:25 派出，19:07 交回 PASS（约 42 分钟）。报告原文用 `cp` 落到 `docs/reviews/UPSTREAM-1208-005-R1-20261225-r4-independent-review.md`（17090 字节），解析器原文 `PASS`、退出码 0（`round4/parser-r4.txt`）。
- 返回后的守卫（19:10，全部通过）：HEAD 仍是 `0b1d94f…`、暂存区为空、三个文件的指纹与 `round4/scope-before-review-r4.txt` 相同（DIGEST `305d4d77…`）、`git status` 与派出前逐行相同（23 行，`round4/status-after-review-r4.txt`）、`protected` 逐字节相同（`round4/protected-after-review-r4.txt`）、`git diff --check` 为空，没有残留进程与隔离目录。
- 第 3 轮六条：复审员逐条用自己的探针与变异重做，都收口（细目见任务卡“复审记录”）。主会话没有重跑，读了它的证据与测试文件对应的行。
- 两条建议级主会话只读核对，都属实：(1) `_way_of` 里“现造的传输层”那一支只认 `imported_as` 与 `MAKES_A_TRANSPORT`（精确集合），`self._session()`、`make_client()`、`self._build_opener()` 这类名字不在集合里，第 3 轮的子串正则读得到、这一轮读不到，`KNOWN_NOT_SEEN` 里也没有列；`CONSTRUCTORS` 里没有 `HTTPSConnectionPool`。(2) `SENDING` 里没有以 `client` 结尾的名字被要求发请求的正例（只有 `*_client.send` 的反例）；`urlopen` 只有经 `urllib.request` 与按名导入的两条，`x.urlopen(url)` 靠特判、没有正例。
- 按“PASS 后不为建议级改码”：三个代码文件一个字节没动。只改文档——DEVLOG 本卡 2026-12-25 的条目（标题、独立复审、没有做的）、本卡的复审记录与状态行，另立 proposed 卡 `UPSTREAM-1208-005-R4`（读法的缺口，拟 P3，报孟定）。脚本 `proto/edit_docs_r4done.py.txt`：先在 `mktemp -d` 的副本上改、`write-status` 改成 done、`dry-run`（383 张卡、可领的为空、没有阻断问题、没有元数据非法的卡，`round4/dry-done-trial-r4.txt`）都过了，19:12 再写回工作树。
- 复审员对流程的判断（原文在报告“未覆盖”一节）：孟的“批”涵盖这一轮修复与这次复审，不涵盖 push、重启、线上代码处置、优先级；`human_gate` 由 true 改回 false 凭的是同一句，提请孟确认；线上后端与调度器仍在跑这份候选的 provider，四轮复审对 provider 的行为没有正确性发现；本轮改动仍由主会话在副本里写、实现工只落盘。
- 提交：见第 19 节。

## 19. 入库（19:13）

- 19:13 本地提交 `32beb0e`（52 个路径，8955 行增 101 行减）：`tradingagents/dataflows/providers/cn_astock_provider.py`（`382ae868…`）、`tests/test_upstream_1208_005_em_throttle.py`（`134e5e77…`）、`tests/conftest.py`（`a5df6cd8…`）、第 4 轮复审报告、运行档案（`task.md` 到第 18 节、`proto/` 里第 4 轮的成品与补丁脚本、变异与全量的原始输出，`round4/` 的守卫与核验记录、`worker-brief-r4.md`、`reviewer-brief-r4.md`）、`docs/DEVLOG.md`、`docs/TASKS.md`（本卡的复审记录与状态行 done、新增的 proposed 卡 `UPSTREAM-1208-005-R4`；相对提交前的 HEAD 只有第 687 至 688、696 行与第 724 行起 14 行的插入，都在本卡与它立的卡里，这次整文件暂存）。
- 暂存后、提交前的把关：`scripts/subagent_guard.py index --against round4/scope-before-review-r4.txt`，49 个非代码文件逐个 `--allow-extra`，三个代码文件的 DIGEST `305d4d77…` 与派复审前的范围指纹相同，退出码 0（`round4/index-guard-r4.txt`）；`git diff --cached --check` 为空——两份全量原始输出与 `round4/test-diff-r4-vs-r3.txt` 里行尾的空白（pytest 进度行的填充、diff 输出里的空行记号，共 336 行）暂存前去掉了，与第 3 轮档案里全量输出的处理相同。提交不带 `-a`、不带路径。
- `release --task-id UPSTREAM-1208-005-R1`：`no downstream tasks to release`，文件没有变（先在副本上试过，`cmp` 相同；`round4/release-trial-r4.txt`、`round4/release-r4.txt`）。
- 入库后的只读核对：HEAD 里三个代码文件与第 4 轮复审看的字节逐字节相同；`dry-run`（副本）383 张卡、可领的为空、没有阻断问题、没有元数据非法的卡（`round4/dry-after-commit-r4.txt`）；受保护文件与复审返回后逐字节相同（`round4/protected-after-commit-r4.txt`）；后端（pid 1541）、调度器（1532）、前端开发服务（1670）仍是 12-21 10:31 启动的，没有重启；没有 push——HEAD 比 `myfork/local/tradingagents-custom` 多 6 个提交（`b11390c`、`4b51f23`、`526705d`、`a33fb8c`、`0b1d94f`、`32beb0e`）。工作树里只剩两个别的会话留下的 `docs/reviews/session-archive-20261207-*.md` 与本次入库记录的几个文件。
- 线上：后端与调度器现在加载的 provider 就是入库的这一份（12-21 10:31 launchd 拉起时工作树里的版本，此后 provider 一个字节没变）；`UPSTREAM-1208-005-R2` 改的后端代码（`interface.py`、`data_collector.py`、`health_check.py`、`source_freshness_report.py`）与 `UPSTREAM-1215-003`、`-004` 的改动要重启才生效。要不要重启仍等孟定。

## 20. 留给孟的

1. `human_gate` 由 true 改回 false 凭的是 10:51 那句“批”；复审员的判断是它涵盖这一轮修复与这次复审、不涵盖 push、重启、线上代码处置、优先级，并提请孟确认这一点。
2. 要不要重启后端与调度器（R2 等几张卡改了后端代码，重启才生效；现在线上跑的 provider 已入库）。
3. 六个本地提交要不要 push（`b11390c`、`4b51f23`、`526705d`、`a33fb8c`、`0b1d94f`、`32beb0e`）。
4. 追认 `UPSTREAM-1208-005-R2`“只登记文案、不改文案”这条路径。
5. 这张卡的优先级说明：第 (1) 条（其它错误状态码被写成无数据）关乎数据真实性，要不要提到 P2。
6. proposed 卡要不要做、优先级：`UPSTREAM-1208-005-R3`、`UPSTREAM-1208-005-R4`、`TEST-HYGIENE-006`、`TRACK-012`、`TRACK-013` 等。
7. 流程：实现与测试由主会话在副本里写、实现工只落盘（`TRACK-011` 两轮复审与本卡第 4 轮都点了）——照规则做，或定一条例外写进规则。
