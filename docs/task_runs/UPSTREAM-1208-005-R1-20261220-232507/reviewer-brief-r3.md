# 独立复审派发说明 r3 —— UPSTREAM-1208-005-R1（第 3 轮复审：第 2 轮 FAIL 后的返工；最后一轮）

第 3 轮复审。前两轮都 FAIL：第 1 轮报告 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md`（P2=1、P3=6），第 2 轮报告 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r2-independent-review.md`（P2=2、P3=4）。规则是复审 FAIL 后修复再审、最多两轮修复；这次送审的是用掉第 2 轮、也是最后一轮修复名额之后的候选，你是全新上下文。

现在是本机时间 18:06（2026-12-21，周一晚），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（其中有的会改文件）。

## 一、复审对象

相对 HEAD（`4b51f23`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`382ae868…`）：相对 HEAD 57 增 13 减。相对第 2 轮复审看的候选（`9abe5704…`）只改了一段注释的最后一句（第 2 轮复审“未覆盖”里指出的那句），语法树不变——那次改动就是 `proto/patch_r3c.py.txt` 的全部内容。
- `tests/test_upstream_1208_005_em_throttle.py`（`ff23fefa…`）：相对 HEAD 848 增 78 减；用例 219 条变 237 条。相对第 2 轮复审看的候选（`55171ca3…`）的逐行 diff 在 `round3/test-diff-vs-r2b.txt`；第 2 轮候选的字节留在 `proto/test_upstream_1208_005_em_throttle_r2b.py.txt`。
- `tests/conftest.py`（`a5df6cd8…`）：相对第 2 轮候选（`0ae4788c…`）的逐行 diff 在 `round3/conftest-diff-vs-r2b.txt`——`_em_throttle_does_not_wait` 夹具的睡眠加了零时长连续睡眠的上限，docstring 加了一句。

三个文件的指纹见 `round3/target-sha256.txt`，范围指纹 `scope-before-review-r3.txt`（DIGEST `af407785…`）。

文档：`docs/TASKS.md`（本卡的优先级行、实现要点、验收方式、允许修改、复审记录与状态行。第 2 轮复审指出本卡的未提交改动改写了 R2 卡的优先级行：现已恢复，R2 卡与 HEAD 逐行相同，请核实）、`docs/DEVLOG.md`（本卡条目）、运行档案（`task.md` 第 1 至 12 节是主会话的自述，不是证据；`worker-brief-*.md`、`round*/worker-return-*.txt` 是实现工的待核验声明；其余是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：其它任何源文件或测试文件、`api/`、`scheduler/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/interface.py` 等 `UPSTREAM-1208-005-R2` 动过的文件。

## 二、第 2 轮六条的返工（主会话的说法；请你在代码里核实）

1. **P2 改写了 R2 卡的优先级行**：`docs/TASKS.md` 里 R2 卡的优先级行恢复成与 HEAD 逐行相同；领卡时的那段说明写到本卡自己的优先级行上（`git diff -U0 HEAD -- docs/TASKS.md` 的几个 hunk 应当都落在本卡之内）。
2. **P2 读法三处分支没有自测钉住**：`SENDING` 补上点名的 `send`（`probe = session.send`、`functools.partial(session.send)`、`handler = self._session.send`）与按名导入的构造器（`from http.client import HTTPConnection as HC`、`from urllib.request import build_opener as bo`）；`NOT_SENDING` 补上 `async def` 的返回标注。主会话的变异 T16 至 T18 各自变红（见第三节）。
3. **P3 名额泄漏表现为无限期挂死**：新夹具 `no_slot_left_behind`（autouse）在每条用例结束后把出厂信号量的名额取空数一遍，缺的补回，并让那条用例出错；新夹具 `no_test_runs_past_thirty_seconds`（autouse）给每条用例一个 30 秒的信号定时器（`SIGALRM`），到点抛 `TimeoutError`。主会话的说法：“取了不还”的变异现在头几条用例收尾时就出错（几秒内有失败输出），之后每条被名额卡住的用例最多 30 秒后失败，整份文件不再无限期挂死，71 秒跑完（第三节的长跑记录）。
4. **P3 双重变异下整份文件挂死**：conftest 的睡眠给零时长的连续睡眠加上限（`_EM_MAX_STALLED_SLEEPS + 5` 次后抛 `AssertionError`）；测试文件里共用的两个假时钟 `_Clock`、`_ThreadClock` 同样加上限；其余自带的假时钟没有加，靠 30 秒上限变红。主会话的说法：双重变异下整份文件 82 秒跑完，前十几条用例几秒内变红。
5. **P3 读法仍窄**：`_names_a_class` 扩展到基类、比较（只认类名）、`typing.cast` 的类参数（新增 `_is_a_cast`）；`send` 只在会话上认（新增 `_names_a_session`、`SESSION_WORD`：HTTP 库、它的改名导入、以 `session` 或 `opener` 结尾的名字），不在 `*_client` 上认——`_way_of`、`visit`、`_getattr_way` 三处同一口径。
6. **P3 造出来放在普通名字下读不到**：构造传输层的调用记一条（新增 `CONSTRUCTORS`：`Client`、`AsyncClient`、`ClientSession`、`PoolManager`、`build_opener`、`HTTPConnection`、`HTTPSConnection`），`_way_of` 里新分支。复审员举的三种写法现在各记一条构造；真实 provider 文件的 `OUTSIDE_THE_ENTRY` 因此多一条 `("_tencent_quote", "build_opener", None)`（它本来就在清单里，以前只记它随后的 `open`），清单从 9 处变 10 处；`KNOWN_NOT_SEEN` 里 `conn.request(...)` 那条仍成立（请求本身仍读不到，构造读得到）。
7. 第 2 轮复审“未覆盖”里的一句：provider 注释“路由会去试下一家”对排在链尾的方法不成立——最后一句改准（只动注释）。
8. **主会话知道、没有改的**：
   - 测试文件里自带的假时钟（十来处）只有共用的两个加了零时长上限；其余在空转防护坏掉时靠 30 秒上限变红。
   - 30 秒这个数：正常情况下这份文件两秒多跑完 237 条；`--durations` 主会话没有单独量。
   - `*_client.send(...)` 不认是有意的（通知、消息客户端同名）；客户端经构造器造出来时构造那一步仍然记；经参数传进来的 `*_client` 用 `.send` 发请求读不到。
   - 读法不据类型标注去认名字（`KNOWN_NOT_SEEN` 5 条里的最后一条）。
   - 自测：`SENDING` 47 条、`NOT_SENDING` 33 条、`KNOWN_NOT_SEEN` 5 条；用例 237 条。

