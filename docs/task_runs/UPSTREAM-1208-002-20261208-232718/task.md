# UPSTREAM-1208-002 兜底数据源的时点诚实

- 2026-12-08 23:27（Asia/Shanghai）领取，状态 `in_progress`。来源：用户 2026-12-08 转达侧会话的上游对照调查并指示“布置任务后接着开发”。
- 基线 HEAD `7b91e82`（本地，未 push；远端 `myfork` 在 `38b9f80`）。工作树里只有用户另一个会话留下的两份未跟踪归档文档 `docs/reviews/session-archive-20261207-*.md`，不纳入本任务。
- 模型分工：实现 `flash-worker`（GLM-5.3-Flash），独立复审 `independent-reviewer`（GLM-5.4，只读），主会话（GLM-5.4）盘点、设计、核验与结论。

## 范围

- 允许：`tradingagents/dataflows/providers/cn_akshare_provider.py`、`tradingagents/dataflows/providers/cn_astock_provider.py`、新增 `tradingagents/dataflows/providers/point_in_time.py`（领取时补入卡片，规则只写一份）、`tradingagents/agents/utils/fundamental_data_tools.py`、`tradingagents/graph/trading_graph.py` 的两处写文件的 `open`、对应测试、本档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- 禁止：`cn_tushare_provider.py` 与默认 provider 顺序、`tradingagents/prompts/`、生产数据库、`eval_results/`、无关 provider、评分与门禁逻辑；不调用真实 LLM，测试不触网。

## 领取前盘点（主会话，只读）

所有接收 `curr_date` 的数据接口，共 21 个。归类三种：按时点截断、实时快照并告警、未实现存根。

### `cn_akshare_provider.py`（akshare 1.18.30）

| 接口 | 现在对分析日的处理 | 归类 | 本卡动作 |
|---|---|---|---|
| `get_indicators` L632 | 取数窗口终点就是分析日 | 按时点截断 | 补 1 条时点测试 |
| `get_fundamentals` L691 | 收了不用。公司画像加新浪关键指标最近 8 期 | 实时快照并告警 | 顶部告警 |
| `get_balance_sheet` L924 | 收了不用。主源 `ak.stock_financial_report_sina`，备用 `ak.stock_financial_abstract_new_ths` | 按时点截断 | 按公告日截断 |
| `get_cashflow` L953 | 同上，经 `_financial_report_sina` | 按时点截断 | 按公告日截断 |
| `get_income_statement` L960 | 同上 | 按时点截断 | 按公告日截断 |
| `get_global_news` L1004 | `ak.news_cctv(date=分析日)`；当日为空回看 3 天，标题写明回退到哪天 | 按时点截断 | 补 1 条时点测试 |
| `get_insider_transactions` L1049 | 主路径收了不用（新浪主要股东表最近 20 行）；新闻降级路径按分析日取近两周 | 主路径：实时快照并告警 | 主路径顶部告警 |

### `cn_astock_provider.py`

| 接口 | 现在对分析日的处理 | 归类 | 本卡动作 |
|---|---|---|---|
| `get_indicators` L335 | 同 akshare | 按时点截断 | 补 1 条时点测试 |
| `get_fundamentals` L385 | 收了不用。东财画像、腾讯实时估值、巨潮 | 实时快照并告警 | 顶部告警 |
| `get_balance_sheet` L612、`get_cashflow` L631、`get_income_statement` L650 | 收了不用。直连新浪接口，`_sina_financial_report` 解析时把每期的 `publish_date`、`update_time` 丢掉 | 按时点截断 | 按公告日截断 |
| `get_global_news` L766 | 分析日只进了标题；正文是财联社和东财 7×24 的最新快讯，不按日期过滤 | 按时点截断 | 丢弃分析日之后的条目 |
| `get_insider_transactions` L841 | 收了不用 | 实时快照并告警 | 有数据时顶部告警 |

