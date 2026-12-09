# AUTO-009 修复轮 4 —— 实现工派发说明（第 3 轮：独立复审 FAIL 后的修复）

独立复审判 FAIL（1 条 P1、5 条 P2、6 条建议级），报告原文在 `docs/reviews/AUTO-009-20261209-independent-review.md`。本轮把 P1 与 5 条 P2 全部修掉，并带上四条便宜且清楚的建议级。**仍然只允许改这几个文件**：`scripts/task_dependency_resolver.py`、`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`、`tests/test_auto009_human_gate.py`，以及两个新测试文件 `tests/test_auto009_loop_e2e.py`、`tests/test_auto009_resolver_hardening.py`。其它文件一个字都不要动；不做任何 git 写操作；不在真实工作区运行 `scripts/auto_dev_loop.sh`（测试里只在 tmp 仓库跑它的副本，并把子进程 `HOME` 指到临时目录）；测试只经 `scripts/isolated_pytest.sh`。

## A. 解析器 `scripts/task_dependency_resolver.py`

### A1（P1）字段行只认“顶层字段行”

现状：四个字段的正则用 `search` 在卡体里到处找，卡体里一段示例代码（围栏代码块里的一行 `- **human_gate**：false`）或一行引用（`> - **human_gate**：false`）都会被当成显式字段，未迁移的卡因此可领取、可满足依赖。

改为：字段只出现在**顶层字段行**上。顶层字段行 = 不在围栏代码块内（以 ```` ``` ```` 或 `~~~` 开头的行切换围栏状态，围栏行本身不算）、不是缩进的嵌套列表项、并且从第 0 列以“连字符 + 空白”开头。实现一个共用助手，解析、release 的状态改写、migrate 的插行、新的 `write-status` 全部走它：

```python
_FENCE_RE = re.compile(r"^ {0,3}(```|~~~)")
_BULLET_RE = re.compile(r"^-\s+")

def _top_level_lines(text: str) -> list[tuple[int, str]]:
    """[AUTO-009] explicit_human_gate — (行下标, 行文本)：只含顶层字段行。
    不在围栏代码块内、从第 0 列以“- ”开头的行。缩进的嵌套项、代码块里的示例行、
    以 > 开头的引用行都不是字段——卡体里的示例不能冒充显式字段。"""
```

四个字段的正则全部改成行首锚定、逐行 `match`（不再是 `search`），值两侧空白去掉，行尾锚定：

```python
_STATUS_RE        = ^-\s+\*\*(?:status|状态)\*\*\s*[：:,]+\s*(.+?)\s*$
_DEPENDS_ON_RE    = ^-\s+\*\*depends_on\*\*\s*[：:,]+\s*(.*?)\s*$
_AUTO_RELEASE_RE  = ^-\s+\*\*auto_release\*\*\s*[：:,]+\s*(true|false)\s*$
_HUMAN_GATE_RE    = ^-\s+\*\*human_gate\*\*\s*[：:,]+\s*(.*?)\s*$
```

都带 `re.IGNORECASE`。四个“只匹配字段名加冒号”的宽松计数正则（判重复用）同样行首锚定。取值与计数的其它规则不变（第一项的值用于展示；行数大于 1 即诊断；`human_gate` 只认精确小写 true / false）。

- `parse_tasks`：先 `_top_level_lines(body)`，再在返回的行上逐行匹配。注意：状态值为空的行（`- **状态**：`）现在不再被严格正则匹配（`(.+?)` 至少一个字符），这是想要的 fail-closed；不会再出现“空值吞掉下一行”的老怪癖。
- `_flip_status_to_ready`：在它自己切出的 section 文本里用同一规则找第一条顶层状态行，把该行改写成 `前缀 + "ready"`；找不到返回 `(text, False)`。
- `_insert_human_gate`：同一规则找状态行，在它**下一行**插入。
- 事实依据：真实池 901 处字段行全部在第 0 列、无缩进、不在围栏内，锚定后对真实池应零变化（主会话会复核）。

### A2（P2）重复 ID 对闭包内所有成员都报

`_closure_problems` 里 `DUPLICATE_ID` 现在只对“非根、非叶子”成员报，而 `_index` 取最后一次出现。结果：ID X 一份 done+false、一份 blocked-human+true（在后）时，依赖 X 的卡被领取、下游被释放，只打一行 WARN。改为：闭包成员（含根本身、含人工持有的叶子）只要 ID 在 `duplicates` 里就报 `DUPLICATE_ID <id>`。`MISSING_DEP`、`METADATA_INVALID` 的叶子豁免保持不变。

### A3（P2）migrate 不得替人解除门禁

现状：ready / blocked-auto 卡不论状态说明写了什么都写 false。说明里写明“NEEDS_HUMAN / 等孟复核 / 人工确认”的旧卡，迁移后由不可领取变成可领取。

加一个**只用于拒绝写入和点名、绝不用来放行**的标记表：

```python
# [AUTO-009] explicit_human_gate — ONLY used by migrate, ONLY to refuse writing a
# field for a non-done card whose status prose declares a human gate, and to
# name done cards that carry such history. Never used to grant anything.
_GATE_MARKERS = ("needs_human", "need_human", "人工", "human", "等孟", "孟确认", "孟复核",
                 "孟拍板", "待确认", "待复核", "待拍板", "拍板", "战略暂停", "strategic", "门禁", "暂停", "搁置")
