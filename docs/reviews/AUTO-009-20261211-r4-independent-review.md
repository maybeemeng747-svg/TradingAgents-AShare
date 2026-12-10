FAIL

## 门禁

工作树：HEAD `41f53af`、暂存区为空；复审结束时 10 个复审路径的 sha256 与运行档案目录的整体摘要同我开始时记录的一致，`git status` 仍是 32 行，`.gitignore` 未动。本轮对工作树零写入：语法检查用 `ast.parse`，探针、变异、端到端、真实池副本都在 `/tmp` 下的仓库外副本与临时目录里，跑完已删除。循环脚本、端到端用例与 AUTO-007 用例本轮未改，指纹与说明一致（循环脚本 `da9f57a2…`）。

门禁（真实工作区，命令前缀都是 `PYTHONDONTWRITEBYTECODE=1 scripts/isolated_pytest.sh`）：
- `tests/test_auto007_dependency_aware_claim.py -q`：退出码 0，最后一行 `129 passed in 4.01s`
- `tests/test_auto009_human_gate.py -q`：退出码 0，`242 passed in 7.50s`
- `tests/test_auto009_resolver_hardening.py -q`：退出码 0，`734 passed in 17.87s`
- `tests/test_auto009_loop_e2e.py -q`：退出码 0，`9 passed in 9.95s`
- 四文件正序合跑：退出码 0，`1114 passed in 38.45s`；反序合跑：退出码 0，`1114 passed in 37.06s`。没有 skipped、xfail、warning，四个文件里也没有 skip 类标记，与主会话的计数一致。
- 任务卡的验收命令 `tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'`：退出码 0，`123 passed, 6 deselected`；单跑被排除的那一组：退出码 0，`6 passed, 123 deselected`。
- `bash -n scripts/auto_dev_loop.sh`：退出码 0。`git diff --check HEAD -- <10 个路径>`：退出码 0、无输出。三个未跟踪的测试文件用 grep 自查行尾空白：无命中。五个 Python 文件对读出的文本做 `ast.parse`：通过。
- 主会话的 `bypass_probe_r5.py`（只读，临时目录）我也跑了一遍：退出码 0，`probes: 89; problems: 0`。

变异验红（仓库外副本；每个变异体先过 `ast.parse` 或写进临时文件过 `bash -n`，原样模式在作用域内恰好出现一次，变异后的源码确实不同于原码；每个变异体跑四个测试文件，基线 1114 passed）：共 210 个条目，有效 197 个：172 个变红，25 个存活。其中 13 个第一次没有施加成功，都是我自己的清单写错（12 个是模式在整份文件里不唯一或行号范围差一行，1 个是语法错误），改正后重跑并计入上面的数字。

第 3 轮的不等价存活变异逐个重做，现在抓住它们的用例：
  - release 翻转与 migrate 插行的行首锚定：`test_release_flips_real_card_not_indented_doc_example`、`test_migrate_inserts_into_real_card_not_indented_doc_example`（write-status 的同款去锚由 `test_indented_fake_card_not_parsed` 抓住）。
  - 缩进判断里的制表符：`test_card_header_lines_tab_indented_subitem_does_not_terminate` 与 `test_nested_and_tab_subitems_do_not_terminate`。
  - 原子写的 flush：`test_atomic_write_flush_reaches_disk_before_fsync`。
  - 循环脚本两处档案追加的 `|| exit 1`：`test_summary_append_failure_stops_before_done_commit`、`test_devlog_append_failure_stops_before_done_commit`，各只被这一条抓住。两条用例的夹具我读过：测试时从真实脚本的文本里原样截取 `mark_done_and_release` 等函数，把追加目标做成同名目录，断言退出码 1、没有 done 提交、done 状态已写入未提交。我的判断是这样够用：守卫是函数内的局部行为，夹具的调用上下文（在 `if !` 条件里调用）与真实主流程相同，`exit 1` 在两处都直接结束脚本；缺的只是整脚本级别没有“追加失败”的场景，成功路径由端到端场景 4 覆盖。

