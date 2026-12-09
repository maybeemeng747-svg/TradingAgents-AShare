PASS

## 门禁

| 命令 | 退出码 | 末行 |
|---|---|---|
| `scripts/isolated_pytest.sh tests/test_upstream1208_002_point_in_time.py tests/test_upstream1208_002_providers.py -q --tb=short -p no:cacheprovider` | 0 | `156 passed in 3.78s` |
| 同上，加时区泄漏探针插件（逐条用例 teardown 后比对进程时区），分别在 TZ 未设 / `Asia/Shanghai` / `UTC` / `America/New_York` 下各跑一次 | 0 / 0 / 0 / 0 | 四次均 `156 passed`，`leaks_after_teardown=[]` |
| 同上，用插件删掉 `time.tzset` 模拟无该属性的平台 | 1 | `152 passed, 3 skipped, 1 error` |
| 两份新测试反序、各自单跑 | 0 / 0 / 0 | `156 passed`；`65 passed`；`91 passed` |
| 重构的 14 个既有文件（清单同第 3 轮） | 1 | `1 failed, 468 passed, 2 skipped in 2.38s` |
| `git archive HEAD` 解到仓库外副本，单跑 `tests/test_trading_graph_multi_horizon.py` | 1 | `1 failed, 10 passed in 1.36s` |
| 另 19 个引用到改动模块的既有文件 | 0 | `816 passed, 2 skipped in 7.87s` |
| `git diff --check` | 0 | 无输出 |
| 仓库外副本未变异基线（两份新测试加 13 个既有文件） | 0 | `614 passed, 2 skipped in 5.47s`，收集 `616 tests collected` |

- **既有的一条失败不在本 diff 内。** 失败的是 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，HEAD `70bffa9` 副本同样失败。
- **回归清单仍是我自己重构的。** 主会话的 14 文件清单在运行档案里没有文件名，无法逐一对上；合计 33 个既有文件里只有这一条失败。
- **离开时的状态。** HEAD `70bffa9`、暂存区空、stash 4 条、`git status` 与进入时一致，7 个范围文件 SHA 与范围指纹 `13fb615b…` 未变，`protected` 快照前后一致，临时目录已删。
- **离线。** 探针都在 `mktemp -d` 目录里跑，带网络封锁，数据源全为替身；未读 `.env`，未调 LLM，未执行 `trading_graph.py` 的两个写盘方法。

## 发现

- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:884 — 财联社 `ctime` 是占位值时，新加的日期过滤会放行；证据：分析日 2026-11-20，快讯 `ctime` 为 `"0"`、`"1"`、`-1`、`"-1"` 时显示为 `Time: 1970-01-01 08:00` 并被保留，而 `"abc"`、整数 `0`、13 位毫秒、10 的 11 次方都被丢弃。同任务财报路径对这类占位 epoch 按未知处理（`_EPOCH_MIN_SECONDS` 下限）。触发需要接口返回占位时间戳，运行档案记载财联社端点目前返回 404，所以只是潜伏；建议：这里沿用同一个下限，低于下限按日期认不出处理；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:886 — 内层 `except (ValueError, OSError)` 接不住 `OverflowError`，一条越界 `ctime` 会让整批财联社快讯被丢；证据：`ctime=253402272000`（UTC 9999-12-31 16:00）时 `fromtimestamp(..., tz=BEIJING)` 抛 `OverflowError`，整个调用返回 `Global news unavailable: cls: OverflowError`；第 3 轮写法（不带 tz）在同一进程时区下抛的是被接住的 `ValueError`，那条只当日期认不出。`ctime` 不小于 2 的 63 次方时新旧写法都是整批丢，属既有行为。另有一个窗口方向相反：`ctime=-62135596800` 新写法得到 `0001-01-01 08:05`，历史分析日照样保留，旧写法按日期认不出丢弃。都是不可能出现的数值；建议：内层改接 `(ValueError, OSError, OverflowError)`；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_point_in_time.py:620 — `test_snapshot_notice_fetch_time_is_beijing` 用了 `_ny_process_tz` 夹具，却没有像同文件 398 行那样加 `skipif(not hasattr(time, "tzset"))`；证据：删掉 `time.tzset` 模拟后，这条在夹具 setup 阶段报 `AttributeError`，结果是 `152 passed, 3 skipped, 1 error`，另外三条依赖切时区的用例都正常跳过。CI 只跑 ubuntu，所以只影响在 Windows 本机跑测试的人；建议：补同一行 skipif，或把夹具 setup 里的 `time.tzset()` 也放进 `hasattr` 判断；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:1821 — `test_astock_statements_empty_items_early_return_locked` 名义上锁定空结果早退，实际只断言子串，锁不住；证据：把三个 getter 里的 `if not items:` 逐个改成 `if False:`，三个变异体都是 `614 passed, 2 skipped`。去掉资产负债表那一处后，输出从 `No balance sheet data found for 600519.SH` 变成带标题的“无法判断各期财报…（接口未返回可识别的报告期）”，子串仍然在。早退本身是既有行为，与时点无关，下游两种都按无数据识别；建议：改成断言整串相等；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:898 — 同一行注释重复了两遍，/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:668 也一样；另外 /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:1803 的“二-E”小节标题下面没有任何用例（断言并进了 1077、1089 两条既有用例）。证据：相邻重复行扫描只命中这两处；建议：提交前删掉；verified

