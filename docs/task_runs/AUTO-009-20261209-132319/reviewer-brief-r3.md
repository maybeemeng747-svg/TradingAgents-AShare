# AUTO-009 修复轮 4 —— 独立复审派发说明（第 3 轮）

你是本任务的独立复审员（只读）。前两轮你都判了 FAIL；这是对第二轮修复结果的复审。你的任务仍然是找失败，不是找批准。主会话和实现工的任何说明都不是证据；下面的“处置”只是索引，是否真的修掉、有没有修出新问题，由你自己核对。规则给两轮修复名额，这是最后一轮：仍有阻断级发现就停整批等人工，所以请照常从严。

## 0. 铁律

- **工作树零改动**：不编辑、不格式化、不暂存、不提交、不 stash、不 checkout/reset/restore 任何文件。需要动手验证（变异、改坏代码、跑失败路径）一律在 `/tmp` 下的仓库外副本里做，跑完删除副本。
- 测试只经 `scripts/isolated_pytest.sh` 跑。副本里这样跑（实证过的配方）：

  ```bash
  SRC=/Users/maybee/TradingAgents-AShare; DST="$(mktemp -d /tmp/ta-review-copy.XXXXXX)"
  rsync -a --exclude='.git' --exclude='.venv' --exclude='node_modules' --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' --exclude='.env' --exclude='.env.*' --exclude='logs' --exclude='var/db_backups' --exclude='__pycache__' --exclude='.opencode' --exclude='.codegraph' --exclude='.pytest_cache' "$SRC/" "$DST/"
  (cd "$DST" && PYTHON="$SRC/.venv/bin/python" scripts/isolated_pytest.sh <args>)
  ```

  不读 `.env`、任何密钥或凭据文件；不调用网络与任何模型 API。
- 不在真实工作区运行 `scripts/auto_dev_loop.sh`。即使在副本里运行它，也只在 tmp 仓库跑它的**副本**，并把子进程 `HOME` 指到临时目录（这个脚本启动时会读 `~/.openclaw/openclaw.json`）。
- 在真实工作区做语法检查时不要用 `python -m py_compile`；用 `PYTHONDONTWRITEBYTECODE=1` 或对读出的文本做 `ast.parse`。
- 变异验红：每个变异体先过 `ast.parse`（.py）或 `bash -n`（.sh）；语法错误导致的收集失败不算“变红”。原样模式必须存在且只替换一处。
- 不读取、不打印生产数据库；需要看任务池只读 `docs/TASKS.md`。

## 1. 复审范围（相对 HEAD `01c0a87` 的未提交改动，10 个路径）

| 路径 | 内容 |
|---|---|
| `scripts/task_dependency_resolver.py` | 整体重写：有界状态前缀、显式 `human_gate` 与元数据诊断、字段只认卡片开头那一段列表、`auto_release` 精确值、claim/release 共用闭包校验、释放协议、`migrate` 与 `write-status` 子命令、原子写（fsync、失败清理、漂移检查）、卡片定位锚定行首 |
| `scripts/auto_dev_loop.sh` | 删除旧 picker 回退；`update_task_status` 改为调用解析器 `write-status` 的薄封装；release 抽函数、失败即停并在档案里如实记录；领取调用点的显式失败守卫；bash 3.2 安全的数组展开 |
| `tests/test_auto007_dependency_aware_claim.py` | 既有用例按新契约更新与翻转 |
| `tests/test_auto009_human_gate.py` | 解析矩阵、闭包、释放协议、dry-run、migrate、写入方 tmp 仓库集成（含解析器缺失时写入方与释放函数各自的守卫）、调用点静态钉 |
| `tests/test_auto009_resolver_hardening.py` | 卡片开头列表规则（含你第 2 轮点名的绕过）、卡片定位锚定、解析器守卫、门禁字样逐词、`auto_release` 精确值、原子写、`write-status` |
| `tests/test_auto009_loop_e2e.py` | 真实循环脚本副本的端到端九个场景（假 opencode / codex / pytest 桩） |
| `docs/TASKS.md` | 真实池迁移：逐卡补 `human_gate`，另有三处人工逐卡处理（自第 1 轮复审以来未变） |
| `.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md` | 协议文档 |
| `docs/task_runs/AUTO-009-20261209-132319/` | 运行档案（背景与证据，不是被审代码）；第 12–16 节是两轮修复的记录 |

