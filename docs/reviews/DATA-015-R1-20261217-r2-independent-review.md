PASS

## 门禁

全部在 `mktemp -d` 的临时副本 `/var/folders/r9/2qykv_gx0_9fs2jb0zkccf8w0000gn/T/tmp.D8UfzKrFoo` 里跑（已删除）。副本按说明第三节配方 rsync，不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist。护栏从 `guard/nonet_plugin.py` 复制到副本根目录，sha256 与档案一致（52838bc9…），不放行任何地址。每条 pytest 命令都带 `-p nonet_plugin`，每次输出都有 `TA_NONET_GUARD: effective`。我另外 unset 了六个代理环境变量。按 pyc 镜像核对，仓库的 tradingagents、api、tests 下 0 个 pyc 来自工作树，副本的 tradingagents 模块全部解析到副本。五个文件的 sha256 与 `round2/target-sha256.txt` 及工作树逐个相同。全程 05:37–06:05，不在 14:00–18:00。

- **门禁 1**：`bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`，退出码 0，`248 passed in 12.51s`，末行 `TA_NONET_GUARD: blocked attempts = 0`。
- **门禁 2**：同上，只跑 `tests/test_data_p1_astock_live_smoke.py`，退出码 0，`76 passed in 19.01s`，拦下 27 次。带逐条追踪重跑一次：`76 passed in 19.10s`，27 次。
- **门禁 3**：同上，加 `proto/related-files-r1.txt` 的 26 个文件，退出码 1，`2 failed, 1785 passed, 2 warnings in 50.42s`，拦下 62 次。带追踪重跑两次（48.79s、48.95s），都是 1785 passed、62 次。两条失败是 `test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run` 和 `test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，原因都是 `FileNotFoundError: [Errno 2] No such file or directory: 'python'`。
- **门禁 4**：`git diff --check`，退出码 0，无输出。
- **门禁 5**：五个文件各 `py_compile`（产物放临时目录），退出码都是 0。
- **基线**：把副本里五个文件换成 HEAD 版本，门禁 1 得 `211 passed in 2.21s`，拦下 0 次；211 → 248 对上。第 1 轮的 225、1748、1762 我没有重跑。
- **拦下的 62 次与 27 次的归属**：逐条追踪显示全部来自五条既有用例，所在文件都不在 diff 里。
  - `test_data_p1_astock_live_smoke.py::TestAcceptanceDataP1AstockLiveSmoke::test_max_three_symbols`，27 次。
  - `test_hk001_market_boundary.py` 的 `test_cn_does_not_set_hk_light_mode`，17 次。
  - `test_hk001_market_boundary.py` 的 `test_cn_still_attempts_ashare_fields`，16 次。
  - `test_data014_policy_news_fixture.py::TestLiveSmokeNews::test_live_smoke_enabled_with_env`，1 次。
  - `test_data_collection_completion.py::test_stock_data_finality_uses_fetch_start_not_later_join_time`，1 次。
  - 候选新增或改动的用例外连尝试为 0。
- **子进程**：26 个文件里有四条用例（`test_data024_fund_flow_source_probe.py::TestCli`）派生不带护栏的子解释器，跑 fixture dry-run。第三次运行我加了 `PYTHONPATH` 里的 `sitecustomize` 护栏，日志显示主进程与四个子进程都装上了，拦截记录 0 条。
- **探针**（脚本第一步断言四个 socket 函数已被替换、`tradingagents` 解析到副本，再把 `requests.get` 换成假的；探针进程拦截计数都是 0）：
  - **分类表**（`CnAstockProvider.get_zt_pool`）：
    - 认得出的输入返回有数据：`rc` 为 0 或字符串 "0"；`qdate` 为整数、浮点、带钟点、带时区。
    - 返回失败的输入：`rc` 为 0.0、False、缺失；`data` 为 []、{}、null；`qdate` 为 "2026/12/16"、14 位、毫秒时间戳、True、列表、"0"；`pool` 为 {}、缺失、元组；`pool` 为 [None]。
    - 请求日等于 `qdate` 且池空：返回“当日无涨停股票”。
    - 请求日晚于 `qdate`（池空或不空）：返回“当日数据未更新”，不带池子内容。
    - 请求日早于 `qdate` 且池非空：返回“不一致”的失败文案。
    - 请求日早 1 天或 31 天且池空：返回“当日无涨停股票”。早 32 天或 76 天：返回“保留窗口”。
    - 请求日期为 None、空串、abc、2026-13-01、20260230、20261216abc、带钟点、斜杠、全角数字、布尔、列表：返回“请求日期认不出”，不发请求。带首尾空白、换行、整数 20261216 能读出。
    - 每一条的 `_infer_source_status`、`_is_failure_result` 与冒烟分类都与文案一致。
  - **时区与跨日**：这段代码不读时钟，只比较请求日与 `qdate`，没有跨日问题。
  - **证据里的 vendor**（采集器真实的 `_run_bounded_fetch` 只跑 zt_pool，主路径在 provider 类上打桩）：
    - 主路径抛错或回“暂不可用”、兜底回正常池：vendor=cn_astock，endpoint=`push2ex.eastmoney.com/getTopicZTPool`，fallback_from=cn_akshare，HAS_DATA。
    - 兜底回“未更新”“空池”“保留窗口”：NORMAL_NO_DATA，vendor 同上。
    - 主路径正常：cn_akshare / `stock_zt_pool_em` / None，兜底 0 次请求。
    - 两条路都失败（rc=102、`qdate` 认不出、pool 为 null、别的日子的池子）：FAILED，vendor 为空，error 是“数据获取失败：RuntimeError: No available vendor…”。
    - `_vendor_for("zt_pool")` 在 `provider_hits` 没有这个键时返回空串，vendor 落回默认的 akshare。
    - 别的键：HEAD 与候选在 32 种组合里只有 zt_pool 的 vendor 与 endpoint 不同；21 个键的整池只有 zt_pool 不同。
  - **HEAD 对照**（五个文件换成 HEAD，同一组输入）：
    - 请求日更新而接口回别的日子的池子：HEAD 返回 HAS_DATA。
    - `qdate` 缺失：HEAD 返回 HAS_DATA。
    - pool 为 null 或空池：HEAD 的文案是无数据，却被判成 HAS_DATA，冒烟报 OK 且有数据。
- **变异**（卡的门禁三个文件，带护栏，每个变异单独的 pyc 前缀，跑完还原并核对 sha256）：共打上 56 个，48 个变红。
  - **第 1 轮存活的五个逐个确认**：
    - 不看 `rc`：`test_nonzero_rc_is_a_failure_even_when_the_data_looks_usable` 红。
    - 保留窗口改成 3 天：`test_retention_window_edge` 红。
    - pool 不是列表当空池：`test_pool_that_is_not_a_list_is_a_failure` 四条加参数化第四组红。
    - `qdate` 读不出时拿请求日期顶替：`test_qdate_that_cannot_be_read_is_a_failure` 四条加参数化第三组红。
    - 请求日期不检查：`test_request_date_that_is_not_a_day_fails_before_any_request` 五条红。只拒 None：同一条的 20261216 红。
  - **主会话说的 21 个**：我各做了一个等价的，全部变红。其中“日期带横线”“只认八位”“晚于 `qdate` 不比较”分别另被 `test_date_is_sent_without_dashes_in_both_spellings`、`test_qdate_followed_by_a_clock_time_is_read`、`test_day_newer_than_qdate_is_not_updated_and_not_the_latest_pool` 拦下。
  - **我加的**：窗口边界把 > 改成 >=、早于 `qdate` 的空池也算失败、URL、ut、dpt、Pageindex、sort、Referer、User-Agent、proxies、timeout、去掉 `(?!\d)` 以外的正则改动、三类失败文案去掉原因，都被杀。删掉采集器的 vendor 分支，`TestRawEvidenceNamesTheVendorThatAnswered` 三条全红。删掉三个判断，7 条红。冒烟去掉条件，`test_each_text_is_reported_with_its_own_status` 红。
  - **存活的 7 个**：
    - C04（只删 FAILED 判断）、C07（FAILED 时也写 vendor）、L02（冒烟去掉 FAILED 字样）：与真实文案等价，通用规则给出同样结果。
    - R14（去掉 `(?!\d)`）、R16（`rc` 按整数比较）、Y19（数字 `qdate` 不读）：方向良性或保守。
    - C05（只删 HAS_DATA 判断）：只在明细含 error、不可用、获取失败字样时不同，结果是 FAILED，偏保守。这是第 1 轮提过、仍没有用例的那处行为变化。
  - **首次没打上的三个**：X06、X07 锚点不唯一，X17 改完行为没变。换成唯一锚点（Y06、Y07、Y17）后都变红。
- **既有用例**（用 ast 逐类比对 HEAD 与工作树）：
  - `TestProviderZtPool` 与新增的 `TestRawEvidenceNamesTheVendorThatAnswered` 之外，只有 `TestLiveSmokeZtPool` 多一条，其余八个类逐函数相同。
  - 没有变更的断言，没有 skip 或 xfail，模块级语句相同。
  - 删掉的五条都只为已下线的 datacenter 路径或没有 `rc`、`qdate` 的响应而写，已被新用例取代。
- **文档里的数字**：248、76、27、1785、62、21、211 都对上。“新增 19 条，参数化加 2 条，新类 3 条，删 1 条，225 → 248”的算术成立。“认不出就失败”那段（DEVLOG、TASKS.md 复审记录、task.md 第 5 节）与代码逐条对得上。请求形状与已安装的 AKShare 1.18.30 离线读到的源码逐项相同（六个参数，pagesize=10000）。
- **既有约束**：`cn_akshare_provider.py`、`interface.py`、`tradingagents/prompts/`、pytest 配置与 conftest 都没有改，diff 里没有模型调用。收尾时 HEAD 仍是 5dd6937，暂存区为空，`git status` 与开始时相同，仓库里 05:38 之后没有被改动的文件。

**我自己违反约束的地方**
- 为了看 `scripts/task_dependency_resolver.py dry-run` 的输出，我把输出重定向到 `/tmp/.ta_dryrun_out_<pid>`。这是 /tmp 根目录，不在我的临时目录里，看完即删。
- `scripts/isolated_pytest.sh` 每次运行自己会在 /tmp 下建 `ta-isolated.XXXXXX`，退出时删除。这是脚本的既有行为，说明的配方要求用它。/tmp 下现存的 11 个 ta-isolated.* 都是 12 月 15 日的，不是我的，没有动。
- 我在仓库工作树里跑了一次只读的 `dry-run`（规则第 4 步的只读检查，没有诊断），没有跑测试。

## 发现

- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/task.md:14 — 运行档案第 2 节仍留着两句第 1 轮指出的话，而别处都写“文档已改准”：第 14 行“四种返回：”后面列了五种；第 19 行仍写“`http`/`https` 两个键仍是 `None`，不影响走直连”，本机有 `ALL_PROXY` 时不成立。证据：`grep -n "四种返回\|不影响走直连" docs/task_runs/DATA-015-R1-20261217-044318/task.md` 命中第 14、19 行；而 task.md 第 46 行、`docs/DEVLOG.md` 第 17 行（“文档改准（‘分四种’实际五种…`NO_PROXY` 的说法）”）、`docs/TASKS.md` 第 2989 行都写已改准；派发说明第 27 行也写“文档已改准，不再说‘不影响走直连’”。第 34 行“两条门禁都是离线的”确已改准。入库前应把这两句改掉，或把“已改准”的说法收窄到实际改了的地方；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/reviewer-brief-r2.md:17 — 派发说明把登记里的“换序、范围”补记算进未提交 diff，与第 1 轮派发说明同一处走样。证据：`git diff -- docs/TASKS.md` 只有三处（状态行、登记行末尾追加的返工补记 (3)(4)、新增的复审记录）；`git show HEAD:docs/TASKS.md | grep -c "2026-12-17 补记（换序与范围，报孟）"` 输出 1，即 (1)(2) 已在 HEAD；不影响代码结论；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:1546 — “认不出就失败”只做到“项是对象”这一层：pool 里的项没有 c、n、zdp、lbc 这些键时（空对象、字段改名）仍返回有数据，表头写“共 N 只”，明细是空行，record_count=N。接口字段一旦改名，情绪分析师会拿到“共 N 只”加 N 行空白，证据记成 HAS_DATA。证据：探针（副本、护栏先行）——`pool=[{},{},{}]` 得 `ZT_POOL_HAS_DATA … 共 3 只 …` 加三行“-  | 涨跌幅 % | 连板 ”，`_infer_source_status`=HAS_DATA、`_count_records`=3；`pool=[{"code":…,"name":…,"pct":…}]` 同样。HEAD 的渲染写法相同，但 HEAD 上兜底走不到这里。建议项里读不出代码时按认不出生成失败文案；verified

## 未覆盖

- **联网事实**（按说明留到白天，我没有测，也没有用记忆里的接口行为当证据）：
  - `qdate` 的真实口径。请求保留窗口内的过去交易日时，它等于请求日还是最新日，决定“不一致 → 失败”在线上会不会经常触发。
  - `rc` 为 0 而 `data` 为 null 的情形是否存在。AKShare 1.18.30 的封装对它有专门分支，返回空表。若是盘前、非交易日或超窗口日期的形状，按卡面它是失败文案：主路径“暂不可用”之后兜底也失败，下游拿到的是 RuntimeError 文案而不是无数据文案。
  - 空池的形状、保留窗口的实际天数、盘中 `qdate` 与池子是不是盘中快照。
  - 代码在这台机器上经 127.0.0.1:7897 出网，与白天核对用的 `curl --noproxy` 路径不同。
- **“只在 `qdate` 等于请求日期时返回有数据”的代价**：我认为这个取舍可以接受，不计发现。
  - 代价只落在“AKShare 已经失败，且分析日早于最新交易日，且池非空”这一种情况，结果是失败而不是错标。
  - 两种口径在客户端分不开，把池子放出去的风险是别的日子的池子被当成当天。
  - 白天核对时应请求一个窗口内的过去交易日：`qdate` 等于请求日，这条规则在线上不触发；等于最新日而池非空，就要在“失败”与“写明无法确认数据日的无数据文案”之间再定。
  - `qdate` 等于请求日期而 pool 里混着别的日期的股票：push2ex 一次只回一个 `qdate` 对应的一个池，项里没有可读的日期字段，这种形状接口层面不暴露；接口自己标错日任何客户端都查不出来，候选的规则已是这一层能做的最强检查。
- **第 1 轮已提、没有改、按说明不重复计发现的事项**（核实仍成立）：
  - `ZT_POOL_FAILED` 不在 `interface.py` 的 `_STRUCTURED_FAILURE_MARKERS` 里。两条路都失败时（含新分支“不一致”“认不出”），情绪分析师与证据只看到“数据获取失败：RuntimeError: No available vendor…”，`rc` 与具体原因到不了下游（探针 S5 到 S5e）。
  - `NO_PROXY` 在有 `ALL_PROXY` 的环境里实际走本机代理。代码没改，文档的改法见第一条发现。
  - `source_catalog.py` 里过时的 fields 与 notes：`source_capability_matrix.py` 只读 primary 的 fields 与 notes，其余只有未被调用的 `get_catalog_summary` 与 `__main__` 打印，同意不在本卡范围。
  - 五条既有的联网用例（一次 27 次加 35 次）归 TEST-HYGIENE-005。
  - 涨停池明细含 error、不可用、获取失败字样时判 HAS_DATA，没有用例（变异 C05 存活，方向偏保守）。
- **数字上的小出入**：
  - “复审员存活的 6 个”：第 1 轮报告点名的存活变异是 5 个（N04 对应的那条在第 1 轮报告里是被 `test_missing_qdate_still_answers` 拦下的），另有 2 个等价的。不影响结论。
  - 联网账的 9 次运行只能对上 4 次：`proto/gate-baseline-r1.txt` 的 26 个文件，`proto/gate-copy-r1.txt` 的冒烟与 26 个文件，`gate-worktree-r1.txt` 的冒烟。副本 c、d 与实现工在工作树的运行没有存档输出。
  - 每次冒烟 27 次与我的护栏计数一致。26 个文件我用护栏数到 62 次，第 1 轮复审员记 61 次；`hk001` 那两条走真实 `_fetch_all`，次数随整轮时限浮动。所以“约 413 次”是折算，我无法证实或证伪。
  - DEVLOG 条目里有四个占位符（标题、第 2 轮结论、入库内容、入库记录），说明写的是两处。
- **provider_hits 缺键时的证据**：zt_pool 的 vendor 落回默认的 akshare，而 fallback_from 是 cn_akshare。HEAD 相同，只在人为构造的池里出现；真实路径上 HAS_DATA 与 NORMAL_NO_DATA 必有命中记录，FAILED 时 vendor 为空。
- **没有做的**：全量 `tests/`、前端与 API、`cn_akshare` 主路径的日期口径（UPSTREAM-1211-001）；`tests/test_data015_zt_pool.py` 里“整数 `qdate` 能读出”与“字符串 "0" 被接受”两个行为有用例之外的探针证据、没有用例。
- **授权**：孟让连续领卡到 12-17 09:00 是主会话的转述，我无法核验；本报告只是对 diff 的结论，不构成提交许可。

涉及文件（绝对路径）：
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py
- /Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/live_smoke.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/fixture_replay.py
- /Users/maybee/TradingAgents-AShare/tests/test_data015_zt_pool.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/interface.py
- /Users/maybee/TradingAgents-AShare/docs/TASKS.md
- /Users/maybee/TradingAgents-AShare/docs/DEVLOG.md
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/task.md
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/reviewer-brief-r2.md