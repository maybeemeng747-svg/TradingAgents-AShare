PASS

## 门禁

全部在 `mktemp -d` 的仓库外副本里做（`git archive 0b1d94f` 干净导出，再放上候选三个文件；另复制一份给变异）。在副本根目录下经 `scripts/isolated_pytest.sh <文件…> -q --no-header -p nonet_plugin`，`PYTHON` 指向仓库的 `.venv/bin/python`，每条命令都写 `PYTHONPATH=<副本>/docs/task_runs/DATA-015-R1-20261217-044318/guard`，带看门狗硬超时。三个文件的 sha256 与 `round4/target-sha256.txt` 相同（provider `382ae868…`、测试 `134e5e77…`、conftest `a5df6cd8…`）。工作树里没有跑任何测试。

| 命令 | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 护栏与来源自检（直接运行解释器，先 `import nonet_plugin`，再断言 `cn_astock_provider` 与测试模块的 `__file__` 落在副本内） | 0 | `TA_NONET_GUARD: blocked attempts = 0`，`WHERE_OK <副本>/tradingagents/dataflows/providers/cn_astock_provider.py` |
| 新文件（候选副本） | 0 | `258 passed in 3.61s`，拦下 0 次 |
| 卡的门禁，`gate-files.txt` 16 个文件 | 0 | `1138 passed, 2 skipped in 45.33s`，拦下 28 次 |
| 相关回归，`related-files.txt` 81 个文件 | 1 | `3 failed, 4016 passed, 2 skipped, 26 warnings in 123.53s (0:02:03)`，拦下 64 次 |
| `git diff --check HEAD`（工作树，只读） | 0 | 无输出 |
| `scripts/subagent_guard.py scope --against round4/scope-before-review-r4.txt -- <三个文件>` | 0 | `DIGEST 305d4d778d7f9b7b6b95020be19fbd74514adc5fa193a51a7b919e873a7af59f`，与档案相同 |
| HEAD 版测试文件 `--collect-only -q`（副本） | 0 | `84 tests collected in 1.00s` |

