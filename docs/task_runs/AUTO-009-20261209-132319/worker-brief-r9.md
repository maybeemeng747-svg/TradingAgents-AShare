# AUTO-009 实现工返工说明 r9（独立复审第 2 轮 FAIL 后的修复；这是最后一个修复名额）

工作区：`/Users/maybee/TradingAgents-AShare`。独立复审第 2 轮判 FAIL（一级 1 条、二级 2 条、三级 9 条），报告原文在 `docs/reviews/AUTO-009-20261209-r2-independent-review.md`，请先读它的「发现」一节。这一轮修完要再过一次独立复审，再不过整批停下等人工，所以每一条都要做扎实，不要顺手重构，也不要为了过用例放宽断言。

按下面的顺序做（A → B → C → D → E → F → G → H → I）。做不完就回报 `PARTIAL` 并写明停在哪一条，不要赶工。

## 允许修改的路径

- `scripts/task_dependency_resolver.py`
- `scripts/auto_dev_loop.sh`（只许改 H 里点名的位置）
- `tests/test_auto009_resolver_hardening.py`、`tests/test_auto009_human_gate.py`、`tests/test_auto009_loop_e2e.py`、`tests/test_auto007_dependency_aware_claim.py`（最后一个仅在既有断言因规则变化而必须更新时才动）

不改 `docs/`、`.zcode/` 下的任何文件（协议文档由主会话改）。不 `git add`、不提交、不 stash。不在真实工作区运行 `scripts/auto_dev_loop.sh`。测试一律经 `scripts/isolated_pytest.sh`。代码注释继续用 `# [AUTO-009] explicit_human_gate` 标注。

---

## A（一级）字段行规则改成“只认卡片开头的那一段列表”

复审员的发现：现在的围栏状态机是朴素切换，四反引号包三反引号、反引号围栏被波浪线行关闭、闭合行带信息串、HTML 注释里的行，都还能让示例行冒充显式字段，让卡被领取、让 done 示例满足依赖。把围栏规则补全是一场追不完的追赶（HTML 块还有七类）。主会话定的做法是换一条结构性的规则，不再识别围栏：

> 字段行只认**卡片开头那一段顶层列表**里的列表项。具体：从卡片正文第一行非空内容开始，逐行向下——空行与缩进行（以空格或制表符开头）跳过；第 0 列以 `- ` 加空白开头的行是字段行；遇到第 0 列的任何其它内容（围栏标记、HTML、引用、表格、段落、更深的标题等）就停止，这一行及其后整张卡里没有字段行。

这条规则下，示例行只要在卡片开头的列表之外就不可能是字段，不需要判断它在不在围栏里。主会话用只读探针核对过真实任务池：346 张卡的第一行非空内容都是顶层列表项，所有字段行都落在开头那一段里，规则变化对真实池零影响。

实现要求：

1. 把 `_top_level_lines(text)` 换成新函数（建议名 `_card_header_lines`，旧名字不要留），删掉 `_FENCE_RE`。入参是一张卡的文本，可能带标题行：如果第 0 行是标题行（`^#{1,6}\s`）就先跳过它。`parse_tasks`、`_status_line_of_section`、`cmd_write_status` 三处都改用它，规则只有这一份。
2. docstring 写清规则、写清为什么不做围栏识别（引用复审员的那几种绕过）。
3. 测试（放在 `tests/test_auto009_resolver_hardening.py` 的 `TestTopLevelFieldLines` 一类里；类名可以改成反映新规则的名字）：
   - **直接测新函数**：给定一段卡文本，返回的行下标与行文本恰好是开头列表里的那些；缩进的嵌套项、空行、围栏里的行都不返回；第 0 列围栏标记之后的顶层列表项也不返回。
   - **复审员点名的六种绕过，逐个参数化**，每种都要断言四件事：解析结果是“状态 ready、字段缺失、无诊断”（示例行没有被当成字段）；`claim` 退出码 0、输出 `NONE|||`；`write-status --status "done -- commit abc"` 退出码 1、文件逐字节不变；把示例写成 done 放进依赖后，下游卡不被领取。六种是：(a) 四反引号外层围栏包三反引号块，块里一行 `- **human_gate**：false`；(b) 反引号围栏被一行波浪线“关闭”后跟示例行；(c) 闭合行带信息串；(d) 波浪线外层包反引号；(e) 更长波浪线包更短；(f) HTML 注释 `<!--` … `-->` 里的行。另加两种：(g) `<div>` 块里的行；(h) 引用块里的行。
   - **正向**：真字段在前、第 0 列围栏示例在后（示例里有假的状态行与假的字段行）→ 真字段照常生效、卡片可领取、示例不产生重复诊断；`release` 翻转的是真状态行；`migrate --apply` 插在真状态行之后；示例逐字节不变。
   - **正向**：字段行之间夹空行（松散列表）、字段之间夹缩进的嵌套项，之后的同级列表项仍是字段行。
   - **失败方向（如实钉住）**：第 0 列的围栏、HTML、引用或段落出现在字段之前 → 开头列表为空或提前结束，其后的字段行不被识别：状态未知、字段缺失、不可领取；`write-status` 报找不到状态行、退出码 1、文件不变。写清这是有意的失败方向。
   - 既有用例里凡是因为“字段写在第 0 列围栏之后”而不再成立的，改写它们：意图是“示例不冒充字段”的，把真字段挪到示例前面；另加上面那条失败方向的用例。不要删弱断言。
