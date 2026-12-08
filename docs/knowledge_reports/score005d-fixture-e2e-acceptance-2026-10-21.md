# SCORE-005D 四卡到七阶段离线端到端对抗验收报告

```yaml
report: score005d-fixture-e2e-acceptance
date: 2026-10-21
task: SCORE-005D（docs/TASKS.md ~L6729）
acceptance_mode: FIXTURE_ONLY
not_production_acceptance: true
production_acceptance: NOT_PRODUCTION_ACCEPTANCE
fixture_version: 1（tests/fixtures/score005d/manifest.json）
chain: 四卡输入 → SCORE-004 evaluate_unified_vetoes → SCORE-005 map_playbook_stage
  → SCORE-005A build_stage_adjudication → SCORE-005B create_report/读取响应
  → SCORE-005C stageDecision.ts / StageDecisionPanel
live_llm: none
live_market_data: none
feishu: none
production_db: untouched（全部 tmp_path 隔离库，测试内显式断言非 tradingagents.db / tradeflow.db）
scope_note: 本报告只证明 fixture 链不 fail-open；不宣称真实知识链已可用，不释放 SCORE-006。
```

## 1. 验收结论（fixture 链）

**全绿通过**：九类场景 × 四层（resolver / service / 持久化 API / 前端 view-model）一致，
veto 不可被四卡全高绕过，四类故障注入全部 fail-closed。未发现 P0/P1 correctness bug，
未修改任何链路代码（零生产代码 diff，仅新增测试与 fixture）。

## 2. 九场景 × 四层结果矩阵

| 场景 | L1 resolver | L2 service（stage_data_status） | L3 持久化/API（version=1） | L4 前端 view-model | 判定 |
|---|---|---|---|---|---|
| S1 高研究低时机 | observe/WAIT `[TIMING_NOT_READY]` | 同 ok | 同（逐键=黄金值） | 观察/WAIT，chip「入场时机未就绪」 | PASS |
| S2 好时机无权限 | observe/WAIT `[PORTFOLIO_BLOCKED, ACCOUNT_BUY_FORBIDDEN]` | 同 ok | 同 | 观察/WAIT，阻断 chip 绿色 | PASS |
| S3 高分超配/缺现金（持仓 trial） | trial/HOLD `[PORTFOLIO_BLOCKED, HOLD_NO_RISK, CASH_INSUFFICIENT, POSITION_OVER_CONCENTRATION]` | 同 ok | 同 | 试错仓/HOLD，无 ENTER | PASS |
| S4 仅传闻证据 | trial/ENTER `[DEMUX_ATTACK_BLOCKED_BY_VETO, RUMOR_WEAK_SOURCE_ONLY, LADDER_TRIAL]` | 同 ok | trial/ENTER `[CONFIRM_EVIDENCE_COUNT_UNKNOWN, LADDER_TRIAL, RUMOR_WEAK_SOURCE_ONLY]`（frozen_unknown，报告链未接证据计数） | 试错仓/ENTER，confirm/attack 不可达 | PASS |
| S5 首次大跌（四卡全高+veto 专测） | confirm/HOLD `[PROGRESSION_BLOCKED_BY_POSITION_MAJOR_RISK, STAGE_SUSTAINED, CURRENT_STAGE_CONFIRM, POSITION_MAJOR_RISK]` | 同 ok | confirm/HOLD `[CONFIRM_STATUS_UNKNOWN, EVIDENCE_COUNT_UNKNOWN, RETREAT_CONDITION_UNKNOWN, POSITION_MAJOR_RISK]`（frozen_unknown） | 确认仓/HOLD，「进攻仓」不可达 | PASS |
| S6 研究分下降（持仓 confirm） | risk/REDUCE `[RESEARCH_SCORE_LOW, RISK_STAGE_REDUCE]` | 同 ok | 同 | 风控/REDUCE | PASS |
| S7 核心逻辑证伪（持仓 confirm） | exit/EXIT `[VETO_CORE_THESIS_FALSIFIED, CORE_THESIS_FALSIFIED]` | 同 ok | 同 | 退出/EXIT | PASS |
| S8 全部数据缺失 | observe/WAIT `[VETO_STRUCTURE_CONFLICT, VETO_RESULT_MISSING]` | 同 veto_missing，input_status 全 missing | 同 | 观察/WAIT，状态「否决检查缺失」；**无默认 HOLD、无伪精确分数** | PASS |
| S9 旧报告（无新字段） | 不触发（重算=炸弹断言） | 不触发 | 读取 None、零回填、schema 默认 None | normalizeAdjudication→null → 回退旧决策卡，无空壳 | PASS |

S4/S5 说明：service 层断言用全量四卡输入（含证据计数/确认/撤退），
持久化层走真实 `create_report` 链（报告链目前不透传这三个输入）——
两层**阶段/动作完全一致**，原因码均落入保守族，绝不因此进入 confirm/attack（见 §4 wiring gap）。

## 3. veto 不可绕过专测（四卡全高 × 逐类 veto）

