# UPSTREAM-1215-003 运行档案（领卡之前只做了采流）

## 1. 三次真实调用的原始流（2026-12-15 19:03，领卡之前）

- 授权：孟 18:2x 说“那你就列一个卡吧，然后做 3 次真实调用的原始流”；主会话向孟说明了每家一次、共三次、失败不自动重试、每次只生成几十个 token。
- 做法：`live-stream-samples/raw_stream_probe.py`。密钥在进程内经应用自己的解析函数（`auth_service.get_user_provider_api_key`）取得后直接交给 HTTP 客户端，不打印、不落盘；数据库用 SQLite 在线备份接口从只读连接做一份临时快照，生产库文件没有被读写连接打开，快照跑完即删；记录里的错误正文与异常文案都过了一遍去密钥的替换。输出只有流的结构（每个事件的键、`delta` 的键与类型、`finish_reason`、usage、有无 `[DONE]`）和模型回复的那两个字。
- 中途出过的错：前两次运行都没有发出任何请求——第一次在查“哪个用户有密钥”那一句写错了查询；第二次读不到 `.env` 里的加密口令（脚本在仓库外，`load_dotenv()` 没按工作目录找），三家都报 NO_KEY 后跳过；第三次修好了取密钥，但脚本里的 `httpx` 是在函数内导入的，第一次调用在发请求之前就抛了 `NameError`。之后用一把无效密钥重放同一段代码路径确认就是这个原因（服务端回 401，不耗额度），修掉之后才正式发出三次请求。
- 结果：
  - 智谱 coding 端点，`glm-5.3-flash`：HTTP 200，105 个数据事件加 `data: [DONE]`；推理分片的 `delta` 是对象（`role` 加 `reasoning_content`），最后一个数据分片 `delta = {"role": "assistant", "content": ""}`、`finish_reason: "stop"`、同一个分片带 usage；没有 `delta` 为 null 的分片。首字节 1.02 秒，共 1.98 秒。
  - DeepSeek 官方 `/v1`，`deepseek-flash`：HTTP 200，34 个数据事件加 `data: [DONE]`；推理分片的 `delta.content` 是 null 但 `delta` 本身是对象；最后一个数据分片 `delta = {"content": "", "reasoning_content": null}`、`finish_reason: "stop"`、同一个分片带 usage；没有 `delta` 为 null 的分片。首字节 0.22 秒，共 0.41 秒。
  - MiMo token-plan 端点，`mimo-v2.5`：HTTP 401，`{"error": {"message": "Invalid API Key", "code": "401", "type": "invalid_key"}}`，没有样本。设置页里这把 MiMo Key 已经失效。
- 对补法的结论（已写回任务卡）：两家有样本的提供方正常结束时都在最后一个数据分片上带 `finish_reason`，所以“流正常结束却一次都没出现 `finish_reason`”对它们是可靠的异常信号，断流一的标注可以启用；MiMo 没有样本，不启用。两份样本里都没有 `delta` 为 null 的收尾分片，断流二没有证据，不再做。
- 没有取到的：长度上限处的收尾格式（两份都是 `finish_reason: "stop"`）；MiMo 的样本。
- 同一时段生产库的写入：19:03:07 `tradingagents.db-wal` 的修改时间变了，只读核对是 `user_tokens.last_used_at` 更新到 19:03:07（后端访问日志同刻有一条持仓导入试跑的页面请求），是孟在网页上操作时运行中的后端写的，与本探针无关。

## 2. 领卡（2026-12-16 20:33）

- 授权：孟 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”1208-004 入库（`13a212c`、`ff7c8f0`）之后按队列领这张。全程在 14:00–18:00 之外；不 push。
- `claim --run-dir` 选中本卡，`write-status` 记为 `in_progress — 2026-12-16 20:33 领卡（孟让连续领卡到 12-17 09:00）`。基线：`protected-before.txt`、`status-before.txt`。
- 领卡时的 HEAD 是 `ff7c8f0`；工作树里 `docs/TASKS.md` 已改（就是这次状态写入），另有两个别人留下的未跟踪文件 `docs/reviews/session-archive-20261207-*.md`，不碰。

