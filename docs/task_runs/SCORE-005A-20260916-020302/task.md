# SCORE-005A 运行档案 — 七阶段裁决生产服务接线

- **任务卡**：docs/TASKS.md `### SCORE-005A: 七阶段裁决生产服务接线（P1）`
- **开始时间**：20260916-020302（本地，`/tasks run` 领取）
- **批次说明**：按用户指示连续执行，完成后停止等待独立复审；
  SCORE-005B 等 005A review PASS 后逐项释放。

## 任务卡要点

- 把 SCORE-005 纯函数裁决器接入 TA 报告与 TradeFlow 候选详情的只读
  服务链，生产响应使用同一七阶段真源，不在 service 层复制阈值或重新
  解释四卡。
- 只读取现有 snapshot/card/veto/持仓上下文；缺失、FAILED/STALE、持仓
  未知或 resolver 异常 → fail-closed 明确状态与原因，不默认 HOLD。
- 只做运行时只读 enrichment，不新增数据库列、不写回观察仓。

## 执行记录

### 交付物

| 文件 | 类型 | 内容 |
|---|---|---|
| `api/services/stage_service_adapter.py` | 新增 | 共享适配层：`extract_stage_inputs` + `build_stage_adjudication` |
| `api/services/report_service.py` | 修改 | 新增 `attach_report_stage_adjudication` + 管线调用点 |
| `api/services/tradeflow_service.py` | 修改 | 新增 `_enrich_candidate_with_stage_adjudication` + 管线调用点 |
| `tests/test_score005a_stage_service_adapter.py` | 新增 | 13 项验收测试 |

### 设计要点

- 共享 adapter `build_stage_adjudication` 是报告与候选详情的**唯一**
  七阶段裁决入口（SCORE-005 纯函数包装），不复制阈值或重新解释四卡
- 报告链：复用已挂载的 research_score_snapshot；无时机/组合/veto 卡 →
  fail-closed 冻结（input_status 如实标注）
- 候选详情链：复用前置 enrichment 已产出的三卡 + veto 缺失 →
  VETO_RESULT_MISSING 冻结
- 安全不变量（risk/exit）通过包装器出口统一施加
- resolver 异常 → STAGE_RESOLVER_ERROR + fail_closed_resolver

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005a_stage_service_adapter.py -q` | 13 passed | 0 |
| `pytest tests/test_score005_playbook_stage_mapper.py tests/test_playbook001_lifecycle_contract.py tests/test_score004_unified_veto_gate.py -q` | 309 passed | 0 |
| `pytest tests/test_api_smoke.py -q` | 87 passed | 0 |
| `git diff --check` | 干净 | 0 |

## Review 状态

待用户独立审核（第十五轮 Codex review PASS 后释放 SCORE-005B）。

## Review

由用户独立审核。
