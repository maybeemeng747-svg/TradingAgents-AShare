# UPSTREAM-1208-005 东财请求统一节流 — 运行档案

档案目录：`docs/task_runs/UPSTREAM-1208-005-20261220-102421/`。任务卡在 `docs/TASKS.md`（P3，`human_gate：false`，`auto_release：true`）。
本档案按时间追加；每一节写当时的事实，事后更正在后面另起一行，不改写前面的记录。

## 1. 任务与范围

- 卡的目标：`tradingagents/dataflows/providers/cn_astock_provider.py` 里所有东财 HTTP 调用走一个统一入口；最小间隔 1 秒加 0.1–0.5 秒随机抖动；429 或封禁响应有退避；用替身时钟断言间隔与抖动范围；既有 provider 测试不变；定向回归经 `scripts/isolated_pytest.sh` 通过；独立复审 PASS。
- 允许修改（卡上原文）：`cn_astock_provider.py` 的请求入口、对应测试、本任务运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。禁止修改：返回内容契约、Tushare 主源、默认 provider 顺序、生产数据库。
- 代码标注：`# [UPSTREAM-1208-005] em_throttle`。
- 领卡时的范围说明（2026-12-20，主会话，已写进卡上的“登记”，报孟知悉）：
  1. “对应测试”按包含 `tests/conftest.py` 理解。理由见第 3 节：节流的睡眠做成可替换的名字，测试总装里加一个 autouse 夹具把它换成不睡；不加的话既有 provider 测试文件一字不改却要真等（第 4 节实测：`test_data015_zt_pool.py` 一个文件多等约 70 秒，门禁与冒烟共 15 个文件约 134 秒）。既有测试文件本身一个字不改。
  2. 不做参考做法里的“复用 Keep-Alive 会话”。既有 provider 测试打桩的位置是 `requests.get`（4 个文件）与 `requests.Session`（2 个文件）；生产代码换成模块级共享会话，这些桩就接不到请求，用例会去打真实网络。“既有 provider 测试不变”是卡的验收条件，两者只能取一。连接复用另议。
  3. “封禁响应”只认 HTTP 状态码 429 与 403，不读响应体。东财封禁时实际回什么没有实测，也不打算为了测它去触发封禁。

## 2. 领卡与基线

- 2026-12-20 10:16 孟说“继续开发”。预检：`git status --short --branch` 只有分支行（领先 `myfork` 20 个提交）与两个别人留下的未跟踪文件 `docs/reviews/session-archive-20261207-*.md`；后端 pid 83925、调度器 pid 83951 仍是 2026-12-15 21:53 启动的进程，`backend_established=0`、库里 running 的报告 0 份；`dry-run`（临时副本）375 张卡，可领的只有本卡，Blocking problems (none)，Metadata-invalid (none)。
- 领卡 10:26：`write-status` 记为 `in_progress — 2026-12-20 10:26 领卡（孟说“继续开发”）；候选通过独立复审后入库，不 push、不重启后端`（先在临时副本上试跑，只改一行）。领卡时的 HEAD 是 `1b52baa`。
- 基线：`head-before.txt`、`status-before.txt`、`protected-before.txt`（`scripts/subagent_guard.py protected`，25 行）。
- 10:27 在卡上的“登记”追加了第 1 节的三条范围说明（只改这一行）。

## 3. 设计

### 3.1 现状（HEAD `1b52baa`）

`cn_astock_provider.py` 里的传输调用，按函数列出（AST 读出，2026-12-20）：

| 去向 | 函数 | 传输 |
| --- | --- | --- |
| 东财 | `_eastmoney_datacenter`（龙虎榜、融资融券、回购等都走它）、`_fetch_kline_em`、`_eastmoney_stock_info`、`get_news`、`get_global_news`（第二个源）、`get_individual_fund_flow`、`get_board_fund_flow`、`get_zt_pool`、`get_hot_stocks` | `requests.get(...)`，9 处 |
| 东财 | `get_research_report`、`get_ratings` | 每次调用新建 `requests.Session()`，`session.get(...)`，2 处 |
| 非东财 | `_fetch_kline_baidu`（百度股市通）、`_sina_financial_report`（新浪）、`get_global_news` 第一个源（财联社）、`get_north_flow`（同花顺） | `requests.get(...)`，4 处 |
| 非东财 | `get_announcements`（巨潮） | `requests.post` |
| 非东财 | `_tencent_quote`（腾讯） | `urllib` 的 `opener.open` |

卡上写的“13 处 `requests.get(`”就是上表的 9 + 4。原有的 `_rate_limit(endpoint_key)` 只在**同一个**端点 0.2 秒内被再次调用时才睡，换端点不睡。

取数线程池默认 16 个工作线程（`FETCH_POOL_MAX_WORKERS`），所以同一个进程里会有多个线程同时调这个 provider。整轮取数的预算是每个数据源 300 秒（`FETCH_ALL_TIMEOUT`），`interface.py` 里没有更短的每次调用预算。

