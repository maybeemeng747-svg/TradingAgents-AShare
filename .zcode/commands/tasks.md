---
description: 查看或连续执行 TradingAgents-AShare 的 ready 任务
argument-hint: 留空查看；run 连续开发；TASK-ID 执行指定 ready 任务
---

# /tasks - TradingAgents-AShare 任务入口

先确认当前工作区根目录是 `/Users/maybee/TradingAgents-AShare`，并读取：

```text
.zcode/rules/tradingagents-development.md
AGENTS.md
docs/project-overview.md
docs/TASKS.md
docs/DECISIONS.md
docs/DEVLOG.md
```

必须先运行：

```bash
git status --short --branch
```

若工作区存在来源不明的修改，输出 `NEEDS_HUMAN` 并停止。工作区干净时再运行：

```bash
.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md
```

dry-run 报告末尾的 `Blocking problems` 一节非空，或 `claim` 退出码非 0：只汇报并停止，不回退旧 picker、不自行改任务元数据。

## 任务状态与人工门禁（ADR-008）

- 机器权限只来自两处：状态行的有界前缀（`ready` / `in_progress` / `blocked-auto` / `blocked-human` / `done` / `proposed`）和任务卡里的精确布尔字段 `- **human_gate**：true|false`。状态说明、标题里的任何文字都不产生、也不解除权限。
- `human_gate：true` 表示人工门禁未解除：不能领取、不能自动释放、不能当作已完成的依赖。缺失、重复、非法值、与状态冲突（done+true、ready+true、blocked-human+false）一律按不可用处理，不默认 false。
- 可领取 = `human_gate：false` + 依赖全部是“done + false” + 候选及其传递依赖闭包内没有缺依赖 / 循环 / 重复 ID / 元数据诊断，并且状态是 `ready`，或是 `blocked-auto` 且 `auto_release：true`（后一种会被 claim 直接输出，不必先等 release 改写）。另沿用工具新旧的 picker 排除规则：`EXCLUDE_IDS`、`EXCLUDE_ID_PREFIXES` 里的卡，标题含 `EXCLUDE_KEYWORDS` 里的词或含 done、✓ 的卡，不会被 claim 输出。字段行只认卡片开头那一段顶层列表；开头列表里的规范字段行之外，长得像字段的行（含夹在列表里的近似写法）会记诊断 `stray_field_line`、卡片不可用（done 卡在 `####` 或 `---` 之后保留的旧字段行只提示，`human_gate` 不提示），细则见规则文档。
- 写状态（主会话）：NEEDS_HUMAN 写 `blocked-human — NEEDS_HUMAN…` 并把字段设为 `true`；只有用户明确授权解除门禁时才改回 `false`；测试与独立复审 PASS 后才写 `done`，此时字段必须是 `false`。不得自行清除 `true`。
- 新卡：`proposed` 可以不写字段；提升为 `ready` 时必须显式写 `human_gate：false`。旧卡缺字段只能只读展示；补字段走 `task_dependency_resolver.py migrate` 的逐卡审计，不手工批量补 false。
- `release --task-id X` 只接受已记录 `done` 且 `human_gate：false` 的 X；退出码非 0 就停止，按 NEEDS_HUMAN 汇报，不继续领取（循环脚本里对应的是停止整批、结果记为 `RELEASE_BLOCKED`）。
- 循环脚本在领取与收尾时经解析器的 `write-status` 写状态（写 `blocked-human` 时字段置 true，其它状态要求字段已是且仅有一条 false，否则拒绝写入；过期锁恢复除外；释放时的翻转由 `release` 子命令完成）；主会话手改状态行时保持状态与字段同步。`migrate` 对状态说明里写明人工门禁的 `ready` / `blocked-auto` 卡只列未决、不写字段。

## 无参数

- 只读汇总总任务、done、ready、blocked-auto、blocked-human 和 unknown 数量。
- 列出实际可领取任务及依赖；`Cards without human_gate` 与 `Metadata-invalid cards` 两节里的卡只展示、不可领取（缺字段不等于没有门禁）。
- 没有 ready 时输出 `NO_READY_TASKS`，不得写代码或自行释放任务。

## 参数为 TASK-ID

- 仅当该任务当前为 `ready`、`human_gate：false` 且依赖满足时执行。
- 严格按项目规则完成实现、测试、运行档案和独立复审（`independent-reviewer`，见 `.zcode/rules/tradingagents-development.md`「模型分工」）。
- 非 ready、依赖不满足或存在状态冲突时停止，不擅自改状态。

## 参数为 run

- 进入连续模式，按 P0 到 P3、同优先级按文档顺序领取。
- 一次只处理一个任务并完成测试与独立复审闭环。
- PASS 后选择性提交并重新读取任务池；失败、UNKNOWN、超时、额度或配置异常立即停止。
- 不自动 push，不调用 live LLM，不写生产数据库，不修改知识库或其他项目。

用户参数：
$ARGUMENTS
