# SCORE-006 独立复审 · FAIL

2026-11-04（Asia/Shanghai）。**两条 P1、一条 P2，打回修复。** 任务仍为 `in_progress`，内容提交门禁未通过。

## 复审范围

- 基线 `c5b1ce5c027a5b9d0ddba7f0d0991850d3ff8ac3`。隔离 checkout 从基线应用实际未提交 diff，并复制五个未跟踪候选文件。复审前后核对原仓和隔离 checkout 的跟踪 diff SHA-256 `f009743fbb14bb87bbd7ba2e3500e0eaf6faf13b9da145e0eddc8aa7250ea140`，五个未跟踪文件逐一哈希一致。该指纹对应复审时的候选，早于本次归档文档。
- 全新只读会话运行 `codex review --uncommitted`。默认 `gpt-6.1-sol` 被 ChatGPT 账号后端拒绝，改用 `gpt-5.6-sol` 完成，复审会话 `01a1a570-a783-73d2-b2f1-2eea3abb876a`，CLI 退出 0。业务 verdict 为 FAIL。复审员在隔离 checkout 阅读代码与测试，未运行生产服务。
- 本轮发布前置文档与实现分开核对。释放申请、ZCode handoff、SCORE-005D 首项及 TASKS/DEVLOG 的历史释放段为既有证据；本轮不重复领取或释放任务。

## Findings

| 级别 | 位置 | 观察与复现 | 修复验收 |
| --- | --- | --- | --- |
| P1 | [research_score_snapshot.py:1055](../../tradingagents/dataflows/research_score_snapshot.py#L1055) | 正式 loader 先使用正文 `as_of` 判定是否为未来，再验 HMAC。隔离 fixture 仅把最新正式文件的 `as_of` 改到查询日之后，保留旧 HMAC 和 sidecar，实际返回更早的 `605589.SH.20260713.v01 / HAS_DATA`。 | 先认证正文与 sidecar，再用可信时间作点时过滤。篡改用例须返回 FAILED，合法签名但超出查询窗口的输入仍按点时语义处理。 |
| P1 | [research_score_snapshot.py:1471](../../tradingagents/dataflows/research_score_snapshot.py#L1471) | API 只有在发布者填了 `previous/current/reasons` 时才创建变化摘要。隔离 fixture 对只保留 `previous_snapshot_id` 的版本重签和绑定批准哈希，内部已算出 `-12/0`，API 返回 `score_change_summary=None`，阶段层收不到已验证的下降。 | 只要有可信 delta 就输出摘要，并在没有发布者注释的 fixture 中断言 API `direction=down` 和 mapper `SCORE_DOWN`。 |
| P2 | [stage_service_adapter.py:210](../../api/services/stage_service_adapter.py#L210) | 报告和候选只读取顶层 `confirm_evidence_count`、`has_confirm_status`、`has_retreat_condition`。常规报告组装和候选富化没有生产这三项，测试直接注入，真实路径仍会落入 `CONFIRM_*_UNKNOWN`。 | 明确可信生产者，从正常报告和候选入口验证已知值往返。保留缺失、非法、显式 false 与零的不同语义，缺来源时保持未知。 |

两条 P1 由续跑代理使用已有 `tests/test_score006_integration.py` 的签名 fixture 在独立临时目录复现。P2 由复审的调用链追踪及当前工作树生产代码引用核对支持。

## 实测与未关闭门禁

- 续跑代理用运行档同一后端十文件命令复跑，隔离 SQLite，539 passed（90.69 秒）。前端 `npm run build && ./node_modules/.bin/vitest run` 通过，16 文件、224 passed。Vite 仍有包体积提示。跟踪 diff 检查通过。复跑通过覆盖的是当前既有断言，两条定向反例均已重现。
- 复审后工作区出现并行补丁，将快照候选枚举改为显式传播 `os.walk` 错误并新增回归。保留该补丁，四文件快照专项复跑 190 passed。三条 finding 对应逻辑仍存在。此补丁未进入上述独立会话，下一轮须对最终候选整体复审。
- `blocked-evidence` 正式 delta 实证。真实 `603127.SH.20261029.v02` 的前版引用草案，缺少签名、批准、同 rubric、可消费的正式前版。
- `blocked-evidence` 同日回放。验收记录所用 2026-11-03 缺 TA 候选行及因子、账户预算或交易权限、首次大跌状态和完整市场证据覆盖输入。
- 完整生产链仍未验收。既有只读 smoke 与旧库 S9 保留为各自范围的证据，完整候选 HTTP 到真实前端、生产持久化未参与。
- 下一步由实施方修复两条 P1，明确 P2 的事实生产者并补正常入口回归。修复候选须再经独立复审。证据齐备后再安排完整回放。

## 续跑代理补修记录（2026-11-04）

- 已补正式快照目录枚举的显式 `os.walk(onerror=...)` fail-closed 处理；枚举权限错误返回 `FAILED/FORMAL_STORE_ENUMERATION_FAILED`，新增隔离回归。
- 已修复 P1-1：正式快照先验签、sidecar、批准哈希和时间戳，再按可信 `as_of` 做未来过滤；篡改未来正文不得回退旧快照。
- 已修复 P1-2：只要存在可信 `previous_snapshot_id` 或已验证 delta，就输出 `score_change_summary`，不再要求发布者同时填 `previous/current/reasons`。
- 修复后定向 110 passed；完整后端门禁 542 passed；前端仍为 build 通过、16 files/224 passed；`git diff --check` 通过。
- 独立复审通道对最终补修候选尚未形成新的 PASS 证据；当前结论仍为 **FAIL**，原因是 P2 未关闭且真实证据仍阻塞：确认三态字段尚无可核验的正常生产事实来源；缺第二份正式前版、同日候选/完整账户权限预算/市场否决证据，完整生产链未参与。
- 本轮未 commit、未 push、未改 `PROGRESS.md`、未改知识验签密钥、未领取 AUTO-009、未调用 live LLM 业务分析。
