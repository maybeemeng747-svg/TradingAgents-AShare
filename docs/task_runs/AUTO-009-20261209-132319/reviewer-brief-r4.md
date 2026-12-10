# AUTO-009 修复轮 5 —— 独立复审派发说明（第 4 轮，用户特批）

你是本任务的独立复审员（只读）。前三轮你都判了 FAIL；两轮修复名额用完后主会话在 2026-12-10 01:10 标了 NEEDS_HUMAN，用户当晚 21:3x 回复“再批一轮修复”。这是对特批这一轮修复结果的复审。你的任务仍然是找失败，不是找批准。主会话和实现工的任何说明都不是证据；下面的“处置”只是索引，是否真的修掉、有没有修出新问题，由你自己核对。用户只批了一轮：仍有阻断级发现就再次停下等人工，所以请照常从严。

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
- 变异验红：每个变异体先过 `ast.parse`（.py）或 `bash -n`（.sh，且要把变异体写进临时文件再检查）；语法错误导致的收集失败不算“变红”。原样模式必须存在且只替换一处。
- 不读取、不打印生产数据库；需要看任务池只读 `docs/TASKS.md`。

## 1. 复审范围（相对 HEAD `41f53af` 的未提交改动，10 个路径）

HEAD 自第 3 轮以来只多了一个纯文档提交 `41f53af`（三份复审报告、当时的运行档案、DEVLOG、AUTO-009 这一张卡的 blocked-human 状态），候选代码没有入库。

| 路径 | 本轮（修复轮 5）改了什么 |
|---|---|
| `scripts/task_dependency_resolver.py` | `_is_block_opener`（缩进的块开头行终止开头列表）；`_STRAY_FIELD_RE` 与 `parse_tasks` 里的扫描（字段样子的行记 `stray_field_line`，done 卡附属文字里的旧字段行进 `Task.tail_field_lines`）；`claim` 的一行 WARN 与 `dry-run` 的一个小节；`_SECTION_RE` 与三处定位正则（`[ \t]` 加 `[^\n]+?`，标题与 ID 同一行）；`_write_text_atomic`（任何一步失败都清理临时文件）；模块 docstring |
| `tests/test_auto009_resolver_hardening.py` | 新增八个用例类（块开头终止、嵌套子项不终止、字段名 × 位置 × 状态 270 个组合的矩阵、三个放行方向、写法变体两个位置、不该算的行、归属与检查范围、畸形标题），`TestAtomicWrite` 加五条，`TestCardLocatingAnchors` 加七条；十个既有用例按新契约改了预期；r14 把两条运行时跳过拆成了两组参数；r15 补 20 条（`claim` 的 WARN 行改成整行相等并加一个五卡卡池、附属文字里字段名去重、单独的 `<`、半角冒号/逗号/半角括号的变体、附属文字里大写的 `HUMAN_GATE` / `STATUS`、同一行后面还带规范字段名的近似写法、清理失败不盖住原错误、冒号后只有空白的标题行），套件里没有 skipped |
| `tests/test_auto009_human_gate.py` | `TestShellWriterIntegration` 加两条（循环脚本两处档案追加的 `|| exit 1`）；去掉一处行尾空白 |
| `scripts/auto_dev_loop.sh` | **本轮未改**（sha256 `da9f57a2…`，与第 3 轮复审时相同） |
| `tests/test_auto009_loop_e2e.py`、`tests/test_auto007_dependency_aware_claim.py` | **本轮未改** |
| `docs/TASKS.md` | 只改了 AUTO-009 这一张卡：状态行改成 `in_progress — 修复轮 5…`、字段由 `true` 改回 `false`、加一条“修复轮 5 授权”；迁移与其余人工处理自第 3 轮复审以来未变 |
| `.zcode/rules/tradingagents-development.md`、`.zcode/commands/tasks.md`、`docs/ZCODE_HANDOFF.md` | 主会话按新规则改写的协议说明（另更正一句“释放路径写状态经 write-status”） |
| `docs/task_runs/AUTO-009-20261209-132319/` | 运行档案（背景与证据，不是被审代码）；第 18–21 节是这一轮的记录 |