### 3.2 做法

- 新增 `_em_wait()`：每次东财请求开始前调用。在锁里取“现在”与“下一次允许开始的时间”里较晚的那个作为本次的开始时间，并把下一次允许开始的时间推到“本次开始 + 1.0 秒 + U(0.1, 0.5) 秒”；锁外睡到本次开始。相邻两次东财请求的开始时间因此至少相隔 1.1 秒、至多 1.5 秒；来得很晚的请求不等。开始时间在锁里分配、在锁外等待，线程排队时不占着锁。
- 新增 `_em_get(url, *, session=None, **kwargs)`：`_em_wait()` 之后，没有 `session` 就 `requests.get(url, **kwargs)`，有就 `session.get(url, **kwargs)`；响应的状态码是 429 或 403 时，等 2 秒、再等 4 秒各重试一次（每次重试前也过 `_em_wait()`），仍被拒就把最后一个响应原样返回。传输抛出的异常原样抛出、不重试。关键字参数原样传给传输层。
- 11 处东财调用各改一行，改成 `_em_get(...)`；两处会话调用改成 `_em_get(..., session=session, ...)`，`requests.Session()` 与请求头的写法不动。4 处非东财 `requests.get`、巨潮的 POST、腾讯的 urllib 不动。
- 时钟、睡眠、抖动三个名字是模块级变量（`_em_clock = time.monotonic`、`_em_sleep = time.sleep`、`_em_uniform = random.uniform`），测试按名字替换。
- `tests/conftest.py` 末尾加一个 autouse 夹具：每个用例开始时把 `_em_sleep` 换成不睡的函数、把 `_em_next_at` 置 0。节流自己的用例在这个夹具之上再装自己的假时钟。
- 没做的（都不在卡的验收里，记下备查）：复用 Keep-Alive 会话（见第 1 节）；被持续拒绝后的额外冷却（现在只靠 1.1–1.5 秒的间隔）；读 `Retry-After`；跨进程协调（后端与调度器是两个进程，各算各的）。

### 3.3 对线上的影响（孟看这里）

- 每次东财请求平均多等约 1.3 秒，而且是整个进程排一队。Tushare 可用、只零星走东财兜底时几乎感觉不到；Tushare 不可用、一轮取数集中走东财时，一轮里十几次东财调用合计多等十几到二十几秒。离 300 秒的预算很远。
- 冒烟清单（`live_smoke`）报的每个端点的 `latency_ms` 从此包含排队等待的时间；它只报数、没有阈值，所以不会因此变红。
- `get_research_report`、`get_ratings` 原来每页之间睡 0.3 秒，现在每页之间至少 1.1 秒。
- 后端与调度器没有重启，线上的进程仍是改动前的代码。

## 4. 仓库外副本原型与证据（2026-12-20 10:28–10:50）

做法：`git archive HEAD` 干净导出到 `mktemp -d` 目录，放上前述三个候选文件（补丁脚本 `proto/patch_proto_r1.py.txt`、夹具 `proto/conftest_fixture_r1.py.txt`、新测试 `proto/test_upstream_1208_005_em_throttle_r1.py.txt`），所有 pytest 都带离线护栏 `-p nonet_plugin`（`PYTHONPATH` 指向 DATA-015-R1 档案的 `guard/`），输出里认 `TA_NONET_GUARD: effective` 与 `blocked attempts`。副本里 `tradingagents.__path__` 第一项落在副本内（命名空间包会并入真仓库的路径，副本的排在前面，模块都从副本解析；已断言 `cn_astock_provider.__file__` 在副本里）。不碰工作树。

