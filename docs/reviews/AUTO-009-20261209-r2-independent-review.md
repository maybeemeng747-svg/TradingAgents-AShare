FAIL

## 门禁

工作树：HEAD 01c0a87、暂存区为空；复审结束时 10 个复审路径与运行档案目录的 sha256 与我开始时记录的一致。本轮对工作树零写入（Python 语法检查用 ast.parse，探针、变异、端到端都在 /tmp 下的仓库外副本，副本已全部删除）。一处更正：第 1 轮报告说已删除的两个临时目录 `/tmp/ta-rv.HyeiwL` 与 `/tmp/ta-review-copy.0fedT0` 当时并没有删掉，本轮结束时一并删除。

- G1 `PYTHONDONTWRITEBYTECODE=1 scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q`：退出码 0，最后一行 `129 passed in 3.75s`
- G2 同上跑 `tests/test_auto009_human_gate.py -q`：退出码 0，`240 passed in 7.02s`
- G3 同上跑 `tests/test_auto009_resolver_hardening.py -q`：退出码 0，`53 passed in 2.04s`
- G4 同上跑 `tests/test_auto009_loop_e2e.py -q`：退出码 0，`7 passed in 7.24s`
- G5 四文件正序：退出码 0，`429 passed in 16.34s`；全部验证做完后复跑，`429 passed in 16.69s`
- G6 四文件反序：退出码 0，`429 passed in 19.03s`；复跑 `429 passed in 18.40s`。没有顺序依赖，与主会话的计数一致。
- `bash -n scripts/auto_dev_loop.sh`：退出码 0。`git diff --check HEAD -- <10 个路径>`：退出码 0、无输出。两个未跟踪的新测试文件没有行尾空白。

变异验红（仓库外副本；每个变异体先过 ast.parse 或 bash -n，原样模式恰好出现一次；每个变异体跑四个测试文件，基线 429 passed）：两批共 127 个，99 个变红，28 个存活。

第 1 轮 17 个存活变异逐个重做，16 个变红：
  - R08 被 TestSurvivorMutations 的 false_case_variants_are_illegal 抓住（FALSE、False 两个参数）
  - R17 被 conflict_card_in_closure_is_not_a_leaf 抓住
  - R26b 被 duplicate_id_candidates_block_claim 抓住；我新加的变体 R26c（人工持有叶子豁免重复 ID）被 TestDuplicateIdInClosure 的 twin_hidden_behind_same_id_blocks_claim 与 twin_in_basis_closure_refuses_release 抓住
  - R56 被 dry_run_three_sections_list_real_ids 抓住；R66b、R67、R68、R69 被 duplicate_counters_are_case_insensitive 抓住（R66b 另被 mixed_case_gate_twin_blocks_claim 抓住）
  - S20、S42 被 TestStaticPins 的 status_write_call_sites_exact 与端到端场景 2 抓住；S21 被 status_write_call_sites_exact 抓住；S22、S41 被它和端到端场景 1 抓住；S47 被端到端场景 3 抓住；S51 被 claim_call_site_has_explicit_failure_guard 与端到端场景 3 抓住；S30 被端到端场景 2、场景 4 与 loop_tail_chained_after_failed_release 抓住
  - R66c 仍存活，见发现

