# 独立复审派发说明 r1 —— UPSTREAM-1208-005-R1（第 1 轮复审）

第 1 轮复审。主会话 2026-12-20 23:25 领卡；候选在仓库外副本上做完、由实现工原样落到工作树（测试文件里一句 docstring 的数字是第 1c 轮补正的），主会话核验后才派出这一轮。

现在是本机时间 00:47（2026-12-21，周一凌晨），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（其中有的会改文件）。

## 一、复审对象

相对 HEAD（`4b51f23`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`54f22713…`）：只有 `# ── Eastmoney pacing ──` 到 `# ── Ticker normalization ──` 之间的一块（`git diff --numstat` 53 增 13 减）。
- `tests/test_upstream_1208_005_em_throttle.py`（`0543774a…`；597 增 68 减；用例从 84 条变 204 条）。
- `tests/conftest.py`（`0ae4788c…`；4 增 3 减，只是 `_em_throttle_does_not_wait` 夹具 docstring 里的一句话，夹具逻辑不动）。

三个文件的指纹见 `round1/target-sha256-r1c.txt`，范围指纹 `scope-before-review-r1.txt`（DIGEST `c80b2847…`）。实现工落盘后主会话核验过（`task.md` 第 5 至 7 节）：三个文件与副本上跑过全量对照的候选只差测试文件里那一句 docstring，主会话在工作树里重跑的数字与下面第三节相同。

文档：`docs/TASKS.md`（本卡的“优先级”“实现要点”“验收方式”“允许修改”“代码标注要求”与状态行）、`docs/DEVLOG.md`（本卡条目）、运行档案（`task.md` 第 1 至 7 节是主会话的自述，不是证据；`worker-brief-r1.md`、`round1/worker-return-r1a.txt`、`r1b`、`r1c` 是实现工的待核验声明；`round1/*`、`scope-*`、`protected-*`、`gate-files.txt`、`related-files.txt` 是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：其它任何源文件或测试文件、`api/`、`scheduler/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/interface.py` 等 `UPSTREAM-1208-005-R2` 动过的文件。

## 二、这张卡改了什么（主会话的说法；请你在代码里核实）

卡是 `UPSTREAM-1208-005` 第 2 轮独立复审（报告 `docs/reviews/UPSTREAM-1208-005-20261220-r2-independent-review.md`）留下的七条要改代码或测试的建议级。卡面上“实现要点”是领卡时写的范围说明，有几处与卡上原先的“（拟）”稿不同，都是主会话定的、写着报孟知悉。

1. **其它错误状态码**（`_em_get`）：状态码不是 `int` 或小于 400 的原样交回；不在 `_EM_LIMITED_STATUS`（429、403）里的大于等于 400 的状态码第一次就抛 `requests.HTTPError`（文案 `Eastmoney answered {状态码}: {url}`，响应挂在异常上），不重试；429 与 403 照旧退避两次后抛。只认 `int` 是为了不动既有 provider 测试的替身（没设 `status_code` 的 `MagicMock`）。主会话在干净 HEAD 的副本上实测（`proto/probe-error-statuses.txt`）：改前 404、500、502、503 配 JSON 体时 12 个走东财的 provider 方法里 10 个落无数据文案；改后全部落失败文案。没有给 5xx 重试。
2. **在途上限**：`_em_slots = threading.Semaphore(_EM_MAX_IN_FLIGHT)`，上限 10；`_em_get` 整个函数体包在 `with _em_slots:` 里——先取名额、再排节流、发请求，退避期间也占着名额。主会话的说法是反过来写（先排节流再取名额）会让拿到放行时刻的线程卡在名额上、等有请求返回时一起发出，节流的间隔就不成立；仓库外副本上的真实线程探针（`proto/probe-threads.txt`）是候选最小间隔 50.0 毫秒、那个变异 36 至 37 毫秒。
3. **空转防护**（`_em_wait`）：睡醒后时钟没有往前走算一次“没动”，时钟走了就清零，连续 `_EM_MAX_STALLED_SLEEPS`（1000）次没动就抛 `RuntimeError`。没有增加时钟读取次数。
4. **AST 读法**（只在测试文件里）：传输层按整词认（根名字是 HTTP 库或它的改名导入，或对象名链上任何一个名字以 `session`、`opener`、`client` 结尾）；构造器名字多认 `Connection`；`getattr(obj, "get")(...)` 只在第一个参数是传输层时才算；**AKShare 调用一律算“入口之外的请求”**（卡上拟稿是“维护一张已知东财接口的清单”，主会话改成了默认都列）；把传输方法作为值引用（`functools.partial(requests.get)`、赋值再调、`__call__`）也记一条；仍不认的四种写法列成 `KNOWN_NOT_SEEN` 并有用例钉住。`OUTSIDE_THE_ENTRY` 从 8 处变 9 处（多了 `ak.stock_profile_cninfo`）。
5. **用例**：新增时钟不动的 8 条、在途的 11 条、其它错误状态码的若干条、`get_fundamentals` 在东财持续拒绝与 503 下落回错误列表的 2 条（腾讯与巨潮两路打桩成不可用）；这组 provider 方法用例里把 `_rate_limit` 打桩掉（它按“同一端点 0.2 秒内再问”睡真时钟）。
6. **文档**：`_em_wait` 的 docstring 写明没有排队、等待时长有方差；测试文件头改成 conftest 虚拟时钟的真实描述；conftest 夹具 docstring 的一句改准。
7. **没有做的**（写在卡、DEVLOG 与 `task.md`）：5xx 不重试；被持续拒绝后没有全局冷却、不读 `Retry-After`、跨进程各算各的；先来先服务不做（孟定）；AST 读法仍不防故意绕过；复用 Keep-Alive 会话不做；`cn_eastmoney_financial_provider.py` 不在范围；后端与调度器没有重启。