- 原型第一跑抓到一个真 bug：`_em_wait` 里给 `_em_next_at` 赋值，Python 把它当成局部变量，`UnboundLocalError`。补了 `global _em_next_at`。
- AST 检查第一跑抓到我自己的漏项：我手工盘点的“非东财直接调用”漏了 `get_north_flow`（同花顺），检查报了出来，清单从 3 个改成 4 个。
- 新测试文件 28 条（替身时钟；间隔与抖动范围；开始时间在锁里分配；429/403 退避、退避递增、重试也保持间隔、其它状态码不重试、没有状态码的响应原样返回、传输异常不重试；会话路径与参数原样透传；provider 自己的方法确实经过入口；没有假时钟时不真睡；AST 读源码确认直连传输层的只有那 4 处非东财调用、11 个东财函数都走入口）。
- 卡的门禁（新文件 + 13 个引用 `cn_astock_provider` 的既有测试文件 + 冒烟清单文件）：副本候选 `828 passed, 2 skipped in 43.41s`，`blocked attempts = 28`（`proto/gate-candidate-proto.txt`）。28 = 28 条新用例 + 726 + 76 + 2 条跳过，对得上。
- 既有 13 个 provider 测试文件的耗时：干净 HEAD 副本 `724 passed, 2 skipped in 24.55s`，候选副本 `724 passed, 2 skipped in 21.83s`（`proto/provider-base-proto.txt`、`proto/provider-candidate-proto.txt`）——夹具换掉睡眠后没有变慢。
- 不加夹具会多等多少（另建一个只放候选 provider、`conftest.py` 用 HEAD 原件的副本；假时钟只累计不真睡，抖动取均值 0.3；`proto/without-fixture-cost-proto.txt`）：`test_data015_zt_pool.py` 54 次等待共 70.2 秒；冒烟清单文件 17 次共 22.1 秒；`test_data_p0_fund_route.py` 5.2 秒；`test_data016_hot_stocks.py` 3.9 秒；15 个文件合计 103 次共 133.9 秒。
- 相关回归 58 个文件（清单 `related-files.txt`）：干净 HEAD 副本与候选副本都是 `2 failed, 3064 passed, 2 skipped`，`blocked attempts = 63`，失败集合相同（`tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，`proto/related-base-proto.txt`、`proto/related-candidate-proto.txt`）。真实工作树在 HEAD `1b52baa` 上跑同一批文件也是 `2 failed, 3064 passed, 2 skipped in 98.97s`、`blocked attempts = 63`，失败的是同两条（`proto/related-worktree-base-proto.txt`）；跑前跑后 `protected` 快照相同。
- 全量（候选副本，两层断网：插件加系统 `sandbox-exec` 禁网，沙箱自检对 127.0.0.1:8000 建连得 `PermissionError`；`proto/full_proto.sh.txt`）：`23 failed, 15799 passed, 21 skipped in 423.54s`，`blocked attempts = 643`（`proto/full-candidate-proto.txt`）。失败集合与 2026-12-18 的参照（HEAD `0e34f7d` 加 DATA-015-R1 第 4 轮候选，23 条）逐条相同；passed 恰好多 28 条。拦下的外连尝试比参照少 4 次（643 对 647），于是又跑了干净 HEAD 副本的对照（`proto/full-base-proto.txt`）：`23 failed, 15771 passed, 21 skipped in 419.80s`，`blocked attempts = 643`，失败集合与候选逐条相同。结论：647 是两天之间的波动，候选没有改变失败集合，也没有改变被拦下的次数。
- 变异抽查（`proto/mutate_r1.py.txt`、结果 `proto/mutation-r1.txt`；在候选副本上逐个改 provider 或 `conftest.py`，只跑新测试文件，跑完还原）：17 个变异全部变红——去掉锁；抖动范围改成 0 到 0.1；最小间隔改成 0.5；不重试；只认 429；数据中心那一处改回直连（三条 AST 用例红）；丢掉 `proxies` 参数；重试不再过间隔；下一次开始时间按当前时钟算；传输异常也重试；严格读状态码；无视会话；抖动写死；去掉 `global` 声明（25 条红，就是原型第一跑抓到的那个错）；退避顺序颠倒；第一次也调一次睡 0 秒；去掉测试总装里的夹具（`test_without_a_clock_the_entry_does_not_sleep_for_real` 变红，用时从 1.2 秒变成 6.4 秒）。还原后 28 passed。
- 重跑卡的门禁（新测试文件最终版）：副本候选 `828 passed, 2 skipped in 40.52s`，`blocked attempts = 28`（`proto/gate-candidate-proto.txt`）。
- 没有覆盖到的：锁在真实多线程下的表现没有确定性的用例（只有“时钟不走时三次同时请求拿到三个不同的开始时间”与“分配开始时间时锁是持有状态”两条），靠读代码与复审员判断。

## 5. 实现工派发（第 1 轮）

- 派发前（10:55）：后端 pid 83925 的已建立连接 0 条，`reports` 表里没有 running（completed 258、failed 17）；HEAD 仍是 `1b52baa`，暂存区 0 个文件；`round1/protected-before-worker-r1.txt`、`round1/status-before-worker-r1.txt`。周日 10:55，不在 14:00–18:00。
- 10:56 经 `SendMessage` 派给 flash-worker（沿用原代理），说明是 `worker-brief-r1.md`：只动三个文件，三份源文件与三个落盘文件的 sha256 见 `round1/target-sha256.txt`，三批测试的命令与预期数字写在说明里。候选的三个文件在 `proto/`：`patch_proto_r1.py.txt`（provider 的补丁脚本）、`conftest_fixture_r1.py.txt`（追加到 `tests/conftest.py` 末尾的夹具）、`test_upstream_1208_005_em_throttle_r1.py.txt`（新测试文件）。
- 实现工第 1 轮返回（11:00；原文 `round1/worker-return-r1.txt`，待核验声明）：三个文件落盘，sha256 与 `round1/target-sha256.txt` 逐行一致；新文件 `28 passed`、拦下 0 次；卡的门禁 `828 passed, 2 skipped in 40.08s`、拦下 28 次；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.92s`、拦下 63 次，失败的是那两条既有用例；`protected` 前后相同。实现工读 diff 的两条疑点都是措辞：`_em_get` 的 docstring 没说重试那一发也要过 `_em_wait()`；`_em_clock` 行尾的注释“tests replace the three names below”说的其实是节流测试（总装夹具只换 `_em_sleep`）。
- 守卫（11:01，主会话）：HEAD 仍是 `1b52baa`；暂存区 0 个文件；`git status` 相对派发前只多了 ` M tests/conftest.py`、` M tradingagents/dataflows/providers/cn_astock_provider.py`、`?? tests/test_upstream_1208_005_em_throttle.py`（`round1/status-after-worker-r1.txt`）；`protected` 与派发前逐字节相同；三个文件的 sha256 我自己算了一遍，与目标一致；`git diff --check` 为空。
- 第 1b 轮（主会话的决定，11:02）：(a) 实现工指出的两处措辞改准，只动注释与 docstring；(b) 补一条用例 `TestTheRealClock::test_the_module_waits_on_the_clock_and_sleep_it_ships_with`——其它用例都把时钟和睡眠换成假的，模块出厂时把 `_em_sleep` 接错函数的话所有用例照样全绿、线上完全不节流；这一条在收集测试文件时（总装夹具动手之前）记下模块自带的三个名字，用它们跑，间隔缩到 0.2 秒、下限定在一半（0.1 秒），因为量的是“节流判定到真正发请求”之间的时间，机器忙时会被拉长几毫秒以上（第一版间隔 0.05 秒、下限 0.05 秒，在实现工同时跑测试时红过一次：0.047 秒）。副本里验证：29 passed（连跑三次）；把 `_em_sleep` 改接成 `time.monotonic`，恰好只有这一条变红；卡的门禁 `829 passed, 2 skipped in 40.85s`、拦下 28 次（`proto/gate-candidate-r1b-proto.txt`）。第 1b 轮的目标指纹在 `round1/target-sha256-r1b.txt`（provider `c3c8ee9b…`、conftest 不变、新测试 `ccdd8f3d…`）。11:02 经 `SendMessage` 派给同一个实现工，只跑新文件与卡的门禁两批。
- 第 1b 轮返回（11:05；原文 `round1/worker-return-r1b.txt`）：provider 与新测试落盘，sha256 与 `round1/target-sha256-r1b.txt` 逐行一致；新文件 `29 passed in 1.89s`、拦下 0 次；卡的门禁 `829 passed, 2 skipped in 40.72s`、拦下 28 次；`protected` 前后相同。
- 第 1c 轮（主会话读 diff 时发现，11:06）：`tests/conftest.py` 夹具的 docstring 写“`test_data015_zt_pool.py` alone would take minutes longer”，实测是 70 秒，改成“over a minute longer”。只动这一个短语的 docstring（`proto/patch_r1c.py.txt`）。返回（11:08；原文 `round1/worker-return-r1c.txt`）：conftest 的 sha256 与 `round1/target-sha256-r1c.txt` 一致（`79ad9296…`），另两个文件与第 1b 轮相同；新文件 `29 passed in 1.87s`；卡的门禁 `829 passed, 2 skipped in 40.55s`、拦下 28 次；`protected` 前后相同。
- 每次实现工返回后主会话都过了一遍守卫（11:01、11:05、11:09）：HEAD 仍是 `1b52baa`；暂存区 0 个文件；`git status` 相对派发前只多了那三处；`protected` 与派发前逐字节相同；三个文件的 sha256 自己算过，与目标一致；`git diff --check` 为空。
- 最终候选（第 1c 轮）的指纹（`round1/target-sha256-r1c.txt`）：provider `c3c8ee9bb830c3a1037b23201b9bd2b9b8385f4976267ac15bca085cc382764b`、`tests/conftest.py` `79ad92965526db1a5e6da25e260edf1c6080452d32e0ea8dbe800735b468a11c`、`tests/test_upstream_1208_005_em_throttle.py` `ccdd8f3da1f3d33d5338163b9ea38a966ea3973434fa4d9da5c9bd5c8040e37f`。相对第 4 节的原型：provider 只多了第 1b 轮的两处措辞；新测试多了 `TestTheRealClock` 一条与收集期读出的三个模块级名字；conftest 的夹具 docstring 改了一个短语。

