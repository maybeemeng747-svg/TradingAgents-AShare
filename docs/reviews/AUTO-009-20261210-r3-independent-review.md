FAIL

## 门禁

工作树：HEAD 01c0a87、暂存区为空；复审结束时 10 个复审路径与运行档案目录的 sha256 与我开始时记录的一致。本轮对工作树零写入（Python 语法检查用 ast.parse；探针、变异、端到端都在 /tmp 下的仓库外副本，副本已删除）。一处更正：第 2 轮建议级第 5 条“write-status 把旧状态尾巴拼回新状态”我判断错了。那个变异拼回去的是 `line[status_sm.end(1):]`，而状态正则的第 1 组本来就覆盖到行尾，拼回去的是空串，输出逐字节相同，是等价变异。主会话据此加的整行断言无害，但它没有修掉一个真缺陷。

- G1 `PYTHONDONTWRITEBYTECODE=1 scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q`：退出码 0，最后一行 `129 passed in 2.92s`
- G2 同上跑 `tests/test_auto009_human_gate.py -q`：退出码 0，`240 passed in 5.18s`
- G3 同上跑 `tests/test_auto009_resolver_hardening.py -q`：退出码 0，`123 passed in 5.75s`
- G4 同上跑 `tests/test_auto009_loop_e2e.py -q`：退出码 0，`9 passed in 6.73s`
- G5 四文件正序：退出码 0，`501 passed in 19.97s`；收尾复跑 `501 passed in 20.88s`
- G6 四文件反序：退出码 0，`501 passed in 20.10s`；收尾复跑 `501 passed in 20.24s`。没有顺序依赖，与主会话的计数一致。
- `bash -n scripts/auto_dev_loop.sh`：退出码 0。`git diff --check HEAD -- <10 个路径>`：退出码 0、无输出。它不覆盖未跟踪文件，其中一个未跟踪的测试文件有一处行尾空白（见发现）。

变异验红（仓库外副本；每个变异体先过 ast.parse 或 bash -n，原样模式恰好出现一次，变异后的源码确实不同于原码；每个变异体跑四个测试文件，基线 501 passed）：两批共 129 个，115 个变红，14 个存活。

第 2 轮的不等价存活变异逐个重做：
  - 门禁字样逐词删除：现在词表 12 个词，12 个删除全部变红。九个原先独立的词（human、等孟、孟确认、待确认、拍板、strategic、门禁、暂停、搁置）只被 test_gate_markers_vocabulary_pinned 抓住，逐词参数化用例在删词时会静默少一个参数，靠词表整条的钉兜底；人工、复核、用户确认另被逐词用例抓住。
  - auto_release 的值放宽（不分大小写、前缀匹配）：被 test_blocked_auto_illegal_auto_release_value_fails_closed 与 test_ready_illegal_auto_release_value_blocks_claim 抓住。
  - dry-run 的问题一节先印 `(none)`：被 test_dry_run_three_sections_list_real_ids 抓住。
  - write-status 拼回旧尾巴：存活，等价（见本节开头的更正）。

这一轮新增代码的变异，抓住它的用例：
  - 开头列表规则：终止改成跳过（32 条变红，TestCardHeaderFieldLines 的 bypass_construct 系列）；删掉缩进跳过、缩进行改成终止、缩进行当成字段（test_card_header_lines_indented_is_never_terminator_or_field、test_card_header_lines_leading_list_exact）；空行改成终止（test_loose_list_with_blank_and_indented_lines_still_fields）；字段行不收集或改成终止、删掉标题跳过（各 66 到 311 条）；标题跳过不看 has_title，即 r10 修掉的那个不一致（test_card_header_lines_title_forms_skipped、test_deep_header_body_consistent_between_parse_and_write）；三个调用点的 has_title 传错（test_space_before_colon_parsed_and_writable 等 22 到 64 条，另一处被 test_deep_header_body_consistent_between_parse_and_write 抓住）。
  - 定位正则：解析正则去锚（test_deep_header_inside_card_is_not_a_card）、去 MULTILINE（301 条）；write-status 的定位去锚（test_indented_fake_card_not_parsed）；冒号前不再允许空白，解析、release、migrate、write-status 四处（test_space_before_colon_ 开头的三条用例）。
  - auto_release 非法值：空值不记诊断、非精确值不记诊断、诊断不上报（参数化用例与 test_ready_illegal_auto_release_value_blocks_claim）。
  - write-status 漂移检查：删掉、禁用（test_write_status_refuses_drift）。原子写：删 fsync、删 flush 加 fsync、删失败清理、清理后吞掉异常、改回直接写（test_atomic_write_fsyncs_once_per_successful_write 与三条 refuses_when_replace_fails）。
  - 循环脚本：删 summary 追加、删 DEVLOG 追加、把追加文字改成 PASS 或 DONE（test_release_refusal_marks_release_blocked 与端到端场景 4）；删知识预检失败的写入、改成 in_progress、改文字（test_status_write_call_sites_exact 与端到端场景 9）。
  - 回归用的解析器、write-status、migrate、循环脚本旧守卫共 67 个，65 个仍变红，例外见下。