先读：`docs/TASKS.md` 里 `### AUTO-009:` 这张卡、`docs/DECISIONS.md` 的 ADR-008、运行档案 `task.md` 第 11–16 节、你自己的两份报告 `docs/reviews/AUTO-009-20261209-independent-review.md` 与 `docs/reviews/AUTO-009-20261209-r2-independent-review.md`。

## 2. 第 2 轮发现的处置（索引；每一条都请你核对）

| # | 级别 | 第 2 轮发现 | 这一轮的处置 |
|---|---|---|---|
| 1 | P1 | 围栏状态机是朴素切换，嵌套 / 不配对围栏、带信息串的闭合行、HTML 块里的示例行仍能冒充字段 | **规则换了**：字段行只认卡片开头那一段顶层列表（标题之后、第一段非列表内容之前），不再识别围栏。`parse_tasks`、release 的状态改写、migrate 的插行、`write-status` 共用 `_card_header_lines`。你点名的六种绕过逐个参数化；另有 12 种你没点名的写法（HTML 块的其它类型、CDATA、处理指令、引用、表格、段落、setext 下划线等）与 4 张正向对照。真实池 346 张卡零影响（主会话只读探针） |
| 2 | P2 | 门禁字样表逐词删除只有 3 个词会变红；9 个独立词删掉是放行方向 | 词表收敛到 12 个两两互不包含的词（删掉 7 个被包含的冗余项）；参数化遍历模块自己的词表，ready、blocked-auto、done 三种卡逐词钉住；词表整体另有一条钉 |
| 3 | P2 | `auto_release` 的值必须精确，这条守卫没有用例 | 参数化用例；并把值收紧成精确小写 `true` / `false`，其它值（`True`、`TRUE`、`1`、`yes`、`ture`、空值、`true（…）`）记诊断 `auto_release_illegal`（同时回应第 11 条）。真实池的值全部精确 |
| 4 | P3 | dry-run 的问题一节有问题时也先印 `(none)`，无用例 | 加断言：非空小节里没有 `(none)` |
| 5 | P3 | write-status 改写状态行没有整行断言 | 加整行断言（单测与端到端场景 1、2） |
| 6 | P3 | 协议文档说“写状态统一经 write-status”，过期锁恢复仍绕过 | **循环脚本本卡未改**（既有行为）；文档改成如实说法并写明过期锁恢复是例外；保留项的记录补全。见第 4 节保留项 1 |
| 7 | P3 | 协议文档“按 NEEDS_HUMAN 汇报”与循环脚本实际的 `RELEASE_BLOCKED` 不符；“可领取”漏了 picker 排除规则 | 文档改写；循环脚本在 release 失败时往 `summary.md` 与 `DEVLOG` 追加真实终态（`mark_done_and_release` 里两处追加，带 `|| exit 1`） |
| 8 | P3 | 端到端的假 pytest 固定打印含 `FAILED` 的文本，掩盖了循环脚本一处既有缺陷 | **循环脚本本卡未改**；桩的定义处加注释说明。见第 4 节保留项 13 |
| 9 | P3 | write-status 对元数据已非法的卡不拒绝写入 done | 保持现状。见第 4 节保留项 14 |
| 10 | P3 | 卡片定位正则不锚定行首 | 四个定位正则都锚定行首，并统一成 `^###\s+ID\s*:`（冒号前允许空白，顺带解决上一轮的保留项 3）。第 0 列围栏里的整卡示例仍会被当成卡，见第 4 节保留项 12 |
| 11 | P3 | `auto_release` 写错时静默按 false、没有诊断，大小写口径与 `human_gate` 不一致 | 并入第 3 条 |
| 12 | P3 | write-status 没有写入前漂移检查；原子写不 fsync | write-status 加漂移检查；原子写 flush + `os.fsync`，替换失败时清理临时文件再抛出 |

