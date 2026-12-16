# UPSTREAM-1215-001 运行档案（UPSTREAM-1208-003 复审留下的用例缺口与已知边界补修）

## 1. 领卡（2026-12-17 03:52）

- 授权：孟 2026-12-15 指示“可以补卡”（主会话根据 UPSTREAM-1208-003 第 2 轮复审报告立卡）；孟 2026-12-16 19:1x 说“……然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”UPSTREAM-1215-005 入库（`1980633`、`3fab0f9`）之后领这张。全程在 14:00–18:00 之外；不 push。
- `write-status` 记为 `in_progress — 2026-12-17 03:52 领卡（孟让连续领卡到 12-17 09:00；越过 pick order，直接 write-status）`（先在临时副本上试跑，只改这一行）。没有用 `claim --run-dir`：它只按 pick order 选卡，会选到 `DATA-015-R1`；本卡是 ready、无依赖，直接记状态（换序的说明在 `DATA-015-R1` 的登记里）。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `3fab0f9`。

## 2. 改了什么（只补用例，不改行为；主会话，仓库外副本 `/tmp/ta-proto1215-001e.3amF0M（领卡前在 HEAD 3fab0f9 的干净副本上重做一遍：gate-copy-e.txt；更早的验证在 /tmp/ta-proto1215-001d.usguIc，输出是 gate-copy-d.txt 与 mutation-d.txt）`；主会话的自述，不是证据）

1. **共识断言有区分力了**（`tests/test_upstream_1208_003_llm_resilience.py` 的 `test_truncated_empty_report_is_not_a_vote_for_the_research_manager`）：另外六份报告原来都是无 VERDICT 的“正文”，全算中性，多一张中性票不改变结果（而且其中的 `macro_report` 根本不在研究总监的 `_ANALYST_MAP` 里）。现在改成三份偏多、两份偏空、一份中性——这是一个共识（偏多 3、偏空 2、中性 1，差距 2）；再多一张中性票就成 3 比 2，差距不够，共识块消失。所以“空报告被跳过时的共识块 == 没有这份报告的共识块”这条等式只在空报告确实被跳过时成立。用例里加了两句前置断言把这两种情形钉住。为了凑成真正的六份，把不在 `_ANALYST_MAP` 里的 `macro_report` 换成了在表里的 `game_theory_report`（`_ANALYST_MAP` 共七项：market、sentiment、news、fundamentals、smart_money、volume_price、game_theory）。
2. **信号量首次创建的并发用例**（新文件 `TestAsyncSemaphoreFirstUse` 一条、`TestThreadSemaphoreFirstUse` 两条——卡面写的是“两个信号量”）：异步侧——四个线程各起一个事件循环，在循环里经执行器同时首次调用 `_get_async_semaphore()`；线程侧——四个线程同时首次调用 `get_semaphore()`（它经 `configure_semaphore` 建对象，同一把锁）；两侧同时——三个线程建线程信号量、一个线程的事件循环建异步信号量，断言各只建一个、各自拿到同一个、线程信号量的上限是 4（能连续拿四次、第五次要等）、`_max_concurrent` 是 4。把 `Semaphore` 换成构造前睡 0.2 秒的替身拉大“判断是否为 None”与写回之间的窗口；替身只换给 `rate_limiter` 看的那一份命名空间（`rl.threading`、`rl.asyncio` 换成属性相同的替身），不去改 `threading.Semaphore` 或 `asyncio.Semaphore` 本身——第一版直接改了 `threading.Semaphore`，异步那边的库自己也会建信号量，被替身记了进去，用例稳定地红。断言：没有死锁（线程都在 30 秒内结束）、只创建了一个对象、四个线程拿到的是同一个、也就是模块里那一个、上限是环境变量给的 4。
3. **分块列表正文**（`TestTruncatedBlockContent`，两条）：`invoke` 收到 `content` 是内容块数组、`finish_reason=length` 的回答——正文原样、不标注、日志写“未在正文标注（正文为空或不是纯文本）”；一条用替身消息，一条走真实库加假传输（库里构造消息时会自己打一条 Pydantic 序列化警告，用例把它收进 `pytest.warns`）。
4. **只有空白、标点或 VERDICT 注释的截断**（`TestTruncatedBareText`，三种）：都追加标注；`extract_verdict` 的结果带不带标注相同（中性、中性、偏多）；研究总监的共识块带不带标注是同一段文字，而且与“没有这份报告”时不同——它们仍然算一票。
5. **走真实库的三个边界**（`TestRealLibraryTimeoutsAndBodies`，八个用例、五个函数——超时那一条按四种超时参数化；主会话的草稿里原先写“六条”，派复审前按 AST 数了一遍改准）：`ReadTimeout`、`WriteTimeout`、`PoolTimeout`、`ConnectTimeout` 出现在首个分片之前各重试一次后拿到答案；连续两次超时在重试一次后抛出；流中途的 SSE error 事件原样抛 `openai.APIError`、不重试（首条就是 error 事件同样如此）；空响应体原样抛 `ValueError: No generation chunks were returned`、不重试、不打 `[LLM Interruption]`。客户端都按 `OpenAIClient.get_llm()` 的生产参数构造（复用 1208-003 那个测试文件里的 `_llm_with` 与 `_FakeProvider.LLM_KWARGS`，那边有一条用例核对它与生产客户端一致）。
- 三条已知边界只写进 DEVLOG，没有改行为。

