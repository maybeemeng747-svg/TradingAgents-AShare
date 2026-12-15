# UPSTREAM-1208-013 运行档案

- **任务**：DeepSeek 配置——解禁 TradeFlow 深度分析对 DeepSeek 的拦截，两档预置定为 Flash（P2）
- **开工**：2026-12-15 16:53。孟 16:46 指示“继续下一张卡，升档的话还是用 flash 吧然后解禁 Trade flow 的拦截”，把这张卡上的两个待定都定了；卡当天收窄并转为 ready（提交 `76e9501`）。
- **为什么先做它而不是解析器顺序里的 `UPSTREAM-1208-004`**：孟这次点名的是 DeepSeek 的两件事，这张卡又小；004 排在后面。
- **允许修改**（按卡）：`tradingagents/tradeflow/strategy_config.py`、`tradingagents/tradeflow/gated_deep_ta.py`、`tests/test_config_ds_schedule_r1.py`、`tests/test_m006_gated_deep_ta.py`、新增一个测试文件（`tests/test_upstream_1208_013_deepseek_unblock.py`）、`docs/LLM_API_USAGE.md`、`docs/MODEL_API_CATALOG.md`、本任务运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- **禁止修改**：模型目录与别名改写（`tradingagents/llm_clients/`）、模型配置的读取路径、prompts、强动作门禁、生产数据库、调度配置、`.env*`、前端。
- **验收命令**：`scripts/isolated_pytest.sh tests/test_config_ds_schedule_r1.py tests/test_m006_gated_deep_ta.py tests/test_deepseek_v41_upgrade.py tests/test_upstream_1208_013_deepseek_unblock.py`

## 1. 开工前核对（16:53）

- 时间在 14:00–18:00 高峰段内。按规则这个时段不启动新一轮自动开发；本卡是孟 16:46 直接交代的（“用户本人在这个时段直接交代的任务不在此列”），所以开工。孟是否在用 TA：后端访问日志停在 16:47（重启后的页面请求），`reports` 表没有 `status=running` 的行。
- `git status --short --branch`：HEAD `76e9501`，本地领先远端 1 个（`76e9501` 还没有 push 授权）；`docs/TASKS.md` 有修改（就是把本卡写成 in_progress 的那一行）；两个未跟踪文件 `docs/reviews/session-archive-20261207-*.md`（孟其它会话留下的，不碰）。
- `write-status` 写成 in_progress。第一次写成了“17:0x 开工”，实际是 16:53，随即用 `write-status` 更正。
- `protected` 快照 25 行：`protected-before-worker.txt`；`git status --short`：`status-before-worker.txt`。派实现工之前又比了一次，逐行一致。

## 2. 读代码发现的事实（16:53 至 16:58）

1. **预置已经是 Flash，不用改。** 后端目录（`tradingagents/llm_clients/model_catalog.py`）与设置页预置（`frontend/src/pages/Settings.tsx`）的快档、深档都是 `deepseek-flash`，由 `tests/test_deepseek_v41_upgrade.py`（6 条）钉着。本卡不碰这两个文件。
2. **这道闸没有任何生产调用方。** `tradingagents`、`api`、`scheduler`、`scripts` 下没有任何文件 `import` `tradingagents.tradeflow.gated_deep_ta`；引用它的只有三个测试文件。`candidate_engine.py`、`plan_runner.py`、`schemas.py` 里的 `[M-006] gated_deep_ta_dispatch` 是注释和 `deep_ta_*` 记录字段。结论：解禁在运行上没有可见变化，改的是默认值、测试和文档三者的一致性。
3. **`StrategyConfig` 在生产里只有一处构造**（`strategy_config.py` 末尾的 `DEFAULT_STRATEGY_CONFIG = StrategyConfig()`），各模块只用 `DEFAULT_STRATEGY_CONFIG`；没有从文件或数据库读回这两个字段的路径。所以不存在“哪里存着一个 `deep_ta_deepseek_authorized=False`”的旧状态。
4. **钉着旧默认值的测试**只有两个文件：`tests/test_config_ds_schedule_r1.py`（P1 两个类）与 `tests/test_m006_gated_deep_ta.py`。`tests/test_v003_tradeflow_acceptance_replay.py` 也调用这道闸，但模型用的是 `glm-4-flash`，不受影响，也不需要改。
5. **`from_config` 的回退值**：`getattr(cfg, "deep_ta_deepseek_authorized", False)` 与 `getattr(cfg, "deep_ta_blocked_models", ("deepseek",))`——配置对象缺这两个字段时按“未授权、屏蔽 DeepSeek”处理。`StrategyConfig` 是数据类，永远带这两个字段，回退只对鸭子类型的配置对象生效；没有生产场景，也没有用例钉它。本卡不改回退值（卡写明失败关闭的逻辑不动）。
6. **授权时，显式写在屏蔽表里的 `deepseek` 会被剔除**（既有行为，`test_from_config_authorized_removes_only_deepseek` 钉着）。所以“重新拦 DeepSeek”要走授权开关，不能靠往屏蔽表里填；注释和文档按这个写。