```

规则（在“重复 ID / 有诊断 / 已有字段”判断之后）：

| kind | 状态说明（前缀之后的部分，忽略大小写）含任一标记 | 不含 |
|---|---|---|
| `ready`、`blocked_auto` | **不写**，`unresolved_gate_in_status_text` | 写 false（依据码不变） |
| `done` | 写 false（ADR-008 契约 4：历史说明保留），并在输出末尾的“点名”一节列出 | 写 false |
| `blocked_human` | 写 true | 写 true |

点名一节放在汇总行之后，标题 `## Done cards whose status text carries human-handling notes (kept as history; field=false per ADR-008 contract 4)`，每行 `- \`ID\` | markers: <命中的标记，逗号分隔> | <状态行前 80 字>`。dry 与 `--apply` 都打。

真实池事实：3 张 ready、4 张 blocked-auto 的状态说明不含任何标记，迁移计划应仍是 write 326 / keep 2 / unresolved 18（主会话复核）。

### A4（建议级）写文件原子化

加 `_write_text_atomic(path, text)`：写到同目录的 `<文件名>.tmp-auto009`，再 `os.replace` 到目标。`cmd_release`、`cmd_migrate --apply`、新的 `cmd_write_status` 都用它。

### A5（P1 的另一半）新子命令 `write-status`：状态写入协议只实现一份

循环脚本里 `update_task_status` 的那段 Python heredoc 与解析器各有一套字段行识别，已经出现“检测用 `-\s+`、替换用 `- `”的不一致。把整段搬进解析器：

```
python3 scripts/task_dependency_resolver.py write-status --tasks-file F --task-id T --status "<状态文本>"
```

行为与原 heredoc 一致，文案不变：
- 按 `_flip_status_to_ready` 同样的 section 正则找卡；找不到 → stderr `TASKS.md: task T not found`，退出码 1。
- 用 A1 的规则找第一条顶层状态行；找不到 → stderr `TASKS.md: status line for T not found`，退出码 1。
- 把该行改写成 `前缀(- **状态**：)+ <状态文本>`，然后按**新文本**里的顶层 `human_gate` 行处理：
  - 状态文本以 `blocked-human` 开头：恰有一行 → 原位把值改成 `true`（正则 `^(-\s+\*\*human_gate\*\*\s*[：:,]+)[^\n]*`，`re.IGNORECASE`，只换这一行）；没有 → 在状态行下一行插入 `- **human_gate**：true`；多于一行 → 拒绝。
  - 其它状态：必须恰有一行且值精确为 `false`，否则拒绝（`TASKS.md: refuse to write '<状态文本>' for T: human_gate must be explicit false`）。
