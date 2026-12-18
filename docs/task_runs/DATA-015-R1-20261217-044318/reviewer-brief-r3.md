# 独立复审派发说明 r3 —— DATA-015-R1（白天核对后的第 3 轮返工）

这一轮的来龙去脉，先说清楚。第 1 轮复审 FAIL，返工后第 2 轮 PASS（2026-12-17 05:37 至 06:05，报告 `docs/reviews/DATA-015-R1-20261217-r2-independent-review.md`）；第 2 轮复审员对“只在 `qdate` 等于请求日期时返回有数据”这条取舍的判断以白天核对为准。2026-12-18 白天核对（主会话，11:02 至 11:35）查出：push2ex 的 `qdate` 任何请求日期都是接口最新可用的一天，而 `pool` 是所请求那一天的池子——第 2 轮候选里“请求日早于 `qdate` 且池非空 → 判数据日不一致、返回失败”会把合法数据当失败。主会话因此**没有按第 2 轮候选入库**，做了第 3 轮返工，范围指纹变了、第 2 轮的 PASS 作废，这是对新 diff 的复审。它不是“FAIL 后返工再复审”的那一轮：第 2 轮没有被谁改判，是验收里的白天核对推翻了候选的一条前提。返工与这一轮复审都是主会话自己的决定，在卡面实现要点第 2 条的口径之内；要不要这样做、这一轮算不算数，你自己判断。

**全程不联网**：白天核对是主会话做的，原始响应都存在运行档案里，你离线读。`proto/` 下带 `daytime` 的脚本和 `probe_candidate.py.txt` 会发真实请求，**只读不运行**。

## 一、复审对象

相对 HEAD（`0e34f7d`）的未提交 diff。代码五个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`get_zt_pool`；指纹见 `round3/target-sha256.txt`）
- `tradingagents/graph/data_collector.py`（`_infer_source_status` 三个判断、`build_raw_evidence` 的 vendor 分支；与第 2 轮逐字节相同）
- `tradingagents/dataflows/live_smoke.py`（与第 2 轮逐字节相同）
- `tradingagents/dataflows/fixture_replay.py`（空池夹具的示例文字与描述）
- `tests/test_data015_zt_pool.py`

相对第 2 轮候选（整文件在 `round2/`），第 3 轮改了 provider、tests、fixture_replay 三个文件；第 3 轮的五个文件在 `round3/`。`cn_akshare` 主路径、后端 API、`tradingagents/agents/`、`tradingagents/dataflows/interface.py` 没有改——请你自己用 `git status` 与 `git diff` 核实。文档：`docs/TASKS.md`（本卡的状态行、登记里新增的补记 (5)、复审记录末尾追加的“白天核对”“第 3 轮返工”两段，其中 `__R3__`、`__NOW__` 是留给这一轮结果的占位符）、`docs/DEVLOG.md`（本卡条目的标题、“改动”“没有做的”“现状与入库内容”几条，新增“白天核对”“第 3 轮返工”“带出来没有处理的事”三条；`__R3__`、`__LANDING__`、`__DOCS_COMMIT__`、`__POSTCLOSE_SHORT__` 是占位符）、运行档案 `docs/task_runs/DATA-015-R1-20261217-044318/`（`task.md` 第 9 节是白天核对与第 3 轮返工的主会话自述，不是证据；`worker-brief-r3.md`；`*-worker-r3.txt`、`*-review-r3.txt` 是守卫快照；`gate-worktree-r3.txt`）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

## 二、白天核对的事实（主会话的说法；原始响应在 `proto/`，请你自己解析一遍）