## 三、你自己要重跑的门禁（全部带护栏）

配方：`rsync` 工作树到 `mktemp -d` 的副本（排除 `.git`、`.venv`、`node_modules`、`*.db`、`*.db-wal`、`*.db-shm`、`.env`、`.env.*`、`logs`、`var/db_backups`、`__pycache__`、`.opencode`、`.codegraph`、`.pytest_cache`），`PYTHON` 指向仓库的 `.venv/bin/python`，`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在**副本根目录下**运行，第一步断言 `tradingagents.dataflows.providers.cn_astock_provider` 的 `__file__` 落在副本内。

1. 测试文件本身（主会话在工作树与副本上都是：204 passed，拦下 0 次）。
2. 卡的门禁，清单 `gate-files.txt`（16 个文件）：候选 `1084 passed, 2 skipped`，拦下 28 次；干净 HEAD 导出的副本 `964 passed, 2 skipped`，拦下 28 次。
3. 相关回归，清单 `related-files.txt`（81 个文件，不含测试文件本身）：候选与干净 HEAD 各 `3 failed, 4016 passed, 2 skipped`，拦下 64 次；三条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`、`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`。
4. `git diff --check`（工作树，只读）；三个文件各自 `python -m py_compile`；`scripts/task_dependency_resolver.py dry-run` 在 `docs/TASKS.md` 的临时副本上跑。
5. 全量（两层断网，做法见 `proto/full_proto.sh.txt`）：主会话跑了两趟候选，都在测试文件最后一句 docstring 更正（第 1c 轮）之前的字节上。
   - 副本不带 `.venv`、用 `PYTHON` 指定解释器（与之前几张卡的全量同一环境）：候选 `23 failed, 16055 passed, 21 skipped`，拦下 647 次（`proto/full-candidate.txt`），失败清单与干净 HEAD 的两次全量（`docs/task_runs/UPSTREAM-1208-005-R2-20261220-204023/proto/full-candidate-r2-run2.txt`、`full-clean.txt`，都是 `23 failed, 15935 passed, 21 skipped`、拦下 643 次，代码与 HEAD `4b51f23` 相同）逐条相同，passed 恰好多 120。
   - 副本带指向仓库 `.venv` 的符号链接：候选 `21 failed, 16057 passed, 21 skipped`，拦下 643 次（`proto/full-candidate-run1-venvlink.txt`）；同一时段、同一环境的干净 HEAD `21 failed, 15937 passed, 21 skipped`，拦下 647 次（`proto/full-clean-venvlink.txt`）；失败清单逐条相同，passed 恰好多 120。
   - 两种环境只差两条 `tests/test_auto005_db_hygiene_preflight.py::TestPreflightAcceptance::test_preflight_db_hygiene_section_status[clean]` 与 `[polluted]`：它们在临时仓库里跑 `scripts/preflight_check.sh --skip-tests`，测试会把副本的 `.venv` 链接进临时仓库，巡检脚本据此激活 venv；副本没有 `.venv` 时落到系统 `python3`（3.9.6，没有依赖），检查不出结果，两条用例失败。这是既有的环境依赖，与本卡无关；你自己跑全量时看到 21 还是 23 取决于副本里有没有 `.venv`。
   - 被拦下的外连尝试在 643 与 647 之间逐次波动，候选与干净 HEAD 都各出现过两个值；新文件、门禁、相关三批的拦截数与干净 HEAD 逐次相同。
   - 全量要不要自己跑由你定；要跑就避开次日 14:00 到 18:00。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏不放行回环地址，不依赖 `sitecustomize`。每条命令里都写上 `PYTHONPATH=…`（不要靠 `export`：Bash 工具的两次调用之间不保留环境变量）。

## 四、必须做的检查

