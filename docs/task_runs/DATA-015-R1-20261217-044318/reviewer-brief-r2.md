# 独立复审派发说明 r2 —— DATA-015-R1（涨停池 cn_astock 兜底失效补修）

这是第 2 轮复审，也是规则允许的最后一轮：第 1 轮判了 FAIL，这是返工之后的候选。PASS 的处置与别的卡不同——这张卡的验收里还有一条“白天复跑三条核对命令”，所以 PASS 也**不立刻入库**：候选留在工作树，等白天核对之后再提交；再 FAIL 就停下标 `NEEDS_HUMAN`，报孟。第 1 轮的报告在 `docs/reviews/DATA-015-R1-20261217-r1-independent-review.md`，里面的事实同样要你自己再得一遍。

**这一轮的门禁里有一条必须带离线护栏跑，见第三节。** 第 1 轮复审员在这个上面栽过：它按第 1 轮派发说明重跑冒烟清单文件与相关 26 个文件，那两组里有既有的联网用例，它前几次不带护栏、后两次护栏放行回环地址（本机代理在 127.0.0.1:7897）也没拦住，合计约 370 次真实请求。主会话与实现工第 1 轮也不知道这两条门禁会联网（带这类用例的运行 9 次，折算约 413 次）。这一轮不要再发生：**任何 pytest 命令都带 `-p nonet_plugin`**，卡的门禁那三个文件本身离线，带着护栏跑也没有坏处。

## 一、复审对象

相对 HEAD（`5dd6937`）的未提交 diff。代码五个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`get_zt_pool`：直接走 push2ex，认不出就失败；模块级 `_ZT_POOL_RETENTION_DAYS`、`_zt_pool_day`；指纹见 `round2/target-sha256.txt`）
- `tradingagents/graph/data_collector.py`（`_infer_source_status` 加三个判断；`build_raw_evidence` 给 `zt_pool` 加一个写实际命中 vendor 的分支）
- `tradingagents/dataflows/live_smoke.py`（`_smoke_single_endpoint` 的无数据判断加上涨停池的标记）
- `tradingagents/dataflows/fixture_replay.py`（两份夹具的示例文字）
- `tests/test_data015_zt_pool.py`（`TestProviderZtPool` 整类重写、新增 `TestRawEvidenceNamesTheVendorThatAnswered`、`TestLiveSmokeZtPool` 加一条）

相对第 1 轮候选，返工改了三个文件（provider、collector、tests），`live_smoke.py` 与 `fixture_replay.py` 没变；第 1 轮的五个文件在运行档案的 `round1/`，第 2 轮的在 `round2/`。`cn_akshare` 主路径、后端 API、`tradingagents/agents/`、`tradingagents/dataflows/interface.py` 没有改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡的状态、登记里的换序、范围与返工补记、复审记录）、`docs/DEVLOG.md`（本卡条目；第 2 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/DATA-015-R1-20261217-044318/`（主会话的自述，不是证据；`task.md` 第 2 节是事实、修法与范围，第 3、4 节是第 1 轮的验证与落地，第 5 节是第 1 轮复审与返工，第 6 节是返工后的验证；`proto/` 里是两轮的门禁、相关文件、变异的输出与补丁、变异脚本；`guard/nonet_plugin.py` 是离线护栏）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### DATA-015-R1:`。领卡用的是 `write-status`（pick order 里它本来排第一）。

## 二、第 1 轮的发现与返工（主会话的说法，供定位，不是证据）

