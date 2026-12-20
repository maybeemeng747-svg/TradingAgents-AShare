# UPSTREAM-1208-005-R2 运行档案（2026-12-20 20:40 领卡）

## 1. 任务与范围

- 卡：`docs/TASKS.md` 的 `UPSTREAM-1208-005-R2`（P2，八句失败文案不被识别为失败）。孟 2026-12-20 20:21 对三项汇报回“1 可以 2 可以重启 3 继续任务”，第三项指本卡与 `UPSTREAM-1208-005-R1`。
- 做什么：`cn_astock` 以文字返回的八句失败文案，在 `tradingagents/dataflows/interface.py` 的 `_is_failure_result`（路由据此降级）、`route_to_vendor` 的链路走完分支、`tradingagents/graph/data_collector.py` 的 `_infer_source_status` 三处被认作失败；`[DATA-015] ZT_POOL_FAILED` 登记进 `_STRUCTURED_FAILURE_MARKERS`。
- 允许修改：`tradingagents/dataflows/interface.py`（仅两个清单与新清单）、`tradingagents/graph/data_collector.py`（仅 `_infer_source_status` 与它用到的 import）、`tests/test_upstream_1208_005_r2_failure_texts.py`、确因本改动需要而调整的既有测试、本运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- 禁止：不改 `tradingagents/dataflows/providers/` 下的任何文案；不顺手改“无数据 / 不支持说明被记成 HAS_DATA”那一类；不改 `health_check.py`、`live_smoke.py`；不 push。
- 代码标注：`# [UPSTREAM-1208-005-R2] failure_texts_recognized`。
- 验收：`tests/test_data_p0_fund_route.py`、`tests/test_data_collection_completion.py`、新测试文件与相关回归经 `scripts/isolated_pytest.sh` 通过；带 socket 级离线护栏；变异逐条变红；独立复审无 P0–P2。

## 2. 领卡与基线

- 领卡前的只读核对（20:27–20:39）：`git status --short --branch` 干净（只有别人留下的两个未跟踪文件 `docs/reviews/session-archive-20261207-*.md`，不加不删）。先把 R1、R2 转 ready（20:39）；`dry-run`：377 张卡，Blocking problems 无、Metadata-invalid 无。第一次 dry-run 把 R1 读成 P2 排在 R2 前面——R1 的优先级行写的是“拟 P3；…可考虑提到 P2”，解析器的正则只认 `**优先级**：P数字` 开头，读不到就落到默认的 P2；把 R1 的标题与优先级行改成规范的 `P3` 后，领取顺序是 R2 [P2]、R1 [P3]。
- 领卡 20:40：`write-status` 记为 `in_progress — 2026-12-20 20:40 领卡（孟 20:21 对三项汇报回“1 可以 2 可以重启 3 继续任务”，第三项指这张卡与 UPSTREAM-1208-005-R1）；候选通过独立复审后入库，不 push`（先在临时副本上试跑，只改一行）。领卡时的 HEAD 是 `b39bc7c`。
- 基线：`protected-before.txt`（25 行）、`status-before.txt`（`docs/TASKS.md` 已改、两个别人的未跟踪文件、本运行档案目录）。

## 3. 设计

### 3.1 现状（HEAD `b39bc7c`）

- `interface.py`：`_is_failure_result(result)` 是 `_FAILURE_RESULT_PATTERNS` 里任一条子串命中。`route_to_vendor` 对命中的结果继续走下一家；带 `_STRUCTURED_FAILURE_MARKERS` 里任一标记的记为 `last_structured_failure`，链路走完时交回它，没有的话抛 `RuntimeError("No available vendor for method …")`。没命中的结果当作命中交回，并 `_record_hit_vendor`。
- `data_collector.py`：`DataCollector._infer_source_status`（约 1166 行）对字符串先认各种 `*_FAILED` / `*_NORMAL_NO_DATA` 标记，再按 `获取失败`、`不可用`、`error`（不分大小写）归 `FAILED`，其余只要不是 N/A 就归 `HAS_DATA`。
- `cn_astock` 以文字返回、两处都不认的失败文案共八句（20:34 用 AST 遍历四家 provider 的 `return` 字符串逐条过 `_is_failure_result` 数出来的；日报线那句在 `raise` 里、由 `get_stock_data` 转成文字交回，另算）：

  | 方法 | 文案开头 | 现在 |
  |---|---|---|
  | `get_stock_data` | `cn_astock failed to fetch K-line for …` | 当命中交回，不降级 |
  | `get_balance_sheet` | `Balance sheet unavailable for …` | 同上 |
  | `get_cashflow` | `Cashflow unavailable for …` | 同上 |
  | `get_income_statement` | `Income statement unavailable for …` | 同上 |
  | `get_news` | `News unavailable for …` | 同上 |
  | `get_global_news` | `Global news unavailable: …` | 同上 |
  | `get_insider_transactions` | `Insider transactions unavailable for …` | 同上 |
  | `get_announcements` | `Announcements unavailable for …` | 同上 |

  证据快照这边：异常名里带 `Error`（`HTTPError`、`ConnectionError`）时靠第三条规则碰巧归 `FAILED`，`ReadTimeout`、`Timeout` 这类就归 `HAS_DATA`。
