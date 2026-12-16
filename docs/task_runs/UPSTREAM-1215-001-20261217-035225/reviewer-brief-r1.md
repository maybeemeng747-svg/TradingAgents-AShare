# 独立复审派发说明 r1 —— UPSTREAM-1215-001（UPSTREAM-1208-003 复审留下的用例缺口与已知边界补修）

## 一、复审对象

相对 HEAD（`3fab0f9`）的未提交 diff。代码两个路径，都是测试：

- `tests/test_upstream_1208_003_llm_resilience.py`（只改了一条用例，指纹见 `round1/target-sha256.txt`）
- `tests/test_upstream_1215_001_llm_resilience_followup.py`（新文件，16 条）

`tradingagents/` 下没有任何文件被改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡的状态、登记、复审记录）、`docs/DEVLOG.md`（本卡条目，含三条已知边界的现状；第 1 轮结论与入库两处是占位符）、运行档案 `UPSTREAM-1215-001-20261217-035225/`（主会话的自述，不是证据；`task.md` 第 2 节是五处补了什么，第 3 节是原型验证，`round1/` 是两个文件的副本，`proto/` 里是门禁与变异的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-001:`。卡面写明只补用例、不改行为。这是第 1 轮复审：PASS 就入库（本地提交，不 push），FAIL 就返工再复审（最多两轮）。领卡时没有用 `claim --run-dir`（它只按 pick order 选卡，会选到 `DATA-015-R1`），直接用 `write-status` 记的状态；换序的说明在那张卡的登记里。越过 pick order 是否合乎流程由你判断，放在“未覆盖”里。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. 共识断言改成有区分力的写法：另外六份报告三份偏多、两份偏空、一份中性，是一个共识；再多一张中性票共识就消失。主会话说原来的写法里 `macro_report` 根本不在 `_ANALYST_MAP` 里、六份全算中性；所以候选把 `macro_report` 换成了在表里的 `game_theory_report`（`_ANALYST_MAP` 共七项）。
2. 信号量首次创建的并发用例（三条）：异步侧——四个线程、四个事件循环同时首次调用 `_get_async_semaphore()`；线程侧——四个线程同时首次调用 `get_semaphore()`；两侧同时——三个线程建线程信号量、一个事件循环建异步信号量。替身把 `Semaphore` 换成构造前睡 0.2 秒的版本，但只换给 `rate_limiter` 看的那一份命名空间（不改 `threading.Semaphore`、`asyncio.Semaphore` 本身）；断言无死锁、各只创建一个、拿到的是同一个、上限一致。主会话把两个并发用例类各单独连跑了 20 次，全过。
3. 分块列表正文：`invoke` 不标注、正文原样、日志写明原因（两条，其中一条走真实库加假传输）。
4. 只有空白、标点、VERDICT 注释的截断：追加标注，解析结果与计票结论和不带标注时相同（三种）。
5. 走真实库的边界：四种超时在首个分片之前各重试一次；连续两次超时重试一次后抛出；流中途的 SSE error 事件原样抛 `openai.APIError` 不重试；空响应体原样抛 `ValueError` 不重试。客户端按 `OpenAIClient.get_llm()` 的生产参数构造。
6. 原型数字：卡的门禁改动前 `144 passed`、改动后 `160 passed`；10 个变异全部变红。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_upstream_1215_001_llm_resilience_followup.py`（主会话在副本里是 `160 passed`）
2. 两个文件各自 `python -m py_compile`
3. `git diff --check`

## 四、必须做的检查

1. **只动了测试**：`tradingagents/llm_clients/` 下（`openai_client.py`、`rate_limiter.py`）一个字节都没变；旧测试文件相对 HEAD 只有一条用例变了，别的断言没有被删或放松。
2. **卡面点名的变异要能跑出来**：(a) 让标注漏进空答案（例如把 `astream` 截断分支里的 `if has_text` 改成恒真）——本卡改的那条用例变红；再把这条用例里的 `assert report == ""` 删掉、或把共识断言删掉，它各自仍然变红。(b) 去掉 `_get_async_semaphore` 里的锁、去掉写回——异步侧并发用例各自变红；去掉 `configure_semaphore` 里的锁、去掉锁内的二次判断——线程侧并发用例各自变红。另请至少再做：把 `invoke` 改成对分块列表也标注；把 `astream` 改成不把空白算作已写出正文；让超时不再重试；让 `openai.APIError` 变成可重试。逐个确认有变红的用例并报出是哪条。主会话的 10 个在 `proto/mutation-r1.txt`，你要自己得一遍。
3. **并发用例是否可靠**：把三条并发用例各单独连跑 20 次，全过吗；和整个文件一起跑、排在别的用例后面，全过吗；线程、全局状态（`rl._async_semaphore`、`_max_concurrent`、`asyncio.Semaphore`）跑完是否还原；有没有留下未结束的线程或在别的的事件循环上创建的 asyncio 对象被再次使用的隐患。
4. **走真实库的用例是否真的在测重试逻辑**：`sleep` 被替换的那一次是 `astream_with_retry` 做的、不是 SDK 自己重试的（`max_retries=0`）；error 事件与空响应体那两条确实只发了一次请求。
5. **钉住的现状是否值得当成缺陷另立卡**：error 事件作为首条事件时原样抛、不重试，用户看到的是分析失败——这是既有行为，主会话只在 DEVLOG 里记了边界；你若认为它该在本卡之外另立卡，放在“未覆盖”里说明即可，不算本卡的发现。
6. **文档**：卡的登记、DEVLOG（含三条已知边界的现状）、`task.md` 的说法与事实是否一致；数字（16 条、144 变 160、10 个变异）对不对。
7. **既有约束**：全程离线（假传输 `httpx.MockTransport`）；`tradingagents/prompts/`、`.env*`、生产数据库没被碰。
8. 三个视角再走一遍：实现者；用户操作（这张卡不改线上行为）；风控与数据真实性（回放保护与截断标注的用例没有被放松——`UPSTREAM-1215-002`、`UPSTREAM-1215-003` 的用例都在这个旧文件里）。
9. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口**：探针里先把会发请求的客户端替换成假的（`httpx.MockTransport` 之类），或者直接在脚本里替换 socket 的 `getaddrinfo`、`connect`、`connect_ex`；探针脚本的第一步是断言护栏已经生效，不成立就中止，不要依赖 `sitecustomize` 自动加载。
- 只读；实验只在 `mktemp -d` 的临时副本里做，跑完删掉；临时文件（探针脚本、变异脚本、输出）也只放在那个目录里——不要用 `mkdir -p` 或 `tempfile.mkdtemp` 在它之外建目录或文件；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前。副本配方：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc" \
  bash scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py \
  tests/test_upstream_1215_001_llm_resilience_followup.py -q --no-header -p no:cacheprovider   # 160 passed
```

- **在仓库工作树里不要跑测试**；工作树里 `tradingagents/portfolio/analysis/delta_log/` 下的任何文件不删、不改。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑全量测试（要跑就在临时副本里跑，并且在同一个日期内跑完）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 卡面写明只写进 DEVLOG、不在本卡改行为的三条已知边界，核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 03:56，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。
