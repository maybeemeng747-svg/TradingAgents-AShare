PASS

结论只对范围指纹 ecb1157ac4f33d17350a7a966b89d7af5b293db266147acc94037bf6a4e8743e 对应的工作树有效（HEAD 8edfc83，暂存区为空；下文路径均相对 /Users/maybee/TradingAgents-AShare）。含义是：候选可以作为“非验收提交”入库，任务保持 in_progress，证据门禁仍是 blocked-evidence；这不是验收通过。没有发现阻断级问题，下面带标签的条目全部是建议级。第 1 轮三条第二级发现的处置逐条判定均成立。

## 门禁

| 命令 | 退出码 | 输出最后一行 |
|---|---|---|
| scripts/subagent_guard.py scope（23 个路径，开始） | 0 | DIGEST ecb1157ac4f33d17350a7a966b89d7af5b293db266147acc94037bf6a4e8743e |
| 后端 11 文件，scripts/isolated_pytest.sh（派发原命令，顺序一致） | 0 | 556 passed in 2.85s |
| scripts/isolated_pytest.sh tests/test_score006_integration.py | 0 | 23 passed in 1.44s |
| 列表路径既有回归 4 文件（test_runtime_tier_contract、test_tf_p0_003_e2e_smoke、test_ui001_tradeflow_api、test_tf_p0_002_pool_split） | 0 | 214 passed in 19.30s |
| cd frontend && ./node_modules/.bin/tsc --noEmit | 0 | 无输出 |
| cd frontend && ./node_modules/.bin/vitest run | 0 | Tests 224 passed (224)，16 files |
| ./node_modules/.bin/vite build --outDir（mktemp 目录，已删除） | 0 | built in 1.42s |
| git diff --check | 0 | 无输出 |
| 日历对抗：临时插件把 datetime.now/utcnow 拨到 2027-06-01，跑 SCORE-006、005A、005B、005C、005D、001、001B、001B-R1 共 8 个文件 | 0 | 363 passed in 2.42s |
| 日历对抗：同一插件拨到 2025-01-15 | 1 | 3 failed, 360 passed in 2.32s |
| scripts/subagent_guard.py scope（23 个路径，结束） | 0 | DIGEST ecb1157ac4f33d17350a7a966b89d7af5b293db266147acc94037bf6a4e8743e |
| scripts/subagent_guard.py protected（起止各一次，清理临时目录后又核对一次） | 0 | DIGEST e640751478556d5e152bf383fb43b6493cad5d620f6429109d9585cb911a61d0，各次一致 |

- 拨到 2025-01-15 时的 3 条失败都在范围外的 tests/test_score001b_snapshot_api_adapter.py（2 条）与 tests/test_score001b_r1_snapshot_fixes.py（1 条）。这几条本来就是测“不带日期就用现在时刻”，夹具 as_of 是 2026-07-13，晚于拨去的时钟，快照被当成未来数据。未来方向的 363 条全过（第 1 轮 362 加本轮新增 1 条），新增测试不依赖真实的“现在”。
- 现场：git status 起止一致（28 行）；HEAD 未变；暂存区为空；生产库 tradingagents.db、tradingagents.db-wal、tradeflow.db 的 mtime 起止一致。真实知识库 research_score_snapshots 目录（路径、大小、mtime、内容哈希，255 项）起止指纹一致，清单 SHA-256 为 296e8e94ec300018dd32b77d86f500334d7bb0772c7ae423c4407b617691146e，wiki/log.md 未变。知识库探针前已确认进程内没有任何 ZCODE_SNAPSHOT_HMAC 变量。
- 生产库只读核对（mode=ro 加 query_only）：reports 共 273 行，投影列为空 272 行，这 272 行正文都没有阶段载荷，读取结果都是空，与 S9 声明一致。另有 1 行（600156.SH，2026-12-08 11:04 创建）的裁决载荷已含 score_cards，而 HEAD 版适配器不产出这个键，说明至少有一个进程在 11:04 之前已经用候选代码运行过 create_report；是否就是线上常驻后端，我没有确认。
- 探针自身的问题，都不计入候选：第一次 scope 命令我把一个路径打错了（结果无效，已用正确路径重跑）；日历插件前两版有缺陷（一版返回了真实 datetime 实例导致 SQLAlchemy 绑定报 30 条失败，一版的自定义元类与 pydantic v1 冲突导致 2 个收集错误），修正后才得到上面的结果；知识库起始指纹我一开始写到了 /tmp 根目录，随后移入 mktemp 目录。
- 需要主会话知晓的一处越界：核对两个未跟踪文档的行尾空白时，我用临时索引文件（GIT_INDEX_FILE 指向 mktemp 目录）执行了一次 git add。真实索引、HEAD 和工作树都没有变化，但这条命令把两个未被引用的 blob 对象写进了 .git/objects（mtime 21:27:40）。我没有去删它们（手工删对象或 git prune 都属于被禁止的破坏性操作）。它们不影响 git status、diff、范围指纹和 protected 快照，可由后续 gc 回收；如果认定这违反只读约束，可以把本报告作废重派。
- 生产库 tradeflow.db 的 mtime 是今天 20:49:06，与 var/db_backups 下同刻的 pre-test-signal-cleanup 备份对应，早于本复审开始（21:00:22），与本复审无关。