- 其它 provider 的同款文案（`cn_akshare is temporarily unavailable for …`、`cn_tushare … unavailable for …`）都是抛 `NotImplementedError`，路由本来就会降级；数出来的其余“看着像失败”的返回字符串都是无数据 / 不支持说明（`cn_astock` 2 句、`cn_akshare` 7 句、`cn_baostock` 2 句、`cn_tushare` 0 句），是另一个口径。
- 生产路由链（20:33 只读核对，只打印 vendor 名，护栏生效、拦下 0 次）：日线、新闻类配置的是 `cn_akshare,cn_baostock,yfinance`，财报是 `cn_tushare,cn_akshare,cn_baostock,yfinance`（`cn_tushare` 没有注册）；`cn_astock` 不在配置里，被自动追加在末尾；公告只有 `cn_astock` 实现；`get_zt_pool` 由 `cn_akshare`、`cn_astock` 两家实现。
- 直接调 `route_to_vendor`、不经 `_safe` 的调用方：`api/main.py:5094`（`/v1/market/kline`，没有 try）、`api/services/backtest_service.py:142`、`171`（有 try）、`tradingagents/dataflows/health_check.py:199`（有 try；交回的字符串一律记 `STATUS_OK`）、`live_source_sampling.py:315`、`fund_flow_source_probe.py:495`；其余都经 `agents/utils/*_tools.py` 的 `@tool` 包装与 `_safe`。涨停池的调用方（`data_collector.py:884`、`social_media_analyst.py:51`）都走 `_safe`，没有谁靠 `RuntimeError` 判断。

### 3.2 做法

1. `interface.py` 新增 `CN_ASTOCK_FAILURE_TEXTS`（八句的开头），接进 `_FAILURE_RESULT_PATTERNS`，同时接进 `_STRUCTURED_FAILURE_MARKERS`。链路走完时按既有约定把最后一句失败文案原样交回，不换成 `RuntimeError`：`/v1/market/kline` 直接调路由、没有 try，抛异常会让它从 404 变成 500；失败原因也留在证据里。按子串认，与既有条目同一口径。
2. `_STRUCTURED_FAILURE_MARKERS` 补 `[DATA-015] ZT_POOL_FAILED`：两家都失败时交回 `cn_astock` 带原因的那句。
3. `_infer_source_status` 认同一张清单，归 `FAILED`。
4. 没有选“把文案改成带标记的”：要动 provider 文案和按文字消费它的地方（`financial_fact_bundle._FAILURE_MARKERS`、`UPSTREAM-1208-005` 的 84 条用例），收益只是文案里多一个标记。

### 3.3 对线上的影响（孟看这里）

- 分析报告的证据快照：这八句从 `HAS_DATA` 变成 `FAILED`，`vendor` 不再写成 `cn_astock`（没有命中就不再记命中）。
- 线上链路里 `cn_astock` 排在这几个方法的最后，所以不会多打后面一家；把 `cn_astock` 排在前面的场合才会多走降级。
- 直接调用方拿到的字符串不变（`/v1/market/kline` 仍是 404 “no kline data”，回测仍是跳过）。
- 涨停池两家都失败时：经 `_safe` 的调用方原来拿到 `数据获取失败：RuntimeError: No available vendor…`，现在拿到 `[DATA-015] ZT_POOL_FAILED: …` 原句；两边的状态都是 `FAILED`。
- 没有改的：数据健康检查（`health_check.py`）与冒烟清单（`live_smoke.py:264` 自己列了四个子串）对这八句仍报正常 / 有数据——前者对交回的任何字符串都记 `STATUS_OK`，后者直接调 provider 方法、不看路由；要不要并进来由孟定。

## 4. 仓库外副本原型与证据（2026-12-20 20:43 起）