先读：`docs/TASKS.md` 里 `### AUTO-009:` 这张卡、你自己的第 3 轮报告 `docs/reviews/AUTO-009-20261210-r3-independent-review.md`、运行档案 `task.md` 第 18–21 节、实现工的规格 `worker-brief-r12.md`、`worker-brief-r13.md` 与 `worker-brief-r15.md`。

## 2. 第 3 轮发现的处置（索引；每一条都请你核对）

| # | 级别 | 第 3 轮发现 | 这一轮的处置 |
|---|---|---|---|
| 1 | P1 | 开头列表之外的字段行被静默忽略，三个方向放行：段落之后补写的依赖、卡末追加的门禁、改在后面的状态行；状态行被丢时没有任何诊断 | **规则换了**。开头列表里的规范字段行之外，凡是“长得像字段”的行（列表标记字符加可选粗体加字段名；缩进与否、加粗与否都算；夹在开头列表里的近似写法也算）不再静默忽略：在卡片段落里、或在段落之后而这张卡不是 done、或字段名是 `human_gate`，都记 `stray_field_line`，卡片不可领取、不可释放、不可当已完成依赖。唯一不记诊断的情形是 done 卡在卡片段落之后保留的旧字段行（`状态`、`depends_on`、`auto_release`），只进 `tail_field_lines` 提示——原因是真实任务池里确有 6 张 done 卡带 `#### 历史说明` 段落（见第 4 节）。测试：矩阵（5 个字段名 × 9 个位置 × 6 种状态）、`TestStrayDirectionBehaviors` 十一条、`TestStrayLineVariants`、`TestStrayRegionAttribution`、`TestNotFieldLookingLines` |
| 2 | P2 | 缩进的围栏或 HTML 块的开头行被当作缩进行跳过，其后顶格的示例行被当成字段 | 缩进行若是块的开头行（三个及以上反引号或波浪线、`$$`、`<` 加字母或 `!?/`、`#`）就终止开头列表；块里顶格的字段样子的行按第 1 条记诊断。测试：25 种块开头行 × 6 种缩进（1–4 个空格、制表符、空格加制表符），解析与 `_card_header_lines` 各一组；嵌套子项、数字编号子项、续行、制表符缩进的子项不终止（含真实池那两张卡的形状） |
| 3 | P2 | release 翻转与 migrate 插行的行首锚定没有用例 | 补四条：缩进的整卡示例排在真卡之前时，翻转与插行落在真卡；三段不成卡的伪标题排在真卡之前时同样落在真卡；r13 另加“伪标题后直接换行就是状态行”的写法（release、migrate、write-status 各一条） |
| 4 | P3 | 原子写只在替换失败时清理临时文件 | 清理包住打开、写入、fsync、替换全部步骤；进程内任何一步失败都不留 `*.tmp-auto009`。测试：fsync 抛错、写入磁盘满、写入被中断（r13 起后两条先在磁盘上建出临时文件）、替换失败。`.gitignore` 不在本卡允许修改的路径里，没有改；进程被强杀时的残留作为已知残余写进了规则文档 |
| 5 | P3 | 四处守卫没有用例：两处档案追加的 `|| exit 1`、原子写的 flush、缩进判断里的制表符 | 循环脚本两处守卫：`test_summary_append_failure_stops_before_done_commit`、`test_devlog_append_failure_stops_before_done_commit`（夹具从真实脚本原样提取函数，测试时读取脚本文本）；flush：fsync 探针在调用那一刻读磁盘上的临时文件；制表符：`test_card_header_lines_tab_indented_subitem_does_not_terminate` 等 |
| 6 | P3 | “只认开头列表”只管四个字段，优先级与验证命令仍扫整张卡；文档没说清；“释放路径写状态经 write-status”不准 | 三份协议文档改写：写明这条规则只管四个权限字段，优先级与验证命令仍由正则扫整张卡（既有行为，并提醒示例里不要放 `pytest …` 命令）；写明释放时的翻转由 `release` 子命令完成、write-status 用于领取与收尾 |
| 7 | P3 | 两种畸形标题下解析与写入不一致 | 标题必须与 ID 同一行、空白不许跨行；`###` 单独一行、`### T` 换行再写冒号、`### T:` 换行再写标题三种写法都不是卡，解析、write-status、release、migrate 四处一致。真实任务池 346 张卡的 ID、标题、卡体逐项不变 |
| 8 | P3 | 一个未跟踪的测试文件有一处行尾空白 | 已去掉 |

