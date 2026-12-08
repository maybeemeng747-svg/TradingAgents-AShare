# SCORE-006 释放申请（真实 research_score_snapshot 门禁）

时间：2026-11-04 10:35（Asia/Shanghai）  
申请人：Halo / 调度侧（用户指令「向 TA 申请释放 SCORE-006」）  
仓库：TradingAgents-AShare（本地工作树；**未 push**）  
范围：仅文档/任务状态；**不领取、不实现、不跑 live LLM、不改生产 DB、不改 knowledge/.env / hairui .env**

## 1. 申请结论

ZCode/knowledge 侧已交付并经用户批准的正式可消费快照：

- `snapshot_id`：`603127.SH.20261029.v02`
- `as_of`：`2026-10-29`
- `snapshot_status`：`PUBLISHED`，`consumable=true`，HMAC 验签通过
- hairui `knowledge_score_reader.py latest`：`READY_CONSUMABLE`

据此：**SCORE-006 任务卡上的「等待 ZCode 正式真实快照」人工门禁已具备解除条件**。  
本文件即向本仓库提出的释放申请；本地 `docs/TASKS.md` 已将 SCORE-006 置为 **ready（未领取）**。

## 2. 依赖核对（机器 depends_on）

| 依赖 | 状态 | 说明 |
|---|---|---|
| SCORE-005（含 A/B/C/D） | done | 队列表 179/179a–d 与复审档案一致；005D 为 fixture-only |
| REPORT-UX-006 | done | commit `b4fa3bc` |
| V-014 | done | 2026-09-12 review PASS |

`auto_release=false`：本任务不走依赖解析器自动释放；须人工确认真实快照后改状态。本次由用户指令申请释放并完成本地状态更新。

## 3. 真实快照证据（只读引用）

正式产物（knowledge 工作树，路径相对 `~/Documents/knowledge/`）：

| 文件 | SHA-256 |
|---|---|
| `research_score_snapshots/603127.SH/2026-10-29--603127.SH.20261029.v02.json` | `faa037b3c5da37ca636d4b2e1802151dbc19993560865252d73ff6988170b408` |
| `.../2026-10-29--603127.SH.20261029.v02.json.hmac` | `82c0e3ec56a4ababd500613341bf1e2450f48c7ad265f33b8028a5c6abe91119` |
| `.../2026-10-29--603127.SH.20261029.v02.md` | `4bd070656a94caef50ac055bde62f9b49df503aacb49b78c8abdb3c2478c5e08` |

批准链：

- unsigned（用户批准对象）：`approval/603127.SH.20261029.v02.unsigned.json` → SHA-256 `ddf60d279983601ae479ebd2b3d2e3f179b961e7068b732eeb695a9b76bfff85`
- approval：`approval/603127.SH.20261029.v02.approval.json` → SHA-256 `8a4878edf09ee62d15ff005b56308f2fc3e536b4783bb6b710bf51c2a9eb90da`
- `approval_id`：`APPR-603127.SH.20261029.v02-1793758748`
- `key_id`：`local-hmac-v1`；`signature_algorithm`：`HMAC-SHA256`
- 分数：证据 93.00 / 逻辑 40.87 / overall 66.94 / confidence MEDIUM

跨项目留证（Codex 调度目录，非本仓库）：

- `~/Documents/Codex/project-followup/2026-11-03/KNOWLEDGE-SCORE-006-PUBLISH-EVIDENCE.md`
- `~/Documents/Codex/project-followup/2026-11-03/KNOWLEDGE-SCORE-006-HANDOFF.md`（publish 前交接原文 + 顶部 UPDATE）

## 4. 明确不宣称 / 仍留给 SCORE-006 执行的门禁

本申请**只解除**「尚无正式真实快照」这一 blocked-human 前置，**不等于** SCORE-006 验收完成，也不等于下列项已通过（摘自 `docs/knowledge_reports/score005d-fixture-e2e-acceptance-2026-10-21.md` §6）：

- [ ] 真实知识库只读 smoke 回放（不得用 fixture 冒充）——须在 SCORE-006 执行中完成
- [ ] 真实交易日回放：SCORE-002/003 接真实账户上下文；SCORE-004 接真实市场事件
- [ ] `score_change` 从真实快照序列接入 service adapter
- [ ] `confirm_evidence_count / has_confirm_status / has_retreat_condition` 接线消除 wiring gap
- [ ] 生产库只读验证：旧行无投影列回退与 S9 一致
- [ ] 任务卡执行约束：先 fixture，再真实只读 smoke；三视角对抗 + Codex 复审

另：knowledge wiki 全库审计 FAIL、`knowledge_commit=UNCOMMITTED`、磁盘 `knowledge/.env` 与签名环境密钥不一致——均**不阻塞**本释放申请的「已有正式可消费快照」事实；执行 SCORE-006 时须按 fail-closed 处理验签密钥与路径，**不得**擅自轮换/改写 `.env`。

## 5. 给执行方 / 人工的下一步

1. 可按任务协议 **claim SCORE-006**（当前 ready、未领取）。
2. 严格遵守任务卡：fixture 八类对抗 → 真实目录只读 smoke；真实目录不可用则不得标过。
3. 产出 `docs/knowledge_reports/research-score-integration-acceptance-YYYY-MM-DD.md` 后等独立复审；**不得自行标 done**。
4. 本仓库仍领先远端多提交；**本申请不授权 push**。若需把本文件与 `docs/TASKS.md` / `docs/DEVLOG.md` 变更推送到远端，须另开用户确认。

## 6. 本地变更清单（本轮）

- 新增：`docs/knowledge_reports/score006-release-request-2026-11-04.md`（本文件）
- 更新：`docs/TASKS.md`（SCORE-006 状态 → ready；历史总表与队列表注记）
- 更新：`docs/DEVLOG.md`（本条释放申请）
- 更新：`docs/zcode_research_scorer_handoff.md`（正式真实快照交付注记）
- 更新：`docs/knowledge_reports/score005d-fixture-e2e-acceptance-2026-10-21.md` §6 第一项（快照已交付；smoke 仍待 SCORE-006）
- **未**运行 claim/release 脚本、**未** commit、**未** push