## 3. 原型与验证（主会话，2026-12-16 20:40 至 21:4x；主会话的自述，不是证据）

做法与 1208-003、1208-004 相同：仓库外副本 `/tmp/ta-proto003.Xm2aqP`（rsync 配方，不带 `.git`、`.venv`、`node_modules`、`*.db*`、`.env*`、`logs`、`eval_results`、`dist`、`.zcode`），在副本上改、在副本上跑；目标文件由 `proto/patch_proto_r1.py.txt`（对 HEAD 的两个源文件做整段替换，每段断言旧文恰好出现一次）加 `proto/new_test_r1.py.txt` 生成，已核对与 `round1/` 的三个副本逐字节相同。

### 3.1 库的实测行为（langchain-openai 1.1.9、openai 2.26.0，`proto/probe_lib.py.txt`）

走真实库、HTTP 用 `httpx.MockTransport`：

| 流的收尾 | 库的行为 | 对本卡的意义 |
|---|---|---|
| 正文之后既没有 `finish_reason` 也没有 `[DONE]` | 不报错，流干净结束；吐 3 个分片，最后一个是空分片 | 断流一：库不给任何信号，只能靠“没出现 `finish_reason`”判断 |
| 有 `[DONE]`、没有 `finish_reason` | 同上 | 同上 |
| `finish_reason: "stop"`、没有 `[DONE]` | metadata 带 `finish_reason: "stop"` | 正常结束 |
| 空正文，或只有 `[DONE]` | `ValueError: No generation chunks were returned`（`astream_with_retry` 记为不可重试） | 首个分片之前断开走的是异常，本卡不改 |
| `delta: null` + `finish_reason: "length"` | 分片被库整片丢弃，没有截断标注 | 断流二：`base.py:1125` `if choice["delta"] is None: return None`，`finish_reason` 跟着丢 |
| `delta: {}` + `finish_reason: "length"` | 截断标注照常追加 | 不受影响 |
| `finish_reason: ""` | 库不把它放进 metadata（`base.py:1133` 是 `if finish_reason := choice.get("finish_reason")`） | 与“没出现”分不开 |
| 传输层异常断开（读到一半抛 `httpx.RemoteProtocolError`、`ReadError`、`ReadTimeout`、`ConnectionError`，`proto/probe_transport.py.txt`） | 异常原样抛给调用方，首个分片之后不重试 | 不走本卡的新分支、不标注：这是 1208-003 的既有行为，既有用例 `test_disconnect_after_the_first_chunk_is_raised_not_retried` 钉着。本卡的标注只盖“响应体正常结束、流里却没有 `finish_reason`”这一种 |
| 没有 `finish_reason` 的流里各分片的 metadata | 正文分片是 `{}`，库里收尾的空分片是 `{"model_provider": "openai"}`；`model_name` 只在带 `finish_reason` 的分片上才有 | 中断标注分片带上最后一个分片的 metadata |

### 3.2 设计

- `openai_client.py`：新增 `INTERRUPTED_NOTICE`（“\n\n【输出中断】连接在模型写完之前断开，后面没有写完；以上内容不是完整结论。”，与截断标注同样避开报告解析的关键词）、启用范围 `_INTERRUPTION_FLAG_BASE_URLS`（智谱 coding 端点、`https://api.deepseek.com`）、`_flags_interruption(base_url)`（去首尾空白、转小写；等于已知地址，或以“已知地址 + /”开头——`https://api.deepseek.com.evil.invalid/v1` 不算）、`_log_interruption`。`astream` 在截断分支之后加 `elif finish_reason is None:` 一支：已经吐出过正文且地址在启用范围内，就在末尾追加一个带中断标注的分片；否则只打 WARNING `[LLM Interruption]`，文案区分“正文为空”与“该地址不在启用范围内”。
- `trade_setup.py`：`_is_truncated_plan` 同时比对截断标注与中断标注（都按常量、都去掉开头空白），带任一种标注的方案照 1215-002 的做法降级为“等待人工复核”。这是截断标注在仓库里唯一的消费者；前端不按文字识别截断标注（查过 `frontend/src`）。
- 没做的：断流二（没有证据，卡上已收窄）；首个分片之后的重试；传输层读原始 SSE；空串 `finish_reason` 的区分（库不让看见）；MiMo 与智谱非 coding 端点的标注（没有样本）。

