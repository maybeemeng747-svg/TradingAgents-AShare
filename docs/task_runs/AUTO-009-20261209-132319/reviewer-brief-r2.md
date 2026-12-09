# AUTO-009 修复轮 4 —— 独立复审派发说明（第 2 轮）

你是本任务的独立复审员（只读）。第 1 轮你判了 FAIL，实现工按你的发现修了一轮，这是对修复结果的复审。你的任务仍然是找失败，不是找批准。主会话和实现工的任何说明都不是证据；下面的“处置”只是索引，是否真的修掉、有没有修出新问题，由你自己核对。

## 0. 铁律

- **工作树零改动**：不编辑、不格式化、不暂存、不提交、不 stash、不 checkout/reset/restore 任何文件。需要动手验证（变异、改坏代码、跑失败路径）一律在 `/tmp` 下的仓库外副本里做。
- 测试只经 `scripts/isolated_pytest.sh` 跑。副本里这样跑（实证过的配方）：

  ```bash
  SRC=/Users/maybee/TradingAgents-AShare; DST="$(mktemp -d /tmp/ta-review-copy.XXXXXX)"
  rsync -a --exclude='.git' --exclude='.venv' --exclude='node_modules' --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' --exclude='.env' --exclude='.env.*' --exclude='logs' --exclude='var/db_backups' --exclude='__pycache__' --exclude='.opencode' --exclude='.codegraph' --exclude='.pytest_cache' "$SRC/" "$DST/"
  (cd "$DST" && PYTHON="$SRC/.venv/bin/python" scripts/isolated_pytest.sh <args>)
  ```

  跑完删除副本。不读 `.env`、任何密钥或凭据文件；不调用网络与任何模型 API。
- 不在真实工作区运行 `scripts/auto_dev_loop.sh`。即使在副本里运行它，也只在 tmp 仓库跑它的**副本**，并把子进程 `HOME` 指到临时目录（这个脚本启动时会读 `~/.openclaw/openclaw.json`）。
- 在真实工作区做语法检查时不要用 `python -m py_compile`（它会写 `scripts/__pycache__`）；用 `PYTHONDONTWRITEBYTECODE=1` 或对读出的文本做 `ast.parse`。
- 变异验红：每个变异体先过 `ast.parse`（.py）或 `bash -n`（.sh）；语法错误导致的收集失败不算“变红”。原样模式必须存在且只替换一处。
- 不读取、不打印生产数据库；需要看任务池只读 `docs/TASKS.md`。

## 1. 复审范围（相对 HEAD `01c0a87` 的未提交改动）

| 路径 | 内容 |
|---|---|
| `scripts/task_dependency_resolver.py` | 整体重写：有界状态前缀、显式 `human_gate` 与元数据诊断、字段只认顶层字段行、claim/release 共用闭包校验、释放协议、`migrate` 与 `write-status` 子命令、原子写 |
| `scripts/auto_dev_loop.sh` | 删除旧 picker 回退；`update_task_status` 改为调用解析器 `write-status` 的薄封装；release 抽函数、失败即停；bash 3.2 安全的数组展开 |
| `tests/test_auto007_dependency_aware_claim.py` | 既有用例按新契约更新与翻转 |
| `tests/test_auto009_human_gate.py` | 解析矩阵、闭包、释放协议、dry-run、migrate、写入方 tmp 仓库集成（含解析器缺失时写入方与释放函数各自的守卫）、调用点静态钉 |
| `tests/test_auto009_resolver_hardening.py` | 第 1 轮点名的解析器守卫用例、顶层字段行规则、原子写故障注入、`write-status` |
| `tests/test_auto009_loop_e2e.py` | 真实循环脚本副本的端到端七个场景（假 opencode / codex / pytest 桩） |
| `docs/TASKS.md` | 真实池迁移：逐卡补 `human_gate`，另有三处人工逐卡处理 |
| `.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md` | 协议文档 |
| `docs/task_runs/AUTO-009-20261209-132319/` | 运行档案（背景与证据，不是被审代码）；第 12 节起是本轮修复的记录 |

先读：`docs/TASKS.md` 里 `### AUTO-009:` 这张卡、`docs/DECISIONS.md` 的 ADR-008、运行档案 `task.md` 第 11–12 节、你自己的第 1 轮报告 `docs/reviews/AUTO-009-20261209-independent-review.md`。

## 2. 第 1 轮发现的处置（索引；每一条都请你核对）