- 任何拒绝：退出码 1、不写文件、信息打到 stderr。成功：原子写入，stdout 打 `TASKS.md: T -> <状态文本>`，退出码 0。
- 注册到 `build_parser`；模块 docstring 补上这个命令和协议说明。

## B. 循环脚本 `scripts/auto_dev_loop.sh`

### B1 `update_task_status` 改成薄封装

```bash
update_task_status() {
    # [INF-001] task_claim_lock
    # [AUTO-009] explicit_human_gate — 状态写入与 human_gate 同步协议只在解析器的
    # write-status 里实现一份，字段行识别规则与 claim/release 完全相同。
    local status_text="$1"
    if [ ! -f "$DEP_RESOLVER" ]; then
        err "TASKS.md: task_dependency_resolver.py missing — refusing to write status without the resolver (ADR-008)"
        return 1
    fi
    python3 "$DEP_RESOLVER" write-status \
        --tasks-file "$TASKS_FILE" --task-id "$TASK_ID" --status "$status_text"
}
```

原 heredoc 整段删除。四个调用点（`done -- commit`、知识库预检失败的 NEEDS_HUMAN、领取写 in_progress、收尾 NEEDS_HUMAN）的文字和位置不变。

### B2（P2）NEEDS_HUMAN 收尾在本机 bash 3.2 下崩溃

本机唯一的 bash 是 `/bin/bash` 3.2.57。`set -u` 下展开空数组 `"${ISSUES_LOG[@]}"` 会报 unbound variable。复审 FINDINGS 用完轮数、提交前检查发现可疑文件这两条路径不往 `ISSUES_LOG` 追加，于是 NEEDS_HUMAN 收尾在“写 blocked-human + true”**之前**的第 1408 行就崩了，卡片停在 in_progress、字段仍是 false，退出码还被 EXIT trap 盖成 0。

- 第 1408 行与第 1450 行的两个 `for issue in "${ISSUES_LOG[@]}"; do` 改成 bash 3.2 安全写法：`for issue in ${ISSUES_LOG[@]+"${ISSUES_LOG[@]}"}; do`。
- 在脚本开头（`FAILED_TASKS=0` 附近）加一行 `ISSUES_LOG=()`，保证它从一开始就是已声明的空数组。
- 不要动其它流程。

## C. 测试

### C1 新文件 `tests/test_auto009_resolver_hardening.py`（文件头 `# [AUTO-009] explicit_human_gate`）

自己定义夹具助手（不要 import 其它测试模块）。每一行守卫都要有“单独改坏就变红”的用例。至少覆盖：

