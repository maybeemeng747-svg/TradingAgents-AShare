# AUTO-009 运行档案 — 修复轮 4（ADR-008 B+C：显式 human_gate、claim/release 共用校验、释放协议、真实池逐卡迁移）

- **任务卡**：docs/TASKS.md `### AUTO-009: 人工阻塞状态解析 fail-closed 补修（P1）`
- **设计决策**：docs/DECISIONS.md ADR-008（2026-10-09，B+C）
- **领取时间**：2026-12-09 13:23（修复轮 4；前三轮见 `docs/task_runs/AUTO-009-20261008-120000/task.md`）
- **基线**：HEAD `01c0a87`（领取时工作树只有孟其它会话留下的两个未跟踪归档文件，未触碰）

## 1. 授权与领取

- 授权依据：孟已授权本轮执行预算，并同意不必等 SCORE-006 入库即可开工（2026-12-08 前给出）；本轮照既定顺序在 UPSTREAM-1208-001、002 之后进行。
- 领取步骤（主会话手工执行并留证）：
  1. 卡片状态 `blocked-human — NEEDS_HUMAN…` → `ready — …`，`human_gate：true` → `false`（按授权解除门禁；旧状态原文移入卡片内“历史状态原文”一行，未删除）。
  2. 旧解析器（`git show HEAD:scripts/task_dependency_resolver.py`）`claim` 输出 `AUTO-009|人工阻塞状态解析 fail-closed 补修（P1）|P1|pytest tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'`，退出码 0。
  3. 状态改 `in_progress — claimed AUTO-009-20261209-132319`。
- 领取时的插曲（正好说明前三轮的问题）：第一次把新状态写成含“人工门禁”字样，旧解析器的软词表把它判成 `unknown`、不输出本任务；改成不含词表词的写法后才被选中。新解析器下说明文字不再参与判定。

## 2. 领取时的基线

| 项 | 结果 |
|---|---|
| `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 90 passed，退出码 0 |
| 同上 `-k TestShellIntegration` | 3 failed / 2 passed（夹具缺 `scripts/primary_worktree_guard.sh`，`5651e14` 引入，预存问题；其中“dry-run 不改文件”一项是因为脚本在 guard 处退出才通过） |
| 旧解析器 `claim`（领取前） | `UPSTREAM-1208-003|…|P2|`，退出码 0 |
| 旧解析器 `dry-run` 可领取顺序 | 003、004、005 |

## 3. 真实池只读探针（`/tmp/ta-stage/probe/auto009_pool_probe.py`，2026-12-09 13:1x）

- 解析 346 张卡：done 314、proposed 14、blocked_human 6、blocked_auto 4、unknown（无状态行）4、ready 3、in_progress 1。
- 结构干净：状态 / `depends_on` / `auto_release` 每卡至多一行；无重复 ID；无缺失依赖；无环；无非法 `auto_release` 值。
- `human_gate` 字段：只有 AUTO-009 自己带（true，本轮领取时按授权改 false）。
- blocked_human 六张：UPSTREAM-081-005、UPSTREAM-1208-006、UPSTREAM-1208-016、B-002-R1、PLAYBOOK-002、AUTO-009。其中 UPSTREAM-081-005 与 B-002-R1 的原始状态行是旧写法 `blocked — NEEDS_HUMAN…`（没有有界前缀，靠词表才被判成人工阻塞）。
- unknown 四张：E-001 ~ E-004（2026-05-13 “基础设施修复”），没有状态行，标题写“✅ 已完成”；FUND-001（done）声明依赖 E-002。
- done 卡里状态说明带“人工 / NEEDS_HUMAN / 闭环 / 复核”等字样的有 16 张（卡面验收点名的七条 done 人工说明与 TF-QUALITY-001 都在其中），主会话逐条读过，都是历史处理记录，没有“完成后仍待人工放行下游”的表述。

## 4. 设计取舍（主会话定，实现工照做）

1. **状态只认有界前缀**（done / in_progress / proposed / ready / blocked-auto / blocked-human），前缀后的说明和标题不产生、也不解除机器权限；前三轮的词表分支全部删除。没有前缀的旧写法（含裸 `blocked …`）一律 `unknown`，先入迁移审计。
2. **`human_gate` 只认精确小写 true / false**；缺失、重复、非法值不当成 false。状态行、`depends_on`、`auto_release`、`human_gate` 出现重复一律诊断，不静默采信第一项。冲突只有三种：done+true、ready+true、blocked-human+false。
3. **依赖满足 = done + human_gate=false + 无元数据诊断**。缺字段的旧 done 卡不能满足依赖。
4. **claim 与 release 共用闭包校验**：以 gating 候选（ready，或 blocked-auto 且 auto_release）为根，沿 `depends_on` 走传递闭包；闭包内的缺依赖、环、重复 ID、元数据诊断都阻断。**人工门禁节点是叶子**：它自己声明的依赖不检查（ADR-008“与本次执行无关的人工阻塞外部依赖可继续只告警”）。缺字段不是元数据错误：只让该卡不可领取 / 不可用，并打一行 WARN 汇总，不让整批停；冲突、重复、非法值属于元数据错误，在相关闭包内时退出码 1。
5. **释放依据只认“已记录 done + false + 无诊断 + 闭包结构一致”**，删除 in_progress / ready 的隐式完成豁免。依据自己声明的依赖未完成不构成拒绝（只校验结构一致；真实池有 FUND-001 → E-002 这种历史形态）。任何拒绝或阻断都不写文件；一个合法子任务与一个非法子任务并存时不部分写入；写前比对原文，漂移即拒绝。
6. **`dry-run` 退出码保持 0**，追加“阻断问题 / 元数据诊断卡 / 缺字段卡”三节。
7. **迁移命令 `migrate` 是纯机械规则、不含词表**：done / ready / blocked-auto 写 false，blocked-human 写 true；proposed / in_progress / unknown、有诊断、重复 ID 的卡列为未决、不写；已有字段一律不改。缺字段且需要逐卡判断的卡由主会话按卡面证据手工处理并记录。
8. **循环脚本**：删除旧词表 picker 回退（解析器缺失即退出非 0）；`update_task_status` 同步协议（写 blocked-human 必写 true，写其它状态要求已有精确 false，否则不写并失败）；两处 NEEDS_HUMAN 写入改 `blocked-human —` 前缀；release 抽成函数，失败置 `RELEASE_BLOCKED` 并让整批停止（不走 NEEDS_HUMAN 段，避免把已完成任务改回 blocked）。过期锁恢复里那段内联的“改回 ready”写入未动：它只写 ready、不改字段，结果是 fail-closed。
9. **未纳入本轮、如实记录**：`_is_dev_task` 的标题排除（标题含 done / ✓ 即不领取）保持原样——它只会让卡不可领取，真实池零命中，孟另一个会话提的“纳入迁移审计”仍待定；`scripts/suggest_next_tasks.py` 的 done 口径漂移不在本卡允许修改清单内。
10. **测试隔离**：`auto_dev_loop.sh` 启动时会读 `~/.openclaw/openclaw.json` 取智谱 key（原有设计，用于额度检查）。测试在 tmp 仓库运行脚本副本时把 `HOME` 指到临时目录，不读真实 HOME。

## 5. 实现工派发

- 规格说明：`/tmp/ta-stage/auto009/worker_brief_r1.md`（只允许改 `scripts/task_dependency_resolver.py`、`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`、新建 `tests/test_auto009_human_gate.py`）。
- 派发前：HEAD `01c0a87`、暂存区为空、`git status` 只有 `docs/TASKS.md`（主会话领取写入）与两个他人归档文件；`protected` 快照 25 行（`/tmp/ta-stage/auto009/protected.base.txt`）。

## 6. 实现工第 1 轮返回（13:40，PARTIAL）与主会话冒烟核对

实现工 13:24 派发，13:32 收到“14:00 停工”指令，13:40 前收尾返回 `PARTIAL`（约 159 万 token、30 次工具调用）。

- 已完成：`scripts/task_dependency_resolver.py` 按规格 1.1–1.9 整体重写（683 → 1209 行），含 13:2x 追加的五点规格补充。
- 未动：`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`（仍是旧版）、`tests/test_auto009_human_gate.py`（未创建）。

守卫（13:36）：HEAD 仍为 `01c0a87`、暂存区为空、`git status` 新增改动只在任务允许路径、`protected` 快照 25 行与基线逐字节一致。

| 核对项 | 结果 |
|---|---|
| `python3 -m py_compile`（系统 Python 3.14.4 与 venv） | 通过 |
| `isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 35 failed / 55 passed（旧断言对新契约的预期中间态，基线 90 passed；待按规格 3.1 重写） |
| 新解析器 `claim`（真实池，迁移前，只读） | `NONE|||`，退出码 0；缺字段 WARN 列出全部未迁移卡，7 个候选均 `skip (human_gate_missing)` |
| 新解析器 `migrate`（只读，输出存 `migrate-plan-before-fix.txt`） | write 313 / keep 2 / unresolved 31 —— **与预期不符**（预期 write 326 / keep 2 / unresolved 18），原因见缺陷 1 |

