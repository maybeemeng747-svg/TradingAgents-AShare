# 独立复审派发说明 r1 —— DATA-015-R1（涨停池 cn_astock 兜底失效补修）

## 一、复审对象

相对 HEAD（`5dd6937`）的未提交 diff。代码五个路径：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`get_zt_pool` 重写，直接走 push2ex；模块级加 `_ZT_POOL_RETENTION_DAYS`、`_zt_pool_day`；指纹 `c5fc78d7dd63cf15…`）
- `tradingagents/graph/data_collector.py`（`_infer_source_status` 加三个判断；指纹 `c6e6b2a59f98480b…`）
- `tradingagents/dataflows/live_smoke.py`（`_smoke_single_endpoint` 的无数据判断加上涨停池的标记；指纹 `eaf912576a39a3dc…`）
- `tradingagents/dataflows/fixture_replay.py`（两份夹具的示例文字；指纹 `50b14e7b491ec740…`）
- `tests/test_data015_zt_pool.py`（`TestProviderZtPool` 整类重写、`TestLiveSmokeZtPool` 加一条；指纹 `f1db77fd05b88f36…`）

`cn_akshare` 主路径、后端 API、`tradingagents/agents/` 没有改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡的状态、换序与范围的补记）、`docs/DEVLOG.md`（本卡条目，第 1 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/DATA-015-R1-20261217-044318/`（主会话的自述，不是证据；`task.md` 第 2 节是事实、修法与范围说明，第 3 节是原型验证，`round1/` 是五个文件的副本，`proto/` 里是门禁、相关文件、变异的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### DATA-015-R1:`。这是第 1 轮复审：PASS 也**不立刻入库**——验收里还有一条“白天复跑三条核对命令”，要等白天做完才提交；FAIL 就返工再复审（最多两轮）。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **事实**（2026-12-11 午夜实测，记录在 `docs/DEVLOG.md` 2026-12-11 条）：datacenter 报表 `RPTA_WEB_ZTZS_ZTPOOL` 已下线（`9501 报表配置不存在`）；push2ex 按原参数回 `rc 102`，`ut` 残缺与缺分页参数是两个独立原因，只补一样是 102 与 205，都补才 `rc 0`。这些主会话本夜**没有重测**（夜间不做联网核对），你也不用测——按离线处理，把它放在“未覆盖”里。
2. **修法**：`get_zt_pool` 直接走 push2ex，请求形状与 AKShare 1.18.30 相同；`rc` 非 0 或 `data` 不是字典 → `ZT_POOL_FAILED`（写明 `rc`）；请求日期晚于 `qdate` → `ZT_POOL_NORMAL_NO_DATA: 当日数据未更新（接口最新可用日是 …）`；空池且早于约一个月的保留窗口 → `ZT_POOL_NORMAL_NO_DATA: 该日期早于接口的保留窗口（…）`；空池 → `ZT_POOL_NORMAL_NO_DATA: 当日无涨停股票（…）`；有数据 → `ZT_POOL_HAS_DATA: 涨停池（Eastmoney push2ex，共 N 只，数据日 {qdate}）：` 加最多 30 行。
3. **范围**：卡的执行约束写的是“只改 cn_astock 的涨停池兜底、相关测试与冒烟清单”，并要求“核对 `data_collector._infer_source_status` 对新文案的分类”。核对下来分类器对涨停池的三种标记没有显式判断，无数据的文字会被判成 `HAS_DATA`（既有缺口，原先因为总是落进 FAILED 而走不到；本卡之后“当日数据未更新”会经常出现），所以加了三个判断；冒烟清单那边原先只认龙虎榜的无数据标记，涨停池的无数据会被报成 OK 且有数据，所以加了一个条件。这两处主会话认为在卡的意图之内，已在卡上补记；你认为不该这样扩，就算发现。
4. **原型里的数字**：卡的门禁三个文件改动前 211 passed、改动后 225 passed；相关 26 个测试文件改动前 `2 failed, 1748 passed`、改动后 `2 failed, 1762 passed`（两条失败改动前后相同，是找不到名为 `python` 的可执行文件）；10 个变异全部变红。
5. **没有动的**：`source_catalog.py` 里 fallback 条目的 `fields` 与 `notes` 还是 datacenter 时代的描述（没有代码消费，不在卡面范围，报孟）；`NO_PROXY` 是模块级共享字典，`requests` 会把环境里的代理设置就地并进去（既有行为，`http`/`https` 两个键仍是 `None`）。

## 三、你自己要重跑的门禁

全部在 `mktemp -d` 的临时副本里、用副本自己的 `scripts/isolated_pytest.sh`、`PYTHON` 指向仓库的 `.venv/bin/python`：

1. `scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py`（主会话：225 passed）
2. `scripts/isolated_pytest.sh tests/test_data_p1_astock_live_smoke.py`（主会话：76 passed）
3. `scripts/isolated_pytest.sh` 加上 `proto/related-files-r1.txt` 里列的 26 个文件（主会话：2 failed, 1762 passed，两条既有失败）
4. `git diff --check`
5. 五个文件各自 `python -m py_compile`

