# SCORE-005C 运行档案 — 报告与候选详情七阶段前端展示

- **任务卡**：docs/TASKS.md `### SCORE-005C`（P1，SCORE-005B 2026-10-19 round1 PASS 后释放）
- **执行时间**：2026-10-20 19:05-19:30（本地）
- **基线 HEAD**：`d68fdb0`（SCORE-005B 提交）
- **工作区**：实现留在工作区未 commit，等待主控独立 review（遵守任务门禁）

## 设计决策

1. **共享组件**：新增 `frontend/src/components/StageDecisionPanel.tsx`，报告详情
   （DecisionCard）与 TradeFlow 候选详情（TradeFlowCandidateDrawer）两处复用，
   避免复制粘贴。纯展示组件：输入任意形状载荷（后端 `Dict[str, Any]`），
   经 `normalizeAdjudication` 归一化；缺失/非字典/空壳（只有 version 等
   调试字段）→ 返回 `null` 不渲染，外层旧决策卡自然兜底。
2. **纯函数层**：新增 `frontend/src/utils/stageDecision.ts`：
   - `stageView`：七阶段 → 中文标签 + 配色（与后端 `PLAYBOOK_STAGE_LABELS`
     同源词表）；未知阶段原样透传 + 中性色，不伪造不回退。
   - `dataStatusView`：`stage_data_status` → 具体状态文案（裁决器异常/裁决
     输入失败/输入数据过期/输入降级/否决检查缺失/证据未知冻结/阶段已降级），
     未知枚举原样透传（SCORE-005B unsupported enum 契约）。
   - `reasonTone` / `reasonLabel`：45+ 原因码 → 三桶（blocked=绿·禁止新增
     风险向 / warn=琥珀·数据异常 / neutral=中性）+ 中文标签；前缀码
     （`LADDER_*`/`CURRENT_STAGE_*`/`PROGRESSION_BLOCKED_BY_*`/
     `REDUCE_BLOCKED_BY_*`/`DEMUX_*`/`STAGE_RESOLVER_ERROR:*`）规则化翻译，
     未知码原样透传。
   - `dedupeStrings`：原因码/条件去重去空白。
3. **视觉映射（A 股红涨绿跌）**：trial/confirm/attack=红系（进攻向）；
   hold=蓝；risk=琥珀；exit=绿；observe/未知=中性 slate。risk/exit/「禁止
   新风险」（绿色阻断 chips）三者可区分。`execution_action` 仅作 10px
   等宽小标签并带 `title="底层兼容动作（非下单指令）"`——展示裁决与理由，
   不制造买卖指令错觉。危险态横幅用 rose（与现有 DATA_MISSING/query_failed
   既有约定一致），与进攻向红色 chip 区分开。
4. **调试字段不倾倒**：`input_status`/`version` 完全不渲染（测试断言容器
   文本不含 `research_card`/`entry_timing_card`/`version`）；
   `unsupported_enums` 只渲染一条中性提示（"载荷含 N 处未知历史字段，已按
   原样保留、按未知处理"），不倾倒明细。
5. **接线点**：
   - DecisionCard 新增 `stageAdjudication` prop，`propStageAdjudication ??
     report?.playbook_stage_adjudication` 双路径；面板插在观察原因块之后、
     置信度之前。
   - Reports.tsx：`selectedReport.playbook_stage_adjudication ??
     result_data?.playbook_stage_adjudication`（列值优先、result_data 兜底，
     与后端读取路径 api/main.py ~6140-6160 一致）。
   - TradeFlowCandidateDrawer：滚动区顶部 `<StageDecisionPanel
     adjudication={data.playbook_stage_adjudication} />`；`data = detail ??
     candidate` 既有语义使详情未返回时展示候选自带载荷（列表端点同样注入）。
6. **切股竞态**：未新增状态——复用 drawer 既有 `cancelled` flag effect
   生命周期，新增测试锁定该行为（A 慢响应迟到不得覆盖 B）。

## 载荷键 → UI 元素映射表