本轮新增代码的变异，抓住它的用例：
  - 字段行规则：N01（不认波浪线围栏）被 tilde_fence_example_not_a_field 抓住；N02、N06、N07、N14（不认围栏、围栏不生效、不跳过围栏内行、读所有行）被 backtick_fence_example_not_a_field、backtick_fence_done_example_not_done_dep 等抓住；N05（围栏永不关闭）被 real_field_after_fence_close_recognised 抓住；N46（状态行定位读所有行）被 flip_and_migrate_use_the_same_top_level_rule 抓住
  - 解析：N15（状态取最后一个匹配）被 TestRelease 的 illegal_basis_refused 抓住；N16（不数 human_gate 行）175 条变红；N17（重复阈值）被 duplicate_gate_lines_same_value 等抓住；第二批 N60、N61a、N61b、N61c、N62、N63、N64、N66、N67、N68（冲突规则、人工持有叶子、auto_release 门槛、领取批次闸门、释放依据与释放改写）全部变红；回归用的 R09、R14、R32、R42、R54 仍变红
  - 原子写：N23（直接写）、N24（不 os.replace）、N25（release 直接写）、N26（migrate 直接写）、N27（write-status 直接写）被 TestAtomicWrite 的 migrate_apply_refuses_when_replace_fails、release_refuses_when_replace_fails、write_status_refuses_when_replace_fails、no_tmp_residue_after_normal_writes 抓住
  - migrate：N31、N32、N33（不按门禁字样拒绝）被 gated_ready_prose_is_unresolved 与 gated_blocked_auto_prose_is_unresolved 抓住；N34、N35、N36（点名丢 keep 行、只取 write 行）被 apply_then_readonly_naming_is_identical 与 done_keep_row_with_gate_note_is_named 抓住；N38、N39、N40、N43、N44、N50、N51、N54 被 TestMigrate 的 apply_idempotent、duplicate_id_unresolved_not_written、illegal_value_not_corrected、migrate_refuses_drift、default_read_only_and_apply_inserts_after_status_line、plan_rows_by_kind 抓住
  - 门禁字样：N29b（人工）、N29c（复核）、N29d（用户确认）变红；其余 16 个词删除后存活，见发现
  - write-status 拒绝分支：W01（任务不存在返回 0）被 task_not_found_refused 抓住；W02（状态行不存在返回 0）被 card_without_status_line_refused 抓住；W03、W04（blocked-human 重复字段不拒绝、拒绝却返回 0）被 writer_blocked_human_refuses_duplicate_gate_lines 抓住；W05（改写成 false）11 条变红；W06、W07（插入值或位置）被 blocked_human_inserts_after_status_line_when_missing 抓住；W08（其它状态重复字段不拒绝）被 writer_refuses_duplicate_gate_lines 抓住；W09、W10（不校验字段值）被 writer_done_refused_without_explicit_false 抓住；W11（任何位置的 human_gate 行都计数）被 write_status_refuses_card_with_only_fenced_example 抓住；W16（状态行取任意位置）20 条变红
  - 循环脚本：L01、L02（写入方缺解析器返回 0、删守卫）被 resolver_missing_write_refused_exits_harness 抓住；L03、L04（释放函数缺解析器返回 0、删守卫）被 release_downstream_missing_resolver_returns_nonzero 抓住；L05、L06（删领取守卫、claim 失败吞掉）被 claim_call_site_has_explicit_failure_guard 与端到端场景 3 抓住；L07（删空输出守卫）被场景 7 抓住；L08（空输出守卫取反）10 条变红；L11、L12（数组展开改回不安全写法）被 issuelog_expansion_is_bash32_safe 抓住；L15 到 L26 里除 L27 外的 12 个被 TestShellWriterIntegration 的 loop_tail_chained_after_failed_release、loop_tail_stops_batch_on_release_blocked、release_refusal_marks_release_blocked、pass_path_writes_done_and_releases、done_write_refused_fails_harness、git_commit_failure_fails_harness 抓住

存活的 28 个：
  - 行为等价 16 个：N03、N08、N11、N12、N22、N30；N29a 与 K12（needs_human、need_human 包含 human）；K03、K06（孟复核、待复核包含复核）；K04、K07（孟拍板、待拍板包含拍板）；K11（战略暂停包含暂停）；L09、L10；L27（pipefail 下 `$?` 等于 PIPESTATUS 第一项）
  - 不等价 12 个：门禁字样里 9 个独立词（N29e、N29f、N29g、K01、K02、K05、K08、K09、K10）与 N12b，见发现；R66c、W13，见发现

