# 独立复审派发说明 r1 —— UPSTREAM-1208-005-R2（八句失败文案不被识别为失败，P2）

第 1 轮复审。主会话 2026-12-20 20:40 领卡；候选在仓库外副本上做完、由实现工原样落到工作树，主会话核验后才派出这一轮。

现在是本机时间 21:22（周日），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**。

## 一、复审对象

相对 HEAD（`b39bc7c`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/interface.py`（指纹 `967a64a7…`）
- `tradingagents/graph/data_collector.py`（`4af97a5d…`）
- `tests/test_upstream_1208_005_r2_failure_texts.py`（新文件，未跟踪，`f27abefd…`）

三个文件的指纹见 `round1/target-sha256.txt`，范围指纹 `scope-before-review-r1.txt`（DIGEST `26270589…`）。实现工落盘后主会话核验过（`task.md` 第 6 节）：三个文件与副本上做过全量对照的候选逐字节相同，主会话在工作树里重跑两批的数字与下面第三节相同。

文档：`docs/TASKS.md`（本卡的标题、描述、优先级、状态行、“实现要点”“验收方式”“允许修改”）、`docs/DEVLOG.md`（本卡条目）、运行档案（`task.md` 第 4 节之后是主会话的自述，不是证据；`worker-brief-r1.md`、`round1/worker-return-r1.txt` 是实现工的待核验声明；`round1/*`、`scope-*`、`protected-*` 是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：`tradingagents/dataflows/providers/` 下任何文件、任何既有测试文件、`api/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/health_check.py`、`tradingagents/dataflows/live_smoke.py`。

## 二、这张卡改了什么（主会话的说法；请你在代码里核实）

1. `interface.py` 新增 `CN_ASTOCK_FAILURE_TEXTS`——`cn_astock` 以文字返回的八句失败文案的开头（日线、三张财报表、新闻、全球快讯、股东变动、公告各一）。它被接进两张清单：`_FAILURE_RESULT_PATTERNS`（路由据此把这句当作失败、去试下一家）与 `_STRUCTURED_FAILURE_MARKERS`（每家都失败时把最后一句原样交回，不换成 `RuntimeError`）。文案本身一个字没改。
2. `_STRUCTURED_FAILURE_MARKERS` 补了 `[DATA-015] ZT_POOL_FAILED`：涨停池两家都失败时交回 `cn_astock` 带原因的那句。
3. `data_collector.py` 的 `DataCollector._infer_source_status` 认同一张清单，归 `FAILED`；此前只有异常名里碰巧带 `error` 时才归失败。
4. 新测试文件 49 条：八句逐条从 provider 的真实方法取（让底层取数抛一个名字里既没有 `error` 也没有 `timeout` 的异常）、过两处分类；清单与八个方法一一对应、在两张清单里各有一份；东财持续 429 / 403（经真实的 `_em_get` 退避后抛出）落到的四句从拒绝一路钉到状态；路由侧八句各两条；涨停池原句；13 句正常文案不判失败。
5. 没有做、也没有改的（你若认为不该这样处置，算发现）：
   - “无数据 / 不支持”的说明（`No data found for …`、`当前 cn_akshare 实现暂不支持全球新闻接口。`、`未获取到…`）仍被 `_infer_source_status` 记成 `HAS_DATA`——另一个口径，此前记过。
   - `tradingagents/dataflows/health_check.py:199` 起对交回的任何字符串一律记 `STATUS_OK`（六种带标记的失败文案现状相同）。
   - `tradingagents/dataflows/live_smoke.py:264` 自己列了四个子串判失败，不认这八句；它直接调 provider 方法，不看路由。
   - `[DATA-016] HOT_STOCKS_FAILED` 没有登记：`cn_astock` 的热门股方法现在叫 `get_hot_stocks`，还没接进路由（`DATA-016`）。
   - 按子串认：新闻正文里恰好出现 `News unavailable for ` 这样的开头也会被判失败。与既有条目（`获取失败`、不分大小写的 `error`）是同一口径，且比它们窄。
   - 没有把这几句改成带标记的文案（要动 provider 文案和按文字消费它的地方）。

## 三、你自己要重跑的门禁（全部带护栏）

配方：`rsync` 工作树到 `mktemp -d` 的副本（排除 `.git`、`.venv`、`node_modules`、`*.db`、`*.db-wal`、`*.db-shm`、`.env`、`.env.*`、`logs`、`var/db_backups`、`__pycache__`、`.opencode`、`.codegraph`、`.pytest_cache`），`PYTHON` 指向仓库的 `.venv/bin/python`，`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在**副本根目录下**运行（在子目录里跑脚本会把包解析到真仓库——可编辑安装的导入钩子）。第一步断言 `tradingagents.dataflows.interface.__file__`、`tradingagents.dataflows.providers.cn_astock_provider.__file__`、`tradingagents.graph.data_collector.__file__` 都落在副本内。

1. 新文件（主会话在副本上：49 passed，拦下 0 次）
2. 第一批：新文件加 `tests/test_data_p0_fund_route.py`、`tests/test_data_collection_completion.py`（109 passed，拦下 1 次）
3. 相关回归，`related-files.txt` 47 个文件（2 failed, 2474 passed，拦下 37 次；两条失败是 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，干净 HEAD 同红）
4. `git diff --check`；三个文件各自 `python -m py_compile`
5. 全量（两层断网）：主会话在副本上跑过——候选 `23 failed, 15904 passed, 21 skipped`（拦下 643 次），干净 HEAD `23 failed, 15855 passed, 21 skipped`（拦下 643 次），失败清单逐条相同（`proto/full-candidate.txt`、`proto/full-clean.txt`，失败清单 `proto/full-candidate.failed.txt`、`proto/full-clean.failed.txt`）。你要不要自己跑由你定；要跑就照 `proto/full_proto.sh.txt` 的做法，避开 14:00 到 18:00。

每条命令里都写上 `PYTHONPATH=…`（不要靠 `export`：Bash 工具的两次调用之间不保留环境变量，实现工这次就因此有一次在导入护栏插件时失败退出——发生在收集任何用例之前，主会话复现过，`round1/worker-slip-check.txt`）。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏不放行回环地址（本机代理在 127.0.0.1:7897），不依赖 `sitecustomize`。

## 四、必须做的检查

1. **缺口是否真的收口**：八句逐句，在候选上与干净 HEAD 上分别过 `_is_failure_result`、`_infer_source_status`、`route_to_vendor`（前一家交回这句时会不会试下一家；每家都失败时交回什么；`_record_hit_vendor` 记没记）。文案请从 provider 的真实方法取（把底层取数打成抛错），不要手抄。
2. **子串匹配的误报**：四家 provider 里所有以文字返回的结果（财报表格、新闻正文、公告标题、研报标题……）、`financial_fact_bundle` 交回的说明、tushare 的 `optional_endpoint_status=UNAVAILABLE` 注释——哪些可能含这八个开头；和既有条目比，风险是大了还是小了。看卡面实现要点 (1) 的理由成不成立。
3. **链路走完时“交回最后一句”而不是抛 `RuntimeError`**：逐个看直接调 `route_to_vendor` 的地方（`api/main.py:5094`、`api/services/backtest_service.py:142` 与 `171`、`tradingagents/dataflows/health_check.py:199`、`live_source_sampling.py:315`、`fund_flow_source_probe.py:495`、`tradingagents/agents/utils/*_tools.py` 的 `@tool` 包装）与经 `_safe` 的调用方：有没有谁靠 `RuntimeError` 判断失败，或把交回的字符串当数据用而造成新的错误；`/v1/market/kline` 从 404 变 500 这个理由成不成立。
4. **`[DATA-015] ZT_POOL_FAILED` 登记**：涨停池两家都失败时调用方拿到什么（原来是什么）；有没有测试或调用方依赖抛错；`live_smoke` 对涨停池的分类。
5. **`_infer_source_status`**：新条件与它前面各标记分支、后面 N/A 分支的先后；有没有哪句话原来不是 `FAILED`、现在被错判成 `FAILED`；原来靠 `error` 碰巧判成 `FAILED` 的输入现在还成立吗。
6. **“线上 `cn_astock` 排在这几个方法的最后”**（卡面实现要点 (4)）：只读核对（不要打印任何密钥，只看 vendor 名）或从代码推断。
7. **用例是否空转**：主会话做了七个变异（`proto/mutate.py.txt`，结果 `proto/mutations-real.txt`），全部变红。你自己至少重做五个，并找主会话没想到的（例如：只接进两张清单之一、把 `_infer_source_status` 的新条件挪到 N/A 分支之后、把清单里的句子改掉一个字母、在失败分支里调 `_record_hit_vendor`）。
8. **文档与事实**：`task.md` 第 4 节之后、TASKS.md 本卡的“实现要点”、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上；有没有把没实测的事写成事实。
9. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
10. **三个视角**再走一遍：实现者；用户操作（东财持续拒绝或断网时做一次分析，用户在证据快照里看到什么；K 线接口、回测、健康检查各是什么表现）；风控与数据真实性（还有没有哪条路径把失败记成有数据）。
11. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址、导入时自测、不依赖 `sitecustomize`；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。第二节第 5 条列的“没有做”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-20 晚 21:22，不在每天 14:00 到 18:00 的时段内；如果到 23:30 还没做完，停在安全点，把做到哪一步写清楚交回来。孟本人在主会话里与这张卡有关的话是 2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”（第三项指主会话此前新立、报孟定的 R1、R2 两张 proposed 卡）；卡上写的“两条路二选一由孟定”是主会话按最小实现定的，写在卡面上报孟知悉，孟没有再说什么，是否算数由你自己判断。