## 3. 必须自己做的事

1. **读完整 diff**：`git diff HEAD -- <上表路径>`（未跟踪的测试文件直接读）。重点读这一轮新增的代码：`_is_block_opener`、`_card_header_lines` 的缩进分支、`_STRAY_FIELD_RE`、`parse_tasks` 里 `matches = list(...)` 之后的扫描与分类、`Task.tail_field_lines`、`claim` 的 WARN、`dry-run` 的小节、四处标题与定位正则、`_write_text_atomic`。
2. **自己重跑门禁**（报告真实命令、退出码、计数）：四个测试文件各自单跑；正序、反序各合跑一遍；`bash -n scripts/auto_dev_loop.sh`；`git diff --check`；未跟踪文件的行尾空白自查。
3. **变异验红**：
   - 重做你第 3 轮的不等价存活变异（release 翻转与 migrate 插行的行首锚定、制表符缩进跳过、写入前的 flush、两处档案追加的 `|| exit 1`），说明现在各被哪条用例抓住。
   - 对这一轮新增的代码做变异：块开头判定的每一类（反引号、波浪线、`$$`、`<` 加字母、`<` 加 `!?/`、`#`）；扫描循环的每一步（跳过条件、位置判断、范围终点）；分类的每个分支；`_STRAY_FIELD_RE` 的每个字段名、标记种类、粗体、终结符、大小写；四处标题与定位正则里的 `[ \t]` 与 `[^\n]`；原子写的清理范围与 `except` 的范围；两处报告。没有被用例抓住的变异逐条列出，并说明它是否等价。主会话的清单在运行档案里可供对照（`mutations_r5_all.py` 共 87 个，结果 `mutation-round5-results.txt`，另有三批在 r14 之后的树上的结果），但不能替代你自己的。
4. **对抗绕过**（实现者、操作者、风控/数据真实性三个视角）。这一轮的核心主张是：**长得像字段的行要么是字段，要么有诊断，不存在被静默忽略的**。请重点找有没有哪种写法能让一个真字段被丢掉而系统看不出来；有没有哪种写法能让示例行冒充字段；done 卡附属文字的容让能不能被利用（比如在一张已 done 的卡后面补写什么，让下游照常被释放）；解析与写入两条路径在同一张卡上是否一致；定位正则在伪标题排在真卡之前时改的是哪一行；原子写在各种故障下是否真的不留残留；循环脚本两条新用例测的是不是真实脚本里的守卫。
5. **端到端**：核对用例跑的是真实脚本副本、桩没有让脚本走捷径；重做你前三轮的场景；两条新加的守卫用例用的是函数级夹具（从真实脚本原样提取函数）而不是整脚本，请判断这样够不够。
6. **真实任务池迁移审计（只读）**——见第 4 节的事实与命令，逐项核对。
7. **文档与行为一致**：三份协议文档与解析器的模块 docstring、函数 docstring 的每一句是否与实现一致。

## 4. 背景事实（仅供对照，不是证据；每一条都请你自己核对）

