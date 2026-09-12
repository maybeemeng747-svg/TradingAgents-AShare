# SCORE-004 运行档案 — 八类硬性否决统一门禁（unified_veto_gate）

- **任务卡**：docs/TASKS.md `### SCORE-004: 八类硬性否决统一门禁（P0）`
- **开始时间**：2026-09-13 02:57（本地，`/tasks run` 领取；旧档案
  `docs/task_runs/SCORE-004-20260728-190004` 为 OpenCode Invalid API Key
  中断的空运行，未产生实现）
- **基线 HEAD**：`7b61e97`（用户提交的任务池更新）
- **单执行器**：本工作区无并发自动化（见 2026-09-12 报告，重复 Cron 不在
  本作用域）；用户预检提醒（DB 2 条 @test.com 测试记录、scheduler 运行中）
  与本任务无交互——本任务纯离线，不读写数据库、不调用 LLM。

## 任务卡要点

- 汇总研究证据、TradeFlow 时机、账户适配和既有强动作门禁为单一
  `vetoes` 裁决层；评分再高不得绕过。
- 复用既有 `source_coverage/evidence_coverage`、Buy/Risk Level、
  C-001/C-002、强动作 sanitizer，不平行重写；只收紧不放宽 70%/85%。
- 输出稳定契约 `veto_code/severity/evidence_refs/blocked_actions/reason`，
  保留全部命中项；优先级固定：核心假设证伪 > 持仓重大风险 > 权限/账户 >
  证据 > 时机。
- 验收：八类逐项 fixture、多否决并发、字段未知、旧报告、重复执行、
  对抗（四卡 100 分不可绕过）、无持仓不得输出 REDUCE/EXIT（映射 WAIT）。

## 交付物

- 新增 `tradingagents/agents/utils/unified_veto_gate.py`：
  `evaluate_unified_vetoes(evidence/account/market_event/thesis/position/
  requested_actions/buy_level_inputs/risk_level_inputs)`。
  - 八类否决码：CORE_THESIS_FALSIFIED / POSITION_MAJOR_RISK /
    ACCOUNT_BUY_FORBIDDEN / POSITION_OVER_CONCENTRATION /
    CASH_INSUFFICIENT / EVIDENCE_COVERAGE_LOW /
    LEVEL4_EVIDENCE_INSUFFICIENT / RUMOR_WEAK_SOURCE_ONLY。
  - 复用：证据覆盖与冲突集调 `get_strong_action_gate`（70% 与既有冲突
    开关原样）；Level 4 仅在请求 BUY_LEVEL_4/RISK_LEVEL_4 时调
    `calculate_buy_level`/`calculate_risk_level`（85%/85% + 既有全部
    条件原样，未持仓封顶 Level 2 的 F-001-R1 规则不被误判为否决）。
  - 缺数据不得猜：覆盖缺失按未知处理 → 证据否决（reason 注明"缺失"），
    不编造数值；非数值同未知。
  - 固定优先级排序与 priority_bucket（core_thesis/position_risk/
    account/evidence/timing）；vetoes 保留全部命中项。
  - 持仓动作语义：has_position=False 时 REDUCE/EXIT 映射 WAIT 并从
    allowed 排除（C-001 一致）；未知持仓不猜测映射。
- 新增 `tests/test_score004_unified_veto_gate.py`：**26 项**。
  - 八类逐项（含 Level 4 命中/不命中/未请求不误报三态）
  - 多否决并发全保留、固定优先级四组断言
  - 字段未知（缺失/非数值）、旧报告输入（仅覆盖度无新键）不崩溃不编造
  - 重复执行幂等（deepcopy 对比相等）
  - 对抗：四卡满分（证据不足/不可买/核心证伪）逐一仍被拦
  - 无持仓 REDUCE/EXIT→WAIT 映射并从 allowed 排除；已持仓保留；未知不映射

## 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score004_unified_veto_gate.py -q` | 26 passed | 0 |
| `pytest tests/test_market_facts_contract.py tests/test_score004_unified_veto_gate.py tests/test_c001_position_validation_gate.py tests/test_decision_semantics.py -q` | 176 passed | 0 |