## 3. 原型验证（`proto/`；主会话的自述，不是证据）

- 卡的门禁 `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_upstream_1215_001_llm_resilience_followup.py`：改动前两个文件 `144 passed`，改动后三个文件 `160 passed`（新文件 16 条）——`proto/gate-copy-d.txt`（HEAD `b3d3e12` 加候选），领卡前在 HEAD `3fab0f9` 的干净副本上又得一遍（`proto/gate-copy-e.txt`）。两个并发用例类各单独连跑 20 次（每次一个进程）全过，记在 `proto/gate-copy-d.txt`。`proto/gate-copy-r1.txt` 是更早的一轮：当时新文件 14 条、三个文件 `158 passed`，里面留着分块用例那条 Pydantic 警告的原文（本节原先把 160 与 20 次连跑都记在它名下，第 1 轮复审指出引用错位，入库时改准）。
- 变异（`proto/mutate_r1.py.txt` 的变异表是 10 项），10 个全部变红，输出在 `proto/mutation-d.txt`（HEAD `b3d3e12` 加候选）；`proto/mutation-r1.txt` 是更早的一轮，只有 M01 至 M08（线程侧两个是后来加的；本节原先说 10 个都在那份输出里，第 1 轮复审指出归档的输出与归档的脚本对不上，入库时改准）。领卡时没有在 HEAD `3fab0f9` 上重跑变异——这中间入库的提交没有碰相关的文件（见第 4 节）。
  - 标注漏进空答案（`astream` 的 `if has_text` 改成恒真）→ 本卡改的那条用例红；把这条用例里的 `assert report == ""` 删掉，它仍然红（共识断言抓住）；把共识断言删掉，它仍然红（`assert report == ""` 抓住）。
  - 异步信号量：去掉锁 → 并发用例红；去掉写回 → 并发用例红（另外四条既有用例也红）；去掉锁内的二次判断 → 并发用例红。
  - 线程信号量（`configure_semaphore`）：去掉锁 → 线程侧两条并发用例红；去掉锁内的二次判断 → 线程侧两条并发用例红（另有一条既有用例也红）。
  - `invoke` 把分块列表也标注 → 两条分块用例红。
  - `astream` 不把空白算作已写出正文 → 空白那条用例红。
- 目标文件：`round1/`（改过的旧测试文件与新测试文件，指纹见 `round1/target-sha256.txt`），由 `proto/patch_proto_r1.py.txt` 对 HEAD 的文件得到。

## 4. 领卡前的复验、实现工落地与守卫（主会话，2026-12-17 03:52 至 03:56）

