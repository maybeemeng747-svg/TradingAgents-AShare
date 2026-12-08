FAIL

## 门禁

| 命令 | 退出码 | 末行 |
|---|---|---|
| `scripts/isolated_pytest.sh tests/test_upstream1208_002_point_in_time.py tests/test_upstream1208_002_providers.py -q --tb=short -p no:cacheprovider` | 0 | `136 passed in 2.70s` |
| 同上，外加探针插件（逐条用例 teardown 后比对进程时区），分别在 TZ 未设 / `Asia/Shanghai` / `UTC` / `America/New_York` 下各跑一次 | 0 / 0 / 0 / 0 | 四次均 `136 passed`，`leaks_after_teardown=[]`，会话结束时 TZ 与偏移同开始时一致 |
| 重构的 14 个既有文件（cn_astock、cn_tushare、upstream081_akshare_gap、upstream_v081_absorption、financial_fact_bundle、fund001、fund002、fund006a、fund004a、trading_graph_multi_horizon、data_p0_fund_route、b001r1、data_collection_completion、m008_health_check） | 1 | `1 failed, 468 passed, 2 skipped in 2.32s` |
| `git archive HEAD` 解到仓库外副本，单跑 `tests/test_trading_graph_multi_horizon.py` | 1 | `1 failed, 10 passed in 1.63s` |
| 另 19 个引用到改动模块的既有文件（fund006_integrity_replay、e_series_fixes、g005、g006、raw_evidence_vendor、realtime_quote_provider、tf_ui011、data004、data010–016、data_p0_603629、data_p0_fund_route、cn_astock、cn_tushare） | 0 | `816 passed, 2 skipped in 7.74s` |
| `git diff --check` | 0 | 无输出 |
| 仓库外副本未变异基线（两份新测试加 13 个既有文件） | 0 | `594 passed, 2 skipped in 4.55s` |

- **既有的一条失败不在本 diff 内。** 失败的是 `tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`，报 `KeyError: 'create_fundamentals_integrity_gate'`，位置 `tradingagents/graph/setup.py:246`；HEAD 副本同样失败，该文件未被改动。
- **回归清单是我自己重构的。** 第 1 轮派发里的 14 文件清单在本上下文已不可恢复，运行档案也没列文件名。合计 33 个既有文件：1284 通过、1 条既有失败、4 跳过，比主会话的 459 条宽。
- **离开时的状态。** HEAD `7b91e82`、暂存区空、stash 4 条、`git status` 文件清单与进入时一致，7 个范围文件 SHA 与范围指纹 `aefb10e8…` 未变，`protected` 快照前后一致。临时目录已删。
- **离线。** 所有探针在 `mktemp -d` 目录里跑，带网络封锁，数据源全为替身；未读 `.env`，未调 LLM，未执行 `trading_graph.py` 的两个写盘方法。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:928 — `get_global_news` 新加的日期过滤拿的是第 878 行按本机时区格式化的时间串，进程时区不是北京时间时，“分析日之后的快讯”会漏进来；证据：只替换 `requests.get`、封锁网络，分析日 2026-11-20，财联社三条快讯的北京时间是 11-20 10:00、11-21 07:00、11-21 12:00。进程 TZ 未设（+08:00）只留第一条；`TZ=UTC` 多留“次日早 7 点”，显示为 `Time: 2026-11-20 23:00`；`TZ=America/New_York` 连“次日午 12 点”也留下。Dockerfile 基于 `python3.10-bookworm-slim`，只设 APP_VERSION、PYTHONUNBUFFERED、PYTHONPATH，没有 TZ。tests/test_upstream1208_002_providers.py:820 的 `_epoch_for` 用本机壁钟算 epoch，再由本机壁钟还原，四种时区下 136 条都过，所以测不出来。东财 7×24 路径用服务端字符串，不受影响；当前 +08:00 进程下不触发；建议：第 878 行改用北京时间格式化（如 `datetime.fromtimestamp(int(ctime), tz=BEIJING)` 后去 tz），并补一条把进程 TZ 切到非北京时区的用例，可复用本轮新增的时区夹具；verified
- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:898（astock 同类在 /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:667；对应测试 /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:1382）— “标签与提示按实际渲染的行计算”只钉住了尾部截断和全部可见的乱序帧，没钉住“不可见行排在前面”，也就是历史分析日、接口最新在前的主场景；证据：仓库外副本里把 `report.loc[rendered], visibility.loc[rendered, "basis"]` 换成按接口原序取前 `max_rows` 行（两个 provider 各一条，语法校验通过），594 条全绿。在这个变异体上跑探针：分析日 2024-06-15，8 行最新在前，前 6 行分析日之后才公布，后 2 行无日期、截止日已过。资产负债表输出 `point_in_time=published`、没有提示行，却渲染了这两个推定期；当前代码输出 `statutory_deadline` 且提示列 20240331、20231231。同类边界 `[:max_rows - 1]` 也全绿：最后一个渲染行缺日期时不进提示，标签仍写 published。当前代码在 42 个标签/提示场景加 12 个历史行序场景里全部正确；建议：两个 provider 各补一条历史日期用例，至少 `max_rows+1` 行最新在前、新行未公布、旧行无日期，断言标签和提示恰好等于渲染出的无日期期；再补一条无日期行正好落在最后一个渲染行的用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:950（astock 在 /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:718、745）— 现金流量表和利润表调用点的 `max_rows=12` 没被钉住，7 期用例只走了资产负债表；证据：把这两处调用点改成 `max_rows=10**6`（三条变异），594 条全绿；变异体上第 13 行缺日期时提示列出 20230630，而表里没有这一期，标签也被翻成 statutory_deadline。`_shrink_table(max_rows=12)` 改 6 同样全绿。当前代码正确；建议：给 12 行路径补一条 13 期用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:614 — 挂日期的两行合在一起被钉住了，但各自单独没有被钉住；证据：第 2 轮的同类变异（两行都删）本轮被 HTTP 层用例抓住；只删 614 行或只删 615 行各自全绿。走真实 `_sina_financial_report`（只替换 `requests.get`）跑探针：只删 614 行后，`update_time` 缺失的逾期公司 2025 年报在分析日 2026-05-15 可见（改按截止日推定，带提示行）；只删 615 行后，公告日当天不可见，当前代码可见；建议：HTTP 层载荷里加一条只有 `publish_date` 的期，并断言分析日等于公告日那天可见；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:982 — 同花顺备用路径的注释标签只在资产负债表路径被断言，现金流量表和利润表没有；证据：把这条路径的注释改成 `point_in_time=published`，594 条全绿，可见的提示行仍在；建议：把注释断言并进现有两条同花顺提示用例；verified

