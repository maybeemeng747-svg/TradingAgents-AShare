# 独立复审派发说明 r1 —— UPSTREAM-1208-005（东财请求统一节流；第 1 轮复审）

任务卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005`（P3，`human_gate：false`）。孟 2026-12-20 10:16 说“继续开发”，主会话领了这张卡（`dry-run` 里当时唯一可领的）。现在是本机时间 11:16（周日），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `docs/task_runs/UPSTREAM-1208-005-20261220-102421/proto/` 下的脚本只是主会话跑过的记录，**只读不运行**。

## 一、复审对象

相对 HEAD（`1b52baa`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`
- `tests/conftest.py`
- `tests/test_upstream_1208_005_em_throttle.py`（新文件，未跟踪）

三个文件的指纹见 `round1/target-sha256-r1c.txt`（provider `c3c8ee9b…`、conftest `79ad9296…`、新测试 `ccdd8f3d…`），范围指纹 `scope-before-review-r1.txt`（DIGEST `eb9b27d6…`）。

文档：`docs/TASKS.md`（本卡的状态行，以及“登记”里 2026-12-20 追加的范围说明）、`docs/DEVLOG.md`（本卡条目）、运行档案 `docs/task_runs/UPSTREAM-1208-005-20261220-102421/`（`task.md` 是主会话的自述，不是证据；`worker-brief-r1.md` 与 `round1/worker-return-r1*.txt` 是实现工的待核验声明；`round1/*-worker-r1*.txt`、`protected-*`、`scope-*` 是守卫快照；`proto/` 是主会话在副本里跑出来的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己用 `git status` 与 `git diff` 核实）：其它源文件、任何既有测试文件、`tradingagents/dataflows/interface.py`、`tradingagents/graph/`、`api/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`。

## 二、这一轮改了什么（主会话的说法；请你在代码里核实）

1. **`cn_astock_provider.py`**：
   - 新增 `_em_wait()`：读一次时钟；在 `_em_lock` 里取 `max(now, _em_next_at)` 作为本次开始时间，把 `_em_next_at` 推到“本次开始 + `_EM_MIN_INTERVAL`（1.0）+ `_em_uniform(*_EM_JITTER)`（0.1 到 0.5 的随机数）”；锁外睡到本次开始。相邻两次东财请求的开始时间因此至少相隔 1.1 秒、至多 1.5 秒；来得很晚的请求不等。
   - 新增 `_em_get(url, *, session=None, **kwargs)`：每次（含重试）先 `_em_wait()`，没有 `session` 就 `requests.get(url, **kwargs)`、有就 `session.get(url, **kwargs)`；响应的状态码（`getattr(response, "status_code", None)`）是 429 或 403 时，等 `_EM_BACKOFF_SECONDS`（2 秒、4 秒）里的下一个再试，最多两次；仍被拒就把最后一个响应原样返回；传输抛出的异常原样抛出、不重试。
   - 11 处东财调用各改一行走 `_em_get`：9 处 `requests.get`（`_eastmoney_datacenter`——龙虎榜、融资融券、回购都走它；`_fetch_kline_em`；`_eastmoney_stock_info`；`get_news`；`get_global_news` 的第二个源；`get_individual_fund_flow`；`get_board_fund_flow`；`get_zt_pool`；`get_hot_stocks`），2 处 `session.get`（`get_research_report`、`get_ratings`，改成 `_em_get(..., session=session, ...)`，`requests.Session()` 与请求头的写法没动）。
   - 4 处非东财 `requests.get`（`_fetch_kline_baidu` 百度股市通、`_sina_financial_report` 新浪、`get_global_news` 的第一个源财联社、`get_north_flow` 同花顺）、巨潮的 `requests.post`、腾讯的 urllib 一行没动。卡上写的“13 处 `requests.get(`”= 9 处东财 + 这 4 处。
   - 时钟、睡眠、抖动是模块级的三个名字：`_em_clock = time.monotonic`、`_em_sleep = time.sleep`、`_em_uniform = random.uniform`。
