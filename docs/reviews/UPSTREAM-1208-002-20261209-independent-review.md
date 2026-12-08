FAIL

## 门禁

HEAD `7b91e82`，暂存区为空。复审的 7 个文件自 00:10:49 起内容未变，`scripts/subagent_guard.py scope` 指纹为 `DIGEST 1eac7b3623548aa3b9f4976f11e72f381a6f7a881bf6005691c6800a64369547`（00:28 复算一致）。

- `scripts/isolated_pytest.sh tests/test_upstream1208_002_point_in_time.py tests/test_upstream1208_002_providers.py -q --tb=short -p no:cacheprovider`：退出码 0，末行 `98 passed in 1.80s`。
- 16 个文件的定向回归（派发里的原命令）：退出码 0，末行 `557 passed, 2 skipped in 29.71s`。
- `git diff --check`：退出码 0，无输出。
- 改动前基线（仓库外副本换成 HEAD 版 provider 与工具层，跑 14 个既有文件）：退出码 1，末行 `2 failed, 457 passed, 2 skipped in 29.61s`。2 条失败是副本没带 `docs/` 导致的（找不到 `docs/task_runs/TA-TUSHARE-2000-001A-R1-RERUN-20260816-202227/tushare_permission_matrix.json`）；457+2=459，与主会话记录的基线一致。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:930（另见同文件 1038 行；/Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:673、700、748）— 新浪路径在公告日与入库时间整体缺失或全部认不出时，各期按法定截止日放行，但溯源注释仍写 `point_in_time=published`，也没有同花顺路径那样的表前提示。卡片验收要求“公告日缺失时保守不可见或显式告警”，这条路径两者都不满足；证据：探针用逾期披露公司（2025 年报实际 2026-07-05 公布）在分析日 2026-05-15 调用。astock 各期不带 `publish_date`/`update_time` 时，`get_income_statement` 输出 `<!-- source=sina_finance as_of=2026-05-15 point_in_time=published -->` 且首行是 20251231；同一数据带真实日期时该期不可见。akshare 宽表去掉「公告日期」「更新日期」两列后同样输出 20251231 行并标 published。现有用例把这个标签钉死：/Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:388-397 与 197-206；建议：两个日期整体不可用时把注释改为 `point_in_time=statutory_deadline`，并加与同花顺相同的表前提示。同时给 `_financial_report_sina`（akshare 963-964 行）的同花顺提示补利润表、现金流量表路径的断言：删掉这两行后 98 条仍全绿（变异 M54a）；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_point_in_time.py:201（守卫在 /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/point_in_time.py:152-154）— “批量入库只认 2020-03-13”这条防未来函数的守卫没有用例锁定；证据：在仓库外副本把 152 行改成 `batch = (`（任意日期被三期以上共用都算批量），两份新测试仍 98 passed。用该变异体跑参考实现 `test_late_filer_catching_up_three_periods_at_once_is_not_a_batch` 的场景（三期同在 2024-09-20 22:10 入库、公告日被改写到 2025 年）：2024-06-15 就能看到 20240331 与 20231231，2024-09-01 能看到 20240630；当前代码要到 2024-09-21 才可见。卡片点名“批量入库日”是易改错处，参考实现有对应用例；建议：补“非 2020-03-13 的同一入库时间被三期共用不算批量”的用例，可一并补同花顺截止日边界（`<` 改 `<=` 未被抓住，变异 M70）与 `& report.notna()`（报告期认不出但入库时间有效，变异 M08）；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/point_in_time.py:77 — 空白 `curr_date` 被当成今天，“必填”可被空串绕过；证据：`get_balance_sheet.invoke({"ticker":"600519.SH","curr_date":""})` 通过校验并以 `curr_date=''` 路由，返回全部报告期。与主源一致，且图里的 ToolNode 未接线，所以只作建议；参考实现 v0.5.21 对空串直接要求重传；建议：工具层对空白日期报错；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/point_in_time.py:38 — `today_iso()` 用本机时区，不是北京时间；证据：`TZ=UTC` 与 `TZ=America/New_York` 下，北京 2026-12-09 00:27 时 `today_iso()='2026-12-08'`，而仓库已有的 `cn_today_str()='2026-12-09'`。此时 `is_historical('2026-12-08')` 为 False，北京口径的“昨天”在这一窗口没有快照告警；建议：改用 `cn_today_str()`；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:963 — 同花顺提示只说了“逾期披露可能提前可见”，没说提前披露的 最新一期在法定截止日前看不到；证据：分析日 2026-03-01、年报 2026-02-10 已披露，输出不含 2025-12-31 期。当天分析在一至四月、五至八月、九至十月都会少这一期；建议：提示补上另一半；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/graph/data_collector.py:1229 — 新的“分析日之前没有已公布的报告期”说明被 `_infer_source_status` 判成 HAS_DATA；证据：探针对两种说明都输出 `infer_source_status: HAS_DATA`。该函数对 astock 原有的 “No … data found” 也是同样结果，属既有弱点，且文件不在本卡允许范围；建议：另立任务；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/y_finance.py:366 — 默认财报链是 cn_tushare、cn_akshare、cn_baostock、yfinance，再追加 alpha_vantage、cn_astock。yfinance 与 alpha_vantage 的三表函数收了 `curr_date` 不用也不告警，排在 cn_astock 之前；Tushare 与 akshare 同时失败时，历史分析会拿到未截断的三表，到不了已修好的 astock。范围外；证据：`default_config.py:39` 与 `registry.py` 的链顺序，`y_finance.py:369` 标注 “not used for yfinance”；建议：另立任务；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:886 — 新浪行过滤后未按报告期重排，利润表取前 12 行、资产负债表取前 6 行都依赖接口“最新在前”；参考实现与同花顺路径都排序。akshare 1.18.30 源码保持接口顺序，离线无法验证接口顺序；建议：过滤后按报告期降序；unconfirmed
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:667 — 4 处标注只写了 `# [UPSTREAM-1208-002]`，缺卡片要求的 `point_in_time_honesty` 后缀（astock 667、694、721 行，akshare 1063 行）；证据：grep 计数 astock 15 处里 12 处带后缀；建议：补齐；verified

