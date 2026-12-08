# SCORE-006 研究评分接入端到端对抗回放

- 2026-11-04 10:45（Asia/Shanghai）单任务领取，状态 `in_progress`。
- 基线 HEAD `c5b1ce5`，原任务文件 Git blob `05034c5cbd67c1184430b41f4df1b9cc5f6e8c5b`。只读 resolver 确认 ready，SCORE-005、REPORT-UX-006、V-014 已满足；正式快照释放证据见 `docs/knowledge_reports/score006-release-request-2026-11-04.md`。
- 按用户明确授权复用已知 docs-only 工作树，保留释放文档；未启动自动开发。实现限快照消费、四卡/报告/候选裁决接线、旧报告回退和验收。
- 先 fixture，再真实只读验签、交易日回放和旧库核对。禁止 live LLM、写生产 DB、改知识库或验签密钥、改 prompts、改 PROGRESS.md、领取 AUTO-009、push。
- 验收包含后端 pytest、前端 vitest/typecheck/build、diff check、三视角对抗与独立复审。

## 变更范围与运行证据

- 实现路径为 `tradingagents/dataflows/{research_score_snapshot,research_snapshot_integrity}.py`、`api/services/{stage_service_adapter,report_service,tradeflow_service}.py`、`api/main.py`、`frontend/src/{components/StageDecisionPanel.tsx,utils/stageDecision.ts,types/index.ts}`。隔离测试为 `tests/test_score006_integration.py`、SCORE-005D API 往返断言和 StageDecisionPanel 组件测试。
- 原基线（下方命令的最后六个文件）350 passed，exit 0。首次使用 macOS 默认临时路径时因 fixture 数据库守卫失败，重新置于隔离 `/tmp` 后通过。中间九条 API 黄金断言的差异仅为新增四卡字段，最终显式对照新字段与未变的旧黄金载荷。

```bash
run_tmp=$(mktemp -d /tmp/ta-score006-verify.XXXXXX)
TMPDIR="$run_tmp" DATABASE_URL="sqlite:///$run_tmp/fixture.db" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -m pytest -q --basetemp "$run_tmp/pytest" \
  tests/test_score006_integration.py \
  tests/test_score001_research_score_snapshot.py \
  tests/test_score001b_snapshot_api_adapter.py \
  tests/test_score001b_r1_snapshot_fixes.py \
  tests/test_score005d_stage_pipeline_fixture_acceptance.py \
  tests/test_score005a_stage_service_adapter.py \
  tests/test_score005b_stage_persistence.py \
  tests/test_score005c_tradeflow_boundary.py \
  tests/test_score005_playbook_stage_mapper.py \
  tests/test_score004_unified_veto_gate.py
```

- 后端 539 passed，94.21s，exit 0。前端 `npm run build && ./node_modules/.bin/vitest run`，typecheck/build 通过、16 文件 224 passed，exit 0。`git diff --check` exit 0。
- 真实探针使用 `query_research_score_snapshot`、报告/候选 attachment、`TradeFlowCandidateDetail.model_validate`、SQLite `mode=ro&query_only`（通过连接后的 PRAGMA）和同日真实券商快照。2026-11-04 10:54:23 正式 v02 可消费，2026-11-03 收盘不能读到 v02。旧库 272 条空投影/空阶段正文记录读取结果均为 None。测试数据库与真实 probe 分离，后者核对生产 DB 与知识产物读取前后哈希相同。
- 真实交易日缺同日 TA 候选因子、完整账户预算/权限与首次大跌证据。正式 delta 缺可消费前版，完整生产端到端与独立复审仍未通过。详见[验收记录](../../knowledge_reports/research-score-integration-acceptance-2026-11-04.md)。
- 状态 `in_progress`，候选工作树未提交、未 push。

## 续跑与独立复审（2026-11-04）

