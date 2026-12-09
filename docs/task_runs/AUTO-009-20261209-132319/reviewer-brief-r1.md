# AUTO-009 修复轮 4 —— 独立复审派发说明（第 1 轮）

你是本任务的独立复审员（只读、全新上下文）。你的任务是找失败，不是找批准。主会话和实现工的任何说明都不是证据；下面提到的“设计取舍”只是背景，是否成立由你自己核对。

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
- 变异验红：每个变异体先过 `ast.parse`（.py）或 `bash -n`（.sh）；语法错误导致的收集失败不算“变红”。原样模式必须存在且只替换一处。
- 不读取、不打印生产数据库；需要看任务池只读 `docs/TASKS.md`。

## 1. 复审范围（相对 HEAD `01c0a87` 的未提交改动）

| 路径 | 内容 |
|---|---|
| `scripts/task_dependency_resolver.py` | 整体重写：有界状态前缀、显式 `human_gate` 与元数据诊断、claim/release 共用闭包校验、释放协议、`migrate` 子命令 |
| `scripts/auto_dev_loop.sh` | 删除旧 picker 回退；`update_task_status` 同步写字段；release 抽函数、失败即停 |
| `tests/test_auto007_dependency_aware_claim.py` | 既有用例按新契约更新与翻转 |
| `tests/test_auto009_human_gate.py` | 新测试（解析矩阵、闭包、释放协议、migrate、真实写入方 tmp 仓库集成） |
| `docs/TASKS.md` | 真实池迁移：逐卡补 `human_gate`，另有三处人工逐卡处理 |
| `.zcode/commands/tasks.md`、`.zcode/rules/tradingagents-development.md`、`docs/ZCODE_HANDOFF.md` | 协议文档 |
| `docs/task_runs/AUTO-009-20261209-132319/` | 运行档案（背景与证据，不是被审代码）；内含实现规格 `worker-brief-r1.md` 与主会话的核验脚本 |

先读：`docs/TASKS.md` 里 `### AUTO-009:` 这张卡（实现要点 1–5 与「验收方式」）、`docs/DECISIONS.md` 的 ADR-008、运行档案 `task.md` 全文。

## 2. 必须自己做的事

1. **读完整 diff**：`git diff HEAD -- <上表路径>`（新文件用 `git status` / 直接读）。逐条对照任务卡「实现要点」与「验收方式」的每一个要点、ADR-008 的字段契约与释放协议。
2. **自己重跑门禁**（报告真实命令、退出码、计数）：
   - `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'`
   - `scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q -k 'TestShellIntegration'`
   - `scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q`
   - `bash -n scripts/auto_dev_loop.sh`；`git diff --check`
   - 两个测试文件各自单跑、反序跑一遍，看有没有顺序依赖。
3. **对抗绕过**（至少从实现者、操作者、风控/数据真实性三个视角）。重点找：任何能让“人工门禁未解除 / 元数据非法 / 未迁移 / 状态不明”的卡被领取、被自动释放、或被当成已完成依赖的路径；release 的部分写入、写入前漂移、依据豁免残留；解析器缺失时的回退；条件上下文里被忽略的 `set -e`；`human_gate` 的大小写、空白、全角、重复、嵌套、代码块内示例等取值绕过；状态前缀的边界（`doneish`、`done（…）`、`done已…`、裸 `blocked …`）；闭包校验对人工持有节点与冲突卡的处理是否与 ADR 一致；claim 与 release 是否真的对称。
4. **变异验红**：在仓库外副本对每个守卫、每个调用点、每行关键赋值做语法有效的变异，列出“变异 → 抓住它的用例名”；**没有被用例抓住的变异逐条列出**（把守卫改坏后测试仍全绿，按阻断级报告）。
5. **真实池迁移审计（只读）**：
   - `git diff HEAD -- docs/TASKS.md` 里新增的行是否只有 `human_gate` 行，加上运行档案第 7 节点名的三处人工处理（AUTO-009 领取、UPSTREAM-081-005 与 B-002-R1 前缀规范化、SCORE-006 补 true）；业务元数据（优先级、依赖、auto_release、标题）零变化；状态行原文除上述卡片外零变化。
   - 用 `git show HEAD:docs/TASKS.md` 的旧池跑旧解析器（`git show HEAD:scripts/task_dependency_resolver.py`）、用新池跑新解析器，比较每张卡的分类与 claim 输出：要求分类零翻转、可领取集合不变。
   - 新解析器 `migrate`（不带 `--apply`）对新池应无卡可写（幂等）；对旧池副本 `--apply` 的结果应与工作树里的 `docs/TASKS.md` 逐字节一致。
   - 新解析器 `dry-run` 的三节新内容（阻断问题 / 元数据诊断卡 / 缺字段卡）是否与真实池一致：预期未决只有 14 张 proposed 之外……以你自己核对为准；E-001 ~ E-004 四张无状态行的卡应列为缺字段且不可领取。
6. **文档与行为一致**：三份协议文档的每一句是否与实现一致。

## 3. 报告格式（机械解析，必须严格遵守）