### 缺陷 1（阻断级，返工必改）：`_status_prefix` 的前缀边界判断写反

实现写的是先 `s.startswith(prefix)`，再对“前缀之后的剩余文本”判断 `re.match(r"(?:\b|\s|[-—:：])", rest)`。`\b` 落在剩余文本的开头，只要下一个字符是字母数字就成立，语义与规格相反（实测，旧解析器为 `git show HEAD:scripts/task_dependency_resolver.py`）：

| 状态文本 | 旧解析器 | 新解析器（现状） | 应为 |
|---|---|---|---|
| `doneish` | unknown | **done（放行）** | unknown |
| `done（2026-09-09 …）` | done | **unknown（误伤）** | done |
| `blocked-auto（等待 X）` | blocked_auto | unknown | blocked_auto |
| `blocked-human（…）` | blocked_human | unknown | blocked_human |
| `in_progress（claimed）` | in_progress | unknown | in_progress |
| `done, see x` | done | unknown | done |

真实池有 13 张 done 卡是 `done（…）` 写法，现状下会被判成 unknown、不补字段：UPSTREAM-081-004、H-010、H-011、M-012、M-013、UI-009、UI-010、V-005、SCORE-005、T-008、G-002、G-008、TA-MF-01-FREEZE-R1（其中 SCORE-005 是 SCORE-006 声明的依赖）。

修法：对整串判断，与旧解析器和规格一致——`re.match(re.escape(prefix) + r"(?:\b|\s|[-—:：])", s)`。必须有用例钉住：`doneish`、`done_x`、`done已…` → unknown；上表其余写法 → 对应 kind；`blocked-autoish` → unknown。

小项：`migrate` 输出的表格单元里状态行原文没有转义 `|`，会撑破表格列。

### 其余阅读记录

主会话读了 `parse_tasks`、`collect_done_ids`、`_index`、`_is_human_gated`、`_closure`、`_closure_problems`、`gating_problems`、`is_claimable`、`cmd_claim`、`cmd_release`、`cmd_migrate` 的代码，除缺陷 1 外未发现与规格不符；`_insert_human_gate`、`_migrate_rows`、`cmd_dry_run` 尚未逐行读。这只是“读过一遍”，不替代完整 diff 核验、变异抽查和独立复审。

实现工另报一处规格外的既有路径：`recover_stale_lock` 恢复 ready 的内联写入不经 `update_task_status`，缺字段的卡恢复后是 ready+缺失、不可领取（fail-closed）。与本档案第 4 节第 8 点一致，本轮不改。

## 7. 停工现场（2026-12-09 14:00 高峰期停工，19:00 之后继续）

孟 13:3x 指示：14:00–19:00 高峰期整个项目停工，晚上 7 点之后继续。已设一次性自动任务（今晚 19:00）从这个现场接着做。

**工作树里预期的未提交改动（均为本任务的，不是来源不明）：**

| 路径 | 状态 |
|---|---|
| `scripts/task_dependency_resolver.py` | 实现工第 1 轮重写完成；带缺陷 1；未经完整核验与复审 |
| `docs/TASKS.md` | 主会话：AUTO-009 领取（in_progress、`human_gate：false`、旧状态原文移入卡片内“历史状态原文”一行）；UPSTREAM-081-005、B-002-R1 前缀由 `blocked —` 规范为 `blocked-human —`；SCORE-006 补 `human_gate：true`。**迁移尚未执行** |
| `.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md` | 主会话：协议文档已写，待按最终实现逐句核对 |
| `docs/task_runs/AUTO-009-20261209-132319/` | 本档案；`worker-brief-r1.md`（实现规格全文，含五点补充）；`pool_probe.py`、`pool_audit.py`、`spot_mutation.py`（主会话的只读探针、前后差异审计、仓库外变异抽查跑器）；`migrate-plan-before-fix.txt` |
| `docs/reviews/session-archive-20261207-*.md`（两个未跟踪文件） | 孟其它会话的归档，不属于本任务，不纳入提交、不清理 |

未动：`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`、`tests/test_auto009_human_gate.py`。停工时没有子代理、测试或后台任务在运行；没有暂存、没有提交。

**19:00 之后的接续顺序：**

1. 派实现工（规格 `worker-brief-r1.md`；先修缺陷 1 并加用例，再做 2.1–2.4 的循环脚本、3.1 的旧用例重写、3.2–3.4 的新测试文件），五条命令全绿后交变异自查清单。
2. 主会话：守卫 → 读完整 diff → 重跑隔离测试 → 用 `spot_mutation.py` 在仓库外副本做语法有效的变异抽查 → 不合格重派（实现工返工最多两轮，之后 NEEDS_HUMAN）。
3. 迁移：`migrate` 只读输出逐卡审计并存档 → 人工过目 → `migrate --apply` → 再跑一次确认幂等 → `pool_audit.py` 做前后只读差异审计（要求：分类零翻转、业务元数据零变化、新增行只有 `human_gate` 行；预期 write 326 / keep 2 / unresolved 18，未决为 14 张 proposed 与 E-001 ~ E-004）。
4. 协议文档按最终实现逐句核对。
5. 取 `protected` 与 `scope` 快照 → 派 `independent-reviewer` → 守卫 → 报告原文落盘 → `parse_independent_review.py` 判定。FAIL 最多两轮修复，仍不过标 `NEEDS_HUMAN` 并停整批。
6. PASS 后才选择性暂存、本地提交、标 done；不 push。然后按既定顺序进入 UPSTREAM-1208-003。

## 8. 19:00 复工：实现工返工返回与主会话核验

- 19:00:30 现场核对：工作树与第 7 节清单完全一致，HEAD `01c0a87`、暂存区为空、AUTO-009 仍为 in_progress；`reports` 表没有 running 行（孟没有在跑 TA 分析）。规格全文与核验脚本在档案目录内，`/tmp` 副本也还在。
- 19:00:5x 让同一个实现工（保留上下文）返工：修缺陷 1，补循环脚本与两个测试文件，另加一条 `dry-run` 释放候选一节排除人工持有卡。19:10 返回 `DONE`（约 409 万 token、35 次工具调用）。
- 守卫（19:11）：HEAD 未变、暂存区为空、新增改动只在任务允许路径（4 个文件）。`protected` 快照只有 `tradingagents.db-wal` 一行不同：大小不变（4429032），修改时间从 12-08 20:05:05 变为 12-09 19:04:46。
- **WAL 写入的只读归因**（规则要求查清来源才能继续）：以 `mode=ro` 查库，带时间戳的列里最近一次写入是 `imported_portfolio_positions` 的 `created_at / updated_at / last_imported_at` 与 `user_tokens.last_used_at`，值都是 `2026-12-09 11:04:46`（库里按 UTC 存，换成北京时间正是 19:04:46）；3 行持仓全部在那一刻重建，`source` 是 `openclaw_holdings`，与 `var/db_backups/tradingagents.pre-llm-config-20261208-184141.db` 里上一次同类导入（12-07 20:07）同一来源、3 个代码里有 2 个相同；同时只有 1 个用户令牌的 `last_used_at` 被更新。结论：是在线服务的持仓导入（记忆里已记为线上 WAL 写入的已知来源），不是测试写入。被审的两个测试文件只跑解析器和循环脚本的副本，没有任何路径碰这两张表；隔离脚本把库路径指向临时库，硬拦截会让进程内连接生产库的用例直接失败，而 355 条全部通过。launchd 里登记的后端日志文件 `/tmp/tradingagents-backend.log` 不存在，拿不到访问日志佐证。归因后重取基线（`protected.base3`）。归因脚本只输出表名、列名、计数和时间，没有打印持仓内容或令牌。
- 主会话重跑：`isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` → 123 passed；`-k 'TestShellIntegration'` → 6 passed（夹具补了 `primary_worktree_guard.sh` 桩和假 `HOME`，上午的 3 个预存失败消失）；`tests/test_auto009_human_gate.py -q` → 226 passed；`bash -n`、`git diff --check` 通过。
- 迁移前对照（`pool_audit.py`，HEAD 的旧池 + 旧解析器 对 工作树的人工处理后状态 + 新解析器）：346 张卡分类一致，唯一变化是 AUTO-009 本身（领取后 blocked-human → in_progress）；上午误伤的 13 张 `done（…）` 卡现在都判 done。缺陷 1 已修（`_status_prefix` 对整串判断）。`migrate` 只读计划：write 326 / keep 2 / unresolved 18（未决 = 14 张 proposed + E-001 ~ E-004），逐卡审计表存 `migration-audit.md`。
- 读 diff：循环脚本四处改动按规格落位（旧 picker 删除、写入协议、两处 NEEDS_HUMAN 前缀、`release_downstream` / `mark_done_and_release` 与尾部 `RELEASE_BLOCKED` 分支）；旧测试文件 79 → 92 个用例函数，删掉的 6 个名字全是规格表里的翻转或改名，逐条读过，安全性质保住；新测试文件的发布协议与真实写入方集成两部分读过，断言是逐字节比较和退出码。
- **变异抽查**（仓库外副本，`spot_mutation.py`，每个变异体先过 `ast.parse` 或 `bash -n`；清单与结果存 `mutation-round1-list.py`、`mutation-round1-results.txt`）：63 个变异体，58 个被抓住，5 个存活：
  1. `_is_human_gated` 对 blocked-human 不再当叶子——无用例；
  2. `_closure` 对人工持有叶子继续下钻——无用例（现有用例只测了“与候选无关的人工持有卡”和“人工持有的候选本身”，没测“健康候选闭包里的非根人工持有节点”）；
  3. 写入协议 blocked-human 分支的重复字段行拒绝——无用例；
  4. `update_task_status "done …" || exit 1` 去掉 `|| exit 1`——现有用例是因为后面 `git commit` 无内容可提交才拿到退出码 1，碰巧通过；
  5. `git commit … || exit 1`——无用例。