## 变异验红

每个变异体依次过 `ast.parse` 加 `compile`，再跑一次 `--collect-only` 确认收集到 616 条，然后跑 614 条测试。收集数不对、退出码不小于 2、出现 ERROR 一律记无效；跑完还原并比对 SHA。

共 114 条有效：109 条变红，5 条存活，无效 0 条。记号：PI 指 point_in_time 测试文件，PR 指 providers 测试文件。

**本轮新增代码**

| 变异 | 结果 |
|---|---|
| 财联社时间去掉 `tz=BEIJING`（回到第 3 轮写法） | 被 `astock_global_news_cls_times_are_beijing_wall_clock` 抓住 |
| `tz=BEIJING` 换成 UTC | 同上 |
| 显示格式 `%Y-%m-%d %H:%M` 改成带 `T` | 同上 |
| `snapshot_notice` 改回 `datetime.now()` | 被 `snapshot_notice_fetch_time_is_beijing` 抓住 |
| `datetime.now(BEIJING)` 换成 UTC | 同上 |

**第 3 轮存活变异逐条**

| 第 3 轮 | 本轮 |
|---|---|
| A11、S12（按接口原序取前 `max_rows` 行） | 被两个 provider 的 `*_front_invisible_rows_render_only_assumed_tail` 抓住 |
| A04、S07（`[:max_rows - 1]`） | 被 `*_assumed_row_on_last_rendered_slot` 抓住 |
| A01、S04、S05（12 行调用点 `max_rows=10**6`） | 被 `*_twelve_row_paths_pin_max_rows` 抓住 |
| A24、S24（`_shrink_table` 12 行改 6 行；利润表一处也补测） | 被 `akshare_twelve_row_paths_pin_max_rows`、`astock_twelve_row_paths_pin_max_rows` 抓住 |
| S01、S02（单删挂公告日、单删挂入库时间） | 被 `astock_sina_real_parse_path_single_date_rows` 抓住 |
| A20（同花顺注释写 published） | 被 `ths_deadline_hint_present_in_cashflow_ths_fallback` 抓住 |
| PI06（`published >= year_later` 改 `>`） | 被 `published_exactly_one_year_after_report_counts_as_lost` 抓住 |
| PI09（`updated < cutoff` 改 `<=`） | 被 `updated_exactly_on_cutoff_midnight_invisible_on_the_day` 抓住 |
| PI14（去掉 bool 判断） | 仍存活，等价：`True`/`False` 换算成 1 秒、0 秒，被 1990 年下限拦下 |
| PI15（去掉 NaN 判断） | 仍存活，等价：`pd.Timestamp(NaN)` 抛错，被 `except Exception` 接成未知 |