### `cn_tushare_provider.py`（主源，只归类不改）

| 接口 | 对分析日的处理 | 归类 |
|---|---|---|
| `get_indicators` L640 | 抛 `NotImplementedError`，委托本地计算 | 未实现存根 |
| `get_fundamentals` L645 | 用了。历史日期直接拒绝公司画像；估值按交易日、财务指标与业绩预告按公告日过滤 | 按时点截断 |
| `_statement` L866 及三个财报接口 | 按公告日不晚于分析日过滤 | 按时点截断 |
| `get_news`、`get_global_news`、`get_insider_transactions` L1210–1217 | 抛 `NotImplementedError` | 未实现存根 |

### 盘点时确认的事实

- akshare 的 `stock_financial_report_sina` 读的是同一个新浪接口（`CompanyFinanceService.getFinanceReport2022`，`num=1000`），返回的宽表除了「报告日」，每行还带「公告日期」（接口的 `publish_date`）和「更新日期」（`datetime.fromtimestamp(update_time).isoformat()`，本机时区的壁钟时间）。现有代码没用这两列。
- 备用源 `ak.stock_financial_abstract_new_ths` 是长表，只有 `report_date`，没有公告日。
- 2026-12-08 23:19 对免费公开接口各探 1 次（不是 LLM，不是收费接口）：新浪 600519 利润表 `report_list` 每期带 `publish_date`（`YYYYMMDD` 字符串）和 `update_time`（ epoch 秒）。实测与 simonlin v0.5.21 的说明一致：入库多在公布前一晚（2026 年三季报 10-30 18:40 入库、10-31 公布）；两个日期都会被后来的报表改写（2025 年三季报的公告日和入库时间都被改到 2026-10-30），但不会早于实际公布。
- 调用方全都已经按关键字传 `curr_date`（`data_collector.py` L921–924、`fundamentals_analyst.py` L49–52、`health_check.py`、`financial_fact_bundle.py` L379），把工具参数改成必填不会打断现有调用。
- 公司画像解析 `instrument_identity.extract_profile_from_fundamentals` 只认 `### Company Profile` 段，正文最前面加一行告警不影响它。

## 公告日规则（参考 simonlin1212/TradingAgents-astock v0.5.21，Apache-2.0）

一份财报在分析日当天算“已公布”，满足任一条即可：

1. 公告日严格早于分析日。公告日当天收盘后才发的也有，所以要严格早于。
2. 入库时间（换成北京时间）早于分析日当天零点。多数是公布前一晚入库。
3. 两个日期都晚于报告期一年以上，或者都没有：说明原始公布日已被后来的报表改写丢失，只能假定按时披露，过了法定披露截止日才算已公布。截止日：一季报、三季报为报告期结束后 1 个月，半年报 2 个月，年报 4 个月，非标准报告期按 4 个月。逾期披露的公司两个日期都还在一年内，不走这条，否则截止日一过就提前看到它还没发的财报。

另有三条细则：公告日不晚于报告期的当作没有（上市前的数据有写成报告期当天的）；新浪 2020-03-13 给全市场做过一次批量入库，被 3 期及以上共用的这一天不算原始入库时间，这些期按截止日判断；报告期解析不出来的行不展示。

与主源的两处差异：主源 Tushare 用公告日不晚于分析日，兜底用严格早于，差一天时兜底更保守；主源遇历史日期直接拒绝公司画像，兜底改为顶部告警（卡片第 3 条）。

## 设计（写进派发说明）