- 领卡前的复验（`proto/gate-copy-e.txt`）：在 HEAD `3fab0f9` 的干净副本 `/tmp/ta-proto1215-001e.3amF0M` 上，先在没打补丁的两个文件上跑卡的门禁 `144 passed`，打补丁后三个文件 `160 passed`、新文件单独 `16 passed`；补丁后的两个文件指纹与 `round1/target-sha256.txt` 相同。相对第 3 节那次验证（HEAD `b3d3e12`），这中间入库的提交没有碰这两个测试文件、`tradingagents/llm_clients/` 与 `tests/conftest.py`（`git diff --stat b3d3e12 HEAD -- …` 为空）。两个并发用例类各连跑 20 次只在第 3 节那次做过（文件指纹相同）。
- 实现工（`flash-worker`，沿用同一个子代理）按 `worker-brief-r1.md` 做了两次 `cp`（03:53 至 03:54）：整体替换旧测试文件、新建测试文件。返回第一行 PASS，自称指纹与清单一致、门禁 `160 passed`。它的返回是待核验声明，下面是主会话自己核对的结果。
- 守卫（03:54）：HEAD 仍是 `3fab0f9`；暂存区 0 个文件；两个文件指纹与 `round1/target-sha256.txt` 逐行一致；`protected` 输出与 `protected-before-worker-r1.txt` 相同（`protected-after-worker-r1.txt`）；`git status` 相对领卡时只多 ` M tests/test_upstream_1208_003_llm_resilience.py` 与 `?? tests/test_upstream_1215_001_llm_resilience_followup.py`（`status-after-worker-r1.txt`）。实现工为了跨命令记住临时目录的路径，把路径记在了 `/tmp/ta001_w.txt`（`/tmp` 根目录下的一个文件）；它自称已删，主会话 03:54 核对确实不在了。
- 工作树门禁（03:55）：`scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_upstream_1215_001_llm_resilience_followup.py -q --no-header -p no:cacheprovider` 退出码 0，末行 `160 passed in 37.90s`（`gate-worktree-r1.txt`）。`git diff --check` 无输出。
- 读 diff：旧文件只有那一处改动——`others` 的六个键里 `macro_report` 换成 `game_theory_report`，三份偏多、两份偏空、一份中性，加两句前置断言与 `[UPSTREAM-1215-001]` 注释；`_ANALYST_MAP`（`tradingagents/agents/managers/research_manager.py` 第 26 至 34 行）共七项，`macro_report` 不在其中、`game_theory_report` 在。
- 按 AST 数新文件：五个类、11 个测试函数，参数化后 16 个用例（走真实库 8、异步侧并发 1、线程侧并发 2、分块正文 2、裸文本 3）。第 2 节第 5 条原先写“六条”，派复审前改准。
- 范围指纹（`scope-before-review-r1.txt`，两个路径）：`DIGEST 6b7f8c21d7fe4f0dab6b91f34b6435a3332c76ffb96d610827c5036442575654`。派复审时后端没有已建立的连接。

## 5. 第 1 轮独立复审与入库（主会话）

- 报告 `docs/reviews/UPSTREAM-1215-001-20261217-r1-independent-review.md`（03:56 至 04:38），解析器原文 `PASS`（退出码 0），P0=0、P1=0、P2=0、P3=6。复审返回后主会话核对（04:38）：HEAD 仍是 `3fab0f9`、暂存区为空、两个文件的指纹与 `round1/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r1.txt`，DIGEST `6b7f8c21…`）、受保护文件相同（`protected-after-review-r1.txt`）、`git status` 只多了报告文件（`status-after-review-r1.txt`）；运行时 delta log 的清单指纹不变。
- 六条建议级，按规则没有改码（范围指纹一变结论就作废）：
  1. 并发用例的工作线程是非守护线程（新文件第 198、243 至 246、288 至 289 行）——被测代码真的死锁时“无死锁”断言让用例判失败，但进程退不出去，门禁表现为挂起而不是变红。复审员的探针：把 `_get_async_semaphore` 改成同一把锁拿两次，pytest 在第 123 秒打印断言失败，到第 615 秒进程还在。修法（复审员建议、没有实测）：让直接调用的线程成为守护线程且不经默认执行器。下次动这个文件时一并处理。
  2. 异步侧并发用例只断言模块变量 `_max_concurrent == 4`，没有断言异步信号量本身的许可数（把 `_get_async_semaphore` 改成写死默认上限，这条用例仍是绿的）；线程侧那条有连续拿四次、第五次拿不到的断言。下次动这个文件时一并处理。
  3. 第 2 节第 4 条那个现状（裸文本算一票）没有列进已知边界留给孟定——已作为第 (4) 条写进 DEVLOG。
  4. 第 3 节把“160 passed”与 20 次连跑错记在 `proto/gate-copy-r1.txt` 名下——已在原处改准。
  5. 第 3 节说 10 个变异都在 `proto/mutation-r1.txt`——已在原处改准。
  6. 派发说明四.8 说 UPSTREAM-1215-002、UPSTREAM-1215-003 的用例“都在这个旧文件里”，不成立（它们在 `tests/test_upstream_1215_002_truncated_plan_downgrade.py` 与 `tests/test_upstream_1215_003_stream_gap_flags.py`）。派发说明是历史记录，没有改；复审员改按那两个文件跑了回归。