- 副本：`git archive HEAD | tar -x -C "$COPY"`（干净导出），补丁 `proto/patch.py.txt`（五处锚点各恰好出现一次，否则不写），原型用例 `proto/proto_test.py.txt`（只在副本的 `proto/` 下跑，不是交付的测试文件）。
- 导入位置核对：副本里用 `scripts/isolated_pytest.sh`（它用 `-m pytest`，副本根在 `sys.path` 上）跑时，`interface`、`cn_astock_provider`、`data_collector` 三个模块的 `__file__` 都在副本内。在副本的子目录里直接跑脚本会落到真仓库（可编辑安装的导入钩子），原型阶段只踩了这一下，没有写任何东西。
- 未打补丁的副本：原型用例在收集阶段就失败（`ImportError: cannot import name CN_ASTOCK_FAILURE_TEXTS`）。
- 打了补丁的副本：原型用例 26 条全绿（八句逐条从 provider 真实方法取文案并过三处分类；清单与方法一一对应；路由降级、链路走完交回最后一句、不记命中 vendor；无标记的失败仍抛 `RuntimeError`；涨停池原句；13 句正常文案不被误判）。拦截 0 次。
- 原型用例里两处纠错：内置异常里没有 `Timeout`（第一版 `_boom` 抛它，被 provider 捕成 `NameError`），换成名字里既没有 `error` 也没有 `timeout` 的自定义异常；`_eastmoney_datacenter` 是模块级函数、不在类上，打桩要打在模块上。
- 相关回归（先是 `related-files.txt` 的 30 个文件）：候选副本 1656 passed、干净 HEAD 副本 1656 passed，两边都拦下 37 次，失败集合都为空（`proto/related-patched.txt`、`proto/related-clean.txt`）。
- 相关回归放宽到 47 个文件——凡引用路由、两份清单、`_infer_source_status`、`data_collector`、`dataflows.interface` 的测试文件，加上验收的两个文件（`related-files.txt` 现为这 47 个）：候选 `2 failed, 2474 passed`、干净 HEAD `2 failed, 2474 passed`，失败集合逐条相同，是 `tests/test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run` 与 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，都在上一张卡全量对照的既有失败清单里（`UPSTREAM-1208-005-20261220-102421/proto/full-candidate-r2-proto.failed.txt` 第 11、21 行）；两边都拦下 37 次（`proto/related47-patched.txt`、`proto/related47-clean.txt`）。
- 交付的测试文件 `proto/test_upstream_1208_005_r2_failure_texts_r1.py.txt`（49 条）：八句逐条从 provider 真实方法取文案（让底层取数抛一个名字里既没有 `error` 也没有 `timeout` 的异常），过 `_is_failure_result` 与 `_infer_source_status`；清单与八个方法一一对应、在路由的两张清单里各有一份；东财持续 429 / 403（经真实的 `_em_get` 退避两次后抛出）落到的那四句也从拒绝一路钉到状态；路由侧八句各两条（前一家交回这句就去试下一家；每家都失败时交回最后一句、不记命中 vendor），无标记也没列入的失败仍抛 `RuntimeError`；涨停池两家都失败时交回 `cn_astock` 的原句（用 provider 真实方法取：认不出的日期不发请求）；13 句正常文案两处都不判失败。在候选副本上 49 passed（2.0 秒，拦下 0 次）。第一版有两处写错——`_route` 的 `vendors` 被写成只能按关键字传、`get_global_news` 只留异常类型不留消息——改正后通过。
- 变异（`proto/mutate.py.txt`，对交付的测试文件的结果在 `proto/mutations-real.txt`，对原型用例的一轮在 `proto/mutations.txt`）：七个逐个变红——清单里删掉一句（7 红）、不接进 `_FAILURE_RESULT_PATTERNS`（33 红）、不接进 `_STRUCTURED_FAILURE_MARKERS`（9 红）、`_infer_source_status` 不改（12 红）、去掉 `[DATA-015] ZT_POOL_FAILED`（1 红）、清单里加一个泛泛的 `unavailable`（3 红：清单与方法对不上、`cn_akshare` 的那句说明、新闻正文）、清单与 provider 文案对不上（7 红）；恢复后 49 passed。
- 候选指纹：`round1/target-sha256.txt`（`interface.py` `967a64a7…`、`data_collector.py` `4af97a5d…`、测试文件 `f27abefd…`）。20:57 给 `interface.py` 的结构化失败清单补了一句行尾注释后重建了候选副本，上面“47 个文件”与“变异”两项是在重建后的副本上重跑的；“新文件与两个验收文件合计 109 passed（拦下 1 次）”也是。
- 全量对照（两层断网：`-p nonet_plugin` 加 `sandbox-exec` 禁网，沙箱自检对 127.0.0.1 建连得 `PermissionError`；`proto/full_proto.sh.txt`，不碰工作树）：
  - 候选副本（20:58:46 至 21:06:13）：`23 failed, 15904 passed, 21 skipped in 442.38s`，拦下 643 次（`proto/full-candidate.txt`，失败清单 `proto/full-candidate.failed.txt`）。
  - 干净 HEAD 副本（21:06:37 至 21:14:08）：`23 failed, 15855 passed, 21 skipped in 445.13s`，拦下 643 次（`proto/full-clean.txt`，失败清单 `proto/full-clean.failed.txt`）。
  - 两份失败清单逐条相同（23 条：21 条既有加 2 条护栏造成的 `TestNetworkGuard`），也与上一张卡入库时候的候选失败清单逐条相同；15904 就是 15855 加新文件 49 条。

