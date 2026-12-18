FAIL

## 门禁

全部在 `mktemp -d` 的临时副本里跑（按说明第三节配方复制工作树，带第 3 轮候选；不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist）。每条 pytest 都带 `-p nonet_plugin`，护栏目录在 PYTHONPATH，每次输出都有 `TA_NONET_GUARD: effective` 那一行。探针一律 `python -S -I`，副本路径放 sys.path 最前，断言 `tradingagents.__path__` 全部落在副本内，开跑前先装护栏并断言生效，不依赖 sitecustomize。门禁跑完后查 pyc 前缀目录，没有一份字节码来自真实仓库的源码树。复审时间 11:48 至 12:31。全程没有访问网络、没有调用模型、没有跑 curl 和运行档案 proto/ 下的任何脚本。

1. 卡的门禁：`bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`，退出码 0，输出末两行 `249 passed in 12.69s`、`TA_NONET_GUARD: blocked attempts = 0`。
2. 冒烟清单：同上，只跑 `tests/test_data_p1_astock_live_smoke.py`，退出码 0，末两行 `76 passed in 21.16s`、`TA_NONET_GUARD: blocked attempts = 27`。
3. 相关 26 个文件（`proto/related-files-r1.txt`）：退出码 1，末两行 `2 failed, 1786 passed, 2 warnings in 51.62s`、`TA_NONET_GUARD: blocked attempts = 62`。两条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，原因都是 `FileNotFoundError: [Errno 2] No such file or directory: 'python'`。
4. `git diff --check`（真实工作树，只读）：退出码 0，无输出。
5. `python -m py_compile` 五个文件（副本里跑，产物放副本内的临时前缀）：退出码各为 0。

补充核对（都在副本里、带护栏）：

- 拦下次数的归属：另写一个记录当前用例的插件重跑第 2、3 条。冒烟清单的 27 次全部落在 `test_data_p1_astock_live_smoke.py::TestAcceptanceDataP1AstockLiveSmoke::test_max_three_symbols`（3 次 connect、24 次 getaddrinfo）。26 个文件的 62 次是同一条 27 次、`test_hk001_market_boundary.py` 两条 17 加 16、`test_data014_policy_news_fixture.py::TestLiveSmokeNews::test_live_smoke_enabled_with_env` 1、`test_data_collection_completion.py::test_stock_data_finality_uses_fetch_start_not_later_join_time` 1。候选新增或改动的用例外连尝试是 0。
- 子解释器：第 3 条里有六条用例会派生子解释器，`-p` 插件管不到。用 sitecustomize 让子进程继承护栏重跑这三个文件（`251 passed`、同样两条失败、拦下 0 次、子进程拦截日志 0 行），并正向确认了同一环境下起的子解释器确实装上了护栏。
- 变异：自己写的执行器，共 36 个，全部带护栏，每个做完按 sha256 还原。主会话那 22 个的等价变异全部变红，变红的用例与 `proto/mutation-r3.txt` 逐条相同（Q01 四条、Q02 一条、Q03、Q04、Q05 各五条；M03 四条、M05 八条、M10 九条、N10 三条）。我另加的 14 个里 7 个变红、7 个存活，见发现一节。
- 证据解析：`proto/daytime-bodies-20261218.txt` 的 39 个响应体逐个解析，字节数与 curl 元信息里的 size 全部相等；请求命令与时间同 `daytime-check-20261218.log` 逐条对上，请求数 24 加 14 加 1 等于 39，两份真实方法记录各 7 次，合计 53。

过程自报：

- 第 3 条我第一次调用时 zsh 把文件清单当成了一个参数，退出码 4、`no tests ran`，护栏生效、拦下 0 次；改正后重跑才是上面的结果。
- 我自己的归属插件在带 sitecustomize 的那次运行开头断言失败、退出码 1，没有跑到任何用例；去掉该插件重跑。
- 两次误运行都没有联网。真实工作树里只执行过 `git status`、`git diff`、`git show`、`git rev-parse` 与只读的 grep，没有跑测试。两个临时副本已删除。`/tmp` 下有 11 个 2026-12-15 的 `ta-isolated.*` 目录，不是本次产生的，没有动。复审结束时工作树的 8 个改动路径、HEAD `0e34f7d`、五个文件指纹与开始时相同，暂存区为空。

## 发现

本轮没有 P0 与 P1 级别的发现；阻断项是一条用例覆盖缺口。对主会话那条核心取舍，我的判断是可以接受，理由写在下面。