- 读 diff 另记两处写入协议小问题：三处 `human_gate` 正则大小写敏感（解析器忽略大小写，卡里写成 `- **Human_Gate**：false` 时写 done 会被误拒、写 blocked-human 会多插一行）；替换已有行的模式 `\s*` 会吞换行，已有行的值为空时会吃掉下一行。
- 19:31 派实现工返工（同一子代理）：补 5 处存活变异的用例、修两处写入协议问题并各加用例。主会话随后复验这 5 个变异，并对两处修复各加一个变异。

## 9. 返工返回、变异复验与真实池迁移

- 19:33 实现工返工返回 `DONE`（约 171 万 token）：只改了 `scripts/auto_dev_loop.sh` 的写入协议（三处 `human_gate` 正则加 `re.IGNORECASE`；替换已有行的模式改为 `[^\n]*`，不再吞换行）和 `tests/test_auto009_human_gate.py`（新增 9 条、加强 1 条）。解析器与旧测试文件本轮未动。
- 守卫：HEAD 未变、暂存区为空、改动只在任务允许路径、`protected` 与 `base3` 逐字节一致。主会话重跑：123 passed / 6 passed / 235 passed（合计 364），`bash -n`、`git diff --check` 通过。
- 变异复验（`mutation-round2-list.py`、`mutation-round2-results.txt`）：基线 364 passed；19 个变异体全部被抓住——第 8 节的 5 个存活变异、两处写入协议修复各 1 个新变异、循环脚本的全部 14 个变异。两轮合计 65 个不同的变异体，在最终代码上全部有对应用例变红。
- 实现工另报一处未动的既有行为：`update_task_status` 重写状态行的原模式 `(- \*\*(status|状态)\*\*[：:,]+\s*).+` 在状态值为空时同样可能吞掉下一行。它在本任务之前就存在；循环只对刚领取的卡调用这个写入方，而领取要求状态是非空的 `ready` 前缀，所以这条路径走不到。本轮不改，记为观察。
- **真实池迁移（19:38）**：
  - `migrate --tasks-file docs/TASKS.md --apply`：退出码 0，write 326 / keep 2 / unresolved 18。再跑一次（不带 `--apply`）：write 0 / keep 328 / unresolved 18（幂等）。
  - 逐字节重建核对：`git show HEAD:docs/TASKS.md` + `hand-edits-before-migration.patch`（迁移前的三处人工处理）+ 对副本执行 `migrate --apply`，结果与工作树里的 `docs/TASKS.md` 逐字节一致。
  - 前后只读差异审计（`pool_audit.py`）：346 张卡分类零翻转；每张卡的优先级、`depends_on`、`auto_release`、标题零变化；状态行原文除三处人工处理的卡外零变化；新增 332 行 = 328 行 `human_gate`（迁移写入 326 行，加 AUTO-009、SCORE-006 各 1 行）+ 4 行人工处理；删除 4 行全部是人工处理替换掉的旧行。可当作已完成依赖的集合迁移前后相同（314 = 314）。`claim` 输出迁移前后相同（`UPSTREAM-1208-003`）。
  - 迁移后的字段分布：done 314 张 false；blocked_auto 4 张 false；ready 3 张 false；blocked_human 5 张 true；in_progress 2 张（AUTO-009 false、SCORE-006 true）；proposed 14 张与无状态行的 E-001 ~ E-004 不写字段。
  - 迁移后 `dry-run`（`dry-run-after-migration.md`）：可领取 003、004、005；阻断问题与元数据诊断两节为空；缺字段一节只有 E-001 ~ E-004。
- 协议文档逐句核对：三份文档里关于可领取条件、状态写入、释放依据、`migrate` 与 `dry-run` 三节的描述与实现一致。

## 10. 独立复审派发（19:39）

- 派发前快照：HEAD `01c0a87`、暂存区为空；`protected` 25 行（与 `base3` 一致）；`scope` 范围指纹 `621bdc13b0d870a0d54b87d753da0be98fce6f0220cd419268b79f0135ab90a0`，覆盖 8 个路径：`scripts/task_dependency_resolver.py`、`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`、`tests/test_auto009_human_gate.py`、`docs/TASKS.md`、`.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md`。`reports` 表没有 running 行。
- 派发说明：`reviewer-brief-r1.md`（含只读铁律、六类必做检查、报告格式、逐字节重建迁移的命令、11 条主会话认定的保留项）。复审员为全新上下文的 `independent-reviewer`（GLM-5.4，只读）。
- 复审期间主会话不改这 8 个路径。

## 11. 独立复审第 1 轮：FAIL（20:09 返回）

- 守卫：HEAD `01c0a87`、暂存区为空、`git status` 与派发前逐字节一致、`scope` 指纹 `621bdc13…` 未变、`protected` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出，`docs/reviews/AUTO-009-20261209-independent-review.md`（sha256 `a230768c…`）。`parse_independent_review.py` 判定 `FAIL P0=0 P1=1 P2=5 P3=6`，退出码 1。约 1303 万 token、92 次工具调用、29 分钟。
- 复审员自跑的门禁与我一致（123 / 6 / 235，整文件单跑 129，两文件正反序各 364），仓库外副本 141 个变异（139 个施加成功，111 个抓住，28 个存活），真实池只读审计与逐字节重建的结论与我一致，并用假的 opencode / codex / pytest 桩把循环脚本副本端到端跑了五种场景。
- 主会话逐条核对后，P1 与 5 条 P2 全部认可，没有申辩：