- 每次运行的输出里都有 `TA_NONET_GUARD: effective` 那一行；全部运行拦下的对外建连只有 4 次，出在我自己的下游探针里（见下）。
- 相关回归的三条失败与前几轮相同：`test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
- 全量没有重跑（规则不跑），只读比对了主会话的原始输出：`proto/full-clean-0b1d94f.txt` 摘要行 `23 failed, 15935 passed, 21 skipped, 238 warnings in 440.34s (0:07:20)`、`proto/full-candidate-r4.txt` 摘要行 `23 failed, 16109 passed, 21 skipped, 238 warnings in 439.86s (0:07:19)`，两边各拦下 647 次、各有沙箱自检通过的一行；`.failed.txt` 各 23 行，干净与候选逐字节相同、第 3 轮与第 4 轮逐字节相同，没有一条涉及本卡的文件；起止时间 18:06:37 至 18:21:27；16109 = 15935 − 84 + 258 成立。
- 下游分类探针（不跑 pytest，副本内，护栏生效）：12 个 provider 方法在 500、503、502、404、400 配 JSON 体时各只发 1 次，429 与 403 各 3 次，403 与 500 配 HTML 体、`ConnectionError`、`requests.Timeout` 各 1 次；`_is_failure_result` 为真，`DataCollector._infer_source_status` 与 `classify_source_status` 都是 FAILED，没有一条落无数据文案；全球快讯落 `Global news unavailable: eastmoney: HTTPError`，基本面路径以带 `eastmoney push2: HTTPError` 的 `NotImplementedError` 落回。`BAD rows: 0`。探针里我把 `_tencent_quote` 补在了模块上而不是类上，真的腾讯行情函数跑了 4 次，都被护栏拒掉（`blocked attempts = 4`），没有出网。

**第 3 轮六条逐条**

1. 名额夹具补回写死的 10 个：收口。出厂信号量给 1000 个名额、给 1 个名额、名额取走不放回、名额还两次，整份文件各是 `1 passed, 257 skipped, 1 error`，2.6 秒内结束；容量改成 1000、11、1（与信号量一致）各是 `3 failed, 255 passed`，红的是真实线程的在途用例、元测试、数名额的用例；每次调用新建信号量、完全不取名额各是 `3 failed`。夹具换回旧的“补固定数”后单独是 `258 passed`（主会话已说明），叠加出厂 1000 或 1 个名额是 `1 passed, 257 skipped, 1 error`；夹具既不查也不补（只取多少补多少或不补）叠加出厂 1000 或 1 个名额，各是 `2 failed, 256 passed`，红的是那两条专门的用例。第 3 轮那条“悄悄拨回”的演示不再成立。在途上限的线上接线：把 `with _em_slots:` 换成 `if True:` 是 `3 failed`。
2. 三处读法规则的自测：收口。`CONSTRUCTORS` 去掉 `HTTPSConnection` 1 条红；`SESSION_WORD` 去掉 `opener` 2 条红；构造器分支去掉“对象须是传输层”3 条红（自测第 34 至 36 条）。
3. 读不到又没列明：点名的八处都已列进 `KNOWN_NOT_SEEN`，读法探针逐条确认读不到那一下（八条的 `made` 里没有清单写的那个方式）。但第 4 条的修法带出了新的同类缺口，见发现第一条。
4. `MAKES_A_TRANSPORT` 按子串认：`ConnectionError` 这一处收口（探针由 `[('fetch', 'ConnectionError', None)]` 变成 `[]`；换回子串正则是 1 条红，自测第 40 条）。代价是漏掉了第 3 轮读得到的构造，见发现第一条。
5. 链上任何一个名字像传输层：收口。改回“链上任何一个”3 条红、只看根名字 8 条红、属性名之外不认 9 条红；`self._session.headers.get(...)`、`session.proxies.get(...)`、`x.session.y.get(...)` 现在都是 `[]`。没有发现新的误报（第 3 轮与第 4 轮的差异都是读得变少；`redis.client.get('k')` 两轮都记成请求，见发现第二条）。
6. 30 秒定时器只打断主线程：收口。线程用例去掉 `finally`，整份文件是 `1 failed, 19 passed, 238 skipped, 1 error in 2.99s`——红的是线程用例自己（放行被一并去掉，线程没收），元测试此时被跳过；单跑元测试是 `1 failed, 257 deselected, 1 error in 2.47s`；只放行不等待、只等待不放行、join 期限已在过去，各变红。

**派发说明点名要判断的几问**

- “第一条用例之后其余全部跳过”算不算盖住缺陷：不算。运行是红的，257 条如实报 skipped 而不是 passed，跳过原因写明 `1000 of 10 places were free after test_the_first_request_waits_for_nothing`。丢掉的是冗余信号：去掉跳过后出厂 1000 是 `2 failed, 256 passed, 258 errors in 5.70s`、出厂 1 是 `2 failed, 256 passed, 258 errors in 25.64s`，多出来的两条红就是数名额与真实线程那两条。名额泄漏那一类一次只报第一处，这是卡面已列明的代价。去掉跳过后名额泄漏连 `TestPace` 的 7 条 70 秒都没跑完，跳过确实必要。
- 那个 error 是哪一条：`TestPace::test_the_first_request_waits_for_nothing` 的收尾（文件里第一条执行的用例）。调用阶段通过记 passed，夹具收尾断言抛错记 error，所以“1 passed”与“1 error”是同一条。
- `SLOTS_FOUND_WRONG` 跨用例：是有意留到进程结束的开关。被跳过的用例没有走到 `yield`，收尾不执行；257 条的跳过原因都是同一句，列表里只有第一条记录。
- `pytest.skip` 在夹具开头抛出：算 skipped，不算 error。
- 夹具开头的跳过会不会把数名额的用例也跳掉：会（出厂信号量不对时它排不到），见上一条的回答。
- `request.node.name` 在参数化用例里：带着参数后缀，只出现在报错文案里，没有问题。
- 上限 `_EM_MAX_IN_FLIGHT * 100` 会不会空转：不会，循环在第一次取不到或到上限时退出。容量改成 100 万且与信号量一致时，第一条用例连同收尾 2.83 秒跑完。夹具收尾在 30 秒定时器关掉之后才跑（`--setup-show` 实测收尾顺序），所以这段不被定时器保护。
- `thread.ident is not None`：定时器落在 `start()` 之前时对（模拟后只有那一条用例红，没有多余的收尾错误）。落在 `start()` 里面、标识已设而线程尚未报已启动的瞬间，`join` 会抛 `RuntimeError: cannot join thread before it is started` 盖掉 `TimeoutError`（模拟确认），仍然是红的；窗口极短，不计发现。
- 5 秒 join 期限：正常路径毫秒级结束；拖过它的缺陷会被 `assert not any(thread.is_alive())` 与元测试抓住。
- 元测试与 `threading.active_count()`：别的测试在这条用例期间启动或结束线程会误红，不会误绿；门禁与主会话的全量里没有出现。
- `monkeypatch.setattr(queue, "Queue", Refusing)`：只在这条用例期间生效，线程用例之外本进程此刻没有别的 `queue.Queue` 使用者，收尾由 monkeypatch 还原。

**第 1 轮七条与第 2 轮六条的抽查**

- 空转防护去掉 2 条红；双重变异 `143 failed, 115 passed in 89.63s`，不再挂死；等待恰为 0 不放行 `141 failed, 117 passed in 15.60s`。
- 其它错误状态码改回原样交回 74 条红；去掉 `int` 判断 2 条红；名额只包住发送那一段 37 条红；忽略 session 4 条红。
- 读法的负例：`send` 改成在任何传输层上认 4 条红，`getattr` 一支同样 1 条红；`urllib.request` 模块路径的豁免、内建 `open` 的豁免都在既有用例里。
- `git diff -U0 HEAD -- docs/TASKS.md` 只有 687 至 688 与 696 两个 hunk，都在本卡内；`git diff --name-only HEAD` 只有 6 个文件；`.zcode/rules`、`tradingagents/prompts`、`api/`、`scheduler/`、`frontend/`、`eval_results/`、`logs/`、`docs/DECISIONS.md`、`tradingagents/dataflows/interface.py` 与 HEAD 逐字节相同。

**变异合计**：有效 52 个，46 个变红，1 个按设计是绿的（夹具换回补固定数，单独），1 个不适用（容量 100 万只跑首条），4 个存活（都在读法，见发现第二条）。清单：容量类 9、夹具 10、线程 8、读法 17、provider 行为 8。

**文档与数字**

- 新文件 258、门禁 1138 与 2、相关 3 与 4016 与 2 与 26 条警告、拦下 28 与 64：`round4/` 里主会话、实现工、副本三套原始输出与我的重跑逐项相同。
- 变异 26 个、23 红、3 个按设计是绿的（T07、P11、P14）、`not as expected: 0`：`proto/mutations-r4.txt` 数出来相同。
- 237 变 258：`SENDING` 47 变 52、`NOT_SENDING` 33 变 40、`KNOWN_NOT_SEEN` 5 变 13、元测试 1，共 21。
- `round4/test-diff-r4-vs-r3.txt` 176 行；把它打到 `proto/…_r3b.py.txt`（`ff23fefa…`）上，得到的文件与第 4 轮字节逐字节相同；provider 与 `proto/cn_astock_provider_r3c.py.txt`、conftest 与 `proto/conftest_r3.py.txt` 指纹相同。
- `task.md` 第 15 至 17 节、TASKS.md 本卡两处、DEVLOG 本卡条目里能对原始输出核的数字都对上，没有发现主会话更正变异数之外的出入。

**三个视角**

- 实现者：diff 与派发说明一致，改动只在测试文件；三处文件头注释与代码相符。
- 用户操作（只读代码与既有用例，provider 字节与第 3 轮相同）：东财回 5xx 或断网时各 provider 方法一次就落失败文案，由路由降级，cn_astock 排在最后时用户拿到的就是失败文案；持续 429 或 403 时每个请求退避两次（2 秒、4 秒）后抛错，期间占一个名额；东财很慢时一个请求最坏三次超时加退避约 96 秒占着名额，超过 10 个并发时其余等名额，等待没有上限。
- 风控与数据真实性：下游探针没有把失败记成有数据的路径；夹具不再替模块改正容量；测试里没有把未查询或失败写成 0 的地方。

工作树：结束时（19:06）HEAD `0b1d94f6…`、暂存区（`git write-tree` 为 `f4cd940f…`，0 个暂存文件）、三个文件指纹、`git status --short` 22 行、4 条 stash、分支都与开始时（18:23）相同；18:23:30 之后仓库内没有任何文件被写（`find -newermt`，不含 `.git`）；两份 `session-archive-20261207-*.md` 的修改时间仍是 12 月 7 日。没有读 `.env` 与密钥，没有读数据库文件，没有运行 `proto/` 下的脚本。临时目录已删，没有残留的 `/tmp/ta-isolated.*` 与进程。完成于 19:07。

## 发现

- [P3] tests/test_upstream_1208_005_em_throttle.py:1150 — 第 4 轮把 `MAKES_A_TRANSPORT` 从子串改成精确集合（1150 行；1276 行“现造的传输层”因此只认 `imported_as` 与这个集合）之后，有一批第 3 轮读得到、这一轮读不到、又没有列进 `KNOWN_NOT_SEEN`（1579 至 1596 行）的写法，文件头 1128 行“已经发现读不到的都钉在下面”重新不成立：工厂式命名的现造传输层，以及 urllib3 的连接池构造（清单里只有 `HTTPConnectionPool` 的属性写法）；今天的 provider 不含这些写法，真实文件仍读出 10 处、与清单相同，所以记建议级；证据：副本内读法探针对第 3 轮字节（`ff23fefa…`）与第 4 轮字节各跑一遍，护栏生效、拦下 0 次，`self._session().get(url)`、`self.new_session().get(url)`、`self._client().get(url)`、`make_client().get(url)`、`self._http_client().get(url)`、`self._build_opener().open(url)` 第 3 轮各有一条、第 4 轮都是 `[]`；`urllib3.HTTPSConnectionPool('x').request('GET', url)` 第 3 轮 `[('fetch', 'request', None)]`、第 4 轮 `[]`；`from urllib3 import HTTPSConnectionPool as P` 第 3 轮两条、第 4 轮 `[]`；`from urllib3 import ConnectionPool as CP` 与按名导入的 `HTTPConnectionPool` 同样是有到无；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:1146 — 文件头写明的两处读法规则仍然没有正例钉住（既有规则，本轮把 `_names_a_transport` 重写进 `_last_word_names_it` 时没有补），删掉后整份文件照样全绿：`TRANSPORT_WORD` 里的 `client` 一词，与 `_way_of` 1267 行“任何对象被要求 `urlopen` 都算”的特判；另有三种自然写法两轮都读不到也没有列明，`redis.client.get('k')` 这类模块路径仍会记成请求；证据：变异 R10（`TRANSPORT_WORD` 去掉 `client`）`258 passed in 3.44s`、R09（`_names_a_transport` 改用 `SESSION_WORD`）`258 passed in 3.44s`，此时探针里 `self.http_client.get(url)` 由 `[('fetch', 'get', None)]` 变成 `[]`；变异 R13（删掉 `urlopen` 特判）`258 passed in 3.47s`，`x.urlopen(url)` 由 `[('fetch', 'urlopen', None)]` 变成 `[]`；`WAYS` 去掉 `head`、`put`、`delete`、`patch` 也是 `258 passed`（`requests.head(url)` 变 `[]`，枚举成员，一并记在这里）；未改动的字节上 `self._sessions[0].get(url)`、`(await get_session()).get(url)`、`from requests import api; api.get(url)` 的探针输出都是 `[]`，`redis.client.get('k')` 是 `[('read', 'get', None)]`；verified

## 未覆盖

- 全量没有重跑，干净 HEAD 的对照也没有重跑；主会话全量输出的数字只做了只读比对。
- 东财线上的真实行为没有实测（不联网）。
- 卡面与 DEVLOG 列的“没有做的”，核实后仍成立，认可不计发现：出厂信号量被发现不对之后其余用例全部跳过，且一次只报第一处、看不出是哪一次取用弄丢的；元测试依赖线程数回到原样；30 秒定时器只打断主线程；`KNOWN_NOT_SEEN` 是“读不到”的清单（其中“已列明”这半句，因发现第一条现在不完全成立）；数名额的用例钉住 10。
- 30 秒定时器在高负载、机器睡眠唤醒、xdist 下的表现没有实测。
- 生产库、`eval_results/`、`logs/`、`.env` 没有读，只从 `git status` 与修改时间两侧确认我运行期间没有被写。
- 相关回归汇总行里副本有 26 条警告、工作树没有，原因没有查明（我的副本运行有这 26 条）。
- 流程，我的判断：
  - 授权：孟 12-25 10:51 的“批”回的是一份以“特批再加一轮修复”为建议项的汇报，批这一项就得让卡离开 `blocked-human`，所以我判断它涵盖这一轮修复与这次复审；不涵盖 push、重启、线上代码处置、优先级，主会话也没有动这几项。`human_gate` 由 true 改回 false 凭的是同一句，属于上述含义的延伸，提请孟确认。
  - 线上后端与调度器仍在跑这份候选的 provider。四轮复审对 provider 的行为没有正确性发现，本轮我的抽查变异与下游探针也没有；要不要恢复或重启由孟定。
  - 本轮改动仍由主会话在副本里写、实现工只落盘，与规则「模型分工」的偏离已在 `TRACK-011` 记录，待孟定。
- 探针脚本与输出都在已删除的副本里，没有另存。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/task.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-R1-20261220-232507/reviewer-brief-r4.md`