# AUTO-009 修复轮 4 —— 实现工派发说明（第 1 轮）

你是本任务的实现工。本说明是唯一规格；照做，不要自行扩范围。返回值是待核验声明，主会话会自己读 diff、重跑测试并做变异抽查。

## 0. 背景与硬约束

任务卡：`docs/TASKS.md` 的 `### AUTO-009`；设计决策：`docs/DECISIONS.md` 的 ADR-008（必读）。
前三轮用“词表匹配状态说明文字”判人工门禁，每轮都被复审用新措辞绕过。本轮改为：**机器权限只来自显式字段**——状态行的有界前缀 + 精确布尔 `human_gate`；说明文字和标题一律不产生、也不解除机器权限。

只允许改这 4 个文件（第 4 个是新建）：

1. `scripts/task_dependency_resolver.py`
2. `scripts/auto_dev_loop.sh`
3. `tests/test_auto007_dependency_aware_claim.py`
4. `tests/test_auto009_human_gate.py`（新建）

禁止：
- 不碰 `docs/TASKS.md`、其它 docs、其它脚本、其它测试；真实任务池迁移由主会话做。
- 不做任何 git 写操作（add / commit / stash / checkout / reset / restore）。
- 不在真实工作区运行 `scripts/auto_dev_loop.sh`；测试里只能在 tmp 仓库运行它的副本。
- 测试一律经 `scripts/isolated_pytest.sh`，不跑全量 `tests/`。
- 不读写生产库、不调用任何模型 API、不读任何凭据文件。

代码标注：新增/改写的门禁逻辑处加注释 `# [AUTO-009] explicit_human_gate`（解析器顶部与循环脚本各至少一处，关键函数处也标）。

测试命令（都要跑，报告退出码与计数）：

```bash
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'TestShellIntegration'
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q
bash -n scripts/auto_dev_loop.sh
git diff --check
```

基线：第一条现在是 `90 passed`；第二条现在 3 failed / 2 passed（夹具缺 `scripts/primary_worktree_guard.sh`，预存问题）。本轮要把夹具补好，让第二条全绿——只能改测试夹具，不能改真实脚本环境来迁就测试。

---

## 1. 解析器 `scripts/task_dependency_resolver.py`

只用标准库；保持 `from __future__ import annotations`；不用 3.9+ 独有语法（系统 `python3` 会直接跑它）。

### 1.1 状态分类 `_classify_status`（替换现有全部词表逻辑）

只认有界显式前缀，大小写不敏感（先 `strip().lower()`）：

| 前缀 | kind |
|---|---|
| `done` | `done` |
| `in_progress` | `in_progress` |
| `proposed` | `proposed` |
| `ready` | `ready` |
| `blocked-auto` | `blocked_auto` |
| `blocked-human` | `blocked_human` |

边界规则沿用现有的 `(?:\b|\s|[-—:：])`（前缀后是结尾、空白、`-`、`—`、`:`、`：` 之一才算前缀）。其它一切 → `unknown`，包括：空串、裸 `blocked …`、`blocked — NEEDS_HUMAN…`、`等待 X 闭环`、`doneish`。**前缀后的任何文字都不改变结果**（删掉 ready 分支里 `blocked|等待|人工|…` 软词表，删掉 blocked 分支里的人工词表）。

### 1.2 `human_gate` 与元数据诊断（`parse_tasks`）

新增正则（字段名不区分大小写，值必须精确）：

```python
_HUMAN_GATE_RE = re.compile(r"-\s+\*\*human_gate\*\*\s*[：:,]+\s*(.*?)(?:\n|$)", re.IGNORECASE)
```

`Task` 末尾追加两个字段（保持既有字段顺序与默认值不变）：

```python
    human_gate: bool | None = None   # 只认精确小写 true / false
    issues: tuple[str, ...] = ()     # 元数据诊断；非空即不可领取、不可释放、不可作已完成依赖
```

每张卡按下面顺序解析，产出 `human_gate` 与 `issues`：

