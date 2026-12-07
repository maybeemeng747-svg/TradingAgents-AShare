# SCORE-001-R2 快照测试日历腐坏补修

- 2026-12-07 20:12（Asia/Shanghai）立项并领取，状态 `in_progress`。用户 2026-12-07 授权：单独小任务卡、只改测试、排在 SCORE-006 独立复审之前。
- 基线 HEAD `c5b1ce5`。工作树含已知来源的未提交改动（SCORE-006 候选、同日规则文档改动），用户已授权在该工作树上续做。
- 模型分工：实现 `flash-worker`（GLM-5.3-Flash），独立复审 `independent-reviewer`（GLM-5.4，只读），主会话（GLM-5.4）核验与结论。

## 根因

- 夹具 `qualified` 的 as_of 固定为 2026-07-13；loader 过期安全网 `DEFAULT_STALE_AFTER_DAYS = 120`，分析时间距 as_of 超过 120 天即降级 `STALE`。
- 3 条用例都让生产代码取真实“现在”作分析时间：loader 用例不传 `analysis_time`（`research_score_snapshot.datetime.now`）；报告附件用例不传 `trade_date`（`_resolve_report_analysis_time` 回退到当前 UTC）；候选富化用例的 item 不带日期字段（`_resolve_candidate_analysis_time` 回退到当前 UTC）。
- 主会话复现：同一份夹具，分析时间 2026-11-10 → `HAS_DATA`，2026-11-11 → `STALE`，今天 → `STALE`（147 天）。
- 两条服务层回退路径取“现在”的方式不同：报告路径 `_resolve_report_analysis_time` 用函数内局部导入的 `datetime`，测试无法通过替换模块属性冻结；候选路径 `_resolve_candidate_analysis_time` 用 `tradeflow_service` 模块级的 `datetime`，可以冻结。两者本就有确定性入口（报告的 `trade_date`、候选的日期字段），是生产回放历史数据时的设计路径，本任务按任务卡走这条路。（主会话最初把两条都判断成“无法冻结”，经独立复审 P3-1 纠正。）

## 范围

- 允许：`tests/test_score001_research_score_snapshot.py`、`tests/test_score001b_snapshot_api_adapter.py`；确有需要时 `tests/research_score_snapshot_fixtures.py`。
- 禁止：`tradingagents/`、`api/` 生产代码；`DEFAULT_STALE_AFTER_DAYS`；删用例或放宽断言。

## 证据

### 实现（flash-worker，GLM-5.3-Flash）

- `tests/test_score001_research_score_snapshot.py`：新增文件本地 `_FrozenSnapshotDatetime` 与函数级 fixture `_frozen_snapshot_clock`（只替换 `research_score_snapshot.datetime`）；`test_analysis_time_none_uses_now` 保持“不传 analysis_time”，断言收紧为 `HAS_DATA`，并钉住 `result.analysis_time == "2026-07-20T12:00:00+00:00"`。
- `tests/test_score001b_snapshot_api_adapter.py`：`test_enrichment_with_snapshot` 的 item 带 `trade_date: "2026-07-20"`；`test_attach_with_snapshot` 显式传 `trade_date="2026-07-20"`；两者各补一条回退路径断言（不带日期时状态只能是 `HAS_DATA` 或 `STALE`）。
- 生产代码、`DEFAULT_STALE_AFTER_DAYS`、`TestLoaderStaleness` 均未改；用例无增删。

### 主会话核验（2026-12-07 20:38）

- 返回后守卫：`git rev-parse --short HEAD` = `c5b1ce5`，`git diff --cached --name-only` 为空，`tests/` 下新增改动只在两个允许文件。
- 门禁 11 文件（SCORE 门禁十文件加 `tests/test_deepseek_v41_upgrade.py`），隔离环境（临时库、`TMPDIR`、`--basetemp`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、占位密钥、`KNOWLEDGE_ROOT` 指向空目录）：`555 passed in 3.00s`，退出码 0。
- 原先失败的 3 条与 `TestLoaderStaleness` 单跑：`6 passed`，退出码 0。
- `git diff --check`：退出码 0。

### 独立复审（independent-reviewer，GLM-5.4，只读，全新上下文）

- 结论：**PASS**，无已确认的 P0/P1/P2。
- 复审员自跑门禁：`555 passed in 3.43s`，退出码 0；`git diff --check -- tests/` 退出码 0。
- 根因复现：`git archive HEAD` 导出到临时目录跑原版两个测试文件，`3 failed, 126 passed`，3 条都是 `STALE`。
- 突变测试：把冻结 `now()` 改回真实时钟、或把 loader 时钟改成 `time.time()` 来源，用例均失败；确认通过来自 loader 吃到冻结值。
- 时钟伪造：把整个门禁拨到 2027-06-01、2035-01-01、2099-06-15，三次都是 `555 passed`；回退断言在 2026-07-13 至 9999-12-31 的 11 个时刻下均成立。
- 泄漏探针：fixture 只影响一个用例；替换模块级 `datetime` 对查询结果无副作用。
- P3 处置：
  1. 候选路径“无法冻结”的注释不准确，已改准。
  2. 已加 `analysis_time` 断言（P3-2）。
  3. 本节即 P3-3 所指的证据补全。
  4. 范围外：`tests/test_score001b_r1_snapshot_fixes.py` 与 `tests/test_score001b_snapshot_api_adapter.py` 另有 6 处同类日历依赖，断言不看状态所以不会失败，未立项。
- 主会话逐条复核：4 条 P3 均与代码事实一致；其中 1、2 两条的修复已由主会话重读 diff 并重跑门禁（`555 passed in 3.00s`）确认。

### 状态迁移

- `docs/TASKS.md`：`SCORE-001-R2` 由 in_progress 改为 done；无下游依赖。
- 是否 push：本任务提交后随同日规则文档提交一并推送（用户 2026-12-07 授权）。
