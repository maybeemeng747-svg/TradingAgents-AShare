# 独立复审派发说明 r2 —— UPSTREAM-1208-005-R1（第 2 轮复审：第 1 轮 FAIL 后的返工）

第 2 轮复审。第 1 轮由另一位全新上下文的复审员做，报告 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md`，判 FAIL（P2=1、P3=6）。这一轮在 02:28 派出过一次，被 03:15 的机器重启打断、没有交回报告；现在是从头做，你是全新上下文。规则是复审 FAIL 后修复再审、最多两轮修复；这次送审的是用掉第 1 轮修复名额之后的候选。候选由主会话在仓库外副本上返工，实现工分两次原样落到工作树（第 2 轮候选，随后一次补正），主会话核验后才派出这一轮。

现在是本机时间 11:49（2026-12-21，周一，交易日白天），不在每天 14:00 到 18:00 的时段内。**14:00 起是高峰时段：不在副本里跑任何测试。**

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（其中有的会改文件）。

## 一、复审对象

相对 HEAD（`4b51f23`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`9abe5704…`）：相对 HEAD 56 增 13 减。相对第 1 轮候选（`54f22713…`）只改了一段注释的后两行（第 1 轮发现的最后一条），代码没动——那次改动就是 `proto/patch_r2.py.txt` 的全部内容。
- `tests/test_upstream_1208_005_em_throttle.py`（`55171ca3…`）：相对 HEAD 728 增 77 减；用例 204 条变 219 条。相对第 1 轮候选的逐行 diff 有两份：`round2/test-diff-vs-r1.txt`（第 1 轮候选 → 第 2 轮候选）、`round2/test-diff-r2b-vs-r2.txt`（第 2 轮候选 → 补正）。第 1 轮候选的字节留在 `proto/test_upstream_1208_005_em_throttle_r1.py.txt`，第 2 轮候选的在 `proto/test_upstream_1208_005_em_throttle_r2.py.txt`，补正后的就是工作树里的文件（与 `proto/test_upstream_1208_005_em_throttle_r2b.py.txt` 逐字节相同）。
- `tests/conftest.py`（`0ae4788c…`）：与第 1 轮候选相同。

三个文件的指纹见 `round2/target-sha256-r2b.txt`，范围指纹 `scope-before-review-r2.txt`（DIGEST `f94f142ba3bf1f9a20a210493c497fdda9544eb94ccb8a3e78877dce716de7d4`）。

文档：`docs/TASKS.md`（本卡的“优先级”“实现要点”“验收方式”“允许修改”“代码标注要求”与状态行；“实现要点”里读法那句在补正时加了一个例子）、`docs/DEVLOG.md`（本卡条目）、运行档案（`task.md` 第 1 至 9 节是主会话的自述，不是证据；`worker-brief-*.md`、`round1/worker-return-r1*.txt`、`round2/worker-return-r2*.txt` 是实现工的待核验声明；其余是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：其它任何源文件或测试文件、`api/`、`scheduler/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/interface.py` 等 `UPSTREAM-1208-005-R2` 动过的文件。

## 二、第 1 轮七条的返工，以及之后的一次补正（主会话的说法；请你在代码里核实）

1. **P2 在途上限的线上接线没有用例钉住**：`clock` 夹具与 `TestInFlight._install` 不再偷换模块级的 `_em_slots`，真实线程的在途用例跑在出厂信号量上；收集时记下 `MODULE_SLOTS`，新类 `TestTheShippedSlots` 非阻塞地把名额一个个取出来数，断言恰为 `_EM_MAX_IN_FLIGHT`（10），多试一次是为了让更大的容量显出来。
2. **P3 退避期间占名额没有用例**：`TestInFlight._recorded` 把一次 `_em_get` 写成事件序列（取名额、睡眠与时长、发送、还名额）；新用例 `test_the_slot_is_held_through_a_backoff`（429 后退避 0.5 秒、再排 0.8 秒的节流，名额从第一次问之前占到第二次答完）。
3. **P3 空转防护失效时挂死**：`_frozen` 的假睡眠与“等待本身失败时归还名额”那条用例的假睡眠（`_sleep_that_never_moves`）在 `_EM_MAX_STALLED_SLEEPS + 5` 次之后抛 `AssertionError`。
4. **P3 读法两处误报**：`visit` 认 `AsyncFunctionDef`；类型标注（参数、`AnnAssign`、返回值）与 `isinstance`/`issubclass` 的类参数里的属性不当作被点名的传输方法（`_names_a_class`）。
5. **P3 三种读不到的写法**：`WAYS` 加小写 `session`；`send` 只作为方法名认（`SESSION_WAY`），不做裸函数名；`getattr(requests, "get")` 不论当场调用还是先赋值再调都记（`_getattr_way`）。
6. **P3 文档数字**：DEVLOG 与 `task.md` 的数字改准（`task.md` 第 8 节有更正行）。
7. **P3 provider 注释**：那段注释改成写明依据（读调用方的代码，不是在真实服务上观察到的）与一旦不符的后果。只动注释。
8. **补正（r2b，主会话在第 2 轮候选落盘并重跑之后逐行自查出来的，不是复审发现；只动测试文件）**：
   - 文件头两句写准：进腾讯与巨潮两路的用例是两条，不是一条；真等待出厂时钟的用例是两条，不是一条。段落重排。
   - 三处顶层定义之间多出的一个空行删掉（`_getattr_way`、`_akshare_call`、`_function_source` 之前）。
   - 读法的一处不一致：按名字取传输层的方法时 `send` 原先读不到（`getattr(session, "send")(p)`、先赋值再调），而 `session.send(p)` 与 `partial(requests.send)` 读得到；第 2 轮候选还把 `getattr(requests, 'send')` 钉成了“不算请求”。现在 `_getattr_way` 也认 `SESSION_WAY`，那一条改列进 `SENDING`（先赋值再调）。
   - 一条如实登记：类型标注为 `requests.Session` 的参数经它调用（`def fetch(s: requests.Session, url: str): return s.get(url)`）读法读不到——第 2 轮候选把它钉在“不算请求”里，与同一处的说明（标注只点名类、不发请求）混在一起；现在从 `NOT_SENDING` 拿出来列进 `KNOWN_NOT_SEEN`（4 条变 5 条），自测是 `SENDING` 39 条、`NOT_SENDING` 23 条、`KNOWN_NOT_SEEN` 5 条。
9. **主会话知道、没有改的**：
   - `_frozen` 与 `_sleep_that_never_moves` 的上限数的是那条用例里睡眠的总次数，不是连续没动的次数；用 `_frozen` 的用例最多 1000 次。`_Clock` 与别处的假睡眠没有上限，只有时钟不动的几处加了。
   - 名字以 `session`、`opener`、`client` 结尾的东西一律当传输层——数据库会话、登录会话也叫 session；provider 里现在没有这样的名字，以后若有，改个名字就不拦。
   - 读法不据类型标注去认名字（上一条），也不认 `from requests import send`。

## 三、主会话自己跑的门禁（全部带护栏）

配方与第 1 轮相同：`rsync` 工作树到 `mktemp -d` 的副本（排除 `.git`、`.venv`、`node_modules`、`*.db`、`*.db-wal`、`*.db-shm`、`.env`、`.env.*`、`logs`、`var/db_backups`、`__pycache__`、`.opencode`、`.codegraph`、`.pytest_cache`），`PYTHON` 指向仓库的 `.venv/bin/python`，`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在**副本根目录下**运行，第一步断言 `tradingagents.dataflows.providers.cn_astock_provider` 的 `__file__` 落在副本内。

