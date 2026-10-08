# AUTO-009 运行档案 — 人工阻塞状态解析 fail-closed 补修

- **任务卡**：docs/TASKS.md `### AUTO-009: 人工阻塞状态解析 fail-closed 补修（P1）`
- **开始时间**：2026-10-08（用户授权一小时补修包第 1 项）
- **上游审计**：2026-10-02 项目审计 F10

## 根因

`scripts/task_dependency_resolver.py::_classify_status` 在状态含
"blocked"/"等待" 时，**完成词检查（✓/闭环/已由）先于人工标记检查**：
`blocked-human — NEEDS_HUMAN，等待人工确认闭环` 命中 "闭环" 被判
`done` → 进入 done_ids → 下游 `blocked-auto + auto_release=true` 子任务
绕过人工门禁被释放/领取。

## 修复（# [AUTO-009] explicit_blocked_status_precedence）

blocked 分支内优先级重排：

1. 人工阻塞标记（blocked-human/blocked_human/needs_human/need_human/
   人工/战略暂停/strategic/human）最优先 → `blocked_human`，绝不因
   说明词判 done；
2. 显式 blocked-auto 标记次之 → `blocked_auto`，说明词完成语不能让它
   提前算 done（只能按真实依赖释放）；
3. 无人工、无显式 blocked-auto 标记的 `blocked — 已由 X 闭环` 保留为
   历史完成写法兼容（既有用例 `test_done_via_closure_status` 钉死）。

## 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 71 passed（54 项既有 + 9 项新增；5 项 ShellIntegration 夹具缺 guard 为记录在案的预存问题，与本任务无关，未触碰真实脚本环境） | 0 |
| `task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（修复前后各一次 + 重复两次） | 解析聚合不变（done 307/324，零误伤）；输出逐字节一致（幂等） | 0 |
| `git diff --check` | 干净 | 0 |

## 新增回归（TestExplicitBlockedStatusPrecedence，9 项）

1. F10 原样复现：父 blocked_human、不进 done_ids
2. F10 下游不可领取（pick_next 为 None）
3. release 命令对人工阻塞父任务不释放子任务（tmp 文件断言）
4. blocked-auto 描述带完成词 → 仍 blocked_auto、不可领取
5. 真实前置 done 后该 blocked-auto 才被释放（tmp 文件 RELEASED 断言）
6. 标题完成词（已闭环 ✓）vs 显式 blocked-human → 阻塞获胜
7. 正常 done 父任务 + blocked-auto 子任务既有放行不变（pick + release）
8. 历史完成写法兼容明确用例（无人工标记仍 done）
9. 重复解析幂等

## 边界说明

- 3 个 ShellIntegration 夹具缺 guard 失败为预存问题（5651e14 引入
  guard 未更新 fixture），任务卡明确不得掩盖也不得据此改真实脚本环境。
- 只改 resolver 与测试文件，未触碰其它任务状态、自动开发脚本超时/
  模型配置、真实调度配置。

## Review 状态

待独立复审（GLM-5.3，按用户指定工作流）。PASS 前不标 done、不进入
SCORE-005A。