## 四、必须做的检查

1. **请求形状**：对 `requests.get` 的调用逐项核对 URL、七个参数、`timeout`、`proxies`、`Referer`、`User-Agent`；`date` 两种写法（带横线、不带）发出去的都是八位数字；datacenter 的辅助函数不再被这个方法调用。
2. **五种返回各自的文案与分类**：`data` 为 null、`rc` 非 0、空池、请求日期晚于 `qdate`、正常返回——逐个用 `_infer_source_status`（`DataCollector._infer_source_status`）与 `tradingagents/dataflows/interface.py` 的 `_is_failure_result`（或它的失败模式表）实测：失败文案要触发继续降级，无数据文案不能触发降级、也不能被判成有数据。`qdate` 缺失、格式不对、`pool` 不是列表、响应体不是字典、响应体不是 JSON、请求抛异常——各自返回什么，有没有抛出方法的。
3. **下游还有谁按文字消费这段返回**：`tradingagents/agents/analysts/social_media_analyst.py`（把它拼进提示词）、`tradingagents/dataflows/evidence_contract.py`（`zt_pool` 的证据契约）、`tradingagents/dataflows/fixture_replay.py`、`tradingagents/dataflows/live_smoke.py`、`tradingagents/dataflows/evidence_coverage_audit.py`、`tradingagents/graph/data_collector.py` 的完整性判定——新文案在哪一处会被认错。
4. **采集器那三个判断的位置对不对**：它们排在哪些通用规则之前、之后；有没有别的字段的文案会误命中 `ZT_POOL_` 标记（或反过来，涨停池的文案先被别的规则截走）。
5. **冒烟清单那一行**：改之前涨停池的无数据文案被报成什么，改之后呢；龙虎榜、别的端点的结果有没有被改变（`tests/test_data_p1_astock_live_smoke.py` 之外，再看 `_smoke_single_endpoint` 的其它调用方）。
6. **用例是否空转**：变异至少——`ut` 用回残缺值；去掉 `pagesize`；请求日期晚于 `qdate` 时不再按“未更新”处理；`data` 为 null 不再是失败文案；采集器去掉三个判断；冒烟清单把无数据报成 OK；忽略保留窗口；日期带着横线发出去。逐个确认有变红的用例并报出是哪条。主会话的结果在 `proto/mutation-r1.txt`，你要自己得一遍。
7. **合跑**：卡的门禁单跑是绿的；把相关文件合在一起跑一次，看有没有顺序或共享状态造成的红（主会话合跑时抓到过一处：`NO_PROXY` 被别的测试文件发过的真实请求并进了环境代理设置，新用例原先断言整个字典相等，已改成只断言 `http`、`https` 两个键）。
8. **既有用例没有被放松**：`TestProviderZtPool` 之外的类相对 HEAD 一条断言没改；删掉的用例都是只为已下线的 datacenter 路径写的（逐条看删掉了什么）；没有 `xfail`、`skip`、改 pytest 配置。
9. **卡面禁区**：`cn_akshare` 主路径没有改；没有调用模型；没有联网。
10. **文档**：卡的补记（换序、范围）、DEVLOG、`task.md` 的说法与事实是否一致；数字（211、225、26 个文件、1748、1762、10 个变异）对不对。
11. 三个视角再走一遍：实现者；用户操作（AKShare 一路失败时情绪分析师拿到的是兜底数据还是失败文案；盘前以当天为分析日时拿到的是“未更新”还是前一天的池子）；风控与数据真实性（会不会把前一天的池子标成当天；无数据会不会被报成有数据）。
12. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口，这条要落实到探针的每一行**：这张卡的代码一跑真实方法就会去请求东财——探针里必须先把 `requests.get`（`tradingagents.dataflows.providers.cn_astock_provider.requests.get`）替换成假的，或者直接在脚本里替换 socket 的 `getaddrinfo`、`create_connection`、`connect`、`connect_ex`；**探针脚本的第一步是断言护栏已经生效**（检查这几个入口已不是原函数，并用回环地址自测），不成立就中止，不要依赖 `sitecustomize` 自动加载。不要跑 `curl`、`scripts/run_live_smoke.py` 或任何会真实请求数据端点的东西；联网核对由主会话白天做。不得访问任何模型厂商。
- 只读；实验只在 `mktemp -d` 的临时副本里做，临时文件也只放在那个目录里，跑完删掉。副本里跑测试用副本自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`。仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；探针进程开跑前断言 `tradingagents` 解析到副本。副本配方：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc" \
  bash scripts/isolated_pytest.sh tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py -q --no-header -p no:cacheprovider   # 225 passed
```
- 在仓库工作树里不要跑任何测试。不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“没有处理/不在本卡范围/留到白天”的事项（联网核对、`source_catalog.py` 里过时的字段与说明、`NO_PROXY` 的既有行为、主路径的日期口径），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 04:46，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。