## 6. 主会话的核验（2026-12-20 11:09–11:14）

- 工作树里重跑（一律经 `scripts/isolated_pytest.sh`、带 `-p nonet_plugin`；`round1/gate-worktree-r1.txt`、`round1/related-worktree-r1.txt`）：新测试文件 `29 passed in 1.77s`、拦下 0 次；卡的门禁 15 个文件 `829 passed, 2 skipped in 40.57s`、拦下 28 次；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.72s`、拦下 63 次，失败的是那两条既有用例，与 HEAD 上的基线（`proto/related-worktree-base-proto.txt`）逐条相同。跑前跑后 `protected` 相同（`round1/protected-after-main-verify-r1.txt`）。`git diff --check` 为空。
- 全量 diff 读过（provider、conftest、新测试）：11 处东财调用各改一行；两处会话调用多了 `session=session`；4 处非东财 `requests.get`、巨潮的 POST、腾讯的 urllib 一行没动；既有测试文件一个没动（`git diff --numstat`：`docs/TASKS.md` 加 2 减 2、`tests/conftest.py` 加 18、provider 加 71 减 13；新测试文件 453 行，未跟踪）。
- 副本里对最终候选重跑：卡的门禁 `829 passed, 2 skipped in 40.82s`、拦下 28 次（`proto/gate-candidate-r1c-proto.txt`）；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.91s`、拦下 63 次（`proto/related-candidate-r1c-proto.txt`）；变异抽查 19 个全部变红（`proto/mutation-r1c.txt`，`proto/mutate_r1c.py.txt`）——第 4 节的 17 个，加“睡眠出厂就接成 `time.monotonic`”（恰好只有 `TestTheRealClock` 那一条红）与“抖动出厂就接成 `random.random`”（18 条红）。全量对照只在第 4 节的原型上跑过（候选与干净 HEAD 都是 23 条既有失败、拦下 643 次）；第 1b、1c 轮相对原型只多了注释措辞、一条用例与夹具 docstring 的一个短语，没有重跑全量。