- 状态行、`depends_on` 行、`auto_release` 行、`human_gate` 行各计数（状态/depends_on/auto_release 用“只匹配字段名+冒号”的宽松正则计数，取值仍用现有严格正则取第一项）。
- 某字段行数 > 1 → `issues` 追加 `status_duplicate` / `depends_on_duplicate` / `auto_release_duplicate` / `human_gate_duplicate`。**不静默采信第一项**：有重复即视为不可用（取值仍可保留第一项，但 `issues` 非空会挡住一切机器动作）。
- `human_gate` 行数 == 1：值 `.strip()` 后 `== "true"` → `True`；`== "false"` → `False`；其它（`True`、`TRUE`、`yes`、`1`、空、`true（…）`、带引号等）→ `None` + `issues` 追加 `human_gate_illegal`。
- `human_gate` 行数 == 0：`None`，不算 issue（缺失由下游按“不可用”处理，不在这里报错）。
- 状态冲突 → `issues` 追加 `human_gate_conflict`：`done + True`、`ready + True`、`blocked_human + False` 三种。其它组合（in_progress/proposed/blocked_auto/unknown × true/false）不报冲突。

不改：优先级解析、`depends_on` 取值解析、`_TEST_CMD_RE`、`_is_dev_task`（含标题排除）、`is_gating_task`、`order_candidates`、`_flip_status_to_ready`、`find_missing_deps`、`detect_cycles`、`unsatisfied_deps`。

### 1.3 依赖满足 `collect_done_ids`

```python
return {t.task_id for t in tasks if t.status_kind == "done" and t.human_gate is False and not t.issues}
```

### 1.4 `is_claimable(task, done_ids)`（签名不变）

按顺序：

1. `_is_dev_task` 为假 → `(False, "excluded by picker rules")`
2. `task.issues` 非空 → `(False, "metadata_invalid:" + ",".join(task.issues))`
3. `task.human_gate is not False` → `(False, "human_gate_true")` 或 `(False, "human_gate_missing")`
4. `ready`：依赖全在 `done_ids` → `(True, "ready")`，否则 `(False, "deps_not_satisfied:…")`（现有文案不变）
5. `blocked_auto`：`auto_release` 为假 → 现有文案；依赖不全 → 同上；否则 `(True, "blocked_auto_released")`
6. 其它 → `(False, f"status_{kind}")`

`pick_next` 不变（诊断行只对 ready / blocked_auto 打印）。

### 1.5 共同校验：闭包问题（claim 与 release 共用）

新增：

```python
def _index(tasks) -> tuple[dict[str, Task], set[str]]:
    """by_id（后出现者覆盖）与重复 ID 集合。"""

def _is_human_gated(task) -> bool:
    """“一致的人工持有”节点：blocked-human 前缀且字段不是 false；或 done/ready 之外的状态带 true。
    冲突卡（done+true、ready+true、blocked-human+false）**不算**——它们的冲突必须浮出来。"""
    if task.status_kind == "blocked_human":
        return task.human_gate is not False
    return task.human_gate is True and task.status_kind not in ("done", "ready")

def _closure(by_id, root_id) -> tuple[set[str], dict[str, list[str]]]:
    """root 的传递 depends_on 闭包成员集合，以及闭包内各成员声明的缺失依赖。
    人工持有节点（_is_human_gated）是叶子：不记录它自己的问题、不下钻它自己的依赖。"""

def gating_problems(tasks, roots=None) -> list[str]:
    """会阻断批次的问题：各根（roots 给定就用它；否则是所有 gating 候选里不是人工持有的那些）
    或其闭包成员上的缺依赖 / 循环 / 重复 ID / 元数据诊断。按出现顺序去重。"""
```

`gating_problems` 对每个根（根本身也是闭包成员）：
- 闭包内某成员声明的依赖不存在 → `"MISSING_DEP <owner> -> <list>"`（文案与现在一致，如 `MISSING_DEP HY-009 -> ['TYPO']`）
- 闭包成员（人工持有节点除外）`issues` 非空 → `"METADATA_INVALID <id> [<codes 逗号分隔>]"`
- 闭包成员的 ID 是重复 ID（人工持有节点除外）→ `"DUPLICATE_ID <id>"`
- `detect_cycles` 的环与闭包成员有交集 → `"CYCLE a -> b -> a"`

