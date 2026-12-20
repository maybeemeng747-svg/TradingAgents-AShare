# 独立复审派发说明 r2 —— UPSTREAM-1208-005-R2（第 1 轮复审 FAIL 后的返工；规则里的第 1 轮修复）

第 1 轮复审（2026-12-20 21:22 至 21:58，报告 `docs/reviews/UPSTREAM-1208-005-R2-20261220-r1-independent-review.md`）判 FAIL：一条 P2（健康检查在这八句不再记命中 vendor 之后把链首写成 vendor、不再标降级，卡面与 DEVLOG 没有披露），四条 P3（`_infer_source_status` 去空白后匹配与路由口径不一致；没有用例钉住“按子串认”；`source_freshness_report.py` 另有一张失败清单不认这八句、主会话清点时漏了；“两条路二选一由孟定”最后是主会话定的、建议请孟追认）。这一轮是修复后的复审，属于规则里“判 FAIL：修复后重新测试、重新派发复审，最多两轮”的第 1 轮。

现在是本机时间 22:37（周日），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**。

## 一、复审对象

相对 HEAD（`b39bc7c`）的未提交 diff，代码五个路径（都还没提交）：

- `tradingagents/dataflows/interface.py`（`967a64a7…`，与第 1 轮候选相同，这一轮没动）
- `tradingagents/graph/data_collector.py`（`4ec53279…`）
- `tradingagents/dataflows/health_check.py`（这一轮新动，`0d8bffdb…`）
- `tradingagents/dataflows/source_freshness_report.py`（这一轮新动，`8d618696…`）
- `tests/test_upstream_1208_005_r2_failure_texts.py`（`330d76ab…`）

五个文件的指纹见 `round2/target-sha256.txt`，范围指纹 `scope-before-review-r2.txt`（DIGEST `95a560b4…`）。实现工 22:25 落盘后主会话核验过（`task.md` 第 9 节）：五个文件与副本上做过全量对照的候选逐字节相同，主会话在工作树里重跑两批的数字与下面第三节相同。相对第 1 轮候选：第 1 轮的三个文件在 `proto/` 里各有一份（`patch.py.txt` 打出来的两个源文件、`test_upstream_1208_005_r2_failure_texts_r1.py.txt`）；这一轮的改动是 `proto/patch_r2.py.txt`（在第 1 轮候选上打，五处锚点）与 `proto/test_upstream_1208_005_r2_failure_texts_r2.py.txt`（80 条，相对第 1 轮只多不少）；相对工作树第 1 轮状态的源码 diff 在 `round2/source-diff-vs-r1-worktree.txt`（61 行）。

文档：`docs/TASKS.md`（本卡“实现要点”新增的 (6)–(9) 与改准的 (5)、“允许修改”补的两个文件）、`docs/DEVLOG.md`（本卡条目已按第 1 轮的发现改写）、运行档案（`task.md` 第 7、8 节是这一轮的自述，不是证据；`worker-brief-r2.md`、`round2/worker-return-r2.txt` 是实现工的待核验声明；`round2/*`、`scope-*`、`protected-*` 是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：`tradingagents/dataflows/providers/` 下任何文件、任何既有测试文件、`api/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/live_smoke.py`、`tradingagents/dataflows/live_source_sampling.py`、`tradingagents/agents/analysts/macro_analyst.py`。

## 二、这一轮改了什么（主会话的说法；请你在代码里核实）

