PASS

## 门禁

全部在 `mktemp -d` 的临时副本里跑，按说明第三节配方复制工作树（带第 4 轮候选；不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist；另外排除了 .codex、.opencode、.codegraph、.run、.zai_quota_state.json、var/db_backups 这些与测试无关、可能带凭据的目录）。副本里五个文件与 `round4/` 的同名副本逐字节相同，sha256 与 `round4/target-sha256.txt`、`scope-before-review-r4.txt` 逐行一致；`data_collector.py`、`live_smoke.py` 与 `round2/` 的同名副本逐字节相同。每条 pytest 都带 `-p nonet_plugin`，护栏目录在 PYTHONPATH，每次输出第一行都是 `TA_NONET_GUARD: effective (connect, connect_ex, create_connection, getaddrinfo replaced)`。护栏之外，每条 pytest 与探针都套在系统自带的 sandbox-exec 里，配置只有禁网一句（先在 127.0.0.1 上 bind 自检，得到 EPERM），作为第二层。探针一律 `python -S -I -B`：第一步导入护栏，断言四个入口都已替换、对 127.0.0.1:7897 的解析与连接被拦下；第二步把副本路径放到 sys.path 最前，断言 `tradingagents.__path__` 只落在副本内。pytest 进程里（site 打开）命名空间包的 `__path__` 是副本在前、真仓库在后（editable 安装的导入钩子），我用一个记录插件在收尾时核对，五个被审模块的 `__file__` 都在副本里；副本的 tradingagents、api、scripts、tests 下 658 个源文件与真仓库一个不缺。复审时间 18:27 至 19:00，全程没有访问网络、没有调用模型、没有跑 curl，也没有运行运行档案 proto/ 下的任何脚本。

