# 独立复审派发说明 r4 —— DATA-015-R1（第 3 轮复审 FAIL 后的返工；规则里的第 1 轮）

第 3 轮复审（2026-12-18 11:48 至 12:31，报告 `docs/reviews/DATA-015-R1-20261218-r3-independent-review.md`）判 FAIL：一条 P2 是用例缺口（真实接口的 `qdate` 是 JSON 整数，用例夹具全是字符串，`_zt_pool_day` 改成只认字符串门禁仍全绿），两条建议级（表头总数与只列前 30 行没有用例；docstring 把没有观察到的情形写成事实）。这一轮是修复后的复审，属于规则里“判 FAIL：修复后重新测试、重新派发复审，最多两轮”的第 1 轮。孟 12:1x 说“高峰期的话停止开发 你记一下”，主会话 12:40 停工、18:05 续工；返工在副本里做完，实现工落地后派这一轮。

**全程不联网**：`proto/` 下带 `daytime`、`resume_evening` 的脚本和 `probe_candidate.py.txt` 会发真实请求，**只读不运行**。

## 一、复审对象

相对 HEAD（`0e34f7d`）的未提交 diff。代码五个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`get_zt_pool`；指纹见 `round4/target-sha256.txt`）
- `tradingagents/graph/data_collector.py`、`tradingagents/dataflows/live_smoke.py`（与第 2 轮逐字节相同）
- `tradingagents/dataflows/fixture_replay.py`（空池夹具的示例文字）
- `tests/test_data015_zt_pool.py`

相对第 3 轮候选（整文件在 `round3/`），第 4 轮改了 provider、tests、fixture_replay 三个文件；第 4 轮的五个文件在 `round4/`。`cn_akshare` 主路径、后端 API、`tradingagents/agents/`、`tradingagents/dataflows/interface.py` 没有改——请你自己用 `git status` 与 `git diff` 核实。文档：`docs/TASKS.md`（本卡的状态行、登记里的补记 (5)、复审记录末尾的“白天核对”“第 3 轮返工”“第 3 轮复审”“第 4 轮返工”几段）、`docs/DEVLOG.md`（本卡条目）、运行档案 `docs/task_runs/DATA-015-R1-20261217-044318/`（`task.md` 第 9 至 11 节是主会话的自述，不是证据；`worker-brief-r4.md`；`*-worker-r4.txt`、`*-review-r4.txt` 是守卫快照；`gate-worktree-r4.txt`）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

## 二、这一轮改了什么（主会话的说法；请你在代码里核实）