4. 自检变异（都要真实施加并回报哪条用例变红）：去掉“遇到第 0 列非列表项就停止”（退化成“任何位置的顶层列表项都算字段”）；把缩进行当成终止；把空行当成终止；不跳过标题行；`_BULLET_RE` 放宽成 `^\s*-\s+`（直接测函数的那条应变红）。

## B（二级）门禁字样表瘦身，并逐词钉住

复审员的发现：19 个词逐个删除，只有「人工」「复核」「用户确认」三个词的删除会变红；`human`、`等孟`、`孟确认`、`待确认`、`拍板`、`strategic`、`门禁`、`暂停`、`搁置` 九个独立词删掉后测试仍全绿（删掉是放行方向）；另 7 个是被别的词包含的冗余项。

要求：

1. 从 `_GATE_MARKERS` 删掉 7 个冗余项：`needs_human`、`need_human`、`孟复核`、`待复核`、`孟拍板`、`待拍板`、`战略暂停`（它们分别被 `human`、`复核`、`拍板`、`暂停` 包含，删除后行为不变）。剩下 12 个：`人工`、`human`、`等孟`、`孟确认`、`待确认`、`拍板`、`strategic`、`门禁`、`暂停`、`搁置`、`复核`、`用户确认`。
2. 测试：
   - 一条断言词表里任何两个词互不包含（保持最小、每个词都能被单独钉住）。
   - 参数化遍历模块自己的 `_GATE_MARKERS`（不要在测试里另抄一份清单）：每个词配一句只命中这个词的状态说明（先断言 `_gate_markers_in` 恰好返回 `[该词]`），对 `ready` 与 `blocked-auto`（带 `auto_release：true`）两种卡各断言：`migrate` 列未决、依据 `unresolved_gate_in_status_text`；`--apply` 后文件逐字节不变；`claim` 不领取它。删掉任何一个词，对应参数必须变红。
   - `done` 卡同样参数化 12 个词：写 false 并在点名一节出现。
3. 自检变异：逐个删除 12 个词里的任意三个（至少包含 `human`、`门禁`、`搁置`），各自的参数变红。

## C（二级，并回应一条三级）`auto_release` 的值必须精确，非法值要诊断

复审员的发现：把 `_AUTO_RELEASE_RE` 放宽成值前缀匹配后测试仍全绿（下游卡写 `auto_release：true（需用户复核后才允许，暂不自动）` 会被当成 true 而被领取）；另指出写错的值（`ture`、`yes`、`1`）静默按 false、没有诊断，而 `TRUE`、`True` 又算 true，和 `human_gate` 的“精确小写”口径不一致。

要求：

1. 值只认精确的小写 `true` 或 `false`（字段名仍不分大小写）。字段行存在但值不是这两个（含 `True`、`TRUE`、`1`、`yes`、`ture`、空值、`true（…）`）→ 记诊断 `auto_release_illegal`，`auto_release` 按 false，卡片按元数据非法处理（不可领取、不可当已完成依赖、不会被释放；`dry-run` 的元数据诊断一节点名）。重复行的诊断 `auto_release_duplicate` 保持。真实池的值全部是精确的 true / false，零影响（你核对后把结果写进回报）。
2. 测试：对 `blocked-auto` 卡参数化上面这些非法值 → 不被领取、不被 `release` 翻转、`claim` 的 stderr 有 `metadata_invalid` 与 `auto_release_illegal`、`dry-run` 元数据诊断一节列出它；对 `ready` 卡写一个非法值 → `claim` 退出码 1；正向：精确的 `true` / `false` 照常。既有用例里如果有用 `True`、`TRUE` 当真值的夹具，改成 `true`，不要放宽断言。
3. 自检变异：值改成前缀匹配；给值匹配加 IGNORECASE；去掉非法值诊断——各自的用例变红。

