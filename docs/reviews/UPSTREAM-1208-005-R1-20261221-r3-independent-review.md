FAIL

## 门禁

全部在 `mktemp -d` 的仓库外副本里跑（候选 = 工作树 `rsync`，排除项按派发说明；另建两份同字节副本给变异与挂死对照，避免改写正在跑基线的那份），在副本根目录下经 `scripts/isolated_pytest.sh <文件…> -q --no-header -p nonet_plugin -rf`，`PYTHON` 指向仓库的 `.venv/bin/python`，每条命令自带 `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard:<副本外探针目录>`。每次输出都有 `TA_NONET_GUARD: effective` 那一行；另有一个只在副本外的 pytest 插件在 pytest 进程内断言 `cn_astock_provider` 与 `tests/conftest.py` 的 `__file__` 落在副本内，每次都有 `TA_WHERE: effective`。副本三个文件的 sha256 与 `round3/target-sha256.txt`、`scope-before-review-r3.txt` 逐字一致（provider `382ae868…`、测试 `ff23fefa…`、conftest `a5df6cd8…`）。HEAD `4b51f235`，暂存区 0 个文件。

| 命令 | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 新文件 `tests/test_upstream_1208_005_em_throttle.py`（候选） | 0 | `237 passed in 2.04s`，`blocked attempts = 0` |
| 新文件 `--collect-only -q`（候选） | 0 | `237 tests collected`；按类 7+4+8+12+1+17+5+93+1+1 = 149，读法自测 47 + 33 + 5 + 1 + 2 = 88 |
| 卡的门禁，`gate-files.txt` 16 个文件（候选） | 0 | `1117 passed, 2 skipped in 43.16s`，`blocked attempts = 28` |
| 相关回归，`related-files.txt` 81 个文件（候选） | 1 | `3 failed, 4016 passed, 2 skipped, 26 warnings in 115.97s (0:01:55)`，`blocked attempts = 64` |
| `git diff --check HEAD`（工作树，只读） | 0 | 无输出 |