端到端（真实循环脚本副本与解析器副本、真实 parse_codex_review.py 副本，假的 opencode、codex、pytest；只在 /tmp 的临时 git 仓库里跑，HOME 指到临时目录，解释器是 /bin/bash 3.2.57）：
  - 核对 `tests/test_auto009_loop_e2e.py`：用 shutil.copy2 复制真实的循环脚本与解析器，场景 4 只给解析器副本的 cmd_release 打补丁，桩没有让脚本跳过领取、写入、评审或提交。两点局限：parse_codex_review.py 被换成只按环境变量退出的桩；假 pytest 失败时固定打印含 FAILED 的文本（见发现）。七个场景都是 AUTO_DEV_MAX_TASKS=1，一个批次连续做两个任务的路径没有用例（我的 R21、R24b 跑通了）。
  - 通过路径 R1、R21：写 in_progress、评审 CLEAN、写 done、下游 CHILD 释放成 ready、两个提交。
  - 第 1 轮五类场景重做：评审连续两轮有发现且 ISSUES_LOG 为空、测试连续失败、codex 不可用、评审结论 UNKNOWN、codex 超时，都以退出码 1 停止；前两类写 blocked-human 加字段 true，没有 unbound variable，SECOND 未被领取。
  - 新增：R2、R2b（release 被拒、崩溃）以 RELEASE_BLOCKED 停止，退出码 1，SECOND 未被领取；R24b 人工修好后重跑，CHILD 直接被领取并完成；R3（解析器缺失）退出码 1，没有 Selected task，没有建运行档案；S1n（解析器是空文件）被空输出守卫停住；R6（冲突卡）报 claim failed，退出码 1；R15（解析器认得卡、write-status 定位不到）退出码 1，TASKS.md 不变；R16、R17（write-status 拒绝 blocked-human 或 done）退出码 1；R18（解析器在写入时崩溃）退出码 1；R9、R28、R23c 见发现。