存活的 14 个：
  - 等价 6 个：write-status 拼回旧尾巴；标题跳过不再检查是不是标题（写入路径第一行总是标题）；`_BULLET_RE` 放宽（缩进行先被跳过）；auto_release 正则改回只认精确值但保留空值分支（不匹配的值仍会记诊断）；缺解析器分支的 `exit 1`；顶部的 `ISSUES_LOG=()`。后两个与主会话第 4 节第 16 条一致。
  - 不等价 8 个：release 翻转与 migrate 插行的行首锚定（见发现）；制表符缩进跳过、写入前的 flush、两处档案追加的 `|| exit 1`（见发现）；解析正则里 `---` 这一个卡片终止符删掉后也全绿，属既有代码，影响只到卡体范围。

端到端（真实循环脚本副本与解析器副本、真实 parse_codex_review.py 副本，假的 opencode、codex、pytest；只在 /tmp 的临时 git 仓库里跑，HOME 指到临时目录，解释器是 /bin/bash 3.2.57）：
  - 核对 `tests/test_auto009_loop_e2e.py`：用 shutil.copy2 复制真实脚本，场景 4 只给解析器副本的 cmd_release 打补丁，桩没有让脚本跳过领取、写入、评审或提交。两点局限同第 2 轮：评审解析器是桩；假 pytest 失败时固定打印含 FAILED 的文本，桩处的注释属实。九个场景里只有场景 8 是两任务批次。
  - 通过路径：T1 做完释放 CHILD、再做 SECOND，三张卡都 done、六个提交。修正了我自己桩的一处调用路径后另跑了一次（只做一个任务），实现提交里有 opencode 桩建出的真实文件。
  - 需要人工的几类：测试失败、评审连续两轮 FINDINGS 且 ISSUES_LOG 为空、codex 不可用，都写 blocked-human 加字段 true、退出码 1、没有 unbound variable；知识预检失败同样（第二个写入调用点现在有了行为级证据）。
  - 领取与写入：解析器缺失、解析器为空文件、冲突卡，都在领取处停住；冒号前带空格的标题现在三条路径都通；write-status 拒绝 blocked-human 或 done 时退出码 1；实现工在状态行与字段行之间插一行第 0 列的说明后，写 done 被拒、卡停在 in_progress、退出码 1。
  - release 被拒与崩溃：done 已提交，以 RELEASE_BLOCKED 停止，退出码 1，SECOND 未被领取；summary.md 同时有 PASS 与追加的 RELEASE_BLOCKED，DEVLOG 有 Release Blocked 条目；DEVLOG、summary 与 release.log 留在未提交状态，直接重跑会被工作树脏检查拦住。
  - 过期锁恢复的两种情形：落在 done 加 false 的卡上，该卡被改回 ready 并再次执行（`Completed: 2`、退出码 0）；落在 blocked-human 加 true 的卡上，状态说明被覆盖成 ready，整批在领取处以退出码 1 停住，TASKS.md 未提交。与保留项 1 的记录一致。
  - 新增三条见第一条与第二条发现。

