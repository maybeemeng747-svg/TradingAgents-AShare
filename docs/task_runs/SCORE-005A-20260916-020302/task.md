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

第一轮独立复审（2026-09-17，Codex）：**未通过**（2×P1 + 1×P2 + 覆盖不足）→ 修复轮 2。
第二轮独立复审（2026-09-17，Codex）：**未通过**（3×P1 + 1×P2）→ 修复轮 3。
第三轮独立复审（2026-09-17，Codex）：**未通过**（1×P1 + 1×P2）→ 修复轮 4。
第四轮独立复审（2026-09-17，GLM-5.3，用户授权 Z Code 调用模型复审；3f23c6d 为对象）：**未通过**（3×P2 + 8×P3 + 1 条被确认员证伪；门禁 371 passed）→ 修复轮 5。
当前 `awaiting_fix` 待下一轮独立复审（GLM-5.3 或 Codex，由用户调度）。

## 修复轮 5（2026-09-17，对应 GLM-5.3 独立复审）

### 复审发现 → 修复对照

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P2 | HAS_DATA 快照分数只做 isinstance 校验，150/999/-10/NaN 标 ok 而 mapper 判 RESEARCH_SCORE_UNKNOWN 冻结——状态与原因码自相矛盾；`_read_0_100` 死代码 | `_extract_research_scores` 启用 `_read_0_100`：任一分超界/NaN → research_card="invalid" + 分数置 None；实测 150 分 → observe/WAIT + input_degraded + RESEARCH_SCORE_UNKNOWN 可见 |
| 2 | P2 | position_fact_status 非字符串真值（True/123）与空串被静默当作"未提供"，未验证 has_position 直传 mapper → attack+ENTER 且审计标 ok（生产两调用方当前不可触发，公开接口缺陷） | 提供但不是非空字符串 → 标签 "invalid" + 强制 mapper has_position=None；完全未提供（None）保持文档化旧推导（adapter 直连既有契约）；实测 True/""/123 + 满信号 → observe/WAIT |
| 3 | P2 | input_degraded 生产不可达：veto 恒缺失 → veto_missing 抢先，LOW_CONFIDENCE/BROKEN/unknown 降级全部显示 veto_missing；对应测试注入生产不存在的合法 veto（把死分支测绿） | input_degraded 提到 veto_missing 之前（与 failed/stale 同理由：veto 状态在 input_status.veto_result 始终可见）；veto 是唯一问题仍标 veto_missing；新增生产形态（不注入 veto）降级测试；生产候选真实路径顶层实测 input_degraded |
| 4 | P3 | timing 卡状态大小写敏感不 lowercase（研究/portfolio 已归一化）；"OK"/"Partial" 经 .lower() 洗成健康标签；timing NaN 洗成明确 False；docstring 状态清单缺 3 状态 | 新增 `_normalize_card_status` 共享归一化：stale/failed 大小写不敏感保留失败标签；ok/partial 仅接受小写原值，大小写变体 → invalid（不得洗成合法/健康）；timing 分值 NaN/越界 → invalid（不得洗成明确 False）；docstring 补全 8 状态 |

### 钉死的测试质量弱点（复审 #12）

- `test_no_position_enters_trial` 旧断言 `in (WAIT,ENTER,ATTACK)` 连 WAIT 都接受且名实不符 → 改为精确断言 attack+ENTER（mapper 梯子：ev≥2+确认+撤退+未持仓的合法输出）
- `test_held_position_never_enters_trial` 旧断言 `in (HOLD,ENTER)` 允许 ENTER → 改为精确断言 hold+HOLD
- 候选真实路径增加 input_status 六键逐键断言（防断言注水回潮）
- 报告链"四卡+合法 veto 未来接线"路径覆盖 trial+ENTER（复审探针复现过但此前零覆盖）

### 接受为文档化权衡（不改码，供下一轮复审核可）