- **三条核对命令复现**：datacenter 报表 `RPTA_WEB_ZTZS_ZTPOOL` 两个日期都回 `{"version":null,"result":null,"success":false,"message":"报表配置不存在,RPTA_WEB_ZTZS_ZTPOOL","code":9501}`；push2ex 按 HEAD 原参数 `rc 102`，只补完整 `ut` 102，只补分页 205，都补 `rc 0`。
- **`qdate` 与 `pool`**：以 12-18（周五，盘中）为最新日，请求日期是 12-18、12-17、12-16、12-15、12-14、12-13（周日）、12-12（周六）、12-11、12-10、12-09、12-08、12-07、12-04、12-03、12-02、12-01、11-30、11-27、11-26、11-25、11-24、11-23、11-20、11-18、11-17、11-16、11-13、10-16、12-21、12-25、2027-01-01 时，`qdate` 一律是 `20261218`（JSON 整数）；`pool` 的只数依次是 41、48、32、40、50、0、0、57、59、53、108、51、37、88、85、65、226、0……（11-27 及更早全是 0），未来日期都是 41 且代码清单与当天那次相同。
- **池子是请求日的**，主会话给的三条证据：只数互不相同、与当天池子的代码重叠很小；同一只股票的连板数逐日递增（002045 国光电器在 12-16、12-17、12-18 的池子里是连板 1、2、3）；请求 12-10 回 59 只，与 2026-12-11 午夜那次记下的“最新一天的池子（59 只）”一致。
- **保留范围**：最早有数据的一天是 11-30，11-27 及更早是空池。只观察到一次。
- **盘中**：11:09 时 `qdate` 就已经是当天，池子是实时快照（当天 41 → 42 → 43 只）。
- **代码的真实路径**：后端进程环境里带着 `ALL_PROXY` 等变量，经本机代理的那一次请求同样拿到数据。
- 原始文件：`proto/daytime-bodies-20261218.txt` 是 39 个响应体原文，每个前面有一行 `### <标签>  <curl 元信息>`；标签 `A-dc-*` 是 datacenter，`B1`–`B4` 是 push2ex 的四种参数，`C-full-<日期>`、`R-full-<日期>` 是候选请求形状按日期请求，`P-proxy-20261218` 是经代理的一次；请求命令与发出时间在 `proto/daytime-check-20261218.log`（同样的标签）。`proto/daytime-summary-20261218.txt` 是主会话脚本的输出，不是证据。两次用候选代码真实方法发的请求记在 `proto/probe-r2-candidate-20261218.txt`（第 2 轮候选：请求 12-17、12-16、11-30 都被判成失败）与 `proto/probe-r3-candidate-20261218.txt`。
- **第 3 轮相对第 2 轮改了什么**：删掉“请求日早于 `qdate` 且池非空 → 失败”“早于保留窗口 → 无数据”两段分支和 `_ZT_POOL_RETENTION_DAYS`；表头的数据日写请求日期；空池统一成 `ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（非交易日、早于接口保留范围的日期、当日确实没有涨停股，接口都返回空池）。`。其余与第 2 轮相同。用例：`TestProviderZtPool` 改 6 处，参数化加两行，删 `test_retention_window_edge` 等，加 `test_pool_for_an_earlier_trading_day_is_shown_as_that_day`；夹具的空池示例文字同步。
- 主会话在副本里的数字（`proto/gate-copy-r3.txt`、`smoke-copy-r3.txt`、`related-after-r3.txt`、`mutation-r3.txt`）：卡的门禁 249 passed、拦下 0 次；冒烟清单 76 passed、拦下 27 次；相关 26 个文件 2 failed、1786 passed、拦下 62 次；22 个变异全部变红。你要自己得一遍。

## 三、你自己要重跑的门禁（全部带护栏）