1. 共享模块 `point_in_time.py`：`resolve_as_of`（空值当今天，`YYYY-MM-DD`、`YYYY/MM/DD`、`YYYYMMDD` 都认，其余抛 `ValueError`，与主源 `_date_digits` 一致）、`is_historical`、`snapshot_notice`、`report_deadline`、`statement_available`、两个时间换算函数。今天的日期只从 `today_iso` 一处取，测试可替换。
2. 告警只在“给了分析日且早于今天”时出现在正文第一行，原文以“实时快照，不是分析日时点数据”开头并写明分析日与抓取时间。当天分析、不传日期的调用输出不变。
3. 三张表：先过滤再选列、再截断行数。akshare 主源用「公告日期」「更新日期」；备用同花顺摘要没有公告日，按截止日推定并在表前写明。astock 的 `_sina_financial_report` 把 `publish_date`、`update_time` 以内部键 `_公告日`、`_入库时间` 带回，渲染前丢弃。过滤后一行不剩时返回写明原因的说明，不写“没有财报”。
4. astock `get_global_news`：丢弃日期晚于分析日的条目；日期解析不出且分析日早于今天时也丢弃；一条不剩时返回写明原因的说明。
5. 三个财报工具的 `curr_date` 改为仅关键字、必填。
6. `trading_graph.py` 两处写文件的 `open` 加 `encoding="utf-8"`。

## 范围外发现（不在本卡修，收尾时报给用户）

- astock `get_insider_transactions` 用的东财报表 `RPT_INSIDER_SHAREHOLDERS` 实测已不存在（返回“报表配置不存在”，代码 9501），线上恒返回“没有数据”这种正常字符串，不触发降级。
- astock `get_global_news` 的财联社端点 `https://www.cls.cn/nodeapi/telegraphList` 实测返回 404 的 HTML，主路径恒失败，目前只有东财 7×24 在出数。

## 证据

### 改动前基线（主会话）

- 受影响的 14 个既有测试文件经 `scripts/isolated_pytest.sh` 跑：`459 passed, 2 skipped`，退出码 0；跑前跑后 `protected` 快照一致。
- 实测确认字段形态（免费公开接口各探 1 次，共 9 个请求：新浪财报 2 次、东财数据中心 3 次、财联社 2 次、东财 7×24 1 次、同花顺 1 次；都不是 LLM，也不是收费接口）：akshare 1.18.30 的 `stock_financial_report_sina` 返回 104 行 × 147 列的宽表，「报告日」「公告日期」是 `YYYYMMDD` 字符串，「更新日期」是本机时区的 ISO 字符串；同花顺摘要是长表，每个报告期 24 行，`report_date` 形如 `2026-09-30`，且**不按日期排序**（第一期为 2026-09-30，其后依次是 2017-06-30、2019-12-31）。

### 实现（flash-worker，GLM-5.3-Flash，共两轮）

- 第 1 轮：新建 `point_in_time.py`；两个 provider 接入；三个财报工具的 `curr_date` 改为仅关键字、必填（langchain-core 1.2.28 实测 schema 的 `required` 含 `curr_date`）；`trading_graph.py` 两处写文件的 `open` 加 `encoding="utf-8"`；新测试 86 条，8 项变异验红全部先红后绿。实现工两轮的首行返回词都不是规定的四个之一（“已完成”“完成”），内容完整，主会话按待核验声明逐项核对。
- 主会话第 1 轮核验查出 6 处问题，全部有复现证据（见下一节），派回返工。
- 第 2 轮：修复上述 6 处，新测试增至 98 条，4 项变异验红全部先红后绿。实现工在返工中另发现并修了一处：`get_global_news` 原先按名字导入 `today_iso`，测试里替换 `point_in_time.today_iso` 拦不到，那条用例只在 2026-12-08 当天能过；改为经由共享模块的 `keeps_unparseable_dates` 取“今天”。

### 主会话核验（2026-12-08 夜至 12-09 凌晨）