- 第一行单独一个词：`PASS`、`FAIL` 或 `UNKNOWN`。
- 必须有三个小节标题，分别含「门禁」「发现」「未覆盖」四个字样之一（英文 `gates` / `findings` / `uncovered` 也可以），不少于 8 个非空行、不少于 400 个非空白字符。
- 每条发现单独一行、行首用 `- [P0]` / `- [P1]` / `- [P2]` / `- [P3]` 标级别。**除发现行外，任何行都不要出现方括号级别标签，也不要以 P0–P3 开头**（比如不要写“[P1]：0 条”或以“P0–P2 均未发现”开头的行——解析器会把它们计成发现，把 PASS 变成 FAIL）。提到任务优先级时写在句子中间。
- P0–P2 是阻断级：指会让门禁、claim/release、迁移、循环脚本在任何输入下产生错误结果、放行不该放行的卡、部分写入、或“把守卫改坏后测试仍全绿”的问题。拿不准就标出来并说明，不要替实现者圆。
- 每条发现给出可复现证据：文件与行号、最小复现（输入与实际输出 / 预期输出）、抓住它的用例名或“无用例”。
- 「未覆盖」一节如实写出你没时间或没法验证的内容。

## 4. 背景事实（仅供对照，不是证据；每一条都请你自己核对）

- 实现经过：实现工三段——13:24–13:40（因高峰期停工而中断，只重写了解析器，带回一处前缀边界缺陷）、19:00–19:10（补循环脚本与两个测试文件、修缺陷）、19:31–19:33（返工）。主会话每段之后都过了守卫、重跑了测试，并在仓库外副本做了两轮变异：第一轮 63 个、5 个存活，返工后第二轮 19 个全部被抓住（清单与结果在档案目录的 `mutation-round*`）。**这不替代你自己的变异验红。**
- 当前门禁：`tests/test_auto007_dependency_aware_claim.py -k 'not TestShellIntegration'` 123 passed；`-k 'TestShellIntegration'` 6 passed；`tests/test_auto009_human_gate.py` 235 passed。迁移前这三项分别是 90 passed、3 failed / 2 passed（夹具缺 guard 的预存问题）、文件不存在。
- 真实池迁移的事实：`docs/TASKS.md` 相对 HEAD 新增 332 行、删除 4 行。迁移前的三处人工处理在 `hand-edits-before-migration.patch`（AUTO-009 领取、UPSTREAM-081-005 与 B-002-R1 的旧前缀 `blocked —` 规范为 `blocked-human —`、SCORE-006 补 `human_gate：true`）；其余 326 行由 `task_dependency_resolver.py migrate --apply` 写入。你可以这样复核逐字节一致：

  ```bash
  T="$(mktemp -d)"; mkdir -p "$T/docs"
  git -C /Users/maybee/TradingAgents-AShare show HEAD:docs/TASKS.md > "$T/docs/TASKS.md"
  patch -p1 -s -d "$T" < /Users/maybee/TradingAgents-AShare/docs/task_runs/AUTO-009-20261209-132319/hand-edits-before-migration.patch
  /Users/maybee/TradingAgents-AShare/.venv/bin/python /Users/maybee/TradingAgents-AShare/scripts/task_dependency_resolver.py migrate --tasks-file "$T/docs/TASKS.md" --apply | tail -1
  cmp "$T/docs/TASKS.md" /Users/maybee/TradingAgents-AShare/docs/TASKS.md && echo IDENTICAL; rm -rf "$T"
  ```

- 主会话认定的未决与保留项（请核对它们是否被如实记录、有没有哪个其实该阻断）：
  1. E-001 ~ E-004 四张 2026-05 的卡没有状态行（标题写“✅ 已完成”），未补状态、未补字段，列为未决，不可领取、不可当已完成依赖；FUND-001（done）声明依赖 E-002。
  2. SCORE-006（in_progress）写 `human_gate：true`，依据是卡面“证据门禁”要用户指定交易日做真实回放、“三项未闭合前不标 done”；这是主会话的逐卡判断，用户尚未确认。
  3. 14 张 proposed 不写字段；提升为 ready 时必须显式写 false（协议文档有写）。
  4. 16 张 done 卡的状态说明带“人工复核 / NEEDS_HUMAN / 闭环”等字样，主会话逐条读过，判为历史记录，字段写 false、说明未改。
  5. `_is_dev_task` 的标题排除（标题含 done / ✓ 即不领取）保持原样；真实池零命中。
  6. 循环脚本 `recover_stale_lock` 里恢复 ready 的内联写入保持原样（只写 ready、不改字段）。
  7. `scripts/suggest_next_tasks.py` 的 done 口径漂移不在本卡允许修改清单内，未动。
  8. 写入协议在写 `blocked-human` 时会把已有的非法字段值（如 `True`）直接改成 `true`；迁移命令则对非法值不更正、列为未决。
  9. `dry-run` 命令在有阻断问题时退出码仍为 0，只在报告里列出；`claim` 与 `release` 遇阻断问题退出码 1。
  10. release 被拒时循环脚本仍提交已写入的 done 状态，然后以 `RELEASE_BLOCKED` 停止整批（不走 NEEDS_HUMAN 段）。
  11. ready 且缺字段的卡：`claim` 退出码 0、不领取、stderr 有 `skip (human_gate_missing)` 与一行 WARN 汇总；冲突、重复、非法值出现在相关闭包时才退出码 1。
