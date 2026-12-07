# AUTO_DEV_PLAN.md — 自动开发路线图

> OpenClaw 按本文档执行，孟按本文档验收。所有变更需经孟确认后才能 push。

## 当前阶段

```
P0  ✅ TradeFlow 候选池最小闭环
P0.5 ✅ 过滤阈值校准、可观测性
P1   → 选股策略核心：政策版本 + 叙事质量 + 水下风险 + 博弈平衡
P1.5 → 小范围 Discovery + 数据源健康
P2   → 盘中 Observe + OpenClaw 自动触发 TA
P3   → 盘后 Review + 策略命中率复盘
```

## 夜间自动开发窗口

- 触发时间：每天 20:00（Asia/Shanghai）
- 最长执行：4 小时（14400 秒）
- 执行逻辑：DONE 继续下一个 ready 任务；NEEDS_HUMAN 立即停止，等待人工介入
- 失败任务不提交残留代码，防止污染后续任务
- 每轮完成数量取决于任务复杂度和 OpenCode 执行时间

## 运行预算与测试策略

- OpenClaw `自动开发循环` cron 必须使用 Gateway `command` payload 直接运行 `bash scripts/auto_dev_loop.sh 2>&1`，不得再使用 isolated Agent 解释脚本输出或二次派发 OpenCode。任务解析、OpenCode、测试、Codex review、提交和状态回写均由脚本单独负责。
- cron 总预算为 `14400s`（4 小时），无输出看门狗为 `2100s`（35 分钟），输出上限为 `1048576` bytes。无输出窗口必须大于单轮 OpenCode 的 `1800s`，避免正常复杂任务被 Gateway 提前终止。
- command payload 固定 `cwd=/Users/maybee/TradingAgents-AShare`，最小 `PATH` 必须包含 `/opt/homebrew/bin`，以保证 `opencode`、`codex` 和 Homebrew 工具可见。调度层本身不调用模型、不读取任务文件、不使用搜索工具。
- 单轮 OpenCode 默认预算：`AUTO_DEV_OPENCODE_TIMEOUT_SECONDS=1800`（30 分钟）。超时后任务直接进入 `NEEDS_HUMAN`，不再等待外层 cron 强杀。
- 单条测试命令默认预算：`AUTO_DEV_TEST_TIMEOUT_SECONDS=900`（15 分钟）。
- 任务写明验收命令时，自动开发只跑任务声明的命令。
- 任务未写明验收命令时，默认只跑 smoke：`pytest tests/test_api_smoke.py tests/test_runtime_tier_contract.py -q --tb=short`。
- 需要全量回归时，由人工或夜间专门任务显式设置 `AUTO_DEV_FULL_TESTS=1`，此时默认命令才切换为 `pytest tests/ -q --tb=short`。
- 跨后端/前端/数据库的大任务应拆分；如果必须合并，任务描述中必须写清专项测试，避免每轮都落入全量 pytest。

## 自动开发允许做的事

- 从下方"当前任务池"中挑选标记为 `[ready]` 的任务
- 每轮开发前先执行 `T-000 自动开发巡检基线`
- 如果没有 `[ready]` 任务，进入 `REQUEST_TASKS` 模式，只生成候选任务草案，不写代码
- 单个任务控制在 1-2 个 commit 内完成
- 补测试、修 bug、优化过滤逻辑
- 更新 DEVLOG.md（只追加，不重排历史）
- 跑测试验证

## 自动开发禁止做的事

- 不改 `tradingagents/prompts/`
- 不改 TA 多 Agent 核心裁判逻辑（risk_manager/research_manager 的核心流程）
- 不改生产数据库 schema（只能新增 tradeflow 表）
- 不自动推送飞书
- 不自动跑全市场扫描
- 不输出买入/卖出强建议
- 不调用 DeepSeek 大模型做开发
- 不删除现有测试
- 不跨任务做大重构
- 不自由发挥做不在任务池里的功能
- 不把 `REQUEST_TASKS` 草案自动改成 `ready`
- **不跳过独立复审** — 任何代码 commit 之前必须取得独立复审 PASS，无论自动还是手动（2026-06-04 教训：手动恢复测试失败时漏了 PERF-004 和 DATA-P1-SOURCE-GAP-AUDIT 的 review）。Codex 订阅停用期间（2026-12-07 起）通道是 ZCode 内的 `independent-reviewer`，判定以 `scripts/parse_independent_review.py` 为准；`scripts/auto_dev_loop.sh` 仍内置 `codex review`，停用期间不得启动