## 发现

第 1 轮三条第二级发现的处置逐条判定（这三条本轮都不再构成发现）：

- 第 1 轮 P2-2（列表路径注入裁决）：处置成立。api/services/tradeflow_service.py 相对 HEAD 只多了 1 行 import 和 1 行确认上下文入参；get_candidates（1287-1410）与 get_candidates_tiered（2771 起）都不再调用裁决构建。探针 C1（隔离库，2 条种子候选）：get_candidates 的 2 项里 0 项带裁决、0 项带研究快照键，计数替身 0 次调用；tiered 的 main 与 filtered 桶同样是 0；get_candidate_detail 调用 1 次并产出裁决。新回归 tests/test_score006_integration.py:336-396 用计数替身替换 build_stage_adjudication，同时断言调用数为 0 和输出无裁决，钉得住行为，断言不弱。前端只有 TradeFlowCandidateDrawer.tsx 第 175、286 行一处消费候选裁决，列表项已不带该字段，所以详情返回前和详情失败时面板都不渲染。
- 第 1 轮 P2-1（旧契约快照兼容破坏）：处置成立。只读核对真实目录：legacy/ 下恰好 14 个标的目录，每个 3 个文件；这 42 个文件与知识库 HEAD（81b0423）中原路径的 blob 逐一相同（42 一致，0 不一致，0 缺失）；原 14 个符号目录已不存在，603127.SH 与 603629.SH 各 3 个文件未动。目录 README 的 legacy/ 一节写明它存放“曾经发布、但已不满足当前评分契约的历史快照”，要求“文件只迁移、不改写”并把迁入原因写入 wiki/log.md；wiki/log.md 有对应追加条目。候选 loader 与基线 loader（HEAD 版本）对真实根目录的只读复核（不带 key）：14 个标的两边都是 NORMAL_NO_DATA，与声明一致。验收记录第 7 至 9、20、53、60 至 63 行与运行档案第 51、72 至 82 行的更正同真实目录、代码一致。
- 第 1 轮 P2-3（三项确认事实无生产者）：接受为已知缺口成立。api/main.py 第 3337、3598 两处自动分析调用确实不传 playbook_contract（只有手动入口第 6280 行传）；全仓只有消费方。缺源行为在两个生产入口都保守：候选详情恒为 observe/WAIT（探针 M2 六种取值全部 WAIT，散字段不被借用），自动报告形态也是 observe/WAIT（探针 M3a）。文档没有把缺口写成已解决：验收记录第 54、62 行和 SCORE-007 卡片都写明仍无生产者、不表示验收通过。
- 更早两条第一级发现的修复仍然成立：篡改 as_of 到未来或过去、改批准时间、改分数、改 schema_version，全部 FAILED，无快照、无回退（探针 L2a 至 L2e）；前版引用只剩 previous_snapshot_id、没有发布者注释时，已验证 delta（-12 和 0）与 direction=down 仍进入 API 摘要（既有用例与探针 L1）。带合法签名但 as_of 在未来、或批准晚于分析时间的快照按点时跳过（探针 L3a 至 L3c）。

核对通过、没有发现问题的对抗项：最新版被撤销时 FAILED 且不回退（L4a）；前版被撤销或 rubric 不同则 delta 留空、摘要不带 direction（L5、L18a）；正式快照与未签名旧文件并存时旧文件被忽略（L6）；key 过短、keyring 非法、key id 不匹配全部 FAILED 且输出里没有 key 或路径（L10）；已签名正文含 action、decision、action_label 等字段时 FAILED（L11）；重复 snapshot_id FAILED（L14）；STALE、FAILED、NORMAL_NO_DATA、LOW_CONFIDENCE、空分数、越界分数下研究卡都是空、动作只有 HOLD 或 WAIT（A4）；有效的 0 分保留为 0，账户上下文未知时隐藏名义分（A5、R1）；发布者自报 direction 不驱动 SCORE_DOWN，字符串、布尔、单键 delta 都不驱动（A3、A7）；旧投影回读不产生脏属性，非字典载荷保持空，未知枚举只做标记（R4）；候选详情在有 key 与无 key 时分别是 ok 与 failed（C2）；真实 603127 v02 的 JSON、HMAC、MD 与两份批准文件的 SHA-256 都和释放申请一致，sidecar 哈希、批准哈希绑定、时间窗、契约校验、撤销记录均成立，改动一个分数即破坏批准绑定。