这一轮新增代码的变异（括号里是变红的用例数）：
  - 块开头判定：逐类去掉反引号围栏、波浪线围栏、`$$`、`#`、`<` 加字母、`<` 加 `!?/`（10 到 90 条，主要是 `test_indented_block_opener_terminates_and_stray_is_diagnosed` 的 150 个参数）；去掉长度保护（2 条，`test_lone_angle_bracket_lines_are_not_block_openers`）；只认闭合标签（20 条）；不 strip（270 条）；删掉缩进分支里的块开头判断、改成跳过、条件取反（各 270 到 280 条）。
  - 扫描循环：跳过条件去掉“在开头列表里”（441 条）、去掉“匹配规范字段”（6 条）；检查范围到文件末尾、取到下一张卡整段末尾（各 91 条）、只扫卡体（74 条）、只扫附属文字（466 条）、下标整体偏移一行（220 条）；位置一律当附属文字（29 条）、一律当卡片段落（15 条）；不去首尾空白（5 条）；字段名不转小写（2 条，两条大写用例）、转大写（14 条）、不归一“状态”（7 条）；开头列表行号集合为空（222 条）、偏移一位（91 条）。
  - 分类：卡片段落不强制记诊断（29 条）；去掉 human_gate 例外（4 条）；去掉 done 条件（45 条）、done 取反（60 条）、其余分支不记诊断（59 条）；诊断不去重（15 条）；附属字段名不去重（1 条）；不记录附属字段（15 条）；只看第一行或最后一行（各 3 条）。
  - 字段样子正则：五个字段名逐个删除（57 到 189 条）；标记只认短横线（3 条）、去掉数字编号（2 条）、去掉加号（1 条）；两处粗体改成必须有（3 条与 2 条）；终结符逐个去掉（空白 3、全角冒号 454、逗号 2、全角括号 2、半角括号 2、行尾 2、只剩冒号逗号 7）；去掉不分大小写（4 条）；标记后必须留空格（2 条）。
  - 标题与定位正则：解析正则的三处空白、标题跨行、标题可空（3 到 7 条）、去掉 `---` 终止符（6 条，上一轮存活的那个终止符变异现在变红）；三个定位正则的行首锚定各 1 条；`###` 后的空白、冒号前后的空白、标题跨行、标题可空（1 到 29 条）。
  - 原子写：清理只包住替换（3 条：fsync 抛错、磁盘满、被中断）；`except` 缩成 OSError（1 条，被中断那条）；清理失败盖住原错误（1 条）；删 fsync（4 条）；不清理（6 条）；吞掉异常（7 条）；清理删错文件（7 条）；改成直接写目标文件（9 条）、写目标文件再替换（70 条）、替换方向写反（58 条）；改临时文件名（3 条）。
  - 两处报告：删 WARN（2 条）、只列最后一张（1 条）、列错卡（2 条）、改文字（2 条）、倒序（1 条）；dry-run 小节清空（2 条）、只印第一个字段名（2 条）、改标题文字（1 条）、去反引号（2 条）。
  - 循环脚本（本轮未改，回归用）：done 写入守卫、提交守卫、释放条件取反、`release_failed` 丢失、两处档案文字说谎、不 `git add`、DEVLOG 守卫改成 `|| true`，全部变红。
  - 解析器旧守卫的回归子集（前缀边界、人工持有叶子、重复 ID、done 判定、claim 与 release 的各项拒绝、三处漂移检查、迁移规则、门禁字样等）除下文三个存活者外全部变红。

存活的 25 个：
  - 等价 15 个：位置边界改成小于等于（下标等于卡体行数的那一行是 `###` 或 `---` 那一行，不会长得像字段）；位置判断去掉“在开头列表里”；跳过条件的 match 改成 search；字段样子正则的 match 改成 search（这几条正则都以行首锚定）；三个定位正则的展望里去掉 `---`（定位之后只看开头列表里的状态行，`---` 本身是第 0 列的其它内容，照样终止）；清理时去掉 missing_ok（FileNotFoundError 被随后的 except OSError 吞掉）；`<` 后只认 ASCII 字母（CommonMark 的标签名本来就以 ASCII 字母开头）；传了 has_title 时无条件跳过第 0 行（三个调用点第 0 行总是标题）；检查范围先去掉结尾换行；翻转前对当前状态的再判（候选筛选已经保证只有 blocked-auto 卡会走到翻转）；索引保留第一次出现（重复 ID 在 claim 与 release 里都被拒绝并点名）；write-status 把旧状态尾巴拼回（上一轮已更正为等价，本轮仍存活）；还有一个我自己写的空操作变异。
  - 说明第 4 节第 16 条的六个：我的对应变异全部存活，等价的说法我都复核成立。检查范围那一个主会话用的是“到下一张卡的正文起点”，只多一行标题；我另打了“到下一张卡整段末尾”的加强版，91 条变红。
  - 另有 2 个是我为了对照第一条发现加的放宽探针（给字段名加别名），存活属预期，不是守卫。
  - 不等价 8 个，逐个在副本上跑出了行为差异：claim 的非阻断 WARN 对只带 stray 诊断的卡不打印、字段样子正则的数字编号只认一位、卡体行数减一（这三处见发现）；人工持有叶子自带其它元数据诊断时不再豁免（变成整批停止，方向更严）；块开头判定把单个反引号或波浪线也当开头（方向更严）；dry-run 新小节的 `(none)`、claim 的 WARN 顺序、dry-run 小节的顺序（只影响报告）。