真实池迁移审计（只读）：
  - `docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行。新增里不是 human_gate 的只有三行状态（AUTO-009、UPSTREAM-081-005、B-002-R1）；业务元数据零变化。
  - 新旧解析器对 346 张卡：新解析器从旧池到新池只有上述三张卡分类变化；旧解析器旧池、旧解析器新池、新解析器新池的 claim 输出相同（UPSTREAM-1208-003）；新池元数据诊断为空，非 proposed 且缺字段的只有 E-001 到 E-004。
  - 新解析器对新池只读 migrate：`346; write: 0; keep: 328; unresolved: 18`，点名 12 张。
  - 逐字节重建：HEAD 的 TASKS.md 加 hand-edits-before-migration.patch 再 migrate --apply，与工作树的 docs/TASKS.md 逐字节一致；对重建结果再跑一次 --apply 无事发生；迁移前点名的 12 张与迁移后只读跑的点名逐字节相同。

第 4 节 13 条逐条核对：1 属实但不完整（见发现）；2 属实，不阻断；3 属实（退出码 1、文件不变），不阻断；4 属实，不阻断；5 属实，授权我无法核实（见未覆盖）；6 属实；7 属实，15 张对 12 张，差的 3 张只命中“闭环”；8 属实；9 属实；10 属实，但两份协议文档的“按 NEEDS_HUMAN 汇报”与实际不符（见发现）；11 属实；12 属实；13 的四个变异我复核都成立：N03 存活且等价；L10 存活且等价（每轮任务在第 840 行另有声明，零任务路径不展开它，我给循环脚本副本去掉声明后端到端退出码 0）；L09 存活，退出码与报错文字不变，只多一行 python 找不到文件；L05 在定稿测试文件上被静态钉和端到端场景 3 同时抓住，主会话“端到端不变红”的说法已过时。主会话的变异抽查没有覆盖到下面二级两条里的守卫。

## 发现

- [P1] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:194 — 围栏状态机是朴素切换，嵌套或不配对围栏里的示例行仍能冒充显式字段，第 1 轮一级发现只修了一部分；证据：`_top_level_lines`（206–224 行）对任何以三个及以上反引号或波浪线开头、缩进不超过三格的行翻转状态，不校验围栏字符与长度，不拒绝带信息串的闭合行，也不识别 HTML 块。卡片只有 `- **状态**：ready` 加一个四反引号外层围栏（内含三反引号块，块里一行 `- **human_gate**：false`）时，`parse_tasks` 得到 `(ready, False, ())`，`claim` 退出码 0、输出 `T|任务 (P1)|P1|`；同样结果的还有反引号围栏被波浪线行关闭、闭合行带信息串、波浪线外层包反引号、更长波浪线包更短、HTML 注释内的行。写成 done 放进依赖后下游被领取；`write-status --status "done -- commit abc"` 退出码 0 接受。单层围栏、引用行、缩进行、星号列表已修（claim 输出 `NONE|||`）。真实池零命中（全文件只有 7801、7807 两行围栏，没有 HTML 注释）。无用例：TestTopLevelFieldLines 只覆盖单层围栏、引用行、缩进行。按可复现的放行路径定级，触发面比第 1 轮窄；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1161 — 门禁字样表逐词删除后测试仍全绿，第 1 轮“migrate 替人解除门禁”的修复只有三个词被钉住；证据：19 个词逐个从 `_GATE_MARKERS` 删除，只有「人工」「复核」「用户确认」变红（TestMigrateGateMarkers），其余 16 个 429 passed。其中 9 个是独立词（human、等孟、孟确认、待确认、拍板、strategic、门禁、暂停、搁置），删除是放行方向：ready 卡写 `ready — waiting for human sign-off`，原版 migrate 列未决、不写；删掉 human 的变异体 `migrate --apply` 写入 `- **human_gate**：false`，真实解析器 `claim` 随即输出 `R1|卡 (P1)|P1|`。另 7 个是冗余项，等价。现有用例的状态说明每次同时命中多个词，没有逐词参数化。出厂代码对这些词的行为正确，缺的是用例；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:171 — `auto_release` 的值必须精确，这条守卫没有用例；证据：把 `_AUTO_RELEASE_RE` 放宽成值前缀匹配后 429 passed。行为差异是放行方向：下游卡写 `auto_release：true（需用户复核后才允许，暂不自动）`，原版 `claim` 退出码 0 输出 `NONE|||`，变异体输出 `B|下游 (P1)|P1|`。真实池 112 行 auto_release 的值都是精确的 true 或 false（31 false、81 true），当前不受影响；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1109 — dry-run 的阻断问题一节在有问题时也先打印 `(none)`，无用例；证据：`if not problems:` 改成 `if True:` 后 429 passed（第 1 轮存活变异 R66c 仍存活），输出先 `- (none)` 再逐条列问题；claim 与 release 仍拒绝，只是报告误导。`test_dry_run_three_sections_list_real_ids` 只断言问题里有真实 ID，不断言 `(none)` 不出现；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1398 — write-status 的状态行改写没有整行断言；证据：把旧状态尾巴拼回新状态（加 `line[status_sm.end(1):]`）后 429 passed，会写成 `done -- commit abc — claimed X` 这类文本，用例只查前缀。无权限影响；verified
- [P3] /Users/maybee/TradingAgents-AShare/.zcode/commands/tasks.md:41 — “循环脚本写状态统一经解析器的 write-status”与规则文档第 32 行“写状态的工具只有一份”不成立，过期锁恢复仍绕过写入协议；证据：`/Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:413` 的内联 python 直接把状态改成 ready，不经 write-status、不同步字段、非原子、正则不锚定。端到端：过期锁落在 done 加 false 的卡上，该卡被改回 ready 并再次执行（`Completed: 2`、退出码 0）；落在 blocked-human 加 true 的卡上，状态说明被覆盖成 ready，留下 ready 加 true 的冲突卡，整批在领取处以退出码 1 停住，TASKS.md 留在未提交状态。既有代码，不在本次改动里；保留项 1 记录属实但不完整；verified
- [P3] /Users/maybee/TradingAgents-AShare/.zcode/commands/tasks.md:40 — 两处协议文字与实际行为有出入；证据：本行与规则文档第 31 行都写“release 退出码非 0 就停止，按 NEEDS_HUMAN 汇报”，实际是以 RELEASE_BLOCKED 停止、不走 NEEDS_HUMAN 段：summary.md 仍写 `Final status: PASS`，DEVLOG 只有 release 之前写的完成条目，失败原因只在 release.log 与 stderr（R24）。第 37 行“可领取 =”漏了标题含 done 或对勾、排除前缀这些 picker 规则。保留项 10、12 的记录属实；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_auto009_loop_e2e.py:150 — 假 pytest 失败时固定打印含 FAILED 的文本，掩盖了循环脚本一处既有缺陷；证据：测试输出不含 FAILED、ERROR、AssertionError 时（如 pytest 用法错误、导入失败的回溯），`/Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:945`（默认测试在 978）的赋值以非零退出，脚本直接进 cleanup：退出码 1，最后一行 `Running test: pytest --version`，卡片停在 in_progress，不写 blocked-human，工作树留脏（R23c）。HEAD 相同，不在本次改动里；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1360 — write-status 只校验门禁字段，对元数据已非法的卡写 done 时不拒绝；证据：卡片有两条状态行加一条 false，`write-status --status "done -- commit abc"` 退出码 0，写完的卡带 `status_duplicate`。之后不可当已完成依赖，release 拒绝，方向是拒绝，但写入本身成功了；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:142 — 卡片定位正则不锚定行首，代码块里的整卡示例会被当成一张卡；证据：文档卡的代码块里有一张 `### FAKE-1` 示例卡，`claim` 输出 `FAKE-1|示例任务 (P0)|P0|pytest --version`，`write-status` 改写的是代码块里的示例行；示例与真卡同 ID 时报 DUPLICATE_ID、领取退出码 1，write-status 改的是先出现的示例。HEAD 的解析器行为相同，真实池零命中；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:393 — auto_release 写错时静默按 false，没有诊断，值又大小写不敏感；证据：`auto_release：ture`、`yes`、`1` 都不匹配严格正则，卡片不出现在 dry-run 的元数据诊断一节（显示 `(none)`），stderr 为空，只是永远不会自动释放；`TRUE`、`True` 则算 true，而 `human_gate：TRUE` 是非法值，两个布尔字段口径不一致。方向是拒绝或需另有显式 false，但排障时看不出来；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1374 — write-status 读改写之间没有写入前漂移检查（release 与 migrate 有），原子写也不 fsync；证据：1375 行读入，1450 行直接 `os.replace`，期间的并发编辑会被覆盖；`_write_text_atomic` 的说明写“崩溃不留截断文件”，只对进程崩溃成立。循环脚本单进程串行写入，窗口是毫秒级；verified

## 未覆盖

- SCORE-006 写 true、AUTO-009 由 true 改 false 的授权：仓库里没有可核验的记录，我没有读会话记录，无法判断，需要用户确认（保留项 5）。
- 暂存区可疑文件触发 NEEDS_HUMAN 且 ISSUES_LOG 为空的路径（第 1 轮崩溃点的第二条）我没能端到端触发：`__pycache__` 很可能被全局 gitignore 忽略；该写入点只有静态钉覆盖。
- 没有在 launchd 环境下跑循环脚本；端到端都在 /bin/bash 3.2.57 下。
- 没有做断电级别的崩溃注入，原子写的故障注入只覆盖 os.replace 抛错。
- 运行档案里的 mutation-* 结果文件与 worker-brief r3 到 r8 只当背景；我读了 task.md 第 11、12 节与 migration-history-notes.md，没有逐个复核主会话自己的变异清单。
- `scripts/suggest_next_tasks.py` 的 done 口径漂移与 `_is_dev_task` 的标题排除没有验证（保留项 12，范围外）。