- 后端十文件隔离复跑 542 passed（85.24 秒），前端 16 文件 224 passed、typecheck/build 通过，`git diff --check` 通过。
- [独立 Codex 复审](../../reviews/SCORE-006-20261104-independent-review-FAIL.md)判定 FAIL（两条 P1、一条 P2）。隔离复现篡改 `as_of` 绕过验签后回退旧正式快照，以及无发布者注释时 API 丢失已验签 delta。常规报告与候选确认字段缺事实生产者。
- 已保留并验证快照枚举 fail-closed 补丁；同时修复未来正文先验签与仅 previous_snapshot_id 的可信 delta 摘要，并新增三条隔离反例回归。最终候选仍需新的独立复审，不得据此标 PASS。
- 正式 delta 缺第二份可消费正式快照。真实交易日缺同日候选行、账户预算或权限及完整市场否决事实。上述证据门禁记为 `blocked-evidence`。后续需修复 findings、重新独立复审并补真实回放。

## 报告确认字段接线补修

- 报告创建使用调用方显式传入的 PLAYBOOK-001 计划字段作为确认输入；不再信任 result_data 顶层散字段。计划序列化保留显式零/false，无效类型不强转。原报告动作门禁不变。
- 候选路径不再接受顶层散字段。缺同标的、同时间窗口的可信确认记录时，继续保持未知；不能借用当前观察仓状态填历史候选。603127 人工证据单独见 [回放附录](603127-manual-trade-replay.md)，不自动注入生产。
- 无 .env 的隔离源码副本、临时 SQLite：SCORE-006 与 SCORE-005A/B/C/D 五文件回归 180 passed、0 skipped；报告创建入口实测确认参数到达裁决器、计划序列化，以及 PLAYBOOK-001 契约回归共 123 passed、0 skipped。两组独立计数，不作为真实业务验收。
- 报告侧补修待独立复审；候选可信来源、正式前版和同日真实回放仍未闭环。不标 done，不提交或推送。

## 2026-11-05 P2 接线补修与复审准备

- `stage_service_adapter.extract_confirmation_context()` 增加嵌套 `confirmation_context` 优先读取，并提供报告/候选 producer resolver；报告正常入口消费已规范化的嵌套 `playbook_contract`。候选详情走只读 enrichment（2026-12-07 更正：原文写“候选列表/详情走同一只读 enrichment”，当时列表路径也注入了裁决，但列表项没有研究快照，已按复审 P2-2 去掉）。
- 适配器输出保留三项确认事实。候选只接受明确结构化 `evidence.confirmation_context`、`confirmation_context` 或 `playbook_contract`；缺失时三项均为 `None`。没有把 `positive_category_count`、价格边界或 fixture 当作确认生产者。
- 回归：SCORE-006 隔离 22 passed；SCORE-006 + SCORE-005A/B + stage mapper + PLAYBOOK-002 合计 420 passed。未改前端，未做 live LLM 或生产写入。
- 状态仍为 `in_progress`。正式前版、`603127.SH@2026-11-03` 候选行、完整账户/市场输入仍为 `blocked-evidence`；下一轮独立复审应核对正常 `create_report` 持久化往返、候选详情结构化 evidence 生产来源、缺源未知和非法/false/zero 三态，以及上述三类真实证据门禁。

## 2026-12-07 续做与收口（Codex 订阅停用后的新复审通道）

- 用户 2026-12-07 授权：
  1. 在现有工作树续做，不 stash、不丢弃。
  2. 任务卡中的「Codex 必须对抗审查」改为 `independent-reviewer`（GLM-5.4，只读，全新上下文）独立复审，主会话逐条复核。
  3. 独立复审 PASS 且无 P0/P1/P2 后允许一次非验收提交：实现候选入库，任务保持 `in_progress`，不代表验收通过。
  4. 证据门禁调整：`603127.SH@2026-11-03` 同日候选行、账户权限/预算与完整市场否决证据已不存在，改为恢复使用 TA 后由用户指定交易日做一次真实回放；第二份可消费正式快照待知识库侧发布。