对抗探针（副本上的临时文件）：
  - 真字段被丢：规范写法与说明里列的近似写法现在都有诊断，第 3 轮点名的位置在 ready 卡上全部让 claim 以退出码 1 停住。没被覆盖的写法见第一条发现。我用 50 种写法逐个试了“开头列表之内”与“段落之后”两个位置：规范写法与说明列出的变体是字段或有诊断，其余在段落之后全部被静默忽略；在列表之内也被静默忽略的有下划线粗体、三连星号、反引号、字段名后的方括号、等号分号箭头、字段名前带标签这几类。
  - 示例行冒充字段：33 种缩进写法后面接一行顶格的 `- **human_gate**：false`。被认成块开头行的（围栏、波浪线、`$$`、注释、`<` 加字母或 `!?/`、`#`、`<!`、`<?`、`</`）卡都带诊断、不可领取；其余 20 种（引用行、表格行、链接定义、分隔线、嵌套子项、续行文字、四个空格或制表符缩进等）那一行会被当成字段。我抽了其中 9 种用 pandoc 的 commonmark 与 gfm 读法核对（引用行里带围栏或 HTML、表格、链接定义、fenced div、`\[` 公式、四空格缩进、嵌套子项、普通引用行）：顶格那一行都被读成顶层列表项，不属于任何块里的原文。按 CommonMark 我没有找到冒充的写法；与 CommonMark 无关的残余只有上一轮已记录的“顶格围栏里的整卡示例会被当成卡”（见发现）。
  - done 卡附属文字的容让：附属文字里的行不会被当成字段，`human_gate` 一律记诊断，从附属文字里拿不到任何权限；能被利用的只有一个方向，见第二条发现。
  - 解析与写入：三个定位正则在真实池 346 张卡上（工作树的池与 HEAD 的池各一遍）选中的分段与解析器选中的逐卡相同；伪标题、缩进示例、冒号后换行的示例排在真卡之前时，release 翻转、migrate 插行、write-status 改的都是真卡的那一行。
  - 原子写：fsync 抛 ENOSPC 与 EIO、写入抛 ENOSPC、写入被 KeyboardInterrupt、SystemExit、MemoryError 打断、替换失败、打开临时文件被拒，这几种都异常照常抛出、目标文件不变、目录里没有残留；清理本身失败时抛出来的是原来的 ENOSPC，但临时文件还在；在写入与 fsync 两处 SIGKILL，各留下一个 `TASKS.md.tmp-auto009`（文档已写明）。三条写入路径正常完成后都没有残留。
  - 边界输入：空文件、没有卡的文件都是 `NONE|||`、退出码 0；文件不存在是未捕获的 FileNotFoundError、退出码 1（循环脚本按 claim 失败停住）；CRLF 的卡能解析，段落之后的依赖照样记诊断。

端到端（真实循环脚本副本、解析器副本、真实 parse_codex_review.py 副本，假的 opencode、codex、pytest；只在临时 git 仓库里跑，HOME 指到临时目录，/bin/bash 3.2.57；共 31 个场景）：
  - 核对 `tests/test_auto009_loop_e2e.py`：用 shutil.copy2 复制真实脚本，场景 4 只给解析器副本的 cmd_release 打补丁，桩没有让脚本跳过领取、写入、评审或提交。两点局限同前：评审解析器是桩，它的 codex 桩输出 `No P0/P1/P2 findings.`，真实解析器对这句话判 UNKNOWN；假 pytest 失败时固定打印含 FAILED 的文本。我的夹具用真实解析器和一句它能判 CLEAN 的评审文本，通过路径走得通。
  - 通过路径：X 做完释放 C，再做 SECOND，三张卡都 done，七个提交。两任务批次 Completed: 2。
  - 第 3 轮的三条：依赖写在段落之后、卡末追加 human_gate true、缩进围栏后顶格写门禁，claim 都以退出码 1 停住（METADATA_INVALID 与 stray_field_line），没有建运行档案，TASKS.md 不变。
  - 第 3 轮遗留的其它场景重做，结论不变：测试失败、评审连续两轮有发现、评审结论不明、codex 不可用、知识预检失败，都写 blocked-human 加字段 true、退出码 1；release 被拒时 done 已提交、记 RELEASE_BLOCKED、DEVLOG 与 summary 有追加、SECOND 未被领取；解析器缺失或输出为空时在领取处停住；过期锁落在 done 卡上会再次执行，落在 blocked-human 卡上会把状态改成 ready、随后以冲突卡停住；测试输出不含 FAILED 时脚本直接以退出码 1 退出、卡停在 in_progress。
  - 新增：实现工在自己卡的卡片段落里加一行字段样子的文字后，写 done 照常接受并提交，release 被拒（RELEASE_BLOCKED、退出码 1）；实现工在状态行前面插一行顶格说明后，写 done 被拒、退出码 1、卡停在 in_progress，而实现提交已经把这张坏卡提交进库。其余新增场景见发现。