## D（三级，只加断言）dry-run 的问题一节有问题时不得先印 `(none)`

复审员的发现：`if not problems:` 改成 `if True:` 后测试仍全绿。在既有的 `test_dry_run_three_sections_list_real_ids` 里按小节切开输出，断言非空的小节里没有 `- (none)`、紧跟标题的第一行就是真实条目。自检变异：`if not problems:` → `if True:` 应变红。

## E（三级，只加断言）write-status 改写状态行要整行断言

复审员的发现：把旧状态的尾巴拼回新状态后测试仍全绿（会写成 `done -- commit abc — claimed X`）。给 `TestWriteStatus` 的成功用例与端到端场景 1、2 加整行断言：写入后那一行恰好等于 `- **状态**：<新状态文本>`。自检变异：在改写处拼回 `line[status_sm.end(1):]` 应变红。

## F（三级）卡片定位的正则锚定行首

复审员的发现：`_SECTION_RE` 不锚定行首，代码块里缩进的整卡示例会被当成一张卡。要求：

1. `_SECTION_RE` 加行首锚定（多行模式）。三个定位卡片的正则（`_flip_status_to_ready`、`_insert_human_gate`、`cmd_write_status`）同样锚定行首，并统一成与解析器一致的 `^###\s+<ID>\s*:`（冒号前允许空白——这顺带解决主会话记的一条保留项）。节尾的向前查找不变。
2. 测试：卡正文里有缩进的 `    ### FAKE-1: 示例卡 (P0)` → 不被当成卡（`claim` 不会输出它，`write-status --task-id FAKE-1` 报找不到）；卡正文里有一行 `#### AUTO-009: 备注` → 不会多出一张同 ID 的卡；句中出现的 `### X:` 不算卡；标题写成 `### X :`（冒号前有空格）的卡能被解析、也能被 `write-status` 与 `migrate --apply` 写入。自检变异：去掉 `_SECTION_RE` 的行首锚定、去掉 `write-status` 的行首锚定——各自的用例变红。
3. 真实池核对：解析出的卡仍是 346 张、ID 与顺序不变（写进回报）。

## G（三级）write-status 加写入前漂移检查；原子写补 fsync 与失败清理

复审员的发现：`write-status` 读与写之间没有漂移检查（release 与 migrate 有）；原子写不 fsync。

1. `cmd_write_status` 在写之前重读文件，与开头读到的内容逐字节比较，不同就拒绝：stderr 写 `TASKS.md: refuse to write '<状态>' for <ID>: tasks file changed during the run (drift)`，退出码 1，不写。
2. `_write_text_atomic`：临时文件写完后 `flush` 并 `os.fsync`，再 `os.replace`；替换失败时删掉临时文件再把异常抛出去（不留残留）。
3. 测试：漂移——在读写之间（比如给 `_status_line_of_section` 打一个包装，第一次调用时先往文件末尾追加一行再调原函数）`write-status` 退出码 1、文件内容等于被并发修改后的内容（没有被覆盖）、stderr 含 `drift`；替换失败后目录里没有 `*.tmp-auto009`（扩展现有三条故障注入用例）；记录 `os.fsync` 的调用次数，成功写入各调用一次。
4. 自检变异：去掉漂移检查；去掉失败清理；去掉 fsync——各自的用例变红。

## H（三级，循环脚本）release 失败时档案要如实记录

复审员的发现：release 被拒时批次以 `RELEASE_BLOCKED` 停止，但 `summary.md` 仍写 `Final status: PASS`，`DEVLOG` 只有 release 之前写的完成条目，失败原因只在 `release.log` 与 stderr 里。

只改 `mark_done_and_release`：release 失败的分支里，往 `$RUN_DIR/summary.md` 追加一段（标题 `## Release`，一行 `- Final status (updated): RELEASE_BLOCKED — release after <TASK_ID> failed; downstream tasks were NOT released; no further task was claimed in this batch; needs human`），并往 `$DEVLOG_FILE` 追加一条（标题 `## <日期> | AUTO-002 Release Blocked`，含 Task、`Status: RELEASE_BLOCKED NEEDS_HUMAN`、Reason、Run archive 四行，格式参照文件里既有的 DEVLOG 条目）。不改暂存与提交逻辑（随后的提交仍只含 `docs/TASKS.md`）。这两处追加失败不得让流程继续往下提交：加 `|| exit 1`。