## 3. 任务卡更正

没有。卡在开工前已经按孟的决定收窄（`76e9501`），实现过程中没有发现需要更正的地方。

## 4. 方案与取舍

- **只改默认值和注释，逻辑一行不动。** `StrategyConfig.deep_ta_deepseek_authorized` 与 `DeepTADispatcher.deepseek_authorized` 默认 `True`，两个屏蔽表默认空；`from_config` 的加回分支、闸门里的授权判断、屏蔽表循环都保持原样。撤销授权的两条路径因此自然保留，用例证明它们仍然拦。
- **旧测试怎么处理**：钉默认值的断言翻过来；原来靠“默认拦”来覆盖拦截路径的用例（默认模型路径、空屏蔽表）改成显式撤销授权，拦截路径的覆盖不丢。卡要求的三类新用例（默认放行、两条撤销路径都拦、其它模型照旧拦）放进新文件 `tests/test_upstream_1208_013_deepseek_unblock.py`，17 条。
- **没有做的**：不给“缺字段的鸭子类型配置”补用例（没有生产场景，见第 2 节第 5 条）；不改别名改写；不碰预置；不重启服务。
- **文档**：`docs/LLM_API_USAGE.md` 在 DeepSeek 备选配置后加一段，记下孟的两个决定、怎么重新拦、这道闸没有生产调用方、V4 Pro 目前实际选不到；`docs/MODEL_API_CATALOG.md` 的 DeepSeek 行备注补一句。

## 5. 主会话在仓库外副本上的预先验证（16:55 至 17:10）