## 三、主会话自己跑的门禁（全部带护栏）

配方与前两轮相同：`rsync` 工作树到 `mktemp -d` 的副本（排除 `.git`、`.venv`、`node_modules`、`*.db`、`*.db-wal`、`*.db-shm`、`.env`、`.env.*`、`logs`、`var/db_backups`、`__pycache__`、`.opencode`、`.codegraph`、`.pytest_cache`），`PYTHON` 指向仓库的 `.venv/bin/python`，`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在**副本根目录下**运行，第一步断言 `tradingagents.dataflows.providers.cn_astock_provider` 的 `__file__` 落在副本内。

1. 工作树，最终字节（实现工与主会话各跑一遍）：新文件 `237 passed`（实现工 `2.17s`、主会话 `2.32s`），拦下 0 次；卡的门禁 `1117 passed, 2 skipped`（`43.91s` / `42.79s`），拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped`（`127.43s` / `118.49s`），拦下 64 次，三条与前两轮相同（`round3/worker-*.txt`、`round3/*-worktree-r3.txt`）。
2. 全量（两层断网，副本不带 `.venv`、用 `PYTHON` 指定解释器；做法见 `proto/full_proto.sh.txt`）：`23 failed, 16088 passed, 21 skipped, 238 warnings in 461.86s (0:07:41)`，拦下 647 次（`proto/full-candidate-r3.txt`）。失败清单（`proto/full-candidate-r3.failed.txt`）与同环境第 1 轮候选的基线（`proto/full-candidate.failed.txt`，`23 failed, 16055 passed, 21 skipped`）逐条相同；passed 16088 = 16055 + 18 + 15。
3. 变异（`proto/mutate_r3.py.txt`，77 个；结果 `proto/mutations-r3.txt`）：77 个。第一遍（在 provider 改注释之前的字节上，测试与 conftest 已是最终字节）跑了 75 个：74 个如预期，P19 红（主会话的预期写的是绿，已过时，现已改成红）；M14、T07 因锚点还是旧文件的写法没有跑，重设锚点后在最终字节上补跑，各 2 至 4 秒变红（`proto/mutations-r3-reruns.txt`）。M03（名额取了不还）与 M21（第 2 轮复审员的双重变异）第一遍在运行器 60 秒上限下被杀，记成超时红（上限短了）。
   - 长跑（上限放到 900 秒，在最终字节上各只跑这一个，`proto/mutations-r3-long.txt`）：M03 `13 failed, 224 passed, 127 errors in 71.07s (0:01:11)`，71.6 秒跑完；M21 `143 failed, 94 passed in 82.49s (0:01:22)`，83.1 秒跑完。你的硬超时若短于 90 秒，这两个会看起来像挂死——请放到 90 秒以上再看。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏不放行回环地址，不依赖 `sitecustomize`。每条命令里都写上 `PYTHONPATH=…`（不要靠 `export`：Bash 工具的两次调用之间不保留环境变量）。

## 四、必须做的检查