## 5. 实现工派发（第 1 轮）

- 21:15 `SendMessage` 派给 `flash-worker`（`agent_267f6eff…`，续用上一个实现工），说明是 `worker-brief-r1.md`：把候选原样落到工作树（补丁脚本加新测试文件，核对指纹）、跑两批测试、前后取受保护文件快照、如实回报。派发前核对：本机时间 21:14，不在 14:00–18:00；后端 pid 16414 已建立连接 0 个、`reports` 里 running 0 条、调度器连接 0 个；`git status` 只有 `docs/TASKS.md`、本运行档案目录与两个别人的未跟踪文件；HEAD `b39bc7c`。
- 实现工 21:17 返回（原文 `round1/worker-return-r1.txt`，是待核验声明）：三个文件的指纹与预期逐行一致；`git status` 只多出三个文件；第一批 `109 passed in 2.46s`、拦下 1 次；第二批 `2 failed, 2474 passed in 39.49s`、拦下 37 次，两条失败就是预告的两条；测试前后受保护文件逐字节相同。它自报一处执行失误：第二批第一次运行没有带 `PYTHONPATH`（Bash 工具两次调用之间不保留 `export`），`-p nonet_plugin` 在导入插件时就失败退出，随后内联 `PYTHONPATH` 重跑。
- 实现工运行期间主会话不在工作树里跑测试、不改它的三个文件。

## 6. 主会话的核验（2026-12-20 21:17–21:19）

- 守卫：HEAD 仍是 `b39bc7c`；暂存区为空；相对基线 `git status` 只多出 ` M tradingagents/dataflows/interface.py`、` M tradingagents/graph/data_collector.py`、`?? tests/test_upstream_1208_005_r2_failure_texts.py`（`round1/status-after-worker-r1.txt`）；三个文件的指纹与 `round1/target-sha256.txt` 逐行相同（`round1/landed-sha256.txt`），也就是与副本上做过全量对照的候选逐字节相同；受保护文件快照与 20:40 的基线相同（`round1/protected-after-worker-r1.txt`、`round1/protected-after-main-verify-r1.txt`）。
- 实现工自报的那次失误，主会话在干净 HEAD 副本里复现（外层加 `sandbox-exec` 禁网，`round1/worker-slip-check.txt`）：不带 `PYTHONPATH` 时 pytest 在解析参数、导入 `-p nonet_plugin` 这一步就抛 `ImportError: Error importing plugin "nonet_plugin": No module named 'nonet_plugin'`、退出码 1，发生在收集任何用例之前——它的说法成立，那一次没有任何用例在无护栏状态下执行。给复审员与实现工的说明以后把 `PYTHONPATH` 写进每一条命令里，不靠 `export`。
- 主会话自己读完整 diff（`round1/source-diff-r1.txt`，74 行）：两个源文件的改动就是第 3.2 节的三处；`git diff --check` 为空；三个文件 `py_compile` 通过。
- 主会话在工作树里重跑（`round1/main-rerun-batch1.txt`、`round1/main-rerun-batch2.txt`）：第一批 `109 passed in 2.50s`、拦下 1 次；第二批 `2 failed, 2474 passed in 39.75s`、拦下 37 次，失败集合就是那两条既有失败。
- 用 AST 查新测试文件：没有没用到的导入与常量；9 个测试函数，按参数化展开 49 条（8 + 1 + 1 + 8 + 8 + 8 + 1 + 1 + 13）。

## 7. 独立复审（第 1 轮，2026-12-20 21:22–21:58）