- [P2] tests/test_data015_zt_pool.py:383 — 整个文件没有一条用例用接口真实返回的 qdate 类型：白天存档的 34 个 rc 为 0 的响应体里 qdate 全是 JSON 整数，而测试里 24 处 qdate 夹具全是字符串（"20261216"、"2026-12-16"、"20261216 00:00:00" 等），provider 是靠 `_zt_pool_day` 里的 `str(value or "")`（cn_astock_provider.py:165）才读得出整数，这一行对整数输入没有任何用例把守；证据：在副本里把 `_zt_pool_day` 改成只接受字符串（变异 X11），卡的门禁仍 249 passed；把存档的 31 个不同请求日期的 rc 为 0 响应体喂给这个变异，31 个全部变成 `ZT_POOL_FAILED …响应里没有可识别的数据日`，候选原样是 15 个 HAS_DATA、13 个空池、3 个未更新。门禁全绿而兜底对真实接口整个失效，正是本卡要修的那类事。第 2 轮复审已经点过、运行档案 task.md 第 8 节记了“有用例之外的探针证据、没有用例”，第 3 轮改了同一个测试类却没有补；修法是一行参数化（qdate 用整数 20261216）；verified
- [P3] tests/test_data015_zt_pool.py:207 — 夹具池只有 2 行，表头总数写池子只数（cn_astock_provider.py:1563）与明细只列前 30 行（:1565）这两件事都没有用例；证据：变异 X14（只列 2 行）与 X15（表头改写成已列出的行数）都存活、门禁 249 passed；存档的 15 个交易日里 13 个池子超过 30 行（12-17 是 48 只、11-30 是 226 只），真实走一遍证据里的 record_count 也停在 30；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:1509 — docstring 把没有观察到的情形写成了事实：“a day without a limit-up stock” 也回空池，以及保留长度写成 “two to three weeks”；证据：解析存档响应体，15 个非空池子的交易日最小只数是 32，空池只出现在周末与 11-27 及更早；保留边界只在 2026-12-18 观察到一次（11-30 有数据、11-27 没有）。用户可见文案没有写天数，只是注释超出证据；verified

对说明第四节的逐条结论：

