# 独立复审派发说明 r4 —— UPSTREAM-1208-005-R1（第 4 轮复审：孟特批的一轮修复之后）

第 4 轮复审。前三轮都 FAIL：第 1 轮报告 `docs/reviews/UPSTREAM-1208-005-R1-20261221-r1-independent-review.md`（P2=1、P3=6），第 2 轮 `…-r2-…`（P2=2、P3=4），第 3 轮 `…-r3-…`（P2=2、P3=4）。规则里的两轮修复名额在第 3 轮就用完了，2026-12-21 标了 NEEDS_HUMAN；孟 2026-12-25 10:51 对主会话汇报里的“特批再加一轮修复”回“批”。这一轮是特批的，不是规则里的名额；送审的是这一轮修复之后的候选，你是全新上下文。

现在是本机时间 18:25（2026-12-25，周五晚），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**（其中有的会改文件）。

## 一、复审对象

相对 HEAD（`0b1d94f`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（`382ae868…`）：与第 3 轮复审看的字节相同（相对 HEAD 57 增 13 减），这一轮一个字节都没改。
- `tests/test_upstream_1208_005_em_throttle.py`（`134e5e77…`）：相对第 3 轮（`ff23fefa…`）的逐行 diff 在 `round4/test-diff-r4-vs-r3.txt`，用例 237 条变 258 条。第 3 轮的字节就是 `proto/test_upstream_1208_005_em_throttle_r3b.py.txt`（`ff23fefa…`，第 3 轮复审看的那份；`proto/…_r3.py.txt` 是第 3 轮设计时的第一版，不是复审看的字节）。从第 4 轮的字节把补丁脚本的十一处替换逐处还原（`proto/unpatch_r4.py.txt`）得到的文件与它逐字节相同。
- `tests/conftest.py`（`a5df6cd8…`）：与第 3 轮相同，这一轮没改。

三个文件的指纹见 `round4/target-sha256.txt`，范围指纹 `scope-before-review-r4.txt`。

文档：`docs/TASKS.md` 里本卡的几行（状态行由 `blocked-human`、`human_gate：true` 改成 `in_progress`、`false`，复审记录补了特批与第 4 轮两段；`git diff -U0 HEAD -- docs/TASKS.md` 应当只有本卡里的两处——`TRACK-011`、`TRACK-012`、`TRACK-013` 三张卡已在 `a33fb8c` 入库）、`docs/DEVLOG.md` 里本卡 2026-12-25 的条目、运行档案（`task.md` 第 1 至 17 节是主会话的自述，不是证据；`worker-brief-*.md`、`round*/worker-return-*.txt` 是实现工的待核验声明；其余是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：其它任何源文件或测试文件、`api/`、`scheduler/`、`frontend/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`、`tradingagents/dataflows/interface.py` 等 `UPSTREAM-1208-005-R2` 动过的文件。

## 二、第 3 轮六条的返工（主会话的说法；请你在代码里核实；都在测试文件里）

1. **P2 `no_slot_left_behind` 收尾时补回写死的 10 个名额**（把错误的容量在第一条用例之后悄悄拨回 10）：夹具改成取多少、补多少——收尾时把当时还空着的名额全取出来数一遍再放回去（上限 `_EM_MAX_IN_FLIGHT * 100` 个）；数出来不等于 `_EM_MAX_IN_FLIGHT` 就记进模块级的 `SLOTS_FOUND_WRONG` 并让那条用例失败。之后的用例一进来就 `pytest.skip`（夹具开头查这个列表）。第 1 轮那条 P2（在途上限的线上接线没有用例钉住）由此有干净的证据。
2. **P2 三处读法规则没有自测**：`SENDING` 补上手工建的 `http.client.HTTPSConnection`（算造传输层）与 `opener.send`、`self._opener.send`（算发请求）；`NOT_SENDING` 补上构造器名字挂在非传输层的对象上（`self.Client()`、`foo.Client()`、`a.b.Client()`）不算。
3. **P3 仍有读不到又没列明的写法**：复审员点名的八处写进 `KNOWN_NOT_SEEN`——`httpx.stream`、`urllib3.ProxyManager`、`urllib3.HTTPConnectionPool`、`websocket.create_connection`、`getattr(opener, 'open')`、名叫 `_em_get` 的嵌套函数、名叫 `_em_get` 的方法、`c = httpx.Client()` 之后在它上面发的那一下。
4. **P3 `MAKES_A_TRANSPORT` 按子串认，把按名导入的 `ConnectionError` 记成请求**：改成精确集合 `frozenset(CONSTRUCTORS | {"Session", "session"})`，两处用法都改成 `in`；`NOT_SENDING` 补那条 `ConnectionError` 的写法。
5. **P3 “链上任何一个名字像传输层”没有用例钉住且有误报**（`self._session.headers.get(...)` 被记成请求）：改成只看对象自己的最后一词（`_last_word_names_it`：离调用最近的属性名，没有属性时是名字本身）；`SENDING` 补两条、`NOT_SENDING` 补三条。
6. **P3 30 秒定时器只打断主线程**：线程用例的主体包进 `try/finally`（先放行，再在 5 秒的期限内逐个 join）；另加一条元测试，让线程用例在所有线程都被扣住的地方抛错，断言它返回后线程数回到原样。