| # | 级别 | 第 1 轮发现 | 这一轮的处置 |
|---|---|---|---|
| 1 | P1 | 字段正则不锚定行首、不跳过代码块，卡体示例能冒充字段 | 字段只认顶层字段行（第 0 列以 `- ` 开头、不在围栏代码块内）。`parse_tasks`、`_flip_status_to_ready`、`migrate` 的插入、`write-status` 共用 `_top_level_lines` |
| 2 | P2 | 循环脚本真实调用点没被用例钉住（7 处变异存活） | 新增 `tests/test_auto009_loop_e2e.py`：真实脚本副本 + 假工具桩，七个场景；四个状态写入调用点与领取调用点的静态钉。写入协议并入解析器的 `write-status`，循环脚本只剩薄封装。领取调用点加显式失败守卫（`\|\| { …; exit 1; }` 加空输出守卫），不再只靠 `set -e` |
| 3 | P2 | NEEDS_HUMAN 收尾在 bash 3.2 下空数组展开崩溃、退出码 0 | 两处循环用 `${ISSUES_LOG[@]+"${ISSUES_LOG[@]}"}`，文件开头声明 `ISSUES_LOG=()`；端到端场景 2、6 断言退出码 1、blocked-human + true、无 `unbound variable` |
| 4 | P2 | 解析器五类守卫改坏后无用例 | `tests/test_auto009_resolver_hardening.py` 逐条补用例：`FALSE` 非法、四个重复计数的 IGNORECASE、候选自身的重复 ID、blocked-human + false 不当叶子、dry-run 三节内容 |
| 5 | P2 | 重复 ID 诊断对人工持有叶子豁免 | 闭包内每个成员（根与叶子都算）的重复 ID 都报 |
| 6 | P2 | migrate 给状态说明里写明人工门禁的 ready / blocked-auto 卡写 false | 这类卡列未决、不写字段（`unresolved_gate_in_status_text`）；done 卡照旧写 false，并在输出末尾点名 |
| 7 | P3 | 写入方检测与替换的字段行写法不一致 | 已被 `write-status` 取代：原地替换认 `-\s+` 的各种写法 |
| 8 | P3 | 过期锁恢复不区分状态，一律改回 ready | **本卡未改**，见第 4 节保留项 1 |
| 9 | P3 | 协议文档“可领取”漏了 blocked-auto + auto_release | 三份文档已改 |
| 10 | P3 | 缺 done 卡人工说明的逐卡记录 | 档案 `migration-history-notes.md`（15 张逐卡判断 + 非 done 卡处理）；`migrate` 输出末尾点名 done 卡（这一轮补成 keep 行也点名） |
| 11 | P3 | 前缀边界把紧随的 `-` 当边界 | **本卡未改**，见第 4 节保留项 2 |
| 12 | P3 | 非原子写 TASKS.md | release、`migrate --apply`、`write-status` 都走 `_write_text_atomic`（同目录临时文件 + `os.replace`），带故障注入用例 |

## 3. 必须自己做的事

1. **读完整 diff**：`git diff HEAD -- <上表路径>`（新文件直接读）。重点读这一轮新增的代码：`_top_level_lines`、四个字段正则、`parse_tasks`、`_closure_problems`、`_migrate_rows`、`cmd_migrate`、`_write_text_atomic`、`cmd_write_status`，以及循环脚本的 `update_task_status`、`release_downstream`、领取调用点的两道守卫、两处 `ISSUES_LOG` 循环、`mark_done_and_release`。
2. **自己重跑门禁**（报告真实命令、退出码、计数）：
   - 四个测试文件各自单跑：`tests/test_auto007_dependency_aware_claim.py`、`tests/test_auto009_human_gate.py`、`tests/test_auto009_resolver_hardening.py`、`tests/test_auto009_loop_e2e.py`
   - 四个文件正序、反序各跑一遍，看有没有顺序依赖
   - `bash -n scripts/auto_dev_loop.sh`；`git diff --check`
3. **重做你第 1 轮的存活变异**：报告里“其余 17 个见发现”的那些，逐个重做并说明现在被哪条用例抓住。然后对这一轮新增的代码做变异（字段行规则、`write-status` 的每个拒绝分支、原子写、门禁字样、点名一节、`ISSUES_LOG` 的安全展开、四个状态写入调用点、领取调用点的两道守卫、解析器缺失时写入方与释放函数各自的守卫），列出“变异 → 抓住它的用例名”；**没有被用例抓住的变异逐条列出**（把守卫改坏后测试仍全绿，按阻断级报告）。
4. **端到端**：核对 `tests/test_auto009_loop_e2e.py` 跑的是不是真实脚本的副本、桩有没有让脚本走捷径（比如让失败路径被跳过）；重做你第 1 轮的五种场景，再想几个新的（例如 release 被拒之后、claim 返回非 NONE 但后续步骤失败、解析器存在但 `write-status` 拒绝写入）。
5. **对抗绕过**（实现者、操作者、风控/数据真实性三个视角）。重点找：任何能让“人工门禁未解除 / 元数据非法 / 未迁移 / 状态不明”的卡被领取、被自动释放、或被当成已完成依赖的路径；`write-status` 在各种畸形卡片上的行为（缺字段、重复字段、非法值、字段只在代码块里、状态行只在代码块里）；条件上下文里被忽略的 `set -e`；解析器缺失或退出码异常时的回退；release 的部分写入、写入前漂移。
6. **真实池迁移审计（只读）**：
   - `git diff HEAD -- docs/TASKS.md` 里新增的行是否只有 `human_gate` 行，加上档案点名的三处人工处理；业务元数据零变化；状态行原文除上述卡片外零变化。
   - 旧池 + 旧解析器 对 新池 + 新解析器：分类零翻转、可领取集合不变。
   - 新解析器 `migrate`（不带 `--apply`）对新池应无卡可写（幂等）；对旧池副本 `--apply` 的结果应与工作树里的 `docs/TASKS.md` 逐字节一致（命令见第 4 节）。迁移前 `--apply` 与迁移后只读跑，点名一节应相同。
   - 新解析器 `dry-run` 的三节是否与真实池一致。