真实任务池迁移审计（只读，副本）：
  - `docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行。新增里 328 行是字段（322 行 false、6 行 true），其余 4 行是两条规范化的旧前缀状态行、AUTO-009 的新状态行与“修复轮 5 授权”；删除的 4 行是两条旧前缀状态行、AUTO-009 的旧状态行与旧的 `human_gate：true`。与说明一致，文件仍以换行结尾。
  - 346 张卡：新解析器读工作树的池，done 314、blocked-human 5、ready 3、proposed 14、blocked-auto 4、in_progress 2、unknown 4，没有任何诊断，没有重复 ID。HEAD 的解析器读 HEAD 的池对新解析器读工作树的池，分类变化只有 UPSTREAM-081-005、B-002-R1（旧前缀规范化）与 AUTO-009；可当作已完成的集合两边相同（314）；优先级、依赖、auto_release、标题、验证命令逐卡相同，状态原文只有这三张不同。
  - 开头列表之外的字段样子行共 15 行，全部在附属文字里，属于 F-001、HY-009、Q-001、KB-018、KB-020、FUND-007A；卡片段落里 0 行；卡体里缩进的块开头行 0 处，顶格围栏 0 处；346 张卡前面都有空行。主会话更正第 3 轮“零影响”的说法属实。
  - 副本上 `claim`：退出码 0，输出 `UPSTREAM-1208-003|…`，stderr 比上一轮多一行 WARN tail_field_lines，列的就是那六张。`dry-run`：346 张、done 314，阻断问题与元数据诊断两节都是 (none)，新小节列六张，可领取 003、004、005。`migrate`（不带 --apply）：`346; write: 0; keep: 328; unresolved: 18`，点名 12 张。跑完副本指纹不变、没有临时文件。
  - 逐字节重建：`01c0a87` 的任务池加 `hand-edits-before-migration.patch`，用工作树的解析器 `migrate --apply`，sha256 是 `a6e13b93095109a9d815cb35168f84f0688123cdca34d29daddadc5b487c6e85`，与说明一致；再跑一次 --apply 无事发生。它与工作树的 `docs/TASKS.md` 只差 AUTO-009 这一张卡（状态行不同，多“修复轮 4 记录”“修复轮 5 授权”两条），字段行两边都是 false。

文档与行为：三份协议文档逐句对过。上一轮两处不实已改对（释放时的翻转由 release 完成、过期锁恢复例外），“只管四个权限字段”也写清了。仍不符的见第四条发现，以及第一条发现里“长得像字段”的定义比正则宽。

说明第 4 节的 16 条逐条核对：1 属实，代码确实未改，我另跑出了它写错位置的情形（见发现），不阻断；2 属实；3 属实；4 记录属实，授权我无法核实；5 属实（14 张 proposed 没有字段）；6 属实（点名 12 张）；7 属实；8 属实；9 属实；10 未验证；11 的六个小点里，done 卡附属文字那一点我按阻断级报告（见第二条发现），其余五点属实，最后一小点对 in_progress 的说法不实（见第四条发现）；12 属实（重做仍复现）；13 属实，不阻断，循环脚本里即使对带诊断的卡写了 done，也会在 release 处被拒；14 属实；15 属实，够不够的判断见上面关于两条夹具的那一段；16 的六个等价判定都成立。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:238 — 字段样子正则只认一种装饰写法，其余写法的依赖行与门禁行仍被静默忽略、没有任何诊断，卡照常被领取；证据：ready 加字段 false 的卡，在段落之后写依赖（上游 in_progress）：`- __depends_on__：UP`、`- ***depends_on***：UP`、反引号包住的 depends_on、`- **depends_on**【待定】：UP`、`- **depends_on**=UP`、`- **depends_on**; UP`、`- **依赖 depends_on**：UP`、圆点或全角连接号做标记、行首零宽空格，解析得依赖为空、诊断为空，claim 退出码 0 输出 `T|任务 (P1)|P1|`、stderr 为空；其中一部分写在开头列表之内结果相同。卡末追加下划线粗体、反引号、三连星号的 human_gate true 同样被忽略，卡被领取。端到端（真实循环脚本副本）六种写法的卡都被领取并做到 done（退出码 0、Completed: 1），其中四种是依赖写法，上游仍是 in_progress。相对 HEAD 不算回归（HEAD 的旧解析器同样忽略），例外是行首零宽空格：HEAD 不锚定行首，照样报 deps_not_satisfied。规则文档把“长得像字段”写成“列表标记加可选的粗体、字段名，后面是行尾、空白、冒号、逗号或括号”，而下划线粗体、三连星号、方括号都不在正则里，文档比实现宽。字段名写法不同（human-gate、人工门禁、依赖、dependsOn）也不算。真实池零命中（原始 grep 只命中一行正文说明）。无用例。这是第 3 轮一级发现的残余：规范写法与说明列出的变体现在都有诊断，剩下的都是非规范装饰，触发面更窄，所以定二级；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:593 — done 卡附属文字里的状态行不分值一律当历史，在 done 卡的 `####` 或 `---` 之后补写 in_progress 或 blocked-human 的状态行不会收回“满足依赖、可作释放依据”，下游照常被释放；证据：D 是 done 加字段 false，历史说明小节下多一行 `- **状态**：in_progress — 重新打开：发现回归，需重做`，CHILD 是 blocked-auto、auto_release true、依赖 D。端到端：另一个任务做完后 CHILD 被翻成 ready 并执行到 done（Completed: 2、退出码 0）；同一行写在卡片段落里（不在 `####` 之后）时 claim 立刻以退出码 1 停住（METADATA_INVALID D）。`---` 之后写 blocked-human 的状态行同样被吸收。真实池 9 张 done 卡有带 `####` 的附属段落；其中已有历史字段的 6 张（F-001、HY-009、Q-001、KB-018、KB-020、FUND-007A）再补一行状态时，claim 的 WARN 文字与 dry-run 小节都不变（附属字段按字段名去重）。主会话的理由“human_gate 是唯一能收回权限的字段”不成立，状态行同样能收回；“dry-run 与 claim 都会点名”对这 6 张不成立。这是说明第 4 节第 11 条点名请人判断的边界：我按阻断级报告，因为它是第 3 轮一级发现“改在后面的状态行被忽略”在 done 卡上的残余，方向是放行；拿不准的是触发条件（要在尾部段落而不是状态行上补写）。按值区分不可行，KB-018 的历史状态值就是 blocked；可以按“只认带历史说明字样的小节”收窄。无用例钉住 done 卡尾部出现非 done 状态值；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_auto009_resolver_hardening.py:2418 — 三处守卫改坏后 1114 条仍全绿；证据：其一，claim 里非阻断卡的那行 WARN 对只带 stray 诊断的卡不打印（解析器 952 行加一个条件）：状态行写在段落之后的卡是 unknown，原版 claim 的 stderr 有 `[AUTO-007] WARN metadata_invalid (non-gating) T [stray_field_line]`，变异体 stderr 为空。这正是第 3 轮一级发现里“状态行被丢时没有任何诊断”在 claim 一侧的提示，四个测试文件里没有一条断言这一行（dry-run 一侧有用例）。其二，字段样子正则的数字编号从一位以上改成一位（239 行）：`10. **depends_on**：UP` 写在段落后的 ready 卡，原版 claim 退出码 1，变异体退出码 0、输出该卡、stderr 为空。其三，卡体行数减一（482 行）：下一张卡紧跟在卡片段落之后、没有空行时，done 卡最后一行的字段样子行被当成附属文字，原版是 stray 诊断，变异体是历史提示（真实池的卡之间都有空行，今天零影响）。三处都没有用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/.zcode/rules/tradingagents-development.md:30 — 规则文档一处与行为不符，另有两处注释不实；证据：“带历史说明段落的 done 卡一旦被重新置为 ready 或 in_progress……claim 以退出码 1 停住整批”：在真实池副本上用 write-status 把 KB-020 写成 in_progress，claim 退出码是 0，只有一行 WARN（写成 ready 时才是退出码 1）。同一段的“加可选的粗体……或括号”比正则宽（见第一条发现）。tests/test_auto009_resolver_hardening.py 1870 到 1872 行说“把 done 拼回旧尾巴的变异只有在这里才可见”，那个变异是等价的（状态正则第 1 组覆盖到行尾，本轮重做仍存活），断言无害但没有钉住任何东西。解析器模块说明仍写 Contract (ADR-008, AUTO-009 fix round 4)，主会话已自记；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:572 — 规范状态行的值不是有界前缀时卡是 unknown，claim 与 dry-run 都没有任何提示；证据：`- **状态**：` 后面是空值、`见上文`、裸 `blocked — NEEDS_HUMAN`、`已完成`，各配一行字段 false：kind 是 unknown、诊断为空；claim 退出码 0、输出 NONE、stderr 为空；dry-run 的小节里都不出现这张卡（它有字段，所以不在缺字段一节）。方向是拒绝，属既有行为；真实池的 4 张 unknown 卡恰好没有字段，才被缺字段一节点名；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:435 — 过期锁恢复的内联定位正则没有跟着收紧，是现在唯一不锚定行首、空白可跨行的写入路径；证据：端到端（真实循环脚本副本）：文档卡里有一个缩进的整卡示例（标题行缩进，示例的状态行是 blocked-human），真卡 X 是 in_progress，过期锁记录的任务是 X。恢复把示例里的那一行改成了 ready、打印 `TASKS.md: X restored to ready`，真卡 X 没动，批次继续执行了下一张卡并提交。本轮把解析器三处定位正则收紧之后，这里与它们不一致。既有行为，说明第 4 节第 1 条已如实记录并另立卡，真实池零命中，不阻断；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:163 — 第 0 列围栏里写成整卡样子的示例仍是一张卡，循环脚本会把它当真任务执行；证据：端到端：文档卡里一个顶格围栏，内含一张 PHANTOM 卡（状态 ready、字段 false、优先级最高），循环脚本领取了 PHANTOM、跑完写到 done 并提交，然后继续做下一张（Completed: 2）。解析器的分段不看围栏，HEAD 相同；规则文档已写明是既有行为，真实池卡体里顶格围栏 0 处。列出是因为现在有了执行层面的证据，被执行的是示例里的验证命令；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_auto009_resolver_hardening.py:2350 — 报告与放宽方向的五处细节没有用例；证据：dry-run 新小节在干净卡池下的 `- (none)`（去掉后全绿）；claim 的 WARN 与 dry-run 小节的卡顺序（改成排序或倒序后全绿，现有五卡用例的卡号恰好同序）；人工持有叶子自带其它元数据诊断时的豁免（去掉后变成整批停止，方向更严）；块开头判定把单个反引号或波浪线也当开头（方向更严）；verified

