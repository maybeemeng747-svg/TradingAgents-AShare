# SCORE-005D 任务档案：四卡到七阶段离线端到端对抗验收（fixture-only）

```yaml
task: SCORE-005D
started: 2026-10-21 19:00
branch: local/tradingagents-custom（基线 867b5f5）
status: implementation-done — 等待独立 review，不自认 PASS，不释放 SCORE-006
code_marker: "# [SCORE-005D] stage_pipeline_fixture_acceptance"
production_code_changed: false（零链路代码修改；仅新增测试/fixture/报告）
prod_db_touched: false（全部 tmp_path 隔离库 + 测试内断言）
docs/TASKS.md: 未修改（主控簿记）
```

## 1. 设计决策

1. **单一 fixture 真源，前后端同源消费**：九场景黄金值只写一份
   （`tests/fixtures/score005d/*.json`，manifest version=1）。Python 侧证明
   链路产出 == fixture；vitest 侧证明 fixture（= API 响应形态）→ view-model 一致。
   四层闭环由 fixture 锚定，避免两侧期望漂移。
2. **分层断言策略**：阶段/动作/标签/必备原因码/禁止阶段为跨层不变量（每层都断言）；
   原因码全列与 stage_data_status 按层锁定黄金值（层间允许保守族差异，见决策 4）。
3. **真实链路驱动**：L3 走生产 `create_report`（attach→version 戳→投影列→commit），
   读取走 `get_report` + `_attach_report_data_blockers_for_response` +
   `ReportResponse.model_validate`，不绕过任何生产接缝；隔离库模式复用 SCORE-005B。
4. **S4/S5 双层期望**：service 层用全量四卡输入（resolver 支持、adapter 支持的
   confirm_evidence_count/has_confirm_status/has_retreat_condition）；报告持久化链
   尚不透传这三个输入（SCORE-006 接线），故 L3 黄金值锁定报告链实际输出
   （frozen_unknown 保守族）。两层阶段/动作必须一致——证明 wiring gap 不产生
   fail-open，而不是掩盖差异。
5. **S6 用快照低分值走全链**（42/45 <50 → risk/REDUCE）；`score_change="down"`
   通道单列 resolver 级对抗断言（已持仓 risk/REDUCE、未持仓 observe/WAIT），
   因 service adapter 尚未接线（记录为 wiring gap，不擅自改生产代码）。
6. **故障注入打在守卫之内**：attach 的 fail-closed 守卫在函数体内（局部 import 后
   try/except），初版测试错把 attach 整个换炸弹导致异常穿透——改为炸其内部依赖
   `extract_report_stage_context`，才真正覆盖"enrichment 异常不编造载荷"路径。

## 2. fixture 版本约定

- `manifest.json`：`version: 1`、`mode: FIXTURE_ONLY`、`not_production_acceptance: true`、
  九场景清单（S1-S9 与文件一一对应）。
- 每个场景文件自带 `version` 字段，loader 断言与 manifest 一致；调整场景语义时
  版本 +1 并同步前后端两侧测试（manifest.versioning 已写明）。
- 黄金值锁定到原因码顺序与中文文案（如「组合适配不允许，等待仓位空间」），
  任何链路文案/顺序漂移都会被打回。

## 3. 门禁命令真实输出（实现后）

```
# 后端定向回归（六文件）
$ .venv/bin/python -m pytest tests/test_score004_unified_veto_gate.py \
    tests/test_score005_playbook_stage_mapper.py tests/test_score005a_stage_service_adapter.py \
    tests/test_score005b_stage_persistence.py tests/test_score005c_tradeflow_boundary.py \
    tests/test_score005d_stage_pipeline_fixture_acceptance.py -q
350 passed in 80.61s (0:01:20)          # 基线 309 passed / 46.77s（+41）

# 前端
$ cd frontend && npx vitest run
Test Files  16 passed (16)              # 基线 15
Tests  223 passed (223)                 # 基线 203（+20）
$ cd frontend && npm run build
✓ built in 1.39s                        # 基线 1.43s

# 工作区
$ git diff --check                      # 干净（无输出）
```

TDD 记录：先写测试与黄金 fixture（首轮 4 failed / 37 passed），逐条核对差异后
修正的是**测试/fixture 期望侧**（S4 status=ok、S5 三个 UNKNOWN 码、S7 原始 veto
code 合并、attach 守卫位置），链路代码零改动——全部差异均为保守方向，无 fail-open。

## 4. 发现的 correctness bug

**无 P0/P1 correctness bug，未修改链路代码。** 三条非阻塞记录（详见验收报告 §5）：

1. [cosmetic] S7 `VETO_CORE_THESIS_FALSIFIED` 与 `CORE_THESIS_FALSIFIED` 同义并存
   （修复轮11统一合并的副作用）；决策正确、非 fail-open，fixture 锁定现状。
2. [observation] 未持仓梯子 `CONFIRM_EVIDENCE_COUNT_UNKNOWN` 不计入 frozen_unknown
   词表（`evidence_unknown_flags` 同口径）；数据面健康、原因码如实，非 fail-open。
3. [wiring gap] attach 路径未透传 evidence/confirm/retreat/score_change → S4/S5
   持久化层 frozen_unknown（保守）；SCORE-006 真实快照接线时消除。

## 5. 改动文件清单

| 文件 | 类型 |
|---|---|
| `tests/fixtures/score005d/manifest.json` | 新增（fixture 清单，version=1） |
| `tests/fixtures/score005d/s1..s9_*.json`（9 个） | 新增（九场景黄金值） |
| `tests/test_score005d_stage_pipeline_fixture_acceptance.py` | 新增（41 用例：矩阵/ veto 专测/故障注入/隔离红线） |
| `frontend/src/components/StageDecisionPanel.score005d.test.tsx` | 新增（20 用例：九场景 view-model + 旧响应回退） |
| `docs/knowledge_reports/score005d-fixture-e2e-acceptance-2026-10-21.md` | 新增（验收报告，FIXTURE_ONLY） |
| `docs/task_runs/SCORE-005D-20261021-190000/task.md` | 新增（本档案） |

未触碰：生产数据库、真实知识库、prompts、`docs/TASKS.md`、SCORE-006 状态、
正式验收报告、海瑞仓库；未 commit / 未 push（等待主控独立复核）。

## 6. 遗留问题

1. §4.3 wiring gap 需在 SCORE-006 接线后把 S4/S5 的 L3 黄金值升级为全量输入形态
   （届时 fixture version +1）。
2. `score_change` 通道的 service/persistence 接线同上（resolver 层已对抗验证）。
3. 前端 fixture 以静态 JSON import 跨出 `frontend/` 目录（vitest 支持、tsc 排除
   测试文件不受影响）；若未来 vitest 升级限制 fs 范围，可改为构建期拷贝。