另采纳你在「门禁」一节指出的两处覆盖缺口：端到端补场景 8（`AUTO_DEV_MAX_TASKS=2` 的两任务批次）与场景 9（`KB-` 卡触发本地知识预检失败 → blocked-human + true，第四个写入调用点现在有了行为级的用例）。

## 3. 必须自己做的事

1. **读完整 diff**：`git diff HEAD -- <上表路径>`（新文件直接读）。重点读这一轮新增的代码：`_card_header_lines` 及其三个调用点、`_SECTION_RE` 与三个定位正则、`_AUTO_RELEASE_RE` 及 `auto_release_illegal`、`_GATE_MARKERS`、`_write_text_atomic`、`cmd_write_status` 的漂移检查，以及循环脚本 `mark_done_and_release` 里的两处档案追加。
2. **自己重跑门禁**（报告真实命令、退出码、计数）：四个测试文件各自单跑；正序、反序各合跑一遍；`bash -n scripts/auto_dev_loop.sh`；`git diff --check`。
3. **变异验红**：
   - 重做你第 2 轮的不等价存活变异（九个门禁字样的逐词删除、`auto_release` 值前缀匹配、dry-run 的 `(none)`、write-status 拼回旧尾巴），说明现在各被哪条用例抓住。
   - 对这一轮新增的代码做变异：卡片开头列表规则的每个分支（终止、缩进跳过、空行跳过、标题跳过）、`has_title`、四个定位正则的锚定、`auto_release` 的非法值诊断、漂移检查、fsync、失败清理、两处档案追加、知识预检失败分支的写入。没有被用例抓住的变异逐条列出。
4. **对抗绕过**（实现者、操作者、风控/数据真实性三个视角）。新规则是有意做成失败方向的：第一段非列表内容之后的一切都不是字段。请重点找：有没有哪种写法能让开头列表之外的行被当成字段；有没有哪种写法能让真字段被静默丢掉而系统又看不出来（比如字段前面多了一行什么）；`auto_release` 收紧之后有没有连带把合法的卡挡在外面；解析与写入两条路径在同一张卡上是否一致；`write-status` 的漂移检查、fsync 与失败清理在各种故障下的行为。
5. **端到端**：核对用例跑的是真实脚本副本、桩没有让脚本走捷径；重做你前两轮的场景（含两任务批次、过期锁恢复的两种情形），并想几个新的。
6. **真实池迁移审计（只读）**：
   - `git diff HEAD -- docs/TASKS.md` 里新增的行是否只有 `human_gate` 行，加上档案点名的三处人工处理；业务元数据零变化。
   - 旧池 + 旧解析器 对 新池 + 新解析器：分类零翻转、可领取集合不变。
   - 新解析器 `migrate`（不带 `--apply`）对新池应无卡可写；对旧池副本 `--apply` 的结果应与工作树里的 `docs/TASKS.md` 逐字节一致（命令见第 4 节）；迁移前 `--apply` 与迁移后只读跑，点名一节应相同。
   - 新规则对真实池的影响：346 张卡的字段行是否都在各自开头那一段列表里。
7. **文档与行为一致**：三份协议文档的每一句是否与实现一致（上一轮两处不实已改，请核对改后的说法）。

## 4. 背景事实（仅供对照，不是证据；每一条都请你自己核对）