本轮发现，全部为建议级：

[P3] tradingagents/dataflows/research_snapshot_integrity.py:42-49 — trusted key 这个前置条件在仓库内没有文档，验收记录也没有写明最终候选离开 key 时的表现：不带 key 的进程里，候选对真实 603127.SH 返回 FAILED / FORMAL_KEY_UNAVAILABLE（基线 HAS_DATA，93.0/40.87），对 603629.SH 同样失败（基线 LOW_CONFIDENCE）；变量名在仓库内只出现在完整性模块、tests/test_score006_integration.py 和第 1 轮复审报告里，.env.example 是 0 处；验收记录第 19 行“真实快照只读 smoke 通过、两路均为 HAS_DATA”没有注明这一点，而那次 smoke（10:54:23）早于 loader 的最后修改（15:34:32）。方向是 fail-closed，裁决动作不变，所以维持建议级不升级，但提交前后应当让用户知道。证据：基线与候选 loader 对真实根目录的只读对照输出（603127.SH 由 HAS_DATA 变 FAILED，603629.SH 由 LOW_CONFIDENCE 变 FAILED）；仓库范围检索 ZCODE_SNAPSHOT_HMAC（排除 .env 文件）只命中 3 个文件；线上进程是否配了 key 见“未覆盖”；verified

[P3] tradingagents/dataflows/research_score_snapshot.py:932-941 — _read_json_safe 只兜 ValueError 和 OSError，超深嵌套 JSON 触发的 RecursionError 会逃出 query_research_score_snapshot，违反它文档承诺的“永不因单个快照损坏抛异常”；上游的报告附件与候选富化都有 except Exception，结果是退成“缺失”而不是 FAILED，不构成 fail-open。证据：探针 L16，在符号目录放一个 20 万层嵌套的正式命名文件，loader 抛出 RecursionError: maximum recursion depth exceeded while decoding a JSON object；verified

[P3] tradingagents/dataflows/research_score_snapshot.py:1064-1067,1160-1185 — 符号目录里没有正式命名文件时，未签名的旧命名 JSON 仍按旧 loader 被消费：把一份正式正文去掉 5 个正式键、改名为 605589.SH.20260714.v02.json、分数改成 100/100，得到 HAS_DATA。真实目录迁移后已没有这类文件，而且只要目录里有正式快照旧文件就会被忽略（探针 L6）。属于 SCORE-001 既有设计。证据：探针 L7 输出 HAS_DATA，分数 100/100；verified

[P3] tradingagents/dataflows/research_snapshot_integrity.py:70-79 — 批准校验只核对正文内回执对正文的自洽哈希，不与 approval/ 目录交叉核对，持 key 者可以自批。真实目录里 approval/603629.SH.20260829.v01.approval.json 对应的是另一份草案（snapshot_id 是 603629.SH.draft.20260829.v03，snapshot_status 是 READY_FOR_USER_APPROVAL），与已发布正文不一致而 loader 不感知。该快照已撤销，带 key 时结果仍是 FAILED / FORMAL_REVOKED；603127 v02 的批准文件与正文完全一致。证据：只读探针对 603629 v01 输出 receipt identical to body=False，对 603127 v02 输出 True；verified

[P3] tradingagents/tradeflow/playbook_stage_mapper.py:639-644 与 api/services/stage_service_adapter.py:502-507 — 缺源行为的一个角落：报告手动入口在契约明确未持仓、时机与适配可用、否决结果为空时，三项确认事实缺失得到 trial/ENTER，且 stage_data_status 是 ok 而不是 frozen_unknown（只有原因码 CONFIRM_EVIDENCE_COUNT_UNKNOWN）；证据数显式为 0 同样是 trial/ENTER。这是 SCORE-005 与 005A 的既有设计，本候选没有改这些行，自动分析和候选两个生产入口都到不了。建议 SCORE-007 设计时知晓。证据：探针 M5 五种输入的裁决输出；verified

[P3] api/services/tradeflow_service.py:612-617 与 tests/test_score006_integration.py:382-389 — 列表注入删掉以后，批量函数 _enrich_candidates_with_stage_adjudication 仍然保留且没有任何调用方，重新接回一行就会复现第 1 轮那条列表问题；新回归只断言 get_candidates 的 candidates 桶，没有覆盖 get_candidates_tiered 以及 main、filtered 桶。证据：全仓检索该函数名只有定义处；探针 C1 显示三个列表当前都没有裁决；verified