### 3.3 新测试文件 `tests/test_upstream_1215_003_stream_gap_flags.py`（61 条）

真实库加假传输，替身按 `OpenAIClient.get_llm()` 的生产参数构造（有用例逐项比对 `model_name`、`temperature`、`max_retries`、`request_timeout`、`openai_api_base`；推理模型不传 `temperature` 这条规则照生产写法）。断网护栏封 `socket.getaddrinfo`、`socket.socket.connect`、`socket.socket.connect_ex`，并有用例自测护栏（回环地址 1 端口）。

1. 断流一标注（11 条）：缺 `[DONE]` 又没有 `finish_reason` 的干净结束追加标注、WARNING 带模型名与地址、标注分片带 metadata；有 `[DONE]` 没有 `finish_reason` 同样标注；出现过 `finish_reason`（`stop`、`content_filter`、`tool_calls`，各有无 `[DONE]`）不标注也不打 WARNING；截断的答案只有截断标注；DeepSeek `/v1` 同样标注。
2. 没写正文（2 条）：只有推理内容就断开——正文保持为空、WARNING 写“正文为空”；一个分片都没有（把 `astream_with_retry` 换成空的异步生成器）——同样。
3. 启用范围（19 条）：`_flags_interruption` 的 15 行表（带斜杠、大小写、首尾空白、形似地址、智谱非 coding 端点、MiMo、空串、None、非字符串）；范围外的地址断开时不标注、WARNING 写“不在启用范围内”；同样的模型名换到范围外地址不标注、别的模型名在范围内地址照标注；替身与生产客户端的参数一致（两家）。
4. 真实流样本回放（5 条）：样本的事实（两家 `finish_reasons_seen == ["stop"]`、`delta_none_events == 0`、最后一个数据分片带 `stop`、末尾是 `[DONE]`）；按样本的形状回放（描述值换成长度相同的占位符）不标注；掐掉带 `finish_reason` 的最后一个数据分片与 `[DONE]` 就标注（各两条）。
5. 标注不改变解析（8 条）：`extract_verdict`、`_is_data_insufficient`、`_has_gate_failure`、`_extract_verdict`、`_extract_confidence_regex`、`_extract_decision_keyword` 对标注不敏感，标注里没有花括号、方括号、尖括号；三段决策文本加不加标注，`SignalProcessor.process_signal` 的结果相同（有无持仓各一遍）；另有一条自测——解析器对这三段文本不是都答同一个信号，上面那条比对才有意义。
6. 方案降级（8 条）：`_is_truncated_plan` 对两种标注为真（含清洗函数吃掉标注前换行的写法），对只有“中断”“截断”字样的正文、只有“【输出中断】”标题的正文为假；投资方案、交易员方案、风控正文三段里任一段带标注，`build_trade_quality_check` 都给出 `TRUNCATED_PLAN_BLOCKER` 与“等待人工复核”。
7. 真实链路（4 条）：真实的模型客户端（HTTP 是假的）→ 真实的交易员节点 → 真实的风控经理节点。交易员的流断在方案中间：方案末尾带标注、禁止交易条件带那一条、最终决策是“WAIT/等待人工复核”、报告等级带“交易方案被截断，待人工复核”、允许动作是“观察”、没有“条件候选”、决策关键词读出 HOLD（持仓 0 与持仓未知各一条）；完整的流不受影响；范围外地址断开的流不被这条规则降级。
8. 已知边界（2 条）：`delta: null` 的收尾分片（断流二）——标注落到中断标注上，方案照样降级；空串 `finish_reason`——库不放进 metadata，同样落到中断标注上。两条都是钉现状的用例，库哪天变了会变红。
9. 断网护栏自测（2 条）。

