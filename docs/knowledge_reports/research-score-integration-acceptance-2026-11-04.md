# SCORE-006 研究评分接入验收记录

日期 2026-11-04（Asia/Shanghai）。SCORE-006 已领取，状态 `in_progress`，实现基线 `c5b1ce5`。本报告分开记录 fixture、真实只读 smoke、真实交易日部分回放和旧库回退。独立复审结论为 [FAIL（两条 P1、一条 P2）](../reviews/SCORE-006-20261104-independent-review-FAIL.md)。

## 实现

- 正式 1.2.0 快照校验 PUBLISHED、consumable、HMAC-SHA256、签名 sidecar、批准哈希、时间窗、路径与撤销记录。密钥只从进程环境读取，正式文件校验失败或最新快照已撤销时停止消费。已有非正式旧契约的普通文件名仍走原 loader。
  - 2026-12-07 更正：最后一句对真实目录不成立。真实符号目录里没有普通文件名的快照；2026-08-15 发布的 15 个标的同样是正式命名并带 `.hmac` sidecar，但没有 `contract_version` 与批准回执，候选实现下整只标的为 FAILED / `FORMAL_VERSION_UNSUPPORTED`（基线为 HAS_DATA，按 120 天过期规则（超过 120 天才算过期）它们自 2026-12-14 起在基线下也会变成 STALE）。处置待用户决定，见[第 1 轮复审报告](../reviews/SCORE-006-20261207-independent-review.md)。
    - 2026-12-08 处置：用户授权把这批旧契约快照迁入知识库 `legacy/`（实际 14 个标的、42 个文件，迁移前后哈希一致，迁入原因已写入知识库日志）。迁移后这 14 个标的为 `NORMAL_NO_DATA`。
- 可比的前版须存在于正式序列、验签通过、可用、未撤销且 rubric 一致。两项研究慢变量分别计算 delta，任一项下降就交给现有 resolver 的 `score_change=down`。保留发布者的变化原因。前版为草案或缺失时 delta 和方向均留空。
- 报告与候选 adapter 透传显式确认类数、确认状态、撤退条件。缺失保持未知，由既有 mapper 区分布尔、零、缺失和非法输入。知识快照只供研究分数与变化摘要，候选和报告原有动作独立。共享面板分别显示四卡，缺失账户上下文时隐藏名义账户分。
- 详情投影优先读已持久化阶段，空列可回读 `result_data`，无载荷保留旧决策卡。ORM 响应层恢复投影时保持字段无脏变更。

## 验收证据

| 范围 | 结论 | 实测 |
|---|---|---|
| 离线对抗 fixture | 已执行 | SCORE-005D 的 S1–S9 黄金 JSON 原样保留。报告 API 断言同时检查原裁决和新增四卡分数往返。SCORE-006 覆盖签名快照序列、历史发布时间、缺密钥、改字节、缺 sidecar、路径逃逸、撤销、三态确认字段和旧列无写回。 |
| 真实快照只读 smoke | 通过 | 2026-11-04 10:54:23，TA 报告与候选 enrichment 实际读取正式目录，候选穿透 `TradeFlowCandidateDetail` schema。两路均为 `HAS_DATA`、`603127.SH.20261029.v02`、证据可信度 93.00、投资逻辑 40.87。时机/适配/否决缺失，输出 `observe/WAIT`。JSON、HMAC、MD 哈希与释放申请一致，probe 前后 SHA-256 一致。 |
| 正式 delta 实证 | `blocked-evidence` | 仅一份可消费的正式快照（2026-12-07 更正：真实目录另有已撤销的 `603629.SH.20260829.v01`）。正文引用 `603127.SH.draft.20261019.v01`，可展示四条签名变化说明，缺可消费的正式前版。既有 fixture 覆盖带发布者注释的下降路径，独立复审复现无注释时 API 丢失已验证 delta。 |
| 真实交易日 | 部分通过 | 2026-11-03 收盘时 v02 尚未批准，按时间点查询 `NORMAL_NO_DATA`。SCORE-002 用真实收盘价运行，缺少同日候选因子，时机留空。SCORE-003 输入同日 15:02 券商快照的真实可用现金及目标持仓事实，现金和仓位维度 `ok`，风险预算未知，适配留空。SCORE-004 用当日低点高于跌停价验证未触及跌停条件。首次大跌状态未知；独立 market probe 因未提供覆盖率出现 `EVIDENCE_COVERAGE_LOW`，未把该结果当完整否决检查。组合回放 `observe/WAIT`，四卡均留空。 |
| 生产库旧行 | S9 通过 | SQLite URI `mode=ro` 加 `query_only=on`，生产 `tradingagents.db` 的 272 条旧行投影列为空且正文无阶段载荷，读取均保持空，无阶段重算、ORM 脏属性或回填。正文有载荷而列为空的分支由隔离测试覆盖。两个生产 DB 主文件 SHA-256 在只读 probe 前后一致。 |
| 完整生产链 | `blocked-evidence` | `tradeflow.db` 对 603127.SH 在 2026-11-03 无候选行，库内候选覆盖截至 2026-08-10。账户预算、交易权限与完整市场否决输入待交付。真实 smoke 用最小服务输入和真实知识目录，完整候选 HTTP 请求、生产写入和前端真实业务行未参与。 |