1. **P2：响应认不出时被归成正常状态** → `get_zt_pool` 改成认不出就失败：请求日期不是纯日期写法（None、空串、带尾巴的字符串、不存在的日期）→ `ZT_POOL_FAILED`“请求日期认不出”，不发请求；`qdate` 读不出来 → `ZT_POOL_FAILED`“响应里没有可识别的数据日”；`pool` 不是列表、或有不是对象的项 → `ZT_POOL_FAILED`。只有 `qdate` 等于请求日期才返回 `ZT_POOL_HAS_DATA`。请求日期晚于 `qdate` → 照旧“当日数据未更新”；请求日期早于 `qdate` 而池非空 → `ZT_POOL_FAILED`“接口返回的数据日与请求日期不一致”（这是第 1 轮复审员对那条 unconfirmed P3 给的稳妥做法：卡面说 `qdate` 是接口最新可用日、实现把它当数据日写进表头，哪个口径成立要白天核对，这样做两种口径下都不会把别的日子的池子当成当天）；请求日期早于 `qdate` 而池为空 → 照旧按保留窗口分。`_zt_pool_day` 放宽到认 `20261216 00:00:00` 这种带钟点的写法（只取开头的八位日期），其余照旧。
2. **P2：用例空转** → 加了对应用例：`rc` 非 0 且数据看起来可用；保留窗口的边界（31 天前仍在窗口内、32 天前在窗口外，钉住常量）；以及上面每一条新分支各至少一条。删掉了钉住 fail-open 路径的 `test_missing_qdate_still_answers`。参数化分类用例加两行（`qdate` 缺失、`pool` 为 null 都是失败文案、`_is_failure_result` 为真）。
3. **P2：证据里的 vendor 写错** → `build_raw_evidence` 给 `zt_pool` 加一个分支，与 lhb、announcements 等同类分支一个写法：有当前提供方的结果时 `entry["vendor"]` 写 `provider_hits` 里实际命中的那一家。主会话说结果是 vendor=cn_astock、endpoint=`push2ex.eastmoney.com/getTopicZTPool`（目录里登记的兜底端点）、fallback_from=cn_akshare。这一处超出卡面字面的范围，已在卡上补记。
4. **P2：门禁不是离线的** → 文档改准；返工后的所有运行都带 `guard/nonet_plugin.py`（socket 级护栏：`socket.socket.connect`、`connect_ex`、`socket.create_connection`、`getaddrinfo` 全部替换，导入时用回环字面量自测，不生效就中止，退出时打印拦下的次数）。那几条既有的联网用例本身不在本卡范围（归 TEST-HYGIENE-005 那张 proposed 卡）。
5. **P3**：`date.replace` 挪到 try 外面 → 已随第 1 条改掉（请求日期先校验）。没有改的两条（报孟）：`ZT_POOL_FAILED` 不在 `interface.py` 的 `_STRUCTURED_FAILURE_MARKERS` 里，两条路都失败时 `route_to_vendor` 抛 RuntimeError、`rc` 到不了下游；`NO_PROXY` 在有 `ALL_PROXY` 的环境里实际走本机代理（文档已改准，不再说“不影响走直连”）。
6. **返工后的数字**（主会话在干净导出的副本上，`proto/gate-copy-r2a.txt`、`gate-copy-r2b.txt`、`related-after-r2.txt`、`mutation-r2.txt`、`mutation-r2-m03.txt`）：卡的门禁 `248 passed`；冒烟清单带护栏 `76 passed`、拦下 27 次；相关 26 个文件带护栏 `2 failed, 1785 passed`、拦下 62 次；21 个变异全部变红（第 1 轮的 9 个、第 1 轮复审员存活的 6 个、新分支 6 个）。你要自己得一遍。

## 三、你自己要重跑的门禁（全部带护栏）

先照这个配方建副本，再把护栏放进去：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cp "$COPY/docs/task_runs/DATA-015-R1-20261217-044318/guard/nonet_plugin.py" "$COPY/"
cd "$COPY"
export PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc"
```

之后每条 pytest 命令都加 `-p nonet_plugin`（护栏在副本根目录，`python -m pytest` 会把它加进 `sys.path`）：

1. `bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：248 passed）
2. `bash scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py -q --no-header -p no:cacheprovider -p nonet_plugin`（主会话：76 passed，末尾 `TA_NONET_GUARD: blocked attempts = 27`）
3. 同上加 `proto/related-files-r1.txt` 里列的 26 个文件（主会话：2 failed, 1785 passed，两条是找不到名为 `python` 的可执行文件；拦下 62 次）
4. `git diff --check`
5. 五个文件各自 `python -m py_compile`（产物放临时目录）

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。探针脚本同样：第一步断言护栏已生效，不成立就中止，不依赖 `sitecustomize`。

## 四、必须做的检查