- 每轮返回后守卫：HEAD `7b91e82` 未变、暂存区为空、新增改动只在允许路径、`protected` 快照一致。
- 读了全部 diff 与两份新测试。最终回归（14 个既有文件 + 2 个新文件）`557 passed, 2 skipped`，退出码 0，即基线 459 加新增 98；`git diff --check` 退出码 0；源码里没有变异验红的残留标记。
- 第 1 轮查出并已修的 6 处：
  1. 新的“分析日之前没有已公布的报告期”“无法判断”两种说明，实测被 `financial_fact_bundle._statement_capture` 判成 `QUERY_FAILED`（“nonempty provider payload could not be parsed as …”）。下游靠英文无数据句识别 `NORMAL_NO_DATA`。改为说明以 `No balance sheet data found for … as of …` 这类原有句式开头、后接中文说明；修后实测四种输出（两个 provider × 两种说明）全部是 `NORMAL_NO_DATA`。
  2. 入库时间为 `0`、`-1`、`"0"`、`1`、`True` 时被换算成 1970 年，使该期对任何分析日永久可见。加下限 1990-01-01，之前的一律当作未知。
  3. 入库时间越界（`9999999999`、`1e18`）抛 `OutOfBoundsDatetime` 且未被接住，整个财报调用会崩。改为认不出即未知。
  4. `date_digits(pd.NaT)` 抛 `NaTType does not support strftime`（`pd.NaT` 是 `datetime` 的实例）。改为未知，`resolve_as_of(pd.NaT)` 于是走正常的 `ValueError`。
  5. 指定 IANA 时区时遇夏令时空档或有歧义的时间会漏出 pytz 异常；ISO 列里混进整数会被当成 1970 年的纳秒时间戳。都改为未知。
  6. akshare 帧里没有可识别的「报告日」时谎称“没有一期公布”，改为“无法判断”；同花顺长表过滤后未排序，`_shrink_table` 可能把 2017 年的行排在最前，改为按报告期稳定降序。
- 规则推演：把实测得到的 600519 八个报告期（含被改写到 2026 年的公告日与入库时间）代入规则，16 个分析日的可见性与预期一致——2026 年三季报在 10-30 不可见、10-31 可见；半年报 8-14 不可见、8-15 可见；2025 年三季报因两个日期都被改写，按法定截止日到 2025-11-01 才可见；2020-03-13 批量入库被 6 期共用时，2019 年三季报 2019-11-01 即可见，2019 年年报到 2020-03-14 才可见。
- 当天分析不受影响：akshare 资产负债表带溯源注释与去掉注释解析出的财务事实相同（各 6 条）；经 `financial_fact_bundle._statement_capture` 是 `HAS_DATA`；公司画像解析在正文最前有告警行时结果不变。

### 独立复审（independent-reviewer，GLM-5.4，只读，全新上下文）

- 第 1 轮（2026-12-09 00:10–00:31）**FAIL**：报告 `docs/reviews/UPSTREAM-1208-002-20261209-independent-review.md`，解析器 `FAIL P0=0 P1=0 P2=2 P3=7`。返回后守卫：HEAD、暂存区、`git status` 与复审前一致，范围指纹 `1eac7b36…` 未变，`protected` 一致。复审员自跑门禁 `98 passed` 与 `557 passed, 2 skipped`，在仓库外副本做了 58 条变异（52 条变红），并把参考实现的 36 组公告日向量代入 `statement_available`，可见性逐条一致；当天分析输出与改动前逐字比较，只差溯源注释与同花顺提示行。
- 两条 P2：
  1. 新浪路径在公告日与入库时间整体缺失时按法定截止日放行，但溯源注释仍写 `point_in_time=published`，也没有表前提示——卡片验收要求“公告日缺失时保守不可见或显式告警”，这条路径两者都不满足（逾期披露公司的例子：分析日 2026-05-15 能看到 2025 年报）。
  2. “批量入库只认 2020-03-13”这条守卫没有用例锁定（把判定改成任意日期被三期以上共用都算批量，98 条仍全绿）；同花顺截止日边界与“报告期认不出则不展示”两处也没有用例锁定。
