FAIL

## 门禁

- `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'`（真实工作区，环境变量前缀 `PYTHONDONTWRITEBYTECODE=1`）：退出码 0；末行 `123 passed, 6 deselected in 1.89s`
- `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'TestShellIntegration'`：退出码 0；末行 `6 passed, 123 deselected in 2.07s`
- `scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q`：退出码 0；末行 `235 passed in 5.95s`
- 整文件单跑 `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q`：退出码 0；末行 `129 passed in 3.86s`
- 反序 `scripts/isolated_pytest.sh tests/test_auto009_human_gate.py tests/test_auto007_dependency_aware_claim.py -q`：退出码 0；末行 `364 passed in 10.37s`
- 正序 `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py tests/test_auto009_human_gate.py -q`：退出码 0；末行 `364 passed in 9.20s`；没有顺序依赖
- `bash -n scripts/auto_dev_loop.sh`：退出码 0，无输出；`git diff --check` 与 `git diff --check --cached`：退出码均为 0，无输出
- 仓库外副本（rsync 配方，不含 .git/.venv/.env/*.db）基线 `PYTHON=<venv> scripts/isolated_pytest.sh <两个测试文件> -q --tb=no -rfE`：退出码 0；末行 `364 passed in 9.20s`
- 变异验红（每个变异体先过 ast.parse 或 bash -n，原样模式恰好出现一次，APFS 克隆副本并行跑两个测试文件）：尝试 141 个，139 个施加成功，111 个被抓住，28 个存活。存活里 8 个等价或纯装饰（取末值、根永不为叶子、翻转前已被调用方过滤、下标首现者、空操作、条件上下文里的 set +e、缺解析器时 exit 1 与随后 python3 自然失败等价、汇总装饰），3 个落在 diff 之外的既有行（picker 排除规则两处、实现提交 `|| true`），其余 17 个见发现。
- 真实池只读审计（旧池 `git show HEAD:docs/TASKS.md` + 旧解析器，对比新池 + 新解析器）：346 张卡，ID 集合与文档顺序一致，无重复 ID；分类翻转只有 AUTO-009（blocked_human 变 in_progress，领取所致）；优先级、depends_on、auto_release、标题零变化；状态行变化只有 UPSTREAM-081-005、B-002-R1、AUTO-009；done 集合 314 对 314；claim 输出相同（`UPSTREAM-1208-003|…`，退出码 0）。
- `git diff HEAD -U0 -- docs/TASKS.md`：新增 332 行，其中 328 行是字段行（322 false、6 true），另 4 行是上述三张卡的状态行与 AUTO-009 的历史状态原文行；删除 4 行；业务元数据零变化。
- 逐字节重建：HEAD 的 TASKS.md + `hand-edits-before-migration.patch` + 副本解析器 `migrate --apply`（write 326 / keep 2 / unresolved 18），`cmp` 与工作树一致。对新池只读 `migrate`：`- tasks parsed: 346; write: 0; keep: 328; unresolved: 18`（14 张 proposed + E-001 到 E-004）。
- 新池 dry-run：可领取 003、004、005；Blocking problems 与 Metadata-invalid cards 均为 (none)；缺字段只有 E-001 到 E-004。PLAYBOOK-002、UPSTREAM-081-005（Investoday）、UPSTREAM-1208-016、B-002-R1 仍是 blocked-human + true，SCORE-006 是 in_progress + true。
- 循环脚本副本端到端（临时 git 仓库，假 opencode 与假 codex，`pytest --version`，HOME 指临时目录）：正常路径退出码 0、3 张 DONE；解析器缺失退出码 1 且 TASKS.md 未变；模拟 release 失败得到 RELEASE_BLOCKED、退出码 1、下一张未被领取；ready+true 冲突卡在池时退出码 1、未领取；测试两轮失败写 blocked-human + true、退出码 1、下一张未被领取。

## 发现

共 12 条：高危 1 条、中危 5 条、建议级 6 条；除最后一条外均在仓库外副本复现。

- [P1] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:137 — human_gate 字段正则（137–140 行与 168–170 行）不锚定行首，也不跳过代码块和引用行，卡体里一行独立出现的示例会被当成显式字段：未迁移的 ready 卡可被领取，未迁移的 done 卡可满足下游依赖；证据：副本探针，卡体没有字段、只有代码块行 `- **human_gate**：false`，parse_tasks 得 ('ready', False, ())，claim 退出码 0、stdout 为 `C|任务 (P1)|P1|`；done 卡同形时依赖它的 ready+false 卡被 claim 输出；`> - **human_gate**：false` 引用行同样被领取；写入方 `update_task_status "done -- commit abc"` 对只有代码块示例的卡退出码 0；真实池 335 处 human_gate 中 328 处是行首标准字段行，零命中；无用例；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_auto009_human_gate.py:1320 — 主循环的真实调用点没有被用例钉住（集成用例只截取函数体和尾部一节，状态文字是手写传入），下列变异在 364 条全绿下存活：删除 1417 行主 NEEDS_HUMAN 写入、把它改成 in_progress、改 834 行同类写入、删除或改写 860 行领取写入、把 claim 失败当成 NONE、给 claim 加 `|| true`、删除 1488 行失败后的 break；证据：对存活变异体做副本端到端——池里有 ready+true 冲突卡时，claim 失败当成 NONE 的变异体输出 `No status=ready tasks found.`、Completed: 0 / Failed: 0、退出码 0；release 恒失败时，去掉 break 的变异体在 RELEASE_BLOCKED 之后继续领取 SECOND（两次 Status: RELEASE_BLOCKED）；测试两轮失败时，删除或改写 NEEDS_HUMAN 写入的变异体报 NEEDS_HUMAN，但卡片停在 in_progress、字段仍是 false；验收要求的“失败进入 blocked-human+true、release/resolver 失败停止且不继续领取”因此只在截取的函数里成立；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:1408 — NEEDS_HUMAN 收尾在写 blocked-human + true（1417 行）之前崩溃，并以退出码 0 结束：复审 FINDINGS 用完轮数、提交前检查发现可疑文件这两条路径不往 ISSUES_LOG 追加，本机唯一的 /bin/bash 3.2.57 在 set -u 下展开空数组报 unbound variable，EXIT trap 又把退出码盖成 0；证据：未改动的循环脚本副本端到端（假 codex 两轮 FINDINGS）输出 Needs human intervention 后接 `scripts/auto_dev_loop.sh: line 1493: ISSUES_LOG[@]: unbound variable`，exit=0，TASKS.md 里该卡仍是 in_progress — claimed、human_gate false；/bin/bash 最小复现同样 exit=0；这一行 HEAD 已存在（既有根因，非本 diff 引入），但本卡验收在这条真实路径上不成立，且无用例覆盖；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_auto009_human_gate.py:252 — 解析器守卫改坏后 364 条仍全绿，下列变异都无用例：false 的比较改成大小写不敏感后，ready 卡写 `human_gate：FALSE` 被领取；四个重复计数正则去掉 IGNORECASE 后，ready 卡同时有 `- **human_gate**：false` 与 `- **Human_Gate**：true` 时被领取（原版判 human_gate_duplicate、退出码 1），第二行 `- **Status**: done` 也不再诊断；闭包检查只在非根成员上报 DUPLICATE_ID 后，两张同 ID 的 ready 卡被领取（原版退出码 1）；把 blocked-human + false 也当叶子后，候选依赖这张冲突卡时只 WARN、退出码 0（原版退出码 1）；dry-run 的 Blocking problems 与 Metadata-invalid cards 两节内容被清空也没有用例断言；证据：每个变异体先过 ast.parse，在副本跑两个测试文件得 364 passed，行为用副本探针逐一复现；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:551 — 重复 ID 的诊断对人工持有叶子豁免，而索引取最后一次出现：ID X 一份 done + false、一份 blocked-human + true（在后）时，直接依赖 X 的 ready 卡被领取，依赖 X 的 blocked-auto + auto_release 下游被释放，只打 `WARN duplicate_id (non-gating) X`，等于借另一份同 ID 卡绕过了人工持有的那份；证据：副本探针，claim 退出码 0 输出 `C|任务 (P1)|P1|`；`release --task-id BASE` 退出码 0 输出 `RELEASED CHILD -> ready`；依据闭包含同形重复时不拒绝；两份顺序对调后报 DUPLICATE_ID X、退出码 1；真实池无重复 ID；无用例；verified
- [P2] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:1098 — migrate 对 ready 与 blocked-auto 一律写 false 且不列未决，说明文字写明人工持有的旧卡经 `--apply` 后由不可领取变成可领取或可自动释放，与 ADR-008“列明无法确定的卡、不得批量补 false 或解除门禁”相悖；证据：副本探针对未迁移卡执行 `migrate --apply` 后再 claim，`ready — NEEDS_HUMAN，等待人工确认`、`ready — 等待孟人工复核`、`ready — blocked-human，等待孟确认` 都直接输出该卡、退出码 0（迁移前旧解析器 claim 为 NONE），计划行为是 write false / explicit_ready_prefix；`blocked-auto — NEEDS_HUMAN，等待人工确认`（auto_release=true、依赖已 done）与 `blocked-auto-human — NEEDS_HUMAN` 同样被直接 claim；真实池 3 张 ready、4 张 blocked-auto 的说明文字没有这类写法，分类零翻转，已执行的迁移不受影响；无用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:334 — 写入方检测字段行用 `-\s+`，替换却用 `- `：已有字段行写成 `-  **human_gate**：false` 或 `-\t**human_gate**：false` 时，写 blocked-human 报成功但值仍是 false，落盘成 blocked-human + false（解析器判 human_gate_conflict，方向 fail-closed）；证据：副本 harness 退出码 0、输出 `TASKS.md: T -> blocked-human — …`，解析器见 ('blocked_human', False, ('human_gate_conflict',))；真实池 328 行字段均为标准写法；无用例；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/auto_dev_loop.sh:506 — 过期锁恢复不区分当前状态，一律改写成 ready：持有卡已是 done + false 时被重新排队并再次执行（端到端 Completed: 2，同一张卡出现第二次 auto 提交）；in_progress + true 时变成 ready + true，claim 退出码 1、整批停；这一段不在本次 diff 内，档案称其 fail-closed 只对 in_progress + false 成立；证据：副本端到端两个场景；verified
- [P3] /Users/maybee/TradingAgents-AShare/.zcode/commands/tasks.md:37 — “可领取 = ready + …”漏了一种：blocked-auto + auto_release=true + human_gate false + 依赖满足的卡也会被 claim 直接输出（is_claimable 的 blocked_auto_released 分支），与文档不一致；证据：副本探针 claim 退出码 0、输出 `C|任务 (P1)|P1|`；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/migration-audit.md:1 — 验收要求点名七条 done 人工说明与 TF-QUALITY-001，档案里只有 migrate 的机械表格（全部 basis=explicit_done_prefix），没有这七张与 16 张的清单和逐卡判断记录；证据：grep 该档案目录，只有 task.md 第 33 行一句汇总；我独立读了状态行含人工、复核、闭环、NEEDS_HUMAN 字样的 17 张 done 卡，全部同意写 false，缺的只是留证；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:205 — 前缀边界把紧随的 `-` 也当作边界：`blocked-auto-human — NEEDS_HUMAN` 被判成 blocked_auto（旧解析器判 blocked_human），`done-ish`、`ready-ish` 被判成 done、ready；证据：副本探针对照新旧 `_classify_status`；真实池前缀后只有空格、全角括号或结尾，零命中；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py:912 — release（912 行）、migrate（1175 行）和写入方（auto_dev_loop.sh 373 行）都用非原子的 write_text 直接截断重写 TASKS.md，写到一半中断会留下截断的任务真源；证据：只读了代码，没有注入中断；unconfirmed

## 未覆盖

- 无法核实授权：AUTO-009 自身门禁由 true 改 false、SCORE-006 写 true，依据都是主会话在档案里的陈述，仓库内没有可验证的用户授权记录。
- 端到端用的是假 opencode、假 codex 和 `pytest --version`，没有验证真实工具链；launchd 或 cron 实际使用的 bash 版本没有核实，崩溃那条按 PATH 上唯一的 /bin/bash 3.2.57 推断。
- 没有运行全量 tests/（规则禁止）；没有重跑档案里的 pool_probe.py、spot_mutation.py 与两轮变异清单，只把档案当背景读。
- 变异清单是我自选的 139 个，不是穷举；2 个因我的原样模式写错未施加（WARN 汇总打印、一个空操作），对应守卫已由同义变异覆盖。
- scripts/suggest_next_tasks.py 与 scripts/summarize_auto_dev_runs.py 各有一套任务池口径，不在本卡允许修改清单内，未审。
- 工作区说明：我在真实工作区执行过一次 `python -m py_compile scripts/task_dependency_resolver.py` 做语法检查，它重写了一个被 gitignore 的字节码缓存 `scripts/__pycache__/task_dependency_resolver.cpython-312.pyc`；其余探针、变异和端到端都在 /tmp 副本里做并已删除。复审前后 HEAD（01c0a87）、暂存区（空）、`git status --short`、八个复审路径与运行档案的 sha256 一致，没有暂存、提交、stash、checkout 或 reset。