1. **上一张卡第 2 轮复审的九条建议级是否收口**：逐条对应第二节的 1 至 6，用你自己的探针重做，报出现在还成不成立。上一张卡复审员用过的三个变异尤其要重做：把 `wait <= 0` 改成 `< 0`（当时新测试文件挂死 45 秒被杀）；把 conftest 夹具的睡眠换成不推进假时钟的空函数（同上挂死）；把 `get_fundamentals` 东财分支的 `except Exception` 改成 `except ValueError`（当时新文件仍全绿）。主会话的结果在 `proto/mutations-proto.txt` 的 M13 至 M15。
2. **新引入的风险**，尤其：
   - 在途上限：名额与节流的先后、退避期间占着名额的后果（持续 403 时 16 个线程的吞吐、整轮 300 秒预算下被遗弃的取数线程占名额）、有没有死锁或饿死的可能；`threading.Semaphore` 不是先来先服务；名额是不是在任何收场都归还。
   - 其它错误状态码：逐个方法看调用方对响应的处理——有没有哪条线上正常路径会收到大于等于 400 且以前靠“原样交回”才能工作的；`isinstance(status, int)` 之外的情形（`numpy.int64`、字符串、`None`、`bool`）；3xx；新文案 `Eastmoney answered 500: …` 经各方法的 `except Exception` 落回失败文案后，下游（R2 登记的清单、`interface._is_failure_result`、`data_collector._infer_source_status`、`source_freshness_report` 的限流模式、`health_check`）会不会把它误判成限流或无数据。
   - 空转防护：1000 这个数在真时钟下会不会误报（时钟回拨、睡眠被信号打断、粒度粗的时钟）；conftest 夹具的假时钟是闭包里的列表、不是线程安全的，别的测试文件里有多线程走 provider 的用例时，`now > slept_from` 这个比较会不会误报；计数清零的条件对不对。
   - AST 读法：把所有 AKShare 调用默认算请求会不会误伤以后的正常改动；结尾匹配还有哪些误报（名字以 `client`、`session` 结尾但不是 HTTP 传输层的对象）；“被点名的传输方法”这条规则有没有把正常代码算进去（`sort(key=headers.get)` 之类）；`MODULE_PATHS` 这个例外；`KNOWN_NOT_SEEN` 列的四条是否属实；读法对 provider 真实文件的结果与 `OUTSIDE_THE_ENTRY`、`ENTRY_CALLS` 是否逐条成立。
   - 用例本身：在途用例里 0.3 秒的否定断言在负载下会不会假通过；`test_the_clock_and_sleep_the_module_ships_with_do_move` 与 `TestTheRealClock` 的真等待；`get_fundamentals` 那两条用例对腾讯、巨潮两路的打桩是否完整（`_tencent_quote`、`_cninfo_profile` 之外它还会碰什么），有没有打到网络的可能。
3. **变异**：主会话做了 44 个（`proto/mutate.py.txt`，结果 `proto/mutations-proto.txt`；其中一次因为副本没有 `.venv`、隔离脚本找不到解释器而整轮作废，文件留在 `proto/mutations-proto-INVALID-no-venv.txt`）。你自己至少重做十个（含第四节的第 1 条那三个），并找主会话没想到的——例如：名额上限改成 100；`status < 400` 改成 `status < 500`；`_EM_MAX_STALLED_SLEEPS` 改成 3；`TRANSPORT_WORD` 改回子串匹配；`_akshare_call` 恒返回 `None`；`named_transport_method` 恒返回 `False`；conftest 夹具整个去掉。
4. **文档与事实**：`task.md` 第 1 至 7 节、TASKS.md 本卡的几行、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上；有没有把没实测的事写成事实的地方（例如 provider 注释里关于“无数据是 200 加空结果”的那句，主会话没有联网实测东财，只是读了调用方的代码，注释写的是“调用方认得的‘无数据’应答都是 200 加空结果”；`_em_get` docstring 里“反过来写节流会散掉”只有副本上的探针，没有线上实测）。
5. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
6. **三个视角**再走一遍：实现者；用户操作（东财回 5xx、断网、持续限流时做一次分析，用户在证据快照、数据源新鲜度页、健康检查报告里各看到什么；东财很慢时一轮分析要等多久）；风控与数据真实性（还有没有哪条路径把失败记成有数据；有没有哪条路径把正常数据记成失败；在途上限会不会让某一路取数超时而整轮被拖垮）。
7. **流程上的一处失误**请知悉并自行判断影响：实现工第一次落盘后按说明停下，因为主会话在它运行期间往工作树里写了 `docs/DEVLOG.md`（本卡条目），打破了说明给它的预期；主会话核对后更正预期让它继续。`task.md` 第 5 节记了这件事。另外主会话一度以为干净副本没有 `.venv`、把一趟全量的环境说错了，已在 `task.md` 第 7 节更正。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件。结束时核对 HEAD、暂存区、三个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。第二节第 7 条与第四节第 1 条列的“没有做”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-21 00:47（周一凌晨），不在每天 14:00 到 18:00 的时段内；如果到 01:45 还没做完，停在安全点，把做到哪一步写清楚交回来；不要把任何会跨进 14:00 的长步骤留着。孟本人在主会话里与这张卡有关的话是 2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”（push 与重启两项当时已执行，第三项是继续做 R2 与本卡）；领卡在 23:25，孟没有再说别的，是否算数由你自己判断。