- 开工前状态：工作树自 2026-11-05 19:29 起未被改动。门禁基线受两件仓库外因素影响，已先行处理：3 条 SCORE-001/001B 用例日历腐坏（`SCORE-001-R2`，提交 `f800ae5`）；测试未隔离知识库根目录导致门禁从约 3.5 秒变成 5 分多钟（跑测试时把 `KNOWLEDGE_ROOT` 指向空目录即可，已写入规则）。
- 复审范围：本任务全部未提交改动——`api/main.py`、`api/services/{report_service,stage_service_adapter,tradeflow_service}.py`、`tradingagents/dataflows/{research_score_snapshot,research_snapshot_integrity}.py`、`tradingagents/tradeflow/playbook_contract.py`、前端 4 个文件、3 个测试文件，以及本档案目录下的文档。
- 独立复审第 1 轮（2026-12-07，`independent-reviewer`，GLM-5.4，全新上下文）：**FAIL**，3 条已确认 P2，无 P0/P1。报告原文 `docs/reviews/SCORE-006-20261207-independent-review.md`；`scripts/parse_independent_review.py` 判定 `FAIL P0=0 P1=0 P2=3 P3=1`，退出码 1。复审前后复审范围指纹（20 个文件）一致，HEAD `f800ae5`、暂存区为空、红线路径快照未变，结论绑定当前工作树。
  - 复审员自跑门禁：后端 11 文件隔离门禁 `555 passed`；`tsc --noEmit`、vitest `224 passed`、`vite build`、`git diff --check` 均退出码 0；时钟拨到 2027-06-01 跑 8 个 SCORE 文件 `362 passed`。
  - P2-1（兼容破坏，方向 fail-closed）：文件名含 `--` 即按正式快照处理，要求 `contract_version=1.0.0` 与批准回执；真实知识库 2026-08-15 发布的 15 个标的同样是正式命名并带 `.hmac` sidecar，但没有这些字段，结果从基线的 HAS_DATA（600703.SH 为 LOW_CONFIDENCE）变成 FAILED / `FORMAL_VERSION_UNSUPPORTED`。验收记录第 7 行“旧契约普通文件名仍走原 loader”与真实目录不符。
  - P2-2（本次新增）：`get_candidates` 列表路径注入了裁决，但列表项没有研究快照也没有 `evidence`，每项都是 `research_card=missing`、四卡全 null；详情路径有研究快照。抽屉在详情返回前及详情失败时用列表载荷渲染面板，把没查的研究卡显示成“缺数据”；本次改动前列表没有裁决，面板不会提前出现。本档案第 51 行“候选列表/详情走同一只读 enrichment”表述不准。列表项的 `resolve_candidate_confirmation_context` 恒为空，列表注入对结果无作用。
  - P2-3（11-04 那条 P2 只关闭了报告入口）：`POST /v1/reports` 的 `playbook_contract` 与 `create_report` 显式参数可传入三项确认事实并经落库读回，复审员逐项验证了 2/0/缺键/非法值的阶段与原因码；但生产代码里没有任何地方写这三项或 `confirmation_context`，自动分析链路的 `create_report` 调用（`api/main.py:3337`、`:3598`）也不传；候选侧测试仍把 `evidence.confirmation_context` 直接塞进内存 dict。
  - 另有 8 条 P3：`attach_persisted_stage_for_response` 的 `set_committed_value` 会吞掉调用方未 flush 的裁决更新（现有两个调用点不会触发）；`STAGE_ADJUDICATION_VERSION` 未随键集升版；trusted key 环境变量无文档；`delta` 写入载荷未做 ±100 校验；同日多版本时间戳相同时选取取决于目录顺序；三处测试偏弱；嵌套空 `confirmation_context` 遮蔽顶层事实（方向保守）；验收记录“仅一份正式快照”措辞不准。
  - 复审员未覆盖：带 trusted key 时的 HMAC 验签与 603127/603629 的 HAS_DATA / REVOKED 结论；生产进程是否配置 trusted key；“272 条旧行”未开生产库核对；抽屉表现按代码路径与 HTTP 输出推定，未做浏览器实测。