## 变异验红

每个变异体都先过 `ast.parse` 加 `compile`，再在仓库外副本跑 594 条。退出码不小于 2 或出现 ERROR 一律记无效，不算变红；跑完还原并比对 SHA。

共 104 条有效：86 条变红，17 条存活，测试阶段无效 0 条。唯一一条构建期无效是 PI28 的目标串抄错，改正后重跑变红。记号：PI 指 point_in_time 测试文件，PR 指 providers 测试文件。

**存活，且已证明不等价**

| 变异 | 偏差 |
|---|---|
| A11、S12（及两者合并） | 按接口原序取前 `max_rows` 行，见第二条发现 |
| A04、S07（`[:max_rows - 1]`） | 最后一个渲染行的推定不进提示，见第二条发现 |
| A01、S04、S05（12 行调用点 `max_rows=10**6`） | 提示列出未渲染的期，见第一条建议级 |
| A24、S24（`_shrink_table` 12 改 6） | 表格行数减半，无人断言 |
| S01、S02（单删 614 或 615） | 见第二条建议级 |
| A20（同花顺注释写 published） | 见第三条建议级 |

**存活，实际等价或只差一个时点**

- PI14（去掉 bool 判断）：`True`/`False` 换算成 1 秒、0 秒，被 1990 年下限拦下。
- PI15（去掉 NaN 判断）：`pd.Timestamp(NaN)` 抛错，被 `except Exception` 接成未知。
- PI06（`>=` 改 `>`）：只在公告日恰好等于报告期一整年时不同。
- PI09（`<` 改 `<=`）：只在入库时间恰好是分析日零点时不同。

**上一轮存活变异体的现状**

| 上轮 | 本轮 |
|---|---|
| S09（astock 日期挂载） | 两行同删被 `astock_sina_real_parse_path_filters_by_publish_date` 抓住；单删存活，见建议级 |
| K15（现金流量表、利润表注释写死 published） | A10 被两条参数化用例抓住 |
| K25/K26/S17/S18（按位置取错配） | A11p、S12p 被两条 shuffled_mixed 用例抓住；换一种按位置取法存活，见阻断级 |
| K07（排序辅助列不 drop） | A08 被 `_has_no_rank_column` 两条用例抓住 |
| N20（本机时区换算） | PI16 被新增的纽约时区用例抓住 |

**变红（85 条）**

