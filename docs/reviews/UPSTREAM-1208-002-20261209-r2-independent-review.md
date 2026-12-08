FAIL

## 门禁与命令

HEAD `7b91e82`，暂存区为空。7 个复审文件自 00:45:26 起内容未变，`scripts/subagent_guard.py scope` 指纹为 `DIGEST 5852bb62287562c88547df45cd6908307de265da7f482f539ee7fb9563caf495`。

- 两份新测试（派发里的原命令）：退出码 0，末行 `121 passed in 1.78s`。
- 16 个文件定向回归（派发里的原命令）：退出码 0，末行 `580 passed, 2 skipped in 29.91s`。
- `git diff --check`：退出码 0，无输出。
- 仓库外副本跑 19 个文件（16 个门禁文件加 `test_cn_eastmoney_financial_provider.py`、`test_financial_fact_bundle.py`、`test_cn_cninfo_identity_provider.py`）：退出码 1，末行 `2 failed, 677 passed, 2 skipped`。那 2 条是副本没带 `docs/` 的既有噪音，门禁 16 个文件对应的部分全绿。
- 上一轮 7 条存活变异的现状：
  - 已被抓住的 4 条：批量不限日期、利润表与现金流量表路径的同花顺提示、同花顺截止日 `<` 改 `<=`、去掉 `& report.notna()`。
  - 仍存活的 3 条：本机时区不换算北京（在北京时区机器上是等价变异），另两条是等价变异。

## 发现

代码行为本身这一轮没有查出错误，两条阻断级发现都是测试缺口：把守卫改坏后，两份新测试 121 条和扩大的 681 条都还是绿的。

- [P2] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_astock_provider.py:614 — astock 把新浪的 `publish_date`、`update_time` 挂到行上的这两行，没有任何用例经过真实的 `_sina_financial_report`；证据：在仓库外副本删掉 614–615 行后，两份新测试 121 passed，19 个文件 677 passed（只有那 2 条副本噪音），没有一条变红。用这个变异体走真实的 `_sina_financial_report`（只替换 `requests.get`）：逾期公司 2025 年报实际 2026-07-05 公布，分析日 2026-05-15 就能看到；当前代码看不到。`tests/` 下对 `_sina_financial_report` 的引用全是把它整个替换掉（/Users/maybee/TradingAgents-AShare/tests/test_fund002_financial_periods.py:269 和 /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py 各处），除两份新测试外没有测试提到 `publish_date` 或 `update_time`。更正上一轮记录：同类变异当时记成“变红”，实际是变异体语法错误导致的收集失败，不算被抓住；建议：补一条不打桩 `_sina_financial_report`、只替换 `requests.get` 的用例，载荷带两个日期，断言逾期公司的期在公布前不可见、公布后可见；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:960 — 新浪路径“按截止日推定”的标签与提示行，只在 akshare 资产负债表一条路径上、且只在行序已降序的帧上被断言；证据一：把 /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:949 改成 `sina_provenance_header(as_of, [])`，利润表与现金流量表路径就永远写 published、不出提示，121 条仍全绿。证据二：把同文件 899 行的 `visibility.loc[out.index, "basis"]` 改成按位置取，astock 666 行对报告期同样处理，共 4 条变异全绿。按位置取的变异体在乱序混合帧上把 20260930 列为推定期，正确答案是 20260331。当前代码在三个 getter 上都正确（探针输出标签 statutory_deadline、提示列 20260331）；建议：把 430–441 行、960–974 行两条用例参数化到三个 getter，再补一条“接口乱序加混合有日期与无日期行”的用例，断言提示里的报告期；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:903 — 排序辅助列 `_pit_report_rank` 如果不丢弃，没有用例抓住；证据：删掉该行后 121 条全绿。astock 的同类变异被 `test_astock_sina_today_newest_first_output_identical_to_unsorted` 抓住；建议：akshare 也补一条与不排序输出逐字比较的用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/point_in_time.py:260 — “本机时区壁钟换算北京”这一步在 +08:00 机器上杀不掉（改成不换算后 121 条全绿）。`test_local_iso_to_beijing_local_tz_none_uses_machine_timezone` 在其它时区只断言能解析；建议：用例里设 `TZ` 并调用 `time.tzset()`，再断言换算结果；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/dataflows/providers/cn_akshare_provider.py:896 — `assumed_periods` 按截断前的全部可见行计算，不在表里的期也会被列进提示，并决定整张表的标签；证据：104 行的帧（含一条上市前公告日等于报告期的行）在分析日 2020-03-13 时提示列 5 期，表里只有其中 4 期。不构成误导，只是噪音；建议：只列渲染出来的行，或对未展示的期只给计数；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/agents/utils/fundamental_data_tools.py:12 — `get_fundamentals` 工具没有加同样的空白校验；证据：`invoke({"ticker": "600519.SH", "curr_date": "   "})` 以 `"   "` 路由，provider 当成今天，不出快照告警；建议：与三个财报工具用同一个约束；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream1208_002_providers.py:601 — `_THS_HEAD_SUFFIX` 是旧文案的常量，已经没有引用；证据：grep 只出现在定义处；建议：删除；verified