人工持有的节点一律只告警：根是人工持有的（例如 blocked-auto + auto_release + true）就不当根；闭包成员是人工持有的就当叶子。**冲突卡不是叶子**——ready 候选依赖了一张 done+true 的卡时，claim 必须因 `METADATA_INVALID … [human_gate_conflict]` 退出码 1，而不是只显示“依赖未满足”。

### 1.6 `cmd_claim`

1. 解析后先 `gating_problems(tasks)`；非空 → 逐行打印 `[AUTO-007] <problem>` 到 stderr，再打印现有的两句话（含 MISSING_DEP 时打印现有的 `dependency metadata on a claimable/releaseable task references unknown IDs; stopping batch for human review`；含 CYCLE 时打印现有的 `circular dependency touches a claimable task; stopping batch`；含 METADATA_INVALID / DUPLICATE_ID 时打印新句 `task metadata (duplicate/illegal/conflicting fields) on a claimable/releaseable task or its dependency closure; stopping batch for human review`），`return 1`。
2. 非阻断告警（只打 stderr，不影响退出码）：未进入阻断清单的缺失依赖 / 环 / 诊断 / 重复 ID，沿用现有 `WARN … (non-gating)` 写法（诊断与重复 ID 用 `WARN metadata_invalid (non-gating) <id> [...]`、`WARN duplicate_id (non-gating) <id>`）。
3. 一行汇总缺失字段：`[AUTO-007] WARN human_gate_missing (not claimable, not usable as a done dependency): ID1, ID2`——列出 `human_gate is None` 且无 `issues` 且 kind 不是 `proposed` 的卡（按文档顺序）。没有就不打。
4. 其余与现在一致（`pick_next`、`NONE|||` 或 `ID|title|priority|tests`，退出码 0）。

### 1.7 `cmd_release`（`--task-id` 必填，`--dry-run` 可选）

释放依据（`--task-id X`）必须同时满足，否则拒绝（stderr 打 `[AUTO-007] REFUSE release basis X: <原因>`，退出码 1，文件不写）：
- X 存在且不是重复 ID；
- `status_kind == "done"`（**删除 in_progress / ready 的隐式完成豁免**）；
- `human_gate is False`；
- `issues` 为空；
- X 的闭包没有 1.5 的问题（与 claim 同一函数：缺依赖 / 循环 / 重复 ID / 诊断都要拦）。
注意：done 依据自己声明的依赖未完成**不构成拒绝**（只校验结构一致；真实池有 FUND-001 → E-002 这种历史形态）。在函数 docstring 写明这一边界。

释放候选 = 除 X 外 `status_kind == "blocked_auto"` 且 `auto_release` 为真的卡，逐个预检（与 claim 对称：同一个 `gating_problems`）：
- 候选不是人工持有的 → 先查它（作根）的闭包问题，**不管依赖是否满足**：有缺依赖 / 环 / 重复 ID / 诊断 → 记为阻断问题（整个 release 拒绝）。人工持有的候选（如 blocked-auto + auto_release + true）不查闭包，只告警。
- 然后：ID 重复或 `issues` 非空 → 已计入阻断问题；`human_gate` 不是 `False` → 跳过，记 `SKIP <id> (human_gate_true | human_gate_missing)`；依赖未全在 `done_ids` → 跳过，记 `SKIP <id> (deps_not_satisfied:…)`；否则进入 `releasable`。

写入：
- 任何拒绝或阻断问题 → 打印 `[AUTO-007] REFUSE release: nothing written; TASKS.md left unchanged`，`return 1`。**一个合法子任务与一个非法子任务并存时不得部分写入。**
- `released` 非空且非 dry-run：写前重新读文件，与开头读到的原文逐字节比较，不同 → 打印 `[AUTO-007] REFUSE release: tasks file changed during the run (drift); nothing written`，`return 1`；相同才 `write_text(new_text)`。
- stdout：先 `SKIP` 行，再 `[AUTO-007] RELEASED <id> -> ready`；没有 released 打 `[AUTO-007] no downstream tasks to release`。
- dry-run：只报告，不写，退出码规则相同（依据非法 → 1）。

### 1.8 `cmd_dry_run`