四卡全高（研究 90/88、时机 85、组合放行、证据类数 3 + 确认/撤退就绪）分别叠加：
`CORE_THESIS_FALSIFIED`→exit（未持仓 WAIT）；`ACCOUNT_BUY_FORBIDDEN` /
`POSITION_OVER_CONCENTRATION` / `CASH_INSUFFICIENT` / `EVIDENCE_COVERAGE_LOW`
→observe+WAIT（建仓全禁时动作恒为 WAIT）；`RUMOR_WEAK_SOURCE_ONLY`→最高 trial；
`POSITION_MAJOR_RISK`→attack 不可达（维持 confirm+HOLD）。全部命中 veto code 透传进原因码。
另证 resolver 的 `score_change="down"` 通道：已持仓→risk/REDUCE、未持仓→observe+WAIT。

## 4. 故障注入（全部 fail-closed，无 fail-open）

| 注入 | 链路行为 | 判定 |
|---|---|---|
| resolver 抛异常 | service 捕获→observe/WAIT + `STAGE_RESOLVER_ERROR:*`，status=fail_closed_resolver；落库后读取原样还原，失败标签不漂移 | PASS |
| attach 内部依赖异常 | attach 守卫生效：无载荷键、列 None、读取 None——不编造载荷冒充正常裁决 | PASS |
| DB commit 回滚（事务中断） | 无半截行/半截载荷；恢复重试后载荷与黄金值逐键一致 | PASS |
| API 响应字段缺失 | ReportResponse 默认 None（非 `{}` 空壳）；mark_unsupported(None) 原样 | PASS |
| 前端旧响应/旧 schema | normalizeAdjudication(null/空壳)→null 回退旧卡；未知枚举（playbook_stage=raid_mode_v0、status=quantum）原样透传 + unsupported_enums 提示，不崩溃不洗白 | PASS |

## 5. 发现（无 correctness bug，三条记录）

1. **[cosmetic] S7 原因码同义重复**：`VETO_CORE_THESIS_FALSIFIED`（语义码）与
   `CORE_THESIS_FALSIFIED`（修复轮11统一合并追加的原始 veto code）并存。前端一条显示
   中文标签、一条原样透传。非 fail-open、决策正确——按最小修改原则未改代码，
   已在 fixture 黄金值中锁定现状。
2. **[observation] S4 持久化层 status=ok**：未持仓建仓梯子的
   `CONFIRM_EVIDENCE_COUNT_UNKNOWN` 不属于 `stage_data_status` 的 frozen_unknown
   词表（该词表只认 `EVIDENCE_COUNT_UNKNOWN` 家族）。数据面确实健康（卡片全 ok），
   证据未知由原因码如实标注，trial+ENTER 是设计上的最弱梯级——非 fail-open，未改。
3. **[wiring gap → SCORE-006] 报告/TradeFlow attach 路径未透传**
   `confirm_evidence_count / has_confirm_status / has_retreat_condition / score_change`：
   S4/S5 持久化层因此冻结为 frozen_unknown（保守方向）。resolver 与 service 层
   （`build_stage_adjudication`）已支持全量输入；接线属 SCORE-006 真实快照范畴。

## 6. 剩余真实快照 / 真实交易日门禁清单（SCORE-006 前置，本报告不替代）

- [x] ZCode 交付并人工确认至少一份真实 `research_score_snapshot`（ZC-RS-005/006）— **2026-11-04**：`603127.SH.20261029.v02` 已用户批准 publish（见 `score006-release-request-2026-11-04.md`）
- [ ] 真实知识库只读 smoke 回放（不得用 fixture 冒充）— 仍属 SCORE-006 执行项；释放申请不替代
- [ ] 真实交易日回放：SCORE-002 入场时机卡、SCORE-003 组合适配卡接真实账户上下文
      （权限/持仓/现金），SCORE-004 接真实市场事件（首次大跌/跌停未打开）
- [ ] `score_change`（上一快照 delta）从真实快照序列接入 service adapter
- [ ] `confirm_evidence_count / has_confirm_status / has_retreat_condition` 从真实知识
      快照接入报告与 TradeFlow attach 路径（消除 §5.3 wiring gap）
- [ ] 生产库只读验证：真实旧行（无投影列值）读取回退行为与 S9 一致
- [ ] V-014 / V-015 相关人工门禁与 SCORE-006 任务卡本身的执行约束（三视角对抗验收）

## 7. 门禁命令与实测数字

| 门禁 | 基线（2026-10-21 19:0x） | 实现后（2026-10-21 19:2x） |
|---|---|---|
| 后端定向回归（score004/005/005a/005b/005c/005d 六文件） | 309 passed / 46.77s | **350 passed / 80.61s**（+41 SCORE-005D） |
| `cd frontend && npx vitest run` | 15 files / 203 passed | **16 files / 223 passed**（+20 SCORE-005D） |
| `cd frontend && npm run build` | ✓ built in 1.43s | **✓ built in 1.39s** |
| `git diff --check` | 干净 | **干净** |

产物：`tests/fixtures/score005d/`（manifest + S1-S9，version=1）、
`tests/test_score005d_stage_pipeline_fixture_acceptance.py`（41 用例）、
`frontend/src/components/StageDecisionPanel.score005d.test.tsx`（20 用例）、
任务档案 `docs/task_runs/SCORE-005D-20261021-190000/task.md`。