- 七条建议级里随本轮一并修的四条：空白 `curr_date` 能绕过“必填”；`today_iso()` 用本机时区而不是北京时间（仓库已有 `cn_today_str()`）；同花顺提示只说了逾期披露可能提前可见，没说提前披露的报表要等到截止日之后才看得到；新浪行过滤后没有按报告期重排。另一条是 4 处代码标注缺 `point_in_time_honesty` 后缀，一并补齐。
- 不在本卡修的两条（文件在禁止范围内，收尾时报给用户）：`data_collector._infer_source_status` 把“没有已公布的报告期”说明判成 `HAS_DATA`（对 astock 原有的 `No … data found` 也是同样结果，属既有弱点）；`yfinance`、`alpha_vantage` 的三表函数收了 `curr_date` 不用也不告警，且排在 `cn_astock` 之前，Tushare 与 akshare 同时失败时历史分析会先落到它们。
- 第 1 轮之后的修复（实现工第 3 轮，主会话核验后回归 `580 passed, 2 skipped`）：新浪路径只要有可见行是按法定截止日推定的，注释改写 `point_in_time=statutory_deadline`，并在表前列出被推定的报告期（共享函数 `statement_visibility`、`deadline_assumption_hint`、`sina_provenance_header`）；补“非 2020-03-13 的同一入库时间被三期共用不算批量”“同花顺截止日边界”“报告期认不出但入库时间有效不展示”三组用例；三个财报工具的 `curr_date` 加空白校验；`today_iso()` 改为委托 `trade_calendar.cn_today_str()`（北京时间）；同花顺提示补全另一半；两条新浪路径过滤后按报告期稳定降序；补齐标注后缀。
- 第 2 轮（2026-12-09 00:45–01:01）**FAIL**：报告 `docs/reviews/UPSTREAM-1208-002-20261209-r2-independent-review.md`，解析器 `FAIL P0=0 P1=0 P2=2 P3=5`。返回后守卫：HEAD、暂存区、`git status` 与复审前一致，范围指纹 `5852bb62…` 未变，`protected` 一致。复审员自跑门禁 `121 passed` 与 `580 passed, 2 skipped`，在仓库外副本做了 73 条变异（62 条变红），上一轮存活的 7 条里 4 条已被抓住；并写明“代码行为本身这一轮没有查出错误，两条阻断级发现都是测试缺口”。
- 第 2 轮两条 P2：astock 把 `publish_date`、`update_time` 挂到行上的两行代码没有任何用例经过真实的 `_sina_financial_report`（删掉后全绿）；“按截止日推定”的标签与提示行只在 akshare 资产负债表、且行序已降序的帧上被断言。五条建议级：akshare 排序辅助列的 drop 没被锁定、本机时区换算在 +08:00 机器上杀不掉、`assumed_periods` 按截断前的全部可见行计算、`get_fundamentals` 工具没有空白校验、测试里有个无引用常量。
- 复审员自报的一次违规：一条探针脚本漏了替换数据源，意外向新浪财报公开接口发了 3 次只读请求（sh600519 利润表；无凭据、未写任何文件、返回数据未用作证据）。不是 LLM，不是收费接口；主会话已核对工作树与红线路径未受影响。
- 主会话的一处更正：第 1 轮 FAIL 之后曾对用户说“这是最后一个修复名额”，说早了。规则是“修复并重新复审，最多两轮”，第 1 轮 FAIL 后的修复是第一轮，第 2 轮 FAIL 后的修复是第二轮。
- 第 2 轮之后的修复（实现工第 4 轮，主会话核验后回归 `595 passed, 2 skipped`）：补走真实 `_sina_financial_report` 的用例（只替换 `requests.get`）；“按截止日推定”的标签与提示行参数化到两个 provider 的三个 getter；补“接口乱序加混合有日期与无日期行”用例；补 akshare 排序辅助列的用例；补把进程 `TZ` 切到纽约的时区换算用例；两个 helper 加 `max_rows`，只对会渲染出来的行计算被推定的报告期；`get_fundamentals` 工具加空白校验。主会话在仓库外副本对第 2 轮存活的 7 类变异逐类复验，全部有用例变红。
- 第 3 轮（2026-12-09 01:12–01:38）**FAIL**：报告 `docs/reviews/UPSTREAM-1208-002-20261209-r3-independent-review.md`，解析器 `FAIL P0=0 P1=0 P2=2 P3=3`。返回后守卫：HEAD、暂存区、`git status` 与复审前一致，范围指纹 `aefb10e8…` 未变，`protected` 一致，stash 仍是 4 条旧条目。复审员自跑门禁 `136 passed` 与 `595 passed, 2 skipped`；在仓库外副本做了 104 条语法有效的变异，86 条变红、17 条存活（其中 4 条等价或只差一个时点）；用独立核对程序验证了 42 个标签与提示场景、12 个历史行序场景，当前代码全部正确；当天分析 20 个输出与改动前逐字节比较，三表只多一行 `published` 注释。另确认一条既有失败不在本卡范围：`tests/test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`（`KeyError: 'create_fundamentals_integrity_gate'`，`tradingagents/graph/setup.py:246`，HEAD 副本同样失败）。