| 后端载荷键 | UI 元素 | 说明 |
|---|---|---|
| `playbook_stage` | `stage-chip`（大号圆角 chip，七阶段配色） | 未知值原样透传+中性色 |
| `playbook_action_label` | `stage-action-label`（主视觉文字，回退 stage 标签） | 主视觉优先 |
| `execution_action` | `stage-execution-action`（10px mono 小标签） | 底层兼容动作，非下单指令 |
| `stage_reason_codes` | `stage-reason-chip` × N（flex-wrap 去重，三桶着色） | 去重 + 中文标签，未知码原样透传 |
| `upgrade_conditions` | 折叠条件区「升级条件」组（红系文字） | `<details>` 默认折叠，去重 |
| `downgrade_conditions` | 折叠条件区「降级 / 风险条件」组（琥珀文字） | 同上 |
| `invalidation_conditions` | 折叠条件区「证伪 / 退出条件」组（绿系文字） | 同上 |
| `stage_data_status` | `stage-data-status` 横幅（danger=rose / warn=amber / 未知=neutral 原样透传） | FAILED/STALE 各说各话，ok 不渲染 |
| `unsupported_enums` | `stage-unsupported-note` 单条中性提示 | 不倾倒明细 |
| `input_status` / `version` | **不渲染**（审计字段，测试锁定） | 防调试字段倾倒 |

## 门禁命令真实结果

| 命令 | 基线（2026-10-20 19:07 实测） | 实现后 | 退出码 |
|---|---|---:|---:|
| `npx vitest run src/utils/decisionPresentation.test.ts src/components/ResearchEvidenceCenter.test.tsx` | 2 files, 10 passed | 2 files, **10 passed**（无回归） | 0 |
| `npx vitest run`（全量） | 13 files, 160 passed | 15 files, **203 passed**（+2 文件 +43 用例） | 0 |
| `npm run build`（tsc && vite build） | ✓ built in 1.43s | ✓ built in **1.38s** | 0 |
| `npx tsc --noEmit -p tsconfig.json` | — | 无错误（TSC_CLEAN） | 0 |
| 新增 4 文件 eslint | — | 0 problems（LINT_CLEAN；存量文件 4 errors 为基线既有，git stash 验证） | 0 |

新增测试（43 用例）分布：
- `src/utils/stageDecision.test.ts`（24）：七阶段视图、A 股配色、risk≠exit、
  未知阶段/未知状态透传、FAILED/STALE 具体文案、原因码三桶、前缀码翻译、
  去重、载荷归一化（缺失/非字典/空壳/畸形列表）。
- `src/components/StageDecisionPanel.test.tsx`（19）：七阶段各 stage 渲染
  （chip+action+小标签断言）、持仓/未持仓两态（EXIT_MAPPED_TO_WAIT_NO_POSITION
  vs RISK_STAGE_REDUCE）、veto 场景绿色阻断 chips、多条件去重+折叠、
  FAILED/STALE 不写「数据不足观察」、调试字段不倾倒+未知枚举提示、空壳
  不渲染、窄屏样式约束（min-w-0/flex-wrap/max-w-full/break-words、无
  overflow-x-auto）、DecisionCard 旧报告回退（无面板）+ 双路径接线、
  drawer 候选级载荷展示 + A→B 快速切股 A 慢响应不覆盖 B。

## 截图清单（fixture 驱动，零网络）

- `mock-desktop.png`（1280×900，实测 pixelWidth 1280 / pixelHeight 900）
- `mock-mobile.png`（390×844，实测 pixelWidth 390 / pixelHeight 844）
- 生成方式：`frontend/stage-decision-mock.html` +
  `frontend/src/stageDecisionMockEntry.tsx`（UI-014-R1 evidenceMockEntry
  同款先例），vite dev server（localhost:5199，仅本地回环）+ Chrome
  `--headless=new --screenshot --window-size=...` 离线出图，fixtures 与
  mapper 输出契约同构，零 API 调用零网络。
- DOM 核验（headless --dump-dom）：7 面板全部渲染，含 进攻仓+否决阻断、
  裁决输入失败、输入数据过期、风控减持、未持仓退出降级、未知历史枚举
  提示、升级/降级/证伪折叠区等关键文案。