- **经过**：用户 2026-12-10 21:3x 回复“再批一轮修复”；21:48 主会话把任务卡改成 in_progress、字段改回 false 并在卡里记录授权。21:53 派实现工（规格 `worker-brief-r12.md`），派工后主会话自查出规格里的三处漏洞并逐条更正、通知到实现工：检查范围的终点（改为下一张卡的标题行）、标题不许跨行、开头列表之内的近似写法也要扫。22:4x 实现工返回；主会话做变异抽查后发现两条用例空转、若干注释与事实不符，23:00 派补充说明 `worker-brief-r13.md`。23:10 实现工交 r13（`DONE`），其中一处与说明不同并如实说明：混合大小写的规范字段行在开头列表之内是真实字段，会走正常的字段逻辑（主会话的说明写错了，以实现工的判断为准），它当时用运行时跳过处理了这两条；23:11 主会话派 r14，只把这两条跳过拆成两组参数（23:14 返回，断言未动，套件里不再有 skipped）。23:15 起主会话在最终树上把门禁、探针、真实池审计、逐字节重建和 64 个变异全部重跑了一遍。64 个里存活 5 个，主会话又补了两批针对终结符、大小写归一与报告的变异（23 个，其中 1 个是主会话自己写成语法错误的）：合计 10 个被主会话判为不等价的存活（后来更正：其中 1 个其实是等价的，主会话判错），判对的 9 个全部是用例没钉住、代码没有缺陷（其中一条是主会话自己定的用例写得有漏洞：`claim` 那行 WARN 的断言是子串，ID 互为前缀时分不出来）。23:40 派 r15 只补测试（20 条，23:43 返回，断言未放宽），之后在最终树上重跑门禁、探针与真实池审计，并用合并清单 87 个变异在最终树的冻结快照上全跑：81 个变红，6 个存活，主会话认定全部等价。
- **当前门禁**（主会话在最终树的真实工作区经隔离脚本重跑）：四个测试文件各自单跑 734 / 242 / 129 / 9，退出码都是 0；四文件正序、反序合跑各 1114 passed，没有 skipped；任务卡写明的验收命令 `tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` 是 123 passed、6 deselected；`bash -n`、`ast.parse` 与 `git diff --check` 通过，三个未跟踪的测试文件没有行尾空白。
- **主会话的绕过探针** `bypass_probe_r5.py`（档案目录）：89 项全过，0 个问题——你第 3 轮列的全部位置、块开头行、列表之内的近似写法、done 卡历史说明的容让与边界、不该算的正文、畸形标题。**这不替代你自己的对抗核查。**
- **主会话在仓库外副本做的变异抽查**（`spot_mutation_r5.py`，清单 `mutations_r5_all.py`，结果 `mutation-round5-results.txt`；每个变异体先过语法检查，只跑相关的测试文件）：三批合并 87 个变异体，在最终树的冻结快照上全跑，81 个有用例变红，6 个存活；存活的 6 个主会话认定等价（见本节末尾第 16 条），其中 1 个是起初判成不等价、复核后更正的。r15 之前那棵树上的三批结果另存为 `mutation-round5-results-r14tree-64.txt`、`mutation-round5b-results-r14tree.txt`、`mutation-round5c-results-r14tree.txt`，第一遍（r12 的树、42 个）是 `mutation-round5-results-r12tree-firstpass.txt`。**这不替代你自己的变异验红。**
- **更正第 3 轮的一处事实**：你在第 3 轮写“346 张卡里第 0 列的字段样子的行共 1283 行，全部落在各自开头那一段列表里，开头列表之外 0 行”，主会话当时也照抄了“零影响”。这个说法不准：F-001、HY-009、Q-001、KB-018、KB-020、FUND-007A 六张 done 卡在正卡字段之后有 `#### 历史说明：<被合并的卡>` 段落，里面保留着那张卡的完整字段行（状态、依赖、auto_release），都在卡片段落之外。声明依赖它们的卡是 UI-014、V-015、SCORE-001B（依赖 KB-020）与 V-014（依赖 KB-018），全部已 done。若对这些行一律记诊断，可当作已完成的卡会从 314 降到 309，迁移的逐字节重建也不再成立——这是 done 卡附属文字只提示不让卡失效的原因。`human_gate` 不留这个口子。
- **真实任务池在新解析器下的事实**：346 张卡，没有任何卡带诊断；`tail_field_lines` 恰好是上面六张卡（F-001、HY-009、FUND-007A 为 status、depends_on、auto_release，Q-001、KB-018、KB-020 为 status）；可当作已完成的 314 张；`claim` 退出码 0、仍输出 `UPSTREAM-1208-003`，stderr 只比第 3 轮多一行 `WARN tail_field_lines`；`migrate`（不带 `--apply`）末尾仍是 `346; write: 0; keep: 328; unresolved: 18`，点名一节仍是 12 张。
- **`docs/TASKS.md` 相对 HEAD**：新增 332 行、删除 4 行。新增里 328 行是 `human_gate`（326 行迁移写入、SCORE-006 人工补的一行、AUTO-009 卡由 true 改成 false 的一行），其余 4 行非字段行是：UPSTREAM-081-005 与 B-002-R1 的旧前缀 `blocked —` 规范成 `blocked-human —`（两行）、AUTO-009 的新状态行、“修复轮 5 授权”一条；删除的 4 行是那两条旧前缀状态行、AUTO-009 的旧状态行、AUTO-009 的 `human_gate：true`。逐字节重建：`01c0a87` 的任务池加 `hand-edits-before-migration.patch`，再用工作树的解析器 `migrate --apply`，结果的 sha256 是 `a6e13b93095109a9d815cb35168f84f0688123cdca34d29daddadc5b487c6e85`（即第 3 轮复审时的任务池）；它与当前工作树的 `docs/TASKS.md`（sha256 `2adcf01a…`）只差 AUTO-009 这一张卡：状态行不同，并多出“修复轮 4 记录”“修复轮 5 授权”两条；字段行两边都是 false。命令：

  ```bash
  T="$(mktemp -d)"; mkdir -p "$T/docs"
  git -C /Users/maybee/TradingAgents-AShare show 01c0a87:docs/TASKS.md > "$T/docs/TASKS.md"
  patch -p1 -s -d "$T" < /Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/hand-edits-before-migration.patch
  /Users/maybee/TradingAgents-AShare/.venv/bin/python /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py migrate --tasks-file "$T/docs/TASKS.md" --apply | tail -3
  shasum -a 256 "$T/docs/TASKS.md"; diff "$T/docs/TASKS.md" /Users/maybee/TradingAgents-AShare/docs/TASKS.md; rm -rf "$T"
  ```

