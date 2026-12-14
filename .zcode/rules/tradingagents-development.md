# TradingAgents-AShare Z Code 开发规则

## 工作区与真源

本规则仅在工作区根目录为 `/Users/maybee/TradingAgents-AShare` 时适用。

任务状态唯一真源：`docs/TASKS.md`。

开始任何任务前必须按顺序执行：

1. `git status --short --branch`
2. 若存在来源不明的修改，立即停止并输出 `NEEDS_HUMAN`；不要读取任务、测试、暂存、提交或清理现场。
3. 工作区干净时，依次读取：
   - `AGENTS.md`
   - `docs/project-overview.md`
   - `docs/TASKS.md`
   - `docs/DECISIONS.md`
   - `docs/DEVLOG.md`
4. 运行只读任务检查：
   - `.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`

没有 `ready` 任务时只汇报 `NO_READY_TASKS`，不得修改代码、任务状态或生成新任务。

## 任务状态与人工门禁

依据 `docs/DECISIONS.md` ADR-008。机器权限只来自两处：状态行的有界前缀（`ready` / `in_progress` / `blocked-auto` / `blocked-human` / `done` / `proposed`）和任务卡里的精确布尔字段 `- **human_gate**：true|false`。状态说明和标题里的文字不产生、也不解除机器权限。

字段行只认卡片开头那一段顶层列表：标题行之后，第 0 列的 `- **字段**：值` 是字段行；中间夹的空行、缩进的列表子项与续行跳过；遇到第 0 列的其它内容，或一行缩进的代码围栏、HTML、标题这类块的开头行，列表就结束。列表之外的一切都不是字段，卡体里的示例不能冒充显式字段。

开头列表里的规范字段行之外，“长得像字段”的行不会被静默忽略。长得像字段指：行首（缩进之后）是列表标记字符（`-`、`*`、`+` 或数字编号），加可选的粗体、字段名（`状态`、`status`、`depends_on`、`auto_release`、`human_gate`，不分大小写），后面是行尾、空白、冒号、逗号或括号；没加粗也算。这是定义的口径，正则目前比它窄（AUTO-009 在 2026-12-14 由用户特批放行时留下的已知残余）：只认星号粗体（`**字段**`）与不加粗两种写法，下划线粗体、三连星号、反引号、方括号、等号、分号、字段名前带标签、圆点做标记、行首零宽空格这些写法仍被静默忽略、不报诊断，所以写卡一律用规范写法。不以列表标记字符开头的行不算（`状态：见上文`、代码块里的 `status = …`），引用行与表格行里的写法也不算。长得像字段又不是规范字段行的行——夹在开头列表里的近似写法（如漏了粗体的 `- depends_on：X`）；或写在卡片段落里（到下一行顶格 `###`、`####` 或 `---` 之前）；或写在段落之后而这张卡不是 `done`；或字段名是 `human_gate`——都记诊断 `stray_field_line`，这张卡不可领取、不可释放、不可当作已完成的依赖，`claim` 与 `dry-run` 会点名。唯一的例外是 `done` 卡在段落之后（`####` 或 `---` 之后、下一张卡之前）保留的旧字段行：`状态`、`depends_on`、`auto_release` 只在 `dry-run` 与 `claim` 里提示，不让卡失效（真实任务池里有一批 done 卡带这种历史说明，2026-12-10 时是 6 张）。检查范围到下一张卡的标题行为止；第 0 列围栏里写成整卡样子的示例（`### ID: …`）仍会被当成一张卡，是既有行为。块的开头行是放宽认的：缩进续行里以 `<` 或 `#` 开头的普通文字也会终止开头列表，其后的字段行按上面的规则报诊断，把字段挪到它前面即可。反过来也要注意：带历史说明段落的 done 卡（段落里留着别的卡的字段行）一旦被重新置为 `ready` 或 `in_progress`，那些行会让它带上 `stray_field_line`：置为 `ready` 时 `claim` 以退出码 1 停住整批，置为 `in_progress` 时只打印一行非阻断的提示、退出码是 0（2026-12-14 实测）——重新启用之前先把段落里长得像字段的行改掉（比如挪到运行档案里，或改成不含列表标记与粗体字段名的叙述）。

这条规则只管上面四个权限字段。优先级与验证命令仍由正则扫整张卡（既有行为）：卡里没有优先级行时代码块里的示例能影响排序，反引号里的 `pytest …` 命令会被循环脚本照着执行，写示例时不要放这种命令。