- 池子是不是所请求那一天的：是，证据够。我的离线结构核对比主会话给的三条更硬。11-30 至 12-18 的 14 次相邻交易日过渡共 815 个池子项，连板数链条零违例（连板数大于 1 的股票在前一交易日池子里连板数正好少 1，连板数为 1 的股票前一交易日都不在池子里）；168 只连板数递增的股票，当日价除以前一日价是 1.10（163 只）或 1.20（5 只），涨跌幅与这个比值算出来的数吻合到小数点后三位。整体错位的解释被排除：向前错一天的话 12-18 的池子应当是 12-17 的收盘池，不会从 41 长到 43；向后错一天的话 12-12、12-13、12-14 应当分别是 57、0、0，实际是 0、0、50。其余各项都对得上：qdate 在 34 个响应里一律是整数 20261218；14 个过去交易日只数互不相同（226、65、85、88、37、51、108、53、59、57、50、40、32、48）；国光电器在 12-16、12-17、12-18 是连板 1、2、3，首开股份 12-14 至 12-17 是 1、2、3、4，汇源通信 12-16 至 12-18 是 1、2、3；12-10 是 59 只，与提交 `440d1fa`（2026-12-11 00:58）里记下的数一致；三个未来日期都是 41 只，代码清单与 11:09:48 那次相同；12-12、12-13 与 11-27 及更早全是空池。
- 三种做法的比较：第 2 轮（判失败）已被证伪。我把同样的 31 个响应体喂给 `round2/` 里的 provider 副本，14 个过去交易日全部回 `ZT_POOL_FAILED …不一致`，只有当天回有数据，空池被写成“保留窗口”或“未更新”。第 1 轮（把 qdate 当数据日）会把每一份池子都标成最新日，是最差的。第 3 轮按请求日期标注是三者里唯一与事实相符的。
- 没排除的解释：qdate 从上一交易日翻到当天的时刻没有观察。仓库里唯一的盘前数据点是主会话 2026-12-11 午夜的自述（请求 12-11 回 12-10 的 59 只），没有原始响应存档。如果某个交易日开盘前 qdate 已经是当天而池子仍是前一交易日的收盘池，现在的代码会回“有数据、数据日 当天”。我构造这种响应走了一遍，确实如此。这是没有证据的假设， midnight 那次自述指向 qdate 跟着交易时段走而不是跟着日历走，所以不算发现，记在未覆盖。
- 按时间走一遍（探针经真实路由路径：cn_akshare 抛错、push2ex 由假响应顶替）。盘前请求当天且 qdate 是上一交易日：回“当日数据未更新（接口最新可用日是 …，返回的是那一天的池子，不当作 … 的数据）”，分类 NORMAL_NO_DATA，证据 vendor 是 cn_astock、endpoint 是 push2ex、fallback_from 是 cn_akshare、record_count 0，冒烟清单报 NORMAL_NO_DATA 且 has_data 为假，对。盘中请求当天：回“涨停池（Eastmoney push2ex，共 42 只，数据日 2026-12-18）”加 30 行，HAS_DATA，日期对，没有说明未定型。盘中请求当天而池子暂时为空：回空池文案，NORMAL_NO_DATA，对。请求昨天而今天已有数据：回“共 48 只，数据日 2026-12-17”，HAS_DATA，对。请求周末、请求早于保留范围的日期：回空池文案，NORMAL_NO_DATA，对。请求未来日期：回未更新文案，对。
- 空池文案：不含 `interface.py` 的 `_FAILURE_RESULT_PATTERNS` 里任何一项，也不含 `_STRUCTURED_FAILURE_MARKERS`；夹具里的空池示例文字与 provider 在同样输入下的输出逐字相同（夹具用当天日期）。
- 删掉的代码：`_ZT_POOL_RETENTION_DAYS` 在代码里没有残留，只出现在运行档案的历史材料与叙述历史的文档里；五个代码路径与测试里没有“不一致”“保留窗口”“当日无涨停股票”；文档 diff 里出现这些词的地方都是在叙述第 1、2 轮的历史，没有把它们写成现行行为。
- 用例是否空转：第 3 轮新增或改动的每个分支都钉住了。把第 2 轮那条规则加回去，`test_pool_for_an_earlier_trading_day_is_shown_as_that_day` 与参数化第七行变红；表头改用 qdate、去掉数据日，各自变红；空池分支删掉、换成有数据的标记、文案改成失败样子，各五条变红；空池文案删掉原因清单里的一项，三条整句相等的用例变红。参数化新加的两行：第七行钉“过去交易日、池非空是有数据、带 ZT_POOL_HAS_DATA 标记、不是失败串”，第八行钉“过去交易日、空池是无数据、不是失败串”。整句相等的钉法我认为合适，它钉的是“不猜原因”这条约定本身；代价是同一句话在三处用例、冒烟样例和夹具里各手抄了一份，改文案要动五处。不对称的一点是未更新文案里的“不当作 {date} 的数据”一句没有用例钉（相关变异存活），不过行为有钉（不出现股票名、不出现有数据标记）。
- 我另加的变异里存活的四个属于等价或纯文字：表头改印原始 date 参数（采集器传的总是带横线的写法，输出不变）、未更新文案删掉后半句、空池判断挪到未更新判断之前（分类相同）、采集器只删 ZT_POOL_FAILED 判断（通用失败规则仍判 FAILED）。
- 既有用例：与 HEAD 做 AST 比对，54 个函数逐字相同；除 `TestProviderZtPool`（整类重写）、`TestRawEvidenceNamesTheVendorThatAnswered`（新增）、`TestLiveSmokeZtPool`（新增一条）之外，其余七个类没有任何函数变动。相对第 2 轮删掉的四条用例都针对已删除的规则（钉 31 天常量的边界、早于保留窗口的文案、别的日子的池子判失败、早于 qdate 的空池），前两条随常量与分支删除，后两条换成了按请求日期显示与空池文案的用例，该删。没有 xfail、skip，没有改 pytest 配置。
- 文档与事实：task.md 第 9 节的表格逐行与原始响应体对上；“14 个过去交易日各回一个不同的池子”成立；与当天池子的重叠 12-04 是 0/37、12-16 是 2/32、12-17 是 11/48、11-30 是 7/226，对上；最早有数据的一天是 11-30，把 12-18 算作第 1 个交易日它是第 15 个，对上；41、42、42、43、43 对上；第 3 轮候选真实方法记录里 12-17、12-16、11-30 的前几行与存档响应体逐字相同。TASKS.md 的未提交 diff 是状态行、登记行末尾的补记 (5)、复审记录行末尾的两段，与说明一致。DEVLOG.md 的 diff 比说明多一行“入库记录：__LANDING__”占位符，其余一致。文档里的 249、76、27、1786、62、22、48、32、226、53 都对上。三轮的来龙去脉没有走样。
- 既有约束：cn_akshare 主路径、`interface.py`、`tradingagents/agents/`、prompts、api 没有改动；五个文件的 diff 里没有模型调用；`.zcode/rules/` 没有改动；暂存区为空。请求形状与已安装的 AKShare 1.18.30 的 `stock_zt_pool_em` 六个参数逐项相同。
- 三个视角：实现者视角见上。用户操作视角：分析日默认取市场当天，显式传 trade_date 或在问题里说“昨天”“上个交易日”才会是过去日，第 2 轮候选在这种情况下会把合法数据判成失败，第 3 轮修掉了；请求日期带钟点、非法日期、None 都在发请求之前回失败文案；重复调用无状态。风控与数据真实性视角：认不出的 qdate、不是列表的 pool、不是对象的项、rc 非 0、data 不是字典都是失败；空池与未更新都是 NORMAL_NO_DATA，不会报成有数据；证据里的 vendor 在兜底命中、未更新、空池三种情况下都是 cn_astock，主路径命中是 cn_akshare，两条路都失败时是 FAILED 且 vendor 为空。两处仍然偏宽：pool 里的项缺键时回有数据加空行（第 2 轮的建议级，存档的 1288 个池子项四个键齐全，未覆盖里有）；明细里出现“获取失败”这类字样的股票名会让路由把它当失败串，A 股简称不会出现这种字样。