| # | 级别 | 发现 | 主会话核对 | 处置 |
|---|---|---|---|---|
| 1 | P1 | 四个字段的正则不锚定行首、不跳过代码块与引用行，卡体里的示例行能冒充显式字段（未迁移的 ready 卡可领取、done 卡可满足依赖） | 认。真实池零命中，但确是放行路径 | 字段只认顶层字段行（第 0 列、不在围栏内），解析 / release / migrate / 写入方共用一条规则 |
| 2 | P2 | 循环脚本主流程的真实调用点没被用例钉住：删收尾 NEEDS_HUMAN 写入、改成 in_progress、删领取写入、claim 失败当成 NONE、claim 加 `\|\| true`、删失败后的 break 等 7 处变异在全绿下存活 | 认。我的集成用例只截取了函数体和尾部一节 | 新增真实循环脚本副本的端到端回归（六个场景） |
| 3 | P2 | NEEDS_HUMAN 收尾在本机 bash 3.2 下因空数组展开报 unbound variable，崩在写 blocked-human + true 之前，退出码 0 | 认。根因是既有代码，但任务卡验收点名的路径因此不成立 | 两处循环改 bash 3.2 安全写法，开头声明空数组 |
| 4 | P2 | 解析器五类守卫改坏后无用例：`FALSE` 被接受、大小写变体的重复行、候选自身的重复 ID、blocked-human + false 被当叶子、dry-run 三节内容 | 认 | 逐条补用例 |
| 5 | P2 | 重复 ID 的诊断对人工持有叶子豁免，而索引取最后一次出现，可借另一张同 ID 卡绕过 | 认 | 闭包内所有成员的重复 ID 都报 |
| 6 | P2 | migrate 对状态说明里写明 NEEDS_HUMAN / 等孟复核的 ready、blocked-auto 卡一律写 false，等于迁移替人解除门禁 | 认。这是我“纯按前缀、不含词表”设计的漏洞：对 done 卡没问题，对未完成的卡不对 | 这类卡列未决不写；done 卡照旧写 false 并在输出里点名 |
| 7 | P3 | 写入方检测用 `-\s+`、替换用 `- `，两个空格的字段行替换不动 | 认 | 写入协议并入解析器的 `write-status`，统一规则 |
| 8 | P3 | 过期锁恢复不区分当前状态，一律改回 ready；已是 done 的卡会被再次执行 | 认。既有行为，不在本 diff 内 | 本卡不改，记为遗留，建议另立卡 |
| 9 | P3 | 协议文档“可领取 = ready + …”漏了 blocked-auto + auto_release 的情况 | 认 | 两份文档已改 |
| 10 | P3 | 档案里只有 migrate 的机械表格，没有任务卡要求的对 done 卡人工说明的逐卡记录 | 认 | 补 `migration-history-notes.md`（15 张逐卡判断 + 非 done 卡处理） |
| 11 | P3 | 前缀边界把紧随的 `-` 也当边界（`blocked-auto-human` 判 blocked_auto） | 认。沿用旧解析器的边界规则；真实池零命中；修复 6 之后这类卡因说明里的门禁字样列未决、不写字段，不可领取 | 本卡不改边界，记为观察 |
| 12 | P3 | release / migrate / 写入方用非原子的 `write_text` 直接截断重写 TASKS.md（未注入中断验证） | 认 | 改为写临时文件再 `os.replace` |

- 20:16 派实现工做修复轮 1（规则给两轮）：规格 `worker-brief-r3.md`。允许它改 6 个文件：解析器、循环脚本、两个既有测试文件、新建 `tests/test_auto009_resolver_hardening.py` 与 `tests/test_auto009_loop_e2e.py`。

## 12. 修复轮 1：实现工返回与主会话核验（20:34 起）

- 实现工 r3 返回（20:34）：自述按 `worker-brief-r3.md` 完成。它的返回值是待核验声明，下面是主会话自己核出来的。
- 守卫（20:34）：HEAD `01c0a87`、暂存区为空、`protected` 25 行与 `base4` 一致；相对领取基线新增的改动只落在：`.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/TASKS.md`、`docs/ZCODE_HANDOFF.md`、`scripts/auto_dev_loop.sh`、`scripts/task_dependency_resolver.py`、`tests/test_auto007_dependency_aware_claim.py`、新建的 `tests/test_auto009_human_gate.py`、`tests/test_auto009_loop_e2e.py`、`tests/test_auto009_resolver_hardening.py` 与本档案目录。
- 主会话重跑（经 `scripts/isolated_pytest.sh`）：129 / 238 / 46 / 6，合计 419 passed；`bash -n scripts/auto_dev_loop.sh` 与 `git diff --check` 通过。
- 主会话读码（解析器的字段行规则、锚定正则、`parse_tasks`、闭包检查、`_migrate_rows`、原子写、`write-status`；循环脚本的薄封装、`ISSUES_LOG` 两处循环、四个调用点；端到端用例的结构）：第 11 节的 P1、5 条 P2 与建议级第 7、9、10、12 条的处置都已落实，没有发现新的缺陷。
- 真实池只读复验（20:39，用修复后的解析器）：
  - `migrate`（不带 `--apply`）：`- tasks parsed: 346; write: 0; keep: 328; unresolved: 18`。
  - 逐字节重建：`git show HEAD:docs/TASKS.md` + `hand-edits-before-migration.patch` + 对临时副本 `migrate --apply`，与工作树 `docs/TASKS.md` 逐字节一致（sha256 `a6e13b93…`）。
  - `claim`：退出码 0，输出 `UPSTREAM-1208-003|…`；stderr 只有一行 WARN（E-001 ~ E-004 缺字段）。
- 两处小补（20:44 派回同一个实现工，规格 `worker-brief-r4.md`，只许改解析器与两个测试文件）：
  1. `migrate` 的点名一节只列 write 行。任务池迁移过之后这些卡是 keep 行，再跑会打印 `(none)`，而池里至少 10 张 done 卡的状态说明带人工处理字样——输出说“没有”不实。改为 done + 已有字段 false + 命中字样的 keep 行也点名，迁移前 `--apply` 与迁移后只读跑点名相同。
  2. 门禁字样表补 `复核`、`用户确认`。现有的 `待复核`、`孟复核` 拦不住最常见的 `等用户复核`，`待确认` 拦不住 `等用户确认`。这两个词只用于“拒绝写入、列未决”和点名，不用于授权；真实池的 3 张 ready 与 4 张 blocked-auto 卡状态说明里没有这些词，计划不变。
- 点名口径：`migration-history-notes.md` 的 15 张是主会话用宽口径筛出候选再逐卡读状态行的结果；工具的词表更窄，重建时点名 10 张，补 2 之后预计 13 张（`PLAYBOOK-001`、`TF-QUALITY-001A`、`AUTO-007` 三张只命中“闭环”，不算门禁字样）。两份记录口径不同，不是矛盾。
- 读码时核对过并决定不改的两点：
  - 写入方、`_flip_status_to_ready`、`_insert_human_gate` 定位卡片的正则要求 `### ID:`，解析器是 `### ID\s*:`（冒号前可有空格）。标题冒号前带空格的卡能被解析但写不了：写入方报找不到任务、退出码 1。失败方向是拒绝，真实池没有这种标题，保留。
  - 过期锁恢复的内联改写不经过 `write-status`，但它只改状态行、不动 `human_gate` 字段：blocked-human + true 的卡被改回 ready 后是 ready + true 冲突卡，不可领取；会被再次执行的只有 done + false 的卡（第 11 节第 8 条的遗留）。
- 变异第 3 轮（清单 `mutations_r3.py`，45 个：复审员第 1 轮点名的 17 个存活变异，加本轮新增守卫；跑器 `spot_mutation.py` 的测试清单补到四个文件）：只读预检 `mutation_precheck.py` 显示 45 个原样模式都恰好出现一次、变异体都能通过语法检查，基线 419 passed（15.7 秒）。20:40 先停掉了这一轮：实现工改码期间副本会前后不一致，等 r4 返回后在定稿上重跑。
- 实现工 r4 返回（20:46，自述 DONE）：
  - 改动只在 `scripts/task_dependency_resolver.py`（`_GATE_MARKERS` 加两个词；`_migrate_rows` 的 keep 分支给 done + false + 命中字样的行设 `gate_markers`；`cmd_migrate` 的 `named` 改为所有带 `gate_markers` 的行）与 `tests/test_auto009_resolver_hardening.py`（新增 5 条）。
  - 它自述真实施加过两个变异：`named` 改回只取 write 行 → 2 条变红；删掉 `复核` → `等用户复核` 那条变红。
- 守卫（20:47）：HEAD `01c0a87`、暂存区为空、`git status` 与派发前（`base5`）逐字节一致、`protected` 与 `base5` 一致。
- 主会话重跑：129 / 238 / 51 / 6，四文件反序合跑 424 passed；`bash -n`、`git diff --check` 通过。主会话读了三处改动与五条新用例，与规格一致。
- 真实池只读复验（20:48，定稿解析器）：
  - `migrate`（不带 `--apply`）：`346; write: 0; keep: 328; unresolved: 18`；点名一节 12 张 done 卡（档案 `migration-history-notes.md` 的 15 张里，`PLAYBOOK-001`、`TF-QUALITY-001A`、`AUTO-007` 只命中“闭环”，不在工具词表内）。
  - 逐字节重建：`HEAD` + 人工处理补丁 + 对临时副本 `migrate --apply`，与工作树 `docs/TASKS.md` 逐字节一致；迁移前 `--apply` 的点名一节与迁移后只读跑的点名一节逐字节相同（都是 12 张）；对副本再只读跑一次是 write 0（幂等）。
  - `claim`：退出码 0，`UPSTREAM-1208-003|…`。`dry-run`：阻断问题与元数据诊断两节为空，缺字段一节只有 E-001 ~ E-004，可领取 003、004、005。
  - `pool_audit.py`（HEAD 旧池 + 旧解析器 对 工作树 + 新解析器）：`PROBLEMS: none`；done 集合 314 = 314；`claim` 输出相同；新增 332 行 = 328 行 `human_gate` + 4 行人工处理，删除 4 行全部是人工处理替换掉的旧行。