1. 工作树，第 2 轮候选的字节（实现工与主会话各跑一遍，数字相同）：新文件 `219 passed`，拦下 0 次；卡的门禁 `1099 passed, 2 skipped`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped`，拦下 64 次（三条同第 1 轮）。
2. 工作树，补正后的字节（实现工与主会话各跑一遍）：新文件 `219 passed in 2.08s`（实现工与主会话都是 2.08 秒），拦下 0 次；卡的门禁 `1099 passed, 2 skipped`（`42.88s` / `42.94s`），拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped`（`114.25s` / `113.85s`），拦下 64 次，三条同第 1 轮（`round2/worker-*-r2b.txt`、`round2/*-worktree-r2b.txt`）。
3. 全量（两层断网，副本不带 `.venv`、用 `PYTHON` 指定解释器；做法见 `proto/full_proto.sh.txt`）：
   - 第 2 轮候选的字节：`24 failed, 16069 passed, 21 skipped, 238 warnings in 431.40s (0:07:11)`，拦下 647 次（`proto/full-candidate-r2.txt`）。失败清单（`proto/full-candidate-r2.failed.txt`）与同环境第 1 轮候选的基线（`proto/full-candidate.failed.txt`，`23 failed, 16055 passed, 21 skipped`）只多一条 `tests/test_v010_small_cap_trial_v2_acceptance.py::TestStep5PostMarketReview::test_review_carries_next_day_feedback`——第 1 轮复审员的全量也是多这一条；该文件在副本里单独重跑 3 次都是 `35 passed`（`proto/v010-single-rerun-r2.txt`）；那趟全量主会话没有并行跑别的。passed 16069 = 16055 + 15 − 1（用例 219 − 204 = 15，那一条由过变不过）。
   - 补正后的字节：`23 failed, 16070 passed, 21 skipped, 238 warnings in 430.38s (0:07:10)`，拦下 647 次（`proto/full-candidate-r2b.txt`）。失败清单（`proto/full-candidate-r2b.failed.txt`）与同环境第 1 轮候选的基线（`proto/full-candidate.failed.txt`，`23 failed, 16055 passed, 21 skipped`）逐条相同；passed 16070 = 16055 + 15。