### 3.4 验证结果

- 卡的门禁（副本，`proto/gate-copy-r1.txt`）：`tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py` 加新文件，`507 passed`。
- 变异（`proto/mutation-r1.txt`，`proto/mutate.py.txt`）：19 个变异全部有变红的用例——分支去掉、不管有没有正文就标注、范围不管、前缀不带路径边界、只认完全相等、不去空白、不转小写、日志文案错、日志降到 info、标注分片不带 metadata、标注用错常量、已标注与未标注写反、按最后一个分片的 metadata 判断、只在标注时打日志、质检只认其中一种标注、不去开头空白、按关键词认、常量改名。
- 全量套件在副本里（`proto/full-suite.txt`；规则不允许在工作树跑全量）：改动前（HEAD `ff7c8f0`，另一份同配方副本）`23 failed, 15565 passed, 21 skipped`；改动后（最终候选，见 3.6）`23 failed, 15626 passed, 21 skipped`；23 条失败逐条相同。这 23 条在 HEAD 就是红的，与本卡无关：`test_auto_dev_loop_static.py` 6、`test_hy008_half_year_e2e_acceptance.py` 5、`test_auto005_db_hygiene_preflight.py` 3、`test_kb018_research_thesis_timeline.py` 2、`test_c003_short_strategy_filter.py`、`test_data025_research_report_sources.py`、`test_data027_research_source_smoke.py`、`test_decision_replay.py`、`test_hy011_half_year_metadata_sanity.py`、`test_kb009_research_attention_decay.py`、`test_trading_graph_multi_horizon.py` 各 1。其中两条在工作树里（HEAD 代码）也红，已单独核对过：`test_trading_graph_multi_horizon.py::test_graph_setup_wires_market_analyst_without_name_errors`（`tradingagents/graph/setup.py:246` `KeyError: 'create_fundamentals_integrity_gate'`，测试的替身表里缺这个工厂）与 `test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`（风控经理正文里出现“建议买入”）。其余 21 条没有在工作树里核对，副本不带 `.env`、`.git`、`.zcode`、`logs`、`eval_results`，可能是环境差异。
- 最终候选的全量复跑：见 3.5。

### 3.5 主会话中途出的错（都被断言、用例或变异抓到）

1. 补丁脚本第二段替换的锚点从 docstring 正文第一行起头，而那一行开头还有 `"""`，断言“恰好出现一次”失败；第一段已经写进去了，没有重跑整个脚本（重跑会把第一段再插一遍），而是把副本里的文件从仓库恢复、改锚点后重来。
2. 相关回归的运行脚本用了 `mapfile`，macOS 自带的 bash 3.2 没有这个命令，文件列表成了空，`pytest` 于是跑了全量（6 分 18 秒）。结果反而用上了：见 3.4 的全量对照。之后改成逐行读文件。
3. 用例“完整的流不受影响”原先断言最终动作是 `ENTER`，实际是“等待触发”——用例的状态里没有行情，别的规则（G-008 价格不可用）把动作压住了。改成断言“没有标注、没有 `TRUNCATED_PLAN_BLOCKER`、不是 WAIT/等待人工复核”。
4. 中断标注分片的 metadata 断言原先写的是 `model_name`，实测没有 `finish_reason` 的流里分片 metadata 没有 `model_name`（库只在带 `finish_reason` 的分片上放它）；改成断言带 `model_provider`。
5. 变异 M06“不去掉末尾斜杠”存活：`startswith(known + "/")` 本来就盖住了末尾斜杠，`.rstrip("/")` 是多余的——按最小实现去掉了。
6. 派复审前主会话自己发现“标注不改变解析”那组比对可能是空转（解析器若对每段文本都答同一个信号，比对说明不了什么），加了一条自测用例（探针：三段文本 × 有无持仓解出 WAIT、BUY、HOLD 三种），让实现工只换了一次新测试文件（`worker-brief-r1b.md`，60 条变 61 条），门禁 507 passed。
7. 派复审前用 AST 自查新测试文件，发现照着 1215-002 的辅助函数抄时留下了三个没用到的名字（导入 `_format_visible_execution_summary`、`format_trade_quality_check`，常量 `MARKER`）和一处多余空行；模块 docstring 第 6 条也漏了空串 `finish_reason` 那条边界。去掉、补上，让实现工又换了一次这个文件（`worker-brief-r1c.md`，仍是 61 条），门禁 507 passed，19 个变异仍全部变红。
8. 想把空串 `finish_reason` 当作“出现过”（只在没出现时才标注，更保守），用例跑出来是红的：库用 `if finish_reason := …`，空串根本不进 metadata，这段代码看不见它。撤回改动，改成钉现状的已知边界用例，写进卡的更正记录。

