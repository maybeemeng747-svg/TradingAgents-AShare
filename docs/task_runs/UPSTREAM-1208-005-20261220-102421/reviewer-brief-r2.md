# 独立复审派发说明 r2 —— UPSTREAM-1208-005（第 1 轮复审 FAIL 后的返工；规则里的第 1 轮修复）

第 1 轮复审（2026-12-20 11:16 至 11:53，报告 `docs/reviews/UPSTREAM-1208-005-20261220-r1-independent-review.md`）判 FAIL：三条 P2（退避用尽后把被拒的响应原样交给不看状态码的调用方；`_em_wait` 睡醒后不复查时钟；AST 用例只认一种直连写法），三条 P3（睡眠在锁外没有用例钉住；DEVLOG 把整轮取数的 300 秒写成每个数据源 300 秒；卡上登记里打桩文件的数目写错）。这一轮是修复后的复审，属于规则里“判 FAIL：修复后重新测试、重新派发复审，最多两轮”的第 1 轮。

现在是本机时间 12:37（周日），不在每天 14:00 到 18:00 的时段内。

**全程不联网**。运行档案 `proto/` 下的脚本只是主会话跑过的记录，**只读不运行**。

## 一、复审对象

相对 HEAD（`1b52baa`）的未提交 diff，代码三个路径（都还没提交）：

- `tradingagents/dataflows/providers/cn_astock_provider.py`（指纹 `90be5e2f…`）
- `tests/conftest.py`（`d7835dfc…`）
- `tests/test_upstream_1208_005_em_throttle.py`（新文件，未跟踪，`94d0af70…`）

三个文件的指纹见 `round2/target-sha256.txt`，范围指纹 `scope-before-review-r2.txt`（DIGEST `e9299a5e…`）。相对第 1 轮候选（`round1/target-sha256-r1c.txt`），这一轮三个文件都改了；第 1 轮的三个文件在 `proto/` 里各有一份（`patch_proto_r1.py.txt` 打出来的 provider、`conftest_fixture_r1.py.txt`、`test_upstream_1208_005_em_throttle_r1.py.txt`），这一轮的在 `proto/patch_r2.py.txt`、`proto/patch_r2_conftest.py.txt` 加 `proto/conftest_fixture_r2.py.txt`、`proto/test_upstream_1208_005_em_throttle_r2.py.txt`。

文档：`docs/TASKS.md`（本卡的状态行、“登记”里的范围说明 (1)–(5) 与新增的“复审记录”）、`docs/DEVLOG.md`（本卡条目，已按第 1 轮的发现改准）、运行档案（`task.md` 第 7、8、9 节是这一轮的自述，不是证据；`worker-brief-r2.md`、`round2/worker-return-r2.txt` 是实现工的待核验声明；`round2/*`、`scope-*`、`protected-*` 是守卫与主会话核验的记录）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

没有改的（请你自己核实）：其它源文件、任何既有测试文件、`tradingagents/dataflows/interface.py`、`tradingagents/graph/`、`api/`、`tradingagents/prompts/`、`docs/DECISIONS.md`、`.zcode/rules/`。

## 二、这一轮改了什么（主会话的说法；请你在代码里核实）