- 变异第 3 轮（20:48–20:57，定稿代码，清单 `mutations_r3.py` 48 个，结果 `mutation-round3-results.txt`；基线 424 passed）：
  - 解析器 34 个：32 个变红；2 个存活。
    - `F1`（`_BULLET_RE` 放宽成 `^\s*-\s+`，缩进行也进顶层行）：核对后是**等价变异**。四个字段的严格正则、四个重复计数正则与替换正则都锚定 `^-`，`_top_level_lines` 多返回缩进行时没有任何消费者会匹配它们——两层防护互为备份。
    - `W6`（`write-status` 末尾改回非原子的 `write_text`）：**真缺口**。`TestAtomicWrite` 只钉住了 `migrate --apply`；`release` 的原子写同样没有直接用例。
  - 循环脚本 14 个：全部被判“无法施加”，原因是**主会话跑器的缺陷**，不是变异体的问题。`spot_mutation.py` 对 shell 变异体做语法检查时把相对路径交给 `bash -n`，检查的是启动目录下的原文件而不是变异体；这次从 `/tmp` 启动，路径不存在，于是报错。连带后果：第 1、2 轮是从仓库根启动的，当时“语法检查”检查的是真实脚本，那两轮的 shell 变异体并没有被真正验证过语法（结论依据是变红的用例名与失败数，不是语法检查）。跑器已改为把变异体写进临时文件再 `bash -n`。
- 处置：
  - 21:0x 派实现工做 r5（`worker-brief-r5.md`，只许改 `tests/test_auto009_resolver_hardening.py`）：补 release 与 write-status 两条路径的故障注入用例，以及正常写入后无临时文件残留。
  - 变异第 3b 轮（清单 `mutations_r3b.py`，29 个循环脚本变异体：第 3 轮的 14 个、第 2 轮里模式仍然匹配的释放传播类 8 个、新增 7 个）在 r5 返回后与 `W6` 一起重跑。
- 实现工 r5 返回（21:03，自述 DONE，只改 `tests/test_auto009_resolver_hardening.py` 的 `TestAtomicWrite`）：新增 `test_release_refuses_when_replace_fails`、`test_write_status_refuses_when_replace_fails`，并给 `test_no_tmp_residue_after_normal_writes` 加一次正常的 `write-status`。它自述在 `/tmp` 副本上真实施加过三个变异（write-status 直接写、release 直接写、删掉 `os.replace`），各自的变红用例与预期一致。
- 守卫（21:04）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base5` 逐字节一致、`protected` 与 `base5` 一致；解析器 mtime 仍是 20:45（r4），循环脚本 mtime 仍是 20:32（r3），即 r5 没有碰实现代码（解析器 sha256 `7ce0f3a7…`）。
- 主会话重跑：129 / 238 / 53 / 6，四文件反序合跑 426 passed；`bash -n`、`git diff --check` 通过。主会话读了新增的三处用例，与规格一致。
- 协议文档（主会话，20:50）：`.zcode/rules/tradingagents-development.md`「任务状态与人工门禁」补两条（`write-status` 是唯一的写状态工具及其拒绝规则；`migrate` 的补字段规则、状态说明带门禁字样的 ready / blocked-auto 卡列未决、done 卡点名、字样表不用于授权）；`.zcode/commands/tasks.md` 补一条同义的短句。四个测试文件都不读这两份文档。
- `W6` 复验（21:05，r5 之后）：变红，抓住它的是 `test_write_status_refuses_when_replace_fails`。
- 变异第 3b 轮（21:05–21:14，清单 `mutations_r3b.py` 29 个循环脚本变异体，结果 `mutation-round3b-results.txt`；跑器已修，每个变异体都先过 `bash -n`；基线 426 passed）：24 个变红，5 个存活。逐个核对：
  - `L6`（`parse_ready_tasks` 里给 claim 命令加 `|| true`）：**真缺口**。主会话在仓库外副本复现：批次仍以退出码 1 结束、TASKS.md 不变，但会先打印 `Selected task: [ ] :`，建出任务号为空的运行档案 `docs/task_runs/-20261209-211620/task.md`（`- Task:  - `、`- Status: CLAIMED`），最后报 `TASKS.md: task  not found`，把解析器的阻断诊断盖住。也就是说“claim 失败必须在任何事发生之前停住”只靠 `set -e` 对赋值里的命令替换生效，没有用例钉住。这正是复审员第 1 轮点名、P2 第 2 条里的“给 claim 加 `|| true`”。
  - `L9`（删掉顶部的 `ISSUES_LOG=()`）、`L10`（写入方缺解析器时返回 0）、`S10`（`release_downstream` 缺解析器时返回 0）、`L14`（`parse_ready_tasks` 缺解析器分支丢掉 `exit 1`）：等价变异。`L9` 是因为 `${arr[@]+"${arr[@]}"}` 对未声明的数组同样成立；后三个删掉的只是显式失败，紧随其后的 `python3` 调用对不存在的文件自然以非零退出，函数返回值仍非零（退出码从 1 变成 2），当时归为复审员第 1 轮所说的“缺解析器时 exit 1 与随后 python3 自然失败等价”同类——**这一判断对 `L10`、`S10` 是错的**（它们的 `return 0` 会让函数直接返回成功，后面的 `python3` 不会执行），更正见下方第 3c 轮。
- 处置（21:17 派实现工做 r6，`worker-brief-r6.md`）：领取调用点加显式守卫（`TASK_LINE=$(parse_ready_tasks) || { err …; exit 1; }`，加空输出守卫），不依赖 `set -e`；端到端场景 3 加两条断言（没有 `Selected task:`、没有建出运行档案），新增场景 7（解析器输出为空且退出码 0 时必须停下），调用点静态钉加一条。
- 实现工 r6 返回（21:27，自述 DONE）：循环脚本只改领取调用点一处（`TASK_LINE=$(parse_ready_tasks) || { err "[AUTO-007] claim failed; stopping batch for human review"; exit 1; }`，其后加空输出守卫，注释标 `# [AUTO-009] explicit_human_gate`）；端到端场景 3 加两条断言（没有 `Selected task:`、`docs/task_runs` 为空），新增场景 7（解析器副本换成空文件：`python3` 执行它退出码 0 且无输出，必须被空输出守卫停住），静态钉加一条（领取行整行文字精确匹配）。它如实回报了一个与规格预期不符之处：加了空输出守卫之后，“给 claim 命令加 `|| true`”的变异不再让端到端变红——批次确实停住了，只是报文变成 `claim returned nothing`。
- 实现工 r7 返回（21:30，自述 DONE）：只加一条断言——场景 3 的 stderr 必须含 `claim failed; stopping batch for human review`，用来区分两道防线；它自述已用直接调用的方式确认该变异因这条断言变红。它还如实说明：r6 里用 `pytest.main` 加模块属性覆盖的验证方式对端到端用例无效（pytest 重新导入测试模块，绕过了覆盖），所以 r6 的端到端验红不能算数——主会话自己的第 3c 轮变异会给出独立结论。
- 守卫（r6 之后 21:27、r7 之后 21:31 各一次）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base6` 逐字节一致、`protected` 与 `base6` 一致；循环脚本 sha256 `94e0f164…`（r6 之后未再变），解析器 sha256 `7ce0f3a7…`（仍是 r4 的）。
- 主会话重跑（21:31）：129 / 239 / 53 / 7，四文件反序合跑 428 passed；`bash -n`、`git diff --check` 通过。主会话读了领取调用点的改动、场景 3 与 7、静态钉与 r7 的断言，与规格一致。
- 变异第 3c 轮（21:32–21:41，清单 `mutations_r3c.py` 33 个循环脚本变异体：第 3b 轮的 29 个加领取调用点守卫的 4 个；结果 `mutation-round3c-results.txt`；基线 428 passed）：29 个变红（第 3b 轮存活的 `L6` 现在被 r7 的断言抓住，新增的四个守卫变异全部被抓住），4 个存活。逐个核对：
  - `L9`（删掉顶部的 `ISSUES_LOG=()`）与 `L14`（`parse_ready_tasks` 缺解析器分支丢掉 `exit 1`）：等价变异。前者是因为 `${arr[@]+"${arr[@]}"}` 对未声明的数组同样成立；后者删掉显式失败后，紧随其后的 `python3` 对不存在的文件以 2 退出，再被领取调用点的显式守卫拦下，退出码与报错文字都和原版一致（只是多一行 python 的“找不到文件”）。
  - `L10`（`update_task_status` 缺解析器时 `return 1` 改成 `return 0`）与 `S10`（`release_downstream` 里同样的改动）：**不是等价变异**，是我先前看错了。`return 0` 会让函数在报错之后直接返回成功，后面的 `python3` 根本不会执行。`L10` 之所以全绿，是因为既有的 `test_resolver_missing_write_refused_exits_harness` 断言的退出码、报错文字、文件不变、无新提交都被后续步骤的失败满足了（写入方谎报成功 → 进入释放 → 释放函数拒绝 → `git commit` 因 TASKS.md 未变而失败 → `|| exit 1`）。`S10` 则是真的行为变化：解析器缺失时释放被静默跳过，`RESULT_STATUS` 记成 `DONE`。
- 处置（21:42 派实现工做 r8，`worker-brief-r8.md`，只许改 `tests/test_auto009_human_gate.py`）：给既有的缺解析器用例加两条断言（没有进入释放步骤、拒绝来自写入方自己），新增一条直接调用 `release_downstream` 的 harness 用例。
- 实现工 r8 返回（21:44，自述 DONE，只改 `tests/test_auto009_human_gate.py`）：`test_resolver_missing_write_refused_exits_harness` 加两条断言（输出里没有 `releasing downstream tasks`、没有 `refusing to release without the resolver`）；新增 `test_release_downstream_missing_resolver_returns_nonzero`（harness 正文只直接调用一次 `release_downstream` 并打印返回码）。
- 守卫（21:44）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base7` 逐字节一致、`protected` 与 `base7` 一致；循环脚本 sha256 `94e0f164…`、解析器 `7ce0f3a7…` 都没变（r6 之后实现代码零改动）。
- 主会话重跑（21:45）：129 / 240 / 53 / 7，四文件反序合跑 429 passed；`bash -n`、`git diff --check` 通过。`L10`、`S10` 两个变异复验：都变红（分别被上面两条用例抓住）。
- 真实池只读复核（21:46，定稿）：`migrate` 仍是 `346; write: 0; keep: 328; unresolved: 18`，点名 12 张；`claim` 仍是 `UPSTREAM-1208-003`；`dry-run` 阻断问题与元数据诊断两节为空、缺字段只有 E-001 ~ E-004；逐字节重建一致，点名前后一致；`pool_audit.py` `PROBLEMS: none`；`docs/TASKS.md` sha256 `a6e13b93…`（自 19:37 迁移以来未变）。
- 变异终局（定稿代码、定稿测试文件）：
  - 解析器 34 个（`mutations_r3_final_resolver.py`，结果 `mutation-round3-final-resolver-results.txt`，21:49–21:57）：33 个变红，1 个存活且等价（`F1`）。
  - 循环脚本 33 个（`mutations_r3c.py`，结果 `mutation-round3c-results.txt`，加 r8 之后对 `L10`、`S10` 的复验）：31 个变红，2 个存活且等价（`L9`、`L14`）。
  - 合计 67 个变异体，64 个变红，3 个经主会话核对为等价（核对过程与更正见上）。