## 无任务时的 REQUEST_TASKS 协议

当 `./scripts/auto_dev_loop.sh --dry-run` 输出没有可开发任务时，OpenClaw 不应空转，也不应自由发明任务后直接开发。它必须进入 `REQUEST_TASKS` 模式：

1. 只读检查 `docs/TASKS.md`、`docs/DEVLOG.md`、`docs/AUTO_DEV_PLAN.md`、最近 10 个 commit 和当前 git status。
2. 输出 1-3 个候选任务草案，格式必须包含：任务编号建议、优先级、背景、修改范围、验收命令、禁止事项。
3. 候选任务状态只能是 `proposed`，不能是 `ready`。
4. 若需要 Codex 参与，可调用一次低成本任务规划请求，例如：

```bash
codex exec -s read-only "请只读检查 TradingAgents-AShare 当前任务池和最近提交，提出 1-3 个 proposed 任务。不要修改文件，不要运行股票分析，不要调用外部数据源。"
```

5. OpenClaw 将候选任务写入日报或 `docs/task_requests/YYYY-MM-DD.md`，等待孟或 Codex 确认后，才允许把其中任务转入 `docs/TASKS.md` 的 `ready` 状态。

`REQUEST_TASKS` 的目标是避免自动开发空转，同时避免没有人确认的需求被自动开发。

## 任务运行日志与审计链路

自动开发的每一个任务都必须形成独立运行档案，便于回查"谁领了任务、怎么开发、测试结果、谁审核、为什么通过或打回"。

### 固定目录

每次 `./scripts/auto_dev_loop.sh` 非 dry-run 执行时，必须创建：

```text
docs/task_runs/<TASK_ID>-YYYYMMDD-HHMMSS/
```

目录内至少包含：

- `task.md`：任务 ID、标题、优先级、领取时间、当时 git HEAD、验收命令
- `prompt-round<N>.md`：每轮交给 OpenCode 的完整任务说明或修复说明
- `opencode-round<N>.txt`：每轮 OpenCode stdout/stderr，持久化前做 API key 脱敏
- `tests-round<N>.txt`：每轮测试命令、完整测试输出、退出码
- `codex-review-round<N>.txt`：每轮 Codex review 输出
- `summary.md`：最终状态、轮次、测试结果、review 结论、运行档案路径

### 通过任务

任务通过时，运行档案必须随同代码、测试、`docs/TASKS.md`、`docs/DEVLOG.md` 一起提交。`docs/DEVLOG.md` 必须写入运行档案路径。

### 失败任务

任务失败或超过修复轮次时，不允许自动提交代码。运行档案和 `docs/DEVLOG.md` 可以留在工作区，下一轮自动开发必须因为工作区不干净而停止，等待孟/Codex 先看失败日志并决定修复、回滚或重新派单。

### Codex 审核职责

Codex 审核时不只看 diff，还要同时检查：

1. 任务是否来自 `docs/TASKS.md` 且状态为 `ready`
2. 是否存在对应 `docs/task_runs/` 运行档案
3. OpenCode 日志是否显示越权行为，例如改 prompts、写生产 DB、跑全市场扫描、调用 DeepSeek
4. 测试日志是否与任务声明一致，有无只跑无关测试
5. Codex review 是否保存到 `docs/reviews/` 和任务运行目录
6. `docs/TASKS.md`、`docs/DEVLOG.md` 是否在 commit 前完成
7. 提交范围是否聚焦，没有临时文件、运行产物、生产数据、密钥