测试 237 条变 258 条（`SENDING` 5 条、`NOT_SENDING` 7 条、`KNOWN_NOT_SEEN` 8 条、元测试 1 条）。文件头的注释同步改了三句。

**主会话知道、没有改的**：
- 出厂信号量被发现不对之后，这份文件其余用例全部跳过——跳过的用例不再给出各自的证据；夹具只有“数空闲名额”这一个办法，看不出是哪条用例、哪一次取用弄丢的。
- 元测试依赖 `threading.active_count()` 回到原样，别的测试文件若留下线程会干扰（全量里没有出现，但没有专门防）。
- 30 秒定时器仍然只打断主线程；非线程用例里拖过替身的线程靠各用例自己的收尾。
- `KNOWN_NOT_SEEN` 八条是“读不到”的清单，不是“读得到”的保证；读法仍不防故意绕过。
- `TestTheShippedSlots` 仍钉住出厂信号量的名额是 10。

## 三、主会话自己跑的（全部带护栏）

配方：`git archive <HEAD>` 干净导出到 `mktemp -d` 的副本，加上候选三个文件；副本不带 `.venv`，`PYTHON` 指向仓库的 `.venv/bin/python`，`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在**副本根目录下**运行 `scripts/isolated_pytest.sh`，第一步断言 `tradingagents.dataflows.providers.cn_astock_provider` 的 `__file__` 落在副本内。全量另加一层系统 `sandbox-exec` 禁网（做法见 `proto/full_proto.sh.txt`）。

1. 副本，最终字节（`round4/newfile-candidate-proto-r4.txt`、`round4/gate-candidate-proto-r4.txt`、`round4/related-candidate-proto-r4.txt`）：新文件 `258 passed in 2.25s`，拦下 0 次；卡的门禁 `1138 passed, 2 skipped in 43.96s`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped in 120.44s`，拦下 64 次，三条失败与前三轮相同（相关回归的文件清单里没有本卡的测试文件，所以条数没变）。
2. 工作树，落盘后（实现工与主会话各跑一遍）：新文件 `258 passed in 2.63s`（实现工）/ `2.41s`（主会话），拦下 0 次；卡的门禁 `1138 passed, 2 skipped in 42.85s` / `42.65s`，拦下 28 次；相关回归 `3 failed, 4016 passed, 2 skipped in 117.52s` / `117.24s`，拦下 64 次，三条与前几轮相同（`round4/worker-*.txt`、`round4/*-worktree-r4.txt`）。工作树里相关回归的汇总行没有副本里的 `26 warnings`，第 3 轮也是这样，原因没有查明。
3. 全量（两层断网，与同一时段的干净 HEAD 对照）：两层断网：`-p nonet_plugin` 加系统 `sandbox-exec` 禁网，沙箱自检对 `127.0.0.1:8000` 建连被拒；同一时段先后跑两份副本（`git archive 0b1d94f` 干净导出，候选那份加上三个文件；`proto/full_proto.sh.txt`）。干净 HEAD（`0b1d94f`）`23 failed, 15935 passed, 21 skipped, 238 warnings in 440.34s (0:07:20)`，拦下 647 次（`proto/full-clean-0b1d94f.txt`）；第 4 轮候选 `23 failed, 16109 passed, 21 skipped, 238 warnings in 439.86s (0:07:19)`，拦下 647 次（`proto/full-candidate-r4.txt`）。失败清单逐条相同（各 23 条，`proto/full-clean-0b1d94f.failed.txt`、`proto/full-candidate-r4.failed.txt`）。通过数 16109 = 15935 − 84 + 258（干净 HEAD 里本卡的测试文件是入库时的 84 条）。全量之后在候选副本里核对过 `tradingagents.dataflows.providers.cn_astock_provider` 的 `__file__` 落在副本内（命名空间包的 `__path__` 里第二项是 editable 安装指向的仓库目录，排在本副本之后）。
4. 变异（`proto/mutate_r4.py.txt`，另一份副本，只跑新文件；结果 `proto/mutations-r4.txt`）：26 个，23 个变红，3 个绿且符合预期，`not as expected: 0`。
   - T01–T06：读法的六处规则各删一处，各 1 至 8 条变红。T07（夹具改回“补到写死的数”，单独一个）绿——名额被用光之前看不出来，P04 里与别的变异合起来才红。
   - T08–T10：线程用例去掉 `finally`、只放行不等待、只等待不放行，各变红（`1 failed, 2x passed, 23x skipped, 1 error` 一类，几秒内结束）。
   - P01–P04、P16：容量 1000、11、1，容量 1000 加旧夹具，传输层挪到名额之外取——各 3 条变红。
   - P05–P10、P13：每次调用新建信号量、名额取走不放回、出厂信号量给 1000 个或 1 个名额（含带旧夹具的两种）——都是 `1 passed, 257 skipped, 1 error` 一类，1.3 至 1.7 秒结束。
   - **第 3 轮复审员那条演示的两边**：P11（出厂信号量给 1000 个名额、夹具既不查也不补，即第 3 轮那版夹具的做法）`258 passed`——“悄悄拨回”复现出来；P14（给 1 个名额、夹具补回写死的数且不查）`258 passed`；同样两个变异换成第 4 轮的夹具（P12、P15）各 `2 failed`。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。护栏封 `socket.socket.connect`、`connect_ex`、`create_connection`、`getaddrinfo`，**不放行回环地址**（本机代理在 `127.0.0.1:7897`），不依赖 `sitecustomize`，不得访问任何模型厂商。每条命令里都写上 `PYTHONPATH=…`（不要靠 `export`：Bash 工具的两次调用之间不保留环境变量）。

