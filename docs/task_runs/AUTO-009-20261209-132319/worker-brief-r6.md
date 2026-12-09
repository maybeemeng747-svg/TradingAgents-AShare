# AUTO-009 实现工返工说明 r6（claim 调用点的失败传播：显式守卫 + 用例）

工作区：`/Users/maybee/TradingAgents-AShare`。r5 的交付主会话已核验（四个测试文件 129 / 238 / 53 / 6，合计 426 条全绿）。这一轮是主会话做变异抽查时发现的一处真缺口，改动很小，不要顺手重构。

## 背景（主会话在仓库外副本上复现过的事实）

`scripts/auto_dev_loop.sh` 的主循环里，领取这一行是：

```bash
TASK_LINE=$(parse_ready_tasks)
```

claim 失败能停住批次，靠的只是 `set -e` 对“赋值里的命令替换失败”生效。把这个失败在函数里吞掉（给 `python3 "$DEP_RESOLVER" claim …` 加 `|| true`），426 条用例仍然全绿；实际行为是：批次以空的 `TASK_ID` 继续往下走，打印 `Selected task: [ ] :`，建出任务号为空的运行档案 `docs/task_runs/-20261209-211620/task.md`（内容 `- Task:  - `、`- Status: CLAIMED`），直到 `update_task_status "in_progress — claimed …"` 因为找不到空任务号而失败才退出码 1。TASKS.md 没被改，但留下了垃圾档案，最后的报错（`TASKS.md: task  not found`）把真正的原因（解析器的阻断诊断）盖住了。

另外，`set -e` 在条件上下文里会被 bash 忽略（本卡修复时在 `mark_done_and_release` 上已经踩过一次）。领取这一行的失败传播不应该只依赖它。

## 要做的改动

### 1. 循环脚本：领取调用点的显式守卫（只改这一处）

把

```bash
TASK_LINE=$(parse_ready_tasks)
```

改成（注释标 `# [AUTO-009] explicit_human_gate`，写清楚为什么：claim 失败必须在这里显式停住，不依赖 `set -e`；输出为空同样视为失败，因为解析器要么输出 `NONE|||`，要么输出一行任务，绝不会成功时输出空）：

```bash
TASK_LINE=$(parse_ready_tasks) || { err "[AUTO-007] claim failed; stopping batch for human review"; exit 1; }
if [ -z "$TASK_LINE" ]; then
    err "[AUTO-007] claim returned nothing; stopping batch for human review"
    exit 1
fi
```

其后的 `TASK_ID=` 等赋值与 `if [ "$TASK_ID" = "NONE" ]` 分支保持不变。不改脚本的其它任何地方（超时、模型、调度配置一律不碰）。

### 2. 测试

**`tests/test_auto009_loop_e2e.py`**

- 扩展 `test_scenario_3_claim_failure_is_not_none`（池里有 ready+true 冲突卡，claim 退出码 1）：在现有断言之外再加两条——`"Selected task:" not in result.stdout`；`(repo / "docs" / "task_runs")` 目录为空（没有建出任何运行档案）。这两条在“claim 失败被吞掉”的变异下必须变红。
- 新增场景 7（命名与现有风格一致，例如 `test_scenario_7_claim_empty_output_stops_batch`）：用 `_make_e2e_repo` 建好仓库后，把仓库里的解析器副本覆盖成一个什么也不打印、退出码 0 的桩（例如 `#!/bin/sh\nexit 0\n`，记得 `chmod 0o755`），池里放一张正常的 ready + false 卡。断言：退出码非 0；输出含 `claim returned nothing`；`"Selected task:" not in` stdout；`docs/task_runs` 为空；TASKS.md 逐字节不变。删掉第 1 步里的空输出守卫，这条必须变红。
- 更新文件头部的场景说明。

**`tests/test_auto009_human_gate.py`**

- 在现有的调用点静态钉那组用例里加一条：真实脚本里 `TASK_LINE=$(parse_ready_tasks)` 这一行后面带着 `|| { … exit 1; }` 守卫（按你现有静态钉的写法，匹配到那一行并断言其形态；不要用会误匹配注释行的宽松模式）。

## 允许修改的路径（仅此三个）

- `scripts/auto_dev_loop.sh`（只改上面第 1 步那一处）
- `tests/test_auto009_loop_e2e.py`
- `tests/test_auto009_human_gate.py`

不改解析器、不改其它测试文件与文档。不 `git add`、不提交、不 stash。

## 必须真实施加并回报的变异

在 `/tmp` 副本上施加（不要在真实工作区留下改动），各写明哪条用例变红：

- (a) `parse_ready_tasks` 里的 claim 命令加 `|| true` → 场景 3 的新断言、场景 7 变红。
- (b) 把 `TASK_LINE=$(parse_ready_tasks) || { … exit 1; }` 的 `|| { … }` 整段删掉 → 静态钉变红；并说明端到端用例是否也变红（这一条单独施加时，顶层的 `set -e` 仍会拦住真实的 claim 失败，所以端到端不变红是正常的，如实写）。
- (c) 守卫里的 `exit 1` 改成 `exit 0`（第一处）→ 场景 3 变红（退出码必须非 0）。
- (d) 删掉空输出守卫（`if [ -z "$TASK_LINE" ] … fi` 整段）→ 场景 7 变红。

没有真施加就写“未验证”。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
bash -n scripts/auto_dev_loop.sh
git diff --check
```

四个文件都要全绿（基线 129 / 238 / 53 / 6；这一轮只会增加）。

## 回报格式（如实，命令与退出码照抄）

1. 改了哪些文件、每处改动的位置（行号）；确认除第 1 步那一处外没有改循环脚本的其它地方。
2. 四条测试命令的退出码与汇总行；`bash -n` 与 `git diff --check` 的退出码。
3. 四个变异的实际结果（哪条用例变红；没变红的如实写）。
4. 任何偏离或未完成之处。做不完回报 `PARTIAL`。