现有各节保留；在最后追加三节（放最后，别改变前面节的顺序）：`## Blocking problems (claim / release would stop)`、`## Metadata-invalid cards`、`## Cards without human_gate (read-only display; not claimable, not usable as a done dependency)`（proposed 不列入）。退出码保持 0。

### 1.9 新子命令 `migrate`（迁移审计；默认只读，`--apply` 才写）

```
python3 scripts/task_dependency_resolver.py migrate --tasks-file docs/TASKS.md [--apply]
```

纯机械规则、**不含任何词表**：

| kind | 动作 | 依据代码 |
|---|---|---|
| `done` | 写 `false` | `explicit_done_prefix` |
| `ready` | 写 `false` | `explicit_ready_prefix` |
| `blocked_auto` | 写 `false` | `explicit_blocked_auto_prefix` |
| `blocked_human` | 写 `true` | `explicit_blocked_human_prefix` |
| `proposed` / `in_progress` / `unknown`（含无状态行） | 不写，列未决 | `unresolved_proposed` / `unresolved_in_progress` / `unresolved_unknown_status` |
| `issues` 非空 或 ID 重复 | 不写，列未决 | `unresolved_metadata_invalid` / `unresolved_duplicate_id` |
| 已有 `human_gate` 行（恰好一行且合法） | 不改，原值保留 | `existing_field_kept` |

先判“已有/未决”，再判上表。**绝不改写、绝不删除已有的 `human_gate` 行（true 不能被清掉）。**

输出（stdout，dry 与 apply 都打）：一张 Markdown 表，每卡一行，按文档顺序：
`| task | status prefix(kind) | action(write/keep/unresolved) | human_gate(将写入的值 / 现值 / —) | basis | 状态行原文截前 80 字 |`
表后一行汇总：`- tasks parsed: N; write: a; keep: b; unresolved: c`。

`--apply`：对 `write` 的卡，在它的状态行**紧接的下一行**插入 `- **human_gate**：<值>`（全角冒号，与池内其它字段一致）；其它字节一律不动。写入前同样做漂移检查（不同 → 退出码 1、不写）。没有需要写的卡时不写文件、退出码 0（幂等）。

子命令注册到 `build_parser`。模块 docstring 里“Tasks missing the new fields behave exactly like before (backward compatible)”之类的过期表述改成新契约。

---

## 2. 循环脚本 `scripts/auto_dev_loop.sh`

只改下面五处，不动超时、模型、git 提交策略与其它流程。

### 2.1 删除旧 picker 回退（ADR-008）

- 整个删除 `parse_ready_tasks_legacy` 函数。
- `parse_ready_tasks()` 改为：解析器文件不存在时 `err "[AUTO-007] task_dependency_resolver.py missing — refusing to fall back to the legacy vocabulary picker (ADR-008)"` 并 `exit 1`；存在则照旧 `python3 "$DEP_RESOLVER" claim --tasks-file "$TASKS_FILE"`。

### 2.2 `update_task_status` 同步写 `human_gate`

保留现有 Python heredoc 的结构与报错文案，在改写状态行之后、写文件之前加同步协议：

- `status_text` 以 `blocked-human` 开头 → 把卡内 `human_gate` 行的值改成 `true`；卡内没有该行时，在状态行下一行插入 `- **human_gate**：true`。
- 其它状态（`in_progress — claimed …`、`done -- commit …`）→ 要求卡内**恰好一行**且值精确为 `false`；否则打印 `TASKS.md: refuse to write '<status_text>' for <id>: human_gate must be explicit false` 并 `sys.exit(1)`，不写文件。
- 卡内 `human_gate` 行多于一行 → 同样 `sys.exit(1)`，不写文件。

### 2.3 NEEDS_HUMAN 写入点

两处 `update_task_status "blocked — NEEDS_HUMAN, …"`（知识库预检失败、收尾 NEEDS_HUMAN）改为 `update_task_status "blocked-human — NEEDS_HUMAN, …"`。全文不得再出现 `"blocked — ` 开头的状态写入。

### 2.4 release 失败必须停止

把现在的 4g/4h 内联代码抽成两个函数（放在 `update_task_status` 之后）：