真实池迁移审计（只读）：
  - `docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行，与第 1、2 轮逐字节相同（sha256 a6e13b93 开头）。新增里不是 human_gate 的只有三行状态；业务元数据零变化。
  - 346 张卡：新解析器从旧池到新池只有 AUTO-009、UPSTREAM-081-005、B-002-R1 三张分类变化；旧解析器旧池、旧解析器新池、新解析器新池的 claim 输出相同（UPSTREAM-1208-003）；新池元数据诊断为空，done 集合 314；非 proposed 且缺字段的只有 E-001 到 E-004；auto_release 为 true 的 78 张，值全部精确。
  - 新解析器对新池只读 migrate：`346; write: 0; keep: 328; unresolved: 18`，点名 12 张。用新解析器重建：HEAD 的 TASKS.md 加人工处理补丁再 migrate --apply（`write: 326; keep: 2; unresolved: 18`），与工作树的 docs/TASKS.md 逐字节一致；再跑一次 --apply 无事发生；点名前后逐字节相同。
  - 新规则对真实池的影响：346 张卡里第 0 列的字段样子的行共 1283 行，全部落在各自开头那一段列表里，开头列表之外 0 行；没有一张卡的第一行非空正文是非列表内容；卡体里缩进的围栏或 HTML 开头行 0 处，第 0 列围栏 0 处。主会话“零影响”的说法成立。

文档与行为：
  - 上一轮两处不实已改对：release 被拒的一句现在写明循环脚本里是停止整批、记 RELEASE_BLOCKED；“写状态经 write-status”写明了过期锁恢复例外。可领取一句补上了 picker 排除规则。
  - 仍然不实的见第六条发现，以及第一条、第二条发现针对的那一段（规则文档第 28 行）。

第 4 节 16 条逐条核对：1 属实（两种情形都复现），不阻断；2 属实；3 属实；4 属实，授权无法核实；5 属实；6 属实；7 属实；8 属实；9 属实；10 属实；11 不准确，应当阻断：失败方向不是单向的，依赖、后写的门禁与状态行被忽略后是放行，状态行被丢时连它说的那两处诊断都没有（见第一条发现）；12 属实；13 属实（那两行现在在 961 与 994，diff 没有碰）；14 属实；15 属实，三条写入路径的漂移检查我都复验了，但失败清理只覆盖替换这一步（见发现）；16 的四个等价判定我都复核成立，主会话对领取调用点那处的更正也与我第 2 轮的结果一致。我查了主会话第 4 轮的变异清单：对 release 翻转与 migrate 插行只列了冒号口径的变异，没有列行首锚定（见第三条发现）。

## 发现

- [P1] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:250 — 开头列表之外的字段行被静默忽略、没有任何诊断，其中三个方向是放行；证据：卡片是 ready 加字段 false、`- **depends_on**：X` 写在一行段落之后（代码块、单行注释、更深的标题、分隔线、引用、表格、空列表项之后都一样），上游 X 未完成：解析得 `depends_on=[]`、无诊断，`claim` 退出码 0 输出 `T|任务 (P1)|P1|`、stderr 为空，dry-run 的问题小节也不提它；同一张卡在 HEAD 的解析器上是 `skip (deps_not_satisfied:X)`。blocked-auto 加 auto_release 的卡同样被直接领取；release 时写在后面的第二个依赖被无视。人在卡片末尾追加 `- **human_gate**：true`、或把状态改成 in_progress、blocked-human，全被忽略，卡照常被领取，write-status 写 done 也照常接受。状态行本身被丢时卡是 unknown，claim 的 stderr 为空，dry-run 的问题小节都不列它。端到端（真实循环脚本副本）：依赖写在段落之后的卡被领取并做到 done（退出码 0、`Completed: 1`），上游仍是 in_progress；卡末写了 human_gate true 的卡同样被领取并做到 done。真实池零命中（1283 行字段全在开头列表里）。无用例：test_leading_non_list_content_kills_field_lines 只钉了状态与门禁被丢的方向。相对 HEAD 是回归（依赖不再被执行），相对第 2 轮规则也是（后写的门禁或状态行那时会触发重复诊断，这一条是按我第 2 轮读到的代码推的）。保留项 11 “这张卡不可领取”对这几种写法不成立；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:245 — 缩进的代码围栏或 HTML 块的开头行被当作缩进行跳过，其后顶格的字段样子的行被当成字段，是第 2 轮最高级发现换了一种写法的残余；证据：卡片只有 `- **状态**：ready` 加一个缩进一到三格或一个制表符的围栏（或注释、pre、div、CDATA、处理指令、script、textarea 的开头行），里面顶格写一行 `- **human_gate**：false`：解析得 `(ready, False, ())`，`claim` 退出码 0 输出 `T|任务 (P1)|P1|`；13 种写法结果相同，而开头行在第 0 列的对照输出 `NONE|||`。示例写成 done 放进依赖后下游被领取；缩进围栏里的 `- **auto_release**：true` 会被当成真字段；`write-status` 写 done 退出码 0。端到端：这种卡被领取并做到 done。真实池卡体里没有缩进的围栏或 HTML 开头行。无用例：17 个参数化写法的开头行都在第 0 列，test_card_header_lines_indented_is_never_terminator_or_field 只钉了空格缩进。触发面比第 2 轮窄，所以定二级；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_auto009_resolver_hardening.py:587 — release 翻转与 migrate 插行两条路径的行首锚定没有用例，改坏后 501 条仍全绿；证据：把 `_flip_status_to_ready`（解析器 891 行）与 `_insert_human_gate`（1249 行）定位正则里的 `^` 去掉，四个测试文件 501 passed。行为确实不同：文档卡里有一个缩进的整卡示例（ID 与真卡相同，字段行顶格）且排在真卡之前时，原版 release 把真卡翻成 ready；变异体把文档卡里的示例行改成 ready、报告 `RELEASED CHILD -> ready`、退出码 0，真卡仍是 blocked-auto。变异体的 migrate --apply 对这样的池直接拒绝（`no writable status line`、退出码 1），原版正常插行。解析正则与 write-status 的锚定有用例（test_deep_header_inside_card_is_not_a_card、test_indented_fake_card_not_parsed）；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:912 — 原子写只在替换失败时清理临时文件，写入或 fsync 失败会留下残留；证据：os.fsync 抛错、写临时文件时磁盘满两种故障下，目标文件不变，但目录里留下 `TASKS.md.tmp-auto009`；替换失败时清理正常。.gitignore 没有忽略它，循环脚本的工作树检查会因此拒绝下一轮启动。失败方向，但说明文字只提了替换失败；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:338 — 四处守卫没有用例，改坏后 501 条仍全绿；证据：去掉 summary 追加或 DEVLOG 追加后面的 `|| exit 1`（338、347 行），让追加失败（目标是目录）：原版在提交 done 之前以退出码 1 停住，变异体照常提交 `docs: mark BASE-X done after auto run` 并返回 RELEASE_BLOCKED。去掉原子写里的 flush（解析器 921 行）：fsync 那一刻磁盘上的临时文件是 0 字节，原版是 91 字节，fsync 不再保护内容。缩进跳过只认空格（解析器 245 行）：制表符缩进的续行会终止开头列表；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:405 — “字段行只认开头列表”只管四个字段，协议文档没有说清；证据：优先级（405 行）与验证命令（438 行）仍用正则扫整张卡：卡里没有真的优先级行时，代码块里的 `- **优先级**：P0` 让卡排到最前，claim 输出 `T|任务 (P1)|P0|pytest --version,pytest tests/only_in_example.py`，两个验证命令都来自代码块示例，循环脚本会照着执行。HEAD 的旧 picker 相同，属既有行为；但规则文档第 28 行与 commands 文档第 37 行的“字段行只认开头那一段”没有排除这两个字段。另，两份文档说循环脚本“在领取、收尾与释放路径上写状态经 write-status”，释放路径的翻转其实由 release 子命令完成；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:146 — 两种畸形标题下解析与写入不一致；证据：`###` 单独一行再写 `T: x`，或 `### T` 换行再写 `: x`（定位正则里的空白可以跨行），解析得 ready 加 false、可领取，write-status 报 `status line for T not found`。循环会先领取，再在写 in_progress 时以退出码 1 停住。极罕见的写法，失败方向；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_auto009_human_gate.py:169 — 未跟踪的新测试文件有一处行尾空白；证据：该行以空格结尾，`git diff --check` 对未跟踪文件不报，暂存后会被报出；verified