### 布置任务职责

任务池新增任务时必须写清：

1. 背景和目标
2. 允许修改的文件范围
3. 禁止事项
4. 验收命令
5. 完成后需要更新的文档
6. 是否允许接入外部数据源或调用模型
7. 是否需要人工确认后才能继续下一阶段

没有写清验收命令的任务，自动开发只能按默认 smoke 测试执行，不能自行扩大到全量 pytest、全市场扫描或深度 TA。

### 强制独立复审规则（2026-06-04 制定，2026-12-07 调整通道）

**任何代码 commit 之前，必须先取得独立复审 PASS。**

判定口径：复审报告原文加 `scripts/parse_independent_review.py` 的判定，退出码 0 才算 PASS；FAIL、UNKNOWN 都不允许提交。主会话和执行器都不得改判。

当前通道（Codex 订阅停用期间，2026-12-07 起）：ZCode 内的 `independent-reviewer` 子代理（GLM-5.4、只读、全新上下文），流程见 `.zcode/rules/tradingagents-development.md`。Codex 订阅恢复后是否切回 `codex review`，由用户指定；未指定前沿用当前通道。

适用范围：
- 自动开发循环：`scripts/auto_dev_loop.sh` 仍内置 `codex review`，停用期间不得启动；恢复自动循环前须先把它的复审步骤接到当前通道
- 手动恢复测试失败后的提交
- 主控/OpenClaw/OpenCode/ZCode 任何一方的提交。ZCode 之外的执行器没有该子代理，提交前须由用户在 ZCode 里派发复审，或等待 Codex 恢复
- bugfix、hotfix、半成品收尾

不可跳过的情况：
- 测试失败后手动修代码 → 必须 review
- 半成品收尾 → 必须 review
- 紧急修复 → 必须 review

唯一豁免：
- 纯文档/纯配置变更（无 .py/.ts/.tsx 文件改动）可标记 PASS_DOC_ONLY

漏 review 的后果：
- 任务标记 NEEDS_HUMAN，停止执行，等待人工介入
- 不允许 commit（PASS_UNREVIEWED 已于 2026-06-04 删除）

**教训来源**：2026-06-04，PERF-004 和 DATA-P1-SOURCE-GAP-AUDIT 因手动恢复测试失败时跳过了 review，被孟发现后补救。

## 任务优先级

### P0 — 自动开发基础设施（当前最高优先）

```
[done] INF-001: 自动开发任务领取锁与 in_progress 状态流转 (54a8292)
[ready]       M-002: 任务运行档案索引与夜间日报聚合
[done]        N-004: A股特化信号标签 — commit 7fb535f
```

### P0.5 — 自动开发巡检（固定前置）

```
[ready]    每轮开发前巡检 git 状态、敏感文件、测试健康、token/API 消耗风险
[ready]    每轮开发后复核 diff、测试、DEVLOG、运行产物
[ready]    定时任务/后台进程/token 消耗风险巡检
```

### P1 — 选股策略核心（当前最高业务优先级）

> 原则：后面分析再细，也不能弥补第一步选错股票。TradeFlow 的第一目标是提高候选池质量，让 TA 深度分析只消耗在真正值得分析的票上。

```
[ready]   S-001: 政策版本因子进入 TradeFlow 候选池
[ready]   S-002: 叙事质量评分，区分普通事件与可传播主线
[ready]   S-003: 水下风险标签，给候选池做风险降权
[ready]   S-004: 候选股博弈平衡解释
[blocked] S-005: 选股优先级整合与 need_deep_ta 门槛重排
```

### P1 — 真实事件源（支撑选股策略）

```
[done]    接入 akshare 公告接口（沪深公告、业绩预告、回购、增持） — commit b5131cd
[done]    N-001: 将 fetch_daily_events 接入 generate_daily_plan / candidate_engine — commit 3b232a3
[blocked] 接入东财新闻关键词匹配（先完成 S-001/S-002 后再补，避免先扩源后低质入池）
[blocked]  飞书 webhook 推送（需孟确认推送格式）
[blocked]  全市场 Discovery（需事件源先跑通）
```