```bash
release_downstream() {
    # 返回 0 表示成功；解析器缺失、拒绝或异常都返回非 0
    # [AUTO-009] explicit_human_gate — ADR-008 释放协议：失败必须传回执行器并停止，不可仅告警继续
    ...
}
```

- 解析器文件不存在 → `err` 并 `return 1`。
- 调用方式与现在一致（`python3 "$DEP_RESOLVER" release \` 换行 `--tasks-file "$TASKS_FILE" \` 换行 `--task-id "$TASK_ID" 2>&1 | tee -a "$RUN_DIR/release.log" | tail -10`，`set +e` / `PIPESTATUS[0]` / `set -e`），返回解析器退出码。保留这段多行写法（静态标记用例断言 `'release \\'` 与 `--task-id`）。

```bash
mark_done_and_release() {
    # 4g. PASS 后写 done（带提交号，防止重复领取）
    update_task_status "done -- commit ${COMMIT_HASH}" || exit 1
    # 4h. 释放下游；失败 → 记录问题并标记 RELEASE_BLOCKED
    local release_failed=false
    if ! release_downstream; then
        err "…downstream tasks were NOT released and no further task will be claimed in this batch"
        ISSUES_LOG+=("[AUTO-007] release failed for $TASK_ID — batch stopped, downstream not released")
        release_failed=true
    fi
    git add docs/TASKS.md
    git commit -m "docs: mark $TASK_ID done after auto run" || exit 1
    if [ "$release_failed" = true ]; then RESULT_STATUS="RELEASE_BLOCKED"; return 1; fi
    RESULT_STATUS="DONE"
}
```

**bash 坑，必须照做**：这个函数是在 `if ! mark_done_and_release` 条件上下文里调用的，bash 对条件上下文里的整个函数体忽略 `set -e`。所以函数里“必须成功”的命令（上面的 `update_task_status` 与 `git commit`）都要显式 `|| exit 1`，否则 done 写入被拒绝时会被吞掉继续往下走。

提交步骤与顺序保持原样（done 状态写入 → release → `git add docs/TASKS.md` → 提交 `docs: mark … done after auto run`）。原内联块换成：

```bash
    # 4g/4h. [AUTO-009] explicit_human_gate
    if ! mark_done_and_release; then
        log "Result status: $RESULT_STATUS (batch stops; no further task will be claimed)"
    fi
```

循环尾部 `# --- Count and decide whether to continue ---` 处，在 `DONE` 分支之后加一个分支：

```bash
elif [ "$RESULT_STATUS" = "RELEASE_BLOCKED" ]; then
    FAILED_TASKS=$((FAILED_TASKS + 1))
    err "--- Release after $TASK_ID failed, stopping batch before claiming any further task, needs human ---"
```

（走现有的“FAILED_TASKS>0 → break → 退出码 1”，不要走 NEEDS_HUMAN 那段——那会把已完成任务改回 blocked。）

---

## 3. 测试

### 3.1 既有文件 `tests/test_auto007_dependency_aware_claim.py`

逐条处理，通用规则：
- (a) 凡是需要“可领取 / 可作为已完成依赖 / 可被释放”的卡，夹具加 `- **human_gate**：false`；人工门禁卡写 `true`。
- (b) 裸 `blocked` 状态值改 `blocked-auto — …`；`blocked — NEEDS_HUMAN…` 改 `blocked-human — NEEDS_HUMAN…`（+ `human_gate：true`）。
- (c) 直接构造 `R.Task(...)` 并断言可领取的用例，补 `human_gate=False`。
- (d) 旧断言“说明文字影响机器结果”的用例，改写为：同一字段下换任何说明文字结果不变；只有改 `human_gate` 才变。**不得删掉安全性质**（人工门禁的父任务不进 done、下游不可领取、release 不翻转）。
- (e) 旧断言“in_progress / ready 可作 release 依据”的用例翻转为拒绝（退出码 1、文件逐字节不变）。

逐类处理表：