- 相关回归的三条失败与前两轮逐条相同：`test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
- 没有跑全量（规则不跑）。只读比对了主会话的原始输出：`proto/full-candidate-r3.failed.txt` 与 `proto/full-candidate-r2b.failed.txt` 排序后逐条相同（23 条），没有一条涉及本卡三个文件；`proto/full-candidate-r3.txt` 摘要行 `23 failed, 16088 passed, 21 skipped, 238 warnings in 461.86s (0:07:41)`、护栏行 1 次、拦下 647 次，与 DEVLOG 和 `task.md` 第 12 节一致；数字本身没有独立复核。
- 探针教训（记给后来的复审员）：直接用脚本运行 Python 时，venv 的 `__editable__.tradingagents-0.2.0.pth` 会把 `tradingagents` 解析到仓库工作树，cwd 不在路径首位。我的 where 断言拦下一次；那次只做了 import 与 AST 读取、没有跑测试，核对过仓库内没有因此写入任何 pyc。此后所有直接运行的探针都把副本根放在 `sys.path` 最前并保留断言。
- 工作树：结束时（18:46:51）HEAD、暂存区、三个文件指纹、`git status`（十行）与开始时（18:07:33）一致；`find -newermt '2026-12-21 18:07:30'` 显示仓库内（含 pycache、日志、数据库文件）没有任何文件在我运行期间被写；没有在工作树里跑测试，没有读 `.env` 与密钥，没有碰数据库、`eval_results/`、`logs/`、`tradingagents/prompts/`、`.zcode/rules/`、`tradingagents/portfolio/`，没有运行 `proto/` 下的脚本。三份副本、探针脚本、被强杀运行留下的 1 个 `/tmp/ta-isolated.*` 已删除，没有残留进程。完成于 18:47，在安全点之前。

变异（只跑新文件，硬超时 150 至 400 秒、进程组强杀，护栏与 where 每次生效；四十四个有效）：

- 第 2 轮三个存活的变异现在都变红：`visit` 里去掉 `or node.attr == SESSION_WAY` 3 条红；`_imported_as` 里去掉 `or MAKES_A_TRANSPORT.search(alias.name)` 2 条红；`_names_a_class` 的返回标注只认同步函数 1 条红。
- 名额取了不还（`with _em_slots:` 换成 `acquire()` 后不还）：`13 failed, 224 passed, 127 errors in 72.14s`，不再无限期。带时间戳的那一趟：第 1 条用例 1.2 秒就带出收尾错误；只有两处各等到 30 秒（60 次调用的节奏用例、15 线程的在途用例）；72.0 秒结束。对照：同一变异再把两个夹具的 autouse 去掉，200 秒内只走出 4 个点，被我杀掉——与第 2 轮复审员看到的“卡在第 5 条用例”一致，说明确实是这两个夹具起的作用。
- 双重变异（`wait <= 0` 改 `< 0` 加 `slept_from = None`）：`143 failed, 94 passed in 84.87s`，不再无限期。带时间戳的那一趟：前 12 条 1.5 秒内变红，第 13 条等到 30 秒定时器，另有两处等到定时器与 10 秒的 `entered.get` 超时，85.0 秒结束。主会话说的“前 15 条几秒内变红”略有出入（第 13 条等了 30 秒），不影响结论。
- 该红、红了的还有：出厂信号量改成 1000 或 11（`237 passed, 1 error`，见发现第一条）、每次调用新建信号量 3 条、`slept_from = None` 单变异 `2 failed` 2.5 秒、其它错误状态码改回原样交回、去掉 `int` 判断 2 条、`>=` 改 `>` 1 条、`visit` 去掉 `AsyncFunctionDef` 2 条、`SESSION_WAY` 改名 6 条、去掉小写 `session` 2 条、名额只包住发送那一行 2 条；`CONSTRUCTORS` 去掉 `PoolManager`、`AsyncClient` 各 1 条；`_is_a_cast` 去掉属性分支、`_way_of` 与 `_getattr_way` 的 `send` 改回按传输层认、`_names_a_class` 去掉比较分支、基类分支、`ast.arg` 标注分支、`visit` 去掉 `send` 的会话检查，各红；清单去掉 `build_opener` 那条、`ENTRY_CALLS` 去掉 `get_hot_stocks`，各红；`_names_a_transport` 只看链上中间名字 7 条红；入口在 503 时真睡 31 秒 1 条红（30.8 秒）；空转上限改成 3 是 1 条红、改成 1 是 4 条红，没有经 conftest 时钟的用例被误触发。
- 绿、且是预期的等价变异：单独关掉 30 秒定时器；单独关掉名额断言；把 `MAKES_A_TRANSPORT` 改成精确集合（说明修掉下面那处误报不破坏任何现有用例）。
- 存活、绿了的 4 个：见发现第二条与第五条。

读法探针（不跑 pytest，副本内，护栏生效）：第 2 轮复审员点名的四类不记（基类、`type(s) is`、`typing.cast`、`*_client.send` 三种写法）现在都是 `[]`；三类构造（`httpx.Client()`、`aiohttp.ClientSession()`、`build_opener()`）现在各记一条构造；真实 provider 文件读出 10 处，与 `OUTSIDE_THE_ENTRY` 逐条相同，`ENTRY_CALLS` 11 个函数相同。

下游分类探针（不跑 pytest）：东财回 500、503、404 配 JSON 体时 13 个 provider 方法各只发 1 次、都落失败文案，`_is_failure_result` 为真，`DataCollector._infer_source_status` 与 `classify_source_status` 都是 FAILED，没有一条落无数据文案；429 问 3 次、`_detect_rate_limited` 为真；403 问 3 次、归 FAILED；断网（`ConnectionError`）与超时（`requests.Timeout`）各发 1 次、全部归 FAILED；空转防护抛错时 12 个方法全部归 FAILED；基本面路径 503 问 1 次、403 问 3 次后以 `NotImplementedError` 落回并带 `eastmoney push2: HTTPError`。没有把失败记成有数据的路径。

文档与事实：`git diff -U0 HEAD -- docs/TASKS.md` 三个 hunk 在 686、692 至 694 行，都落在本卡内；R2 卡及其后与 HEAD 逐行相同，R2 卡优先级行与标题都是 P2、自洽；`git diff --numstat` 五个文件与 `task.md` 第 12 节逐项相同；HEAD 的 `SENDING`、`NOT_SENDING`、`OUTSIDE_THE_ENTRY`、`ENTRY_CALLS` 是 16、9、8、11，现在是 47、33、10、11，与 DEVLOG 的“自测从 16 + 9 条扩到 47 + 33 条”“清单从 8 处变 10 处”一致；收集计数与 DEVLOG 的 237、8、12、1、17 逐项一致。`task.md` 第 8 至 13 节我能核的数字都对上。

第 1 轮七条逐条：

- 在途上限的线上接线：变异仍被拦（退出码 1），但名义上钉它的那条用例已被本轮新夹具架空，见发现第一条。
- 退避期间占名额：收口。
- 空转防护失效时挂死：收口（单变异 2.5 秒变红；双重变异 85 秒跑完）。
- 读法两处误报：收口。
- 三种读不到的写法：收口。
- 文档数字：收口。
- provider 注释：收口，措辞如实，最后一句对链尾的方法也成立。

第 2 轮六条逐条：

- 改写了 R2 卡的优先级行：收口。
- 读法三处有意的分支没有自测钉住：那三处收口；本轮返工新加的规则里又有三处同类缺口，见发现第二条。
- 名额泄漏无限期挂死：收口。
- 双重变异下整份文件挂死：收口。
- 读法仍窄（四类误报）：那四类收口；但“`send` 只在会话上认”里的 `opener` 一半没有被钉住，并入发现第二条；另一处既有误报见发现第五条。
- 造出来放在普通名字下读不到：收口；残余见发现第三条。
- provider 注释最后一句：收口。

新增 18 条用例：15 条各钉一处（其中三条是同一子句的三个写法、两条是同一子句的两个写法，冗余但都有效）；`CONSTRUCTORS` 里的 `HTTPSConnection`、`SESSION_WORD` 里的 `opener`、构造器分支的“对象须是传输层”这三处没有任何一条覆盖。

## 发现

- [P2] tests/test_upstream_1208_005_em_throttle.py:71 — `no_slot_left_behind` 收尾时把出厂信号量取空后只补回 `_EM_MAX_IN_FLIGHT` 个名额，等于在第一条用例之后把任何错误的容量悄悄改成 10：专门数容量的 `TestTheShippedSlots`（第 1 轮重点发现的修复物）与真实线程的在途用例因此只在被单独跑时才红，整份文件里容量错误的唯一检出点是那行断言，而且报在无关的 `TestPace.test_the_first_request_waits_for_nothing` 的收尾上，卡面、DEVLOG 写的“出厂信号量 1 条（数它的名额恰为 10）”作为线上接线的证据已不成立；证据：`Semaphore(1000)` 与 `Semaphore(11)` 整份文件各是 `237 passed, 1 error`，唯一出错的是首条用例收尾断言（`1000 of 10 places were free`），没有一条用例本体失败；把那行断言换成 `pass` 后容量 1000 是 `237 passed in 1.76s`、容量 1 是 `237 passed in 1.77s`（第 2 轮复审员对容量 1 量到的是 42 秒 3 条失败）；同一容量下单独 `-k TestTheShippedSlots` 与 `-k test_at_most_ten_requests_are_in_flight_at_once` 各 `1 failed`，两条用例本身有效；对照名额泄漏类缺陷，关掉同一行断言后仍 `13 failed`，所以被收窄到只剩这一行的是容量这一类；本轮返工引入（取空后补固定数，而不是取多少补多少）；verified
- [P2] tests/test_upstream_1208_005_em_throttle.py:1101 — 本轮返工为回应第 2 轮而新加的三处读法规则没有任何自测钉住，卡面验收方式写“变异逐条变红”，性质与第 2 轮那条同类、范围更细：`CONSTRUCTORS`（1101 行）去掉 `"HTTPSConnection"`，`conn = HTTPSConnection('x.cn'); conn.request(...)` 重新完全读不到；`SESSION_WORD`（1104 行）去掉 `opener`，`opener.send(p)`、`self._opener.send(p)` 重新读不到（`NOT_SENDING` 钉住了不认 `*_client`，没有一条正例钉住认 `opener`）；`_way_of` 的构造器分支（1221 至 1222 行）去掉“对象须是传输层”的条件，`foo.Client()`、`self.Client()`、`a.b.Client()` 都会被记成请求而没有负例；证据：三个变异各自 `237 passed in 1.74s` 左右、退出码 0，护栏与 where 都生效；今天的 provider 文件不含这些写法，真实文件读出结果与清单相同，影响只在读法自测；补三条自测即可；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1091 — 文件头写“读不到的都钉在 `KNOWN_NOT_SEEN`”，但仍有自然的发请求写法读不到也没列明：`httpx.stream('GET', url)`（httpx 的顶级接口，`stream` 不在 `WAYS`）、`urllib3.ProxyManager(...)` 与 `urllib3.HTTPConnectionPool(...)` 构造（不在 `CONSTRUCTORS`）、`websocket.create_connection(url)`；构造器只记构造那一次，之后的发送与 URL 都读不到（`c = httpx.Client()` 后三次发送两个地址只记一条 `Client`）；`getattr(opener, 'open')(url)`（`getattr` 一支排除了 `open`）；任何名叫 `_em_get` 的嵌套函数或类方法整个被豁免（既有）；证据：读法探针各例的输出分别是 `[]`、`[]`、`[]`、`[]`、`[('fetch', 'Client', None)]`、`[]`、`[]`；主会话在派发说明里自己点出了 `ProxyManager` 这一问并交复审员判断，我的判断是算，因为它们是这些库的常规接口；今天 provider 不用这些库；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1110 — `MAKES_A_TRANSPORT` 按子串认，按名导入的异常类被记成请求：`from requests.exceptions import ConnectionError` 之后 `raise ConnectionError('x')` 读出 `('fetch', 'ConnectionError', None)`，会逼人往 `OUTSIDE_THE_ENTRY` 里加一条不是请求的条目；这半句在 HEAD 已存在，本轮返工用 `SENDING` 第 43、44 条把它钉死了；证据：读法探针输出如上；把它改成精确集合（`Session|Client|AsyncClient|ClientSession|PoolManager|build_opener|HTTPConnection|HTTPSConnection`）后新文件 `237 passed`，HC 与 bo 两条仍过，修掉不冲突；今天 provider 文件不这样写；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1200 — `_names_a_transport` 的“对象名链上任何一个名字”规则（DEVLOG 明写，既有）既没有被钉住，又把读会话属性的字典查找记成请求：把 `any(...)` 收缩成只看最后一个属性或根名字，新文件 `237 passed`；`self._session.headers.get('User-Agent')`、`session.proxies.get('http')`、`x.session.y.get('k')` 各读出一条 `('read', 'get', None)`；证据：该变异输出与读法探针输出如上；本轮返工把这段重写进了 `_name_parts` 与 `_names_a_transport`，规则未变；今天 provider 文件里没有这样的链；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:53 — 30 秒定时器只打断主线程：线程用例被它打断后，15 个 daemon 线程不会被中止，收尾补回名额后它们接着跑，此时 transport 的打桩已撤，其中一次真的走到了 `requests.get`；证据：名额取了不还的两次运行护栏各 `blocked attempts = 1`（基线与双重变异都是 0），目标应是测试里的假地址 `https://x.cn/…`，护栏在、没有出网；来源是我按代码推的，没有逐线程追；不带护栏的运行会对外建连；只在失败路径出现；另：收尾用 `setitimer(0)` 清掉了外层同一计时器且不恢复，本仓库隔离配方下没有外层计时器；verified