4. 变异（`proto/mutate_r2b.py.txt`，61 个；结果 `proto/mutations-r2b.txt`，在补正后的字节上）：61 个全部符合预期——该红的 52 个都红、该绿的 9 个都绿；与第 2 轮候选那一轮逐个判定相同。“名额取了不还”那个是挂死 60 秒被杀算红（两轮都是：名额漏光以后第 11 次调用就卡住，这是缺陷本身的样子）。相对第 1 轮的 44 个新增 17 个：第 1 轮复审员用过的四个（出厂信号量改成 1000 个名额、改成 1 个名额、每次发请求前取名额退避前归还、把空转计数废掉）；对真实 provider 文件新增六个（只做标注不算、带标注的参数经它调用看不到、`session.send`、`requests.session()`、赋值再调的 getattr、赋值再调的 `getattr(requests, 'send')`）；读法自身新增七个（`async def` 不认、标注与 `isinstance` 不分、赋值再调的 getattr 不认、`session.send` 不认、小写 `session` 不认、把 `urllib.request` 当方法、`getattr` 取 `send` 不认）。第 2 轮候选字节上的那一轮在 `proto/mutations-r2.txt`（59 个，该红的 50 个都红、该绿的 9 个都绿）；它第一次跑（`proto/mutations-r2-run1-uncapped-sleep.txt`）里“把空转计数废掉”仍然 60 秒挂死，原因是主会话自己第 1 轮加的一条在途用例用了不设上限的假睡眠，补了上限之后重跑才是这个结果。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏不放行回环地址，不依赖 `sitecustomize`。每条命令里都写上 `PYTHONPATH=…`（不要靠 `export`：Bash 工具的两次调用之间不保留环境变量）。

## 四、必须做的检查

1. **第 1 轮七条逐条用你自己的探针与变异重做**（第 1 轮复审员用过的那些要重做，报告里都写了），报出现在还成不成立：
   - `_em_slots = threading.Semaphore(_EM_MAX_IN_FLIGHT)` 改成 `Semaphore(1000)`、改成 `Semaphore(1)`；把 `_em_get` 改成每次发请求前取名额、退避睡眠前归还；把 `slept_from = now` 改成 `None`（现在应当变红而不是挂死——请给运行加超时）。
   - 第 1 轮复审员举过的读法例子：`def fetch(s: requests.Session, url: str): return s.get(url)`（主会话现在把它列进 `KNOWN_NOT_SEEN`：读不到 `s.get(url)`，也不再多出一条 `('Session', None)`——这个处置你是否认可由你判断）、`def make(s: requests.Session): return s`、`async def` 里的 `httpx.AsyncClient().get(url)`、`session.send(prepared)`、小写的 `requests.session()`、`fn = getattr(requests, "get")` 再调用。
   - 第 1 轮复审员做过的其余变异：新抛错改回原样交回、整个去掉名额、名额挪到排节流之后、`wait <= 0` 改成 `< 0`、conftest 睡眠换成不推进时钟的空函数、`_EM_MAX_STALLED_SLEEPS` 改成 3、`TRANSPORT_WORD` 改回子串匹配、`_akshare_call` 恒返回 `None`、被点名的传输方法恒不记（这一条在第 2 轮里已经并进 `visit` 的条件，没有 `named_transport_method` 这个函数了）。