| 用例 | 处理 |
|---|---|
| `TestParser.test_status_classification` | 参数表重写为 1.1 的有界前缀表 + 反例（裸 `blocked…`、`blocked — NEEDS_HUMAN`、`等待 X 闭环`、`doneish`、空 → unknown） |
| `TestParser` 其它、`TestDoneDetection.test_done_via_status` / `test_done_via_title_checkmark`、`TestMissingDeps`、`TestCycleDetection`、`TestOrdering` | 按 (a)(b)(c) 更新夹具，断言不变 |
| `TestDoneDetection.test_closure_wording_without_done_prefix_is_never_done` | 断言 kind 改为 `unknown`，仍不进 done_ids |
| `TestClaimability` | 按 (c)；新增 `human_gate=True` / `None` 各自不可领取的断言可放进新文件 |
| `TestRelease` 全部 | 按 (a)(b)；`HY_FIXTURE` 两卡加 `false` |
| `TestRelease.test_release_counts_just_finished_task_as_done` | 翻转：依据仍是 ready → 退出码 1、文件不变、无 `RELEASED`；改名为 `test_release_refuses_ready_basis_even_if_just_finished` |
| `TestCmdClaim`、`TestCmdDryRun` | 按 (a)(b) |
| `TestShellIntegration` 五项 | 见 3.3 |
| `TestStaticMarkers` | 不变；可补一条：脚本含 `# [AUTO-009] explicit_human_gate`，且不含 `parse_ready_tasks_legacy`、`falling back to the legacy picker`、`release step exited` |
| `…Round1.test_legacy_closure_style_without_human_gate_fail_closed` | kind 改 `unknown` |
| `…Round1.test_f10_release_does_not_flip_child` | 补断言退出码 1 |
| `…Round1` / `…Round2` / `…Round3` 的其余安全性质用例 | 按 (a)(b)(d) 保留性质 |
| `…Round2.test_ready_prefix_with_human_marker_is_blocked` | 改写：`ready — NEEDS_HUMAN，等待人工` + `human_gate：true` → `issues` 含 `human_gate_conflict`、不可领取；同一状态文字 + `false` → kind 仍是 `ready`（文字不产生权限） |
| `…Round2.test_ready_human_marker_not_claimable_end_to_end` | 改写：`true` 时 claim 退出码 1 且不领取；`false` 时同一文字可领取 |
| `…Round2.test_release_still_trusts_in_progress_claimed_task` | 翻转：拒绝 |
| `…Round3.test_handover_wording_with_yiyou_is_not_done_end_to_end` | kind 改 `unknown` |
| `…Round3.test_natural_chinese_gating_wording_on_ready_never_claimable` | 改写并改名 `test_ready_text_has_no_effect_only_field_does`：那组措辞 + `false` → 可领取；+ `true` → 冲突、claim 退出码 1 |
| `…Round3.test_release_whitelist_still_accepts_legacy_forms` | 翻转：拒绝 |
| `…Round3` 其余 | 按 (a)(b) |

### 3.2 新文件 `tests/test_auto009_human_gate.py`

文件头 `# [AUTO-009] explicit_human_gate`。自己定义夹具助手（不要 import 另一个测试模块）：一个按关键字生成任务卡文本的 `card(...)`、`pool(*cards)`、`_run`、以及从真实 `scripts/auto_dev_loop.sh` 按函数名抽取顶层 shell 函数的 `_shell_functions(tmp_path, *names)`（正则 `^<name>\(\) \{\n.*?^\}\n`，`re.S | re.M`）。

每一行守卫都要有“单独改坏这一行就会红”的用例。至少覆盖：

**解析矩阵**：true / false / 缺失 / 重复（同值、异值）/ `True` / `TRUE` / `yes` / `1` / 空 / `true（…）` × ready / in_progress / blocked-auto / blocked-human / done / proposed（参数化）。断言 `human_gate`、`issues`。冲突只有 done+true、ready+true、blocked-human+false 三种。

**重复字段**：状态行 ×2、`depends_on` ×2、`auto_release` ×2 → 对应 `*_duplicate`，且该卡不进 done_ids、不可领取、不可作释放依据。

**文字无关性（验收项）**：固定机器字段，状态说明依次换成 `等待孟人工复核` / `等孟复核` / `已由 X 跟进中` / `已人工复核` / `NEEDS_HUMAN 已闭环` / `✓`，对以下三项结果必须不变：依赖是否满足、claim 输出、release 结果。写成参数化用例。标题文字同理（标题含“人工/闭环”不改变结果）。

