# TA-MF-01-FREEZE-R1 运行档案 — 市场事实契约机器侧冻结收口

- **任务卡**：docs/TASKS.md `### TA-MF-01-FREEZE-R1: 市场事实契约机器侧冻结收口`
- **开始时间**：2026-09-12 15:40（本地，`/tasks run` 领取）
- **基线 HEAD**：`00b2f59`（已由用户推送 myfork）
- **单执行器确认**：CronList 本工作区无自动化；系统 crontab 无 19:00 开发循环（用户提到的两个重复 Cron 不在本工作区/系统 crontab 作用域，已在交付报告中说明，需在对应作用域清理）

## 任务卡要点（验收 = HR-MF-01 六项解锁条件）

1. MANIFEST.json → `contract_version=1.0.0`、`contract_status=FROZEN`；
2. API 自描述端点同步 `1.0.0 / FROZEN`；
3. 重算并核对全部 Schema、fixture 和 Manifest 哈希；
4. 新增测试：禁止文档、Manifest、运行端三方版本或状态不一致；
5. 重启 TA 后鉴权请求验证运行端返回值与 Manifest 摘要一致（**live 操作，须用户确认时机**）；
6. Codex review PASS 后才通知海瑞（通知由用户/跨仓通道执行）。

## 领取时证据修订（卡片范围）

7 个 schema 以 `schema_version.const` 钉死 `1.0.0-candidate.1`
（test_market_facts_contract.py:147 断言），13 个 fixture 同携带该版本与状态字段
——冻结必须升级版本字段并重算哈希，否则三方不一致反向固化。卡片
允许修改已按证据扩大：schema/fixture 仅限版本字段值变更，语义零改动。

## 修改清单（footprint 勘定）

- 7 schema：`schema_version.const` → `1.0.0`
- 13 fixture：`schema_version` 值 → `1.0.0`（修复轮 2 更正：首轮误计 12，`ls | head -12` 截断所致）
- MANIFEST.json：version/status → 1.0.0/FROZEN + generated_date + 全量 sha256 重算
- api/main.py：`MARKET_FACTS_CONTRACT_VERSION="1.0.0"`；新增
  `MARKET_FACTS_CONTRACT_STATUS="FROZEN"` 常量替换端点内硬编码 "CANDIDATE"
- market-facts-v1.md：示例版本字段 → 1.0.0；标题"候选版"一致性措辞
- tests：两个既有文件版本/状态断言更新；新增三方一致性防回退测试

## 执行记录（条件 1-4，2026-09-12 15:40-15:55）

| 步骤 | 内容 | 结果 |
|---|---|---:|
| 1 | 7 个 schema `schema_version.const` → `1.0.0`（14 处）；13 个 fixture `schema_version` → `1.0.0`（13 处），语义零改动 | 完成 |
| 2 | MANIFEST.json：`1.0.0/FROZEN`、generated_date=2026-09-12、20 个条目 sha256 全量重算，重读复核一致 | 完成 |
| 3 | api/main.py：`MARKET_FACTS_CONTRACT_VERSION="1.0.0"`；新增 `MARKET_FACTS_CONTRACT_STATUS="FROZEN"` 替换端点硬编码 "CANDIDATE" | 完成 |
| 4 | market-facts-v1.md：标题改"FROZEN，2026-09-12 机器侧冻结收口"、示例版本/状态更新、冻结流程小节追加完成记录（第 3 条） | 完成 |
| 5 | 两个既有测试断言更新（candidate→frozen）；新增 `TestContractTripleConsistency` 4 项：文档↔MANIFEST↔运行端版本/状态一致 + 冻结工件集无候选版本串残留 | 完成 |
| 6 | 回归：market_facts 两套件 **44 passed**；api_smoke **87 passed**；残留扫描仅剩防回退测试自身匹配串 | 完成 |

### 修改文件

- docs/contracts/schemas/：7 schema + 13 fixture（版本与状态字段）+ MANIFEST.json
- docs/contracts/market-facts-v1.md（一致性措辞 + 冻结记录）
- api/main.py（两个常量 + 端点引用）
- tests/test_market_facts_contract.py、tests/test_api_market_facts.py