2. **`tests/conftest.py`**：末尾加 autouse 夹具 `_em_throttle_does_not_wait`——每个用例开始时把 `_em_sleep` 换成不睡的函数、把 `_em_next_at` 置 0。这个文件**不在卡面允许路径的字面里**（卡上写的是“对应测试”），主会话把它算作“对应测试”的一部分，理由写在卡上的“登记”里：不加的话既有 provider 测试文件一字不改却要真等（主会话在副本里量过：`test_data015_zt_pool.py` 一个文件 54 次等待共约 70 秒，门禁与冒烟共 15 个文件 103 次共约 134 秒；记录在 `proto/without-fixture-cost-proto.txt`）。
3. **新测试文件 29 条**（全部离线，传输层在 `requests.get` 处替换——既有 provider 测试用的就是这条缝）：替身时钟下的间隔与抖动范围（固定抖动 0.1/0.3/0.5 三行；60 次请求的真实 `random.uniform` 下每个间隔都落在 1.1 到 1.5 之间且确有变化；抖动取自 (0.1, 0.5)）；来得晚的请求不等；时钟不走时同一瞬间的三次请求拿到开始时间 0、1.3、2.6；分配开始时间时 `_em_lock` 处于持有状态；429 与 403 各退避一次后拿到正常响应；退避递增且用尽后原样返回最后一个响应；把退避缩到 0.5 秒时重试那一发仍等到自己的 1.3 秒槽位；200/404/500/503 不重试；没有状态码的响应对象原样返回；传输异常立刻抛出、不重试；会话路径由那个会话发送、同样排队、同样退避；关键字参数（含 `proxies`）原样透传；provider 自己的 `get_zt_pool` 与 `get_hot_stocks` 连着调第二次会等、`get_hot_stocks` 遇到 429 被问三次后仍报 `HOT_STOCKS_FAILED`；没有假时钟时入口不真睡（5 次调用 1 秒内完成——这一条钉的是 conftest 夹具还在）；用模块自带的 `time.monotonic`/`time.sleep`/`random.uniform`（收集测试文件时、conftest 动手之前记下的三个名字）把间隔缩到 0.2 秒，真的等了（两次间隔都不小于 0.1 秒、小于 5 秒）；AST 读源码：直连 `requests.get`/`session.get` 的调用恰好是那 4 处非东财的（连 URL 都对上），`_em_get` 的调用恰好是那 11 个东财函数各一处。
4. **没有做的**（主会话的处置，理由见 `task.md` 第 1、3 节；你核实后若不认同，就算发现）：
   - 复用 Keep-Alive 会话（参考做法里有）：既有 provider 测试打桩的是 `requests.get`（4 个文件）与 `requests.Session`（2 个文件），生产代码换成模块级共享会话这些桩就接不到请求；“既有 provider 测试不变”是卡的验收条件。
   - “封禁响应”只认状态码 429 与 403，不读响应体；东财封禁时实际回什么没有实测。
   - 被持续拒绝后的额外冷却、读 `Retry-After`、跨进程协调（后端与调度器是两个进程）。
   - `tradingagents/dataflows/providers/cn_eastmoney_financial_provider.py` 也直连东财（第 128 行），不在本卡范围（卡点名的是 `cn_astock_provider.py`）。
   - 锁在真实多线程下没有确定性的用例（只有上面两条），靠读代码。
   - 后端与调度器没有重启，线上的进程仍是改动前的代码。

## 三、你自己要重跑的门禁（全部带护栏）

把工作树（带着候选）复制到仓库外的临时目录，把护栏放进去：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
export PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc" \
       PYTHONPATH="$COPY/docs/task_runs/DATA-015-R1-20261217-044318/guard"
RUN=docs/task_runs/UPSTREAM-1208-005-20261220-102421
```

1. `bash scripts/isolated_pytest.sh tests/test_upstream_1208_005_em_throttle.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：29 passed，拦下 0 次）
2. 卡的门禁，15 个文件：`xargs bash scripts/isolated_pytest.sh -q --no-header -p no:cacheprovider -p nonet_plugin -rf < "$RUN/gate-files.txt"`（主会话：829 passed, 2 skipped，拦下 28 次）
3. 相关回归，58 个文件：`xargs bash scripts/isolated_pytest.sh -q --no-header -p no:cacheprovider -p nonet_plugin -rf < "$RUN/related-files.txt"`（主会话：2 failed, 3064 passed, 2 skipped，拦下 63 次；两条失败在 HEAD 上就红：`tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`）
4. `git diff --check`（在工作树里只读执行即可）
5. 三个文件各自 `python -m py_compile`（产物放临时目录）

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。主会话的全量对照（`proto/full-candidate-proto.txt`、`proto/full-base-proto.txt`，两层断网）只在第 1 轮原型上跑过（比最终候选少一条用例，注释与夹具 docstring 的措辞不同）：候选 `23 failed, 15799 passed, 21 skipped`、干净 HEAD `23 failed, 15771 passed, 21 skipped`，失败集合逐条相同，都拦下 643 次。你要不要自己再跑一遍全量由你定；要跑就照 `proto/full_proto.sh.txt` 的做法在副本里加 `sandbox-exec` 禁网，并避开 14:00 到 18:00。

## 四、必须做的检查