## 13. 独立复审派发（第 2 轮，21:58）

- 派发前快照：HEAD `01c0a87`、暂存区为空；`protected` 25 行（与 `base7` 一致）；`git status` 与 `base7` 逐字节一致；`scope` 范围指纹 `5777c1c1f7397a64c30fe87efadcbcec1a5ad1754a4eb0bc5ecdcbf37d088117`，覆盖 10 个路径：`scripts/task_dependency_resolver.py`、`scripts/auto_dev_loop.sh`、`tests/test_auto007_dependency_aware_claim.py`、`tests/test_auto009_human_gate.py`、`tests/test_auto009_loop_e2e.py`、`tests/test_auto009_resolver_hardening.py`、`docs/TASKS.md`、`.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md`。`reports` 表没有 running 行，没有残留的测试或循环脚本进程。
- 派发说明：`reviewer-brief-r2.md`（铁律；10 个路径；第 1 轮 12 条发现的处置索引；必做的七类检查，含重做第 1 轮点名的存活变异；逐字节重建的命令；13 条未决与保留项，含主会话认定等价的变异；报告格式）。
- 续用第 1 轮的同一个复审员（它保留自己上一轮的报告与探针，没有见过实现过程）；不把实现工会话或主会话的推理过程交给它。
- 复审期间主会话不改这 10 个路径，也不跑测试。

## 14. 独立复审第 2 轮：FAIL（22:44 返回）

- 守卫：HEAD `01c0a87`、暂存区为空、`git status` 与派发前一致（只多了本轮报告）、`protected` 未变、`scope` 指纹 `5777c1c1…` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出：`docs/reviews/AUTO-009-20261209-r2-independent-review.md`（sha256 `1b353231…`）。`parse_independent_review.py` 判定 `FAIL P0=0 P1=1 P2=2 P3=9`，退出码 1。约 2408 万 token、127 次工具调用、46 分钟。
- 复审员自跑的门禁与我一致（四个文件 129 / 240 / 53 / 7，正反序各 429）；仓库外副本 127 个变异（99 个变红，28 个存活：16 个等价，12 个不等价）；端到端重做第 1 轮五类场景并新增多类；真实池只读审计与逐字节重建的结论与我一致。第 1 轮点名的 17 个存活变异里 16 个已被抓住，剩下的 `R66c` 见第 4 条。
- 复审员更正了两处：第 1 轮报告说已删除的两个临时目录当时没删（本轮已删）；主会话派发说明里“单独删掉领取调用点的守卫时端到端不变红”的说法已过时（第 3c 轮里它被静态钉和端到端场景 3 同时抓住，是主会话写说明时看错了）。
- 主会话逐条核对，全部认可，没有申辩。其中第 1 条在临时文件上复现了四种绕过（四反引号包三反引号、反引号围栏被波浪线行关闭、HTML 注释、`<div>` 块），`claim` 都输出了那张示例卡。

| # | 级别 | 发现 | 主会话核对 | 处置（r9） |
|---|---|---|---|---|
| 1 | P1 | 围栏状态机是朴素切换：嵌套或不配对的围栏、带信息串的闭合行、HTML 块里的示例行仍能冒充字段 | 认。把围栏规则补全是一场追不完的追赶（HTML 块有七类） | 规则换成结构性的“字段只认卡片开头那一段顶层列表”，不再识别围栏。只读探针：346 张卡的字段行都在开头那一段里，零影响 |
| 2 | P2 | 门禁字样表 19 个词逐个删除，只有 3 个词的删除会变红；9 个独立词删掉后是放行方向 | 认。现有用例每次同时命中多个词 | 删掉 7 个被包含的冗余词；参数化遍历词表，逐词钉住 |
| 3 | P2 | `auto_release` 的值必须精确，这条守卫没有用例 | 认 | 参数化用例；并顺手把值收紧成精确小写、非法值记诊断（对应第 11 条） |
| 4 | P3 | dry-run 的问题一节有问题时也先印 `(none)`，无用例 | 认（缺断言） | 加断言 |
| 5 | P3 | write-status 改写状态行没有整行断言 | 认（缺断言） | 加整行断言 |
| 6 | P3 | 协议文档说“写状态统一经 write-status”，过期锁恢复仍绕过 | 认。既有代码；它在 blocked-human + true 的卡上会留下 ready + true 冲突卡并让整批停在领取处 | 本卡不改代码；主会话改文档成如实说法，保留项 1 的记录补全；建议另立卡 |
| 7 | P3 | 协议文档“按 NEEDS_HUMAN 汇报”与循环脚本实际的 `RELEASE_BLOCKED` 不符；“可领取”漏了 picker 排除规则 | 认 | 主会话改文档；循环脚本在 release 失败时往 summary 与 DEVLOG 如实追加终态 |
| 8 | P3 | 端到端的假 pytest 固定打印含 `FAILED` 的文本，掩盖了循环脚本一处既有缺陷（输出不含这些字样时直接退出，卡停在 in_progress） | 认。HEAD 相同，既有行为 | 本卡不改循环脚本；在桩处加注释说明；记为遗留 |
| 9 | P3 | write-status 对元数据已非法的卡不拒绝写入 done | 认。方向是拒绝；写 `blocked-human` 时原行改写字段是有意的 | 保持现状，记录 |
| 10 | P3 | 卡片定位正则不锚定行首，代码块里缩进的整卡示例会被当成卡 | 认。HEAD 相同，真实池零命中 | 四个定位正则都锚定行首并统一成 `^###\s+ID\s*:` |
| 11 | P3 | `auto_release` 写错时静默按 false、没有诊断；大小写口径与 `human_gate` 不一致 | 认 | 并入第 3 条 |
| 12 | P3 | write-status 没有写入前漂移检查；原子写不 fsync | 认 | 加漂移检查；原子写加 fsync 与失败清理 |