## 7. 独立复审（第 1 轮）

- 文档（11:14–11:18）：`docs/DEVLOG.md` 顶部加了本卡条目（标题写“独立复审第 1 轮进行中；未提交”）；`docs/TASKS.md` 本卡只有状态行与“登记”里的范围说明两处改动（临时副本上 `dry-run`：Blocking problems (none)、Metadata-invalid (none)）。顺手更正一处自己写错的数字：打桩 `requests.get` 的既有测试文件是 4 个（另 2 个打桩 `requests.Session`，合计 6 个），卡上“登记”、本档案第 1 节与复审派发说明里原写成“6 个文件”。
- 派复审前（11:14）：后端已建立的连接 0 条；范围指纹 `scope-before-review-r1.txt`（三个路径，DIGEST `eb9b27d69784a06b115a34ac770315345b443cbc87647ac78cc43a83966f2592`）；`protected-before-review-r1.txt` 与派实现工之前逐字节相同；`status-before-review-r1.txt`（` M docs/DEVLOG.md`、` M docs/TASKS.md`、` M tests/conftest.py`、` M tradingagents/dataflows/providers/cn_astock_provider.py`、两个别人的未跟踪文件、本档案目录、`?? tests/test_upstream_1208_005_em_throttle.py`）。
- 11:16 派全新上下文的 `independent-reviewer`，说明是 `reviewer-brief-r1.md`。
- 第 1 轮独立复审 FAIL（11:16 至 11:53；P2=3、P3=3）。报告 `cp` 子代理输出原文到 `docs/reviews/UPSTREAM-1208-005-20261220-r1-independent-review.md`（13758 字节，逐字节相同），解析器原文 `FAIL P0=0 P1=0 P2=3 P3=3`、退出码 1。复审返回后主会话核对（11:58）：HEAD 仍是 `1b52baa`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r1.txt`，DIGEST `eb9b27d6…`）、受保护文件相同（`protected-after-review-r1.txt`）、`git status` 前后相同。
- 复审员自己重跑并复现了全部数字，另外跑了最终候选（第 1c 轮）的全量（两层断网）：候选 `23 failed, 15800 passed, 21 skipped`、干净 HEAD `23 failed, 15771 passed, 21 skipped`，失败集合逐条相同，都拦下 643 次。
- 三条 P2：(1) 退避用尽后把 429/403 的响应原样交给不看状态码的调用方，拒绝体是 JSON 时被写成正常无数据（既有路径，本卡没有引入；但入口已经认出这是拒绝）；(2) `_em_wait` 睡醒后不复查时钟，线程在放行之后被拖晚时实际发出的间隔可以小于 1.1 秒，时钟跳变时一同醒来的线程会挤在一起，而注释、卡、DEVLOG、本档案都写成“无论多少线程都成立”；(3) AST 用例只认 `requests.get` 与 `session.get` 两种直连写法，六种绕过写法（`getattr(requests, "get")`、`urllib.request.urlopen`、`from requests import get`、`requests.request`、`requests.Session().get`、在已列出的函数里插一行）都能让防回归用例照样绿。三条 P3：睡眠在锁外没有用例钉住；DEVLOG 把整轮取数的 300 秒上限写成每个数据源 300 秒；卡上登记里打桩文件的数目写错（我自己上午“更正”的那一下反而改错了：打桩 `requests.get` 的既有测试文件是 6 个，其中 `test_data_p0_603629.py` 全局打桩、`test_upstream1208_002_providers.py` 用 monkeypatch，我最初的 grep 只认按模块路径打桩的写法）。复审员还量了：不加夹具时 15 个文件是 108 次共 140.4 秒（本档案写的是 28 条原型时的 103 次共 133.9 秒）。

## 8. 返工（第 2 轮候选；规则里两轮修复名额的第 1 轮；2026-12-20 12:00–12:20，主会话在仓库外副本上）

三条 P2 都改码，三条 P3 里两条改文档、一条加用例：

1. **拒绝持续就抛错**（P2 (1)）：`_em_get` 在 429/403 退避用尽后抛 `requests.HTTPError`（响应挂在异常上），不再把被拒的响应交回去。读代码核过：三个内部东财函数的调用方（`_fetch_hist_df` 的每个来源、`get_fundamentals` 的每个来源、五个走 `_eastmoney_datacenter` 的方法）与每个公开东财方法都有自己的 `try/except`，异常一律落回各自原有的失败文案；`tradingagents/graph/data_collector.py` 外面还有 `_safe_with_vendor`。对“返回内容契约”：既有文案一个没改，只是拒绝体是 JSON 的 429/403 从“正常无数据”变成失败文案。新用例：拒绝体是 JSON 时 13 个 provider 方法各自落回失败文案、绝不落回“无数据”文案（429 与 403 各一遍）；`get_global_news` 落回 `Global news unavailable: eastmoney: HTTPError`；拒绝体不是 JSON 也是失败；K 线路径的错误列表里有它。
2. **睡醒后复查**（P2 (2)）：`_em_wait` 改成循环——锁里读时钟与“下一次允许放行的时间”，没到就锁外睡、睡醒再读，到了才把下一次允许放行的时间推到“现在 + 间隔 + 抖动”并放行。同一瞬间请求、又一同醒来的线程仍按间隔一个个放行，时钟跳变后也一样；睡早了补等。docstring 写清楚保证的是什么：放行时刻至少相隔 1.1 秒；线程在放行之后被拖晚时实际发出的两个请求可以挨得更近；锁不跨睡眠、不跨请求持有。这条残余没有改码去堵（要堵只能持锁发请求，等于把东财请求完全串行化），如实写进卡、DEVLOG 与复审派发说明。
3. **AST 读法**（P2 (3)）：按“被调用的对象是不是传输层”来判——名字像传输层（`requests`、`session`、`opener`、`http`、`client`……，含 `import … as` 的改名）、由名字像传输层的构造器造出来（`Session()`、`build_opener()`、`Client()`……）、或被要求 `urlopen`；`from requests import get as _get` 这类改名导入按原名算；`ak.*_em`（AKShare 自己发的东财请求）也算；字典的 `.get` 不算。断言改成“入口之外能发请求的调用恰好是清单上的 8 处（4 处非东财 `requests.get`、巨潮的 POST、腾讯的 `opener.open`、两处为入口开的 `requests.Session()`）”，加 16 条“能发请求的写法都认得”与 9 条“不能发请求的不冤枉”的自测。文件头写明它是防后来的普通笔误，不是防故意绕过。原型第一版按方法名判，把 `d.get("data")` 这类字典取值全算成请求（144 个误报），改成现在这样。
4. **睡眠在锁外**（P3）：加用例，睡眠被调用时记录 `_em_lock.locked()`，应为 False。
5. **文档**（P3）：DEVLOG 改成“整轮取数的硬上限是 300 秒，所有数据源共用一个截止时间”；卡上登记、本档案把打桩文件的数目改回 6 个。

原型阶段自己抓到的两个错：循环复查配上第 1 轮“不睡”的夹具会**空转**到真实时钟走过 1.3 秒为止（新文件跑了 79 秒，`test_without_a_clock_the_entry_does_not_sleep_for_real` 那条花了 4.9 秒），所以 `tests/conftest.py` 的夹具改成虚拟时钟——睡眠只推进假时钟，既不真等也不空转；AST 读法第一版的 144 个误报（见上）。

副本里的数字（`proto/gate-candidate-r2-proto.txt`、`proto/related-candidate-r2-proto.txt`、`proto/mutation-r2.txt`）：新测试文件 84 passed、拦下 0 次；卡的门禁 `884 passed, 2 skipped in 43.22s`、拦下 28 次；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.63s`、拦下 63 次（同两条既有失败）；32 个变异全部变红（第 1 轮复审员的六种绕过写法各一个；把拒绝到底的响应原样交回去，29 条红；睡前一次性分配槽位且睡醒不复查，3 条红；持锁睡；下一次时间不按当前时钟累加；夹具去掉，那条用例变红且整个文件跑了 3 分 26 秒；夹具换回“不睡”，那条用例变红且文件跑了 76.69 秒）。第 2 轮候选的指纹在 `round2/target-sha256.txt`：provider `90be5e2f…`、`tests/conftest.py` `d7835dfc…`、新测试 `94d0af70…`。