### 3.6 最终候选的全量复跑

- 最终候选（`round1/` 的三个文件，新测试文件 61 条）在副本里跑全量：`23 failed, 15626 passed, 21 skipped`（21:2x）；失败集合与改动前逐条相同，通过数多出的 61 条就是新测试文件。完整记录在 `proto/full-suite.txt`。
- 实现工落地后的核对（主会话）：HEAD 仍是 `ff7c8f0`、暂存区为空、`docs/` 之外只有三个路径、三个文件的指纹与 `round1/target-sha256.txt` 相同、受保护文件前后一致、工作树里卡的门禁 507 passed、`git diff --check` 无输出、三个文件 `py_compile` 通过。范围指纹 `scope-before-review-r1.txt`（DIGEST `301ebac3…`）。
- 派复审时本机时间 21:3x，后端没有已建立的连接（最后一次请求 20:00）。
- 返工后（第 2 轮候选，新测试文件 69 条，源码与上面相同）在副本里再跑全量：`23 failed, 15634 passed, 21 skipped, 236 warnings in 335.35s (0:05:35)`（22:1x）；失败集合与改动前逐条相同，通过数多出的 69 条就是新测试文件。实现工落地后的核对：HEAD 仍是 `ff7c8f0`、暂存区为空、`docs/` 之外只有三个路径、三个文件的指纹与 `round1/target-sha256.txt` 的两行及 `round2/target-sha256.txt` 相同、受保护文件前后一致、工作树里卡的门禁 515 passed、`git diff --check` 无输出、三个文件 `py_compile` 通过。范围指纹 `scope-before-review-r2.txt`（DIGEST `dffd7b1b…`）。

## 4. 第 1 轮独立复审（21:28 至 22:04）与返工