akshare 26 条：
- A02、A03、A21：`akshare_sina_assumed_periods_only_count_rendered_rows`
- A05：`akshare_sina_rows_sorted_by_report_period_desc`
- A06、A10、A25：`akshare_sina_frame_without_holder_columns_uses_deadline_estimate`
- A07、A17：`akshare_ths_fallback_sorts_filtered_rows_by_report_period_desc`
- A08：`akshare_sina_balance_sheet_today_output_matches_unsorted_and_has_no_rank_column`
- A09：`akshare_balance_sheet_non_priority_branch_still_drops_holder_columns`
- A12、A22：`akshare_balance_sheet_filters_by_publish_date_and_drops_helper_columns`
- A13：`akshare_cashflow_and_income_filters_and_notice`
- A15：`notice_outputs_are_recognized_as_no_data_by_financial_fact_bundle`
- A16：`ths_frame_as_of_deadline_boundary_day_invisible`
- A18：`akshare_get_fundamentals_notice_on_historical_only`
- A19：`ths_deadline_hint_present_in_cashflow_ths_fallback`
- A23：`akshare_sina_frame_without_holder_columns_uses_deadline_estimate`
- A26：`akshare_get_insider_transactions_notice_on_main_path_only`

astock 19 条：
- S03、S06、S19：`astock_sina_assumed_periods_only_count_rendered_rows`
- S08：`astock_sina_rows_sorted_by_report_period_desc`
- S09、S11a、S11b、S11c：`astock_statements_today_without_internal_keys_marks_deadline_assumption`
- S10、S20、S22、S23：`astock_statements_drop_rows_published_after_analysis_day`
- S13：`astock_statements_without_report_date_column_returns_cannot_judge`
- S14、S15：`astock_global_news_drops_items_after_analysis_day`
- S16：`astock_global_news_keeps_items_on_or_before_analysis_day`
- S17：`astock_get_insider_transactions_notice_with_data_none_without`
- S18：`astock_get_fundamentals_notice_on_historical_only`
- S21（两个日期对调）：`astock_sina_real_parse_path_filters_by_publish_date`

point_in_time 32 条：
- PI01、PI28：`late_refile_sharing_a_normal_day_import_time_is_not_batch`、`sina_batch_import_day_shared_by_three_periods_uses_deadline`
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
- 七个文件全文和 diff 重读。
- 六个调用点的 `max_rows` 与各自 `_shrink_table` 一致（6/6/6/12/12/12），过滤到渲染之间只有选列，没有丢行的步骤。
- `point_in_time.py` 自第 2 轮未变，规则与参考实现 v0.5.21 逐行一致，含“严格早于”的约定。
- 新测试没有复述实现。两条“与不排序逐字比较”的用例按字节比对表格，HTTP 层用例确实走真实解析。

**用户操作视角**
- 当天分析：HEAD 快照与工作树各跑 20 个输出（两个 provider × 三表 × 传今天/不传，加估值画像和内部交易）。三表只多一行 `point_in_time=published` 注释、没有提示行，其余 8 个逐字节相同。
- 标签和提示：用独立 oracle 核对 42 个场景，包括前 6 行内混合、截断位、乱序、历史日期，全部一致。
- `get_fundamentals` 约束：
  - 空串、空白、None、缺参、整数、列表都抛 ValidationError，路由未被调用；带首尾空格的日期去空白后透传。
  - OpenAI 与 Anthropic 两种 schema 转换都产出 `minLength: 1` 和必填。
  - 既有调用方（data_collector、fundamentals_analyst、health_check）都从状态或当天日期取值传入；tradeflow_service 直接走 provider 函数，不经工具，不受影响。
- 两种“没有数据”说明被 `route_to_vendor` 判为非失败串，不会再落到忽略分析日的 yfinance 或 alpha_vantage。
- 非法日期在路由层最终变成 `RuntimeError`，由 `_safe` 记为失败。
- 时区夹具：四种进程时区下无泄漏。

**风控与数据真实性视角**
- 没有发现把失败、未查询或字段缺失写成 0 或“中性”的地方。
- 行列表没有报告期时返回“无法判断”，过滤后为空时返回“分析日时点尚未公布”，都不降级到同花顺。
- 找到一处条件性漏口，即第一条发现。
- 重复索引不可达：akshare 用 `pd.concat` 生成 RangeIndex，astock 用 `pd.DataFrame(items)`。

## 未覆盖

- 新浪接口的真实字段形态没法离线复核。`publish_date` 是 `YYYYMMDD`、`update_time` 是 epoch 秒，依据是运行档案的实测记录和参考实现的解析方式。
- 财联社端点当前是否可用没有验证（不联网）。运行档案记载它返回 404，若属实，第一条发现目前只是潜伏。
- 没跑全量 `tests/`，也没法复现主会话那 14 个文件的原始清单。
- 两条范围外问题本轮没有重验：`_infer_source_status` 把“没有已公布的报告期”判成 HAS_DATA；yfinance、alpha_vantage 收了日期不用，且排在 cn_astock 之前。
- 没有用真实 LLM 验证模型遇到 `curr_date` 校验失败后的重试行为。
- 没有在真实的 UTC 或 Docker 环境里跑，时区结论来自进程内切换 TZ 的探针。