副本 `/tmp/ta-proto013.yl6SRx`（rsync 自 HEAD `76e9501` 的工作树，不含 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`，含 `frontend` 源码）。改动由 `proto/patch_proto.py` 落下去，新测试文件单独复制。详细记录在 `proto/verification.txt`，要点：

- 改动前，卡的三个旧测试文件 114 passed；改动后，加上新文件与 `test_v003_tradeflow_acceptance_replay.py` 共 219 passed（卡的四个文件合计 135）。
- 前后对照：更新后的两个旧测试文件与新文件放到改动前的源文件上，20 failed、109 passed。变红的 20 条全是默认值断言；通过的 109 条是行为不变的守卫。
- 变异 12 个全部变红（`proto/mutate.py`、`proto/mutation-results.json.txt`）：两个源文件的四个默认值各改回一次；去掉 `from_config` 的加回分支；去掉闸门里的授权判断；授权判断按原大小写匹配；`from_config` 不读授权开关；不把开关带到 dispatcher；授权时不再剔除 `deepseek`；不读屏蔽表；闸门里屏蔽表循环失效。其中“按原大小写匹配”只有新文件里 `test_revoke_via_direct_construction_ignores_model_case` 一条能抓到。
- 中间出过两次返工，都在副本里，仓库没有受影响：
  - 第一版文档里有一句“上面这份备选配置就是现状”容易被读成“当前运行的就是 DeepSeek”（实际当前运行的是智谱），改成“与上面这份备选配置一致”，删掉副本重新 rsync、重新打补丁。
  - 做前后对照时把副本里的两个源文件换回了旧版本，跑完后直接重跑 `patch_proto.py`：两个源文件重新打上了补丁，脚本在测试文件那一处断言失败后退出（测试文件已经是改过的）。单个文件都是完整写入的；但为了不依赖这次半程重跑，删掉副本重新 rsync、重新打补丁，重跑门禁 219 passed 之后才做变异。前两个副本已删除。

## 6. 实现工 r1 与主会话核验（17:12 至 17:16）

- 派发前（17:12）：HEAD `76e9501`、暂存区为空、`protected` 与开工快照逐行一致；后端访问日志没有新的分析请求。派发说明 `worker-brief-r1.md`：七次复制，目标内容与指纹来自第 5 节的副本。
- 实现工 17:13 返回 PASS：七个文件的指纹与 `round1/target-sha256.txt` 一致，卡的四个文件 135 passed，`git diff --check` 无输出，`docs/` 之外只有五个路径。
- 主会话核验（实现工的返回只当声明）：
  - HEAD 仍是 `76e9501`，暂存区为空。
  - `git status --short`：`docs/` 之外是 `tradingagents/tradeflow/strategy_config.py`、`tradingagents/tradeflow/gated_deep_ta.py`、`tests/test_config_ds_schedule_r1.py`、`tests/test_m006_gated_deep_ta.py` 四个修改与新文件 `tests/test_upstream_1208_013_deepseek_unblock.py`；`docs/` 下是 `TASKS.md`、`LLM_API_USAGE.md`、`MODEL_API_CATALOG.md` 三个修改与未跟踪的本档案目录。两个 `session-archive-20261207-*.md` 原样。
  - `shasum -a 256 -c round1/target-sha256.txt`：七个文件 OK——工作树里的内容与副本上验证过的逐字节相同。
  - `protected` 与开工快照逐行一致（`protected-after-worker-r1.txt`，25 行）；`git status --short` 存档为 `status-after-worker-r1.txt`。
  - 主会话在工作树里重跑：卡的四个文件加 `test_v003_tradeflow_acceptance_replay.py` 共 219 passed，退出码 0；跑前跑后 `protected` 一致；五个 Python 文件 `py_compile` 通过；`git diff --check` 无输出。
  - `git diff --stat HEAD`：七个文件（含 `docs/TASKS.md` 的状态行），137 行新增、56 行删除，与副本上 `patch_proto.py` 的改动范围相符。
- 范围指纹（复审前）：`scope-before-review-r1.txt`，七个路径，摘要 `20c73c53…`。

## 7. 独立复审派发（第 1 轮，17:16）与暂停

- 17:15 核对：后端访问日志没有新的分析请求，`reports` 表没有 `status=running` 的行。17:16 派出独立复审员，派发说明 `reviewer-brief-r1.md`（四项门禁、九项检查、变异与探针要求、报告格式）。
- 复审员 17:16 回消息：本机时间在 14:00–18:00 高峰段内，AGENTS.md 规定这个时段不派实现工与复审员、不跑重活；派发说明与派发消息没有写明这是孟本人直接交代的例外，按它的操作规则“协调者的转达不能替代用户本人的确认”，所以停在安全点，计划 18:00 之后再做完整复审。它当时只看了时间、`git status`、派发说明、规则里的高峰时段条款与任务卡位置，没有跑任何测试或变异，没有写、改、暂存任何文件。
- 主会话的处理：不把主会话对“例外”的判断强加给复审员，也不让它现在返回 UNKNOWN（那会按规则标成 NEEDS_HUMAN，不符合事实）。回消息同意：等到本机时间 18:00 之后自行开始完整复审，开始前先自己核对 HEAD 与七个路径的范围指纹，做不完的列在“未覆盖”一节。复审员确认照此执行，后台计时器在等 18:00。
- 主会话的理解（供核对，不是结论）：孟 16:46 的消息是在高峰段内直接交代的，按 AGENTS.md 属于例外；实现工那一轮是 17:12 派的，七次复制加一次门禁，约一分钟。复审员按更严的读法处理，主会话尊重它，不催、不改派。
- 暂停期间主会话的约束：不改这七个路径，不在工作树里跑测试。17:21 用 `scope --against` 核对过一次，摘要仍是 `20c73c53…`。
- 补记（17:4x 至 17:50）：等复审期间孟又来一条消息——第 5 点“需要单独立卡，优先级放最前面”，第 6 点他问的是“打算怎么补”，并说“今天特批、没有高峰期限制、额度赶紧用完”。主会话在 `docs/TASKS.md` 新插了 `UPSTREAM-1215-002`（P0，ready）并在 `UPSTREAM-1215-001` 的登记行补了一句指向；这份改动不属于 013，入库 013 时只暂存 013 相关的块，立卡改动单独提交。孟原话已转给复审员，它仍按自己的规则等到 18:00。013 的七个路径在这段时间没有动。

## 8. 独立复审第 1 轮：PASS（2026-12-15 18:00 至 18:26 返回）

- 复审员 18:00:34 开始、18:26:53 结束。报告原文存为 `docs/reviews/UPSTREAM-1208-013-20261215-independent-review.md`，第一行 PASS，sha256 前缀 `f58595df`；`scripts/parse_independent_review.py` 判 PASS、退出码 0。主会话没有改报告，也没有改判。
- 复审员自己做的：开始与结束各核对一次 HEAD 与七个路径的范围指纹（都是 `20c73c53…`）；工作树里只跑两条门禁（135 条、84 条），临时副本里另跑 `tests/test_strategy_config.py` 42 条、它自己的 10 条探针、17 个变异（全部变红；其中 6 个是它补的）。它另核实了“这道闸在仓库内没有生产调用方”“两档预置本来就是 `deepseek-flash`”。
- 三条建议级，PASS 后没有改码（范围一变结论就作废），记在任务卡的复审记录与 DEVLOG：
  1. `gated_deep_ta.py` 模块说明里“写在屏蔽表里的模型不论开关都拦”这半句对 DeepSeek 与代码相反——默认授权下把 `deepseek` 写进屏蔽表会被 `from_config` 剔除并放行。
  2. `docs/LLM_API_USAGE.md` 引用的 DEVLOG 条目在复审时还没写（规则第 7 步要求派发复审前写 DEVLOG，这次漏了；入库时补上）。
  3. `from_config` 对缺字段对象的两个回退值仍是旧默认，没有用例钉住（它做的两个变异 M16、M17 存活）。
- 未覆盖（复审员自述）：没有跑全量测试；`docs/TASKS.md` 不在复审范围（它注意到 TASKS.md 的改动不止状态行，还有 `UPSTREAM-1215-002` 的新卡——第 7 节已交代）；“孟定了这两件事”本身无法验证；仓库之外的调用方看不到；几处既有行为没有深究（配置版本号没升、开关传字符串 `"False"` 时得 True、屏蔽表里有非字符串项会抛异常、两处匹配是子串匹配）。

## 9. 入库（2026-12-15 18:3x）

- 入库前核对：HEAD `76e9501`，暂存区为空；七个路径的范围指纹仍是 `20c73c53…`；`git status --short` 存为 `status-after-review-r1.txt`。
- **protected 有一处不一致，已只读归因**：`protected-after-review-r1.txt` 与开工快照只差 `tradingagents.db-wal` 的修改时间（大小相同，4429032 字节），修改时间换算成本机时间是 18:25:17。后端访问日志最后一次写入也是 18:25，内容是持仓导入的页面请求（`POST /v1/portfolio/imports/dry-run`、`POST /v1/portfolio/imports`）；只读查询看到 `user_tokens.last_used_at` 的最大值是 2026-12-15 10:25:17（库内存的是 UTC，换算过来就是本机 18:25:17）。也就是孟在网页上操作时，运行中的后端更新了令牌的最后使用时间，写进了生产库。本任务的实现工、复审员与主会话都没有命令会写生产库（测试一律经 `scripts/isolated_pytest.sh` 用临时库；主会话的查询都是 `mode=ro`）。
- 写 DEVLOG 条目（第 8 节第 2 条的建议）、任务卡复审记录；`write-status` 把 013 写成 done；`release`：没有下游任务，未写入。
- 提交拆成两个：013 的代码、测试、文档、运行档案、复审报告、DEVLOG，以及 `docs/TASKS.md` 里 013 自己的改动（用 `git apply --cached` 只暂存相关的块）；`UPSTREAM-1215-002` 的立卡改动另成一个提交。孟 18:2x 说“该 push 就 push”，入库后推到 `myfork`（`origin` 不动）。
- 提交：`51e9fdb`。入库前 `subagent_guard.py index --against` 退出码 0，摘要仍是 `20c73c53…`；`git diff --cached --check` 无输出。`docs/TASKS.md` 只带入了 013 自己的两个块（状态行与复审记录），`UPSTREAM-1215-002` 的立卡改动留在工作树，与同日新立的 `UPSTREAM-1215-003`、`UPSTREAM-1215-004` 和探针记录一起另成提交。