- P2-2 修复（2026-12-07，实现方 `flash-worker`，GLM-5.3-Flash）：删除 `get_candidates` 列表路径的裁决注入（两行注释、`_enrich_candidates_with_stage_adjudication` 调用及其后空行），该处恢复与 HEAD `f800ae5` 一致；详情路径与批量函数本身未动。`tests/test_score006_integration.py` 新增 `test_candidates_list_builds_no_stage_adjudication_but_detail_does`：用计数器替身替换 `build_stage_adjudication`，在 `tmp_path` 临时库上断言 `get_candidates` 不触发裁决构建且每个候选项都不带非空裁决，随后 `get_candidate_detail` 触发构建并返回裁决载荷。种子行带固定 `trade_date`，不读真实时钟；没有测试依赖“列表带裁决”，未改任何既有断言。
  - 实现方报告：SCORE-006 文件 23 passed；11 文件门禁 556 passed；列表路径既有回归（`test_runtime_tier_contract`、`test_tf_p0_003_e2e_smoke`、`test_ui001_tradeflow_api`、`test_tf_p0_002_pool_split`）214 passed；`git diff --check` 退出码 0。另用临时探针把时钟冻到 2027-06-01 跑新测试 1 passed（近似模拟，非复审员的拨钟机制）。
  - 主会话核验：守卫通过（HEAD `f800ae5`、暂存区为空、改动只落在 `api/services/tradeflow_service.py` 与 `tests/test_score006_integration.py`、红线路径快照未变）；读了完整改动；复跑结果与实现方一致——23 passed、556 passed、214 passed、`git diff --check` 退出码 0。
  - 文档更正：本档案第 51 行“候选列表/详情走同一只读 enrichment”与验收记录第 51 行“列表与详情都经过同一 stage enrichment”已改为“只有详情产出裁决”；验收记录第 7 行“普通文件名仍走原 loader”与第 18 行“仅一份正式快照”已加更正。
- 用户决定与执行（2026-12-08）：
  - P2-1：用户授权主会话把旧契约快照迁入知识库 `legacy/`。实际属于该批的是 14 个标的（复审报告写 15 个，其列举的也是 14 个）：002409.SZ、002428.SZ、600141.SH、600206.SH、600378.SH、600392.SH、600584.SH、600703.SH、601869.SH、603078.SH、603186.SH、603256.SH、603650.SH、605589.SH，每个 3 个文件，共 42 个，从 `<标的>/` 移入 `legacy/<标的>/`，原目录清空后删除；`drafts/`、`approval/`、`inputs/`、`revocations/`、603127.SH、603629.SH 未动。执行依据是该目录 README 的 `legacy/` 约定（文件只迁移、不改写，迁入原因写入 `wiki/log.md`）。先只读预演并记录每个文件的 SHA-256，迁移后逐个比对一致（42/42）。迁入原因已追加到知识库的 `wiki/log.md`（仅追加，原有内容逐字节保留）；知识库仓库未 commit，其中别的会话未提交的摄取改动未触碰。
  - 迁移前后 TA 侧只读复核（候选 loader，真实知识库根目录，不带 trusted key）：14 个标的由 `FAILED / FORMAL_VERSION_UNSUPPORTED` 变为 `NORMAL_NO_DATA`；603127.SH、603629.SH 仍是 `FAILED / FORMAL_KEY_UNAVAILABLE`（无 key 时的预期结果）。
  - P2-3：用户决定接受为已知缺口，并立 `SCORE-007`（proposed，生产者放在哪个环节待用户设计决定）。
  - 同日用户还同意立项 `TEST-HYGIENE-001`、`TEST-HYGIENE-002`、`ZCODE-GUARD-R1`（均为 proposed），并同意 `AUTO-009` 修复轮 4 不必等本任务入库即可开工。
- 8 条 P3 本轮未改，保留在复审报告里，随第 2 轮复审一并复核。
- 第 1 轮复审提出的两个待决事项已于 2026-12-08 由用户决定并落地（见上文「用户决定与执行」）。三项处置（P2-2 修复、P2-1 迁移、P2-3 接受为已知缺口）待第 2 轮独立复审；未 PASS 前不提交。
- 证据（第 2 轮复审结论与提交见下一节）。

## 2026-12-08 第 2 轮独立复审与非验收提交

