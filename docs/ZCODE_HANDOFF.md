# Z Code 项目交接

## 打开项目

当前机器没有可用的 `zcode` shell 命令，因此使用 Z Code 桌面客户端：

1. 在 Z Code 选择“打开文件夹/项目”。
2. 选择 `/Users/maybee/TradingAgents-AShare`，不要只选择 `docs/`、`frontend/` 或单个文件。
3. 为该目录新建会话。
4. 输入 `/tasks`。项目级命令会先检查 Git 状态，再读取项目规则和任务池。

## 第一次交接提示词

可直接发送：

```text
你现在接管 TradingAgents-AShare 的开发编排工作。当前工作区必须是
/Users/maybee/TradingAgents-AShare。先执行 /tasks，只读核对 git 状态、项目规则和
docs/TASKS.md；没有 ready 任务就停止，不要自行创建或释放任务。按「模型分工」执行：
你（主会话，GLM-5.4）负责规划、核验与结论，实现派给 flash-worker（GLM-5.3-Flash），
独立复审派给 independent-reviewer（GLM-5.4，只读）。脏树来源不明、review UNKNOWN/超时/配置失败要
立即停止为 NEEDS_HUMAN；测试失败或 P0/P1/P2 finding 按规则修复并重新复审，最多两轮，仍不通过才停止。
复审结论以复审报告原文加 scripts/parse_independent_review.py 的判定为准，你无权改判。不得自动 push、
不得读取或输出密钥、不得写生产数据库、不得修改 prompts。用户明确说“开始连续开发”后再执行 /tasks run。
```

## 连续开发

任务池出现 `ready` 任务后（人工解除门禁，或上游任务 PASS 后自动释放），发送：

```text
/tasks run
```

Z Code 应按以下闭环逐项执行：

```text
clean tree
  -> 读取一个 ready 任务
  -> in_progress + 运行档案 + 派发说明
  -> flash-worker 实现（GLM-5.3-Flash）
  -> 守卫：HEAD/暂存区未变、红线快照一致、改动只在允许路径 → 主会话读 diff、重跑隔离测试
  -> 更新 DEVLOG 与运行档案
  -> 取范围指纹与 protected 快照 → independent-reviewer 独立复审（GLM-5.4，只读）→ 守卫：HEAD/暂存区未变、范围指纹与红线快照一致
  -> 报告原文存 docs/reviews/ → parse_independent_review.py 判定
  -> PASS 后选择性提交并标 done（index 核对加 --allow-extra 豁免收口文档 docs/TASKS.md、docs/DEVLOG.md、运行档案；出现 UNREVIEWED_STAGED 即停）
  -> 释放满足依赖的下一项
  -> 重新检查 clean tree
```

任何一项失败都停止整批，不带病进入下一项。

## 当前注意事项

- 2026-12-07：Codex 订阅停用，独立复审改为 ZCode 内 `independent-reviewer`（GLM-5.4）子代理，实现改为 `flash-worker`（GLM-5.3-Flash）子代理，定义在 `.zcode/agents/`，分工细则见 `.zcode/rules/tradingagents-development.md`「模型分工」。`scripts/auto_dev_loop.sh` 仍依赖 `codex review`，停用期间不要启动。改动 `.zcode/agents/` 后先各派一次只读冒烟确认子代理已加载（2026-12-07 实测新建定义会热加载进当前会话；派发报 agent type not found 时新开会话）。
- 2026-12-09：任务卡新增机器字段 `human_gate`（ADR-008）。人工门禁、可领取条件、状态写入协议与释放规则见 `.zcode/rules/tradingagents-development.md`「任务状态与人工门禁」；解析器缺失时不再回退旧 picker，`claim` 或 `release` 退出码非 0 即停止。
- 2026-12-10：字段行规则补严——缩进的代码块、HTML、标题行会终止开头列表；列表之外长得像字段的行不再静默忽略（记诊断 `stray_field_line`，卡片不可用；done 卡历史说明里的旧字段行只提示）。细则仍见规则文档「任务状态与人工门禁」。
- 2026-12-14：AUTO-009 已由孟特批放行入库（`dc9f7fd`），复审结论仍是 FAIL，三条 P2 记为已知残余（见 `docs/TASKS.md` 的 AUTO-009 卡、规则文档「任务状态与人工门禁」里的残余说明与 `docs/DECISIONS.md` ADR-008）。写卡时状态、依赖、门禁三行用规范写法，不放在 done 卡的附属文字里。自动开发每天 14:00–18:00 不开工，见 `AGENTS.md`「自动开发避开高峰时段」。
- 2026-09-10 已释放 C-001-R1，后续七项按 `docs/TASKS.md` 新批次依赖领取；每次启动仍须重新运行解析器核对实时状态。
- 连续开发会增加本地提交，push 仍由用户决定。
- 重复任务详情已改为历史说明；历史实现提交不等于补修验收通过，按 `-R1` 当前任务卡执行。
- 本仓库旧 `auto_dev_loop.sh` 仍派发 OpenCode，`/tasks run` 是 Z Code 会话指令，尚无已验证的 Z Code 自动调度桥。开始前需确认无其他执行器且当前夜间循环不会同时写同一工作树；无法确认时先停在只读交接。
- 知识库研究评分任务属于 `/Users/maybee/Documents/knowledge`，不要在本项目里改写知识库评分公式或正式快照。