**依赖满足**：done+false 进 done_ids；done+true、done+缺失、done+诊断 各自不进；旧 done 缺字段不能让下游被领取。

**claim**：ready 候选依赖 done+true 的卡 → 退出码 1，stderr 有 `METADATA_INVALID` 与 `human_gate_conflict`（冲突不是叶子）；blocked-auto + auto_release + true 且有幽灵依赖的卡 → 退出码 0，只有 WARN。ready+false 可领取；ready+true、ready+缺失、blocked_auto×{true, 缺失, false}；元数据诊断卡不可领取。端到端：候选有幽灵依赖 → 退出码 1 + `MISSING_DEP`；幽灵依赖在候选的 done 依赖上 → 退出码 1（闭包）；幽灵依赖在 blocked-human+true 的外部依赖上 → 退出码 0、只有 WARN、健康候选照常领取；非 gating 无关卡有幽灵依赖 → 退出码 0；环碰候选 → 1；重复 ID 在候选闭包 → 1；诊断在候选闭包 → 1、在无关卡 → 0；ready+true（冲突）→ claim 退出码 1 且不领取；ready+缺失 → 退出码 0、不领取、stderr 有 `skip (human_gate_missing)` 与一行 `WARN human_gate_missing`；proposed 缺字段不进 WARN 行。

**release**：
- 闭包对称：依赖未满足的释放候选（blocked-auto + auto_release + false）自己声明了幽灵依赖 → 整个 release 拒绝（退出码 1）；同一结构下 claim 也退出码 1。人工持有的候选（+true）有幽灵依赖 → claim 退出码 0 只告警、release 跳过它。
- 合法：依据 done+false，子任务 blocked-auto + auto_release + false + 依赖全完成 → `RELEASED`，且新文本等于“只把子任务状态值换成 ready”的期望文本（其它字节不变、`human_gate` 行保留）。
- 拒绝依据（逐项参数化，退出码 1、文件逐字节不变、stderr 有 `REFUSE`）：不存在、in_progress、ready、blocked-human+true、blocked-auto、done+true、done+缺失、done+诊断、proposed、unknown、重复 ID、依据有幽灵依赖、依据的 done 依赖上有幽灵依赖、依据在循环里。
- “done 依据自己声明的依赖未完成”→ 不拒绝（钉住边界）。
- 子任务被跳过（退出码 0、不写）：human_gate true、缺失、依赖未完成、auto_release=false。
- 子任务有诊断 / 幽灵依赖 / 在环里 → 整个 release 拒绝。
- 一个合法子任务 + 一个非法子任务并存 → 退出码 1、两个都没动（不得部分写入）。
- `--dry-run`：合法时只报告不写；依据非法时退出码 1。
- 写入前漂移：用 monkeypatch 让解析之后文件被改 → 退出码 1、文件保持漂移后的内容。
- 重复执行幂等：第二次 release 退出码 0、输出 `no downstream tasks to release`、文件不变。

**dry-run**：零写入；有三节新内容；proposed 不进缺失清单。

**migrate**：
- 六种 kind + 已有字段 + 诊断卡 + 重复 ID 的计划行（动作与依据代码）。
- `--apply`：只在 write 卡的状态行下一行插入一行，其它字节不变；插入位置钉死（状态行后、下一字段前）。
- 已有 `true` 不被改写；已有非法值不被“修正”。
- in_progress / proposed / unknown / 诊断 / 重复 ID 不被写入。
- 默认不写；`--apply` 后再跑一次 → 无变化（幂等）。
- 漂移拒绝。

### 3.3 `TestShellIntegration` 夹具修复

抽一个夹具助手（放该类或模块级）：在 tmp 仓库里除复制两个脚本外，再写一个可执行的 `scripts/primary_worktree_guard.sh`（内容 `#!/usr/bin/env bash` + `exit 0`）；子进程环境把 `HOME` 指到 `tmp_path/home`（脚本启动会读 `~/.openclaw/openclaw.json`，测试必须隔离，不得读真实 HOME）；夹具里的任务卡补 `human_gate：false`。