- 第 2 轮独立复审（`independent-reviewer`，GLM-5.4，全新上下文，21:00–21:42）：**PASS**，无 P0–P2，13 条建议级。报告原文 `docs/reviews/SCORE-006-20261208-r2-independent-review.md`（用 `cp` 原样落盘，17,433 字节，sha256 一致）；`scripts/parse_independent_review.py` 判定 `PASS`，退出码 0。复审范围 23 个路径，指纹 `ecb1157a…`，复审前后一致；HEAD `8edfc83`、暂存区为空、`git status` 与红线路径快照前后一致。
  - 复审员自跑门禁：后端 11 文件 `556 passed`；SCORE-006 文件 `23 passed`；列表路径既有回归 4 文件 `214 passed`；`tsc --noEmit`、vitest `224 passed`、`vite build`（输出到临时目录）、`git diff --check` 均退出码 0；时钟拨到 2027-06-01 跑 8 个 SCORE 文件 `363 passed`。拨到 2025-01-15 时范围外有 3 条用例失败，它们本就是测“不带日期就用现在时刻”，夹具日期晚于拨去的时钟，不计入候选。
  - 第 1 轮三条 P2 的处置逐条判定成立。P2-2：列表与 tiered 两个列表入口都不再触发裁决构建，详情触发 1 次，新回归钉得住行为。P2-1：`legacy/` 下 14 个标的 42 个文件与知识库 HEAD 中原路径的 blob 逐一相同，原目录已不存在，603127.SH 与 603629.SH 未动，基线与候选 loader 对 14 个标的都是 `NORMAL_NO_DATA`。P2-3：两个自动分析入口确实不传契约，缺源时候选详情与自动报告形态都是 observe/WAIT，文档没有把缺口写成已解决。更早两条 P1 的修复仍成立。
  - 生产库只读核对：`reports` 273 行中 272 行投影列为空且正文无阶段载荷，与 S9 声明一致。另 1 行（600156.SH，2026-12-08）的裁决载荷含 `score_cards`，即线上常驻后端（2026-11-11 启动时加载的就是本候选）产出的报告。
  - 需要用户知道的退化（建议级，方向 fail-closed）：不带 trusted key 的进程里，候选对真实 603127.SH 返回 `FAILED / FORMAL_KEY_UNAVAILABLE`（基线 HAS_DATA，93.0/40.87），603629.SH 同样失败（基线 LOW_CONFIDENCE）。变量名在仓库内没有文档，`.env.example` 里 0 处。让研究评分在线上生效，需要在后端环境里配置快照验签密钥。
  - 其余建议级，均未改：`_read_json_safe` 不兜 `RecursionError`；目录里没有正式命名文件时，未签名的旧命名 JSON 仍被旧 loader 消费（SCORE-001 既有设计）；批准校验不与 `approval/` 目录交叉核对；报告手动入口在契约明确未持仓、时机与适配可用、否决为空时，三项确认事实缺失仍得 trial/ENTER 且状态标 ok（SCORE-005/005A 既有设计，两个生产入口到不了，已作为设计输入记入 `SCORE-007` 卡）；`_enrich_candidates_with_stage_adjudication` 没有调用方，新回归也没覆盖 tiered 入口；两份 11-04 文档有 6 行 Markdown 双空格换行，属原有格式，原样入库；验收记录第 8 行写“15 个标的”而第 9 行已更正为 14 个，第 61 行是对第 1 轮待决问题的引述，两处都未改。第 1 轮 8 条建议级逐条复核，无需升级，其中第 8 条已由 12-07 的更正关闭。
  - 复审员申报的一次越界：为检查两个未跟踪文档的行尾空白，它用临时索引文件（`GIT_INDEX_FILE` 指向临时目录）执行了一次 `git add`，向 `.git/objects` 写入两个当时未被引用的 blob。真实索引、HEAD 与工作树未变，主会话的守卫复核一致。这两个 blob 就是随后提交的同名文件，提交 `c18e9a6` 之后已被引用。主会话认定不影响复审结论的有效性。
- 提交：`c18e9a6`，非验收提交。23 个范围内路径按复审时的原样入库，第 2 轮复审报告作为豁免项一并入库；本节与任务卡、DEVLOG 的收口记录在随后的文档提交里。任务保持 `in_progress`，证据门禁仍是 blocked-evidence（恢复使用 TA 后由用户指定交易日做一次真实回放；第二份可消费正式快照待知识库侧发布），不代表验收通过。