- 主会话认定的未决与保留项（请核对它们是否被如实记录、有没有哪个其实该阻断）：
  1. 循环脚本 `recover_stale_lock` 里恢复 ready 的内联写入**多轮未改**（既有行为，另立卡）；协议文档写明它是 write-status 的例外。
  2. 状态前缀把紧随的 `-` 当边界（`blocked-auto-human` 判 blocked_auto），沿用旧规则，真实池零命中。
  3. E-001 ~ E-004 四张没有状态行的旧卡列为未决，不可领取、不可当已完成依赖；FUND-001（done）声明依赖 E-002。
  4. SCORE-006（in_progress）写 `human_gate：true` 是主会话的逐卡判断，用户尚未确认；AUTO-009 的字段由 true 改回 false 的依据是用户“再批一轮修复”的回复，仓库里除任务卡的那条记录外没有可核验的授权记录。
  5. 14 张 proposed 不写字段；提升为 ready 时必须显式写 false。
  6. `migration-history-notes.md` 列了 15 张状态说明带人工处理字样的 done 卡；`migrate` 点名一节用的是门禁字样表，点名 12 张。
  7. 写入协议在写 `blocked-human` 时会把已有的字段行原行改成 `true`（包括原来的非法值）；`migrate` 对非法值不更正、列为未决。
  8. `dry-run` 在有阻断问题时退出码仍为 0；`claim` 与 `release` 遇阻断问题退出码 1。
  9. ready 且缺字段的卡：`claim` 退出码 0、不领取、stderr 有 skip 与一行 WARN 汇总。
  10. `_is_dev_task` 的标题排除保持原样；`scripts/suggest_next_tasks.py` 的 done 口径漂移不在本卡允许修改清单内，未动。
  11. **新规则的边界**（取代第 3 轮说明里的第 11 条）：
      - done 卡在卡片段落之后（`####` 或 `---` 之后、下一张卡之前）的 `状态`、`depends_on`、`auto_release` 行只提示。这意味着：在一张已 done 的卡后面更深的标题下补一行 `状态`，不会改变它已 done 的事实。主会话的判断是它不授予权限（done 卡能给的只有“满足依赖”，而这一行不增加任何权限），且 `dry-run` 与 `claim` 都会点名；请判断这个边界该不该阻断。
      - 第 0 列围栏里写成整卡样子的示例（`### ID: …`）仍会被当成一张卡（解析器不跟踪围栏，既有行为）。
      - 不以列表标记字符开头的行不算长得像字段（`状态：见上文`、代码里的 `status = …`）；引用行、表格行里的写法也不算。
      - 块的开头行是放宽认的：缩进续行里以 `<` 或 `#` 开头的普通文字也会终止开头列表，其后的规范字段行会被记成 `stray_field_line`（失败方向，`claim` 与 `dry-run` 点名）。真实池零命中。
      - 优先级与验证命令仍用正则扫整张卡（HEAD 相同，既有行为），文档已写明。
      - 标题必须与 ID 同一行，但冒号后只有空白的标题行（`### ID: ` 后直接换行）算一张标题为空的卡：解析与三处写入的正则形状相同，四处一致（主会话在临时文件上实测：解析得到标题为空的卡，`write-status` 与 `release` 都找得到它）；r15 起有用例钉住（`test_whitespace_only_title_is_a_card_everywhere`）。
      - 带历史说明段落的 done 卡一旦被重新置为 `ready` / `in_progress`，段落里的旧字段行会让它带上 `stray_field_line`，`claim` 退出码 1 停住整批（真实任务池的副本上实测，规则文档里写了提醒）。
  12. 循环脚本在测试输出不含 `FAILED` / `ERROR` / `AssertionError` 时直接以退出码 1 退出、卡停在 in_progress：既有缺陷，本卡未改。
  13. `write-status` 不检查卡片的元数据诊断，对带 `stray_field_line` 的卡写 done 时不拒绝（写入成功）。写完之后卡是否可用取决于诊断还在不在：卡片段落里的字段样子的行（以及其它元数据诊断）还在，卡依旧不可当已完成依赖、不能当 release 依据（`test_appended_human_gate_true_never_grants_or_revokes`）；附属文字里的旧字段行则因为卡重新成为 done 而回到只提示——主会话在真实任务池的副本上实测：把带历史说明的 done 卡 KB-020 用 `write-status` 改成 `ready`，它带上 `stray_field_line`，`claim` 退出码 1；再写成 `done`，诊断消失。
  14. 原子写的 fsync 只覆盖临时文件，没有 fsync 目录项；进程被强杀可能留下 `TASKS.md.tmp-auto009`，它会让循环脚本的工作树检查拒绝下一次启动，需要人工删除（`.gitignore` 不在本卡允许修改的路径里）。
  15. 循环脚本两条新守卫用例用的是函数级夹具（测试时从真实脚本原样提取 `mark_done_and_release` 等函数），不是整脚本端到端；整脚本的端到端场景 4 覆盖这两处追加的成功路径。
  16. 主会话认定等价、没有再加用例的变异。最终树上仍然存活的 6 个（请逐个核对是不是真的等价）：扫描里的位置判断 `i < body_line_count` 改成 `<=`（段落后的第一行永远是 `---` 或 `####` 那一行，不会长得像字段）；检查范围的终点取下一张卡的标题行还是它的正文起点（差一行标题，不会长得像字段）；位置判断去掉“在开头列表里”（开头列表的行下标必然落在卡体里）；翻转与插行两个定位正则的展望里去掉 `---`（定位之后只看开头列表里的状态行）；跳过条件里的 `match` 改成 `search`（四个规范字段正则都以 `^` 开头；主会话起初把它判成了不等价，为它补的用例在最终树上没有抓住它，复核后更正）。此前认定、本轮没有再打的：`_BULLET_RE` 放宽成 `^\s*-\s+`（缩进行先被跳过或终止）；第 3 轮说明第 16 条列过的几个（write-status 拼回旧尾巴、标题跳过不再检查是不是标题、`auto_release` 正则的空值分支、缺解析器分支的 `exit 1`、顶部的 `ISSUES_LOG=()`）。

## 5. 报告格式（机械解析，必须严格遵守）

- 第一行单独一个词：`PASS`、`FAIL` 或 `UNKNOWN`。
- 必须有三个小节标题，分别含「门禁」「发现」「未覆盖」四个字样之一（英文 `gates` / `findings` / `uncovered` 也可以），不少于 8 个非空行、不少于 400 个非空白字符。
- 每条发现单独一行、行首用 `- [P0]` / `- [P1]` / `- [P2]` / `- [P3]` 标级别。**除发现行外，任何行都不要出现方括号级别标签，也不要以 P0–P3 开头**（解析器会把它们计成发现，把 PASS 变成 FAIL）。提到任务优先级时写在句子中间。
- 阻断级指会让门禁、claim/release、迁移、循环脚本在任何输入下产生错误结果、放行不该放行的卡、部分写入、或“把守卫改坏后测试仍全绿”的问题。前三轮的阻断级发现如果只修了一部分，按阻断级报告。拿不准就标出来并说明，不要替实现者圆。
- 每条发现给出可复现证据：文件与行号、最小复现（输入与实际输出 / 预期输出）、抓住它的用例名或“无用例”。
- 「未覆盖」一节如实写出你没时间或没法验证的内容。