1. **拒绝持续就抛错**（对应第 1 轮 P2 第 1 条）：`_em_get` 在 429/403 退避用尽后抛 `requests.HTTPError("Eastmoney answered 403 3 times in a row: <url>", response=<最后一个响应>)`，不再把被拒的响应交回去。主会话读代码的结论：三个内部东财函数的调用方（`_fetch_hist_df` 的每个来源、`get_fundamentals` 的每个来源、五个走 `_eastmoney_datacenter` 的方法）与每个公开东财方法都有自己的 `try/except`，异常落回各自原有的失败文案；既有文案一个没改。新用例：拒绝体是 `{"code": 403, "message": "forbidden"}`（第 1 轮复审用的形状）时，12 个 provider 方法（研报、评级、股东变动、个股龙虎榜、全市场龙虎榜、融资融券、回购、热门股、涨停池、新闻、个股资金流、板块资金流）在 429 与 403 下各自落回失败文案、绝不落回“无数据”文案，`get_global_news` 落回 `Global news unavailable: eastmoney: HTTPError`，拒绝体不是 JSON 也是失败，K 线路径的错误列表里有它，会话路径持续被拒也抛。
2. **睡醒后复查**（P2 第 2 条）：`_em_wait` 改成循环——锁里读时钟与“下一次允许放行的时间”，没到就锁外睡、睡醒再读，到了才把下一次允许放行的时间推到“现在 + 1.0 秒 + 0.1 到 0.5 秒的随机数”并放行。新用例：同一瞬间请求、又一同醒来的线程仍按间隔一个个放行（时钟跳了 10 秒、它们晚了很多才醒，也一样）；睡早了补等；睡眠被调用时锁是空的；放行时锁是持有状态。docstring、注释、卡、DEVLOG 改成如实说法：保证的是**放行时刻**至少相隔 1.1 秒；线程在放行之后被拖晚时，实际发出的两个请求可以挨得更近；锁不跨睡眠、不跨请求持有。**这条残余没有改码去堵**——要堵只能持锁发请求，等于把东财请求完全串行化；主会话判断它离卡面引用的阈值很远（偶发的一次挨得近，不是持续的每秒 5 次），把它写成已知边界。你若认为不该这样处置，算发现。
3. **AST 读法**（P2 第 3 条）：按“被调用的对象是不是传输层”判——名字像传输层（`requests`、`session`、`opener`、`http`、`client`……含 `import … as` 的改名）、由名字像传输层的构造器造出来（`Session()`、`build_opener()`、`Client()`……）、或被要求 `urlopen`；`from requests import get as _get` 这类改名导入按原名算；`ak.*_em`（AKShare 自己发的东财请求）也算；字典的 `.get` 不算。断言改成“入口之外能发请求的调用恰好是清单上的 8 处：4 处非东财 `requests.get`（连 URL 都对上）、巨潮的 POST、腾讯的 `opener.open`、两处为入口开的 `requests.Session()`”，`_em_get` 的调用仍是那 11 个东财函数各一处；16 条“能发请求的写法都认得”（含你第 1 轮的六种、改名导入、`self.session.post`、`build_opener().open`、`httpx.Client().get`、`ak.*_em`）与 9 条“不能发请求的不冤枉”（内建 `open`、字典与 `json()` 结果的 `.get`、`df.head()`、`response.headers.get`、`ZipFile.open`、`requests.Request`、`ak.stock_profile_cninfo`、`_em_get`）的自测。文件头写明它是防后来的普通笔误，不是防故意绕过。
4. **`tests/conftest.py` 的夹具换成虚拟时钟**：睡眠只推进假时钟。原因是第 2 条的循环复查配上第 1 轮“睡眠换成不睡”的夹具会空转到真实时钟走过 1.3 秒为止（主会话在副本里抓到：新文件跑了 79 秒、其中一条用例 4.9 秒）。
5. **P3**：睡眠在锁外有了用例；DEVLOG 改成“整轮取数的硬上限是 300 秒，所有数据源共用一个截止时间”；卡上登记、`task.md` 把打桩文件的数目改回 6 个（第 1 轮复审指出主会话上午的“更正”反而改错了）。
6. **没有做、也没有改的**（第 1 轮复审“未覆盖”里的几条，主会话认可并写进了文档；你若不认可就算发现）：线程在放行之后被拖晚的残余（见上）；在途请求数没有上限（东财响应接近超时时在途可以到十几个，高于卡面引用的并发 10）；被持续拒绝后没有全局冷却；`Retry-After`；跨进程；复用 Keep-Alive 会话；`cn_eastmoney_financial_provider.py` 不在本卡范围；AST 读法不防故意绕过；后端与调度器没有重启。

## 三、你自己要重跑的门禁（全部带护栏）

配方同第 1 轮（`reviewer-brief-r1.md` 第三节）：`rsync` 工作树到 `mktemp -d` 的副本（带候选），`PYTHONPATH` 指向副本里的 `docs/task_runs/DATA-015-R1-20261217-044318/guard`，在副本里断言 `tradingagents.dataflows.providers.cn_astock_provider.__file__` 落在副本内。

1. 新文件（主会话：**84 passed**，拦下 0 次）
2. 卡的门禁，`gate-files.txt` 15 个文件（主会话：**884 passed, 2 skipped**，拦下 28 次）
3. 相关回归，`related-files.txt` 58 个文件（主会话：**2 failed, 3064 passed, 2 skipped**，拦下 63 次；两条失败同第 1 轮，干净 HEAD 上就红）
4. `git diff --check`；三个文件各自 `python -m py_compile`
5. 全量（两层断网，最终候选）：主会话在副本里对第 2 轮候选跑过（两层断网，`proto/full-candidate-r2-proto.txt`，12:28 至 12:35）：`23 failed, 15855 passed, 21 skipped in 416.05s`，拦下 643 次；失败集合与同一天干净 HEAD 对照（`proto/full-base-proto.txt`，`23 failed, 15771 passed, 21 skipped`，拦下 643 次）逐条相同，15855 就是 15771 加新文件 84 条。你要不要自己再跑一遍由你定。

每次运行都要确认输出里有 `TA_NONET_GUARD: effective` 那一行；没有就不要继续。要自己跑全量就照 `proto/full_proto.sh.txt` 的做法，避开 14:00 到 18:00。

## 四、必须做的检查

