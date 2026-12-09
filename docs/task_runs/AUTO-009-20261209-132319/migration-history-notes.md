# AUTO-009 迁移：done 卡里带人工处理字样的逐卡记录

任务卡要求迁移审计“点名七条 done 人工说明及 TF-QUALITY-001 历史 NEEDS_HUMAN 说明，不删除说明伪造一致性”。下表由主会话用宽口径的词（人工 / 复核 / 闭环 / NEEDS_HUMAN / human / 授权 / 门禁 / 拍板 / 确认）机械筛出候选，再**逐卡读状态行**后写下的判断；词只用来筛候选和点名，不用来决定任何机器权限。“七条”是 2026-10-08 第三轮复审时的数目，此后部分卡的状态行已更新，现在是下表这些。

结论：全部是完成时的验收记录或历史处理记录，没有“已完成但下游仍待人工放行”的表述。按 ADR-008 契约 4，字段写 `false`、状态说明原样保留。

| 卡 | 字段 | 命中词 | 状态行（前 120 字） | 主会话判断 |
|---|---|---|---|---|
| `FUND-004B-R1` | false | 人工,复核 | done — 2026-07-23 人工复核通过 | “人工复核通过”是完成时的验收记录 |
| `FUND-006A-R1` | false | 人工 | done — 第三轮人工收口；52 项专项与 122 项 smoke 通过；Codex review 无 correctness finding | “第三轮人工收口”是完成方式的历史记录 |
| `F-001-R1` | false | 人工 | done — 200 项专项、96 项语义回归与 122 项 smoke 通过；人工 Codex review 无 correctness finding | “人工 Codex review 无 correctness finding”是验收记录 |
| `UPSTREAM-081-004` | false | 复核 | done（2026-09-09 19:00 cron 自动派发，OpenCode 适配实现，主控独立复核测试/构建/diff 通过，commit dafe285；遗留：前端登录墙致截图验收未做） | “主控独立复核通过”是验收记录；“遗留：前端登录墙致截图验收未做”是质量遗留，不是待解除的授权门禁；它唯一的下游 UPSTREAM-081-005 另有 blocked-human + true 门禁 |
| `UPSTREAM-1208-002` | false | NEEDS_HUMAN,授权 | done — 2026-12-08 23:27 领取，2026-12-09 完成（运行档案 `docs/task_runs/UPSTREAM-1208-002-20261208-232718/`）。四轮独立复审：第 1 轮 FAIL 是两条 | NEEDS_HUMAN 是第 3 轮复审后的历史状态，用户 2026-12-09 特批一轮后第 4 轮 PASS |
| `PLAYBOOK-001` | false | 闭环 | done — API 读写闭环已补，Codex review PASS（无 P0/P1/P2 correctness findings） | “API 读写闭环已补”指接口读写打通，不是人工门禁 |
| `TF-QUALITY-001` | false | NEEDS_HUMAN,闭环 | done — commit 5f304db；NEEDS_HUMAN 已由 TF-QUALITY-001A 与 DATA-COVERAGE-001 拆分闭环 | 任务卡点名项：“NEEDS_HUMAN 已由 TF-QUALITY-001A 与 DATA-COVERAGE-001 拆分闭环”，是历史处理记录 |
| `TF-QUALITY-001A` | false | 闭环 | done — 后续任务已闭环 | “后续任务已闭环”是历史记录 |
| `V-015` | false | 门禁 | done — 代码已提交、fixture e2e 10 passed + 真实 smoke PASS；修复轮 1+2 完成（P1 空库误判 + P1 结构化失败门禁），Codex review PASS（2026-09-12 复审放行）（报 | “门禁”指后端测试门禁（空库误判、结构化失败），不是人工门禁 |
| `AUTO-007` | false | 闭环 | done — 依赖领取、自动解锁、dry-run 与显式状态优先级均已闭环；最终补修 `623f45c` | “均已闭环”指功能闭环 |
| `HY-011` | false | 人工 | done — 超时半成品已人工收口；366 项定向/回归测试通过，真实知识库 115 页只读 smoke 无 HYM 误报且前后哈希一致，独立 Codex review 无 correctness finding | “超时半成品已人工收口”是完成方式的历史记录 |
| `SCORE-005A` | false | 授权,门禁,闭环 | done — 2026-10-17 独立复审 PASS（修复轮 6 闭环；门禁 284/449/311 + 对抗探针通过；复审通道与实现方分离）。历史授权说明：2026-10-16 曾为 blocked-review（Codex 通道 40 | 独立复审 PASS；“历史授权说明”记录的是 2026-10-16 的通道故障与收口依据 |
| `SCORE-005C` | false | 复核,授权 | done — 2026-10-20 独立复审 round1 FAIL（P1：TradeFlow response schema 在 HTTP 边界剥离字段）→ R1 修复后主控复核 PASS，见 docs/reviews/SCORE-005 | “主控复核 PASS”是验收记录 |
| `SCORE-005D` | false | 复核,授权,门禁 | done — 2026-10-21 主控复核 PASS（fixture-only；后端门禁 350 + 前端 vitest 223 + build ✓；见 docs/reviews/SCORE-005D-20261021-主控复核-PASS | “主控复核 PASS”是验收记录；“门禁 350”指测试数量 |
| `SCORE-001-R2` | false | 授权,门禁 | done — 2026-12-07 独立复审 PASS（无 P0/P1/P2，4 条 P3：2 条已修、1 条为档案收口、1 条为范围外观察）；门禁 555 passed（隔离环境），`git diff --check` 通过。档案见 `d | “门禁 555 passed”指测试数量；独立复审 PASS |

## 非.done 卡的逐卡处理

| 卡 | 原状态 | 处理 | 依据 |
|---|---|---|---|
| `AUTO-009` | `blocked-human — NEEDS_HUMAN…`，字段 true | 领取：in_progress，字段改 false；旧状态原文移入卡内“历史状态原文”一行 | 用户已授权本轮执行预算（运行档案第 1 节） |
| `UPSTREAM-081-005` | `blocked — NEEDS_HUMAN（需要用户确认…）` | 前缀规范为 `blocked-human —`，迁移写入字段 true | 状态行自己写明 NEEDS_HUMAN；含义不变，仍不可领取、不可释放 |
| `B-002-R1` | `blocked — NEEDS_HUMAN, superseded by completed B-002-R2…` | 前缀规范为 `blocked-human —`，迁移写入字段 true | 同上；它带 `auto_release：true`，字段 true 保证不会被自动释放 |
| `SCORE-006` | in_progress，无字段 | 主会话补字段 true（待用户确认） | 卡面“证据门禁”要求用户指定交易日做真实回放，“三项未闭合前不标 done”；true 只起阻断作用 |
| `PLAYBOOK-002`、`UPSTREAM-1208-006`、`UPSTREAM-1208-016` | `blocked-human — …` | 迁移写入字段 true | 显式 blocked-human 前缀；PLAYBOOK / Investoday / 访问控制口径的门禁原样保留 |
| `UPSTREAM-1208-003`、`-004`、`-005` | ready | 迁移写入字段 false | 显式 ready 前缀，状态说明是“2026-12-08 用户指示布置”，不含门禁字样 |
| `PLAYBOOK-003` ~ `006` | `blocked-auto — 等 … 完成` | 迁移写入字段 false | 显式 blocked-auto 前缀，只等依赖；它们的门禁在上游 PLAYBOOK-002 的 true 上 |
| 14 张 proposed（`UPSTREAM-1208-007` ~ `015`、`SCORE-007`、`TEST-HYGIENE-001/002/003`、`ZCODE-GUARD-R1`） | proposed | 不写字段 | 草稿不可领取；提升为 ready 时必须显式写 false |
| `E-001` ~ `E-004` | 没有状态行（标题写“✅ 已完成”，2026-05-13 立） | **未决**：不补状态、不补字段 | 无法从卡面核实完成情况；保持不可领取、不可当已完成依赖。待用户决定 |