## 未覆盖

- SCORE-006 写 true、AUTO-009 由 true 改 false 的授权：仓库里没有可核验的记录，我没有读会话记录，无法判断，需要用户确认（保留项 4）。
- 第 2 轮复审时的解析器文件已不在（未提交、没有历史）。“第 2 轮规则下后写的字段行会触发重复诊断”是按我第 2 轮读到的代码推出来的，没有重跑；与 HEAD 的对比是实跑的。
- 主会话的 bypass_probe.py 不在档案目录里，我没有看到它的内容；运行档案里的 mutation-round4 结果文件与 mutations_r4 系列只查了清单里有没有那两处锚定，没有逐个复核主会话的 106 个变异；worker-brief r9 到 r11 只当背景。
- 没有做断电级别的崩溃注入；原子写的故障注入只做了 fsync 抛错、替换抛错、写入抛错三种。
- 暂存区可疑文件触发 NEEDS_HUMAN 且 ISSUES_LOG 为空的路径仍没能端到端触发（同第 2 轮）。
- 没有在 launchd 环境下跑循环脚本；端到端都在 /bin/bash 3.2.57 下。
- `scripts/suggest_next_tasks.py` 的 done 口径漂移与 `_is_dev_task` 的标题排除没有验证（保留项 10，范围外）。