## 停止记录（2026-12-09 01:40，NEEDS_HUMAN）

规则给的两轮修复名额已用完，第 3 轮仍 FAIL，主会话按规则停止：不做第三轮修复，候选改动不暂存、不提交，任务不标 done，后续任务不启动。

第 3 轮剩下的两条 P2：

1. astock `get_global_news` 新加的日期过滤，取的是既有代码按本机时区格式化的快讯时间串。进程时区不是北京时间时，“分析日之后的快讯”会漏进来：`TZ=UTC` 下北京时间次日早 7 点的快讯显示成分析日 23 点而被保留；`TZ=America/New_York` 下次日午 12 点的也留下。线上进程是 +08:00，财联社端点目前返回 404，所以现在不触发；但 `Dockerfile` 基于 `python3.10-bookworm-slim` 且没设 `TZ`。东财 7×24 路径用服务端字符串，不受影响。测试测不出来，是因为用例的辅助函数用本机壁钟算 epoch、再由本机壁钟还原。修法：格式化改用北京时间，并补一条把进程 `TZ` 切到非北京时区的用例。
2. “标签与提示按实际渲染的行计算”只用例钉住了尾部截断和全部可见的乱序帧，没钉住“不可见行排在前面”——也就是历史分析日、接口最新在前的主场景。把计算改成按接口原序取前 `max_rows` 行，或 `[:max_rows - 1]`，全部用例仍通过。当前代码在复审员的逐场景核对里是正确的。修法：两个 provider 各补一条历史日期用例，再补一条无日期行正好落在最后一个渲染行的用例。

三条建议级：现金流量表和利润表调用点的 `max_rows=12` 没被钉住（补 13 期用例）；挂 `publish_date`、`update_time` 的两行各自单独没被钉住（HTTP 层载荷里加一条只有 `publish_date` 的期）；同花顺备用路径的注释标签只在资产负债表路径被断言。

工作树现状（都未暂存、未提交）：

- 候选代码与测试 7 个文件：`tradingagents/dataflows/providers/point_in_time.py`（新建）、`tradingagents/dataflows/providers/cn_akshare_provider.py`、`tradingagents/dataflows/providers/cn_astock_provider.py`、`tradingagents/agents/utils/fundamental_data_tools.py`、`tradingagents/graph/trading_graph.py`、`tests/test_upstream1208_002_point_in_time.py`（新建）、`tests/test_upstream1208_002_providers.py`（新建）。
- `docs/TASKS.md`、`docs/DEVLOG.md`、本档案与三份复审报告随本次停止记录做纯文档提交。
- 线上后端进程（自 2026-11-11 14:16 起未重启）没有加载这批候选，线上行为与改动前相同；这批文件只在后端进程里使用，前端 dev server 不涉及。

