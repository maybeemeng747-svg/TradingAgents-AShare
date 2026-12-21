FAIL

## 门禁

全部在 `mktemp -d` 的仓库外副本里跑（候选 = 工作树 `rsync`；干净 HEAD = 同样 rsync 后把五个已改文件换回 `git show HEAD:`），在副本根目录下经 `scripts/isolated_pytest.sh <文件…> -q --no-header -p nonet_plugin -rf`，外加 `sandbox-exec` 禁网作第二层。每条命令都写 `PYTHONPATH=docs/task_runs/DATA-015-R1-20261217-044318/guard:<副本外探针目录>`。每次输出都有 `TA_NONET_GUARD: effective` 那一行；沙箱自检对 127.0.0.1:7897 建连得 `PermissionError`，沙箱外能连上（本机有代理在监听，所以两层缺一不可）；另有一个只在副本外的 pytest 插件在 pytest 进程内断言 `cn_astock_provider.__file__` 落在副本内，每次都有 `TA_WHERE: effective`。副本三个文件的 sha256 与 `round2/target-sha256-r2b.txt`、`scope-before-review-r2.txt` 里的三行逐字一致（provider `9abe5704…`、测试 `55171ca3…`、conftest `0ae4788c…`）。HEAD `4b51f235`，暂存区 0 个文件。

| 命令 | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 新文件（候选） | 0 | `219 passed in 2.12s`，`blocked attempts = 0` |
| 卡的门禁，`gate-files.txt` 16 个文件（候选） | 0 | `1099 passed, 2 skipped in 42.69s`，`blocked attempts = 28` |
| 相关回归，`related-files.txt` 81 个文件（候选） | 1 | `3 failed, 4016 passed, 2 skipped, 26 warnings in 116.22s (0:01:56)`，`blocked attempts = 64` |
| 卡的门禁，16 个文件（干净 HEAD） | 0 | `964 passed, 2 skipped in 45.16s`，`blocked attempts = 28` |
| 新文件（干净 HEAD） | 0 | `84 passed in 4.24s`，`blocked attempts = 0` |
| 回归里失败的 3 个文件单独跑（干净 HEAD） | 1 | `3 failed, 193 passed in 8.63s` |
| 同 3 个文件（候选） | 1 | `3 failed, 193 passed in 8.44s` |
| 新文件 `--collect-only`（候选） | 0 | `219 tests collected in 0.47s` |
| `scripts/task_dependency_resolver.py dry-run`（候选副本内） | 0 | Blocking problems 与 Metadata-invalid 两节都是 `(none)` |
| `git diff --check HEAD`（工作树，只读） | 0 | 无输出 |