1. **第 3 轮的 P2**：`tests/test_data015_zt_pool.py` 的 `TestProviderZtPool` 新增 `test_qdate_as_a_json_number_is_read`（参数化六行：`qdate` 用整数，覆盖当天有数据、过去交易日有数据、未更新、过去交易日空池、当天空池、缺代码的项失败）、`test_zt_pool_day_reads_the_number_the_endpoint_sends`（直接断言 `_zt_pool_day(20261218)`）、`test_item_shaped_like_the_real_answer_is_listed`（用存档响应里的一项原文：16 个键、数值不是字符串、一个嵌套对象）、`test_a_code_sent_as_a_number_is_accepted`；参数化分类用例加两行（整数 `qdate` 的有数据；缺代码的项是失败）。
2. **表头总数与 30 行上限**：新增 `test_header_counts_the_whole_pool_and_rows_stop_at_thirty`（35 行的池子：表头“共 35 只”，明细 30 行）。这一条把现有行为钉住了（表头写总数、只列前 30 行，与 HEAD 相同）。
3. **docstring 与注释**：`get_zt_pool` 的 docstring 和空池分支上的注释只写实测到的事——空池出现在周末与 11-30 之前；11-30 是 2026-12-18 当时最早还有池子的一天，往回数第 15 个交易日；不再写“当日没有涨停股也回空池”“两三周”。空池的用户可见文案也改成不替接口下断言：`接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。` 夹具、冒烟样例与四处用例同步。
4. **第 2 轮留下的建议级**（第 3 轮复审员说“这一轮反正要再复审，本可以顺手补上”）：`pool` 里有任何一项的代码（`c`）不是六位数字（缺失、空白、`None`、带后缀、列表等），返回失败文案 `ZT_POOL_FAILED: …响应里的 pool 有读不出代码的项。`；一项不合规则整个池子按失败处理（认不出就失败，与卡面一致）。用例：`test_pool_item_without_a_readable_code_is_a_failure`（参数化八行）、`test_one_item_without_a_code_fails_the_whole_pool`。主会话离线核对过存档：`proto/daytime-bodies-20261218.txt` 里 42 个响应体中带池子的那些共 1436 个池子项（37 个 `rc` 为 0 的响应体），`c` 全是六位数字的字符串，键集合只有一种。
5. 其余与第 3 轮相同（请求日期校验、请求形状、`rc` 与 `data` 的判断、`qdate` 读不出就失败、`pool` 不是列表或有不是对象的项就失败、请求日晚于 `qdate` 的“当日数据未更新”、数据日写请求日期）。
6. 主会话在副本里的数字（`proto/gate-copy-r4.txt`、`smoke-copy-r4.txt`、`related-after-r4.txt`、`mutation-r4.txt`）：卡的门禁 270 passed、拦下 0 次；冒烟清单 76 passed、拦下 27 次；相关 26 个文件 2 failed、1807 passed、拦下 62 次；28 个变异全部变红（第 3 轮的 22 个，加第 3 轮复审员存活的三个——只认字符串的 `qdate`（X11，10 条红）、只列两行（X14）、表头写已列行数（X15）——和代码检查的三个：去掉检查（X16，11 条红）、任何非空代码都放行（X17，3 条红）、只查第一项（X18））。第 4 轮候选的真实方法（`proto/probe-r4-candidate-20261218.txt`，18:21 至 18:22）：12-18 回 50 只、12-17 回 48 只、11-30 回 226 只，数据日都是请求日期；12-13（周日）回空池文案；12-21 回“当日数据未更新”。你要自己得一遍。
7. **收盘后的采样**（18:05，`X-full-*` 三个响应体，已并入 `proto/daytime-bodies-20261218.txt`、`daytime-check-20261218.log`、`daytime-summary-20261218.txt`）：请求 12-18 回 50 只（盘中是 41 到 43 只），12-17 仍是 48 只，12-19（周六，未来）回 50 只、字节数与 12-18 相同；`qdate` 收盘后仍是 20261218。

## 三、你自己要重跑的门禁（全部带护栏）