1. **P2**：`health_check.py` 的 `_probe_endpoint` 在“空或过短”与“交回了字符串”两支之间多一支——路由交回的是失败文案（`interface._is_failure_result`）时记 `STATUS_FAILED`、`error` 写 `failure_string_detected`；vendor 留链首、不记降级（降级只在 `OK` 时判），与“每家都抛错”那条路同一口径。同一故障的报告从第 1 轮候选的 `OK / vendor=链首 / fallback_from 为空` 变成 `FAILED / vendor=链首`。它顺带把“交回的任何字符串都记 `OK`”这个既有的 fail-open 收了：六种带标记的失败文案从此也记 `FAILED`。`live_source_sampling.py:504` 的 `actual_vendor` 没有单独改：它取的是命中 vendor，没人命中就是空，与状态 `FAILED` 一致。
2. **P3 (1)**：`_infer_source_status` 用没去首尾空白的 `raw_value` 匹配清单，路由读的也是没去空白的原文。新用例：恰好以清单开头结尾、带首尾空白、“开头冒号之后什么都没有”三种字符串两处判得一样。
3. **P3 (2)**：新用例 `test_the_listings_are_read_as_substrings_wherever_they_sit`——新闻正文中间出现 `News unavailable for ` 时路由判失败去试下一家、快照判 `FAILED`；按开头匹配的两个变异（采集器一侧、路由一侧）从此变红。
4. **P3 (3)**：`source_freshness_report._FAILURE_PATTERNS` 末尾接进 `*CN_ASTOCK_FAILURE_TEXTS`（`from .interface import CN_ASTOCK_FAILURE_TEXTS`；主会话查过没有 provider、`config`、`source_catalog` 反过来引用这几个报告模块）。新用例：八句经 `classify_source_status` 与 `classify_sample_result` 都判 `FAILED`；实时抽样的公告探测落回这句时状态是 `FAILED`、诊断写“接口失败”；13 句正常文案在新鲜度报告里的分类不变（不判 `FAILED`）；清单在它的失败清单里。
5. **P3 (4)**：主会话没有可改的代码。路径（只登记文案、不改文案）是最小且可逆的，卡面写明是主会话定的、报孟知悉；入库后的汇报里把“请追认这一条路径”放在最前面，孟若要换成带标记的文案另立卡。这一条怎么处置由你判断。
6. **清点的补漏**：主会话第 1 轮的清点方法只 grep 了 `unavailable` 与路由那几个名字，漏了自带失败清单的模块。这一轮按字面量重数（`"获取失败"`、`"暂不可用"`、`"ProxyError"` 出现在列表或判断里的非测试代码），与这八句有关而**仍没有改**的还有两处：`tradingagents/dataflows/live_smoke.py:264`（你第 1 轮列在“未覆盖”里）；`tradingagents/agents/analysts/macro_analyst.py:88` 的 `_has_news` 只认 `No news found` 与 `暂不可用`，新闻失败文案长过 100 字时仍当作有新闻（既有，不是这张卡引入的，你第 1 轮没有点到）。两处都写进了卡面与 DEVLOG，报孟定要不要另立卡；你若认为应该在这张卡里改，算发现。不在缺口里的（请核实）：`readiness_score.py` 的 `_status_from_text` 只用于资金流；`fund_lhb_health.py`、`fund_flow_anomaly.py` 只看龙虎榜与资金流文案；`financial_fact_bundle._FAILURE_MARKERS` 有 `unavailable`。
7. 第 1 轮“未覆盖”里其余几条原样保留：无数据与不支持的说明仍记 `HAS_DATA`；`HOT_STOCKS_FAILED` 没有登记；没有把八句改成带标记的文案。

## 三、你自己要重跑的门禁（全部带护栏）

配方同第 1 轮（`reviewer-brief-r1.md` 第三节）：`rsync` 工作树到 `mktemp -d` 的副本，`PYTHON` 指向仓库 `.venv`，`PYTHONPATH` 写进每一条命令，在**副本根目录下**运行，第一步断言 `tradingagents.dataflows.interface`、`tradingagents.dataflows.providers.cn_astock_provider`、`tradingagents.graph.data_collector`、`tradingagents.dataflows.health_check`、`tradingagents.dataflows.source_freshness_report` 的 `__file__` 都落在副本内。