照第 2 轮的配方建副本，把护栏放进去：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
export PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc"
```

之后每条 pytest 命令都带 `-p nonet_plugin`，并把护栏所在目录放进 `PYTHONPATH`（`PYTHONPATH="$COPY/docs/task_runs/DATA-015-R1-20261217-044318/guard"`）：

1. `bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：249 passed，拦下 0 次）
2. `bash scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：76 passed，末尾 `TA_NONET_GUARD: blocked attempts = 27`）
3. 同上加 `proto/related-files-r1.txt` 里列的 26 个文件（主会话：2 failed, 1786 passed，两条是找不到名为 `python` 的可执行文件；拦下 62 次）
4. `git diff --check`
5. 五个文件各自 `python -m py_compile`（产物放临时目录）

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。探针脚本同样：第一步断言护栏已生效，不成立就中止，不依赖 `sitecustomize`。副本是从工作树复制的（带着第 3 轮候选），不要用 `git stash` 之类的办法还原。

## 四、必须做的检查

1. **新规则靠的是白天那份证据，请你自己把响应体解析一遍**（离线读 `proto/daytime-bodies-20261218.txt`）：`qdate` 是不是每个响应都一样；各日期的池子是不是真的不同（只数、代码清单）；国光电器、首开股份、汇源通信的连板数是不是逐日递增（在 `C-full-20261216`、`C-full-20261217`、`C-full-20261218` 或 `R-full-20261218`、`P-proxy-20261218` 这几个响应体里）；12-10 是不是 59 只；未来日期的代码清单是不是与当天相同；周末与 11-27 及更早是不是空池。然后判断：这些证据够不够支撑“`pool` 是所请求那一天的”？还有哪些解释没排除（比如这条规律是不是只在交易日盘中成立，盘前、午夜前后会不会不一样）？响应里没有数据日可核对的情况下，兜底把池子标成请求日期，能不能接受——对比第 2 轮（判失败）与第 1 轮（把 `qdate` 当数据日）？你认为这个取舍不该这样做，就算发现。
2. **按时间把路径走一遍**（推理，不联网）：盘前请求当天（`qdate` 是上一交易日）；盘中请求当天（`qdate` 是当天，池子是实时快照，表头只写“数据日 当天”，没有说明未定型——这一条主会话留给 `UPSTREAM-1211-001`，你认为该在本卡解决就算发现）；盘中请求当天而池子暂时为空；请求昨天而今天已有数据；请求周末；请求早于保留范围的日期；请求未来日期。每一条现在回什么文案、什么分类，对不对。
3. **空池文案**：不含 `interface.py` 的 `_FAILURE_RESULT_PATTERNS` 里任何一个；`_infer_source_status` 判成 `NORMAL_NO_DATA`；冒烟清单报 `NORMAL_NO_DATA`、`has_data` 为假；证据里的 status；夹具里的空池示例文字与 provider 在同样输入下的输出是否一致（夹具用的是当天日期）。
4. **删掉的代码**：`_ZT_POOL_RETENTION_DAYS` 在整个仓库里没有残留引用；未提交 diff 里的测试与文档不再声称旧行为（“不一致”“保留窗口”“当日无涨停股票”）。
5. **用例是否空转**：第二节列的每个新增或改动的用例，各删掉它钉住的那一行代码，确认变红；参数化新加的两行各钉住什么；`test_empty_pool_on_a_covered_day_is_no_data` 等三条断言整句文案相等，这样的钉法合不合适，你判断。
6. **既有用例没有被放松**：相对 HEAD，`TestProviderZtPool`、`TestLiveSmokeZtPool`（只换了一行样例文字）之外的类一条断言没变；相对第 2 轮删掉的用例逐条看是什么、该不该删；没有 `xfail`、`skip`、改 pytest 配置。
7. **离线性与数字**：卡的门禁拦下的次数应是 0；冒烟清单是 76 与 27；相关 26 个文件只有那两条既有失败、拦下 62 次。候选新增或改动的用例有任何一次外连尝试，就算发现。`proto/mutation-r3.txt` 里的 22 个，至少把 Q01 至 Q05 与三个较早的各做一遍，确认变红并报出是哪条。
8. **文档与事实**：`task.md` 第 9 节的表格与数字能不能从原始响应里对上（请求数：`curl` 24 加 14 加 1 等于 39，两次真实方法各 7 次，合计 53）；TASKS.md 与 DEVLOG 里本卡的说法与代码是否一致；三轮的来龙去脉有没有走样；`git diff -- docs/TASKS.md docs/DEVLOG.md` 里实际有什么，与本说明第一节说的是否一致。
9. **既有约束**：`cn_akshare` 主路径、`interface.py`、prompts 没有改；没有调用模型；`.zcode/rules/` 没有改。
10. 三个视角再走一遍：实现者；用户操作（显式指定过去交易日而 AKShare 一路失败；盘前以当天为分析日；周末；盘中）；风控与数据真实性（会不会把别的日子的池子标成请求日；认不出的响应会不会被当成正常；无数据会不会被报成有数据；证据里的 vendor 会不会错）。
11. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，落实到每一条命令**：所有 pytest 命令带 `-p nonet_plugin`；探针里先把 `requests.get` 替换成假的，或者用同一个护栏并先断言它已生效；护栏不要放行任何地址（本机代理就在 127.0.0.1:7897 上）。不要跑 `curl`、`scripts/run_live_smoke.py`、运行档案 `proto/` 下的任何脚本（`daytime_*`、`probe_candidate.py.txt`、`gates_r3.sh.txt`、`mutate_r3.py.txt` 都只是主会话跑过的记录）；白天核对由主会话做完了，你只读它的原始输出。不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里，跑完删掉；仓库是 editable 安装（命名空间包，没有 `__init__.py`），仓库外脚本要把副本路径放到 `sys.path` 最前，探针进程开跑前断言 `tradingagents` 解析到副本——主会话今天第一次跑探针时就被这一条拦下过，用 `python -S` 并手动加上 site-packages 才避开导入钩子；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。
- 在仓库工作树里不要跑任何测试。不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围/留给别的卡”的事项（盘中的池子是未定型的快照而表头没有说明——归 `UPSTREAM-1211-001`；卡面“保留窗口约一个月”不准——新文案不写天数，卡面没有改；涨跌幅不取整；`interface.py` 的 `_STRUCTURED_FAILURE_MARKERS`；`NO_PROXY` 的既有行为；`source_catalog.py` 里过时的字段与说明；主路径的日期口径；既有的联网用例；第 2 轮那条“`pool` 里的项缺键时仍返回有数据”的建议级），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-18 11:48，本机时间 11:48，不在每天 14:00 到 18:00 的时段内。孟本人今天 11:0x 在主会话里说“白天复跑 DATA-015-R1 的三条 curl”。返工与这一轮复审是主会话在这句话之上自己加的，已随进度告诉孟，但孟没有明确说过“再复审一轮”；是否算数由你自己判断。与这张卡有关的授权是那句原话，以及此前（2026-12-16 19:1x）“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”（那一段的时限已经过了）。