- 工具备注：ego-browser 截图 API 在本环境挂起（about:blank 也超时），
  改用系统 Chrome headless 一发式截图；图片内容请 review 者人工目检
  （对齐/截断/配色/空态）。

## 改动文件清单

新增：
- `frontend/src/components/StageDecisionPanel.tsx`
- `frontend/src/components/StageDecisionPanel.test.tsx`
- `frontend/src/utils/stageDecision.ts`
- `frontend/src/utils/stageDecision.test.ts`
- `frontend/stage-decision-mock.html`（离线截图辅助）
- `frontend/src/stageDecisionMockEntry.tsx`（离线截图辅助）
- `docs/task_runs/SCORE-005C-20261020-190000/`（本档案 + 2 截图）

修改：
- `frontend/src/types/index.ts`（PlaybookStageAdjudication 类型 +
  AnalysisReport/Report/TradeFlowCandidateItem 接线）
- `frontend/src/components/DecisionCard.tsx`（stageAdjudication prop + 面板挂载）
- `frontend/src/pages/Reports.tsx`（列值优先/result_data 兜底传参）
- `frontend/src/components/TradeFlowCandidateDrawer.tsx`（面板挂载）

未触碰：api/、tradingagents/、docs/TASKS.md、prompts、生产数据库、
eval_results/、全局 tailwind 主题配置。（工作区中 docs/TASKS.md 的改动
为主控簿记既有改动，本任务未修改。）

## 遗留问题 / 风险点

1. **截图人工目检待主控完成**：本环境模型无法直接读图，已用 DOM dump +
   尺寸/文件大小佐证渲染正确；建议 review 者打开两张 PNG 人工确认对齐与
   配色观感。
2. **Analysis.tsx 未显式传参**：实时分析页 DecisionCard 走
   `report?.playbook_stage_adjudication` 回退路径；若流式链后续在
   AnalysisReport 载荷中带上该字段则自动生效，无需改 Analysis.tsx。
3. **原因码标签覆盖面**：词表基于当前 mapper 全量原因码（45+）+ 前缀规则；
   未来 mapper 新增码会原样透传（不崩溃、不伪造），可在后续任务补翻译。
4. `stage_data_status` 大小写：后端恒小写；视图模型做 `toLowerCase()` 归一，
   混合大小写历史值按已知词表匹配（不洗白未知值，仅大小写不敏感匹配已知
   词表——与 SCORE-005B `STAGE_DATA_STATUS_VALUES` 全小写词表一致）。

## R1 返工记录（2026-10-20，独立复审打回 P1 修复）

### P1 内容（复审原文摘要）

TradeFlow 候选 API 的 pydantic response schema 在 HTTP 边界剥离
`playbook_stage_adjudication`：

- `api/tradeflow_schemas.py` 的 `TradeFlowCandidateItem`（原 ：99）与
  `TradeFlowCandidateDetail`（原 ：210）均未声明该字段，也无
  `extra="allow"`，pydantic 默认 ignore → 字段在 HTTP 边界被剥掉。
  复审实证探针：`TradeFlowCandidateDetail.model_validate({...}).model_dump()`
  中该键消失（survives: False）。
- 链路：`tradeflow_service.py:604/1465` 注入只到 service dict；既有测试
  `tests/test_score005a_stage_service_adapter.py:1065` 只断言 service 层
  dict，未穿透 HTTP 边界；前端测试 mock 掉了 api-client——三层测试都停在
  字段死亡点之前。
- 后果：生产中 TradeFlow 候选详情侧七阶段面板永远不渲染。根因是
  SCORE-005A 遗留的后端 schema 缺口（SCORE-005B 时报告侧已修：
  `api/main.py` ReportResponse/ReportSummaryResponse 均已声明同名可选
  字段；TradeFlow 侧漏了）。

### 授权扩展说明

主控 2026-10-20 批准扩展 `api/tradeflow_schemas.py`（SCORE-005C 原范围
「零改动 api/」即此解除，仅限两处字段声明）：