- 复审员独立做的、与主会话结论一致或补足的：见卡的复审记录（门禁 `160 passed`，带断网插件与状态探针再跑一遍；改动前基线 `144 passed`；HEAD 版的共识断言没有区分力；17 个变异里 16 个变红、1 个是第 1 条的挂起探针；三条并发用例各单独连跑 20 次、同进程连跑 20 次、四种跨文件顺序各 3 次全过；11 个相关测试文件跑了 10 个；走真实库的探针确认重试来自 `astream_with_retry`）。
- 复审员补足的事实（DEVLOG 已改准）：已知边界第 (2) 条，库丢弃的是 `delta` 为 JSON null 的分片（`base.py:1125` 的判断是 `choice["delta"] is None`，`delta: {}` 不丢）；`delta null` 在启用了中断标注的地址上会被标成中断。复审员另指出两条只记不改、待孟定的现状（已写进 DEVLOG 第 (4)、(5) 条）。
- 未覆盖：没跑全量，`tests/test_hy008_half_year_e2e_acceptance.py` 没跑；分块用例里的 `pytest.warns(UserWarning, match="Pydantic serializer warnings")` 把用例耦合在库自己发的警告上，库升级后可能以 DID NOT WARN 变红（没能模拟）；并发用例只在本机中等负载下跑过；授权是主会话的转述；越过 pick order 复审员认为没有违规之处，是否可接受由孟定；没用 `claim --run-dir` 少掉的锁与运行目录记录要不要补，由孟定。
- 范围外的观察：`tests/test_price_intent_contract.py` 会对 `127.0.0.1:7897` 做 2 次 `getaddrinfo`（像是读到了本机的代理设置，归 TEST-HYGIENE-005 那一类）；`tests/test_llm_rate_limiter.py` 自己的 fixture 在每条用例后把 `_max_concurrent` 留成 3（既有行为）。
- 过程说明：复审员挂起探针的三次运行被它自己杀掉，留下的三个 `ta-isolated.*` 临时目录已删；它指出 `/tmp` 下还留着主会话的原型副本（`ta-proto1215-001b`、`c`、`d`、`e`），入库后主会话把这些副本删掉（都是本会话建的仓库外副本，`round1/` 与 `proto/` 已存档）。
- 入库：`write-status` 记为 done；`round1/` 的整文件副本去掉，只留指纹与说明（两个文件本身已入库）。
- 入库记录：提交 `c9db030`（本地，未 push；HEAD 比 `myfork/local/tradingagents-custom` 多 14 个提交）。暂存的两个测试文件与派复审前的范围指纹逐字节相同（`subagent_guard.py index` 对照 `scope-before-review-r1.txt`，输出在 `index-guard.txt`，DIGEST `6b7f8c21…`；其余 28 个暂存路径都是文档与运行档案）；`release` 无下游、未写入 TASKS.md；`task_dependency_resolver.py dry-run`（在临时副本上跑）无阻断问题。入库后只读核对：HEAD `c9db030`，`git show HEAD:` 的两个文件指纹与复审时相同，工作树里只剩两个别人留下的未跟踪文件（`status-after-landing.txt`）。只补用例，线上行为不变，后端与调度器不用重启。入库后主会话把本会话在 `/tmp` 下建的仓库外副本删掉了（`/tmp/ta-proto*` 共 32 个目录；复审员留下的 9 个 `ta-review-*` 与 12-15 的 11 个 `ta-isolated.*` 没有动，报孟）。