### P1 — Simon 实践吸收（数据源 + A股标签）

```
[done]     N-002: cn_astock provider 验收与 TradeFlow fallback 接入 — commit a0770bb
[done]     N-003: cn_astock raw_evidence 溯源接入 — commit dd63bca
[done]     N-004: 政策/游资/解禁 A股特化标签先入 TradeFlow — commit 7fb535f
[done]     N-005: 最终执行层 schema 化最小实现 — commit 4ec69ec / dd717ca
```

### P1.5 — 小范围 Discovery

```
[ready]    行业池：按申万二级行业扫描（先做 1-2 个行业试点；排在 S-001~S-004 之后）
[ready]    资金异动池：主力资金净流入 Top N（排在 S-001~S-004 之后）
[ready]    M-008: 数据源健康检查与 fallback 可观测性
[blocked]  M-003: TradeFlow universe 管理器（需 S-005 后统一字段）
[blocked]  M-004: TradeFlow 策略权重与阈值配置（需 S-005 后统一权重）
[blocked]  全市场扫描（需先验证小范围逻辑）
```

### P2 — 盘中 Observe

```
[blocked]  M-005: 盘中低频触发（每 30 分钟检查一次候选池触发价）
[blocked]  M-006: 触发后门控调用 TA 深度分析
[blocked]  M-009: TradeFlow 前端观察池面板
[blocked]  M-010: 飞书/通知链路人工确认版
```

### P3 — 盘后 Review

```
[blocked]  M-007: 盘后复盘：今日命中率、误报率
[blocked]  策略权重自动调整
[blocked]  周度/月度统计
```

## 验收标准

### TradeFlow 相关

1. 候选是否站在政策版本、产业叙事、事件或资金逻辑上，而不是只有裸技术形态
2. 候选是否虚假命中
3. 过滤原因是否准确（流动性差/无策略命中/ST/数据缺失）
4. 事件是否串票（event_overrides 按 symbol 过滤）
5. 政策标签、叙事评分、水下风险和博弈平衡是否有原始证据
6. 触发价/失效价是否被覆盖（primary_strategy 保护）
7. need_deep_ta 是否合理，是否优先给到多类信号共振的票
8. 是否输出强买卖词（禁止）

### TA 深度分析相关

1. 未持仓是否 WAIT（非 HOLD）
2. Buy/Risk Level 是否合理
3. 执行质检区是否落地
4. 强动作门禁是否生效
5. raw_evidence 是否传递
6. 模型冲突是否被正确处理
7. 止损价是否污染未持仓报告

### 通用

1. 有没有遵守 AGENTS.md
2. 有没有误改生产数据库/prompts/logs/eval_results
3. diff 是否聚焦
4. 代码逻辑有没有 bug
5. 测试是否覆盖关键边界
6. 是否真的解决任务，而不是只做表面改动
7. 是否需要补测或回滚

## 日报格式

OpenClaw 每天自动开发后，输出以下格式：

```markdown
## 自动开发日报 YYYY-MM-DD

### 巡检结果
- Git 状态
- 敏感文件/生产数据库/prompts/logs/eval_results 风险
- token/API/定时任务消耗风险

### 今日任务
- 选了什么任务
- 为什么选这个任务

### 修改清单
- 改了哪些文件
- 每个文件改了什么（一句话）

### 测试结果
- 跑了哪些测试
- 结果（passed/failed）

### Commit
- commit hash
- commit message

### 风险
- 有没有风险
- 需要确认什么

### 建议
- 是否建议 push
- 下一步建议
```

## 固定节奏

```
每天 20:00    OpenClaw 自动开发（从任务池挑 [ready] 任务）
次日白天      孟拿日报发 review，白天主要做人审、决策和人工协作开发
review 通过   孟决定 push
review 不通过 孟把修改意见丢回 OpenClaw/OpenCode
```

## 版本

- v1.0 — 2026-05-25 初始版本