## 设计边界说明

- 本任务交付**权威裁决层本体**（纯函数、可独立测试）；生产调用点接线由
  SCORE-005 消费（其任务卡明确以"否决结果"为七阶段映射输入），
  避免在四卡汇聚点尚不存在时猜测接线位置。
- `vetoes` 输出不含 decision/execution_action 字段（动作语义仅在
  action_semantics 子结构，供上游映射），与 ADR-007 分层所有权一致。

## Review

由用户独立审核（用户 2026-09-12 已声明统一审核模式）。

## 修复轮 1（第一轮独立 review：3×P1 + 1×P2 + 用户复现 2 条动作旁路，2026-09-13）

针对 `codex review --commit c555056` 与用户复现，六项修复：

1. **[P1] CORE_THESIS_FALSIFIED 不再阻断 REDUCE/EXIT**：阻断集改为
   ENTER/TRIAL/CONFIRM/ATTACK/ADD_RISK——证伪只禁新增风险，已持仓的
   风险退出必须始终可用；无持仓时退出语义仍映射 WAIT（C-001）。
2. **[P1] Level 4 缺输入 fail-closed**：请求 BUY_LEVEL_4/RISK_LEVEL_4
   而对应输入缺失时产生否决（"缺数据不得视为满足"），不再跳过校验。
3. **[P1] 同码否决合并**：dedup 改为按码合并——blocked_actions 与
   evidence_refs 取并集（Buy/Risk 双侧同时失败时单条 veto 双侧俱全），
   其余字段取首个非空值。
4. **[P1] POSITION_OVER_CONCENTRATION 补齐 CONFIRM/ATTACK**：超配禁止
   一切增加风险暴露的动作。
5. **[P1] EVIDENCE_COVERAGE_LOW 补齐 BUY_LEVEL_4/RISK_LEVEL_4**：
   <70% 时 85% 门槛必然不满足。
6. **[P2] 持仓字段统一**：公开契约 position.has_position 派生三态
   （True→has_position/False→no_position/其他→unknown）传给
   get_strong_action_gate，不再读取 position.status。

新增 9 项失败路径回归（证伪保退出/平仓映射、Level4 双侧缺输入
fail-closed、双侧失败合并单条且 refs 不重不丢、超配拦 CONFIRM/ATTACK、
低覆盖拦 Level4 动作、has_position 不再误判未知 + 真未知对照）。

**测试**：veto 套件 **35 passed**（26 存量 + 9 新增）；复用模块自身
回归 readiness_score + trade_setup **951 passed**；链路相关 4 文件
**185 passed**。修复轮期间一次缩进错位（IndentationError）由测试
收集阶段即时暴露并修正。

## 修复轮 2（第二轮 review：2×P2，2026-09-13）

1. **[P2] `level4_side` 污染稳定契约**：删除修复轮 1 引入的两处内部
   字段（合并后错误保留 "buy"，与同时阻断 Buy/Risk 不符）。新增
   `TestStableVetoContract`：单否决/双侧合并/八类逐一触发的 veto 字段
   集合**严格等于** `{veto_code, severity, priority, evidence_refs,
   blocked_actions, reason}`，双侧合并断言 `level4_side` 不存在且两侧
   阻断动作俱全。
2. **[P2] 模块示例 KeyError**：docstring 示例曾读取不存在的顶层
   `result["blocked_actions"]`。改为 `result["blocked"]` +
   `result["vetoes"][0]["blocked_actions"]`，并把示例转成可执行
   doctest（`>>>` 形式）——新增 doctest 回归使其成为被真实执行的
   契约示例，不再空转。

**测试**：veto 套件 35 → **39 passed**（新增 4 项：exact-key 单否决/
双侧合并/八类全集/示例 doctest）。

## Review 状态

- 第一轮 review：3×P1 + 1×P2 + 2 复现 → 修复轮 1（6c11975）
- 第二轮 review：2×P2（本轮，全部修复）→ 待第三轮快速复审
- 复核外部确认：986 passed（用户独立全量）、五组动作探针正确、
  SCORE-005 未释放、工作区干净