待用户决定：授权再做一轮修复与复审（约一行代码加几条用例），还是放弃这批候选。

## 用户特批轮（2026-12-09 12:25 起）

用户 2026-12-09 12:25 回复“授权”。主会话按“授权 002 再做一轮修复与复审”执行（即停止记录里的第一个选项），不包括 push、重启后端或清理生产库。任务状态由 blocked-human 改回 in_progress。本轮范围：第 3 轮剩下的 2 条 P2（财联社快讯时间串改用北京时间格式化；补“不可见行排在前面”的历史主场景用例）与 3 条建议级（12 行路径、挂日期的两行各自单独、同花顺注释标签），另把告警里的抓取时间也改成北京时间，并把上一轮“只差一个时点”的两条存活变异钉死。要求实现工交一份“改坏哪处、哪条用例变红”的清单。再 FAIL 则再次停下并报给用户。

实现（实现工第 5 轮）：财联社快讯时间串改为 `datetime.fromtimestamp(int(ctime), tz=BEIJING)`；`snapshot_notice` 的抓取时间改为 `datetime.now(BEIJING)`；其余为补测试（新测试 156 条）。主会话核验：回归 `615 passed, 2 skipped`；在仓库外副本对第 3 轮存活的每一类变异做了 14 个语法有效的变异，全部有用例变红，恢复后全绿。

### 第 4 轮（用户特批，2026-12-09 12:42–13:07）**PASS**

- 报告 `docs/reviews/UPSTREAM-1208-002-20261209-r4-independent-review.md`，解析器 `PASS`、退出码 0，无 P0–P2，5 条建议级。返回后守卫：HEAD `70bffa9`、暂存区、`git status` 与复审前一致，范围指纹 `13fb615b…` 未变，`protected` 一致。
- 复审员自跑门禁 `156 passed`；四种进程时区下各跑一遍并逐条用例检查时区泄漏，均无；两份新测试反序、各自单跑结果一致；重构的 33 个既有文件里只有那条与本卡无关的既有失败。变异 114 条全部语法有效，109 条变红、5 条存活（其中 2 条等价，3 条是下文建议级第四条）；第 3 轮列出的非等价存活变异全部被抓住。用独立核对程序验证 44 个标签与提示场景，全部一致。当天分析 20 个输出与改动前逐字节比较，三表只多一行 `published` 注释。
- 5 条建议级的处置（均未改码，因为改动会使复审结论作废）：
  1. 财联社 `ctime` 是占位值（`"0"`、`"1"`、`-1` 这类字符串）时会显示成 1970 年并被保留，而整数 `0`、`"abc"` 等被丢弃。只在接口返回占位时间戳时触发，财联社端点目前返回 404。留待修财联社端点时一并用财报路径的同一个下限处理。
  2. 内层 `except (ValueError, OSError)` 接不住 `OverflowError`，一条越界 `ctime` 会让整批财联社快讯被丢。都是不可能出现的数值，接受，同上留待后续。
  3. `test_snapshot_notice_fetch_time_is_beijing` 少了一行 `skipif(not hasattr(time, "tzset"))`，在没有 `time.tzset` 的平台（Windows）上会在夹具里报错。已记入 `TEST-HYGIENE-003`。
  4. `test_astock_statements_empty_items_early_return_locked` 只断言子串，去掉早退后仍然通过。早退是既有行为、与时点无关，下游两种输出都按无数据识别。已记入 `TEST-HYGIENE-003`。
  5. 两处相邻重复的注释行（`cn_akshare_provider.py` 约 898 行、`cn_astock_provider.py` 约 668 行），以及测试文件里一个没有用例的“二-E”小节标题。纯外观，留待下次改到这两个文件时顺手清理。
- 提交以本档案所在提交为准；未 push（下一次 push 需用户授权）。