- 另采纳复审员在「门禁」一节指出的两处覆盖缺口：端到端七个场景都是 `AUTO_DEV_MAX_TASKS=1`（补两任务批次）；本地知识预检失败的写入调用点只有静态钉（补端到端场景）。
- 22:52 派实现工做修复轮 2（规则给两轮，这是最后一轮；再 FAIL 即标 `NEEDS_HUMAN` 停整批）：规格 `worker-brief-r9.md`，允许改解析器、循环脚本（仅 `mark_done_and_release`）与四个测试文件；协议文档由主会话改。
- 主会话同步做的（22:53–23:00）：
  - 行为探针 `bypass_probe.py`：24 张“字段样子的行只在卡片开头列表之外”的卡（复审员点名的六种绕过，加 `details`、`pre`、`script`、CDATA、处理指令、引用、表格、段落、setext、分隔线等）逐个断言——字段不被识别、`claim` 输出 `NONE|||`、`write-status` 写 done 被拒且文件不变、同样的示例写成 done 不能让下游被领取；另有 4 张正向对照。对修复前（r8）的解析器跑：28 项里 18 项不过（复审员点名的六种全部复现，另有 12 种他们没点名的写法同样能绕过）。
  - 只读探针（真实池）：346 张卡的第一行非空正文都是顶层列表项；按新规则“字段只认开头那段列表”计算，开头列表之外没有任何字段样子的顶层行（严格与宽松正则都是 0）；346 个卡片标题都在第 0 列、形如 `### ID:`，没有缩进的 `### ID:` 行；`auto_release` 的值 true 78、false 30，全部精确小写。
  - 协议文档（`.zcode/rules/tradingagents-development.md`、`.zcode/commands/tasks.md`）：补字段行规则与 `auto_release` 的精确值口径；release 一句写清“Z Code 会话里按 NEEDS_HUMAN 汇报、循环脚本里记 `RELEASE_BLOCKED`”；“写状态统一经 write-status”改成如实的“领取、收尾与释放路径上经 write-status，过期锁恢复除外”；可领取一句补上 picker 排除规则。

## 15. 修复轮 2：实现工返回与主会话核验（23:34 起）

- 实现工 r9 返回（23:34，自述 A–I 全部完成）：解析器——`_card_header_lines`（只认卡片开头那段列表，删掉 `_FENCE_RE` 与旧的围栏状态机）、`_SECTION_RE` 与三个定位正则锚定行首并统一成 `^###\s+ID\s*:`、`_AUTO_RELEASE_RE` 改为捕获整值并记 `auto_release_illegal`（含空值）、`_GATE_MARKERS` 收敛为 12 个互不包含的词、`_write_text_atomic` 加 flush + fsync 与失败清理、`cmd_write_status` 加漂移检查；循环脚本——只改 `mark_done_and_release`，release 失败时往 summary.md 与 DEVLOG 追加真实终态；测试——hardening 从 53 条增至 120 条，端到端新增场景 8（两任务批次）与场景 9（知识预检失败），状态行整行断言。它自述真实施加了 20 个自检变异，19 个变红，1 个（`_BULLET_RE` 放宽）等价存活并如实说明。
- 守卫（23:34）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base8` 一致、`protected` 与 `base8` 一致；`docs/TASKS.md` sha256 仍是 `a6e13b93…`。
- 主会话核验 r9：四个测试文件 129 / 240 / 120 / 9，合计 498 passed；`bash -n`、`git diff --check` 通过；读了解析器的新规则函数、定位正则、`auto_release` 处理、原子写、`write-status`，循环脚本的改动，以及新增用例的结构。28 项绕过探针对修复后的解析器全部通过（修复前 18 项不过）。
- 主会话发现的一处不一致（随即派 r10 修正）：`_card_header_lines` 在第 0 行是标题时无条件跳过，而 `parse_tasks` 传入的是不含标题的正文——正文第一行是更深的标题时它也被当成标题跳过，其后的字段行被识别；同一张卡上 `write-status` 却报找不到状态行。主会话复现：正文为 `#### 备注` 加状态行与字段行时解析得 in_progress + false，写入路径拒绝。
- 实现工 r10 返回（23:41，自述完成）：`_card_header_lines` 加显式参数 `has_title`（默认 False），只有 `_status_line_of_section` 与 `cmd_write_status` 传 True；改写 1 条直接函数用例、新增 1 条解析与写入一致性用例；若干 docstring 与注释对齐新规则（逻辑零改动）。它自述施加了“恢复无条件跳过”的变异，两条用例都变红。
- 守卫（23:42）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base9` 一致、`protected` 与 `base9` 一致；循环脚本与 r9 返回时逐字节相同（sha256 `da9f57a2…`），解析器定稿 sha256 `ecad7872…`。
- 主会话核验定稿（23:43）：
  - 四个测试文件 129 / 240 / 121 / 9，四文件反序合跑 499 passed；`bash -n`、`git diff --check` 通过。
  - 28 项绕过探针全部通过；“正文第一行是更深的标题”的卡现在解析为状态未知、字段缺失、不可领取，与写入路径一致。
  - 真实池只读审计：`migrate` 仍是 `346; write: 0; keep: 328; unresolved: 18`、点名 12 张；`claim` 仍是 `UPSTREAM-1208-003`；`dry-run` 阻断问题与元数据诊断两节为空、缺字段只有 E-001 ~ E-004；逐字节重建一致、点名前后一致；`pool_audit.py`（HEAD 旧池 + 旧解析器 对 工作树 + 定稿解析器）`PROBLEMS: none`，done 集合 314 = 314，字段分布 done 314 false、in_progress 1 false + 1 true、proposed 14、ready 3 false、unknown 4。
- 变异第 4 轮（定稿代码、定稿测试文件）：清单 `mutations_r4.py`（解析器 55 个：开头列表规则、定位锚定、`auto_release` 精确值、dry-run 四节、门禁字样 12 个逐词删除、migrate 的拒绝与点名、原子写、`write-status`、第 1 轮点名的解析器守卫）与 `mutations_r4_shell.py`（循环脚本 35 个：第 3c 轮的 33 个加两处档案追加）。结果见 `mutation-round4-*.txt`。
- 变异第 4 轮结果（00:03–00:20）：90 个里 86 个变红，4 个存活。`L9`、`L14` 等价（同前）。另两个不是等价的，指向同一条用例写得不严：`F04`（release 翻转的定位正则去掉冒号前的 `\s*`）与 `F05`（migrate 插行的定位正则同样改动）——`test_space_before_colon_parsed_and_writable` 里那张卡本来就带字段，migrate 的断言是空转的，release 的翻转路径则根本没有用例。
- 实现工 r11 返回（00:25，自述完成，只改 `tests/test_auto009_resolver_hardening.py`）：把那条用例拆成三条（解析与 write-status 整行断言；不带字段的 `### M :` 卡上 `migrate --apply` 逐字节等于预期；`### CHILD :` 被 `release` 翻转、状态行整行等于 ready）。它自述两个变异各自变红。
- 守卫（00:24）：HEAD `01c0a87`、暂存区为空、`git status` 与 `base10` 一致、`protected` 与 `base10` 一致；解析器与循环脚本的 sha256 自 r10 起未变（`ecad7872…`、`da9f57a2…`）。
- 主会话核验定稿（00:25）：四个测试文件 129 / 240 / 123 / 9，四文件反序合跑 501 passed；`bash -n`、`git diff --check` 通过；28 项绕过探针全过。
- 变异复验与补充（00:26–00:33，`mutations_r4b.py`）：`F04`、`F05` 复验都变红；补充 16 个（标题跳过、漂移条件取反、`auto_release` 诊断、解析器的冒号口径、release 翻转的状态判断、release 与 migrate 的漂移检查、两处档案追加的文字、人工持有的候选被释放、释放依据的闭包校验、claim 的阻断、done 单独满足依赖、true 与缺失字段仍可领取）里 15 个变红，1 个存活且等价（`_flip_status_to_ready` 翻转前对当前状态再判一次——候选筛选已经保证只有 blocked-auto 卡会走到翻转）。
- 变异终局（修复轮 2 的定稿代码）：106 个变异体，103 个变红，3 个经主会话核对为等价。

