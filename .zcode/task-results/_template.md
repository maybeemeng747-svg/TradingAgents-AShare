---
task_id: TASK-ID
status: needs_review
commit: ""
independent_review: not_run
---

# Z Code 任务回执

## 修改文件

-

## 测试与静态检查

- 命令：
- 退出码：
- 结果：

## 独立复审

- 复审员：`independent-reviewer`（GLM-5.4，只读，全新上下文）
- 报告原文：`docs/reviews/<TASK_ID>-<YYYYMMDD>-independent-review.md`
- 判定：`scripts/parse_independent_review.py <报告原文>` 的标准输出与退出码
- 结果：`NOT_RUN | PASS | FINDINGS | UNKNOWN`（解析器 FAIL 记为 FINDINGS）
- 档案：

## 遗留风险

-

## 状态迁移

- TASKS.md：
- 下游释放：
- 是否 push：false