- `human_gate：true` 表示人工门禁未解除：不能领取、不能自动释放、不能当作已完成的依赖。缺失、重复、非法值、与状态冲突（done+true、ready+true、blocked-human+false）都按不可用处理，不默认 false。`auto_release` 的值同样只认精确的小写 `true` / `false`，其它值按元数据非法处理。
- 主会话写状态时同步写字段：NEEDS_HUMAN 写 `blocked-human — NEEDS_HUMAN…` 并把字段设为 `true`；只有用户明确授权解除门禁才改回 `false`；测试与独立复审 PASS 后才写 `done`，且此时字段必须是 `false`。不得自行清除 `true`。
- 新卡：`proposed` 可以不写字段；提升为 `ready` 时必须显式写 `human_gate：false`。旧卡缺字段时只能只读展示，补字段走 `scripts/task_dependency_resolver.py migrate` 的逐卡审计，不手工批量补 false。
- `release --task-id X` 只接受已记录 `done` 且 `human_gate：false` 的 X；退出码非 0 就停止，按 NEEDS_HUMAN 汇报，不继续领取（这是 Z Code 会话里手动释放的规则；循环脚本里对应的是停止整批、结果记为 `RELEASE_BLOCKED`，同样不再领取）。claim 也会直接输出 `blocked-auto` + `auto_release：true` + `human_gate：false` 且依赖满足的卡。
- 循环脚本写状态统一经 `scripts/task_dependency_resolver.py write-status --task-id T --status "<状态文本>"`（领取时写 in_progress，收尾时写 done 或 blocked-human），它的 `update_task_status` 只是薄封装；释放时把下游卡翻回 ready 的是 `release` 子命令本身，不经过 write-status。写 `blocked-human` 时它把字段置为 `true`（已有字段行原行改写，没有就插在状态行下一行）；写其它状态时要求卡片已有且仅有一条 `human_gate：false`，否则退出码 1、文件不变。主会话手改状态行时遵守同一契约。例外：过期锁恢复（`recover_stale_lock`）仍是一处内联改写，只改状态行、不同步字段，是既有行为，另立卡处理。三条写入路径（release、migrate --apply、write-status）都先写同目录下的临时文件 `TASKS.md.tmp-auto009` 再原子替换，任何一步失败都会删掉临时文件、原文件不变；进程被强杀可能留下它，它会让循环脚本的工作树检查拒绝下一次启动，需要人工删除。
- `migrate` 的逐卡审计：没有字段的卡按有界前缀补（`done` / `ready` / `blocked-auto` 写 false，`blocked-human` 写 true），已有的合法字段一律不动。状态说明里带人工门禁字样的 `ready` / `blocked-auto` 卡只列未决、不写字段；`done` 卡照旧写 false，并在输出末尾点名，供人逐卡过目。字样表只用于拒绝写入和点名，不用于授予任何权限。

## 单任务执行

只处理任务卡明确允许的路径；任务卡未说明时采用最小修改范围。禁止顺手重构。

1. 记录 task id、任务标题、允许/禁止路径、依赖和验收命令。
2. 将本任务状态改为 `in_progress`，创建 `docs/task_runs/<TASK_ID>-<TIMESTAMP>/task.md`。
3. 使用第一性原理确认最小必要行为，把任务卡要点、允许/禁止路径、验收命令和实现思路写成派发说明。
4. 派发前只取两样基线存入运行档案：`protected` 红线路径快照 `scripts/subagent_guard.py protected`，`git status --short` 基线。
5. 派发 `flash-worker` 子代理实现代码与测试（见「模型分工」）。
6. 实现工返回后先过守卫，再做核验：`git rev-parse HEAD` 未变、`git diff --cached` 为空、`git status --short` 与基线相比新增改动只落在任务允许路径、`protected` 快照前后一致；然后主会话自己读完整 diff，用 `scripts/isolated_pytest.sh` 重跑任务指定测试、相关回归和 `git diff --check`。`protected` 不一致时先查清是不是常驻服务自身的写入（线上后端和调度器会写生产库的 WAL 和日志），查不清来源即停止为 `NEEDS_HUMAN`；其余任何一项不符也停止为 `NEEDS_HUMAN`。
7. 更新 `docs/DEVLOG.md` 和运行档案，记录真实命令、退出码、失败与未知项。
8. 派发独立复审：派发前取 `protected` 快照与 `scope` 指纹存档，派 `independent-reviewer` 子代理（GLM-5.4、全新上下文、只读）复审本任务 diff。复审员返回后同样先过守卫：HEAD、暂存区、`scope` 指纹任一项变了则结论作废、重派；`protected` 快照不一致时先查来源——测试或复审期间的写入属于红线事件，查不清来源即停止为 `NEEDS_HUMAN`，用户正常使用线上服务造成的生产库 WAL 写入不算。报告落盘用 `cp` 把 ZCode 记录的子代理输出文件原样复制到 `docs/reviews/<TASK_ID>-<YYYYMMDD>-independent-review.md`，不手工转写；然后用 `scripts/parse_independent_review.py` 判定。主会话逐条读发现并复核，但无权改判。
9. 判定与处置：
   - 解析器判 `PASS`：继续第 10 步。
   - 判 `FAIL`：修复后重新测试、重新派发复审，最多两轮；仍不通过则停止为 `NEEDS_HUMAN`。主会话认为某条 finding 不成立时，只能把理由发回复审员，由复审员给出新的报告；不能自行忽略，也不能据此提交。
   - 判 `UNKNOWN`（复审员给不出结论、门禁跑不了、超时、额度或配置失败）：不提交、不标 done、不释放下游。
   - 实现工返回 `PARTIAL`、`BLOCKED` 或 `FAILED`：属于实现问题就改写派发说明重派，最多两轮；属于需求、范围或规则问题就停止为 `NEEDS_HUMAN`。