1. 卡的门禁：`bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`，退出码 0，输出末两行 `270 passed in 16.63s`、`TA_NONET_GUARD: blocked attempts = 0`。
2. 冒烟清单：同上，只跑 `tests/test_data_p1_astock_live_smoke.py`，退出码 0，末两行 `76 passed in 19.01s`、`TA_NONET_GUARD: blocked attempts = 27`。
3. 相关 26 个文件（`proto/related-files-r1.txt`）：同上，退出码 1，末两行 `2 failed, 1807 passed, 2 warnings in 53.47s`、`TA_NONET_GUARD: blocked attempts = 62`。两条失败是 `tests/test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，原因都是找不到名为 `python` 的可执行文件，与候选无关。把 `.venv/bin` 放进 PATH 后单跑这两条是 `2 passed`、拦下 0 次，两个子解释器经 sitecustomize 都装上了护栏。
4. `git diff --check`（真实工作树，只读）：退出码 0，无输出。
5. `python -m py_compile` 五个文件（副本里跑，字节码放进副本内的目录）：退出码各为 0。

补充核对（都在副本里，带护栏与沙箱）：

- 拦下次数的归属：冒烟清单的 27 次全部落在 `test_data_p1_astock_live_smoke.py::TestAcceptanceDataP1AstockLiveSmoke::test_max_three_symbols`（24 次解析 127.0.0.1:7897、3 次连接 qt.gtimg.cn:443）。26 个文件的 62 次是同一条 27 次、`test_hk001_market_boundary.py` 两条 17 加 16、`test_data014_policy_news_fixture.py::TestLiveSmokeNews::test_live_smoke_enabled_with_env` 1 次、`test_data_collection_completion.py::test_stock_data_finality_uses_fetch_start_not_later_join_time` 1 次。候选新增或改动的用例外连尝试是 0；卡的门禁、探针与下面两条补充运行全程 0 次。
- 另跑 7 个提到涨停池、但不在卡的门禁与 26 个文件里的测试文件（test_data004_evidence_contract、test_data018_source_freshness、test_data_collector、test_data_p0_603629、test_g006_raw_evidence_snapshot、test_raw_evidence_vendor、test_v001_600584_data_authenticity）：`314 passed`、拦下 0 次。
- 存档：自己解析 `proto/daytime-bodies-20261218.txt` 与 `daytime-check-20261218.log`。日志 42 条带命令的请求，响应体 42 个，字节数与 curl 元信息里的 size 全部相等；datacenter 两个（都是 9501），push2ex 的 rc 是 102 两个、205 一个、0 共 37 个。37 个 rc 为 0 的响应里 qdate 全是 JSON 整数 20261218，tc 与 pool 行数 37 个都相等，池子项共 1436 个，键集合只有一种（16 个键），c 全是六位数字的字符串（前缀 00、30、60、68、92，92 开头的北交所代码 11 项）。逐日只数与 task.md 第 9、11 节的表格对上：12-17、12-16、12-15、12-14 是 48、32、40、50，12-13 与 12-12 是 0，12-11 与 12-04 是 57、37，12-10 至 12-07 是 59、53、108、51，12-03 至 11-30 是 88、85、65、226，收盘后 12-18 是 50、12-19 是 50；空池出现在 13 个请求日期（12-12、12-13 与 11-27 及更早的 11 个交易日）；未来日期 12-21、12-25、2027-01-01 的代码清单与 11:09:48 那份 12-18 的完全相同，12-19 与收盘后的 12-18 只差 svr 一个字段。池子是请求日的：14 个过去交易日的只数互不相同、代码清单两两不同；11-30 至 12-18 的 14 次相邻交易日过渡共 823 个池子项，连板数大于 1 的股票在前一交易日池子里连板数正好少 1、连板数为 1 的前一交易日都不在池子里，零违例；连板数递增的 167 只当日价除以前一日价是 1.10（162 只）或 1.20（5 只）。请求总数：curl 42 次（白天 39 加收盘后 3），三份真实方法记录 7、7、5 次，合计 61，与 task.md 第 11 节一致。
- 把 37 个 rc 为 0 的响应体（32 个不同的请求日期）在 requests.get 打桩的情况下逐个喂给候选：15 个有数据（表头只数等于行数、数据日等于请求日期、明细为 30 行或全部），13 个空池文案，4 个未更新文案，失败文案 0 个。同一进程里把 `_zt_pool_day` 换成只认字符串，32 个全部变成失败文案。用例里的样例项与 B4-both（11:09:46 请求 12-18）的第一项逐键相同。
- 变异：自己写的执行器，在另一个临时副本里做，每个做完按 sha256 还原。主会话那 28 个各做了等价的，全部变红，变红的用例集合与 `proto/mutation-r4.txt` 逐条相同（X11 是十条：整数 qdate 的参数化前五行、整数 qdate 的分类行、`test_zt_pool_day_reads_the_number_the_endpoint_sends`、`test_item_shaped_like_the_real_answer_is_listed`、`test_header_counts_the_whole_pool_and_rows_stop_at_thirty`、`test_a_code_sent_as_a_number_is_accepted`）。我另加的 7 个里 4 个变红（代码必须是字符串、明细停在 29 行、请求日等于最新日也报未更新、采集器只删无数据分支），3 个存活，见发现一节。
- 真实路由路径（cn_akshare 回失败串或抛错，push2ex 由存档响应顶替，经 `_run_bounded_fetch` 与 `build_raw_evidence`）：盘前以当天为分析日而 qdate 仍是上一交易日，回未更新文案，证据 NORMAL_NO_DATA、vendor 是 cn_astock、endpoint 是 push2ex、fallback_from 是 cn_akshare、record_count 是 0，冒烟清单报 NORMAL_NO_DATA 且 has_data 为假；盘中以当天为分析日，回“共 42 只，数据日 2026-12-18”加 30 行，HAS_DATA；盘中池子为空、请求周日、请求 11-27，都回空池文案；请求昨天回“共 48 只，数据日 2026-12-17”；请求未来日期回未更新；主路径正常时 vendor 是 cn_akshare、push2ex 一次请求都没有；两条路都失败时路由抛 RuntimeError，采集器写成“数据获取失败：RuntimeError: No available vendor…”，证据 FAILED、vendor 与 endpoint 为空。
- 字节码：跑完查 pyc 前缀目录，没有一份字节码来自真仓库的源码树；真仓库与 .venv 下 18:27 之后没有新的 .pyc。

过程自报：

- 第 3 条门禁头两次没有跑成：第一次我的执行脚本把一个多余的参数传给了 pytest（退出码 4，`no tests ran`），第二次我的归属插件调用了这版 pytest 里不存在的方法（INTERNALERROR，退出码 3）。两次护栏都生效、拦下 0 次，改正后重跑才是上面的结果。
- 探针脚本有三次因为我自己的笔误（取属性、拼错括号、一处标志位写错）在开跑几行后中止，都在任何联网可能的步骤之前，护栏生效、拦下 0 次，改正后重跑。
- 变异 N10 第一次我的锚点少删了一行，结果是导入时的语法错误，没有计入；删足四行重做才是上面那个结果。
- 我在 mktemp 目录之外写过一个文件 `/tmp/ta-review-r4.path`（记副本路径用），下一条命令里就删了。
- 开始时跑过一次 `git status` 没有带 GIT_OPTIONAL_LOCKS（它可能刷新索引里的 stat 缓存；暂存内容前后都是空的），之后的 git 命令都带了。
- 真实工作树里只执行过 git 的只读命令、grep、sed、find、stat、ls、du、cmp、shasum，没有跑测试，没有读 .env 与密钥。三个临时副本都已删除；`/tmp` 下 11 个 2026-12-15 的 `ta-isolated.*` 目录不是本次产生的，没有动。复审结束时工作树的 8 个改动路径、HEAD `0e34f7d`、五个文件指纹与开始时相同，暂存区为空；18:27 之后仓库里只有主会话派发时写的两份档案文件变过。

## 发现

本轮没有 P0 至 P2 级别的发现；第 3 轮的阻断项已经收口。下面六条都是建议级，其中前三条是这一轮新写进去的数字与规则上的小出入。

- [P3] tests/test_data015_zt_pool.py:450 — 用例注释里的数字与存档不符：“Most real pools are longer than 30 rows (13 of the 15 trading days archived on 2026-12-18)”；证据：我自己解析存档，11-30 至 12-18 的 15 个交易日各取最新一份响应，只数是 226、65、85、88、37、51、108、53、59、57、50、40、32、48、50，全部超过 30 行，是 15 个里的 15 个；同一个错数出自第 3 轮复审报告，也抄在 docs/DEVLOG.md 第 22 行与运行档案 task.md 第 129 行；断言本身没有问题；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:1551 — “六位数字”这条规则只有“非空且长度为 6”被用例钉住，“数字”这一半没有；证据：把正则从 `\d{6}` 改成 `.{6}`（任意六个字符）或 `\d{5,6}`（五位也放行），tests/test_data015_zt_pool.py 仍 118 passed；另外 `\d` 在 Python 里也匹配全角数字，探针喂 c 为全角“６０１６７８”被判有数据并原样列出；校验时 strip 而输出时不 strip，c 带外层空格或换行时行里会多出空格或被截成两行；都不影响真实数据（存档 1436 项全是 ASCII 六位数字）；建议参数化里加一行六个字母、一行五位数字，正则写成 0-9；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:1509 — docstring 的“fifteen trading days back”差一；证据：从 12-18 往回数，到 11-30 相隔 14 个交易日（把 12-18 算作第 1 个才是第 15 个），按存档里 11-30 至 12-18 的请求日期数出来交易日共 15 个；这句来自 worker-brief-r4.md 的“往回数第 15 个交易日”，英文写法读成“往前 15 个交易日”就不对了；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:1569 — 表头的“共 N 只”数的是行数，而存档里真实出现过同一代码两行的池子；证据：收盘后请求 12-17 的那份（X-full-20261217，18:05:12）48 行只有 46 个不同代码，000881 两行价格不同（12.36 与 6.25，市值与封板时间也不同），001317 两行完全相同，而 11:09:50 那份里的 001208、600444 不再出现；候选对这份响应输出“共 48 只”，多算 2 只；第 4 轮真实方法记录（18:21:59）对 12-17 输出的同样是共 48 只，前几行顺序与上午 11:33 那次不同，说明线上当时拿到的就是改写后的版本；主会话的“12-17 仍是 48 只”只数了行数，没有发现成分变了，档案里也没有记；建议按不同代码计数、完全相同的行去重、同一代码两行内容不同时按认不出处理；verified
- [P3] tradingagents/dataflows/providers/cn_astock_provider.py:1573 — 第 2 轮留下的那条建议级只补了代码这一半：代码读得出而 n、zdp、lbc 缺失或改名时仍返回有数据，明细是“- 601678  | 涨跌幅 % | 连板 ”这样的空字段行（探针已复现）；空字段不是编造的数，所以仍是建议级；verified
- [P3] docs/DEVLOG.md:9 — 本卡条目里描述现行行为的地方还停在第 3 轮，并把没有观察到的情形继续写成事实；证据：第 9 行写“空池是一句不猜原因的文案（非交易日、早于接口保留范围的日期、当日确实没有涨停股，接口都回空池）”，没有提“代码不是六位数字按失败处理”；第 13 行写“卡的门禁 211 → 249”，第 19 行写“现在是第 3 轮候选（范围指纹 2066fa01…）”，而第 27 行写的是第 4 轮（270、52df503d…）；docs/TASKS.md 第 2988 行的补记 (5) 有同一句括注；“当日确实没有涨停股也回空池”在存档里没有对应的观察（空池只出现在一个周末与 11-27 及更早的 11 个交易日）；入库写文档时一并改准；verified

我另加的变异里存活的三个：上面第二条里的两个；第三个是采集器只删 ZT_POOL_HAS_DATA 分支（等价变异，落到函数末尾的默认返回，仍是 HAS_DATA）。

对说明第四节的逐条结论：

- 第 3 轮的阻断项是否收口：收口。只认字符串的 `_zt_pool_day` 现在让十条用例变红，红的集合与主会话记录的相同；存档的 rc 为 0 响应体逐个喂给候选，没有一个是失败文案。
- 六位数字这条规则：对真实数据不误伤（存档 1436 项全是六位数字字符串，北交所代码也是六位，存档里有 11 项）。去向：c 缺失、空白、None、带后缀、列表、字典、布尔、浮点、五位、七位、字母、带加号都是失败文案“读不出代码的项”；整数 601678 被接受，丢了前导零的整数（1）是失败。一项不合规则整个池子按失败处理，我认为对：与其余形状检查一致，丢掉那一项会让表头少数，字段整体改名时会变成一个像空池的结果。代码是数字时被接受，可以接受：只有恰好六个数字且没有前导零才过得了，不会被读成别的代码；接口真改成数字的话，00 开头的那一半会整体失败，方向是失败不是错标。这条检查排在未更新判断之前，请求日晚于最新日而池里有坏项时报失败而不是未更新，偏保守。
- 空池文案：只说可能性，如实。它不含 `_FAILURE_RESULT_PATTERNS` 里任何一项，也不含 `_STRUCTURED_FAILURE_MARKERS`，`_is_failure_result` 为假；`_infer_source_status` 判成 NORMAL_NO_DATA；冒烟清单报 NORMAL_NO_DATA、has_data 为假、field_count 为 0；夹具里的空池示例文字与 provider 在当天日期、同样输入下的输出逐字相同；有数据夹具的表头与 provider 的一致。未更新文案同样不含任何失败样式。
- docstring 逐句：“qdate 是接口最新日、pool 是请求日的池子，14 个过去交易日各回一个不同的池子”是实测，对得上；“请求日晚于 qdate 时接口回最新一天的池子”是实测（三个未来日期的代码清单与当天 11:09 那份相同，12-19 与收盘后的 12-18 只差 svr），对得上；“空池出现在周末与 11-30 之前”是实测（一个周末的两天与 11 个交易日），字面上成立；“11-30 是当时最早还有池子的一天”是实测，对得上；“fifteen trading days back”差一（见发现）；“响应不说明空池的原因”是实测（空池响应体只有 rc、tc 为 0、qdate 与空 pool）。
- 用例是否空转：这一轮每个新增用例都钉住了。整数 qdate 的六个参数化行与直接断言 `_zt_pool_day` 的那条由 X11 变红；样例项那条由 X11 与“等于最新日也报未更新”变红，并且它把“数值原样打印”钉成整行相等；代码是数字被接受那条由“代码必须是字符串”变红；表头总数与 30 行那条由 X14、X15 与“停在 29 行”变红；缺代码的八个参数化行由 X16 全部变红，其中字母、带后缀、列表三行由 X17 变红；一项坏则整池失败那条由 X18 变红；参数化分类新加的两行分别由 X11 与 X16 变红。把 30 改成 35 就是 X14，变红。
- 既有用例：与 HEAD 做 AST 比对，63 个函数逐字相同，删掉的 5 个都在 TestProviderZtPool 里且都针对已下线的 datacenter 首选路径，新增 36 个；三个类之外没有任何函数变动。相对第 3 轮只删了五行：类 docstring 与四处空池文案的同步（三处整句相等、一处冒烟样例），其余都是新增。没有 xfail、skip，没有改 pytest 配置，conftest 没有动。
- 离线性与数字：卡的门禁 270 与 0、冒烟清单 76 与 27、26 个文件 1807 加 2 与 62，全部对上；拦下的请求逐条归属到五条既有用例；候选新增或改动的用例外连尝试是 0。
- 文档与事实：task.md 第 9 至 11 节的表格与数字从原始响应体里都对得上，请求总数 61（42 加 19）对得上；`git diff -- docs/TASKS.md docs/DEVLOG.md` 实际是 TASKS.md 三行（状态行、登记末尾的补记 (5)、复审记录末尾的白天核对、第 3 轮返工、第 3 轮复审、第 4 轮返工几段）与 DEVLOG 本卡条目，与说明第一节一致；三轮的来龙去脉没有走样。出入只有发现里的几条。
- 既有约束：cn_akshare 主路径、`interface.py`、`tradingagents/agents/`、api、prompts、`source_catalog.py`、`.zcode/rules/` 都不在改动里；五个文件的 diff 里没有模型调用；请求形状与已安装的 AKShare 1.18.30 的六个参数逐项相同。
- 三个视角。实现者：diff 与任务卡一致，范围就是那五个路径，超范围的登记 (2)(3) 已写在卡上。用户操作：显式指定过去交易日而 AKShare 一路失败，现在回那一天的池子并按那一天标注；盘前以当天为分析日而 qdate 还是上一交易日，回未更新；周末与早于保留范围的日期回空池文案；盘中回当天快照；rc、data、qdate、pool、c 任何一处认不出都是失败；n、zdp、lbc 改名是空字段（见发现）；重复调用无状态。风控与数据真实性：别的日子的池子不会被标成请求日（请求日晚于最新日时报未更新，池子按请求日标注有连板数链条与盘中增长两条证据支撑）；认不出的响应都是失败；空池与未更新都是 NORMAL_NO_DATA，不会报成有数据；兜底命中时证据里的 vendor 是 cn_astock，主路径命中是 cn_akshare，两条路都失败是 FAILED 且 vendor 为空。新增的一条观察是同一代码两行（见发现）。

## 未覆盖

- 盘前窗口没有观察。存档最早的一份是 11:09:46，qdate 何时从上一交易日翻到当天没有数据。如果开盘前 qdate 已是当天而池子仍是前一交易日的收盘池，现在的代码会把它标成当天；没有证据表明接口会这样回，所以不计成发现。建议挑一个交易日在 09:00 至 09:35 之间采三次。
- 盘中的池子是实时快照而表头只写数据日，没有说明未定型。归 UPSTREAM-1211-001 合理：那张卡在（proposed），“待用户定”第 2 项写的就是这件事；它的描述里“盘中表现需要白天复核”已经过时。
- 卡面实现要点第 2 条的字面（pool 为空且请求日期不晚于 qdate 才是“当日无涨停股票”；保留窗口约一个月）与代码不一致，卡面文字这一轮没有改，只有登记 (5) 作了说明。入库时改准的处置可以。
- 涨跌幅是接口原值（如 9.967320442199707%），没有取整，与 HEAD 相同；明细只列前 30 行、证据的 record_count 停在 30，与 HEAD 相同。
- ZT_POOL_FAILED 不在 `_STRUCTURED_FAILURE_MARKERS` 里：两条路都失败时路由抛 RuntimeError，卡面要求写明的 rc 到不了下游（已复现）。`interface.py` 不在卡面范围，留给别的卡的处置可以。
- `NO_PROXY` 的既有行为：拦下的 62 次里 59 次是对本机代理 127.0.0.1:7897 的地址解析，说明环境里的代理变量被并进了请求；没有改。
- `source_catalog.py` 里 fallback 条目的 fields 还是 datacenter 时代的四个字段名；证据里的 endpoint 取自同一条目，是对的。没有改。
- 主路径的日期口径归 UPSTREAM-1211-001；既有的五条联网用例归 TEST-HYGIENE-005（两张卡都在）。这两条处置可以。
- 没有在第 4 轮候选上跑全量 tests/。全量证据只有第 2 轮候选那次（早于第 3、4 轮对 provider 的改动）；我补跑了 7 个提到涨停池的文件。没有核对第 1、2 轮报告里的数字。
- 接口在一天之内改写过过去交易日的池子（12-17 的两份不同，见发现）；改写规律与 12-17 真实的收盘池是哪一份，存档回答不了。
- 授权与流程：孟的两句原话我无法核实。返工落地的文件写于 18:22 至 18:27，复审 18:27 开始，都不在 14:00 至 18:00；12:45 至 18:00 之间 docs、tests、tradingagents、api、scripts 下只有线上服务自己的运行时输出被写过。判 FAIL 后返工再复审是规则的既定步骤，这是两轮里的第 1 轮。
- TASKS.md 第 2989 行、DEVLOG.md 第 27 行与 task.md 里的 `__R4__`、`__NOW2__`、`__LANDING2__` 还是占位符，等这份报告回去填。

涉及文件（绝对路径）：

- /Users/maybee/TradingAgents-AShare/tests/test_data015_zt_pool.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py
- /Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/live_smoke.py
- /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/fixture_replay.py
- /Users/maybee/TradingAgents-AShare/docs/DEVLOG.md
- /Users/maybee/TradingAgents-AShare/docs/TASKS.md
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/task.md
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/proto/daytime-bodies-20261218.txt
- /Users/maybee/TradingAgents-AShare/docs/task_runs/DATA-015-R1-20261217-044318/proto/daytime-check-20261218.log
- /Users/maybee/TradingAgents-AShare/docs/reviews/DATA-015-R1-20261218-r3-independent-review.md