1. **第 1 轮的四条 P2 是否真的收口**：把你第 1 轮存活的变异各再做一遍——不看 `rc`、保留窗口改成 3 天、`pool` 不是列表当空池、`qdate` 读不出时拿请求日期顶替、请求日期不检查与只拒 None——逐个确认现在有用例变红并报出是哪条。再想第 1 轮没有试过的：`qdate` 在响应里是数字而不是字符串；`pool` 是空字典；`data` 是列表；`rc` 是字符串 `"0"` 或浮点 `0.0`；请求日期是 `"20261216 00:00:00"`；时区与跨日；响应里 `qdate` 等于请求日期但 `pool` 里混着别的日期的股票（接口层面能否出现，你判断）。
2. **“只在 `qdate` 等于请求日期时返回有数据”这条规则的代价**：请求更早的交易日而池非空现在一律失败。如果线上 `qdate` 真像卡面写的那样“恒为最新可用日”，这条规则会让“分析日早于最新交易日”的每一次分析都拿到失败文案。主会话认为这比把别的日子的池子当成当天稳妥，白天核对后再定；你认为这个取舍不该这样做，就算发现。
3. **证据里的 vendor**：用采集器真实的取数路径（第 1 轮你用 `_run_bounded_fetch` 只跑 `zt_pool` 的那个探针）再做一遍：主路径抛错、兜底回正常池时 `build_raw_evidence` 的 vendor、endpoint、fallback_from 各是什么；“未更新”与“空池”两种文案呢；主路径正常时呢；两条路都失败时呢。`_vendor_for("zt_pool")` 在 `provider_hits` 没有这个键时返回什么。别的键有没有被这个分支误伤。
4. **用例是否空转**：第二节第 2 条列的每个新用例，各删掉它钉住的那一行代码，确认变红；`TestRawEvidenceNamesTheVendorThatAnswered` 三条各自钉住什么（把 collector 里那个分支删掉，哪几条红）。
5. **既有用例没有被放松**：相对 HEAD，`TestProviderZtPool` 之外的类一条断言没变；删掉的用例逐条看是什么；没有 `xfail`、`skip`、改 pytest 配置。
6. **离线性**：卡的门禁那三个文件带护栏跑，拦下的次数应是 0；冒烟清单文件带护栏是 76 passed、拦下 27 次（既有联网用例 `TestAcceptanceDataP1AstockLiveSmoke::test_max_three_symbols`）；相关 26 个文件带护栏只有那两条既有失败。如果你发现候选里新增或改动的用例有任何一次外连尝试，就算发现。
7. **文档**：卡的补记与复审记录、DEVLOG、`task.md` 的说法与事实是否一致——尤其“认不出就失败”那段与代码是否逐条对得上、数字（248、76、27、1785、62、21 个变异）对不对、第 1 轮指出的三处（“分四种”实际五种、把已在 HEAD 的补记算进未提交 diff、“两条门禁都是离线的”）是否都改了；对第 1 轮报告的转述有没有走样；主会话自己记的那笔联网账（9 次运行、约 413 次）能不能从运行档案的输出里对上。
8. **既有约束**：`cn_akshare` 主路径、`interface.py`、prompts 没有改；没有调用模型；全程离线。
9. 三个视角再走一遍：实现者；用户操作（AKShare 一路失败时情绪分析师拿到的是兜底数据、无数据文案还是失败文案；盘前以当天为分析日；分析日早于最新交易日；收盘后）；风控与数据真实性（会不会把别的日子的池子标成当天；认不出的响应会不会被当成正常；无数据会不会被报成有数据；证据里的 vendor 会不会再说错）。
10. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，这一轮要落实到每一条命令**：所有 pytest 命令带 `-p nonet_plugin`；探针里先把 `requests.get`（`tradingagents.dataflows.providers.cn_astock_provider.requests.get`）替换成假的，或者用同一个护栏（把 `guard/nonet_plugin.py` 所在目录放进 `PYTHONPATH` 后 `import nonet_plugin`，它导入时就自测）；**探针脚本的第一步是断言护栏已经生效**，不成立就中止，不要依赖 `sitecustomize` 自动加载；护栏不要放行任何地址——本机的代理就在回环地址 127.0.0.1:7897 上，放行回环等于放行出网。不要跑 `curl`、`scripts/run_live_smoke.py` 或任何会真实请求数据端点的东西；联网核对由主会话白天做。不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里，跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前，探针进程开跑前断言 `tradingagents` 解析到副本；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。
- 在仓库工作树里不要跑任何测试。不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围/留到白天”的事项（联网核对与 `qdate` 的真实口径、`interface.py` 的 `_STRUCTURED_FAILURE_MARKERS`、`NO_PROXY` 的既有行为、`source_catalog.py` 里过时的字段与说明、主路径的日期口径、既有的联网用例），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 第 1 轮已经提过、返工没有改、主会话也没有承诺要改的事项，放在“未覆盖”里，不重复计成发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 05:37，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。本轮是规则里“FAIL 后返工再复审，最多两轮”的第 2 轮。