7. **文档与行为一致**：三份协议文档的每一句是否与实现一致。

## 4. 背景事实（仅供对照，不是证据；每一条都请你自己核对）

- 实现经过：实现工四段——13:24–13:40（因高峰期停工中断，只重写了解析器，带回一处前缀边界缺陷）、19:00–19:10（补循环脚本与测试、修缺陷）、19:31–19:33（返工）、20:16–20:34（修复轮：按你的 P1 与五条 P2 及建议级第 7、9、10、12 条改）、20:44–20:46（两处小补：`migrate` 点名一节覆盖 keep 行；门禁字样表补 `复核`、`用户确认`）、21:00–21:03（只补测试：release 与 write-status 两条路径的原子写故障注入用例）、21:18–21:30（领取调用点的显式失败守卫与空输出守卫，加对应的端到端断言、场景 7 与静态钉）、21:42–21:44（解析器缺失时写入方与释放函数各自守卫的两条用例）。
- 当前门禁（主会话在真实工作区经隔离脚本重跑）：四个测试文件各自单跑 129 passed / 240 passed / 53 passed / 7 passed，四文件反序合跑 429 passed；`bash -n scripts/auto_dev_loop.sh` 与 `git diff --check` 通过。
- 主会话在仓库外副本做的变异抽查：第 1 轮 63 个（5 个存活）、第 2 轮 19 个（全部抓住）、第 3 轮解析器 34 个（32 个变红，1 个等价，1 个真缺口已补）、第 3c 轮循环脚本 33 个（31 个变红，其中两个是补用例后复验变红的；2 个经核对等价）、解析器 34 个在定稿测试文件上的复跑（33 个变红，1 个等价，就是上面那一个）。合计 67 个变异体，64 个变红，3 个经主会话核对为等价（见下方保留项 13）。清单与结果在档案目录的 `mutation-*` 与 `mutations_r3*.py`。**这不替代你自己的变异验红。** 主会话的跑器在第 3 轮之前对 shell 变异体的“语法检查”检查的其实是原文件而不是变异体（已修正）；前两轮 shell 变异体的结论以变红的用例名为据，不是以语法检查为据。
- 真实池迁移的事实：`docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行。迁移前的三处人工处理在 `hand-edits-before-migration.patch`（AUTO-009 领取、UPSTREAM-081-005 与 B-002-R1 的旧前缀 `blocked —` 规范为 `blocked-human —`、SCORE-006 补 `human_gate：true`）；其余 326 行由 `migrate --apply` 写入。逐字节一致的复核命令：

  ```bash
  T="$(mktemp -d)"; mkdir -p "$T/docs"
  git -C /Users/maybee/TradingAgents-AShare show HEAD:docs/TASKS.md > "$T/docs/TASKS.md"
  patch -p1 -s -d "$T" < /Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/hand-edits-before-migration.patch
  /Users/maybee/TradingAgents-AShare/.venv/bin/python /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py migrate --tasks-file "$T/docs/TASKS.md" --apply | tail -1
  cmp "$T/docs/TASKS.md" /Users/maybee/TradingAgents-AShare/docs/TASKS.md && echo IDENTICAL; rm -rf "$T"
  ```

- 主会话认定的未决与保留项（请核对它们是否被如实记录、有没有哪个其实该阻断）：
  1. 循环脚本 `recover_stale_lock` 里恢复 ready 的内联写入**本卡未改**（第 1 轮建议级第 8 条）。理由：它是既有行为，不在任务卡的实现要点与验收里；它只改状态行、不动 `human_gate` 字段，所以 blocked-human + true 的卡被改回 ready 后是 ready + true 冲突卡、不可领取，会被再次执行的只有 done + false 的卡。主会话已把它记为遗留、建议另立卡。它不经过 `write-status` 这一点也请你看一眼。
  2. 状态前缀把紧随的 `-` 当边界（`blocked-auto-human` 判 blocked_auto）**本卡未改**（第 1 轮建议级第 11 条）。理由：沿用旧解析器的边界规则，真实池零命中；这类卡的状态说明里带门禁字样，`migrate` 列未决、不写字段，因此不可领取。
  3. 定位卡片的正则，写入方要求 `### ID:`，解析器是 `### ID\s*:`（冒号前可有空格）。这种标题的卡能被解析但写不了，写入方报找不到任务、退出码 1；真实池没有这种标题。失败方向是拒绝，未改。
  4. E-001 ~ E-004 四张 2026-05 的卡没有状态行（标题写“✅ 已完成”），未补状态、未补字段，列为未决，不可领取、不可当已完成依赖；FUND-001（done）声明依赖 E-002。
  5. SCORE-006（in_progress）写 `human_gate：true`，依据是卡面“证据门禁”要用户指定交易日做真实回放、“三项未闭合前不标 done”；这是主会话的逐卡判断，用户尚未确认。AUTO-009 自身由 true 改 false 的依据是用户让按队列继续开发的指示，仓库内同样没有可核验的授权记录。
  6. 14 张 proposed 不写字段；提升为 ready 时必须显式写 false（协议文档有写）。
  7. `migration-history-notes.md` 列了 15 张状态说明带人工处理字样的 done 卡（主会话用宽口径筛出候选后逐卡读）。`migrate` 输出末尾点名用的是更窄的门禁字样表，点名 12 张；只命中“闭环”的三张不算门禁字样。
  8. 写入协议在写 `blocked-human` 时会把已有的字段行原行改成 `true`（包括原来的非法值）；`migrate` 对非法值不更正、列为未决。
  9. `dry-run` 在有阻断问题时退出码仍为 0，只在报告里列出；`claim` 与 `release` 遇阻断问题退出码 1。
  10. release 被拒时循环脚本仍提交已写入的 done 状态，然后以 `RELEASE_BLOCKED` 停止整批（不走 NEEDS_HUMAN 段）。
  11. ready 且缺字段的卡：`claim` 退出码 0、不领取、stderr 有 `skip (human_gate_missing)` 与一行 WARN 汇总；冲突、重复、非法值出现在相关闭包时才退出码 1。
  12. `_is_dev_task` 的标题排除（标题含 done / ✓ 即不领取）保持原样；真实池零命中。`scripts/suggest_next_tasks.py` 的 done 口径漂移不在本卡允许修改清单内，未动。
  13. 主会话认定等价、没有再加用例的变异，请你判断是否真的等价：`_BULLET_RE` 放宽成 `^\s*-\s+`（四个字段的正则本身锚定 `^-`，缩进行进了顶层行也没有消费者会匹配）；删掉顶部的 `ISSUES_LOG=()`（`${arr[@]+"${arr[@]}"}` 对未声明的数组同样成立）；`parse_ready_tasks` 缺解析器分支里的 `exit 1`（删掉后 `python3` 对不存在的文件以 2 退出，再被领取调用点的显式守卫拦下，退出码与报错文字不变）；单独删掉领取调用点的 `\|\| { … }`（顶层 `set -e` 仍会拦住真实的 claim 失败，端到端不变红，由静态钉钉住）。主会话曾把写入方与释放函数里“缺解析器时 `return 1`”也误判为等价，第 3c 轮核对后更正：`return 0` 会让函数谎报成功，已补用例（r8）。