**本轮新出现的非等价存活**

- S25、S25b、S25c（三个 getter 的空结果早退去掉）：见上面第四条发现。

**其余变红（80 条）**

akshare 24 条：
- A02、A03、A21：`akshare_sina_assumed_periods_only_count_rendered_rows`
- A05：`akshare_sina_rows_sorted_by_report_period_desc`
- A06、A10、A23、A25：`akshare_sina_frame_without_holder_columns_uses_deadline_estimate`
- A07、A17：`akshare_ths_fallback_sorts_filtered_rows_by_report_period_desc`
- A08：`akshare_sina_balance_sheet_today_output_matches_unsorted_and_has_no_rank_column`
- A09：`akshare_balance_sheet_non_priority_branch_still_drops_holder_columns`
- A11p：`akshare_sina_shuffled_mixed_rows_hint_lists_only_assumed_period`
- A12、A22：`akshare_balance_sheet_filters_by_publish_date_and_drops_helper_columns`
- A13：`akshare_cashflow_and_income_filters_and_notice`
- A15：`notice_outputs_are_recognized_as_no_data_by_financial_fact_bundle`
- A16：`ths_frame_as_of_deadline_boundary_day_invisible`
- A18：`akshare_get_fundamentals_notice_on_historical_only`
- A19：`ths_deadline_hint_present_in_cashflow_ths_fallback`
- A26：`akshare_get_insider_transactions_notice_on_main_path_only`

astock 20 条：
- S03、S06、S19：`astock_sina_assumed_periods_only_count_rendered_rows`
- S08：`astock_sina_rows_sorted_by_report_period_desc`
- S09、S11a、S11b、S11c：`astock_statements_today_without_internal_keys_marks_deadline_assumption`
- S10、S20、S22、S23：`astock_statements_drop_rows_published_after_analysis_day`
- S12p：`astock_sina_shuffled_mixed_rows_hint_lists_only_assumed_period`
- S13：`astock_statements_without_report_date_column_returns_cannot_judge`
- S14、S15：`astock_global_news_drops_items_after_analysis_day`
- S16：`astock_global_news_keeps_items_on_or_before_analysis_day`
- S17：`astock_get_insider_transactions_notice_with_data_none_without`
- S18：`astock_get_fundamentals_notice_on_historical_only`
- S21（两个日期对调）、S09both（两行同删）：`astock_sina_real_parse_path_filters_by_publish_date`

point_in_time 27 条：
- PI01：`late_refile_sharing_a_normal_day_import_time_is_not_batch`
- PI02、PI04、PI05、PI29：`published_not_after_report_period_is_discarded`
- PI03：`unparseable_report_period_not_saved_by_valid_update_time`
- PI07：`published_equal_to_cutoff_invisible_but_update_previous_evening_visible`
- PI08：`published_equal_to_cutoff_without_update_is_invisible`
- PI10、PI11：`statement_visibility_basis_labels_and_index`
- PI12、PI13：`epoch_to_beijing_placeholders_and_out_of_bounds_are_unknown`
- PI16：`local_iso_to_beijing_none_converts_from_process_tz`
- PI17：`local_iso_to_beijing_with_explicit_timezones_and_dst`
- PI18：`today_iso_delegates_to_cn_today_str`
- PI19：`astock_global_news_drops_items_after_analysis_day`
- PI20：`astock_global_news_today_keeps_unparseable_drops_future_dates`
- PI21、PI39：`resolve_as_of_defaults_to_today_for_missing`
- PI22：`date_digits_accepts_and_rejects`
- PI23：`report_deadline_statutory_month_end_rollover`
- PI24、PI25：`sina_provenance_header_published_vs_statutory`
- PI26：`snapshot_notice_only_for_historical_dates`
- PI27：`is_historical_only_strictly_before_today`
- PI28：`sina_batch_import_day_shared_by_three_periods_uses_deadline`
- PI30：`none_visible_notice_starts_with_recognizable_no_data_sentence`
- PI31：`cannot_judge_notice_starts_with_recognizable_no_data_sentence`
- PI32：`deadline_assumption_hint_and_ths_constant_wording`
- PI33：`rewrite_one_year_later_falls_back_to_statutory_deadline`
- PI36：`local_iso_to_beijing_non_string_values_are_unknown`