- 相关回归的三条失败两边逐条相同：`test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，干净 HEAD 上同红，都是既有失败。
- 用例分类计数（收集）：节奏 7、线程 4、时钟不动 8、在途 12、出厂信号量 1、退避 17、会话 5、provider 方法 93、总装 1、出厂时钟 1（合计 149），读法自测 39 + 23 + 5 + 1 + 2（合计 70），共 219；AST 直接数列表长度相同。DEVLOG 与 task.md 第 8、9 节的数字（39、23、5、8、12、1、219、84、1099 = 964 + 135）逐项对上；`git diff --numstat` 与 task.md 第 9 节一致；`proto/probe-threads.txt` 里出厂顺序三次都是 `min_gap=50.0ms`、反过来写是 35.9 至 37.0 毫秒，与 DEVLOG 的“36–37 毫秒”基本相符。
- 没有跑全量（规则不跑）；全量数字只见于主会话的原始输出，见“未覆盖”。
- 工作树：结束时 HEAD、暂存区、三个文件指纹、`git status`（九行）与开始时一致；`find -newer` 没有任何仓库内文件在我运行期间被写；没有在工作树里跑测试，没有读 `.env`，没有碰数据库、`eval_results/`、`logs/`、`tradingagents/prompts/`、`.zcode/rules/`、`tradingagents/portfolio/`，没有运行 `proto/` 下的脚本。临时副本、探针脚本与被强杀运行留下的 4 个 `/tmp/ta-isolated.*` 已删除，没有残留进程。完成于 12:18，在安全点之前。

变异（都只跑新文件，两层断网，每次 45 至 60 秒硬超时、进程组强杀，护栏行齐全；41 个有效）：

- 该红、红了的 34 个：出厂信号量改成 1000 个名额 `2 failed`、改成 1 个 `3 failed`（42 秒）、改成 11 个 `3 failed`、改成 9 个 `3 failed`、每次调用新建一个信号量 `3 failed`、名额只包住发送那一行 `37 failed`、整个去掉名额 `3 failed`、`slept_from = now` 改成 `None` `2 failed in 2.7s`（不再挂死）、计数不清零 `1 failed`、其它错误状态码改回原样交回 `74 failed`、`wait <= 0` 改成 `< 0` `141 failed in 14.7s`（不再挂死）、`_EM_MAX_STALLED_SLEEPS` 改成 3 `1 failed`、`>=` 改成 `>` `1 failed`、去掉 `int` 判断 `2 failed`；`TRANSPORT_WORD` 改回子串 `3 failed`、`_akshare_call` 恒返回 `None` `6 failed`、`visit` 去掉 `AsyncFunctionDef` `1 failed`、`class_only` 置空 `5 failed`、`_way_of` 去掉 `SESSION_WAY` `2 failed`、`_getattr_way` 去掉 `SESSION_WAY` `1 failed`、`WAYS` 去掉小写 `session` `2 failed`、`_names_a_class` 分别去掉 `isinstance`/`issubclass`、参数标注、`AnnAssign`、`issubclass` 各 `1 failed` 与 `2 failed`、去掉被调对象豁免 `18 failed`、改名导入的根名不算传输层 `1 failed`、现做现用去掉构造器正则 `7 failed`、`urllib.request` 当方法 `3 failed`、按名导入整个不绑定 `2 failed`；conftest 睡眠不推进时钟 `29 failed in 6.2s`、conftest 夹具不 autouse 只跑点名那条 `1 failed in 6.03s`。
- 等价、绿了 1 个：`Semaphore` 换成 `BoundedSemaphore`。
- 存活、绿了 3 个（不符合预期，见发现第二条）。
- 挂死 2 个：名额取了不还（两次，40 与 45 秒被杀）；`wait < 0` 加空转计数废掉的双重变异（60 秒内 0 条完成）。conftest 夹具不 autouse 跑整份文件 45 秒内没跑完，是真等待（单跑点名那条 6 秒变红）。

读法探针（第二副本、不跑 pytest、沙箱禁网）：真实 provider 文件的读出结果与 `OUTSIDE_THE_ENTRY`（9 处）、`ENTRY_CALLS`（11 个函数）逐条相同；第 1 轮复审员举的六例现在分别读成 `[('fetch','get',None)]`、`[]`、`[('fetch','get',None)]`、`[('fetch','send',None)]`、`[('fetch','session',None)]`、`[('fetch','get',None)]`。

下游分类探针：东财回 503、404、500 配 JSON 体时 12 个 provider 方法各只发 1 次、都落失败文案，`_is_failure_result` 为真，`classify_source_status` 为 FAILED 且 `_detect_rate_limited` 为假，`DataCollector._infer_source_status` 为 FAILED；429 问 3 次并判限流；空转 `RuntimeError` 落回各方法失败文案（`sent=0`）。与第 1 轮结论一致，没有把失败记成有数据的路径。

第 1 轮七条逐条：

- 在途上限的线上接线：收口。`TestTheShippedSlots` 存在，出厂信号量容量的四个变异与“每次调用新建信号量”都红。
- 退避期间占名额：收口。`test_the_slot_is_held_through_a_backoff` 存在，“名额只包住发送那一行”`37 failed`。
- 空转防护失效时挂死：单变异收口（`2 failed in 2.7s`）；双重变异下仍挂死，见发现第四条。
- 读法两处误报：收口（`async def` 记在函数名下；标注与 `isinstance`/`issubclass` 不记）。
- 三种读不到的写法：收口（`session.send`、小写 `requests.session()`、赋值再调的 `getattr` 都记）。
- 文档数字：收口。
- provider 注释：收口，措辞如实（"read off the callers, not observed on the live service"）。

## 发现

- [P2] docs/TASKS.md:700 — 本卡的未提交改动把 R2 卡（已入库 `b11390c`、已 done、经两轮独立复审）的优先级行改写了，R1 自己的优先级行却一字未动：HEAD 写“P2（立卡时拟 P2；…按拟定的优先级做）”，工作树改成“P3（立卡时拟 P3；…立卡时写过‘第 (1) 条关乎数据真实性、领卡时再问孟要不要提级’…要不要在卡面上改成 P2 由孟定）”，这段话讲的是 R1 的事；R2 标题行仍是"（P2）"，卡内自相矛盾；“立卡时拟 P3”与事实相反（`08b2693` 里 R2 写“拟 P2；由孟定”）；超出本卡范围（派发说明自称只改本卡的几行），主会话“优先级一行补提级的说明”“已在卡上写明”的说法与事实不符，R1 卡面上并没有“领卡时孟不在场、按 P3 领了”的说明；证据：`git diff -U0 HEAD -- docs/TASKS.md` 三处 hunk 为 `-687 +687`、`-692,3 +692,5`、`-698 +700`，`git show HEAD:docs/TASKS.md` 第 698 行对工作树第 700 行；`dry-run` 不报这一处；verified
- [P2] tests/test_upstream_1208_005_em_throttle.py:1261 — 读法里三处有意的分支没有任何自测钉住，删掉后新文件照样 `219 passed`，而卡面验收方式写“变异逐条变红”：1261 行 `visit` 裸属性分支的 `or node.attr == SESSION_WAY`（派发说明点名“`SESSION_WAY` 的两处判断各去掉一处”，这一处不变红；`probe = session.send`、`functools.partial(session.send)(p)`、`handler = self._session.send` 从各记一条变成读不到）、1102 行 `_imported_as` 的 `or MAKES_A_TRANSPORT.search(alias.name)`（`from http.client import HTTPConnection as HC; HC('x.cn').request('GET', url)` 与 `from urllib.request import build_opener as bo; bo().open(url)` 变成完全读不到；这半句在 HEAD 已存在，是既有缺口）、1186 行 `_names_a_class` 的返回值标注只认同步函数（`async def name() -> requests.Session` 重新变成误报）；证据：三个变异各 `219 passed in 1.80s / 1.82s / 1.83s`，护栏行齐全；探针逐例对比出厂读法与变异读法的输出，三例都不同，而 `SENDING` 39 条、`NOT_SENDING` 23 条、`KNOWN_NOT_SEEN` 5 条与真实 provider 文件的读出结果在三个变异下都没有任何一条能分辨；影响只在测试读法，与线上 provider 无关，补三条自测即可；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:39 — 出厂信号量在测试之间共享之后，名额泄漏类缺陷在新文件里的表现是无限期挂死而不是变红：把 `with _em_slots:` 改成取了不还，`-v -x` 下 4 个点之后卡在第 5 条用例（`test_every_gap_falls_between_1_1_and_1_5_seconds`，第 11 次调用起阻塞），40 与 45 秒两次被杀、没有任何失败输出，`scripts/isolated_pytest.sh` 与 pytest 都没有超时；第 1 轮候选的 `clock` 夹具每条用例新建信号量，没有这条路径；容量类的变异是变红但会拖慢（容量 1 要 42 秒）；真实线程用例自己失败时线程在 `release.wait(10)` 里占名额最多 10 秒，紧随其后的 `TestTheShippedSlots` 会跟着红；证据：`mut-P16.txt` 全文 5 行后无输出；主会话在派发说明里称之为“缺陷本身的样子”，已披露；verified
- [P3] tests/conftest.py:169 — 空转防护失效叠加“等待恰为 0 不放行”（`wait <= 0` 改成 `< 0` 加 `slept_from = None`）时整份文件从第 1 条用例起挂死，60 秒内 0 条完成：conftest 的虚拟睡眠在等待为 0 时不推进时钟、又没有上限，所以没加上限的不只是主会话列的“几处”，而是所有经 conftest 时钟的用例；两个变异单独都变红；证据：修正驱动（同文件两处替换累积）后 `mut-D01.txt` 在 `collected 219 items` 之后没有进度；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1176 — `_names_a_class` 只豁免标注与 `isinstance`/`issubclass`，其它“只点名类”的位置仍被记成一次请求：`class MySession(requests.Session):` 记成 `('<module>', 'Session', None)`、`type(s) is requests.Session` 与 `typing.cast(requests.Session, s)` 记成 `('check', 'Session', None)`；`send` 改作方法名认之后，`*_client.send(...)`（通知、消息客户端）成为新的误报面；会让防回归用例拦住正常改动，或逼人往 `OUTSIDE_THE_ENTRY` 里加一条不是请求的条目；今天 provider 文件不触发；证据：读法探针输出见上；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1391 — 仍有自然的发请求写法完全读不到，也没列进 `KNOWN_NOT_SEEN`，而文件头写“读不到的都钉在 KNOWN_NOT_SEEN”：`c = httpx.Client(); c.get(url)`、`c = aiohttp.ClientSession(); await c.get(url)`、`o = urllib.request.build_opener(); o.open(url)` 连构造都不记（`s = requests.Session()` 至少记一条 Session）；今天 provider 不用 httpx、aiohttp、urllib3；证据：读法探针三例 `made=[]`；主会话另列的 `from requests import send` 不是可运行写法（`requests` 2.33.0 没有 `send`），不算缺口；verified

## 未覆盖

- 全量没有重跑（规则不跑全量）。主会话的原始输出 `proto/full-candidate-r2b.txt`（`23 failed, 16070 passed, 21 skipped, 238 warnings in 430.38s`，拦下 647 次）我核对了自洽性：失败清单与第 1 轮候选的基线逐条相同，passed 16070 = 16055 + 15；数字本身没有独立复核。
- 东财线上的真实行为没有实测（不联网）：无数据时回什么状态码、拒绝体是不是 JSON、会不会带 `Retry-After`。只能核实注释措辞如实。注释里"the router would try the next vendor"对排在链尾的方法（公告只有 `cn_astock` 实现、基本面路由里 `cn_astock` 在末尾）不成立，那些场合的后果只是失败、没有“下一家”，不改实质。
- 名额与节流先后的真实线程探针、持续 403 下 16 线程的探针没有重做（provider 相对第 1 轮只改了注释）；东财很慢时在途上限对整轮 300 秒预算的影响只读了代码（每个请求 10 至 30 秒超时，最坏多等一个超时加 6 秒退避）。
- `protected` 快照（生产库、`eval_results/`、`logs/` 未被碰）我只能从 `git status` 侧确认这些路径没有已跟踪的改动；`tradingagents.db*` 被 git 忽略，无法从 git 侧核实，我自己没有碰。`.zcode/rules/`、`tradingagents/prompts/`、`api/`、`scheduler/`、`interface.py` 不在改动清单里，确认未改。
- 卡面与 DEVLOG 列的“没有做的”，核实仍成立，认可不计发现：5xx 不重试；被持续拒绝后没有全局冷却、不读 `Retry-After`、后端与调度器两个进程各算各的；先来先服务不做；读法不防故意绕过；复用 Keep-Alive 会话不做；`cn_eastmoney_financial_provider.py` 不在范围。
- 授权与流程：孟 2026-12-21 11:45 的“继续修 然后高峰期停止开发”是否涵盖这一轮复审，我判断涵盖（复审是修复流程的一环，且全程不在 14:00 到 18:00），提请孟确认。R1 卡面“领卡时再问孟要不要提级”实际没有问，卡面上也没有写明（那段说明写到了 R2 卡上，见发现第一条），请孟定要不要提级。
- 机器重启后 launchd 于 10:31 拉起的后端与调度器加载的是这份尚未通过复审的候选 provider：知悉，不在复审范围。就 provider 代码本身，我没有发现 P0、P1（相关变异都按预期变红、下游分类正确），但它是未经门禁就上了线的代码，是否处置由孟定。主会话在实现工运行期间写 DEVLOG、全量第一次没跑起来、变异第一次挂死、r2b 两次落盘这几件都已披露且不影响字节（指纹一致）。
- 主会话披露的两条“知道、没有改的”：假睡眠上限数的是总次数而不是连续没动的次数（现有用例下够用）；名字以 `session`、`opener`、`client` 结尾的一律当传输层——核实成立，今天 provider 里没有这样的名字。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/task.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/reviewer-brief-r2.md`