- 21:22 用 `Agent` 新派 `independent-reviewer`（全新上下文），说明 `reviewer-brief-r1.md`。派发前取 `protected-before-review-r1.txt`、`scope-before-review-r1.txt`（DIGEST `26270589…`）、`status-before-review-r1.txt`；派发前后端 pid 16414 已建立连接 0 个、`reports` 里 running 0 条。
- 复审前后的守卫一致：HEAD `b39bc7c`、暂存区为空、范围指纹相同（`scope-after-review-r1.txt`）、受保护文件快照相同（`protected-after-review-r1.txt`）、`git status` 只多了报告文件（`status-after-review-r1.txt`）。报告 `docs/reviews/UPSTREAM-1208-005-R2-20261220-r1-independent-review.md`（`cp` 子代理输出原文，13775 字节）。解析器原文 `FAIL P0=0 P1=0 P2=1 P3=4`。
- 复审员自己重跑（副本、每条命令内联 `PYTHONPATH`、外层 `sandbox-exec` 禁网、每次先做沙箱自检）：新文件 49；第一批 109；相关 47 个文件候选与干净 HEAD 各 `2 failed, 2474 passed`；全量候选 `23 failed, 15904 passed` 与干净 HEAD `23 failed, 15855 passed`，失败清单逐条相同，都拦下 643 次；主会话的七个变异全部重做、红数相同，另做十一个（三个等价变异如实记为全绿）。
- 更正（第 2 轮复审的 P3，2026-12-20 入库时）：上一行“三个等价变异如实记为全绿”写错了。三个没变红的变异里只有“采集器的新条件挪到 N/A 分支之后”是等价变异；“采集器按开头匹配”与“路由按开头匹配”两个不等价（第 1 轮复审员用探针 G 证明过，它们让新闻正文中间的清单句漏过去），正是第 8 节 M11、M12 的来源，这一轮各 2 红。
- 一条 P2（`tradingagents/dataflows/health_check.py:203-217`）：这八句不再记命中 vendor 之后，健康检查在“交回了字符串”的分支里取不到命中 vendor，就把链首留在 vendor、`fallback_from` 也不再出现——同一故障的报告从改动前的 `OK / vendor=cn_astock / fallback_from=链首` 变成 `OK / vendor=链首 / fallback_from 为空`（公告一项写成 vendor=yfinance，它没有这个方法；三张财报表写成 `cn_tushare`，复审环境里没有注册）；降级检测对这类故障失效；`live_source_sampling.py:504` 的 `actual_vendor` 同理由 `cn_astock` 变空。卡面实现要点 (4) 与 DEVLOG“对线上的影响”只写了证据快照的变化，没有披露这一处。
- 四条 P3：(1) `_infer_source_status` 先去首尾空白再匹配，而清单条目带尾随空格或“冒号加空格”，恰好以条目结尾的字符串路由判失败、快照判 `HAS_DATA`（现有文案到不了这个边角）；(2) 卡面与 DEVLOG 写明“按子串认”，49 条里没有一条用例表达这个口径——把采集器的新条件或路由侧对清单句改成按开头匹配，49 条全绿；(3) `tradingagents/dataflows/source_freshness_report.py:87-92` 另有一张按文字判失败的清单（`live_source_sampling` 与数据源新鲜度报告在用），不认这八句——`live_source_sampling` 的公告探测对 `Announcements unavailable for` 记 `HAS_DATA`、诊断写“公告正常”；主会话的清点与卡面、DEVLOG 的“没有做的”清单里都没有它；(4) 卡上原写“两条路二选一由孟定”，孟的“继续任务”没有就两个选项表态，领卡时主会话把它改写成自己选定的路径，机器门禁没有被绕过、选择最小且可逆，但它是立卡时明确留给用户的决定，建议提交与标记 done 之前请孟追认。
- 复审员的自报与“未覆盖”：全量套件里有既有用例子进程调用 `scripts/auto_dev_loop.sh --dry-run`（照 `proto/full_proto.sh.txt` 跑全量的既定副作用，该用例本就在既有失败清单里）；它自己的探针 F 第六段有缺陷（三张财报表的桩打在另一个实例上，真实的 `_sina_financial_report` 发起连接、被护栏拦下，候选与干净副本各 3 次，沙箱自检是 `PermissionError`，没有连出去），这一段不作证据。“未覆盖”里核实成立、不计发现的：无数据与不支持的说明仍记 `HAS_DATA`；`health_check` 对交回的任何字符串记 `OK`；`live_smoke` 对八句仍报有数据；`HOT_STOCKS_FAILED` 没有登记；没有把八句改成带标记的文案。另记一笔精度：卡面说“日线那句不被 `route_to_vendor` 当失败”，只在异常名不是 `ReadTimeout`、`ConnectTimeout`、`ConnectionError` 时成立（这三类下干净 HEAD 已判失败，快照仍记 `HAS_DATA`）。

## 8. 返工（第 2 轮候选；规则里两轮修复名额的第 1 轮；2026-12-20 22:00 起，主会话在仓库外副本上）

主会话逐条复核，五条都认，不改判：