[P3] docs/knowledge_reports/score006-release-request-2026-11-04.md:3-5,17 与 docs/reviews/SCORE-006-REREVIEW-2026-11-04.md:5,75 — 两个未跟踪的范围内文档共 6 行行尾空白（Markdown 双空格换行）。git diff --check 不覆盖未跟踪文件，暂存后 git diff --cached --check 会报这 6 行。另外验收记录第 8、61 行仍写“15 个标的”，实际是 14 个（第 9 行已更正）。证据：临时索引上的 git diff --cached --check 输出 6 条 trailing whitespace；verified

第 1 轮 8 条建议级逐条复核：没有一条需要升级。第 8 条（“仅一份正式快照”的措辞）已由 12-07 的更正关闭；其余 7 条仍然在，其中 trusted key 那条已并入上面第一条，下面列出其余各条：

[P3] api/services/report_service.py:1095-1105 — 第 1 轮建议第 1 条仍在：attach_persisted_stage_for_response 用 set_committed_value，会吞掉调用方未提交的裁决更新。两个调用点当前都没有未提交改动（create_report 提交并 refresh 之后才调用，GET 里的 finalize_orphan_report 先提交）。证据：api/services/report_service.py 第 1577 至 1590、1805 至 1828 行；探针 R4a 无脏属性；verified

[P3] api/services/report_service.py:1018 — 第 1 轮建议第 2 条仍在：载荷多了 score_cards 与 research_score_change，STAGE_ADJUDICATION_VERSION 仍是 1。证据：探针 R1 六种输入落库的 version 都是 1；verified

[P3] api/services/stage_service_adapter.py:525-526 — 第 1 轮建议第 4 条仍在：写进载荷的 delta 没有做正负 100 的校验，-130 原样出现在 research_score_change 里，只是不驱动 SCORE_DOWN。证据：探针 A1；verified

[P3] tradingagents/dataflows/research_score_snapshot.py:1115 — 第 1 轮建议第 5 条仍在：同日多版本的 as_of、created_at、批准时间完全相同时，选中哪个取决于目录枚举顺序；这种情况下 delta 留空。证据：探针 L15；verified

[P3] tests/test_score006_integration.py:307-316 — 第 1 轮建议第 6 条仍在，但对应行为我已补验无误：枚举失败用例仍用打桩。真实 chmod 000 下符号目录与嵌套子目录都是 FAILED / FORMAL_STORE_ENUMERATION_FAILED（探针 M1）；evidence_json 里的 confirmation_context 能穿过 get_candidate_detail（探针 M2，非法布尔值带出 CONFIRM_STATUS_INVALID，散字段不被借用）；下降 delta 在已持仓时是 risk/REDUCE，未持仓是 observe/WAIT（探针 A7、R1）。证据：隔离探针日志；verified

[P3] api/services/stage_service_adapter.py:227-230 — 第 1 轮建议第 7 条仍在：嵌套的空 confirmation_context 会遮蔽顶层事实，结果为未知，方向保守。证据：extract_confirmation_context 对 {"confirmation_context": {}, 其余三项为 2、True、True} 返回空字典；verified

## 未覆盖

- HMAC 验签本身：我的进程没有 trusted key。603127 v02 与 603629 v01 在带 key 时的 HAS_DATA 与 REVOKED 结论未确认；我只验证了不依赖 key 的部分（文件哈希、sidecar 哈希、批准哈希绑定、时间窗、契约校验、撤销记录）。
- 线上后端进程是否配置了 trusted key：未确认。我没有读 .env，也没有探测后端进程。
- 浏览器实测：抽屉在详情返回前、详情失败时的表现，是按代码路径、类型检查和 vitest 推定的。
- HTTP 层：本轮列表与详情两条路径只做到服务层（get_candidates、get_candidates_tiered、get_candidate_detail），没有再走 TestClient；响应模型里裁决字段的类型是 Dict[str, Any]，按代码阅读可以透传 score_cards 与 research_score_change。
- 自动分析链路的模型输出是否可能把同名键带进 result_data 顶层，从而成为事实上的确认事实来源：未验证，需要读提示词或跑真实分析，两者都不在允许范围内。
- SCORE-005D 黄金断言改成 score_cards 取自服务层：我只核对了它没有弱化既有黄金键的比对，没有逐个场景另行审定四卡数值（SCORE-006 集成用例钉住了一组显式值）。
- 真实回放的证据门禁（第二份可消费正式快照、同日候选行、账户权限与预算、完整市场否决输入）：不属于本次判定范围。
- 范围外的文件没有评价，包括 docs/TASKS.md、docs/DEVLOG.md 等；只为核对陈述读了 SCORE-007 卡片的两处行号与描述。
- 范围外观察一条，不计入本候选：SCORE-005A 的状态汇总会把带 CONFIRM_EVIDENCE_COUNT_INVALID 的 observe/WAIT 也标成 ok。