10. 仅当测试通过且解析器判 `PASS`，才允许选择性暂存本任务文件、提交、标记 done，并运行依赖释放检查。暂存后用 `scripts/subagent_guard.py index --against <scope 快照> --allow-extra docs/TASKS.md docs/DEVLOG.md docs/reviews/<复审报告> <运行档案路径> -- <复审范围路径>` 核对：暂存内容与复审前一致，收口文档与本任务复审报告用 `--allow-extra` 显式豁免；出现 `UNREVIEWED_STAGED` 即停，查明后再继续。

## 模型分工

2026-12-07 起执行，依据智谱官方运营 2026-11-23 的模型搭配建议：5.4 规划与审查，5.3-Flash 执行。Codex 订阅停用期间按此分工；用户另有指示时以指示为准。

- 主会话（GLM-5.4）亲自做：`git status` 检查、领取任务、改 `docs/TASKS.md` 状态、创建和补全运行档案、更新 `docs/DEVLOG.md`、写派发说明、划定复审范围、核验子代理返回值、复核复审发现、决定是否标记 done，以及一切 git 暂存和提交。
- 交给 `flash-worker` 子代理做（GLM-5.3-Flash，可写）：任务范围内的实现、补测试、跑隔离回归。定义在 `.zcode/agents/flash-worker.md`。
- 独立复审交给 `independent-reviewer` 子代理（GLM-5.4，只读，全新上下文）。定义在 `.zcode/agents/independent-reviewer.md`。
- 两个子代理的返回值都是待核验输入。复审结论的唯一有效证据是复审报告原文加 `scripts/parse_independent_review.py` 的判定；主会话复核发现是为了决定怎么修，不是重新裁决。不得用主会话自审或 `flash-worker` 的自述替代独立复审。
- 两个子代理的禁令都只写在提示词里，工具层面拦不住：ZCode 对项目级子代理定义不提供只读权限模式，Bash 能写任意路径。所以每次派发前后都用 `scripts/subagent_guard.py` 做机械核对。这些核对只能发现 git 可见面和红线路径上的越界，不是工具级拦截。
- 结论绑定树状态：复审范围在派出后到提交前不得改动，范围指纹变了结论就作废。同一工作树同一时间只允许一个会改文件或运行测试的子代理；子代理运行期间主会话不改它范围内的文件、也不自己跑测试；复审期间不派实现工。理由：门禁结果取决于整棵树，范围指纹只覆盖手选路径。
- 返工直接点名同一个 `flash-worker` 子代理，保留上下文；复审重派可以续用同一个复审员（它只保留自己上一轮的报告，没有见过实现过程），但不得把实现工会话或主会话的推理过程交给它。
- 每次模型调用都会重发整段会话上下文。长测试输出这类大段原始内容，优先让子代理提取要点；任务 diff 和复审发现，主会话必须自己读全文。
- 如实记录同厂商局限：实现工是 GLM-5.3-Flash，复审员和主会话都是 GLM-5.4。复审员与实现者之间是模型版本不同加上下文隔离；复审员与写派发说明、定复审范围、决定 done 的主会话是同一个模型，只有上下文隔离。这不是厂商隔离。涉及持仓真源、生产数据真源或人工门禁的改动，用户可以另行要求异厂商复审。

## 连续模式

用户明确要求“连续开发”或执行 `/tasks run` 后：