## 四、必须做的检查

1. **第 3 轮六条逐条用你自己的探针与变异重做**，报收口与否：
   - 容量类：出厂信号量给 1000 个名额、给 1 个名额、每次调用新建信号量、名额取走不放回——现在应当变红或出错，而且整份文件要在合理时间内结束。请报你的硬超时内看到了什么，并请判断：**“第一条用例之后其余全部跳过”算不算把缺陷盖住了**——被跳过的 257 条里有没有本来能给出独立证据的；`SLOTS_FOUND_WRONG` 是模块级列表，会不会跨用例留下状态（例如上一条用例记下之后，下一条用例在夹具里被跳过时夹具的收尾还跑不跑）；`pytest.skip` 在夹具里抛出时那条用例算 skipped 还是 error，实现工与主会话的输出里 `1 passed, 257 skipped, 1 error` 的那个 error 是哪一条、为什么。
   - 三处读法规则的自测：把规则删掉，对应的用例是否变红。
   - `KNOWN_NOT_SEEN` 八条是否都确实读不到（用读法探针逐条验证，不要信注释）；有没有仍然读不到又没列明的。
   - `MAKES_A_TRANSPORT` 精确集合：`ConnectionError` 现在不记；有没有因此漏掉真正该记的构造。
   - `_last_word_names_it`：新误报与新漏报（例如 `getattr(self.session, 'get')(url)`、`(await get_session()).get(url)`、`self.session().get(url)`、`self._sessions[0].get(url)`）。
   - 线程用例的 `finally` 与元测试：`thread.ident is not None` 这个判断在定时器于 `start()` 之前打断时对不对；5 秒的 join 期限够不够；元测试的 `threading.active_count() == before` 会不会被别的测试留下的线程干扰；`monkeypatch.setattr(queue, "Queue", Refusing)` 会不会影响 `queue.Queue` 的其它使用者。
