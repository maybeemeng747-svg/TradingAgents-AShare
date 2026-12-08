# SCORE-006 独立复审回执（2026-11-04）

> 外部目标 `/Users/maybee/Documents/Codex/project-followup/2026-11-03/SCORE-006-REREVIEW-2026-11-04.md` 不在当前会话可写根目录内，系统拒绝写入。本文件是同内容的仓库内 fallback；未用 shell 绕过权限。

时间：2026-11-04（Asia/Shanghai）  
范围：TradingAgents-AShare 当前未提交候选，基线 `c5b1ce5`；只读复审，不调用 live LLM，不改持仓真源、知识库、生产 DB、密钥、prompts，不 commit / push。

## 结论

**PARTIAL PASS，不能关 SCORE-006 门禁。**

- 已有两条 P1 修补：本轮复核通过；未新增 P0/P1 correctness finding。
- 既有 P2 wiring gap 仍未关闭：确认三态没有可信的正常报告/候选生产者，测试值仍主要来自直接注入。
- 正式评分 delta、同日交易日完整回放和完整生产链继续标记 `blocked-evidence`；缺证据不作推断、不伪造通过。
- 不满足“独立复审 PASS + 证据门禁齐全”的提交条件；不标 `done`，不 commit/push。

## 当前现场

- 分支 `local/tradingagents-custom`，相对远端 `ahead 58`；工作树含 SCORE-006 实现、测试和既有 docs 脏改动，未发现 staged 集合。
- `docs/TASKS.md` 的 SCORE-006 仍为 `in_progress`，既有独立 FAIL 回执仍记录两条 P1、一条 P2；本回执不覆盖既有现场。
- 本轮未启动独立 review 子调用；没有指定或调用 `gpt-6.1-sol` / `gpt-5.5`，也没有进行任何业务模型调用。

## 已通过的修补核验

1. `research_score_snapshot.py` 先验证正式正文、HMAC、sidecar、approval hash，再按可信 `as_of` 做时间过滤；篡改未来 `as_of` 不再回退旧快照。当前 `tests/test_score006_integration.py` 的反例通过。
2. 仅有可信 `previous_snapshot_id`、没有发布者 `previous/current/reasons` 时，仍能从已验证正式前版计算 delta 和 `direction=down`；定向反例通过。
3. 正式目录枚举权限错误、缺 key、正文/sidecar 被改、缺 sidecar、撤销目录异常均 fail-closed；定向反例通过。

## 测试证据

- 后端十文件隔离门禁：**542 passed**，退出码 0，91.25 秒；临时数据库和 pytest 基目录在 `/tmp`。
- 前端：`tsc`、Vite build 通过；Vitest **16 files / 224 passed**。
- `git diff --check`：通过（既有运行记录与当前差异一致）。
- 额外真实只读 TA 查询：`603127.SH.20261029.v02` 返回 `HAS_DATA`，`as_of=2026-10-29`，证据可信度 `93.0`，逻辑分 `40.87`；JSON/HMAC/MD SHA-256 与释放留证一致。
- 当前进程未向 hairui 提供 trusted key，直接重跑 hairui CLI 返回 `KEY_UNAVAILABLE`；这不证明正式快照失效，但表示 `READY_CONSUMABLE` 仍依赖既有统一密钥留证，本轮不能把它伪装成新的独立复验。

## 未关闭门禁

### P2：确认三态仍无正常生产事实来源

位置：`api/services/stage_service_adapter.py:209-215`、报告/候选接线处。

当前 `extract_confirmation_context()` 只读取 payload 顶层的：
`confirm_evidence_count`、`has_confirm_status`、`has_retreat_condition`。
本轮代码检索没有找到正常报告组装或候选富化路径生产这三项；实际报告 attachment 的三项均为 `null`，只能保持未知。测试中的 `True/False/0` 是 fixture 或直接注入，不是生产事实来源。需要明确可信 producer，并对正常报告入口、候选入口、缺失/非法/显式 false/零分别做往返回归；在此之前不能宣称四卡到七阶段的真实接线闭环。

### blocked-evidence：缺第二份正式前版

正式 `603127.SH.20261029.v02` 的 `score_change.previous_snapshot_id` 指向
`603127.SH.draft.20261019.v01`。当前正式目录只有这一份可消费正式版本；草案不能作为正式前版。故真实查询的 `delta` / `direction` 为空，不能把正文中的 `previous/current` 字段当作已验证正式 delta。

### blocked-evidence：真实交易日和完整生产链不足

- 只读核对 `tradeflow.db` 中 `603127.SH` 在 `2026-11-03` 的候选行数为 0；没有同日候选因子可回放。
- 当前证据没有完整账户交易权限、风险预算和完整市场否决输入；已有回放明确将这些维度留空或降级。
- 因此不能完成真实候选 HTTP → TA 阶段 → 持久化/API → 前端真实业务行的完整端到端验收。

## 复审状态建议

保持：

```text
SCORE-006 = in_progress
P1 修补 = verified in current candidate
P2 confirmation wiring = open
formal delta = blocked-evidence
same-day/full production replay = blocked-evidence
commit/push = forbidden for this turn
```

下一轮必须针对最终候选重新做独立复审；在可信三态 producer、第二份可消费正式前版、同日候选/账户/市场证据齐备前，不得把部分 PASS 改写成整体 PASS，也不得提交或释放下游。

## ponytail 复杂度附审

未发现需要单独删除的高风险过度抽象；本轮主要阻断来自 correctness 与证据缺口，而非代码体量。  
`net: -0 lines possible.`