工具 12 条：
- T01、T05、T09：`get_fundamentals_tool_rejects_blank_curr_date`
- T02、T03、T04：`statement_tools_reject_blank_curr_date`
- T06、T07、T08：`statement_tools_require_curr_date_in_schema`
- T10、T11、T12：`statement_tools_pass_curr_date_through_to_vendor`

trading_graph 2 条：G01、G02 被 `trading_graph_text_write_open_calls_have_utf8_encoding` 抓住。

## 三个视角核查记录

**实现者视角**
- 本轮代码改动只有四处：astock 导入 `BEIJING`、财联社时间加 `tz=BEIJING`、`snapshot_notice` 改 `datetime.now(BEIJING)`、两处重复注释。其余与第 3 轮逐行相同（相邻重复行扫描与 SHA 比对）。
- 财联社时间的显示与过滤一致：`Time:` 行是北京时间壁钟，过滤取同一串的前 10 位。
- `ctime` 缺失、`None`、空串、非数字、13 位毫秒、浮点字符串的处理与改动前相同，都是日期认不出。
- `snapshot_notice` 在 +08:00 进程下文本不变，告警首行与下游识别不变。
- 新用例没有复述实现，也没有互相依赖（反序、单跑结果一致）。
- 写死的分析日都靠 autouse 夹具固定“今天”，不随真实日期漂移。抓取时间那条用真实时钟，容差 180 秒，跨零点也成立。

**用户操作视角**
- 当天分析：HEAD 快照与工作树各跑 20 个输出，三表只多一行 `point_in_time=published` 注释、没有提示行，估值画像与内部交易逐字节相同。
- 当天快讯：不含未来日期条目时与 HEAD 逐字相同；含未来日期条目时只少掉那一条（第 1 轮起的设计）。
- 标签与提示：独立 oracle 核对 44 个场景全部一致，包括不可见行在前、无日期行落在最后一个渲染行、12 行路径、乱序混合帧。
- 四个工具：空串、空白、None、缺参、整数都抛 ValidationError 且不路由；OpenAI 与 Anthropic schema 转换都带 `minLength: 1` 和必填。
- 六种“没有数据”说明被路由判为非失败串，不会落到忽略分析日的 yfinance 或 alpha_vantage。

**风控与数据真实性视角**
- 第 3 轮的时点漏口已闭合：`TZ=UTC` 与 `TZ=America/New_York` 下，分析日 2026-11-20 只留北京时间 11-20 10:00 那条快讯。
- 财联社路径剩下两处只对异常数值才出现的偏差，见前两条建议级。
- 没有发现把失败、未查询或字段缺失写成 0 或“中性”的地方。

## 未覆盖

- 新浪与财联社接口的真实字段形态没法离线复核。财联社端点是否仍在返回 404 也未验证，前两条建议级的现实可达性都取决于它。
- 没跑全量 `tests/`，也没法复现主会话那 14 个文件的原始清单。
- 没有在真实的 Windows、UTC 容器里跑，相关结论来自进程内删属性和切换 TZ 的探针。
- 没有用真实 LLM 验证模型遇到 `curr_date` 校验失败后的重试行为。
- 两条范围外问题本轮没有重验，按派发说明仍未修：`_infer_source_status` 把无数据说明判成 `HAS_DATA`；yfinance 与 alpha_vantage 的三表不读分析日且排在 cn_astock 之前。