## 未覆盖

- 全量没有重跑（规则不跑）；干净 HEAD 的对照也没有重跑（前两轮跑过，provider 相对第 2 轮只改了注释）。
- 东财线上的真实行为没有实测（不联网）：无数据时回什么状态码、拒绝体是不是 JSON、会不会带 `Retry-After`。只能核实注释措辞如实。
- 30 秒定时器：负载高时慢用例会不会被误伤、机器睡眠唤醒后会不会给当时那条用例一条假红（它按墙钟计时）、与 xdist 及系统沙箱的交互，都没有实测；实测过的两点是“定时器在收尾阶段到点”报成那条用例的收尾错误、进程继续，以及 `TimeoutError` 被 provider 方法的 `except Exception` 落成失败文案后，用例断言仍然失败。pytest 按字母序排同一模块里的 autouse 夹具，真实顺序是 conftest 两个、`no_slot_left_behind`、`no_test_runs_past_thirty_seconds`，收尾逆序：定时器先关、再查名额、monkeypatch 最后还原；`no_slot_left_behind` 看的是收集时记下的出厂对象，不受还原先后影响。
- 名额与节流先后的真实线程探针、持续 403 下 16 线程的探针没有重做（provider 相对第 1 轮只改注释）；东财很慢时在途上限对整轮 300 秒预算的影响只读了代码（一个请求最坏三次 30 秒超时加两次退避约 96 秒，名额等待不会叠加到这个数之上）。
- 生产库、`eval_results/`、`logs/` 未被碰，我是从 `git status` 与文件修改时间两侧确认的（18:07:30 之后仓库内没有任何文件被写）；`tradingagents.db*` 被 git 忽略，我没有读数据库文件本身。
- 卡面与 DEVLOG 列的“没有做的”，核实仍成立，认可不计发现：5xx 不重试；被持续拒绝后没有全局冷却、不读 `Retry-After`、跨进程各算各的；先来先服务不做；读法不防故意绕过；`*_client.send(...)` 不认；复用 Keep-Alive 会话不做；`cn_eastmoney_financial_provider.py` 不在范围。其中“读法不防故意绕过……已列明”这一句，我只对 `KNOWN_NOT_SEEN` 现有五条认可，见发现第三条。
- 流程：机器重启后 launchd 于 10:31 拉起的后端与调度器加载的是这份当时尚未通过复审的候选 provider，13 点前后还跑过一次分析；知悉，不在复审范围。就 provider 代码本身，我的抽查变异都按预期变红、下游分类正确，没有发现严重级问题；但它是未经复审就上了线的代码，是否处置由孟定。主会话在实现工运行期间写 DEVLOG、全量第一次没跑起来、变异第一次挂死、r2b 两次落盘这几件都已披露，不影响字节。
- 授权：孟 2026-12-21 11:45 的“继续修 然后高峰期停止开发”是否涵盖这一轮复审，我判断涵盖（修复流程的一环，全程不在 14:00 到 18:00），提请孟确认。卡面“要不要提级由孟定”仍待孟定。
- 探针脚本与输出都在已删除的副本里，没有另存；本报告里的数字是运行时记下的。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/task.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/reviewer-brief-r3.md`