- 结论：FAIL，P2=1、P3=6（解析器原文 `FAIL P0=0 P1=0 P2=1 P3=6`，退出码 1）。复审前后的守卫一致：HEAD `ff7c8f0`、暂存区为空、范围指纹 `301ebac3…`（`scope-after-review-r1.txt`）、受保护文件（`protected-after-review-r1.txt`）。报告原文 `docs/reviews/UPSTREAM-1215-003-20261216-r1-independent-review.md`，由复审员的输出文件 `cp` 而来（15,224 字节）。复审员是全新上下文的 independent-reviewer，在临时副本里自己重跑了门禁（507 passed 两次）与全量（改动前 `23 failed, 15565 passed`、改动后 `23 failed, 15626 passed`，失败集合与 `proto/full-suite.txt` 逐条相同）。
- P2：卡的实现要点第 (4)(5) 条点名、新测试也声称的“首个分片之前就断开、一个分片都没有：不写标注、只打 WARNING”在真实库路径上走不到——HTTP 200 而响应体为空时库抛 `ValueError: No generation chunks were returned`，`astream_with_retry` 记为不可重试并原样抛出，日志只有 `[LLM Retry]`；首个分片之前的连接失败同样只走 `[LLM Retry]` 后抛出。那条用例靠把 `astream_with_retry` 换成空的异步生成器才成立（3.1 表格第 5 行其实记了库会抛异常，但没有回写到卡与文档）。实际后果是分析失败而不是放行。
- 六条 P3：(1) 新测试文件里走真实风控经理节点的用例把结论写进包目录下的 delta log（线上 C-005 读的那个目录），工作树里的 `002837.SZ.json` 在 21:27:27 被主会话的门禁改写；(2) “两条已知边界都有钉现状的用例”对空串那条不属实——只钉了结果，没有钉库的机制；(3) 断流 WARNING 原样打印 base_url；(4) 范围判断对裸域名带查询串、带 userinfo、显式端口、`http://`、尾点域名、以及 base_url 留空靠 `OPENAI_BASE_URL` 的写法判为范围外；(5) `finish_reason` 为 `sensitive`、`content_filter` 等提供方自述没写完的收尾值不标注、不告警；(6) 复审员的 36 个变异里 5 个存活（改标注文案、去掉开头换行、`has_text` 只认字符串、范围放宽到带 userinfo 的形似地址、日志级别升到 ERROR）。
- 返工（规则第 55 行给的两轮里的第 1 轮；主会话决定，不改判复审结论）：
  - 源码两个文件不动。改动只在 `tests/test_upstream_1215_003_stream_gap_flags.py` 与文档。
  - P2：那条用例换成走真实库的三种空响应（空正文、只有 `[DONE]`、只有空行），断言抛 `ValueError` 且不打 `[LLM Interruption]`——把“失败即停”钉住，而不是绕开库去测一条走不到的路径；“有分片但没正文只打 WARNING”保留（只有推理分片就断开）。卡的更正记录加第二处，`docs/LLM_API_USAGE.md` 与 DEVLOG 的说法改准。
  - (1)：新测试文件加 autouse fixture 把 `delta_check.DELTA_LOG_DIR` 指到本用例的临时目录；真实链路用例断言结论落在那里。全局隔离（`tests/conftest.py`）是 `UPSTREAM-1215-006` 的事，主会话已在副本里验证过 12 行的 fixture 能让 `test_c003_short_strategy_filter.py` 连跑三次全过。
  - (2)：空串那条用例补上“没有任何分片的 metadata 带空串”的断言——库哪天开始保留空串，这条会变红。
  - (6)：补两处用例——正文是内容块数组时照样标注、断言日志级别是 WARNING 且同一次断流只有一条。仍存活并接受的两个：中断标注改一个字、去掉开头的两个换行（用例按常量比对，文案本身是契约）。
  - (4)：范围表加五行“算范围外”的写法（带 userinfo、显式端口、`http://`、裸域名带查询串、尾点域名；带 userinfo 那一行同时钉住存活变异里的“范围放宽”），并在类说明里写明是本卡的已知边界；不改码。
  - (3)、(5)：不改码，记为已知边界；(5) 另立 proposed 卡 `UPSTREAM-1216-004`。
- 返工后的验证（副本，`proto/gate-copy-r2.txt`、`proto/mutation-r2.txt`）：新文件 69 条；卡的门禁 515 passed；25 个变异 23 个变红（M01 至 M07、M09 至 M26，没有 M08），存活的两个见上。本文第一版与 `reviewer-brief-r2.md`、DEVLOG 里把这个数写成了“26 个变异 24 个变红”，是主会话数错了；派发说明按原样保留，DEVLOG 入库前改正。全量套件见 3.6 的补记。

## 5. 第 2 轮独立复审（22:17 至 22:49）与入库

- 结论：PASS，P3=3（解析器原文 `PASS`，退出码 0）。复审前后的守卫一致：HEAD `ff7c8f0`、暂存区为空、范围指纹 `dffd7b1b…`（`scope-after-review-r2.txt`）、受保护文件（`protected-after-review-r2.txt`）。报告原文 `docs/reviews/UPSTREAM-1215-003-20261216-r2-independent-review.md`，由复审员的输出文件 `cp` 而来（14,127 字节）。复审员是全新上下文的 independent-reviewer。
- 三条建议级都没有改码，处置见卡上的复审记录：数字写错在入库前改正（DEVLOG 与本文）；测试文件 docstring 第 2 条的说法留给下次动这个文件时改准；给 `UPSTREAM-1215-006` 的交接已写到那张卡的补记里。
- 入库：见 DEVLOG 本卡条目的入库内容与入库记录。