- **P2**：`health_check.py` 的 `_probe_endpoint` 在“空或过短”与“交回了字符串”两支之间多一支——路由交回的是失败文案（`_is_failure_result`）时记 `STATUS_FAILED`、`error` 写 `failure_string_detected`；vendor 留链首、不记降级，与“每家都抛错”那条路同一口径。这样同一故障的报告是 `FAILED / vendor=链首`，不再把链首写成回答了的那一家。它顺带把“交回的任何字符串都记 `OK`”这个既有的 fail-open 一起收了：六种带标记的失败文案从此也记 `FAILED`。这个文件不在原允许路径里，卡面已补（报孟知悉）。
- **P3 (1)**：`_infer_source_status` 用没去首尾空白的 `raw_value` 匹配清单，与路由读的是同一段文字。
- **P3 (2)**：补一条用例把“按子串认”钉住——新闻正文中间出现 `News unavailable for ` 也判失败、路由去试下一家；按开头匹配的变异从此变红。
- **P3 (3)**：`source_freshness_report._FAILURE_PATTERNS` 接进同一张清单（`from .interface import CN_ASTOCK_FAILURE_TEXTS`；查过没有环——没有 provider、`config`、`source_catalog` 反过来引用这几个报告模块）。补用例：八句经 `classify_source_status` 与 `classify_sample_result` 都判 `FAILED`；实时抽样的公告探测落回这句时状态是 `FAILED`、诊断写“接口失败”；13 句正常文案分类不变。
- **P3 (4)**：这一条只能由孟来答。路径是最小且可逆的，卡面写明是主会话定的；入库后向孟汇报时把“请追认这一条路径”放在最前面，他若要换成带标记的文案另立卡。
- **清点的补漏**：第 3.1 节的清点方法只 grep 了 `unavailable` 与路由那几个名字，漏了自带失败清单的模块。返工时按字面量重数（`"获取失败"`、`"暂不可用"`、`"ProxyError"` 出现在列表或判断里的非测试代码）：与这八句有关而仍未改的还有两处——`tradingagents/dataflows/live_smoke.py:264`（第 1 轮复审员列在“未覆盖”里、认可不改）与 `tradingagents/agents/analysts/macro_analyst.py:88`（`_has_news` 只认 `No news found` 与 `暂不可用`，新闻失败文案长过 100 字时仍当作有新闻；既有，不是这张卡引入的，复审员没有点到）。不在缺口里的：`readiness_score.py` 的 `_status_from_text` 只用于资金流（那几句自带“获取失败”“暂不可用”）；`fund_lhb_health.py`、`fund_flow_anomaly.py` 只看龙虎榜与资金流文案；`financial_fact_bundle._FAILURE_MARKERS` 有 `unavailable`，本来就认。前两处报孟定要不要另立卡。
- **第 2 轮候选**：`proto/patch_r2.py.txt`（在第 1 轮候选上打，五处锚点各恰好一次）加整份替换的测试文件 `proto/test_upstream_1208_005_r2_failure_texts_r2.py.txt`（80 条；相对第 1 轮只多不少，唯一的删行是文件头一句话的重排）。相对当前工作树的源码 diff 在 `round2/source-diff-vs-r1-worktree.txt`（61 行），指纹在 `round2/target-sha256.txt`（`interface.py` 不变仍是 `967a64a7…`；`data_collector.py` `4ec53279…`、`health_check.py` `0d8bffdb…`、`source_freshness_report.py` `8d618696…`、测试文件 `330d76ab…`）。
- **证据**（副本是 `git archive HEAD` 加第 1 轮补丁加第 2 轮补丁）：新文件 80 passed（拦下 0 次）；第一批（加两个验收文件）140 passed、拦下 1 次；相关回归放宽到 51 个文件（加上健康检查、新鲜度报告、实时抽样的测试文件，`related-files.txt` 已更新）——候选 `2 failed, 2761 passed`、干净 HEAD `2 failed, 2761 passed`，失败集合逐条相同（还是那两条既有失败），都拦下 37 次（`proto/r2-batch1.txt`、`proto/r2-related-candidate.txt`、`proto/r2-related-clean.txt`）。十二个变异逐个变红（`proto/mutate_r2.py.txt`、`proto/mutations-r2.txt`）：原来的七个红数变成 10、39、10、16、1、5、10，新增五个——去掉健康检查那一支（3 红）、新鲜度清单不接（10 红）、采集器改回去空白后匹配（2 红）、采集器按开头匹配（2 红）、路由按开头匹配（2 红）；恢复后 80 passed。
- 全量对照（两层断网；干净 HEAD 用今晚 21:06 至 21:14 那一趟，`proto/full-clean.txt`）：第 2 轮候选第一次 `24 failed, 15934 passed, 21 skipped in 440.61s`，拦下 643 次（`proto/full-candidate-r2.txt`，失败清单 `proto/full-candidate-r2.failed.txt`）。比干净 HEAD 多的一条是 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`——pytest 收集 unraisable 异常时自己抛 `RecursionError`（`ExceptionGroup: multiple unraisable exception warnings`，stderr 三个 “Exception ignored in sys.unraisablehook”），与上一张卡第 2 轮复审员第一次全量多出的是同一条、同一机制（`docs/reviews/UPSTREAM-1208-005-20261220-r2-independent-review.md` 第 22、62 行），当时重跑与单独跑都不复现。这次单独跑：第 2 轮候选副本 3 次、干净 HEAD 副本 2 次都是 1 passed（`proto/full-candidate-r2-noise-reruns.txt`）。那个 unraisable 异常的来源没有定位，原因未查明；15934 加这 1 条正是 15855 加新文件 80 条。同一副本同一命令重跑一遍（22:27:52 至 22:35:03）：`23 failed, 15935 passed, 21 skipped in 426.36s`，拦下 643 次，失败清单与干净 HEAD 逐条相同（`proto/full-candidate-r2-run2.txt`、`proto/full-candidate-r2-run2.failed.txt`）；那条多出的失败没有再出现。

## 9. 第 2 轮候选的落地与主会话核验

- 22:23 `SendMessage` 派给同一个实现工，说明 `worker-brief-r2.md`（第 0 步先核对三个文件仍是第 1 轮的指纹；补丁脚本改三个已跟踪文件；测试文件整份替换；每条命令内联 `PYTHONPATH`）。派发前后端 pid 16414 已建立连接 0 个、`reports` 里 running 0 条。
- 实现工 22:25 返回（原文 `round2/worker-return-r2.txt`，是待核验声明）：五个文件的指纹与预期逐行一致；`git status` 只多出两个源文件；第一批 `140 passed in 3.35s`、拦下 1 次；第二批 `2 failed, 2761 passed in 59.48s`、拦下 37 次，两条失败就是预告的两条；测试前后受保护文件逐字节相同。它指出说明里一处小出入：“带回什么”要求失败带 `--tb=short` 原文，而第二批命令是 `--tb=line`——属实，以后说明里两处写成一致。
- 主会话的核验（22:25–22:27）：HEAD 仍是 `b39bc7c`；暂存区为空；相对 20:40 的基线 `git status` 多出的是 `docs/DEVLOG.md`、四个源文件、第 1 轮复审报告与新测试文件（`round2/status-after-worker-r2.txt`）；五个文件的指纹与 `round2/target-sha256.txt` 逐行相同（`round2/landed-sha256.txt`），也就是与副本上做全量对照的第 2 轮候选逐字节相同；受保护文件快照与基线相同（`round2/protected-after-worker-r2.txt`、`round2/protected-after-main-verify-r2.txt`）；主会话读了相对 HEAD 的完整源码 diff（`round2/source-diff-r2.txt`，128 行；四个源文件共 45 行新增、4 行删除）；`git diff --check` 为空；五个文件 `py_compile` 通过；AST 查新测试文件：没有没用到的导入与常量，19 个测试函数按参数化展开 80 条。
- 主会话在工作树里重跑（`round2/main-rerun-batch1.txt`、`round2/main-rerun-batch2.txt`）：第一批 `140 passed in 3.18s`、拦下 1 次；第二批 `2 failed, 2761 passed in 59.44s`、拦下 37 次，失败集合就是那两条既有失败。

## 10. 第 2 轮独立复审与入库（2026-12-20 22:37 起）

- 22:37 `SendMessage` 续用第 1 轮的复审员（它只保留自己上一轮的探针与报告，没有见过实现过程），说明 `reviewer-brief-r2.md`。派发前取 `protected-before-review-r2.txt`、`scope-before-review-r2.txt`（DIGEST `95a560b4…`）、`status-before-review-r2.txt`；后端 pid 16414 已建立连接 0 个、`reports` 里 running 0 条。复审期间主会话不改工作树里的任何文件、不跑测试。
- 复审前后的守卫一致：HEAD `b39bc7c`、暂存区为空、范围指纹相同（`scope-after-review-r2.txt`，`scope --against` 退出码 0）、受保护文件快照相同（`protected-after-review-r2.txt`）、`git status` 只多了报告文件（`status-after-review-r2.txt`）。报告 `docs/reviews/UPSTREAM-1208-005-R2-20261220-r2-independent-review.md`（`cp` 子代理输出原文，13416 字节）。解析器原文 `PASS`。
- 复审员自己重跑（副本、每条命令内联 `PYTHONPATH`、外层 `sandbox-exec` 禁网、每次先做沙箱自检；另建第 1 轮候选副本做三方对照）：新文件 80；同一文件放进干净 HEAD 副本在收集阶段失败、放进第 1 轮候选副本 `15 failed, 65 passed`（红的正是这一轮补的行为）；第一批 140；相关 51 个文件候选与干净 HEAD 各 `2 failed, 2761 passed`；全量第 2 轮候选 `23 failed, 15935 passed, 21 skipped`，失败清单与它的干净 HEAD 基线逐条相同，都拦下 643 次；主会话的十二个变异全部重做、红数逐个相同，另做十个（两个存活的经它核实是等价变异）；重做第 1 轮的探针 A、B、D、F（F 第六段的缺陷已改），新写 H（健康检查默认端点清单在“每家都挂”下的报告与渲染）、J（新鲜度报告与实时抽样）与单独导入检查。
- 第 1 轮一条 P2 与四条 P3 的收口（复审员“未覆盖”一节）：P2 收口——探针 D 的 12 行现在都是 `FAILED`、vendor 是链首、`fallback_from` 为空；健康检查默认端点清单上六个八句端点由 `OK` 变 `FAILED`（摘要从 OK 7、FAILED 3 变成 OK 0、FAILED 10）。按子串认、去空白、新鲜度清单三条收口（M9–M12 各自变红，探针 F、J）。“路径由孟定”那条：它接受主会话的处置、不再重复计，但写明孟仍然没有就两个选项表过态。返工有没有引入新问题，它逐项核实为没有：路由交回的字符串里 `_is_failure_result` 为真的，当且仅当它是链路走完时交回的失败文案；新鲜度清单扩大后全部源码 19667 条字符串常量里只有那 15 条八句的骨架变了分类。
- 第 2 轮的三条 P3（建议级；按“PASS 后不为建议级改码”没有改码）：(1) `source_freshness_report.py:45` 模块级 `from .interface import …` 把 `interface` 的导入期副作用带给了只要报告的调用方——以 `source_freshness_report`（以及经它导入的 `live_source_sampling`、`fund_flow_source_probe`、`research_source_smoke`）为入口单独导入时，干净 HEAD 是 0.01 秒、4 到 5 个项目模块，现在是 0.3 秒、30 来个，加载 10 个 provider 模块与 pandas、构建注册表；没有环、没有连接、没有错误。建议把清单挪到一个不带注册表的小模块。(2) `health_check.py:216-221` 新分支只把 `failure_string_detected` 写进 `error`，路由交回的那一句（带具体原因）没有进报告；建议把交回句子的前 60 字写进 `error`。(3) 本档案第 7 节一句转述写错——已在上面另起一行更正。前两条立 proposed 卡 `UPSTREAM-1208-005-R3`。
- 更正（第 2 轮复审“未覆盖”里指出）：`reviewer-brief-r2.md` 第二节与第 8 节说 `live_source_sampling.py:504` 的 `actual_vendor`“没人命中就是空”不严格成立——它取的是进程级的命中 vendor，同一进程里先有命中时，失败结果会带着先前的那一家（复审员探针 J：第一只股票命中之后第二只拿到失败句，`FAILED` 而 `actual_vendor` 仍是 `cn_astock`）。公告只有 `cn_astock` 一家实现，残留值就是实际尝试的那一家，不产生错误的降级标记。
- 仍然没有改、报孟定的：`live_smoke.py:264` 自己的四个子串；`macro_analyst.py:88` 的 `_has_news`；无数据与不支持的说明仍记 `HAS_DATA`；`HOT_STOCKS_FAILED` 没有登记；全量套件里那条随 GC 时机落点变化的 unraisable 噪声（两张卡的全量各出现过一次，来源未定位）。

- 入库（23:05–23:10）：卡先经 `write-status` 标 `done`（先在临时副本上试跑，只改一行）；收口文档改完、归档里的原始输出去了行尾空白之后选择性暂存——五个代码文件、`docs/TASKS.md`、`docs/DEVLOG.md`、两份复审报告与本运行档案 68 个文件，共 77 个路径；`scripts/subagent_guard.py index --against scope-before-review-r2.txt`（收口文档、两份报告与档案文件逐个 `--allow-extra`）退出码 0、DIGEST 仍是 `95a560b4…`、没有 `UNREVIEWED_STAGED`（`index-guard-r2.txt`）；`git diff --cached --check` 为空。本地提交 `b11390c`（2026-12-20 23:07，77 个路径，12116 行新增、14 行删除；未 push）。`release --task-id UPSTREAM-1208-005-R2` 退出码 0，结果是 no downstream tasks to release。入库后的只读核对：HEAD 里五个代码文件与第 2 轮复审的候选逐字节相同；受保护文件与 20:40 的基线相同（`protected-after-landing.txt`）；`dry-run` 379 张卡无元数据问题，可领的卡是 `UPSTREAM-1208-005-R1`；后端 pid 16414 与调度器 pid 16417 没有重启，线上的进程仍是改动前的代码。