- 每次只完成一个任务的完整闭环，再重新检查工作区和任务池。
- 当前任务 PASS 后才进入下一项；FAIL/UNKNOWN/NEEDS_HUMAN 立即停止整批。
- 不设置固定任务数量；由用户给定时间预算或可领取队列决定。
- 不自动调用 live LLM、真实股票深度分析或收费数据接口。
- 不自动 push。
- 自动开发避开高峰时段（用户 2026-12-11 定，全文见 `AGENTS.md`「自动开发避开高峰时段」）：每天本机时间 14:00–18:00 不启动新一轮、不派实现工与复审员、不跑全量测试或变异抽查，派发前先看当前时间；临近 14:00 在安全点停——不留半截写入，任务卡状态与运行档案写明停在哪——并汇报，预计会跨进 14:00 的长步骤不开始；18:00 之后接着做。用户本人在这个时段直接交代的任务不在此列。`scripts/auto_dev_loop.sh` 里没有时间闸。

## 安全边界

- 不读取、打印或提交 `.env`、API token、cookie、凭据文件。
- 不修改或提交 `tradingagents.db*`、`tradeflow.db*`、`eval_results/`、`logs/`。
- 不修改 `tradingagents/prompts/`，除非任务卡和用户明确批准。
- 不用 fixture 冒充真实数据，不把失败、未查询、权限不足或字段缺失写成数值 0。
- 不覆盖用户已有修改，不使用 destructive git 命令。
- Codex 订阅停用期间不运行 `codex review`，也不启动仍依赖它的 `scripts/auto_dev_loop.sh`。
- 测试一律用 `scripts/isolated_pytest.sh` 跑。它保证：空的 `KNOWLEDGE_ROOT` 与 `AUTO_DEV_KNOWLEDGE_ROOT`、`DATABASE_URL` 与 `TRADEFLOW_DB_PATH` 指向临时库、独立的 pytest basetemp 临时目录、关闭插件自动加载并清空 `PYTEST_ADDOPTS`、占位 LLM 密钥。不隔离的话，走真实 `create_report` 的测试会全量扫描真实的 `~/Documents/knowledge`，门禁耗时随知识库体积增长，结果也依赖仓库外内容。
- `tests/conftest.py` 另有默认隔离与硬拦截：测试进程里凡是解析到生产 `tradingagents.db` / `tradeflow.db` 的 `sqlite3.connect` 会抛 `TA_PYTEST_PROD_DB_GUARD` 异常使该用例失败；这属于红线事件——停、跑 `protected`、报告，不得绕过或改写用例去迁就。`api/main.py` 启动时仍会对仓库根 `tradeflow.db` 调一次 `init_db`，测试里由硬拦截拦下并被启动代码按既有 try/except 记为 skipped。
- 占位的只是 LLM 密钥；`api/main.py` 的 `load_dotenv()` 仍会把 `.env` 里其它凭据带进测试进程，测试不得调用那些接口。
- 不运行全量 `tests/`。2026-12-07 修复前的全量运行留下 25 个失败且没有绿色基线，旧用例当时会重写 `eval_results/` 下的日志、重新生成 `docs/` 下 4 份已跟踪的试用验收文档（这两类已随本次改动修复）；修复后仍有 22 个既有失败，套件也仍有下面列出的副作用。确需全量证据时，在临时副本里跑（2026-12-07 实证过的配方，命令原样）：

  ```bash
  SRC=/Users/maybee/TradingAgents-AShare; DST="$(mktemp -d /tmp/ta-suite-copy.XXXXXX)"
  rsync -a --exclude='.git' --exclude='.venv' --exclude='node_modules' --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' --exclude='.env' --exclude='.env.*' --exclude='logs' --exclude='var/db_backups' --exclude='__pycache__' --exclude='.opencode' --exclude='.codegraph' --exclude='.pytest_cache' "$SRC/" "$DST/"
  (cd "$DST" && PYTHON="$SRC/.venv/bin/python" scripts/isolated_pytest.sh tests/ -q --tb=line -p no:cacheprovider); rm -rf "$DST"
  ```

  要点：必须排除 `.env*`（凭据不外带）与 `*.db*`（生产库不外带）；必须显式传 `PYTHON`（副本里没有 `.venv`）；脚本以自身所在目录为仓库根，所以副本里没有生产库可写；跑完删除副本。已实证的副作用清单（2026-12-07 副本运行）：仍会在 `docs/tradeflow_reviews/` 重写 3 份复盘文档（内容与 HEAD 相同）、在 `tradingagents/portfolio/analysis/delta_log/` 写 3 个 JSON、重写 `.cache/knowledge_cache.json`（生产缓存带根目录校验，下次使用会自动重建）；副本里会多出 2 条 `test_auto005_db_hygiene_preflight` 失败（依赖副本里没有的东西），属已知噪音。
- 前端 dev server 常驻运行并热加载当前工作树，前端改动会立即出现在线上界面；后端和调度器在进程重启时加载当前工作树。