## 5. 报告格式（机械解析，必须严格遵守）

- 第一行单独一个词：`PASS`、`FAIL` 或 `UNKNOWN`。
- 必须有三个小节标题，分别含「门禁」「发现」「未覆盖」四个字样之一（英文 `gates` / `findings` / `uncovered` 也可以），不少于 8 个非空行、不少于 400 个非空白字符。
- 每条发现单独一行、行首用 `- [P0]` / `- [P1]` / `- [P2]` / `- [P3]` 标级别。**除发现行外，任何行都不要出现方括号级别标签，也不要以 P0–P3 开头**（比如不要写“[P1]：0 条”或以“P0–P2 均未发现”开头的行——解析器会把它们计成发现，把 PASS 变成 FAIL）。提到任务优先级时写在句子中间。
- 阻断级指会让门禁、claim/release、迁移、循环脚本在任何输入下产生错误结果、放行不该放行的卡、部分写入、或“把守卫改坏后测试仍全绿”的问题。第 1 轮的阻断级发现如果只修了一部分，按阻断级报告。拿不准就标出来并说明，不要替实现者圆。
- 每条发现给出可复现证据：文件与行号、最小复现（输入与实际输出 / 预期输出）、抓住它的用例名或“无用例”。
- 「未覆盖」一节如实写出你没时间或没法验证的内容。