### 验收状态对照

- 条件 1 ✅ MANIFEST `1.0.0/FROZEN`
- 条件 2 ✅ 运行端常量/端点 `1.0.0/FROZEN`（进程内已测；live 进程见条件 5）
- 条件 3 ✅ 全量哈希重算并复核一致（既有 TestManifestDigests 双断言通过）
- 条件 4 ✅ `TestContractTripleConsistency` 防回退（文档↔MANIFEST↔运行端）
- 条件 5 ⏸ **待用户确认重启时机**：重启 `com.tradingagents.backend` 后用鉴权请求
  比对运行端返回与 Manifest 摘要（需用户提供鉴权方式；Z Code 不读取凭据）
- 条件 6 ⏸ 用户独立审核（用户已声明由其执行）；PASS 后由用户/跨仓通道通知海瑞

## 验收状态

- 条件 1-4：本任务内完成（见下）
- 条件 5：**待用户确认重启时机**后执行（live 操作）
- 条件 6：用户独立审核（用户已声明由其执行）

## 修复轮 2（第二轮 review：P1×2 + P2×1，2026-09-12）

1. **[P1] 13 个 fixture 残留 `contract_status: "CANDIDATE"`**：首轮版本
   替换只覆盖版本串，漏掉独立的 contract_status 字段。修复：13 个
   fixture 全部 → FROZEN，MANIFEST 13 个 fixture 哈希重算并复核一致；
   新增 `TestFixtureStatusConsistency`（每个 fixture 的 schema_version 与
   contract_status 必须等于 MANIFEST 的 contract_version/contract_status）。
2. **[P1] 任务卡仍 ready 可被重复领取**：首轮状态替换目标文本不含
   "；当前唯一可领取"后缀，静默失败。修复：队列行（TASKS.md:54）与
   详情卡状态（:7128）均改 in_progress/awaiting_review，实跑+review
   通过后才改 done。
3. **[P2] 档案数量与冻结时间不准确**：fixture 实际 13 个（首轮
   `ls | head -12` 截断致误记 12），档案已全部更正；契约文档状态行
   补注"文档/候选宣告 2026-09-07，机器侧冻结收口 2026-09-12"。

验证：fixtures 残留 CANDIDATE 为 0；MANIFEST 全量哈希复核一致；
market_facts 两套件通过（含新增 fixture 状态一致性断言）。

## 修复轮 3（第三轮 review：1×P2 文档残留 + 1 项建议，2026-09-12）

1. **[P2] 修改清单小节残留"12 fixture"**（:27）：修复轮 2 只更正了
   执行记录表与领取证据两处，遗漏修改清单 bullet。已改 13 并注明
   误计原因。
2. **建议采纳**：契约文档"冻结任务"行拆分为"候选任务 TA-MF-01；
   机器冻结任务 TA-MF-01-FREEZE-R1（2026-09-12 收口）"。

复核：market_facts 两套件 46 passed；`git diff --check` 干净；
"12 fixture/12 个 fixture"全仓相关目录残留 0。

## 条件 5/6 最终收口（2026-09-12）

- 用户确认重启窗口后，`com.tradingagents.backend` 已通过 `launchctl kickstart -k`
  重启，PID `51321` → `65319`；`GET /healthz` 返回 200。
- 鉴权实跑：未鉴权访问 `GET /v1/market/facts/contract` 返回 401；使用仅在
  进程内生成、未打印或落盘的一次性 JWT 请求返回 200。
- 运行端返回：`contract=market-facts`、`version=1.0.0`、`status=FROZEN`；
  7 个 Schema 摘要与磁盘逐项一致，Manifest sha256 与运行端摘要一致，
  Manifest 固定 13 个 fixture。
- Codex 最终复审：无 P0/P1/P2 correctness finding；条件 1-6 全部通过。
- 凭据安全：未输出、未写档、未创建持久 API Token，鉴权过程未写生产数据。
- 后续边界：本任务只证明冻结契约与自描述端点可用；六个事实包业务路由仍为
  `RESERVED`，由 TA-MF-02~05 实现。HR-MF-01 可由用户/跨仓通道解除阻塞。