## 未覆盖

- 盘前窗口没有观察。qdate 何时从上一交易日翻到当天，存档里没有数据；开盘前那段时间里兜底的表现靠的是 2026-12-11 午夜那一次自述。建议入库前后挑一个交易日在 09:00 至 09:35 之间采三次（qdate 与当天池子只数）；如果观察到 qdate 已是当天而池子是前一交易日的，现在的代码会把它标成当天。可行的加固是：请求日等于 qdate、本机时间早于集合竞价、池子非空时按未更新处理，这样不依赖接口在盘前的表现。我没有把这条计成发现，因为没有证据表明接口会这样回。
- 盘中的池子是实时快照而表头只写“数据日 当天”，没有说明未定型。归 UPSTREAM-1211-001 合理：那张卡的“待用户定”第 2 项写的就是这件事，而且主路径同样如此。
- 卡面实现要点第 2 条的字面（“pool 为空且请求日期不晚于 qdate 才是当日无涨停股票”“保留窗口约一个月…按无数据并写明”）与代码已经不一致，只有登记 (5) 作了说明。建议入库时把这一条改准；UPSTREAM-1211-001 的描述里“盘中的表现需要白天复核”也已经过时。
- 第 2 轮那条建议级仍成立：pool 里的项没有 c、n、zdp、lbc 时回“共 2 只”加两行空白，证据记成 HAS_DATA（已复现）。按说明的处置放在这里；这一轮反正要再复审，本可以顺手补上，我没有把它升级成阻断项。
- 明细只列前 30 行、表头写总数、证据的 record_count 停在 30：与 HEAD 相同，不在本卡范围。真实数据里这是常态而不是例外。
- `ZT_POOL_FAILED` 不在 `_STRUCTURED_FAILURE_MARKERS` 里：两条路都失败时路由抛 RuntimeError，采集器写成“数据获取失败：RuntimeError: No available vendor…”，卡面要求写明的 rc 到不了下游（已复现）。既有行为，`interface.py` 不在卡面范围。
- `NO_PROXY` 的既有行为（环境里有代理变量时请求实际走本机代理）：没有改；存档里经代理那一次同样 rc 0、42 只，两条路都通。
- `source_catalog.py` 里 fallback 条目过时的字段与说明：没有改；证据里的 endpoint 取自同一目录，是对的。
- 既有的五条联网用例归 TEST-HYGIENE-005。另有六条会派生子解释器的用例，子进程里的 `tradingagents` 解析到真实仓库而不是副本（editable 安装的导入钩子）；它们跑的是 fixture 与 dry-run，子进程护栏记录到的外连尝试是 0。
- 授权与流程：孟的原话我无法核实。范围指纹变了就必须重新复审，这一轮因此是规则要求的，不是多余的；它不属于“FAIL 后返工再复审”的那一轮。返工本身是主会话在“白天复跑三条 curl”之上自己加的，已向孟报告；按我的判断这个决定是对的，因为把第 2 轮候选入库会带着一条已证伪的规则，不返工就得停下等孟。是否入库由孟定。
- 主会话的白天核对发了 53 次请求，多于字面上的“三条 curl”，都是对卡面点名的两个公开端点的 GET，已如实记录。计划中的收盘后三次采样（15:06 之后）落在 14:00 至 18:00 的时段内，量很轻，提请留意；DEVLOG 与 task.md 里的 `__POSTCLOSE__`、`__POSTCLOSE_SHORT__`、`__R3__`、`__NOW__`、`__LANDING__`、`__DOCS_COMMIT__` 都还是占位符。
- 没有跑全量 tests/；没有核对第 1、2 轮报告里的数字，只核对了与本轮有关的。

涉及文件（绝对路径）：
- /Users/maybee/TradingAgents-AShare/tests/test_data015_zt_pool.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py
- /Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/live_smoke.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/fixture_replay.py
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/proto/daytime-bodies-20261218.txt