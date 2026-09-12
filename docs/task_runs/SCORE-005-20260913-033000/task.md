# SCORE-005 运行档案 — 四卡结果到七阶段与动作语义的确定性映射

- **任务卡**：docs/TASKS.md `### SCORE-005: 四卡结果到七阶段与动作语义的确定性映射（P1）`
- **开始时间**：2026-09-13 03:30（本地，`/tasks run` 领取；SCORE-004 三轮
  复审 PASS 后自动释放）
- **基线 HEAD**：`7afd776`（用户提交的任务池扩充）
- **执行器**：本工作区单执行器（无自动化 cron，用户手动触发）

## 任务卡要点

- 研究分、入场时机、组合适配、分数变化和否决结果 → PLAYBOOK-001 七阶段；
  保留 WAIT/ENTER/HOLD/REDUCE/EXIT 底层兼容动作。
- 只做阶段与动作语义，不实现计划仓位百分比或三笔法数量。
- 未知阶段不得回退为 hold；缺持仓不得生成持仓动作；知识分不能单独触发
  trial/confirm/attack；价格上涨不能单独触发确认。
- 输出 `playbook_stage/playbook_action_label/execution_action/
  stage_reason_codes/upgrade_conditions/downgrade_conditions/
  invalidation_conditions`。

## 交付物

- 新增 `tradingagents/tradeflow/playbook_stage_mapper.py`：
  `map_playbook_stage(research_score/entry_timing_ok/portfolio_allowed/
  score_change/veto_result/has_position/confirm_evidence_count/
  has_confirm_status/has_retreat_condition)`。
- 复用 PLAYBOOK-001 契约（PLAYBOOK_STAGES/PLAYBOOK_STAGE_LABELS/
  FORBIDDEN_STRONG_WORDS 语义），未知/非法阶段不可能产出（_build 内断言）。
- 映射实现：
  - 否决优先：CORE_THESIS_FALSIFIED → exit（已持仓 EXIT；未持仓 WAIT +
    移出候选，不违反 C-001）；其他否决 → 已持仓 risk/未持仓 observe+WAIT
    阻断进入。
  - 研究分未知 → observe（绝不回退 hold），reason 注明 RESEARCH_SCORE_UNKNOWN。
  - 研究分下降/偏低：已持仓 risk+REDUCE；未持仓 observe+WAIT 阻断进入。
  - 研究分高：时机差 → 未持仓 observe/已持仓 hold+HOLD；组合不允许 →
    同上；全绿梯子（仅限明确未持仓，F-001-R1 同源约束）：
    confirm_evidence_count ≥2 → confirm；已确认+撤退条件 → attack；
    否则 trial（证据数未知/不足显式记 reason code）。
  - 梯子门槛：has_position 必须显式 False；已持仓 hold（不重复建仓）；
    持仓未知 observe+WAIT。
  - 分数变化 up 不是确认触发器；确认只看证据类数。
- 输出七键恒存在，label 复用契约中文标签（无强动作词）。

## 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005_playbook_stage_mapper.py -q` | 25 passed | 0 |
| `pytest tests/test_score005... tests/test_playbook001_lifecycle_contract.py tests/test_score004... -q` | 186 passed | 0 |

覆盖：四类映射规则、已持仓/未持仓/未知三态、分数 flat/up/down、
冲突否决与证伪组合、五动作回放、旧报告最小输入不崩溃、未知不回退
hold、缺持仓不生成持仓动作、知识分/价格单独不触发确认与进攻、
label 无强动作词、结果键精确相等 + 重复执行幂等。

## 设计边界

- 未知研究分映射 observe 而非 hold（任务硬约束）；已持仓 + 梯子全绿
  映射 hold + "不重复建仓"（PLAYBOOK-002/003 战略暂停，不输出加仓数量）。
- 生产接线（报告/前端字段消费）由 SCORE-005A/B/C 链后续任务承担；
  本任务只交付确定性映射器本体与契约测试。

## Review

由用户独立审核。