2. **第 1 轮七条与第 2 轮六条**仍收口（抽查即可，第 3 轮复审员逐条确认过）。
3. **返工新引入的风险**，尤其上面第一条里问到的，以及：夹具开头的跳过会不会把 `TestTheShippedSlots` 那条数名额的用例也跳掉；`request.node.name` 在参数化用例里的写法；上限 `_EM_MAX_IN_FLIGHT * 100` 在容量被改成很大时会不会空转。
4. **变异**：主会话做了 26 个。你自己至少重做十个（含上面点名的），并找主会话没想到的。
5. **文档与事实**：`task.md` 第 15 至 17 节、TASKS.md 本卡的几行、DEVLOG 本卡 2026-12-25 的条目里的说法与数字，能不能从原始输出与代码对上（主会话此前把变异数写成 24，实际是 26，13:0x 自己更正过——请核对其余数字）。
6. **既有约束**：没有调用模型；`.zcode/rules/`、`tradingagents/prompts/` 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰；两个 `docs/reviews/session-archive-20261207-*.md` 没被碰。
7. **三个视角**再走一遍（实现者；用户操作——东财回 5xx、断网、持续限流、东财很慢时做一次分析，用户在各处看到什么、要等多久；风控与数据真实性）。三轮返工都没有改 provider 的代码（只改过注释），重点是测试本身可不可信、读法还漏什么。
8. **流程上的几件事**请知悉并自行判断影响：
   - 特批的授权：孟 2026-12-25 10:51 的原话是“批 然后我在跟踪看板里面，之前我持仓的股票后面有一个‘跌’状态……你帮我恢复一下。”主会话把它当作对 12-21 汇报里“特批再加一轮修复”这一项的答复（汇报里列了三种走法，主会话建议的就是这一项）；同一句话里孟没有提线上代码怎么处置、push、重启、优先级。是否涵盖这一轮由你自己判断。
   - `human_gate` 由 `true` 改回 `false`、状态由 `blocked-human` 改回 `in_progress` 是主会话凭这句用 `write-status` 改的。
   - 线上后端与调度器（2026-12-21 10:31 由 launchd 拉起）跑的就是这份候选的 provider；三轮复审对 provider 行为没有 correctness 发现；孟没有说要不要恢复或重启。
   - 第 4 轮的改动仍是主会话在副本里写、实现工只运行补丁脚本落盘（与规则「模型分工」的偏离，`TRACK-011` 两轮复审都点了，孟还没有定）。
   - 2026-12-21 03:15 机器重启、第 2 轮复审 11:50 重派等事见第 3 轮派发说明。

主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean，不写暂存区；不操作 launchd；不读 `.env` 与密钥，不读 `user_tokens` 表；不运行 `scripts/auto_dev_loop.sh`、`codex review`；不运行 `proto/` 下的任何脚本；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改；工作树里不写任何文件。可能挂死的运行一律加超时，不要让一个挂死的进程留到你返回之后。结束时核对 HEAD、暂存区、三个文件的指纹、`git status` 与开始时一致。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。卡面与 DEVLOG 列的“没有做的”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。第 3 轮六条逐条报收口与否，第 1、2 轮的抽查结果也报；没收口的算这一轮的发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-25 18:25（周五晚），不在每天 14:00 到 18:00 的时段内；如果到 20:00 还没做完，停在安全点，把做到哪一步写清楚交回来；不要开始任何会跨进次日 14:00 的步骤。孟本人在主会话里与这张卡有关的话：2026-12-20 20:21 的“1 可以 2 可以重启 3 继续任务”；2026-12-21 11:45 的“继续修 然后高峰期停止开发”；2026-12-25 10:51 的“批 然后我在跟踪看板里面……”。14:00 前主会话在安全点停下，这一轮是 18:00 之后派的。