## 16. 独立复审派发（第 3 轮，2026-12-10 00:35）

- 派发前快照：HEAD `01c0a87`、暂存区为空；`protected` 25 行（与 `base10` 一致）；`git status` 与修复轮 2 开始时相比只多了本轮的两份报告与本档案；`scope` 范围指纹 `4121b21322ea7d5ea6cfd65957be9651d8e2b5785a2b82dfe7d8db3b349631cd`，覆盖同样的 10 个路径。`reports` 表没有 running 行，没有残留的测试、变异或循环脚本进程。
- 派发说明：`reviewer-brief-r3.md`（铁律；10 个路径；第 2 轮 12 条发现的处置索引；必做的七类检查；逐字节重建的命令；16 条未决与保留项；报告格式）。
- 续用同一位复审员（它保留自己前两轮的报告与探针）。规则给的两轮修复名额已用完：这一轮仍有阻断级发现就标 `NEEDS_HUMAN`、停整批。
- 复审期间主会话不改这 10 个路径，也不跑测试。

## 17. 独立复审第 3 轮：FAIL（2026-12-10 01:09 返回）——两轮修复名额用完，标 NEEDS_HUMAN，停整批

- 守卫：HEAD `01c0a87`、暂存区为空、`git status` 与派发前一致（只多了本轮报告）、`protected` 未变、`scope` 指纹 `4121b213…` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出：`docs/reviews/AUTO-009-20261210-r3-independent-review.md`（sha256 `c4129c92…`）。`parse_independent_review.py` 判定 `FAIL P0=0 P1=1 P2=2 P3=5`，退出码 1。约 2487 万 token、72 次工具调用、34 分钟。
- 复审员自跑的门禁与我一致（129 / 240 / 123 / 9，正反序各 501）；仓库外副本 129 个变异（115 个变红，14 个存活：6 个等价，8 个不等价）；端到端重做前两轮的场景并新增三条；真实池只读审计与逐字节重建的结论与我一致，并确认“新规则对真实池零影响”成立（346 张卡里第 0 列的字段样子的行共 1283 行，全部落在各自开头那一段列表里）。
- 复审员更正了自己第 2 轮的一条建议级：“write-status 把旧状态尾巴拼回新状态”那个变异是等价的（状态正则的组 1 本来就覆盖到行尾，拼回去的是空串）。主会话据此加的整行断言无害，但它从来没有对应一个真缺陷。
- 复审员的两处“未覆盖”与事实有出入，记下备查：`bypass_probe.py` 在档案目录里（00:03 已存入）；“制表符缩进的续行会终止开头列表”说的是缺少用例——把缩进判断改成只认空格的变异能存活，现行代码对制表符的处理是对的（主会话的探针复现过：制表符缩进的续行被跳过，其后的字段照常识别）。
- 主会话逐条核对，三条阻断级都在临时文件上复现，全部认可，没有申辩：

| # | 级别 | 发现 | 主会话核对 | 状态 |
|---|---|---|---|---|
| 1 | P1 | 开头列表之外的字段行被静默忽略，其中三个方向是放行：卡末追加的 `human_gate：true`、段落之后补写的 `depends_on`、改写在后面的状态行都不生效，卡照常被领取。相对 HEAD 的回归只在依赖这一项（HEAD 的旧解析器把写在段落之后的依赖照常执行）；卡末追加门禁、改写在后面的状态行，旧解析器同样不认，属既有行为；相对上一轮候选则三项都退步（那时后写的字段会触发重复诊断） | 复现（01:2x，临时文件上 HEAD 与候选各跑一遍）：段落之后写 `depends_on`，HEAD 报 `skip (deps_not_satisfied:X)`，候选输出该卡、stderr 为空；卡末追加门禁、改状态，两边都输出该卡。认。这是主会话定的规则 v2 的设计缺陷：把开头列表之外的内容一律当示例丢弃，没有区分“真字段之后又补写了字段”。更正：本格原先写“HEAD 会把后写的门禁当成重复字段而拒绝”，是把复审员“相对第 2 轮规则”的说法错记成了 HEAD 的行为，没有实测就写了；现以实测为准 | 未修，名额用完 |
| 2 | P2 | 缩进的围栏或 HTML 块的开头行被当作缩进行跳过，其后顶格的示例行被当成字段（13 种写法） | 复现。认。主会话原先按 CommonMark 判断顶格行是同级列表项，对机器权限解析来说太宽 | 未修 |
| 3 | P2 | release 翻转与 migrate 插行的行首锚定没有用例 | 认。主会话第 4 轮的变异清单对这两处只列了冒号口径，漏了锚定 | 未修（补两条用例即可） |
| 4 | P3 | 原子写只在替换失败时清理临时文件；写入或 fsync 失败会留下 `TASKS.md.tmp-auto009`，`.gitignore` 没忽略它，循环脚本的工作树检查会因此拒绝下一轮启动 | 认。主会话在核验 r9 时考虑过并判断为无害，漏了“残留会让循环脚本拒绝启动”这一层 | 未修 |
| 5 | P3 | 四处守卫没有用例：两处档案追加的 `|| exit 1`、原子写的 flush、缩进判断里的制表符 | 认（缺用例） | 未修 |
| 6 | P3 | “字段行只认开头列表”只管四个字段：优先级与验证命令仍用正则扫整张卡，代码块里的示例能让卡排到最前、循环脚本会照着执行示例里的命令；协议文档没说清；文档说“释放路径写状态经 write-status”也不准（释放的翻转由 release 子命令完成） | 认。优先级与验证命令的扫法与 HEAD 的旧 picker 相同，属既有行为 | 未修 |
| 7 | P3 | 两种畸形标题下解析与写入不一致（`###` 单独一行再写 ID；定位正则里的空白跨行） | 认。极罕见，失败方向 | 未修 |
| 8 | P3 | `tests/test_auto009_human_gate.py` 第 169 行有一处行尾空白（未跟踪文件，`git diff --check` 不报） | 认 | 未修（暂存前修掉） |

- 停工处置（01:10，主会话）：
  - 用解析器的 `write-status` 把 AUTO-009 写成 `blocked-human — NEEDS_HUMAN…`，字段原行改成 `true`；在卡里加一条“修复轮 4 记录”说明经过与剩余问题。写入后解析器读得干净（blocked_human、字段 true、无诊断），`claim` 仍是 `UPSTREAM-1208-003`，`dry-run` 阻断问题与元数据诊断两节为空。
  - 候选改动全部留在工作树，未暂存、未提交代码：解析器、循环脚本、四个测试文件、三份协议文档、迁移后的 `docs/TASKS.md`。**不要清理、不要 stash**——它们是下一轮（若孟再批）的起点；真实池迁移（326 行 `human_gate`）也只在其中。
  - 停整批：`UPSTREAM-1208-003`、`004`、`005` 与 DeepSeek 配置都没有开始。
  - 入库（仅文档）：三份复审报告、本运行档案、`docs/DEVLOG.md`，以及 `docs/TASKS.md` 里 AUTO-009 这一张卡的状态（卡外 327 行字段与两处旧前缀规范化属于候选，不入库）。做法与 UPSTREAM-1208-002 标 NEEDS_HUMAN 时的 `70bffa9` 相同，不 push。
- 如果孟再批一轮，主会话建议的修法（尚未实施，供参考）：
  1. 开头列表之外的字段样子的顶层行记诊断（例如 `stray_field_line`），卡片按元数据非法处理，不再静默忽略；真实池零命中（1283 行字段全在开头列表里）。
  2. 缩进行若是围栏、HTML 块或注释的开头，终止开头列表。
  3. 补用例：release 翻转与 migrate 插行的行首锚定；两处档案追加的 `|| exit 1`；原子写的 flush；制表符缩进。
  4. 原子写在写入与 fsync 失败时也清理临时文件；`.gitignore` 加上 `*.tmp-auto009`。
  5. 文档说清“只认开头列表”只管四个字段，优先级与验证命令仍扫整张卡（或一并收进开头列表——需孟定，属范围扩大）；改掉“释放路径写状态经 write-status”的说法。
  6. 修掉那一处行尾空白；定位正则里的空白不许跨行（`[ \t]` 代替 `\s`），消除两种畸形标题下的不一致。