测试：harness 的 `test_release_refusal_marks_release_blocked` 与端到端场景 4 加断言——`summary.md` 同时含原来的 `Final status: PASS` 与新的 `Final status (updated): RELEASE_BLOCKED`，`DEVLOG.md` 含 `Release Blocked`。自检变异：删掉这两处追加——用例变红。

## I（只补测试）端到端补两个场景

复审员指出：七个场景都是 `AUTO_DEV_MAX_TASKS=1`，一个批次连续做两个任务的路径没有用例；第四个写入调用点（本地知识预检失败）只有静态钉。

- 场景 8（两任务批次）：`AUTO_DEV_MAX_TASKS=2`，池里 `X`（P1）与 `Y`（P2）都是 ready + false → 两张都写成 done、两个 `docs: mark … done` 提交、`Completed: 2`、退出码 0。
- 场景 9（本地知识预检失败）：池里第一张卡是 `KB-DEMO`（ready + false），第二张 `SECOND` → 退出码 1；`KB-DEMO` 是 blocked-human + 字段 true；summary 写 `NEEDS_HUMAN`；`SECOND` 没被动。（`HOME` 指到临时目录后知识库根目录不存在，预检自然失败。）

自检变异：删掉预检失败分支里的 `update_task_status` 那一行——场景 9 变红。

---

## 不改的（已决定，写进回报即可，不要动）

- 过期锁恢复 `recover_stale_lock` 里的内联改写：既有行为，本卡不改，协议文档由主会话改成如实的说法，另立卡处理。
- 循环脚本在测试输出不含 `FAILED` / `ERROR` / `AssertionError` 时直接退出的既有缺陷：不在本卡范围；端到端的假 pytest 桩保持原样，在桩的定义处加一行注释说明它掩盖了这个缺陷。
- `write-status` 对元数据已经非法的卡不整体拒绝：保持现状（失败方向；写 `blocked-human` 时原行改写字段是有意的）。

## 测试与核对（每一步做完都跑）

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
bash -n scripts/auto_dev_loop.sh
git diff --check
```

真实池只读核对（绝不对 `docs/TASKS.md` 用 `--apply`）：

```bash
.venv/bin/python scripts/task_dependency_resolver.py migrate --tasks-file docs/TASKS.md | tail -1
# 预期仍是：- tasks parsed: 346; write: 0; keep: 328; unresolved: 18；点名一节仍是 12 张
.venv/bin/python scripts/task_dependency_resolver.py claim --tasks-file docs/TASKS.md
# 预期：退出码 0，输出 UPSTREAM-1208-003|…
.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md | sed -n '/^## Blocking problems/,$p'
# 预期：阻断问题与元数据诊断两节都是 (none)，缺字段一节只有 E-001 ~ E-004
shasum -a 256 docs/TASKS.md   # 前后都必须是 a6e13b93095109a9d815cb35168f84f0688123cdca34d29daddadc5b487c6e85
```

## 变异自检怎么做

档案目录里有主会话的跑器 `docs/task_runs/AUTO-009-20261209-132319/spot_mutation.py`：把工作树复制到 `/tmp`、施加一个变异、先做语法检查、再跑四个测试文件。用法：写一个清单文件（`MUTATIONS = [(名字, 相对路径, 原样文本, 替换文本, 预期变红的用例), …]`，原样文本必须恰好出现一次），然后 `python3 docs/task_runs/AUTO-009-20261209-132319/spot_mutation.py /tmp/<清单>.py`。每个变异体约 16 秒，分批跑（每批不超过 15 个），跑完把输出文件留在 `/tmp` 并在回报里写路径。也可以用你自己的办法，但每个变异体都要先过 `ast.parse` 或 `bash -n`，并且必须真的施加。没有真施加的写“未验证”。

## 回报格式（如实）

1. A–I 每一条：改了哪些文件与位置（函数名、行号），有没有偏离本说明。
2. 四条测试命令的退出码与汇总行（基线 129 / 240 / 53 / 7，共 429；这一轮只会增加）；`bash -n` 与 `git diff --check` 的退出码。
3. 真实池只读核对的实际输出；`docs/TASKS.md` 前后 sha256。
4. 每个自检变异的实际结果（哪条用例变红；没变红的如实写并说明原因）。
5. 既有用例里改写了哪些、为什么（规则变化前后的意图对照）。
6. 任何拿不准、偏离或没完成的地方。