- 持仓冲突强制 has_position=None 使 mapper risk/exit 保留不变量不触发：方向保守（WAIT 非 ENTER），"绝不择一采信"是文档化契约，载荷只读不回写报告本体
- position_fact_status="missing" 入健康集：轮 4 规格自身设计，生产被 veto_missing/input_degraded 覆盖
- 畸形持仓值防御深度：上游 `playbook_contract_from_dict` 归一化覆盖绝大多数；残余 `{pct:0, core:-100}` 路径罕见
- 复审 #11"候选表漏读 playbook 列"被确认员证伪（playbook_stage/playbook_contract_json 属 tradeflow_observation_items 观察仓表，候选表无此列），标注 unconfirmed

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005a_stage_service_adapter.py -q` | 80 passed（新增 18 项：范围校验×4+对照、类型门控×4、大小写/NaN×5、生产形态降级×2、未来接线契约、弱断言钉死改写） | 0 |
| `pytest tests/test_score005_playbook_stage_mapper.py tests/test_playbook001_lifecycle_contract.py tests/test_score004_unified_veto_gate.py tests/test_api_smoke.py tests/test_ui001_tradeflow_api.py -q` | 449 passed | 0 |
| service 相关八文件回归 | 294 passed | 0 |
| `git diff --check` | 干净 | 0 |

## 修复轮 4（2026-09-17）

### 复审发现 → 修复对照

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P1 | 持仓冲突两条绕过路径：(a) 冲突检测要求两个数量字段同时存在（`pct=0, core=100, tactical=None` 误判未持仓）；(b) `position_fact_status` 仅展示标签，直接传 `has_position=False + position_conflict` 仍 attack+ENTER | (a) 冲突检测改"任一明确正数量 vs pct"：`explicit_qtys` 收集任一非 None 数量参与一致性校验；(b) `build_stage_adjudication` 将 `position_fact_status` 升级为 mapper 输入门控——非 `ok` 时强制 `inputs["has_position"]=None`，仅 `ok` 放行调用方值；实测探针 `has_position=False + position_conflict` + 满卡 + ev3/确认/撤退全真 → observe/WAIT |
| 2 | P2 | 坏卡降级后 `stage_data_status` 仍 ok：只识别证据数/confirm/retreat 未知码，research STALE/FAILED/LOW_CONFIDENCE、timing failed/stale、portfolio unknown 全部显示 ok | 新增按 `input_status` 汇总：健康集 = ok/partial/missing；任一 `failed` → `failed`，任一 `stale` → `stale`，其余不健康 → `input_degraded`；显式失败优先于 `veto_missing`（生产 veto 恒缺失，否则坏数据标签被掩盖；veto 状态在 `input_status.veto_result` 始终可见） |

### 优先级顺序（stage_data_status）

`fail_closed_resolver` > `failed` > `stale` > `veto_missing` > `frozen_unknown` > `downgraded` > `input_degraded` > `ok`

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005a_stage_service_adapter.py -q` | 62 passed（新增 11 项：单数量冲突/零数量一致/门控直传绕过×3/降级汇总×6） | 0 |
| `pytest tests/test_score005_playbook_stage_mapper.py tests/test_playbook001_lifecycle_contract.py tests/test_score004_unified_veto_gate.py tests/test_api_smoke.py tests/test_ui001_tradeflow_api.py -q` | 449 passed | 0 |
| `pytest tests/test_data021_report_data_blockers.py tests/test_report_ux003_wait_reason_codes.py tests/test_report_recovery.py tests/test_f001_report_execution_fixes.py tests/test_perf005_tradeflow_perf_budget.py tests/test_tf_persist_001_split_score_persistence.py tests/test_ic_ta002_controller_context_tradeflow_report.py tests/test_score005a_stage_service_adapter.py -q` | 276 passed | 0 |
| `git diff --check` | 干净 | 0 |

## 修复轮 3（2026-09-17）

### 复审发现 → 修复对照

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P1 | portfolio 未知状态仍可触发 attack+ENTER：只拦截 missing/stale/failed；`data_status="unknown"`/非法值/`context_unknown=True` 时 tradable=True 即放行 True/ok | `_extract_portfolio_allowed` 改四重门控：状态可用（ok/partial）+ `context_unknown` 非 True + 三关键事实全部明确（tradable=True 且 overweight=False 且 insufficient=False）才返回 True；明确阻断事实仍直接 False（保守方向） |
| 2 | P1 | 研究快照状态黑名单不足：NORMAL_NO_DATA/LOW_CONFIDENCE/BROKEN 携带 95 分全部输出 attack+ENTER | 改白名单制：仅 `status == "HAS_DATA"` 消费分数；其余状态（含缺失）一律置 None + 小写状态标签 |
| 3 | P1 | 冲突持仓事实被判定为未持仓：pct=0 优先于正数持仓数量 | `extract_report_stage_context` 持仓推导改双事实一致性校验：pct 与数量同时存在且矛盾 → `has_position=None` + `position_fact_status="position_conflict"`；`build_stage_adjudication` 新增 `position_fact_status` 参数透传为 `input_status.position` 审计可见 |
| 4 | P2 | timing 卡先查分值后查状态：`{"data_status":"failed"}` 无分值被标 missing | 状态归一化前置：stale/failed 先行返回保留真实失败标签；状态可用但分值缺失才标 missing |

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_score005a_stage_service_adapter.py -q` | 51 passed（新增 portfolio 五类门控/研究白名单四状态/持仓冲突 adapter+实路径/timing 状态先行共 12 项） | 0 |
| `pytest tests/test_score005_playbook_stage_mapper.py tests/test_playbook001_lifecycle_contract.py tests/test_score004_unified_veto_gate.py tests/test_api_smoke.py tests/test_ui001_tradeflow_api.py -q` | 449 passed | 0 |
| `pytest tests/test_data021_report_data_blockers.py tests/test_report_ux003_wait_reason_codes.py tests/test_report_recovery.py tests/test_f001_report_execution_fixes.py tests/test_perf005_tradeflow_perf_budget.py tests/test_tf_persist_001_split_score_persistence.py tests/test_ic_ta002_controller_context_tradeflow_report.py tests/test_score005a_stage_service_adapter.py -q` | 265 passed | 0 |
| `git diff --check` | 干净 | 0 |

### 行为变化说明（供复审核对）

- 生产候选详情的组合卡（context 未知、tradable=True、超配/现金未明确）现判 **unknown** 不再放行——七阶段裁决在真实生产数据下保持 observe+WAIT + veto_missing，直到 SCORE-004 veto 与完整账户事实接入。
- 研究快照非 HAS_DATA（含旧字典缺 status）不再消费分数。
- 报告契约持仓事实冲突时 has_position=None（fail-closed），冲突状态 `position_conflict` 在 input_status 可审计。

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