1. **第 1 轮的三条 P2 是否真的收口**：逐条对应上面的 1–3，用你第 1 轮的探针与变异重做（持锁睡眠、六种绕过写法、三个线程探针、JSON 拒绝体下各方法的返回），报出现在还成不成立。
2. **返工有没有引入新问题**，尤其：
   - 抛 `HTTPError` 之后有没有哪条路径让它漏到没有 `try/except` 的地方（把每个调用 `_em_get` 的函数、每个调用这三个内部东财函数的函数、`interface.py` 的包装、`tradingagents/graph/data_collector.py` 的取数都走一遍）；有没有下游按文字消费失败文案的地方会被 `HTTPError: Eastmoney answered 403 3 times in a row: https://…` 这句影响（`_FAILURE_RESULT_PATTERNS`、`_infer_source_status`、兜底触发条件、`source_catalog` 的字段）；卡面“禁止修改返回内容契约”——把拒绝体是 JSON 的 429/403 从“正常无数据”变成失败文案，算不算改了契约、该不该由这张卡来做，请明确给判断。
   - 循环复查：有没有空转或死循环的输入（睡眠不推进时钟、`wait` 是极小的正数、浮点边界、时钟回拨）；公平性（多个线程反复一同醒来时会不会有线程一直抢不到）；真实的 `time.sleep` 与 `time.monotonic` 组合下有没有问题；你第 1 轮的三个线程探针现在的结果。
   - AST 读法：误报（以后正常的改动会不会被它拦住）与漏报（再想几种写法：`functools.partial`、`importlib`、把方法赋给变量再调、`__import__`……），对照文件头声明的边界判断是否可接受；`TRANSPORT_NAME` 这条正则把什么名字当成传输层，会不会把普通变量（比如 `http_headers`）算进去。
   - 虚拟时钟夹具：对整套测试的影响（有没有用例依赖 provider 里的真实时间；`TestTheRealClock` 是否仍在走真实路径；要是有人只把睡眠换掉而没换时钟会怎样）；`_em_next_at` 置 0 是否必要。
3. **既有 provider 测试不变**：`git status` 里没有任何已跟踪的测试文件被改（除了 `tests/conftest.py`）；打桩的 8 个文件桩还接得到请求。
4. **用例是否空转**：主会话这轮做了 32 个变异（`proto/mutation-r2.txt`），全部变红，含你第 1 轮的六种绕过写法各一个、把拒绝到底的响应原样交回去（29 条红）、睡前一次性分配槽位且睡醒不复查（第 1 轮的写法，3 条红）、持锁睡、下一次时间不按当前时钟累加、去掉夹具（那条用例变红，整个文件跑了 3 分 26 秒）、夹具换回“不睡”（变红，76.69 秒）。你自己至少重做十个，并找主会话没想到的。
5. **时序用例的稳定性**：真实时钟那条（下限 0.1 秒、上限 5 秒）与“没有假时钟时不真等”那条（上限 1 秒），忙时会不会假红假绿。
6. **对线上的影响**，按改准后的说法再核一遍：整轮取数的 300 秒硬上限；Tushare 不可用时一轮多等多久；被持续拒绝时每个请求约 6 秒、之后报失败文案；并发数没有上限。
7. **离线性与数字**：新文件拦下 0 次；门禁 28 次；相关 63 次；候选新增或改动的用例有任何一次外连尝试，就算发现。
8. **文档与事实**：`task.md` 第 7 至 9 节、TASKS.md 本卡的“登记”与“复审记录”、DEVLOG 本卡条目里的说法与数字，能不能从原始输出与代码对上；第 1 轮指出的三处文档错误是否改准；有没有新的把没实测的事写成事实的地方。
9. **既有约束**：没有调用模型；`.zcode/rules/` 没有改；prompts 没有改；生产数据库、`eval_results/`、`logs/` 没有被碰。
10. 三个视角再走一遍：实现者；用户操作（Tushare 可用与不可用；盘中分析等多久；东财封禁期间做分析，用户看到的是什么）；风控与数据真实性（被拒绝的请求现在报什么；有没有哪条路径还会把拒绝当成数据）。
11. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

同第 1 轮（`reviewer-brief-r1.md` 第五节）：不访问网络与真实模型接口，所有 pytest 命令带 `-p nonet_plugin`，护栏不放行任何地址；只读，实验只在 `mktemp -d` 的副本里做；在仓库工作树里不跑任何测试；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件与 `tradingagents/portfolio/`；`.zcode/rules/` 下的文件不改。

## 六、报告格式

同第 1 轮：第一行只写 PASS、FAIL、UNKNOWN 之一；三节：门禁、发现、未覆盖；方括号级别标签只出现在发现行的行首；除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头。第二节第 6 条列的“没有做”的事项，核实后仍成立的放在“未覆盖”里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-20 中午，本机时间 12:37，不在每天 14:00 到 18:00 的时段内；如果你到 13:35 还没做完，停在安全点，把做到哪一步写清楚交回来，不要跨进 14:00。孟本人在主会话里与这张卡有关的话只有 2026-12-20 10:16 的“继续开发”；领卡、两轮实现、第 1 轮复审后的返工与这一轮复审都是规则里的既定步骤（第 1 轮判 FAIL 后“修复后重新测试、重新派发复审，最多两轮”的第 1 轮），孟没有再说别的，是否算数由你自己判断。