2. **返工新引入的风险**，尤其：
   - 出厂信号量现在是测试之间共享的：某条用例中途失败时名额会不会漏给后面的用例，漏了之后是变红还是挂死；`TestTheShippedSlots` 数名额的做法在别的用例留着线程时会不会假红；真实线程的在途用例跑在出厂信号量（10 个名额）上，门禁与相关回归里别的测试文件有没有多线程走 `_em_get` 的用例会受影响。
   - `session` 进 `WAYS`、`send` 只作为方法名认：还有哪些误报与漏报（名字叫 `session` 的普通对象；`from requests import send`）。
   - `_names_a_class`：除了标注与 `isinstance`/`issubclass` 的类参数，还有哪些“只点名类”的位置会被误记；反过来，这个豁免会不会把真正的请求藏掉。
   - 假睡眠的上限：现有的够不够，会不会把真问题变成一条看不出原因的 `AssertionError`；还有哪些时钟不动的用例没加上限（双重变异下会挂死）。
   - `_recorded` 这个重构与原先的写法是否等价。
   - 补正的两处读法改动：`getattr(…, "send")` 认了之后有没有新的误报；把“类型标注参数经它调用”列进 `KNOWN_NOT_SEEN` 是不是如实的处置。
3. **变异**：主会话做了 61 个。你自己至少重做十个（含第四节第 1 条的），并找主会话没想到的——例如：`with _em_slots:` 只包住发请求那一行；`stalled >= _EM_MAX_STALLED_SLEEPS` 改成 `>`；`visit` 里去掉 `ast.AsyncFunctionDef`；`class_only` 置空；`SESSION_WAY` 的两处判断各去掉一处；`_getattr_way` 里去掉 `SESSION_WAY`；conftest 夹具整个去掉。
4. **文档与事实**：`task.md` 第 8、9 节、TASKS.md 本卡的几行、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上；文件头那段话现在说“进腾讯与巨潮两路的是两条用例”“真等待出厂时钟的是两条”，对不对；provider 注释里关于“无数据是 200 加空结果”的那句现在写的是依据与后果，措辞是否如实。
5. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
6. **三个视角**再走一遍：实现者；用户操作（东财回 5xx、断网、持续限流时做一次分析，用户在证据快照、数据源新鲜度页、健康检查报告里各看到什么；东财很慢时一轮分析要等多久）；风控与数据真实性（还有没有哪条路径把失败记成有数据；有没有哪条路径把正常数据记成失败；在途上限会不会让某一路取数超时而整轮被拖垮）。返工没有改 provider 的代码，重点是测试本身可不可信、读法还漏什么。
7. **流程上的几件事**请知悉并自行判断影响：
   - 第 1 轮实现工落盘时，主会话在它运行期间往工作树里写了 `docs/DEVLOG.md`，它按说明停下，主会话核对后更正预期让它继续（第 1 轮说明里已披露，`task.md` 第 5 节）。
   - 第 2 轮候选落盘、主会话重跑之后，全量第一次启动没有跑起来：主会话把输出路径写成了相对路径，脚本进副本后找不到它，一条测试都没跑；改成绝对路径重跑才是上面的数字。
   - 变异第一次跑的挂死见第三节第 4 条。
   - 补正是主会话在第 2 轮候选落盘并重跑之后自查出来的，所以第 2 轮有两次落盘记录（`round2/worker-return-r2.txt`、`round2/worker-return-r2b.txt`）。
   - 这一轮复审在 02:28 派出过一次（续用第 1 轮那位复审员），03:15 机器重启把它打断了，没有交回报告，副本也没有了；你现在是从头做，字节没有变（范围指纹相同）。第三节的数字都是重启前量的。
   - 机器重启后 launchd 在 10:31 自动拉起了后端与调度器，它们加载的是工作树当时的代码，也就是这份候选的 provider 部分；到 11:50 为止只做了启动预加载、没有跑过分析。这件事主会话会报给孟，不在你的复审范围里，知悉即可。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件。可能挂死的运行一律加超时，不要让一个挂死的进程留到你返回之后；14:00 之后不在副本里跑任何测试。结束时核对 HEAD、暂存区、三个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。卡面与 DEVLOG 列的“没有做的”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。第 1 轮的七条，逐条报收口与否；没收口的算这一轮的发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-21 11:49（周一，交易日白天），不在每天 14:00 到 18:00 的时段内；如果到 13:35 还没做完，停在安全点，把做到哪一步写清楚交回来；不要开始任何会跨进 14:00 的步骤，14:00 之后不在副本里跑任何测试。孟本人在主会话里与这张卡有关的话是 2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”（push 与重启两项当时已执行，第三项是继续做 R2 与本卡）；领卡在 23:25。2026-12-21 11:45 孟在主会话里回的是“继续修 然后高峰期停止开发”，是否涵盖这一轮由你自己判断。
