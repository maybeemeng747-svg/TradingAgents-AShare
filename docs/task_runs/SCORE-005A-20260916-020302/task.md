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

第一轮独立复审（2026-09-17）：**未通过**（2×P1 + 1×P2 + 测试覆盖不足）。
修复轮 2 已执行，`awaiting_fix` 待独立复审。

## 修复轮 2（2026-09-17）

### 复审发现 → 修复对照

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P1 | 报告/候选生产接线硬编码 `veto_result=None`，报告侧 timing/portfolio/position/current_stage 全传 None | 新增 adapter `extract_report_stage_context`：报告链读取 PLAYBOOK-001 契约（`playbook_stage` 词表校验透传、`current_position_pct`/三仓数量派生 `has_position`）+ `veto_result`/两卡 read-if-present；候选链去掉编造的 `has_position=False` → None（position=unknown，mapper 冻结持仓语义）。报告链今天确无 SCORE-004 veto 结果 → None 但显式标注 `input_status.veto_result="missing"` |
| 2 | P1 | STALE/FAILED 卡片未阻断，高分坏数据可生成 attack+ENTER | 研究卡：顶层 `status ∈ {STALE, FAILED}` → 分数置 None（stale/failed），即使 scores 数值仍在；时机卡：`data_status` 非 ok/partial → None（高分不产 True）。组合卡：missing/stale/failed 同门控 |
| 3 | P2 | `stage_data_status` 与 portfolio 状态归一化不可靠 | `_extract_portfolio_allowed` 改返回字符串（missing/stale/failed/unknown/ok），不再返回列表；`stage_data_status` 在 mapper `VETO_STRUCTURE_CONFLICT` 时标 `veto_missing`（docstring 承诺但此前未实现）；合法 veto 命中的 `VETO_<CODE>` 前缀码不误标 |
| 4 | 覆盖 | 409 passed 未覆盖两个生产 helper 真实接线 | 新增 `TestReportContextExtraction`（6）、`TestReportServiceWiring`（6，真实 `attach_report_stage_adjudication`：契约读取/STALE 阻断/强动作门禁键不动/resolver 崩溃/旧报告兼容/非 dict 透传）、`TestCandidateDetailRealPath`（4，经 `get_candidate_detail` 真实 tf sqlite） |

### 关键语义探针（实测值，测试断言据此固定）

- 完整四卡 + 合法空 veto + 未持仓 → trial/ENTER/ok（input_status 六项全精确断言）
- 同输入 + `has_position=None` → observe/WAIT（持仓未知必 WAIT）
- STALE + 95 分坏快照 → observe/WAIT，research=stale（修复前会 trial/ENTER）
- veto 缺失 → observe/WAIT + `veto_missing` + `VETO_RESULT_MISSING`（修复前 stage_data_status 误标 ok）
- 报告契约 trial + `current_position_pct=5` → current_stage=ok、position=ok 被真实读取

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005a_stage_service_adapter.py -q` | 39 passed（重写：精确断言 + 16 项实路径） | 0 |
| `pytest tests/test_score005_playbook_stage_mapper.py tests/test_playbook001_lifecycle_contract.py tests/test_score004_unified_veto_gate.py tests/test_api_smoke.py tests/test_ui001_tradeflow_api.py -q` | 449 passed | 0 |
| `pytest tests/test_data021_report_data_blockers.py tests/test_report_ux003_wait_reason_codes.py tests/test_report_recovery.py tests/test_f001_report_execution_fixes.py tests/test_perf005_tradeflow_perf_budget.py tests/test_tf_persist_001_split_score_persistence.py tests/test_ic_ta002_controller_context_tradeflow_report.py tests/test_score005a_stage_service_adapter.py -q` | 253 passed | 0 |
| `git diff --check` | 干净 | 0 |

### 遗留与边界说明

- 报告链/候选链今天都不产出 SCORE-004 veto 结果（`evaluate_unified_vetoes` 生产零调用）→ 两链 veto 结果按任务卡 fail-closed observe+WAIT，`stage_data_status=veto_missing` 显式可见；SCORE-004 未来接入生产链时 read-if-present 路径已就绪，无需再改 service。
- 契约 `confirm_lot_status` 等三笔法状态**未**映射 `has_confirm_status`（字段的"已成交/已取消→布尔"属于重新解释，任务卡禁止）；两链 confirm/retreat 保持 None → mapper 分层未知门禁冻结升级。
- 全量 `pytest tests/` 存在与其无关的挂起/慢测试（本档案记录在案的固定回归组合为准）；`test_decision_replay`、`test_auto007` 为预存失败（后者已在父提交 e08b746 复现验证）。
- 工作区脏文件 `docs/tradeflow_reviews/2026-06-15.md` 经溯源为 AUTO-002 盘后 Review 回填重写（同目录 2026-05-31/2026-06-02 同日被重写、目录历史全为 auto: TF-REVIEW 提交），非 Z Code 所为，未触碰、未混入本任务提交。
