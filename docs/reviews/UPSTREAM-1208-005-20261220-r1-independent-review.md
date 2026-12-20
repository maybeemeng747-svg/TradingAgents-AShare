FAIL

## 门禁

全部在 `mktemp -d` 的仓库外副本里跑，按派发说明第三节的配方复制工作树（带候选）。副本里三个文件的 sha256 与 `round1/target-sha256-r1c.txt` 一致（provider `c3c8ee9b…`、conftest `79ad9296…`、新测试 `ccdd8f3d…`），范围指纹 DIGEST `eb9b27d6…`，HEAD `1b52baa`，暂存区为空。每次运行输出里都有 `TA_NONET_GUARD: effective` 那一行；探针启动时先断言 `cn_astock_provider.__file__` 落在副本内（第一次探针被这条断言拦下：脚本放在子目录时包解析到了真仓库，断言失败、探针未执行，把副本根加到 `PYTHONPATH` 首位后重跑）。

| 命令（副本内，均经 `scripts/isolated_pytest.sh … -q --no-header -p no:cacheprovider -p nonet_plugin`） | 退出码 | 输出最后一行 |
| --- | --- | --- |
| 新文件 `tests/test_upstream_1208_005_em_throttle.py` | 0 | `29 passed in 3.68s`，`TA_NONET_GUARD: blocked attempts = 0` |
| 卡的门禁，`xargs … -rf < gate-files.txt`（15 个文件） | 0 | `829 passed, 2 skipped in 41.64s`，`blocked attempts = 28` |
| 相关回归，`xargs … -rf < related-files.txt`（58 个文件） | 1 | `2 failed, 3064 passed, 2 skipped, 12 warnings in 100.57s`，`blocked attempts = 63` |
| 干净 HEAD（`git archive HEAD` 导出）只跑那两个失败文件 | 1 | `2 failed, 183 passed in 10.26s`，`blocked attempts = 0` |
| 全量，最终候选，两层断网（`nonet_plugin` 加 `sandbox-exec` 禁网，沙箱自检得 `PermissionError`） | 1 | `23 failed, 15800 passed, 21 skipped, 238 warnings in 422.76s`，`blocked attempts = 643` |
| 全量，干净 HEAD 导出，同上 | 1 | `23 failed, 15771 passed, 21 skipped, 238 warnings in 424.40s`，`blocked attempts = 643` |
| `git diff --check`（工作树，只读） | 0 | 无输出 |
| `python -m py_compile` 三个文件（副本内，产物进临时前缀） | 0 | 三个文件各自 `exit=0` |
| `scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（副本内） | 0 | Blocking problems 与 Metadata-invalid 两节为空 |
| `scripts/subagent_guard.py protected`（工作树，只读）对比 `protected-before-review-r1.txt` | 0 | `diff` 无输出，25 行逐行相同 |

- 相关回归的两条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，根因是子进程 `FileNotFoundError: No such file or directory: 'python'`（PATH 里没有 `python`）；干净 HEAD 导出上同样红、同样原因，与本卡无关。
- 全量的 23 条失败与主会话 `proto/full-candidate-proto.failed.txt` 逐条相同，也与我自己跑的干净 HEAD 逐条相同；没有一条涉及本卡文件。候选的 15800 等于干净 HEAD 的 15771 加新文件 29 条，比主会话原型数字多 1 正是第 1b 轮补的那条用例；拦下次数 643 相同，候选没有新增外连尝试。
- 仓库工作树里没有跑任何测试；结束时 `git status`、HEAD、三个文件指纹与开始时相同，三份临时副本已删除。

数字核对（派发说明与卡、DEVLOG、task.md 里的说法对我自己量到的）：

- 新文件 29、拦下 0；门禁 829 与 2、拦下 28；相关 2 与 3064 与 2、拦下 63；全量候选 23 与 15800 与 21、基线 23 与 15771 与 21、都是 643。以上全部复现。
- 不加夹具的等待成本：把副本的 conftest 换成 HEAD 原件、用一致推进的假时钟累计，`test_data015_zt_pool.py` 是 54 次共 70.2 秒，与记录完全一致；15 个文件我量到 108 次共 140.4 秒，记录写 103 次共 133.9 秒（那是 28 条原型时的数字）。卡上“约 134 秒”对最终候选少算约 6 秒，量级不变。（我第一次用真实时钟加假睡去量，得到 1623 秒，那是量法不对，已作废。）
- 冒烟清单端点间固定间隔 0.5 秒小于节流间隔，`latency_ms` 确实会包含排队等待且没有阈值；`_check_rate_limit` 测的是原来的 `_rate_limit`，与新节流无关。这一条说法属实。
- 被持续拒绝且拒绝体不是 JSON 时，一次调用 3 个请求、真实耗时 6.02 秒后报失败，“多等约 6 秒”属实。

其它我自己做的检查（不构成发现，供主会话核对）：

- 统一入口：我逐行盘点 provider，11 处东财调用都经 `_em_get`（9 处 `requests.get`、2 处 `session.get`），4 处非东财 `requests.get`、巨潮 `requests.post`、腾讯的 urllib 一行没动。
- 变异：我自己做了 24 个，每个都断言替换恰好发生一次。被杀 17 个（首发不排队、退避不递增、只重试一次、抖动下界改 0、间隔减半、抖动上限改 0.8、返回第一个被拒响应、开始时间无视时钟、退避改走节流器、数据中心改回直连、研报改回 `session.get`、多退避一次、没有状态码当成 429、会话分支颠倒、抖动移到锁外、`_em_next_at` 在锁外写、退避直接用 `time.sleep`）；存活 7 个，其中 6 个是 AST 绕过写法、1 个是持锁睡眠，见下面发现；另有 1 个是我写成了等价变异，不算。
- 时序用例：安静重复 8 次、16 个忙循环压力下重复 4 次，每次都是 29 passed；真实时钟那条稳定在 0.40 秒，下限 0.1 秒、上限 5 秒，余量充足。`random.uniform` 那条的取值范围在数学上不会越界，保留 6 位小数后 59 个间隔全相同的概率可以忽略。
- conftest 夹具的范围处置我认可：不加它，既有 provider 测试要么真等（约 140 秒）要么得改既有文件，而“既有 provider 测试不变”是验收条件；已在卡上登记报孟知悉。它的导入链是纯导入（akshare 是函数内延迟导入，注册表不在这里构建）；名字不存在时 `monkeypatch.setattr` 默认会抛错，整套会立刻红。去掉 `_em_next_at` 置 0 那一行后，新文件加 8 个既有 provider 测试文件仍 593 passed，所以它不改变可观察行为，属防御性代码，无害。去掉睡眠替换只红 1 条（`test_without_a_clock_the_entry_does_not_sleep_for_real`，用时变成 6.69 秒）。
- 既有测试：没有任何已跟踪的测试文件被改；6 个打桩 `requests.get` 的文件与 2 个打桩 `requests.Session` 的文件，桩替换的都是 `_em_get` 内部走的那两个名字，请求仍接得到。
- `_em_next_at` 初值 0.0 在 `time.monotonic()` 很小的进程里无害（`max(now, 0.0)` 就是 `now`）。

## 发现

- [P2] tradingagents/dataflows/providers/cn_astock_provider.py:116-119 — 退避用尽后把入口自己已判定为 429 或 403 的响应原样交给不看状态码的调用方，拒绝体若是合法 JSON 就被写成“正常无数据”；证据：桩恒回 403 且 `json()` 返回 `{"code":403,"message":"forbidden"}`，候选上 `get_research_report`、`get_ratings`、`get_hot_stocks`、`get_margin_trading`、`get_buybacks` 各 3 次请求后分别返回 `REPORT_NORMAL_NO_DATA: 该股无券商研报`、`RATINGS_NORMAL_NO_DATA`、`HOT_STOCKS_NORMAL_NO_DATA: …（非交易日或盘后未更新）`、`MARGIN_NORMAL_NO_DATA`、`BUYBACK_NORMAL_NO_DATA`，只有 `get_zt_pool` 返回 `ZT_POOL_FAILED`；同一探针在干净 HEAD 导出上各 1 次请求、同样的文案，说明这是既有路径，本卡没有引入也没有改变它；拒绝体不是 JSON 时才是失败文案（恒 403 的 HTML 体：3 次请求 6.02 秒后 `HOT_STOCKS_FAILED`）；`docs/DEVLOG.md:13` 写的“被持续拒绝时……结果与改动前一样是失败文案”只对后一种成立；`tests/test_upstream_1208_005_em_throttle.py:305-306` 那条用例只用非 JSON 拒绝体（`refused.json.side_effect = ValueError`），用例名却写 reported as before；verified
- [P2] tradingagents/dataflows/providers/cn_astock_provider.py:101-102 — `_em_wait` 睡醒后不复查时钟与间隔就发请求，多线程下 91-92 行 docstring 与 74-75 行注释声称的“相邻开始至少相隔 1.1 秒、无论多少线程”不成立，卡、DEVLOG、task.md 都没有写这条边界；证据：真实线程加真实睡眠的三个探针——间隔 1.1 秒、抖动 0、8 线程各 2 次，量到最小间隔 1.0902 秒；线程 A 拿到 0.0 秒的槽位后、发出前被卡 1.15 秒，线程 B 拿到 1.3 秒的槽位，两次实际发送只隔 150 毫秒；6 个线程的槽位相隔 0.2 秒，时钟一次跳 10 秒让等待提前结束（休眠唤醒的形态），6 个请求在 8.8 毫秒内全部发出；verified
- [P2] tests/test_upstream_1208_005_em_throttle.py:421-424 — AST 读法只认 `requests.get` 与 `session.get` 这一种直连写法，验收条件“所有东财 HTTP 调用经统一入口”的防回归用例有六种放行路径，而文件头 1-2 行与用例名写的是 every Eastmoney request goes through the entry；证据：六个变异各自加一处东财直连后新文件仍 29 passed——新增函数用 `getattr(requests, "get")(url, …)`、`urllib.request.urlopen(url, …)`（腾讯那一处就是这个文件里现成的写法）、`from requests import get`、`requests.request("GET", url, …)`、`requests.Session().get(url, …)`，以及在已列出的 `get_hot_stocks` 里插入一行 `getattr(requests, "get")(url, …)`；把 11 处里任一处改回 `requests.get` 或 `session.get` 则三条 AST 用例变红（我试了数据中心与研报两处）；当前代码本身完整，我盘点 11 处东财调用都经入口；verified
- [P3] tests/test_upstream_1208_005_em_throttle.py:158-171 — “睡眠在锁外”没有任何用例钉住；证据：把 provider 102 行的 `_em_sleep(start - now)` 缩进进 `with _em_lock:` 块（持锁睡）后新文件仍 29 passed，165 行只在 `_em_uniform` 里看锁的状态；抖动移到锁外、`_em_next_at` 在锁外写这两个变异各红 1 条；当前实现确实不在锁内睡（探针：3 次 `_em_wait` 加一次 429 用尽的 `_em_get` 共 7 次睡眠期间 `_em_lock.locked()` 均为 False）；verified
- [P3] docs/DEVLOG.md:13 — “整轮预算是每个数据源 300 秒”与代码不符；证据：`tradingagents/graph/data_collector.py:70-74` 写明 `FETCH_ALL_TIMEOUT` 是 "Hard cap for one whole fetch round"，`_run_bounded_fetch` 的 726-728 行对所有 future 用同一个 deadline；task.md 39 行与派发说明同句；“远低于预算”的结论不受影响；verified
- [P3] docs/TASKS.md:681 — “登记”第 (2) 条写“既有 provider 测试打桩的是 `requests.get`（4 个文件）”，实际是 6 个；证据：已跟踪测试文件里对 `requests.get` 做 patch 或 monkeypatch 且目标是 cn_astock_provider 的有 `tests/test_cn_astock_provider.py`、`tests/test_data015_zt_pool.py`、`tests/test_data016_hot_stocks.py`、`tests/test_data_p0_603629.py`、`tests/test_data_p0_fund_route.py`、`tests/test_upstream1208_002_providers.py`（task.md 13 行与 91 行同）；`requests.Session` 2 个文件的数字对；“换成共享会话桩就接不到请求”的结论不变；verified

## 未覆盖

- 线上实际行为：后端与调度器没有重启，线上进程仍是改动前的代码；我没有也不该重启。真实东财的拒绝体是 JSON 还是 HTML 没有实测（不联网），第一条发现现实里会不会触发取决于它。
- 持续被拒后没有全局冷却：一个线程退避时，其它线程仍按 1.3 秒一个继续请求。这是主会话声明过的“没有做的”，我核实成立；被持续拒绝时 16 个线程共 48 个请求（探针：48 次，符合每个 3 次）。
- 并发数没有上限，主会话的“没有做的”里没有列这一条：入口只限开始速率，东财响应接近超时时在途请求可以到 11 到 16 个（超时 15 到 30 秒除以间隔 1.1 秒，线程池 16），高于卡面引用的“并发 10”。只读了代码，没有实测。
- 跨进程：后端与调度器各排一条队，合计约每 0.65 秒一个请求，低于卡面引用的每秒 5 次。只读了代码。
- 被遗弃的取数线程与下一轮：整轮超时后仍在东财入口里排队的线程最多再占 48 个槽位（约 62 秒），下一轮的东财请求排在它们后面；强制龙虎榜查询用的是整轮剩余预算。只读了 `data_collector.py`，没有实测。
- `tradingagents/dataflows/providers/cn_eastmoney_financial_provider.py` 也直连东财，不在卡面点名的范围，没有审。
- 复用 Keep-Alive 会话不做：认可。既有测试打桩的就是 `requests.get` 与 `requests.Session`，换成共享会话这些桩接不到请求。
- 真实多线程下仓库里没有确定性用例；我的线程探针是手工的、参数缩小的，不是可入库的测试。
- 全量 23 条失败我只确认了集合与干净 HEAD 逐条相同、没有一条涉及本卡文件，没有逐条追根因。
- 探针的临时脚本与输出都放在已删除的副本里，没有另存；发现里的数字是运行时记下的。

涉及的文件（绝对路径）：

- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py`
- `/Users/maybee/TradingAgents-AShare/tests/test_upstream_1208_005_em_throttle.py`
- `/Users/maybee/TradingAgents-AShare/tests/conftest.py`
- `/Users/maybee/TradingAgents-AShare/docs/TASKS.md`
- `/Users/maybee/TradingAgents-AShare/docs/DEVLOG.md`
- `/Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-005-20261220-102421/task.md`
- `/Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py`
- `/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/live_smoke.py`

完成于本机 11:53，在 13:30 的安全点之前，全程不在 14:00 到 18:00。