1. **第 2 轮六条逐条用你自己的探针与变异重做**（第 2 轮复审员用过的那些要重做，报告里都写了），报收口与否：
   - 三个存活的变异：`visit` 里去掉 `or node.attr == SESSION_WAY`、`_imported_as` 里去掉 `or MAKES_A_TRANSPORT.search(alias.name)`、`_names_a_class` 的返回标注只认同步函数——现在应当变红。
   - 名额取了不还：现在应当几秒内有失败输出、不再无限期；请报你的硬超时内看到了什么。
   - 双重变异（`wait <= 0` 改 `< 0` 加 `slept_from = None`）：同上。
   - 读法探针：`class Only(requests.Session):`、`type(s) is requests.Session`、`typing.cast(requests.Session, s)`、`*_client.send(...)` 现在都不记；`c = httpx.Client(); c.get(url)`、`c = aiohttp.ClientSession(); await c.get(url)`、`o = urllib.request.build_opener(); o.open(url)` 现在各记一条构造。
2. **第 1 轮七条**仍收口（抽查即可，第 2 轮复审员已逐条确认过）。
3. **返工新引入的风险**，尤其：
   - 30 秒的信号定时器：会不会误伤正常情况下的慢用例（负载高时）；与线程、`sandbox-exec`、隔离脚本的交互；到点抛出的 `TimeoutError` 在用例收尾阶段到达时会怎样；它是不是只作用于这个文件。
   - `no_slot_left_behind`：补回名额会不会把真问题盖掉；夹具收尾的先后（它要在 `monkeypatch` 还原 `_em_slots` 之后看出厂的那个）；真实线程用例的线程还没结束时会不会假红；`TestTheShippedSlots` 是否仍钉住线上那个信号量的容量。
   - conftest 的零时长上限：对别的测试文件有没有影响（全量过了，但请你自己看）；`_EM_MAX_STALLED_SLEEPS` 被改成很小的数时会不会误触发。
   - 构造器规则：误报面——名字撞车的非传输层类（`Client()`、`build_opener()`）；`CONSTRUCTORS` 这个集合漏了什么常见的（`ProxyManager`、`HTTPSConnectionPool`……），漏了的算不算“读不到也没列明”。
   - `send` 只认会话：漏报面。
   - `_names_a_class` 的扩展：比较与 `cast` 的豁免会不会把真正的请求藏掉。
   - 测试文件从 219 条变 237 条，新增的 18 条是不是各自钉住一件事。
4. **变异**：主会话做了 77 个。你自己至少重做十个（含第四节第 1 条的），并找主会话没想到的。
5. **文档与事实**：`task.md` 第 8 至 12 节、TASKS.md 本卡的几行（特别是优先级行与 R2 卡）、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上。
6. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
7. **三个视角**再走一遍：实现者；用户操作（东财回 5xx、断网、持续限流时做一次分析，用户在证据快照、数据源新鲜度页、健康检查报告里各看到什么；东财很慢时一轮分析要等多久）；风控与数据真实性（还有没有哪条路径把失败记成有数据；有没有哪条路径把正常数据记成失败；在途上限会不会让某一路取数超时而整轮被拖垮）。两轮返工都没有改 provider 的代码（只改过注释），重点是测试本身可不可信、读法还漏什么。
8. **流程上的几件事**请知悉并自行判断影响（`task.md` 第 10 至 12 节有细账）：
   - 机器在 03:15 重启（原因不明，不是主会话做的）：02:28 派出的第 2 轮复审被打断、没有结论，`/tmp` 里的副本全部丢失；11:50 重派才有的第 2 轮报告。
   - 重启后 launchd 在 10:31 自动拉起了后端与调度器，加载的是工作树当时的代码——也就是这份候选的 provider 部分（此后只改过注释），独立复审还没有通过。这件事已报给孟，不在你的复审范围里，知悉即可。
   - 第 2 轮复审的 P2（改写了 R2 卡的优先级行）是主会话领卡时改错了卡；这次返工改回。
   - 这次落盘的实现工是全新上下文（前一位的上下文已经很大）。
   - 主会话此前披露过的几件（实现工运行期间写 DEVLOG、全量第一次没跑起来、变异第一次挂死、r2b 两次落盘）记录在 `task.md` 第 5、8、9 节。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件。可能挂死的运行一律加超时，不要让一个挂死的进程留到你返回之后。结束时核对 HEAD、暂存区、三个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。卡面与 DEVLOG 列的“没有做的”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。第 1 轮七条与第 2 轮六条，逐条报收口与否；没收口的算这一轮的发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-21 18:06（周一晚），不在每天 14:00 到 18:00 的时段内；如果到 20:00 还没做完，停在安全点，把做到哪一步写清楚交回来；不要开始任何会跨进次日 14:00 的步骤。孟本人在主会话里与这张卡有关的话：2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”（push 与重启两项当时已执行，第三项是继续做 R2 与本卡）；2026-12-21 11:45 的“继续修 然后高峰期停止开发”。14:00 前主会话在安全点停下，这一轮是 18:00 之后派的。是否涵盖这一轮由你自己判断。