## 变异验红

全部在仓库外副本做，每条改完跑两份新测试再从仓库复原；共 58 条有效变异，52 条变红。

- 还原关键守卫，全部变红：
  - 去掉 `original_lost` 分支（M01）
  - 公告日 `<` 改 `<=`（M02）
  - 截止日 `<` 改 `<=`（M12）
  - 批量判定永不成立、阈值改 2 或改 1、批量日错一天（M03、M04、M59、M60）
  - 去掉时间戳下限（M05）
  - 去掉入库时间放行（M06）
  - 去掉“公告日不晚于报告期”规则（M07）
  - 去掉新闻日期过滤、同日也被丢（M35、M36、M68）
  - 去掉告警：fundamentals、内部交易、告警挪到末尾（M18、M28、M29、M33、M34、M53、M67）
  - 去掉两处 `encoding="utf-8"`（M38、M39）
- provider 接线，全部变红：akshare 三表不过滤（M21、M22）、astock 三表不过滤（M37、M52）、不降级到同花顺（M27）、说明文案被改（M26、M32、M55）。
- 内部键与辅助列泄漏，全部变红（M23、M31）；日期列不上报（M30）。
- 工具层改回可选（M40）、同花顺不过滤或不排序（M24、M25）、注释不写中文日历校验（M20）等，全部变红。
- 存活的 7 条：
  - M58（批量不限日期）与 M54a（利润表、现金流量表路径的同花顺提示）：实质缺口，见上面两条阻断级发现。
  - M70、M08：边界未被锁定，已并入第二条发现的建议。
  - M13（本机时区不换算北京）：在北京时区机器上等价，杀不掉。
  - M15、M19：等价变异。

## 三个视角核查记录

- **实现者视角**
  - 7 个路径与卡片允许范围一致，没有越界；Tushare 文件与既有测试零改动。
  - 把参考实现的 36 组公告日向量（逾期披露、入库时间前一天晚上、两个日期被改写、2020-03-13 批量入库、公告日等于报告期、截止日当天）代入 `statement_available`，可见性与参考实现逐条一致。
  - `statement_available` 的公式与参考实现逐项相同，差别只在两个 provider 的接入方式。
- **用户操作视角**
  - 当天分析与不传日期：HEAD 版与新版本对同一批夹具逐字比较，除新增的溯源注释（同花顺路径另加一行提示）外完全一致。
  - 回看历史日期：2026-10-30 看不到三季报，10-31 起可见；公告日当天没有入库时间则当天不可见。
  - 降级链：Tushare 无数据时停在 akshare 的说明，不再往下试；akshare 不可用时到 astock；非法日期以 `RuntimeError` 结束，与主源行为一致。新文案都不含失败特征串。
  - `get_fundamentals` 全部数据源失败仍抛 `NotImplementedError`。
  - 仓库内调用方（data_collector 921-924 行、fundamentals_analyst 49-52 行、health_check、financial_fact_bundle 286 行）都按关键字传日期；工具 schema 的 `required` 为 `['ticker', 'curr_date']`。
  - 36 种帧形态乘 9 种日期乘 3 张表的矩阵：没有 `_NoPublishedAsOf` 外泄，没有内部键或辅助列入表，没有崩潰。
- **风控与数据真实性视角**
  - `_statement_payload_status` 把两种说明判为 NORMAL_NO_DATA，带数据的表可正常解析。
  - `_is_failure_result` 对所有新文案为 False。
  - 历史日期的 `get_fundamentals` 首行是告警，公司画像解析结果与当天一致。
  - 占位时间戳、越界时间戳、全 NaT、空帧、布尔值、数字型字符串都归为未知。
  - 在 UTC 与纽约时区下，akshare 的本机 ISO 时间换算北京时间正确。

## 未覆盖

- 没有联网：新浪、同花顺、东财的真实字段形态与接口顺序没有自己验证，依据是 akshare 1.18.30 源码、参考仓库的夹具和主会话的探查记录。
- 没有执行 `trading_graph.py` 里写 `eval_results/` 的两个方法，两处 UTF-8 只由静态用例和变异证明。
- 没跑全量 `tests/`；只 grep 确认门禁外的测试没有不带 `curr_date` 调用三个工具。
- LLM 绑定只看了 pydantic schema，没有用真实模型。
- 范围外的既有缺口没有评估：不接收 `curr_date` 的实时接口（公告、研报、评级、资金流等）在历史分析里仍是无标注的当前快照。

离开时工作树与进入时一致：7 个文件哈希、`git status --short`、HEAD、暂存区均未变；临时目录已删除；生产库修改时间仍是 12-08 20:05 与 20:49，早于本次复审。