- 12:20 派发前：后端已建立的连接 0 条；`round2/protected-before-worker-r2.txt` 与复审前相同；`round2/status-before-worker-r2.txt`（9 行，比第 1 轮多了 ` M docs/DEVLOG.md` 与第 1 轮复审报告）。12:21 经 `SendMessage` 派给同一个实现工，说明是 `worker-brief-r2.md`（补丁脚本 `proto/patch_r2.py.txt`、`proto/patch_r2_conftest.py.txt` 加夹具 `proto/conftest_fixture_r2.py.txt`、整文件 `proto/test_upstream_1208_005_em_throttle_r2.py.txt`）。

## 9. 第 2 轮候选的落地与主会话核验（2026-12-20 12:25–12:29）

- 实现工第 2 轮返回（12:25；原文 `round2/worker-return-r2.txt`）：三个文件落盘，sha256 与 `round2/target-sha256.txt` 逐行一致；新文件 `84 passed in 4.41s`、拦下 0 次；卡的门禁 `884 passed, 2 skipped in 43.25s`、拦下 28 次；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.76s`、拦下 63 次，失败的是那两条既有用例；`protected` 前后相同；`git status` 没有新增路径。实现工读 diff 的疑点：`_eastmoney_datacenter` 自身没有 try/except，靠调用方各包一层——将来的新调用方若忘了包，异常会向上抛而不是变成失败文案（主会话：与改动前 `r.json()` 抛错时的行为相同，记下）。
- 守卫（12:25）：HEAD 仍是 `1b52baa`；暂存区 0 个文件；`git status` 相对派发前相同；`protected` 相同；三个文件的 sha256 自己算过；`git diff --check` 为空。
- 工作树里重跑（`round2/gate-worktree-r2.txt`、`round2/related-worktree-r2.txt`）：新测试文件 `84 passed in 4.41s`、拦下 0 次；卡的门禁 15 个文件 `884 passed, 2 skipped in 43.27s`、拦下 28 次；相关 58 个文件 `2 failed, 3064 passed, 2 skipped in 98.40s`、拦下 63 次（同两条既有失败）。跑前跑后 `protected` 相同（`round2/protected-after-main-verify-r2.txt`）。`git diff --check` 为空。
- 全量 diff 读过：`git diff --numstat`——`docs/DEVLOG.md` 加 15、`docs/TASKS.md` 加 3 减 2、`tests/conftest.py` 加 22、provider 加 80 减 13；新测试文件 759 行（未跟踪）。既有测试文件仍然一个没动。
- 派复审前（12:28）：后端已建立的连接 0 条；范围指纹 `scope-before-review-r2.txt`（DIGEST `e9299a5ef3a05495ca589159cb2980365c9557167d30220e3d3b7f84a010d7b0`）；`status-before-review-r2.txt`（9 行）。
- 第 2 轮候选的全量对照（12:28 至 12:35，仓库外副本，两层断网，沙箱自检得 `PermissionError`；`proto/full-candidate-r2-proto.txt`）：`23 failed, 15855 passed, 21 skipped in 416.05s`，拦下 643 次；失败集合与干净 HEAD 对照逐条相同（都是那 23 条），15855 = 15771 + 84。
- 12:38 派全新上下文的 `independent-reviewer` 做第 2 轮复审，说明是 `reviewer-brief-r2.md`。
- 更正（第 2 轮复审 P3 指出）：第 3.1 节里“整轮取数的预算是每个数据源 300 秒（`FETCH_ALL_TIMEOUT`）”写错了——`FETCH_ALL_TIMEOUT` 是一整轮取数的硬上限，所有数据源共用一个截止时间（`tradingagents/graph/data_collector.py` 70 至 74 行、726 至 728 行）。第 8 节第 5 条只写了 DEVLOG 改准，这里按档案的规则另起一行更正；结论（离预算很远）不变。
- 更正：第 8 节与卡上复审记录里“AST 读法认所有能发请求的写法”写过头了。第 2 轮复审量出：对象名含 request、session、opener、http、client、urllib、aiohttp 子串的字典取值会被当成请求（误报）；`functools.partial`、`importlib`、`__import__`、`__call__`、赋值再调、`http.client.HTTPConnection(...).request(...)`、AKShare 不带 `_em` 的东财接口与 `import akshare as aks` 都不认（漏报）。文件头声明的边界是“防普通笔误，不防故意绕过”，大体属实，但不带 `_em` 的东财接口与 `http.client` 属于自然写法，与声明不符。都记在 proposed 卡 `UPSTREAM-1208-005-R1` 里。

## 10. 第 2 轮独立复审与入库（2026-12-20 12:37–13:3x）

- 第 2 轮独立复审 PASS（12:37 至 13:35 之前；P0=0、P1=0、P2=0、P3=9）。报告 `cp` 子代理输出原文到 `docs/reviews/UPSTREAM-1208-005-20261220-r2-independent-review.md`（17533 字节，逐字节相同），解析器原文 `PASS`、退出码 0。复审返回后主会话核对（13:18）：HEAD 仍是 `1b52baa`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r2.txt`，DIGEST `e9299a5e…`）、受保护文件与复审前相同（`protected-after-review-r2.txt`）、`git status` 前后相同。
- 复审员独立重跑并复现：新文件 84、拦下 0；门禁 884 与 2、拦下 28；相关 2 与 3064 与 2、拦下 63；全量候选两次——第一次 `24 failed, 15854 passed`（多的一条是 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`，pytest 的 unraisable-exception 收集里的 `RecursionError`，GC 时机决定归属的偶发噪声；同副本重跑、干净 HEAD 全量、单独跑 6 次都不再出现），第二次 `23 failed, 15855 passed`——干净 HEAD `23 failed, 15771 passed`，失败集合逐条相同，都拦下 643 次。时序用例安静 2 次、10 个占负载进程下 3 次，都是 84 passed。
- 第 1 轮的六条逐条确认收口（复审员用第 1 轮的探针与变异重做）：拒绝体是 JSON 时 17 个入口无一再落“无数据”；8 线程各 2 次的最小放行间隔 1.1004 秒；时钟跳 10 秒后 6 个一同醒来的线程在 10.0、10.2、10.4、10.6、10.8 依次放行；六种绕过写法各一个变异全部变红；持锁睡恰好红 1 条；打桩文件数目与 300 秒的说法已改准。对“返回内容契约”的判断：不算改契约、应由本卡做。抛错后没有漏出的路径（逐个走过 11 个东财函数的调用方；把其中 5 个调用方的 except 改窄，对应用例都变红）。线程放行后被拖晚的残余实测仍在，复审员认可不改码的处置。
- 九条建议级，按规则没有改码：AST 读法的误报（对象名含那些子串的字典取值）；漏报（`functools.partial`、`importlib`、`__import__`、`__call__`、赋值再调、`http.client`、AKShare 不带 `_em` 的接口与 `import akshare as aks`）；卡上复审记录与 DEVLOG 把 AST 读法写过头（纯文档，入库时改准）；DEVLOG 与本档案把 12 个方法写成 13 个（纯文档，已改准）；`_em_wait` 的循环对“睡眠不推进时钟”没有防护（线上出厂组合不触发；`wait <= 0` 改成 `< 0` 会在测试里挂死）；`get_fundamentals` 在拒绝持续时的兜底没有用例；其它错误状态码配 JSON 体仍被写成“正常无数据”（既有路径）；测试文件头仍写 conftest 把睡眠换成 no-op（第 1 轮夹具的描述）；本档案第 3.1 节 300 秒那句没有另起一行更正（纯文档，上面已更正）。主会话立了两张 proposed 卡（报孟定）：`UPSTREAM-1208-005-R1`（要改代码或测试的七条，拟 P3）与 `UPSTREAM-1208-005-R2`（复审员在“未覆盖”里核出的既有缺口：新闻、股东变动的失败文案不被 `_FAILURE_RESULT_PATTERNS` 与 `_infer_source_status` 识别，以 `HAS_DATA` 进入证据快照；日线的失败串不触发 fallback；拟 P2）。
- 复审员“未覆盖”里主会话认可并已写进文档的：在途请求数没有上限；被持续拒绝后没有全局冷却；不读 `Retry-After`；跨进程各算各的；整轮超时后被遗弃的取数线程仍占槽位；AST 读法不防故意绕过；复用 Keep-Alive 会话不做；`cn_eastmoney_financial_provider.py` 不在本卡范围；后端与调度器没有重启。
- 入库（13:21–13:23）：选择性暂存三个代码文件、`docs/TASKS.md`、`docs/DEVLOG.md`、两份复审报告与本档案；`subagent_guard.py index --against scope-before-review-r2.txt`（92 个逐文件的 `--allow-extra`）退出码 0，DIGEST 仍是 `e9299a5e…`（`index-guard-r2.txt`）；`git diff --cached --check` 报了三份全量原始输出与几份相关回归输出里的行尾空白，只在档案的原始证据文件里去掉后重新暂存、重跑核对；受保护文件与复审前相同（`protected-before-landing.txt`）。本地提交 `08b2693`（13:22，未 push；HEAD 比 `myfork` 多 21 个提交），95 个路径。`write-status` 把卡写成 done（先在临时副本上试，只改一行）；`release --task-id UPSTREAM-1208-005` 退出码 0，结果是 no downstream tasks to release。入库后只读核对：HEAD 里三个文件与 `round2/target-sha256.txt` 逐字节相同；`dry-run`（临时副本）377 张卡、可领的卡 (none)、无阻断、元数据无问题；后端 pid 83925 与调度器 pid 83951 仍是 2026-12-15 21:53 的进程。
- 收尾：`docs/DEVLOG.md`、卡与本档案的入库记录另做一次文档提交。连续开发到此没有可领的卡（`NO_READY_TASKS`），停下向孟汇报。
