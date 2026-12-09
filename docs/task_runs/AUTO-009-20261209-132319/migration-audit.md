# AUTO-009 真实池迁移逐卡审计（`task_dependency_resolver.py migrate` 只读输出，2026-12-09 19:20，迁移前）

规则纯按状态前缀、不含词表；已有字段不改；proposed / in_progress / unknown / 有诊断 / 重复 ID 列未决。人工逐卡处理见同目录 hand-edits-before-migration.patch。

| task | status prefix(kind) | action | human_gate | basis | status line (<=80 chars) |
|---|---|---|---|---|---|
| AUTO-008 | done(done) | write | false | explicit_done_prefix | done — commit `0901b91` |
| FUND-004B-R1 | done(done) | write | false | explicit_done_prefix | done — 2026-07-23 人工复核通过 |
| FUND-004A-R1 | done(done) | write | false | explicit_done_prefix | done — implementation `fe0edf9`; review parser false-negative manually closed 20 |
| FUND-005A-R1 | done(done) | write | false | explicit_done_prefix | done -- commit fd2f465 |
| SCORE-001B-R1 | done(done) | write | false | explicit_done_prefix | done — `f344b20` |
| SCORE-002-R1 | done(done) | write | false | explicit_done_prefix | done — `82fd146` |
| SCORE-003-R1 | done(done) | write | false | explicit_done_prefix | done — `82fd146` |
| C-003-R1 | done(done) | write | false | explicit_done_prefix | done — `7cadd35` |
| C-007-R1 | done(done) | write | false | explicit_done_prefix | done — `dcaa81d` |
| M-010-R1 | done(done) | write | false | explicit_done_prefix | done — `d0ecfd2` |
| B-004-R1 | done(done) | write | false | explicit_done_prefix | done — `d0ecfd2` |
| FUND-006A-R1 | done(done) | write | false | explicit_done_prefix | done — 第三轮人工收口；52 项专项与 122 项 smoke 通过；Codex review 无 correctness finding |
| FUND-007A-R1 | done(done) | write | false | explicit_done_prefix | done — 17/17 benchmark cases、22 项专项、208 项 FUND 回归与 122 项 smoke 通过；Codex review 无 |
| F-001-R1 | done(done) | write | false | explicit_done_prefix | done — 200 项专项、96 项语义回归与 122 项 smoke 通过；人工 Codex review 无 correctness finding |
| PLAYBOOK-002-R1 | done(done) | write | false | explicit_done_prefix | done — 130 项专项与 517 项相关回归通过；Codex review 无 correctness finding |
| SCORE-001-R1 | done(done) | write | false | explicit_done_prefix | done — 可达实现提交、旧 run 状态和独立 R1 运行档案已校准；94 tests passed，第 6 轮最终复审通过 |
| SCORE-001C-R1 | done(done) | write | false | explicit_done_prefix | done — 非有限分数、非法 `source_entity/dimension_tags` 与混合 schema 均被拒绝；主/次工作树真实回放通过 |
| B-001-R1 | done(done) | write | false | explicit_done_prefix | done — MiMo scope、旧 key fallback/清除、旧 OpenAI preset 与后端运行时迁移已完成；252 项组合回归、6 项前端测 |
| TA-TUSHARE-2000-001A | done(done) | write | false | explicit_done_prefix | done — 真实运行档案与脱敏矩阵见 `docs/task_runs/TA-TUSHARE-2000-001A-20260816-041709/`；24/24 |
| TA-TUSHARE-2000-001B | done(done) | write | false | explicit_done_prefix | done — 八态契约 `tradingagents/dataflows/tushare_query_contract.py` + provider 全查询路由 |
| TA-TUSHARE-2000-001C | done(done) | write | false | explicit_done_prefix | done — `tushare_research_evidence` 九端点证据包 + 只读导出脚本（显式 output、拒绝覆盖、NO_KEY fail cl |
| TA-TUSHARE-2000-001D | done(done) | write | false | explicit_done_prefix | done — `tushare_governance_events` 八端点治理包 + 只读导出脚本（无默认目标、拒绝覆盖、知识库/海瑞目录 denylist、 |
| TA-TUSHARE-2000-001E | done(done) | write | false | explicit_done_prefix | done — 限流有界退避（仅 RATE_LIMITED 重试、单次封顶、attempts/retry_reason 入审计）、可审计缓存（wall time/ |
| TA-TUSHARE-2000-001A-R1 | done(done) | write | false | explicit_done_prefix | done — `3812306`（含 R1A/R1B 两轮追加修复：R1A 关闭终审 2×P1+1×P2，R1B 关闭 round2 1×P1 dotenv 插 |
| B-002-R2 | done(done) | write | false | explicit_done_prefix | done — `7f1890d`（round2 两项 P2 + round3 追加 1×P2/1×P3 全部关闭：显式 `system_diagnostics_ |
| CONFIG-DS-SCHEDULE-R1 | done(done) | write | false | explicit_done_prefix | done — 2026-08-19 解除 blocked：Codex 额度恢复，round7 两个 P2（盘中覆盖缺 09:30 开盘下界、配额口径不一致）已关 |
| UPSTREAM-081-001 | done(done) | write | false | explicit_done_prefix | done — round4 review 修复通过（2×P1：有界队列+超时 cancel、forced LHB 预算内终止），Codex 沙箱无法跑测试，主控 |
| UPSTREAM-081-002 | done(done) | write | false | explicit_done_prefix | done — r1 review FAIL(1P1)→修复→r2 实质通过，离线测试主控直审补位；code f0f3814；review 链见 docs/rev |
| UPSTREAM-081-003 | done(done) | write | false | explicit_done_prefix | done — commit 515d80a；round1 TypeError 误分类已还原，最终零移植审计与 66+87 测试证据见 2026-09-09 DE |
| UPSTREAM-081-004 | done(done) | write | false | explicit_done_prefix | done（2026-09-09 19:00 cron 自动派发，OpenCode 适配实现，主控独立复核测试/构建/diff 通过，commit dafe285 |
| UPSTREAM-081-005 | blocked-human(blocked_human) | write | true | explicit_blocked_human_prefix | blocked-human — NEEDS_HUMAN（需要用户确认是否已有 Investoday API Key 及授权用途） |
| UPSTREAM-1208-001 | done(done) | write | false | explicit_done_prefix | done — 2026-12-08 21:48 领取（基线 HEAD `38b9f80`，运行档案 `docs/task_runs/UPSTREAM-1208- |
| UPSTREAM-1208-002 | done(done) | write | false | explicit_done_prefix | done — 2026-12-08 23:27 领取，2026-12-09 完成（运行档案 `docs/task_runs/UPSTREAM-1208-002- |
| UPSTREAM-1208-003 | ready(ready) | write | false | explicit_ready_prefix | ready — 2026-12-08 用户指示布置（上游对照调查交接）。 |
| UPSTREAM-1208-004 | ready(ready) | write | false | explicit_ready_prefix | ready — 2026-12-08 用户指示布置（上游对照调查交接）。 |
| UPSTREAM-1208-005 | ready(ready) | write | false | explicit_ready_prefix | ready — 2026-12-08 用户指示布置（上游对照调查交接）。 |
| UPSTREAM-1208-006 | blocked-human(blocked_human) | write | true | explicit_blocked_human_prefix | blocked-human — NEEDS_HUMAN：待用户在“直接删除死代码与空的记忆读取”和“由 `UPSTREAM-1208-007` 的逐笔决策日志取 |
| UPSTREAM-1208-007 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-008 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-009 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-010 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-011 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-012 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-013 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready，其中“是否恢复 V4 Pro 可选”需要用户决定（主会话 202 |
| UPSTREAM-1208-014 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-015 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
| UPSTREAM-1208-016 | blocked-human(blocked_human) | write | true | explicit_blocked_human_prefix | blocked-human — NEEDS_HUMAN：需要用户先定访问控制口径——保持“只监听本机”的信任模型，还是给未鉴权路由补登录或 Token 校验；回 |
| B-002-R1 | blocked-human(blocked_human) | write | true | explicit_blocked_human_prefix | blocked-human — NEEDS_HUMAN, superseded by completed `B-002-R2`; original archiv |
| B-003-R1 | done(done) | write | false | explicit_done_prefix | done — Codex 独立 review PASS（2026-09-15）；隔离工作树复跑飞书专项、API smoke 与运行层契约共 215 passed |
| C-001-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、定向测试 112 passed；Codex review PASS（2026-09-12 统一复审放行）（运行档案 `docs/tas |
| C-005-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、验收 109→113 passed；统一 review 修复轮 1 完成（2×P2），Codex review PASS（2026-0 |
| C-006-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、验收测试 79 passed；Codex review PASS（2026-09-12 统一复审放行）（运行档案 `docs/task |
| HY-009-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、验收测试 44 passed；Codex review PASS（2026-09-12 统一复审放行）（运行档案 `docs/task |
| M-009-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、vitest 5 passed + build 通过 + 离线 mock 双视口截图；Codex review PASS（2026-0 |
| UI-014-R1 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、vitest 17+3 项（全量 160）+ build 通过 + 双视口截图；统一 review 修复轮 1 完成（P1 卡加载中） |
| F-001 | done(done) | write | false | explicit_done_prefix | done -- commit 4e4088b |
| SCORE-001 | done(done) | write | false | explicit_done_prefix | done -- commit c6f6ea7 |
| B-001 | done(done) | write | false | explicit_done_prefix | done -- commit 6525f29 |
| C-001 | done(done) | write | false | explicit_done_prefix | done -- commit af909d4 |
| C-003 | done(done) | write | false | explicit_done_prefix | done -- commit 7f74755 |
| C-004 | done(done) | write | false | explicit_done_prefix | done -- commit abb151c |
| C-005 | done(done) | write | false | explicit_done_prefix | done -- commit 38e3261 |
| C-006 | done(done) | write | false | explicit_done_prefix | done -- commit f015ac6 |
| C-007 | done(done) | write | false | explicit_done_prefix | done -- commit 1616543 |
| C-008 | done(done) | write | false | explicit_done_prefix | done — C-008-20260723-042548 |
| B-002 | done(done) | write | false | explicit_done_prefix | done -- commit 5ab6750 |
| B-003 | done(done) | write | false | explicit_done_prefix | done -- commit 3d0c2cb |
| B-004 | done(done) | write | false | explicit_done_prefix | done -- commit fc864bb |
| HY-009 | done(done) | write | false | explicit_done_prefix | done -- commit c23e891 |
| UI-014 | done(done) | write | false | explicit_done_prefix | done -- commit a959761 |
| TRACK-001 | done(done) | write | false | explicit_done_prefix | done — commit 2ef6c37 |
| TRACK-002 | done(done) | write | false | explicit_done_prefix | done — commit fd0d511 |
| TRACK-003 | done(done) | write | false | explicit_done_prefix | done ✓（commit d80aa66） |
| IC-TA-001 | done(done) | write | false | explicit_done_prefix | done -- commit bc5b7d3 |
| TRACK-004 | done(done) | write | false | explicit_done_prefix | done -- commit 88dfc76 |
| TRACK-005 | done(done) | write | false | explicit_done_prefix | done -- commit 9090e24 |
| TRACK-006 | done(done) | write | false | explicit_done_prefix | done -- commit 5aa512d |
| TRACK-NOTIFY-001 | done(done) | write | false | explicit_done_prefix | done — TRACK-NOTIFY-001-20260623-122700 |
| TRACK-007 | done(done) | write | false | explicit_done_prefix | done ✓，依赖 TRACK-003 ✓, TRACK-004 ✓, TRACK-005 ✓ |
| PLAYBOOK-001 | done(done) | write | false | explicit_done_prefix | done — API 读写闭环已补，Codex review PASS（无 P0/P1/P2 correctness findings） |
| PLAYBOOK-002 | blocked-human(blocked_human) | write | true | explicit_blocked_human_prefix | blocked-human — 2026-09-13 用户已解除战略暂停，但任务卡要求的“至少一次真实交易日回放”尚无可核验证据；确认后可人工释放 |
| PLAYBOOK-003 | blocked-auto(blocked_auto) | write | false | explicit_blocked_auto_prefix | blocked-auto — 等 PLAYBOOK-001/PLAYBOOK-002 完成 |
| PLAYBOOK-004 | blocked-auto(blocked_auto) | write | false | explicit_blocked_auto_prefix | blocked-auto — 等 PLAYBOOK-002/PLAYBOOK-003 完成 |
| PLAYBOOK-005 | blocked-auto(blocked_auto) | write | false | explicit_blocked_auto_prefix | blocked-auto — 等 PLAYBOOK-001/PLAYBOOK-004 完成 |
| PLAYBOOK-006 | blocked-auto(blocked_auto) | write | false | explicit_blocked_auto_prefix | blocked-auto — 等 PLAYBOOK-004/PLAYBOOK-005 完成 |
| PERF-001 | done(done) | write | false | explicit_done_prefix | done -- commit ca08846 |
| PERF-002 | done(done) | write | false | explicit_done_prefix | done -- commit 20ff126 |
| PERF-003 | done(done) | write | false | explicit_done_prefix | done — commit 059fc21 |
| PERF-004 | done(done) | write | false | explicit_done_prefix | done — PERF-004-20260604 |
| TF-P0-001 | done(done) | write | false | explicit_done_prefix | done -- commit 26bf33a |
| TA-UI-001 | done(done) | write | false | explicit_done_prefix | done -- commit 35b90f5 |
| TF-P0-002 | done(done) | write | false | explicit_done_prefix | done -- commit 327a7c7 |
| TF-P0-003 | done(done) | write | false | explicit_done_prefix | done -- commit 61564c0 |
| TF-DATE-001 | done(done) | write | false | explicit_done_prefix | done -- commit a200103 |
| TF-OBS-001 | done(done) | write | false | explicit_done_prefix | done -- commit f8db3de |
| DATA-P0-603629 | done(done) | write | false | explicit_done_prefix | done -- commit a6d4802 |
| DATA-P0-FUND-ROUTE | done(done) | write | false | explicit_done_prefix | done — commit c0bc042 |
| DATA-P1-LHB-FUND-DECOUPLE | done(done) | write | false | explicit_done_prefix | done -- commit b298cf5 |
| DATA-P1-ASTOCK-LIVE-SMOKE | done(done) | write | false | explicit_done_prefix | done -- commit 7e0a5a0 |
| DATA-P1-SOURCE-GAP-AUDIT | done(done) | write | false | explicit_done_prefix | done — commit 9be871f |
| DATA-001 | done(done) | write | false | explicit_done_prefix | done -- commit 9821932 |
| DATA-002 | done(done) | write | false | explicit_done_prefix | done -- commit 3e5f716 |
| DATA-003 | done(done) | write | false | explicit_done_prefix | done -- commit 27b8635 |
| DATA-004 | done(done) | write | false | explicit_done_prefix | done -- commit pending |
| DATA-005 | done(done) | write | false | explicit_done_prefix | done -- commit 9400f32 |
| DATA-006 | done(done) | write | false | explicit_done_prefix | done -- commit 82da247 |
| DATA-007 | done(done) | write | false | explicit_done_prefix | done -- commit a9ab775 |
| DATA-008 | done(done) | write | false | explicit_done_prefix | done -- commit 421389f |
| DATA-009 | done(done) | write | false | explicit_done_prefix | done -- commit 8216b22 |
| DATA-010 | done(done) | write | false | explicit_done_prefix | done -- commit b4b7313 |
| DATA-011 | done(done) | write | false | explicit_done_prefix | done — commit 1f86ad1 |
| DATA-012 | done(done) | write | false | explicit_done_prefix | done — commit 3a8351f + 4d9ae52（由 DATA-012A 收口完成） |
| DATA-012A | done(done) | write | false | explicit_done_prefix | done — commit 3a8351f + 4d9ae52 |
| DATA-013 | done(done) | write | false | explicit_done_prefix | done -- commit 9b05a2b |
| DATA-014 | done(done) | write | false | explicit_done_prefix | done -- commit ed3fc04 |
| DATA-015 | done(done) | write | false | explicit_done_prefix | done -- commit 4bb21cf |
| DATA-016 | done(done) | write | false | explicit_done_prefix | done -- commit ea85f4c |
| H-001 | done(done) | write | false | explicit_done_prefix | done -- commit 4daa738 |
| H-002 | done(done) | write | false | explicit_done_prefix | done -- commit ed0ffce |
| H-003 | done(done) | write | false | explicit_done_prefix | done -- commit 9284a27 |
| H-004 | done(done) | write | false | explicit_done_prefix | done -- commit 9daef3a |
| H-005 | done(done) | write | false | explicit_done_prefix | done -- commit 7e2cb39 |
| H-006 | done(done) | write | false | explicit_done_prefix | done -- commit 6424a5b |
| H-007 | done(done) | write | false | explicit_done_prefix | done -- commit 3eca229 |
| H-008 | done(done) | write | false | explicit_done_prefix | done -- commit 8dbea20 |
| H-009 | done(done) | write | false | explicit_done_prefix | done — commit bd17235 |
| H-010 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit 850205e） |
| H-011 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit 1e4b3ef） |
| S-001 | done(done) | write | false | explicit_done_prefix | done — commit a4d06d4 + cf7d928 |
| S-002 | done(done) | write | false | explicit_done_prefix | done — commit 9825e22 |
| S-003 | done(done) | write | false | explicit_done_prefix | done — commit a95c3d7 |
| S-004 | done(done) | write | false | explicit_done_prefix | done — commit c92e626 |
| S-005 | done(done) | write | false | explicit_done_prefix | done — commit b503d63 |
| S-006 | done(done) | write | false | explicit_done_prefix | done — commit e876172 |
| S-007 | done(done) | write | false | explicit_done_prefix | done — commit c1c6a83 |
| S-008 | done(done) | write | false | explicit_done_prefix | done — commit d2875cd |
| S-009 | done(done) | write | false | explicit_done_prefix | done — commit 64cc74f |
| INF-001 | done(done) | write | false | explicit_done_prefix | done — commit 54a8292 |
| M-002 | done(done) | write | false | explicit_done_prefix | done — commit 6a95046 |
| M-003 | done(done) | write | false | explicit_done_prefix | done — commit 5af9ff2 |
| M-004 | done(done) | write | false | explicit_done_prefix | done — commit bab3d5c |
| M-005 | done(done) | write | false | explicit_done_prefix | done — commit 10ce312 |
| M-006 | done(done) | write | false | explicit_done_prefix | done — commit a22e4f2 |
| M-007 | done(done) | write | false | explicit_done_prefix | done — commit 6c5b23a |
| M-011 | done(done) | write | false | explicit_done_prefix | done — commit 9bb3dd8 |
| M-008 | done(done) | write | false | explicit_done_prefix | done — commit 4876cc8 |
| M-009 | done(done) | write | false | explicit_done_prefix | done — 状态去重：候选/观察前端已由 UI-002~UI-006 落地，观察池独立数据源由 M-009-R1（740da13，2026-09-12 Cod |
| M-010 | done(done) | write | false | explicit_done_prefix | done — commit 52cadc2；安全与异步测试由 M-010-R1（d0ecfd2）补修完成，不重复开发 |
| M-012 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit b256707） |
| M-013 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit 589e373） |
| UI-001 | done(done) | write | false | explicit_done_prefix | done — commit e6d3269 |
| UI-002 | done(done) | write | false | explicit_done_prefix | done — commit edf69d9 |
| UI-003 | done(done) | write | false | explicit_done_prefix | done — commit 9ee6aea |
| UI-004 | done(done) | write | false | explicit_done_prefix | done — commit fa75389 |
| UI-005 | done(done) | write | false | explicit_done_prefix | done — commit 401fb7c |
| UI-006 | done(done) | write | false | explicit_done_prefix | done — commit 52d5f5e |
| UI-007 | done(done) | write | false | explicit_done_prefix | done |
| UI-008 | done(done) | write | false | explicit_done_prefix | done — commit b1fcc68 |
| UI-009 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit 5523480） |
| UI-010 | done(done) | write | false | explicit_done_prefix | done（2026-06-08，commit c21b8b0 + 056a072） |
| AUTO-001 | done(done) | write | false | explicit_done_prefix | done |
| Q-001 | done(done) | write | false | explicit_done_prefix | done — 当前巡检提交 |
| R-001 | done(done) | write | false | explicit_done_prefix | done |
| AUTO-002 | done(done) | write | false | explicit_done_prefix | done |
| G-009 | done(done) | write | false | explicit_done_prefix | done |
| G-010 | done(done) | write | false | explicit_done_prefix | done |
| V-001 | done(done) | write | false | explicit_done_prefix | done — commit f97c6f6；2026-07-06 范围补审通过 |
| V-002 | done(done) | write | false | explicit_done_prefix | done — commit ba62fc2 |
| V-003 | done(done) | write | false | explicit_done_prefix | done — commit 92a3873 |
| V-004 | done(done) | write | false | explicit_done_prefix | done -- commit fd6e1c3 |
| V-005 | done(done) | write | false | explicit_done_prefix | done（2026-06-07，commit 3997254） |
| N-001 | done(done) | write | false | explicit_done_prefix | done — commit 3b232a3 |
| N-002 | done(done) | write | false | explicit_done_prefix | done — commit a0770bb |
| N-003 | done(done) | write | false | explicit_done_prefix | done — commit dd63bca |
| N-004 | done(done) | write | false | explicit_done_prefix | done — commit 7fb535f |
| N-005 | done(done) | write | false | explicit_done_prefix | done — commit 4ec69ec / dd717ca |
| DECISION-001 | done(done) | write | false | explicit_done_prefix | done — commit dee415c |
| DECISION-002 | done(done) | write | false | explicit_done_prefix | done |
| DECISION-003 | done(done) | write | false | explicit_done_prefix | done — commit 61a09a7 |
| DECISION-004 | done(done) | write | false | explicit_done_prefix | done — commit f73f4d5，依赖 DECISION-001 ✓ |
| TF-QUALITY-001 | done(done) | write | false | explicit_done_prefix | done — commit 5f304db；NEEDS_HUMAN 已由 TF-QUALITY-001A 与 DATA-COVERAGE-001 拆分闭环 |
| TF-QUALITY-001A | done(done) | write | false | explicit_done_prefix | done — 后续任务已闭环 |
| TF-QUALITY-002 | done(done) | write | false | explicit_done_prefix | done |
| TF-OBS-002 | done(done) | write | false | explicit_done_prefix | done -- commit 8ede481 |
| TF-REVIEW-002 | done(done) | write | false | explicit_done_prefix | done -- commit 19b879b |
| TF-UI-011 | done(done) | write | false | explicit_done_prefix | done -- commit 52680d9 |
| DATA-017 | done(done) | write | false | explicit_done_prefix | done -- commit 653ec9b |
| V-006 | done(done) | write | false | explicit_done_prefix | done -- commit a1d2a89 |
| DATA-COVERAGE-001 | done(done) | write | false | explicit_done_prefix | done — Codex 修复，待提交 |
| CODEGRAPH-002 | done(done) | write | false | explicit_done_prefix | done -- commit f54a45e |
| TF-QUALITY-003 | done(done) | write | false | explicit_done_prefix | done -- commit ab3cb1f |
| TF-PAPER-001 | done(done) | write | false | explicit_done_prefix | done -- commit b5e7b18 |
| H-012 | done(done) | write | false | explicit_done_prefix | done -- commit 2ceb56a |
| DATA-018 | done(done) | write | false | explicit_done_prefix | done -- commit 98725b2 |
| UI-012 | done(done) | write | false | explicit_done_prefix | done -- commit af33ece |
| V-007 | done(done) | write | false | explicit_done_prefix | done -- commit 9ceedbf |
| TF-API-013 | done(done) | write | false | explicit_done_prefix | done — `fce3141` fix(tradeflow): close API response contract gaps；`289a392` docs |
| TF-QUALITY-004 | done(done) | write | false | explicit_done_prefix | done — 2026-06-16 OpenCode 执行，5842 passed/0 failed，4 条校准规则上线。 |
| TF-RISK-001 | done(done) | write | false | explicit_done_prefix | done — 2026-06-16 OpenCode 执行，57+24 passed/0 failed。 |
| TF-OBS-003 | done(done) | write | false | explicit_done_prefix | done -- commit fcce883 |
| TF-REVIEW-003 | done(done) | write | false | explicit_done_prefix | done -- commit 738baa2 |
| DATA-019 | done(done) | write | false | explicit_done_prefix | done -- commit 58b5cd2 |
| H-013 | done(done) | write | false | explicit_done_prefix | done -- commit b1fe17d |
| DATA-019A | done(done) | write | false | explicit_done_prefix | done — skipped-only 不再误报 ALL GREEN；targeted tests 与前端 build 通过。 |
| H-013A | done(done) | write | false | explicit_done_prefix | done — 日期 fallback、unique_candidates、前端 symbol 跳转已修复；targeted tests 与前端 build 通过 |
| V-008 | done(done) | write | false | explicit_done_prefix | done — 55 passed；TradeFlow 回归 676 passed，5 个 pre-existing 周日非交易日失败与本任务无关。 |
| TF-UX-001 | done(done) | write | false | explicit_done_prefix | done — OpenCode 2026-06-22（commit `5edaff2`，运行档案 `docs/task_runs/TF-UX-001-20260 |
| DATA-020 | done(done) | write | false | explicit_done_prefix | done — DATA-020-20260624-111210 |
| TF-REVIEW-004 | done(done) | write | false | explicit_done_prefix | done -- commit da55c62 |
| H-014 | done(done) | write | false | explicit_done_prefix | done -- commit 13c257d |
| V-009 | done(done) | write | false | explicit_done_prefix | done -- commit 4610bd9 |
| TF-OBS-004 | done(done) | write | false | explicit_done_prefix | done — TF-OBS-004-20260624-124926（36 tests passed + 302 observe 回归 + 211 API/账本回 |
| DATA-021 | done(done) | write | false | explicit_done_prefix | done — Codex 接管完成，commit 待提交 |
| H-015 | done(done) | write | false | explicit_done_prefix | done — Codex 直接开发，commit 待提交 |
| PERF-005 | done(done) | write | false | explicit_done_prefix | done -- commit 10a3626 |
| HK-001 | done(done) | write | false | explicit_done_prefix | done — commit 2326a3d + a9fd09a |
| TF-PERSIST-001 | done(done) | write | false | explicit_done_prefix | done — commit 0016a92 + 2257f32 |
| AUTO-003 | done(done) | write | false | explicit_done_prefix | done -- commit 62f0d46 |
| REPORT-UX-001 | done(done) | write | false | explicit_done_prefix | done -- commit b0f4c9c |
| IC-TA-002 | done(done) | write | false | explicit_done_prefix | done -- commit 257b14a |
| V-010 | done(done) | write | false | explicit_done_prefix | done -- commit cd6e73b |
| NOTIFY-002 | done(done) | write | false | explicit_done_prefix | done -- commit 67d056d |
| DATA-022 | done(done) | write | false | explicit_done_prefix | done -- commit 163e04e |
| TF-OBS-005 | done(done) | write | false | explicit_done_prefix | done -- commit 698d0ef |
| TRACK-008 | done(done) | write | false | explicit_done_prefix | done -- commit 002da18 |
| REPORT-UX-002 | done(done) | write | false | explicit_done_prefix | done -- commit eecfe9f |
| H-016 | done(done) | write | false | explicit_done_prefix | done -- commit cb8b2ec |
| IC-TA-003 | done(done) | write | false | explicit_done_prefix | done -- commit a1896ad |
| TF-REVIEW-005 | done(done) | write | false | explicit_done_prefix | done -- commit d1d90e0 |
| UI-013 | done(done) | write | false | explicit_done_prefix | done -- commit 1901fe2 |
| DATA-023 | done(done) | write | false | explicit_done_prefix | done -- commit defb365 |
| PERF-006 | done(done) | write | false | explicit_done_prefix | done -- commit 6dbdf55 |
| V-011 | done(done) | write | false | explicit_done_prefix | done -- commit 6f585c3 |
| NOTIFY-003 | done(done) | write | false | explicit_done_prefix | done -- commit 4aa806c |
| TRACK-009 | done(done) | write | false | explicit_done_prefix | done -- commit 09864cc |
| TRACK-010 | done(done) | write | false | explicit_done_prefix | done -- commit 41d6989 |
| TF-QUALITY-005 | done(done) | write | false | explicit_done_prefix | done -- commit ed75000 |
| H-017 | done(done) | write | false | explicit_done_prefix | done -- commit dafab39 |
| DATA-024 | done(done) | write | false | explicit_done_prefix | done -- commit bfc6d3e |
| REPORT-UX-003 | done(done) | write | false | explicit_done_prefix | done -- commit 81511d1 |
| TF-OBS-006 | done(done) | write | false | explicit_done_prefix | done -- commit 70c289f |
| IC-TA-004 | done(done) | write | false | explicit_done_prefix | done -- commit 4473a4d |
| V-012 | done(done) | write | false | explicit_done_prefix | done -- commit 5e494c7 |
| AUTO-004 | done(done) | write | false | explicit_done_prefix | done -- commit 6b9e8b5 |
| KB-001 | done(done) | write | false | explicit_done_prefix | done -- commit 97e997f |
| KB-002 | done(done) | write | false | explicit_done_prefix | done -- commit f5bbb9d |
| KB-003 | done(done) | write | false | explicit_done_prefix | done -- commit 01d751c |
| KB-004 | done(done) | write | false | explicit_done_prefix | done — commit 1b94c70；claimed KB-004-20260704-020304，Codex review 补修完成 |
| KB-005 | done(done) | write | false | explicit_done_prefix | done -- commit ca3a477 |
| KB-006 | done(done) | write | false | explicit_done_prefix | done — commit 96970d8；2026-07-06 范围补审通过并完成 P2 补修 |
| KB-007 | done(done) | write | false | explicit_done_prefix | done -- commit 398917b |
| KB-008 | done(done) | write | false | explicit_done_prefix | done -- commit 5be0f52 |
| DATA-025 | done(done) | write | false | explicit_done_prefix | done -- commit a50e45c |
| KB-009 | done(done) | write | false | explicit_done_prefix | done -- commit 029d625 |
| KB-010 | done(done) | write | false | explicit_done_prefix | done — commit f97c6f6；2026-07-06 范围补审通过并完成 P2 补修 |
| KB-011 | done(done) | write | false | explicit_done_prefix | done — commit e75eef4；2026-07-06 范围补审通过 |
| DATA-026 | done(done) | write | false | explicit_done_prefix | done — commit dfc4460；2026-07-06 范围补审通过并完成 P2 补修 |
| AUTO-005 | done(done) | write | false | explicit_done_prefix | done -- commit 553366b |
| REPORT-UX-004 | done(done) | write | false | explicit_done_prefix | done — commit c0de17e；2026-07-06 范围补审通过 |
| TF-KB-001 | done(done) | write | false | explicit_done_prefix | done — commit 2ae32df；2026-07-06 范围补审通过 |
| KB-012 | done(done) | write | false | explicit_done_prefix | done — commit 53cebbc；2026-07-06 范围补审通过 |
| V-013 | done(done) | write | false | explicit_done_prefix | done — commit 72c20de；2026-07-06 范围补审通过 |
| HY-001 | done(done) | write | false | explicit_done_prefix | done -- commit 58c23f8 |
| HY-002 | done(done) | write | false | explicit_done_prefix | done -- commit 9b84bf1 |
| HY-003 | done(done) | write | false | explicit_done_prefix | done -- commit 678b234 |
| HY-004 | done(done) | write | false | explicit_done_prefix | done -- commit 87ebda2 |
| HY-005 | done(done) | write | false | explicit_done_prefix | done -- commit b5db468 |
| HY-006 | done(done) | write | false | explicit_done_prefix | done -- commit 2225e51 |
| HY-007 | done(done) | write | false | explicit_done_prefix | done — base commit `5463b16`；24 小时去重、冲突降级与混合 fresh/conflict 补修已通过最终 Codex review |
| HY-008 | done(done) | write | false | explicit_done_prefix | done — HY-008-20260713-190756，24 tests passed |
| AUTO-006 | done(done) | write | false | explicit_done_prefix | done -- commit f06793e |
| KB-013 | done(done) | write | false | explicit_done_prefix | done [PASS_UNREVIEWED] |
| KB-014 | done(done) | write | false | explicit_done_prefix | done — Codex review 补修完成，91 KB-014 tests + 581 KB 组合回归通过 |
| DATA-027 | done(done) | write | false | explicit_done_prefix | done — commit 559e95b + 4e7f5d3；Codex review 通过，103 tests passed |
| REPORT-UX-005 | done(done) | write | false | explicit_done_prefix | done -- commit 4c91d02 |
| KB-015 | done(done) | write | false | explicit_done_prefix | done -- commit d3ecc0f |
| KB-016 | done(done) | write | false | explicit_done_prefix | done -- commit 7e1c6af |
| KB-017 | done(done) | write | false | explicit_done_prefix | done -- commit 0f8789b |
| KB-018 | done(done) | write | false | explicit_done_prefix | done -- commit 0879941 |
| V-014 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、只读 smoke exit 0（日报 `docs/knowledge_reports/research_mainline_accept |
| KB-019 | done(done) | write | false | explicit_done_prefix | done — commit 1273118（67 tests passed，ZCode dry-run 验证幂等，真实知识库 total=327/new=9/d |
| KB-020 | done(done) | write | false | explicit_done_prefix | done -- commit 77c8921 |
| HY-010 | done(done) | write | false | explicit_done_prefix | done -- commit 1b1b639 |
| V-015 | done(done) | write | false | explicit_done_prefix | done — 代码已提交、fixture e2e 10 passed + 真实 smoke PASS；修复轮 1+2 完成（P1 空库误判 + P1 结构化失败 |
| AUTO-007 | done(done) | write | false | explicit_done_prefix | done — 依赖领取、自动解锁、dry-run 与显式状态优先级均已闭环；最终补修 `623f45c` |
| REPORT-UX-006 | done(done) | write | false | explicit_done_prefix | done -- commit b4fa3bc |
| HY-011 | done(done) | write | false | explicit_done_prefix | done — 超时半成品已人工收口；366 项定向/回归测试通过，真实知识库 115 页只读 smoke 无 HYM 误报且前后哈希一致，独立 Codex re |
| FUND-001 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-002 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-003 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-004 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-005 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-006 | done(done) | write | false | explicit_done_prefix | done — 本轮直接开发，待专项 Codex review/提交 |
| FUND-001A | done(done) | write | false | explicit_done_prefix | done — 真实巨潮宽表、主源全失败 fallback、跨源冲突截断、占位符容错和字段优先级均已通过对抗复审 |
| FUND-003A | done(done) | write | false | explicit_done_prefix | done — `aac9add` + `f5fc13f`，由 FUND-003A-B commit `2d98abc` 完成复审收口 |
| FUND-003A-B | done(done) | write | false | explicit_done_prefix | done — commit `2d98abc`；72 项专项、271 项聚焦回归通过，Codex review 无 P0/P1/P2 correctness f |
| FUND-004B | done(done) | write | false | explicit_done_prefix | done -- commit 33fa819 |
| FUND-004A | done(done) | write | false | explicit_done_prefix | done -- commit d250dd8 |
| FUND-005A | done(done) | write | false | explicit_done_prefix | done -- commit fad65d9 |
| FUND-006A | done(done) | write | false | explicit_done_prefix | done -- commit 3655339 |
| FUND-007A | done(done) | write | false | explicit_done_prefix | done -- commit 208bd4f |
| SCORE-001B | done(done) | write | false | explicit_done_prefix | done -- commit f366724 |
| SCORE-002 | done(done) | write | false | explicit_done_prefix | done -- commit 594d742 |
| SCORE-003 | done(done) | write | false | explicit_done_prefix | done -- commit cd6bb36 |
| SCORE-004 | done(done) | write | false | explicit_done_prefix | done — Codex review PASS（2026-09-13 第三轮复审放行，无 P0/P1/P2 correctness finding）。三轮复审 |
| SCORE-005 | done(done) | write | false | explicit_done_prefix | done（2026-09-16 第十五轮 Codex 独立 review PASS；最终修复 commit `7821393`；专项 148 passed、PL |
| AUTO-009 | in_progress(in_progress) | keep | false | existing_field_kept | in_progress — claimed AUTO-009-20261209-132319（修复轮 4；2026-12-09 孟授权，ADR-008 B+C  |
| SCORE-005A | done(done) | write | false | explicit_done_prefix | done — 2026-10-17 独立复审 PASS（修复轮 6 闭环；门禁 284/449/311 + 对抗探针通过；复审通道与实现方分离）。历史授权说明： |
| SCORE-005B | done(done) | write | false | explicit_done_prefix | done — 2026-10-19 round1 独立复审 PASS（zhipu/glm-5.3 只读对抗复审，无 P0/P1/P2，4 条 P3 建议记入任务 |
| SCORE-005C | done(done) | write | false | explicit_done_prefix | done — 2026-10-20 独立复审 round1 FAIL（P1：TradeFlow response schema 在 HTTP 边界剥离字段）→  |
| SCORE-005D | done(done) | write | false | explicit_done_prefix | done — 2026-10-21 主控复核 PASS（fixture-only；后端门禁 350 + 前端 vitest 223 + build ✓；见 do |
| SCORE-006 | in_progress(in_progress) | keep | true | existing_field_kept | in_progress — 2026-12-07 独立复审第 1 轮 FAIL（无 P0/P1，3 条已确认 P2：真实知识库 15 个标的的旧正式命名快照从可 |
| SCORE-001-R2 | done(done) | write | false | explicit_done_prefix | done — 2026-12-07 独立复审 PASS（无 P0/P1/P2，4 条 P3：2 条已修、1 条为档案收口、1 条为范围外观察）；门禁 555 p |
| SCORE-007 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户决定接受为 SCORE-006 的已知缺口并立卡（SCORE-006 第 1 轮独立复审 P2-3）。生产者放在 |
| T-000 | done(done) | write | false | explicit_done_prefix | done — commit 2e0c946 |
| T-001 | done(done) | write | false | explicit_done_prefix | done — 由 `b5131cd` + `3b232a3` 完成事件源与候选扫描接入 |
| T-002 | done(done) | write | false | explicit_done_prefix | done — commit 84813df |
| T-003 | done(done) | write | false | explicit_done_prefix | done — commit 7c825f4 |
| T-006 | done(done) | write | false | explicit_done_prefix | done — commit 6944b2c |
| T-007 | done(done) | write | false | explicit_done_prefix | done — commit 0fc5552 |
| T-008 | done(done) | write | false | explicit_done_prefix | done（2026-06-08，commit f1bfd54 + 056a072） |
| T-004 | done(done) | write | false | explicit_done_prefix | done — commit 6b9cb02 |
| T-005 | done(done) | write | false | explicit_done_prefix | done — commit 6b9cb02 |
| G-002 | done(done) | write | false | explicit_done_prefix | done（已由 `G-003` 补修并通过测试） |
| G-003 | done(done) | write | false | explicit_done_prefix | done |
| G-004 | done(done) | write | false | explicit_done_prefix | done |
| G-005 | done(done) | write | false | explicit_done_prefix | done |
| G-006 | done(done) | write | false | explicit_done_prefix | done |
| G-007 | done(done) | write | false | explicit_done_prefix | done |
| G-008 | done(done) | write | false | explicit_done_prefix | done（已由 `G-010` 补修并通过正式测试） |
| C-002 | done(done) | write | false | explicit_done_prefix | done — `tradingagents/default_config.py` 已接入 `account_capability`，既有回归持续覆盖 |
| D-001 | done(done) | write | false | explicit_done_prefix | done |
| D-002 | done(done) | write | false | explicit_done_prefix | done |
| D-003 | done(done) | write | false | explicit_done_prefix | done |
| D-004 | done(done) | write | false | explicit_done_prefix | done |
| E-001 | —(unknown) | unresolved | — | unresolved_unknown_status | — |
| E-002 | —(unknown) | unresolved | — | unresolved_unknown_status | — |
| E-003 | —(unknown) | unresolved | — | unresolved_unknown_status | — |
| E-004 | —(unknown) | unresolved | — | unresolved_unknown_status | — |
| VLM-001 | done(done) | write | false | explicit_done_prefix | done |
| TA-MF-01 | done(done) | write | false | explicit_done_prefix | done — r1 review PASS，commit e9a5d32（2026-09-08 修正：依赖解析器误将本详情行旧 blocked-review 翻 |
| TA-MF-01-FREEZE-R1 | done(done) | write | false | explicit_done_prefix | done（2026-09-12 条件 1-6 全部通过；后端 PID 51321→65319，未鉴权 401、一次性 JWT 鉴权 200，运行端返回 `1.0 |
| TEST-HYGIENE-001 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户同意立项；范围与拆分待用户确认后才能转为可领取。 |
| TEST-HYGIENE-002 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户同意立项；需逐条判定后才能转为可领取，建议按模块拆成小卡。 |
| ZCODE-GUARD-R1 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户同意立项。其中硬拦截的三种绕过写法、`--noconftest`、解析器漏计、脚本权限四项建议优先做。 |
| TEST-HYGIENE-003 | proposed(proposed) | unresolved | — | unresolved_proposed | proposed — 2026-12-08 用户指示布置；范围待用户确认后才能转为 ready。 |
- tasks parsed: 346; write: 326; keep: 2; unresolved: 18