## 变异验红

全部在仓库外副本做，每条改完跑两份新测试再从仓库复原；共 73 条有效变异，62 条变红。

- 共享模块新代码：
  - `basis` 三类改错（按日期可见的行标成截止日、截止日行标成 published、截止日行给空依据）：全部变红。
  - 标签恒为 published、提示行不输出：全部变红。
  - `today_iso` 改回本机时区：变红。
  - 截止日、批量、公告日不晚于报告期等既有守卫（上一轮已验）：本轮重跑仍全部变红。
- provider 接线：
  - 六条财报路径不过滤：全部变红。
  - 内部键与辅助列泄漏：astock 变红；akshare 存活，见建议级。
  - 两条新浪路径不排序或升序：全部变红。
  - 提示里的报告期取自行类型反了的行：全部变红。
  - 同花顺提示、同花顺截止日过滤与边界：全部变红。
  - 说明文案、告警、新闻过滤、`encoding`：全部变红。
- 工具层：去掉约束、`min_length` 改 0，按工具逐个或一起改，全部变红。
- 存活 11 条：
  - 等价变异 3 条：布尔当时间戳、NaN 日期、`statement_available` 改经由依据列计算。
  - 时区 1 条：见建议级。
  - 辅助列泄漏 1 条：见建议级。
  - 其余 6 条对应上面两条阻断级发现：astock 不挂日期，akshare 利润表与现金流量表路径不写标签与提示，两条新浪路径里报告期或依据按位置取各 2 条。

## 三个视角核查记录

- **实现者视角**
  - 范围内 7 个路径没有越界；Tushare 文件与既有测试零改动；标注后缀已补齐。
  - 36 组参考向量代入 `statement_visibility`：可见性与参考实现逐条一致，依据列符合“按日期放行为 published，只能按截止日放行为 statutory_deadline”。
  - `basis` 的优先顺序正确：一行同时满足两种放行时记 published。
- **用户操作视角**
  - 当天分析与不传日期：HEAD 版与新版本对同一批带真实日期的夹具逐字比较（akshare 6 条、astock 6 条、同花顺 3 条，另有画像、内部交易、新闻）。去掉溯源注释和同花顺提示行后完全一致；新浪路径注释是 published，没有提示行。
  - 104 行的真实形态帧（旧期日期被改写、2020-03-13 批量入库、一条上市前行）：今天与 2026-10-01 是 published 无提示；2020-03-14 起也是 published；更早的日期是 statutory_deadline 加提示。
  - 上一轮的逾期公司例子（日期整体缺失）：两个 provider 现在都标 statutory_deadline 并列出被推定的期。
  - 工具层：三个财报工具的 schema 里 `curr_date` 必填、带 `minLength: 1`、描述保留；`convert_to_openai_tool` 输出同样带 `minLength`。空串与纯空白报校验错，带首尾空格的合法日期被去空格后路由。
  - 索引：整数乱序索引、字符串索引、重复索引下，行序正确，提示的期正确。重复索引下提示会把同一期重复列出，只是噪音。
  - 30 种帧形态乘 11 种日期乘三张表：除非法日期的 `ValueError` 外无异常，无列泄漏，标签与提示始终同进同退。
- **风控与数据真实性视角**
  - 新提示行不含失败特征串；`_statement_payload_status` 判为可解析，`_is_failure_result` 为 False。
  - `today_iso` 改为北京时间后，在 UTC、纽约、基里巴斯时区下“今天”都等于北京日期，北京口径的昨天会被判为历史日期并出告警，今天不出告警。
  - `_pit_report_rank`、内部键、「公告日期」「更新日期」都没有漏进表。

## 未覆盖与残余风险

- **违规说明**：本轮有一条探针脚本漏了把 `_ak` 换成假数据源，意外对新浪财报公开接口发了 3 次只读请求（sh600519 利润表）。不是 LLM，不是付费接口，没带凭据，没写任何文件。这违反了“不联网”的约束，如实报告；那批返回的数据我没有用作任何结论的证据。发现后已改正脚本重跑，并逐个核对了本轮其余探针，都有替换。
- 没有执行 `trading_graph.py` 里写 `eval_results/` 的两个方法，两处 UTF-8 只由静态用例和变异证明。
- 没跑全量 `tests/`。
- 真实接口的字段形态与顺序没有离线验证，依据仍是 akshare 源码、参考仓库夹具和主会话的探查记录。
- astock 快讯的入库日按本机时区换算（既有代码）；在非北京时区机器上，北京零点到八点的快讯会算到前一天。
- 上一轮已报、本轮说明不修的两项不再计入：`_infer_source_status` 把无数据说明判成 HAS_DATA；yfinance 与 alpha_vantage 的三表不读分析日且排在 cn_astock 之前。新提示行同样被 `_infer_source_status` 判成 HAS_DATA。

离开时工作树与进入时一致：7 个文件哈希、`git status`、HEAD、暂存区、stash 数量均未变；临时目录已删除；生产库修改时间仍是 12-08 20:05 与 20:49。