照第 2、3 轮的配方建副本，把护栏放进去：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
export PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc"
```

之后每条 pytest 命令都带 `-p nonet_plugin`，并把护栏所在目录放进 `PYTHONPATH`（`PYTHONPATH="$COPY/docs/task_runs/DATA-015-R1-20261217-044318/guard"`）：

1. `bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：270 passed，拦下 0 次）
2. `bash scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：76 passed，末尾 `TA_NONET_GUARD: blocked attempts = 27`）
3. 同上加 `proto/related-files-r1.txt` 里列的 26 个文件（主会话：2 failed, 1807 passed，两条是找不到名为 `python` 的可执行文件；拦下 62 次）
4. `git diff --check`
5. 五个文件各自 `python -m py_compile`（产物放临时目录）

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。探针脚本同样：第一步断言护栏已生效，不成立就中止，不依赖 `sitecustomize`。副本是从工作树复制的（带着第 4 轮候选），不要用 `git stash` 之类的办法还原。

## 四、必须做的检查

1. **第 3 轮的 P2 是否真的收口**：把 `_zt_pool_day` 改成只接受字符串（你第 3 轮的 X11），确认现在有用例变红并报出是哪几条；把存档的 `rc` 为 0 的响应体（现在多了收盘后三个）在打桩 `requests.get` 的情况下逐个喂给候选，核对分类——交易日有数据、周末与 11-27 及更早是空池文案、未来日期是未更新——没有一个是失败文案。
2. **新的代码检查**：“六位数字”这条规则对不对？会不会误伤真实代码（存档里 1436 项全是六位数字字符串；北交所代码也是六位）？`c` 缺失、空白、`None`、带后缀、列表、字典各自的去向；一项不合规则整个池子按失败处理，你认为对不对（另一个选项是丢掉那一项）？代码是数字而不是字符串时被接受，合适吗？
3. **空池文案**：只说可能性、不下断言，是否如实；不含 `_FAILURE_RESULT_PATTERNS` 里任何一项；`_infer_source_status` 判成 `NORMAL_NO_DATA`；冒烟清单报 `NORMAL_NO_DATA`、`has_data` 为假；夹具里的空池示例文字与 provider 在同样输入下的输出是否一致（夹具用当天日期）。
4. **docstring 与证据**：逐句对照——"fourteen earlier trading days each answered a different pool"、"2026-11-30 was the oldest day still answering a pool, fifteen trading days back"、"An empty pool was seen for weekends and for days before 2026-11-30"，哪些是实测、哪些不是。
5. **用例是否空转**：这一轮每个新增用例，各删掉它钉住的那一行代码，确认变红；`test_header_counts_the_whole_pool_and_rows_stop_at_thirty` 钉住的是现有行为，把 30 改成 35 应当变红。
6. **既有用例没有被放松**：相对 HEAD，`TestProviderZtPool`、`TestRawEvidenceNamesTheVendorThatAnswered`、`TestLiveSmokeZtPool` 之外的类一条断言没变；相对第 3 轮，除空池文案的同步之外没有改动既有断言；没有 `xfail`、`skip`、改 pytest 配置。
7. **离线性与数字**：卡的门禁拦下的次数应是 0；冒烟清单是 76 与 27；相关 26 个文件只有那两条既有失败、拦下 62 次；候选新增或改动的用例有任何一次外连尝试，就算发现。`proto/mutation-r4.txt` 里的 28 个，至少把 X11、X14 至 X18 与三个较早的各做一遍。
8. **文档与事实**：`task.md` 第 9 至 11 节的表格与数字能不能从原始响应体里对上（请求总数：`curl` 39 加收盘后 3 等于 42，真实方法 7 加 7 加 5 等于 19，合计 61）；TASKS.md 与 DEVLOG 里本卡的说法与代码是否一致；`git diff -- docs/TASKS.md docs/DEVLOG.md` 里实际有什么，与本说明第一节说的是否一致；三轮的来龙去脉有没有走样。
9. **既有约束**：`cn_akshare` 主路径、`interface.py`、prompts 没有改；没有调用模型；`.zcode/rules/` 没有改。
10. 三个视角再走一遍：实现者；用户操作（显式指定过去交易日而 AKShare 一路失败；盘前以当天为分析日；周末；盘中；接口字段改名时）；风控与数据真实性（会不会把别的日子的池子标成请求日；认不出的响应会不会被当成正常；无数据会不会被报成有数据；证据里的 vendor 会不会错）。
11. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，落实到每一条命令**：所有 pytest 命令带 `-p nonet_plugin`；探针里先把 `requests.get` 替换成假的，或者用同一个护栏并先断言它已生效；护栏不要放行任何地址（本机代理就在 127.0.0.1:7897 上）。不要跑 `curl`、`scripts/run_live_smoke.py`、运行档案 `proto/` 下的任何脚本（`daytime_*`、`resume_evening.sh.txt`、`probe_candidate.py.txt`、`gates_r4.sh.txt`、`mutate_r4.py.txt` 都只是主会话跑过的记录）；不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里，跑完删掉；仓库是 editable 安装（命名空间包，没有 `__init__.py`），仓库外脚本要把副本路径放到 `sys.path` 最前，探针进程开跑前断言 `tradingagents` 解析到副本；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。
- 在仓库工作树里不要跑任何测试。不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围/留给别的卡”的事项（盘前的 `qdate` 何时翻到当天没有观察；盘中的池子是未定型的快照而表头没有说明——归 `UPSTREAM-1211-001`；卡面实现要点第 2 条的字面与代码不一致——入库时改准；涨跌幅不取整；`interface.py` 的 `_STRUCTURED_FAILURE_MARKERS`；`NO_PROXY` 的既有行为；`source_catalog.py` 里过时的字段与说明；主路径的日期口径；既有的联网用例），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-18 傍晚，本机时间 18:27，不在每天 14:00 到 18:00 的时段内。孟本人在主会话里说过两句与这张卡有关的话：今天 11:0x“白天复跑 DATA-015-R1 的三条 curl”，12:1x“高峰期的话停止开发 你记一下”。主会话 12:40 停工、18:05 续工；续工、返工与这一轮复审都是规则里的既定步骤，孟没有再说别的，是否算数由你自己判断。