- `test_resolver_invoked_when_present`、`test_dry_run_does_not_modify_tasks_file_with_resolver`、`test_lock_recovery_still_works_with_resolver`：夹具修好后应通过。锁恢复夹具的卡要有 `human_gate：false`。
- `test_legacy_fallback_when_resolver_missing`：改名为 `test_resolver_missing_refuses_without_fallback`，断言退出码非 0、stderr 含 `refusing to fall back`、stdout 不含 `Task ID:`。
- 新增 `test_dry_run_skips_gated_and_ungated_legacy_cards`：三张 ready 卡，一张 `false`、一张 `true`… 注意 ready+true 是冲突会让 claim 退出 1，所以这里用“`false` 可领取 + 另一张 `blocked-auto`+auto_release+`true` 的卡不被领取”；再单独一条：只有 ready+缺失 的卡时输出 `NONE|||`… 若该卡无依赖则退出码 0。

### 3.4 真实状态写入方的 tmp 仓库集成（新文件里的一个类）

用 `_shell_functions` 抽取真实脚本里的 `update_task_status`、`release_downstream`、`mark_done_and_release`，在 tmp git 仓库（`git init` + 一次提交，`-c user.name/email`）里用 `bash` 跑一个小 harness（harness 里 `set -euo pipefail`，定义 `log`/`err`/`warn`，设置 `TASKS_FILE`、`DEP_RESOLVER`（复制真实解析器）、`RUN_DIR`、`TASK_ID`、`COMMIT_HASH`、`ISSUES_LOG=()`、`HOME` 隔离）：

- harness 里对 `mark_done_and_release` 的调用必须和真实脚本一样写在 `if ! mark_done_and_release; then …; fi` 条件上下文里。
- PASS 路径：`RESULT_STATUS="PASS"; if ! mark_done_and_release; then :; fi` → 卡变 `done -- commit abc`、子任务变 ready、`RESULT_STATUS=DONE`、`git log --oneline` 含 `docs: mark X done after auto run`。
- done 写入被拒绝（卡片 human_gate 是 true）：harness 以退出码 1 结束、文件逐字节不变、子任务没被释放、没有新提交（证明条件上下文里没被 `set -e` 屏蔽）。
- release 被拒（例如子任务有重复的 `auto_release` 行，或依据有幽灵依赖）：`mark_done_and_release` 返回非 0、`RESULT_STATUS=RELEASE_BLOCKED`、子任务仍是 blocked-auto、done 状态已提交。
- 解析器缺失：同上返回非 0、`RELEASE_BLOCKED`。
- 循环尾部：从真实脚本抽取 `# --- Count and decide whether to continue ---` 到文件末尾，包进 `for _it in 1; do … ; done`：`RESULT_STATUS=RELEASE_BLOCKED` → 退出码 1、输出含 `stopping batch before claiming any further task` 与 `Failed: 1`；与 `mark_done_and_release` 串起来跑一遍（失败场景）。
- 写入协议：`update_task_status "blocked-human — NEEDS_HUMAN, see X"` → 状态与 `human_gate：true`（从 false 改、从缺失插入两种）；`"done -- commit abc"` 在 false 时成功且不改字段，在 true / 缺失 / 非法值时退出码 1 且文件逐字节不变；`"in_progress — claimed X"` 不改字段；两行 `human_gate` 时退出码 1；任务不存在退出码 1。
- 静态钉：脚本里 `update_task_status "blocked` 的出现全部是 `blocked-human — ` 开头；`mark_done_and_release` 的调用点是 `if ! mark_done_and_release`。

---

## 4. 交付物（按此格式返回）

1. 首行状态词：`DONE` / `PARTIAL` / `BLOCKED` / `FAILED`。
2. 改动文件清单与每个文件做了什么（简短）。
3. 每条测试命令、退出码、passed/failed 计数。
4. **变异自查清单**：一张表，每行“改坏哪一处（文件 + 函数 + 具体改法）→ 应变红的用例名”。至少 30 行，覆盖 1.2–1.9 与 2.1–2.4 的每个守卫、每个调用点。不需要你实际执行变异，但要逐行指到具体用例。
5. 与本说明不一致之处、你没把握的地方、已知缺口。