1. **统一入口是否完整、有没有误伤**：自己盘点 provider 里的每一处传输调用（`requests.get`、`requests.post`、`requests.Session`、`urllib`），东财的是否都经 `_em_get`，非东财的是否都没被动到；AST 用例的三张清单（`DIRECT_GETS`、`ENTRY_CALLS`）与你的盘点是否一致；新测试的 AST 读法有没有漏得掉的写法（比如 `getattr(requests, "get")(...)`、别名导入、`requests.request(...)`）。
2. **节流语义**：间隔与抖动的算法是否真如 docstring 所说；开始时间在锁里分配、在锁外等待，多线程下有没有会让两次请求挤到一起的路径（读代码推演：两个线程同时读时钟、同时进锁、一个在睡一个在发请求）；`_em_next_at` 初值 0.0 在刚开机、`time.monotonic()` 还小于 1.5 的进程里会怎样；锁有没有可能被持有着去睡或去发请求。
3. **退避语义**：429/403 的重试次数、等待时长、重试是否也排队、异常不重试、响应原样返回——“返回内容契约”是否真的没变（同一个响应对象流到调用方，只是更晚）；既有调用方拿到 429 的响应时各自怎么处理（有没有谁会把 429 的响应体当成数据）；403 的其它来源（比如 WAF 拦 UA）被当成封禁来退避，后果是什么。
4. **conftest 夹具**：范围（卡面没列这个文件，已在卡上登记，你是否认可这种处置）；它对整套测试的影响——导入 provider 的副作用、`raising` 行为（名字改了会怎样）、有没有测试本来依赖真实睡眠；它会不会掩盖真实睡眠路径的缺陷（第 29 条用例能不能堵住）；`_em_next_at` 每个用例置 0 是否必要。
5. **既有 provider 测试不变**：`git status` 里没有任何既有测试文件被改；6 个打桩 `requests.get`/`requests.Session` 的文件，桩现在还接得到请求吗（逐个看）。
6. **用例是否空转**：每个新增用例，各删掉它钉住的那行代码，确认变红。主会话做过 19 个变异（`proto/mutation-r1c.txt`：去掉锁、抖动范围改窄、间隔减半、不重试、只认 429、一处改回直连、丢 `proxies`、重试不排队、下一次开始时间按当前时钟算、异常也重试、严格读状态码、无视会话、抖动写死、去掉 `global`、退避顺序颠倒、第一次也睡 0 秒、睡眠或抖动出厂就接错函数、去掉夹具），全部变红；你至少自己挑八个重做，并想几个主会话没想到的。
7. **时序用例的稳定性**：`test_the_module_waits_on_the_clock_and_sleep_it_ships_with`（下限 0.1 秒、上限 5 秒）与 `test_without_a_clock_the_entry_does_not_sleep_for_real`（上限 1 秒），在机器忙时会不会假红或假绿；`test_every_gap_falls_between_1_1_and_1_5_seconds` 用真实随机数，会不会偶发不过。
8. **对线上的影响**（读 `tradingagents/graph/data_collector.py` 与 `tradingagents/dataflows/live_smoke.py` 核实主会话的说法）：取数线程池默认 16 个工作线程排在一条队上，整轮预算是每个数据源 300 秒；Tushare 不可用、集中走东财时一轮取数要多等多久，会不会把别的数据源挤到超时；被持续拒绝时的最坏耗时（每次约 6.3 秒 × 请求数）；强制龙虎榜查询的等待；冒烟清单的 `latency_ms` 与 `_check_rate_limit`；后端与调度器两个进程各算各的。
9. **离线性与数字**：新文件拦下 0 次；卡的门禁 28 次；相关 58 个文件 63 次；候选新增或改动的用例有任何一次外连尝试，就算发现。
10. **文档与事实**：`task.md`、TASKS.md 本卡的“登记”、DEVLOG 本卡条目里的说法与数字，能不能从原始输出（`proto/*`、`round1/*`）与代码对上；`git diff -- docs/TASKS.md docs/DEVLOG.md` 里实际有什么，与本说明第一节说的是否一致；有没有把没实测的事写成事实（尤其“封禁响应”“东财的限流阈值”“社区实测封禁阈值”）。
11. **既有约束**：没有调用模型；`.zcode/rules/` 没有改；prompts 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰。
12. 三个视角再走一遍：实现者（边界、并发、异常）；用户操作（Tushare 可用与不可用；盘中做分析等多久；定时任务与手动分析同时跑；显式指定过去交易日）；风控与数据真实性（被限流时的失败文案是否如实；被拒绝的响应会不会被当成数据；慢了之后超时的数据源是否仍然明确报失败而不是静默缺数据）。
13. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，落实到每一条命令**：所有 pytest 命令带 `-p nonet_plugin`；探针里先把 `requests.get` 替换成假的，或者用同一个护栏并先断言它已生效，不依赖 `sitecustomize`；护栏不要放行任何地址（本机代理就在 127.0.0.1:7897 上）。不要跑 `curl`、`scripts/run_live_smoke.py`、运行档案 `proto/` 下的任何脚本；不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里，跑完删掉；仓库是 editable 安装（命名空间包，没有 `__init__.py`；在副本根目录下用 `python -m pytest` 时副本的路径排在前面，但命名空间包会把真仓库的路径并进来，请在副本里断言 `tradingagents.dataflows.providers.cn_astock_provider.__file__` 落在副本内）；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。
- 在仓库工作树里不要跑任何测试。不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。
- 预期数字差一个都要原样报告；但先确认自己的副本、护栏与命令与上面一致，再下结论。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 第二节第 4 条列的“没有做的”事项，核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-20 上午，本机时间 11:16，不在每天 14:00 到 18:00 的时段内；如果你到 13:30 还没做完，停在安全点，把做到哪一步写清楚交回来，不要跨进 14:00。孟本人在主会话里与这张卡有关的话只有 2026-12-20 10:16 的“继续开发”；领卡、派实现工与这一轮复审都是规则里的既定步骤，孟没有再说别的，是否算数由你自己判断。