2026-11-03 是已收盘交易日，行情双源核对为收盘 40.09 元，最低 40.07 元，行情端公布跌停价 40.02 元。来源为[上交所休市安排](https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)、[英为财情历史日线](https://cn.investing.com/equities/joinn-laboratories-china-historical-data)、[富途行情](https://www.futunn.com/stock/603127-SH)。

账户来源为只读 `~/.openclaw/workspace/portfolio/holdings.json`，回放前后 SHA-256 相同。海瑞快照日期门禁 exit 0，结果 `PARTIAL_ASSESSMENT`。未评估项包括单假设最大亏损、组合回撤复查、新增 AI 风险后的最低现金、主题控制、敞口分类和基金估值新鲜度。没有证据证明账户具体交易权限或可用风险预算，本报告不披露账户余额或仓位数字。

## 测试门禁

- 原六文件后端基线 350 passed，exit 0。首次使用 macOS 默认临时目录时，隔离库守卫因路径拒绝 30 个用例。改用独立 `/tmp` 后通过。
- 增量后端十文件 542 passed（85.24s），exit 0。中间运行暴露旧黄金断言未纳入新增 `score_cards`，已扩展断言验证原字段和新增字段的完整往返，旧场景的黄金 JSON 保留。真实账户缺关键输入时出现的名义分也已隐藏并补回归；复审发现的快照枚举、未来正文验签和空注释 delta 反例已补回归。
- 前端 vitest 16 文件、224 passed，exit 0。 `npm run build` 内的 `tsc` 与 Vite 构建通过。Vite 有 chunk 大小提示，Node 有弃用和测试环境 localStorage 提示。
- `git diff --check` 通过。

## 三视角对抗与独立复审范围

| 视角 | 复核内容 |
|---|---|
| 实现 | fixture 双签名快照对照真实单快照；验证日界与批准时间、同 rubric 比较、撤销、坏路径/密钥/sidecar、已签前版不存在时留空。报告投影经过存储、schema、前端归一化，原阶段/动作黄金值保持。 |
| 用户操作 | 保留旧卡回退。四卡独立，0 与缺数据视觉可区分。时机或账户动态变化不改变两项慢变量。候选既有 `OBSERVE` 与报告既有 `WAIT` 在真实 smoke 未被快照覆盖。 |
| 风控与数据真实性 | 高分加 veto 的对抗矩阵、核心假设证伪、非法确认值、现金/持仓/预算缺失、未知权限和缺失 veto 均保留既有阶段约束。大跌行情、正式批准时间、券商快照和真实候选行分别核对。 |

独立复审使用 `codex review --uncommitted`，从单独会话检查基线到候选 diff，优先核对验签失败回退、历史日期泄漏、确认输入可信边界、空数据冒充零和旧列回填。复审需区分释放 docs 的既有改动与 SCORE-006 代码，不启动 API 生命周期、生产迁移或 live LLM。需要至少两份有合法前版关系的正式快照、同一已完成交易日的候选因子与账户预算/权限、可核验的完整市场否决输入，才能补齐真实端到端门禁。

详见 [领取与运行档案](../task_runs/SCORE-006-20261104-104552/task.md)及[释放申请](score006-release-request-2026-11-04.md)。

续跑首轮复验后端 539 passed（90.69 秒），复审另复现篡改 `as_of` 后仍回退消费旧分，以及无发布者注释时 API 丢失已验签的下降值。随后已修复两条 P1，并补正式快照枚举权限 fail-closed；最终后端 542 passed，前端 224 passed，typecheck/build 与 diff 检查通过。确认字段仍缺正常路径的可信生产者；正式前版、同日候选和完整生产验收保持 `blocked-evidence`，最终候选待新一轮独立复审。

## 2026-11-05 续跑：确认事实接线补修

- 报告入口：`attach_report_stage_adjudication()` 读取 `create_report()` 已规范化的 `playbook_contract`，并合并调用方显式计划；三项确认字段按结构化字段往返，不从报告自由文本推断。
- 候选入口（2026-12-07 更正）：只有详情经过 stage enrichment 并产出裁决。列表路径当时也注入了裁决，但列表项没有研究快照也没有 `evidence`，每项都是 `research_card=missing`、四卡全空，已按复审 P2-2 去掉。详情只消费候选 `evidence.confirmation_context` 或明确 `confirmation_context`/`playbook_contract`。没有这些可信字段时，三项均保留 `None`，不把 `positive_category_count`、失效价或其他 selection 字段改名冒充。
- 适配器载荷现在保留三项三态事实，隔离回归覆盖 missing / illegal / explicit false / zero，并验证正常报告嵌套计划与候选结构化 evidence 的往返。P2 的可修接线已补齐，是否满足独立复审要求仍待复核；自动报告和现存候选行若没有结构化 producer 仍是 fail-closed gap。
- 本轮后端相关回归：`tests/test_score006_integration.py` 22 passed；与 SCORE-005A/B、mapper、PLAYBOOK-002 合计 420 passed。未改前端。正式 delta、同日候选/完整生产链继续 `blocked-evidence`。

## 2026-12-07 续做：新通道下的独立复审

- 复审通道改为 `independent-reviewer`（GLM-5.4，只读，全新上下文）。第 1 轮结论 [FAIL](../reviews/SCORE-006-20261207-independent-review.md)：无 P0/P1，3 条已确认 P2。复审员自跑门禁：后端 11 文件 `555 passed`，`tsc --noEmit`、vitest `224 passed`、`vite build`、`git diff --check` 均通过；时钟拨到 2027-06-01 跑 8 个 SCORE 文件 `362 passed`。
- 已修（P2-2）：去掉 `get_candidates` 列表路径的裁决注入，恢复为只有详情产出裁决；新增回归钉住“列表不调用裁决构建、详情才调用”。主会话复跑：`tests/test_score006_integration.py` 23 passed，11 文件门禁 556 passed，列表路径既有回归 214 passed，`git diff --check` 通过。
- 待用户决定：P2-1（15 个旧格式正式命名快照是继续可消费，还是由知识库侧迁入 `legacy/`）；P2-3（三项确认事实在候选入口与自动报告入口没有生产者，是立后续任务补，还是接受为已知缺口）。8 条 P3 本轮未改，逐条见复审报告。
- 2026-12-08 用户决定：P2-1 已按迁移执行（见上文「实现」节的更正）；P2-3 接受为已知缺口，并立 `SCORE-007`（proposed）跟踪生产者。确认事实在候选入口与自动报告入口仍无生产者，阶段裁决在缺源时保持未知，属已知缺口，不表示 SCORE-006 验收通过。
- 证据门禁按用户 2026-12-07 调整：恢复使用 TA 后由用户指定交易日做一次真实回放；第二份可消费正式快照待知识库侧发布。本记录中的 `blocked-evidence` 结论不变。