1. 新文件（主会话在副本上：80 passed，拦下 0 次）
2. 第一批：新文件加 `tests/test_data_p0_fund_route.py`、`tests/test_data_collection_completion.py`（140 passed，拦下 1 次）
3. 相关回归，`related-files.txt` 现为 51 个文件（加了健康检查、新鲜度报告、实时抽样的四个测试文件）：候选与干净 HEAD 各 `2 failed, 2761 passed`，拦下 37 次；两条失败同第 1 轮
4. `git diff --check`；五个文件各自 `python -m py_compile`
5. 全量（两层断网）：主会话在副本上跑过两遍——第 2 轮候选第一次 `24 failed, 15934 passed, 21 skipped`（拦下 643 次），多的一条是 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`，机制与上一张卡（`UPSTREAM-1208-005`）第 2 轮复审报告第 22、62 行记的是同一条、同一机制（pytest 收集 unraisable 异常时自己抛 `RecursionError`；那份报告是 `docs/reviews/UPSTREAM-1208-005-20261220-r2-independent-review.md`），这次单独跑 5 次都过、来源没有定位；同一副本同一命令重跑一遍 `23 failed, 15935 passed, 21 skipped`（拦下 643 次），失败清单与干净 HEAD 逐条相同（`proto/full-candidate-r2.txt`、`proto/full-candidate-r2-run2.txt`、`proto/full-clean.txt`，失败清单各有一份 `.failed.txt`）。干净 HEAD 是今晚 21:06 至 21:14 那一趟（`23 failed, 15855 passed, 21 skipped`，拦下 643 次）。你要不要自己跑由你定；要跑就照 `proto/full_proto.sh.txt` 的做法，避开次日 14:00 到 18:00。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏不放行回环地址，不依赖 `sitecustomize`。

## 四、必须做的检查

1. **第 1 轮的一条 P2 与四条 P3 是否真的收口**：逐条对应上面的 1–5，用你第 1 轮的探针重做（探针 D 的那 12 行、探针 F、探针 G 的两个变异），报出现在还成不成立。
2. **返工有没有引入新问题**，尤其：
   - 健康检查的新分支：哪些以前记 `OK` 的检查现在会记 `FAILED`——`_is_failure_result` 是子串匹配，正常数据文本里带 `获取失败`、`暂不可用`、`ConnectionError`、`Unable to connect` 这类字样时会不会被误判；`scripts/run_health_check.py` 生成的报告里 `FAILED` 与 `fallback_count` 的口径；`tests/test_m008_health_check.py`、`tests/test_data017_fund_lhb_health.py`、`tests/test_data_p0_603629.py` 有没有受影响；`vendor` 留链首在 `FAILED` 时是否误导（链首可能不实现这个方法），与“每家都抛错”那条路是否一致。
   - 新鲜度清单的扩大：`classify_source_status` 也给 tradeflow 的数据源新鲜度接口（`api/services/tradeflow_service.py` 的 `get_source_freshness`）与资金流探针（`fund_flow_source_probe.py`）分类——哪些以前判 `HAS_DATA` 或别的状态的文本现在判 `FAILED`；`_detect_failed` 也用于 `error` 字符串，有没有连带影响。
   - `source_freshness_report` 在模块级 import `interface`：以它为入口单独导入一次（`python -c "import tradingagents.dataflows.source_freshness_report"`，在副本里、带护栏）看有没有环或导入副作用；`interface` 导入时会构建 provider 注册表，这对只想要报告模块的调用方（CLI、测试）意味着什么。
   - `_infer_source_status` 改读未去空白的 `raw_value`：其它分支仍读去空白后的 `val`，两段文字并存有没有写错的地方。
   - `live_source_sampling.py:504` 的 `actual_vendor` 在没人命中时为空：诊断文案（`_build_sample_diagnosis`）与 `is_fallback` 在新状态下的表现。
3. **用例是否空转**：主会话这一轮做了十二个变异（`proto/mutate.py.txt` 的 M1–M3、M5–M7，`proto/mutate_r2.py.txt` 的 M4 与 M8–M12；结果 `proto/mutations-r2.txt`），全部变红。你自己至少重做六个（含 M8–M12 里的三个），并找主会话没想到的——例如：健康检查的新分支挪到 `OK` 分支之后、`_is_failure_result` 换成只认六种标记、新鲜度清单接在 `_NORMAL_NO_DATA_PATTERNS` 上、`raw_value` 换成 `val.strip()`、新用例里的真实 provider 换成替身。
4. **文档与事实**：`task.md` 第 7、8 节、TASKS.md 本卡的“实现要点” (5)–(9) 与“允许修改”、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上；第 1 轮指出的“没有披露”有没有改准；有没有新的把没实测的事写成事实的地方（例如“`scripts/run_health_check.py` 生成的报告里这类检查从 OK 变 FAILED”主会话没有实际跑过这个脚本，只是读了代码）。
5. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
6. **三个视角**再走一遍：实现者；用户操作（东财持续拒绝或断网时做一次分析，用户在证据快照、数据源新鲜度页、健康检查报告、实时抽样诊断里各看到什么）；风控与数据真实性（还有没有哪条路径把失败记成有数据；有没有哪条路径把正常数据记成失败）。
7. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

同第 1 轮（`reviewer-brief-r1.md` 第五节）：不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

同第 1 轮：第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。第二节第 6、7 条列的“没有做”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-20 晚 22:37（周日），不在每天 14:00 到 18:00 的时段内；如果到次日 01:30 还没做完，停在安全点，把做到哪一步写清楚交回来。孟本人在主会话里与这张卡有关的话仍是 2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”；第 1 轮判 FAIL 后的返工与这一轮复审是规则里的既定步骤，孟没有再说别的，是否算数由你自己判断。