1. `TradeFlowCandidateItem` 增加
   `playbook_stage_adjudication: Optional[Dict[str, Any]] = None`（带
   `# [SCORE-005C] stage_decision_ui` 标注），对齐 api/main.py 中
   ReportResponse/ReportSummaryResponse 的同名可选字段做法；不加
   `extra="allow"`，只精确声明本字段。Item 声明同时覆盖所有嵌套复用
   （DailyPlan / Candidates / Tiered / Compare 响应）。
2. `TradeFlowCandidateDetail` 显式重声明同字段（详情边界契约钉住，
   防未来继承关系变更静默回退）。

### 边界测试证明（新增 `tests/test_score005c_tradeflow_boundary.py`）

- `test_detail_boundary_keeps_seven_stage_adjudication`：完整七阶段载荷
  （mapper `_build` 七键 + `stage_data_status`/`input_status`/
  `unsupported_enums` 叠加层）经
  `TradeFlowCandidateDetail.model_validate(...).model_dump()` 后字段存活
  且与原载荷 deep-equal（含中文文案 / 嵌套 dict / 空列表），同批
  symbol/name/action 不被扭曲。
- `test_item_boundary_keeps_seven_stage_adjudication`：Item 边界同样
  deep-equal 放行。
- `test_absent_adjudication_defaults_to_none_not_empty_shell`：未注入时
  默认 `None`，不误造 `{}` 空壳让前端误渲染。
- 附加实证（超出任务卡最小要求）：FastAPI TestClient 走真实
  `/v1/tradeflow/candidates/{symbol}` 路由形状
  （`response_model=TradeFlowCandidateDetailResponse`），
  `candidate.playbook_stage_adjudication` 与注入载荷逐键相等
  （HTTP_ROUTE_SURVIVES: True），排除端点另有手工剥字段的路径。

### R1 门禁命令真实结果（全部真实执行）

| 命令 | 结果 | 退出码 |
|---|---|---:|
| 边界探针 `TradeFlowCandidateDetail.model_validate({'symbol':'X','playbook_stage_adjudication':{'playbook_stage':'observe'}})` → `'playbook_stage_adjudication' in d.model_dump()` | `True`（复审探针翻转） | 0 |
| `pytest tests/test_score005a_stage_service_adapter.py tests/test_score005c_tradeflow_boundary.py -q` | **100 passed** in 7.79s | 0 |
| `pytest tests/test_score005b_stage_persistence.py tests/test_api_smoke.py -q` | **109 passed** in 70.18s | 0 |
| `cd frontend && npx vitest run` | 15 files, **203 passed**（无回归） | 0 |
| `cd frontend && npm run build` | ✓ built（无错误） | 0 |
| `cd frontend && npx tsc --noEmit -p tsconfig.json` | 无错误（TSC_CLEAN） | 0 |
| `git diff --check` | 无输出（DIFF_CHECK_CLEAN） | 0 |

### R1 改动文件清单

修改：
- `api/tradeflow_schemas.py`（+5 行：两个 response model 各声明
  `playbook_stage_adjudication` 可选字段，带 `[SCORE-005C] stage_decision_ui` 标注）

新增：
- `tests/test_score005c_tradeflow_boundary.py`（3 用例，HTTP 边界回归）

R1 未触碰：frontend/ 下任何文件、api/ 其他文件、tradingagents/、prompts、
生产数据库、eval_results/。

### 已知次要问题（复审 P3 三项，主控裁定本轮不修，仅记录）

1. 前端 `BLOCKED_LABELS`（绿系禁止新增风险 chips）原因码覆盖不全：未命中
   词表的原因码按三桶规则/原样透传兜底，不崩溃不伪造；后续任务可补翻译。
2. 未知 `stage_data_status` 枚举的危险横幅无专属标题：按中性样式原样
   透传展示（SCORE-005B unsupported enum 契约：不洗白未知值）。
3. 证伪/退出条件区与升级条件区绿系区分度有限：红涨绿跌配色体系内
   可区分但视觉强度接近，属观感打磨项。