## 未覆盖

- SCORE-006 写 true、AUTO-009 由 true 改 false 的授权：仓库里除任务卡那条记录外没有可核验的材料，我不读会话记录，无法判断，需要用户确认。
- 主会话的 87 个变异我只对照了清单与六个等价判定的定义，没有逐个重跑；我的 197 个是独立的一份，覆盖面不保证与它完全重叠。我的清单有 13 个条目第一次没有施加成功（见门禁一节），改正后重跑，没有一个计入存活。
- 端到端只在 /bin/bash 3.2.57 与假的 opencode、codex、pytest 下跑；真实 Codex 的输出格式、launchd 环境、长超时都没有覆盖。暂存区可疑文件触发 NEEDS_HUMAN 且 ISSUES_LOG 为空的路径仍没能端到端触发（实现工留下的根目录文件根本不会被暂存）。
- 崩溃注入只做了在写入与 fsync 两处的 SIGKILL；没有做断电、半页写入，也没有验证目录项的 fsync（说明已写为残余）。
- 文件开头带 BOM 时第一张卡不会被识别（零张卡、退出码 0、没有任何提示），HEAD 相同；我只确认了现象，没有深究。
- `scripts/suggest_next_tasks.py`、`_is_dev_task` 的标题排除、其它读 docs/TASKS.md 的服务脚本没有验证（范围外）。
- /private/tmp 下还有 14 个 ta- 开头的条目（ta-stage、ta-r9 开头的几个、ta-upstream 开头的几个等），不是我建的，没有动。