- 实现经过：修复轮 2 两个小段——22:52–23:34（r9：上面第 1–12 条与两个端到端场景）、23:36–23:41（r10：`_card_header_lines` 的标题跳过只在传入整段文本时生效，解析与写入两条路径一致；若干 docstring 对齐新规则）、2026-12-10 00:21–00:25（r11，只加强用例：标题冒号前带空格的卡在 release 翻转与 migrate 插行两条路径上也被钉住）。此前的经过见上一轮派发说明 `reviewer-brief-r2.md`。
- 当前门禁（主会话在真实工作区经隔离脚本重跑）：四个测试文件各自单跑 129 passed / 240 passed / 123 passed / 9 passed，四文件反序合跑 501 passed；`bash -n` 与 `git diff --check` 通过。
- 主会话的绕过探针 `bypass_probe.py`（档案目录）：24 张“字段样子的行只在开头列表之外”的卡加 4 张正向对照，对修复前的解析器 18 项不过，对定稿 28 项全过。
- 主会话在仓库外副本做的变异抽查（定稿代码）：第 4 轮共 106 个变异体（解析器 71 个、循环脚本 35 个）：103 个变红，3 个经主会话核对为等价（删掉顶部的 `ISSUES_LOG=()`；`parse_ready_tasks` 缺解析器分支里的 `exit 1`；release 翻转前对当前状态再判一次——候选筛选已经保证只有 blocked-auto 卡会走到翻转）。其间发现两个真缺口（标题冒号前带空格的卡，在 release 翻转与 migrate 插行两条路径上没有用例），已由 r11 补上并复验变红。清单与结果在档案目录的 `mutations_r4*.py` 与 `mutation-round4-*.txt`。**这不替代你自己的变异验红。**
- 真实池迁移的事实（自第 1 轮复审以来未变）：`docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行。迁移前的三处人工处理在 `hand-edits-before-migration.patch`（AUTO-009 领取、UPSTREAM-081-005 与 B-002-R1 的旧前缀 `blocked —` 规范为 `blocked-human —`、SCORE-006 补 `human_gate：true`）；其余 326 行由 `migrate --apply` 写入。逐字节一致的复核命令：

  ```bash
  T="$(mktemp -d)"; mkdir -p "$T/docs"
  git -C /Users/maybee/TradingAgents-AShare show HEAD:docs/TASKS.md > "$T/docs/TASKS.md"
  patch -p1 -s -d "$T" < /Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/hand-edits-before-migration.patch
  /Users/maybee/TradingAgents-AShare/.venv/bin/python /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py migrate --tasks-file "$T/docs/TASKS.md" --apply | tail -1
  cmp "$T/docs/TASKS.md" /Users/maybee/TradingAgents-AShare/docs/TASKS.md && echo IDENTICAL; rm -rf "$T"
  ```

- 主会话认定的未决与保留项（请核对它们是否被如实记录、有没有哪个其实该阻断）：
  1. 循环脚本 `recover_stale_lock` 里恢复 ready 的内联写入**本卡未改**。它是既有行为：过期锁落在 done + false 的卡上，该卡被改回 ready 并再次执行；落在 blocked-human + true 的卡上，状态说明被覆盖成 ready，留下 ready + true 的冲突卡，整批在领取处以退出码 1 停住，TASKS.md 留在未提交状态。它不经 `write-status`、不同步字段、非原子。主会话已把它记为遗留、建议另立卡；协议文档现在写明它是例外。
  2. 状态前缀把紧随的 `-` 当边界（`blocked-auto-human` 判 blocked_auto）**本卡未改**。沿用旧解析器的边界规则，真实池零命中。
  3. E-001 ~ E-004 四张 2026-05 的卡没有状态行（标题写“✅ 已完成”），未补状态、未补字段，列为未决，不可领取、不可当已完成依赖；FUND-001（done）声明依赖 E-002。
  4. SCORE-006（in_progress）写 `human_gate：true`，依据是卡面“证据门禁”要用户指定交易日做真实回放；这是主会话的逐卡判断，用户尚未确认。AUTO-009 自身由 true 改 false 的依据是用户让按队列继续开发的指示，仓库内同样没有可核验的授权记录。
  5. 14 张 proposed 不写字段；提升为 ready 时必须显式写 false（协议文档有写）。
  6. `migration-history-notes.md` 列了 15 张状态说明带人工处理字样的 done 卡；`migrate` 输出末尾点名用的是门禁字样表，点名 12 张；只命中“闭环”的三张不算门禁字样。
  7. 写入协议在写 `blocked-human` 时会把已有的字段行原行改成 `true`（包括原来的非法值）；`migrate` 对非法值不更正、列为未决。
  8. `dry-run` 在有阻断问题时退出码仍为 0，只在报告里列出；`claim` 与 `release` 遇阻断问题退出码 1。
  9. ready 且缺字段的卡：`claim` 退出码 0、不领取、stderr 有 `skip (human_gate_missing)` 与一行 WARN 汇总；冲突、重复、非法值出现在相关闭包时才退出码 1。
  10. `_is_dev_task` 的标题排除（标题含 done / ✓ 即不领取）保持原样；真实池零命中。`scripts/suggest_next_tasks.py` 的 done 口径漂移不在本卡允许修改清单内，未动。
  11. **新规则的失败方向**：字段之前只要出现一行第 0 列的非列表内容（围栏、HTML、引用、表格、段落、更深的标题，哪怕只是一行自闭合的 HTML 注释、或列表项之间多出的一行没缩进的续写），其后的字段行都不被识别，这张卡不可领取、不可当已完成依赖；没有专门的诊断，只会出现在 `dry-run` 的缺字段一节与 `claim` 的 WARN 里。真实池零命中。
  12. 第 0 列围栏里的整卡示例（`### FAKE-1:` 顶格写在代码块里）仍会被当成一张卡：解析器不跟踪文档级的围栏。既有行为，真实池零命中。
  13. 循环脚本在测试输出不含 `FAILED` / `ERROR` / `AssertionError` 时直接以退出码 1 退出、卡停在 in_progress：既有缺陷，本卡未改；端到端的假 pytest 桩固定打印含 `FAILED` 的文本，桩处已加注释。
  14. `write-status` 对元数据已经非法的卡（例如两条状态行）写 done 时不拒绝：写入成功，写完的卡仍带诊断、不可当已完成依赖。保持现状。
  15. 原子写的 fsync 只覆盖临时文件，没有 fsync 目录项；三条写入路径（`release`、`migrate --apply`、`write-status`）都有漂移检查。
  16. 主会话认定等价、没有再加用例的变异：`_BULLET_RE` 放宽成 `^\s*-\s+`（缩进行先被跳过，字段正则本身又锚定 `^-`）；删掉顶部的 `ISSUES_LOG=()`；`parse_ready_tasks` 缺解析器分支里的 `exit 1`；`_flip_status_to_ready` 里翻转前对当前状态再判一次（候选筛选已经保证只有 blocked-auto 卡会走到翻转）。更正上一轮说明里的一处错误：单独删掉领取调用点的 `|| { … }` 并不是端到端不变红，它被静态钉和端到端场景 3 同时抓住。

## 5. 报告格式（机械解析，必须严格遵守）

- 第一行单独一个词：`PASS`、`FAIL` 或 `UNKNOWN`。
- 必须有三个小节标题，分别含「门禁」「发现」「未覆盖」四个字样之一（英文 `gates` / `findings` / `uncovered` 也可以），不少于 8 个非空行、不少于 400 个非空白字符。
- 每条发现单独一行、行首用 `- [P0]` / `- [P1]` / `- [P2]` / `- [P3]` 标级别。**除发现行外，任何行都不要出现方括号级别标签，也不要以 P0–P3 开头**（解析器会把它们计成发现，把 PASS 变成 FAIL）。提到任务优先级时写在句子中间。
- 阻断级指会让门禁、claim/release、迁移、循环脚本在任何输入下产生错误结果、放行不该放行的卡、部分写入、或“把守卫改坏后测试仍全绿”的问题。前两轮的阻断级发现如果只修了一部分，按阻断级报告。拿不准就标出来并说明，不要替实现者圆。
- 每条发现给出可复现证据：文件与行号、最小复现（输入与实际输出 / 预期输出）、抓住它的用例名或“无用例”。
- 「未覆盖」一节如实写出你没时间或没法验证的内容。