**字段行规则（A1）**——四种字段各一组：
- 卡体只有围栏代码块（```` ``` ```` 与 `~~~` 两种）里的示例行，没有真字段：`human_gate` 示例 → `human_gate is None`、ready 卡 claim 不领取（`skip (human_gate_missing)`）、done 卡不进 done_ids；`状态` 示例（真字段是 proposed、示例是 ready）→ kind 仍是 proposed；`depends_on` 示例不算依赖；`auto_release` 示例不算 true。
- 引用行 `> - **human_gate**：false`、缩进行 `  - **human_gate**：false`、`-  **状态**：ready`（两个空格）：都不是字段。
- 真字段 + 围栏里的示例同时存在：取真字段，**不**判重复。
- 围栏闭合之后的真字段照常识别（围栏状态切换正确）。
- `write-status` 对“只有代码块示例”的卡写 done → 退出码 1、文件不变（复审员的探针）。
- `_flip_status_to_ready`、`migrate --apply` 的插行位置用的是同一条规则（示例行在前时不受影响）。

**复审员列出的存活变异（逐条对应用例）**：
- `false` 的比较改成忽略大小写：`human_gate：FALSE`、`False` → `human_gate_illegal`，不可领取（参数化放进非法值矩阵）。
- 四个宽松计数正则去掉 `IGNORECASE`：ready 卡同时有 `- **human_gate**：false` 与 `- **Human_Gate**：true` → `human_gate_duplicate`，claim 退出码 1；`- **状态**：ready` 加第二行 `- **Status**: done` → `status_duplicate`；`depends_on` / `auto_release` 的大小写变体重复同理。
- 候选自身的 ID 重复：两张同 ID 的 ready+false 卡 → claim 退出码 1、stderr 有 `DUPLICATE_ID`，一张都不领取。
- blocked-human + false（冲突卡）不是叶子：候选 → D(done+false) → H(blocked-human+false) → claim 退出码 1、stderr 有 `METADATA_INVALID H [human_gate_conflict]`。
- `dry-run` 的三节内容：有阻断问题 / 诊断卡 / 缺字段卡的池里，三节各自列出对应 ID（逐节断言），干净池里三节都是 `(none)`。

**A2**：X 一份 done+false、一份 blocked-human+true（后出现）→ 依赖 X 的 ready 卡 claim 退出码 1；`release --task-id BASE`（依据闭包含同形重复）拒绝。两种出现顺序都测。

**A3**：`ready — NEEDS_HUMAN，等待人工确认`、`ready — 等待孟人工复核`、`ready — blocked-human，等待孟确认`、`blocked-auto — NEEDS_HUMAN，等待人工确认`（auto_release=true、依赖已 done）→ migrate 计划是 `unresolved` / `unresolved_gate_in_status_text`，`--apply` 不写，之后 claim 不领取。done 卡带“人工复核通过”→ 写 false，且出现在点名一节。

**A4**：进程内（`import task_dependency_resolver as R` 后直接调 `R.main([...])`）把 `os.replace` 换成抛 `OSError` → `migrate --apply` 抛错、目标文件逐字节不变；正常路径跑完后目录里没有 `*.tmp-auto009` 残留。

**A5 `write-status`**：成功三态（blocked-human 从 false 改 true；缺字段时插入到状态行下一行；in_progress / done 不改字段）；拒绝各态（done 遇 true / 缺失 / `False` / 两行字段；卡不存在；无状态行；状态值为空的行）；`-  **human_gate**：false`（两个空格）与 `-\t**human_gate**：false` 的卡写 blocked-human → 原位改成 true（复审员的建议级：以前替换不动它）；空值字段行后面紧跟另一行 → 只改这一行，下一行逐字节保留。

### C2 新文件 `tests/test_auto009_loop_e2e.py`：真实循环脚本副本的端到端回归

复审员证明这条路可行（假的 opencode、codex 与测试桩）。在 tmp git 仓库里跑**真实的** `scripts/auto_dev_loop.sh` 副本，HOME 指临时目录。仓库布局：

```
scripts/auto_dev_loop.sh              真实脚本的副本
scripts/task_dependency_resolver.py   真实解析器的副本
scripts/primary_worktree_guard.sh     桩：exit 0（可执行）
scripts/parse_codex_review.py         桩：sys.exit(int(os.environ.get("FAKE_REVIEW_EXIT", "0")))
bin/opencode                          桩：--help 打印含 “opencode run” 的文字并 exit 0；run 读掉 stdin、exit 0
bin/codex                             桩：review --help 与 review --uncommitted 都 exit 0（后者打印一行）
.venv/bin/activate                    桩：把 .venv/bin 加到 PATH（脚本用 source .venv/bin/activate && … 跑测试）
.venv/bin/pytest                      桩：exit 0
tests/ tradingagents/ api/ frontend/ scheduler/ docs/   各放一个 .gitkeep（脚本的 git add 需要这些目录存在）
docs/TASKS.md、docs/DEVLOG.md
```

环境变量：`AUTO_DEV_OPENCODE_BIN=<仓库>/bin/opencode`、`AUTO_DEV_CODEX_BIN=<仓库>/bin/codex`、`AUTO_DEV_MAX_TASKS`、`FAKE_REVIEW_EXIT`（0 = 通过，10 = 有发现）、`HOME=<临时目录>/home`。先 `git init` + 配 user.name/email + 一次初始提交。每个场景都要断言卡片状态、字段、退出码与关键输出，并保证运行在 60 秒内结束。

场景：
1. **PASS 全链路**：X（ready+false，验收命令写 `` `pytest --version` ``）与 C（blocked-auto + auto_release + false，依赖 X），`AUTO_DEV_MAX_TASKS=1` → 退出码 0；X 变 `done -- commit <提交号>`、字段仍 false；C 变 `ready`；`Completed: 1`；`git log` 含实现提交与 `docs: mark X done after auto run`；用 `git show <实现提交>:docs/TASKS.md` 断言那次提交里 X 是 `in_progress — claimed …`（钉住领取写入）。
2. **NEEDS_HUMAN 全链路（复审发现用完轮数）**：`FAKE_REVIEW_EXIT=10`，池里另有 SECOND（ready+false）→ 退出码 1；X 变 `blocked-human — NEEDS_HUMAN…` 且字段变 `true`；输出里**没有** `unbound variable`；SECOND 仍是 `ready`（没有继续领取）；`Failed: 1`。
3. **claim 失败不被当成“没有任务”**：池里有 ready+true 冲突卡与一张正常 ready+false 卡 → 退出码非 0；输出不含 `No status=ready tasks found.`；两张卡逐字节不变。
4. **release 失败即停、不继续领取**：X 带一个有两行 `auto_release` 的下游，池里另有 SECOND → 退出码 1；X 的 done 已提交、下游仍 blocked-auto；SECOND 仍是 `ready`；输出恰有一次 `Status: RELEASE_BLOCKED`。
5. **解析器缺失**：不复制解析器 → 退出码非 0；TASKS.md 逐字节不变。
6. **测试失败**（`FAKE_TEST_EXIT` 让 pytest 桩退出 1，用尽轮数）→ 同场景 2 的 NEEDS_HUMAN 结论。

对每个场景，在返回里如实写明它在修复前跑是红还是绿（至少场景 2 在只做 B1 不做 B2 时必须是红）。

### C3 `tests/test_auto009_human_gate.py`

- 静态钉改成精确清单：脚本里 `update_task_status "` 的调用点恰好四处，文字分别是 `done -- commit ${COMMIT_HASH}" || exit 1`、`blocked-human — NEEDS_HUMAN, local knowledge preflight failed, …`、`in_progress — claimed $RUN_ID`、`blocked-human — NEEDS_HUMAN, see docs/task_runs/$RUN_ID`。
- 既有的写入方用例改成经薄封装走真实的 `write-status`（harness 里 `DEP_RESOLVER` 已经指向 tmp 仓库里的解析器副本），断言不变。
- 加一条：`ISSUES_LOG` 为空时两个 `for` 循环所在的写法是 bash 3.2 安全写法（静态断言脚本里不再出现 `for issue in "${ISSUES_LOG[@]}"`）。

### C4 `tests/test_auto007_dependency_aware_claim.py`

只在有用例因 A1 的行首锚定而需要调整夹具时才动；逐条说明。

## D. 交付

跑并如实报告退出码与计数：
```bash
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q
bash -n scripts/auto_dev_loop.sh
git diff --check
python3 scripts/task_dependency_resolver.py migrate --tasks-file docs/TASKS.md | tail -3   # 只读；应为 write 0
```
返回首行状态词；然后是改动清单、测试结果、端到端各场景修复前的红绿、**变异自查清单**（每行“改坏哪处 → 应变红的用例名”，必须覆盖 A1–A5、B1、B2 的每个守卫与每个调用点，以及复审员点名的七处循环脚本变异：删除收尾 NEEDS_HUMAN 写入、把它改成 in_progress、改知识库预检那处写入、删除或改写领取写入、claim 失败当成 NONE、claim 加 `|| true`、删除失败后的 break）、与说明不一致之处。
