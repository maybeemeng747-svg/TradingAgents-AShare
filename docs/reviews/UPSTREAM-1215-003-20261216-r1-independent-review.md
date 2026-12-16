FAIL

**门禁**

全部 Python 测试都在逐字节一致的临时副本里跑（副本不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist，PYTHON 指向仓库的 .venv/bin/python，跑完已删除）。副本里另放一条探针用例确认 `tradingagents.llm_clients.openai_client` 是从副本加载的。仓库工作树里我没有运行任何 Python 测试、没有写任何文件：`git status --short`、范围指纹（DIGEST 301ebac3…）、红线指纹在复审开始与结束各核对一次，一致；HEAD 仍是 ff7c8f0，暂存区为空。

1. 六文件门禁：`PYTHON=…/.venv/bin/python scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`，退出码 0，末行 `507 passed in 13.23s`（另跑一次 `507 passed in 12.56s`）。日志里 `TA_PYTEST_PROD_DB_GUARD` 0 次。副本与工作树的三个文件 sha256 相同，且与 `round1/target-sha256.txt` 一致：openai_client.py 1dce5d64…、trade_setup.py 06d54802…、新测试文件 f5bbfafd…。
2. `git diff --check`（仓库，只读）：退出码 0，无输出。新测试文件是未跟踪文件，`git diff --no-index --check /dev/null` 也无空白问题输出。
3. 三个文件各自 `python -m py_compile`（副本）：退出码各 0，无输出。
4. 附加：新文件 `--co` 得 `61 tests collected`。
5. 附加，全量套件，两份副本（改动前是 HEAD 的两个源文件加无新测试文件，改动后是工作树的三个文件），命令 `PYTHON=… scripts/isolated_pytest.sh tests/ -q --tb=line -p no:cacheprovider`。改动前退出码 1，末行 `23 failed, 15565 passed, 21 skipped, 236 warnings in 409.57s (0:06:49)`；改动后退出码 1，末行 `23 failed, 15626 passed, 21 skipped, 236 warnings in 410.14s (0:06:50)`。两边失败集合逐条相同（diff 为空），与运行档案 `proto/full-suite.txt` 的 23 条逐条相同，无一落在门禁六个文件；护栏触发两次都是 0。

**发现**

共 7 条：二级 1 条、建议级 6 条；阻断级与高危级没有发现。

- [P2] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_003_stream_gap_flags.py:204 — 卡实现要点第 (4)(5) 条点名、并用例声称的“首个分片之前就断开、一个分片都没有：不写标注、只打 WARNING”在真实库路径上走不到：HTTP 200 而响应体为空（零字节，或只有空行）时，真实 langchain-openai 1.1.9 抛 ValueError: No generation chunks were returned，astream_with_retry 记为不可重试并原样抛出，日志只有一条 [LLM Retry] Non-retryable error，没有任何 [LLM Interruption]；首个分片之前的连接失败同样只走 [LLM Retry] 后抛出。这条用例靠把 astream_with_retry 整个换成空的异步生成器（209 行）才成立，而真实库从不产出“零分片且正常结束”的流。docs/TASKS.md:938、docs/LLM_API_USAGE.md:52 与 docs/DEVLOG.md 本卡条目里“没写正文只打 WARNING（2）”“没有吐出任何正文的流不标注、只打 WARNING”因此对零分片不成立（运行档案 task.md 3.1 表格第 5 行其实记了库会抛 ValueError、本卡不改，但没有回写到卡与文档）。实际后果是分析失败而不是放行；证据：副本里走真实库加 httpx.MockTransport 的自定义字节流，零字节与“只有两个空行”两种响应体都得到 RAISED ValueError: No generation chunks were returned，日志只有 `[LLM Retry] Non-retryable error: ValueError: No generation chunks were returned`；ConnectError 在任何字节之前是重试一次后抛出，日志只有两条 [LLM Retry]；对照“只有推理分片、无正文、干净结束”是不标注且有一条 [LLM Interruption]（正文为空），这一种子情形才真实可达；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_003_stream_gap_flags.py:460 — 新文件里走真实风控经理节点的用例（公司代码 002837.SZ）经 save_conclusion 把测试结论写进所在树的 tradingagents/portfolio/analysis/delta_log/002837.SZ.json，而线上 C-005 翻转检测读的就是这个目录，文件内没有把它指到临时目录。与 UPSTREAM-1215-002 第 3 轮报告里那条建议级发现同性质、同根因，本卡新文件没有自保，并且在真实工作树里又发生了一次；证据：工作树里 002837.SZ.json 的 timestamp 是 2026-12-16T21:27:27、正文是“同意交易员方案。…执行质检…入场区间：10.00-10.50…止损价：9.0”，301200.SZ.json 是 21:26:47，对应主会话在派复审前于工作树里跑卡的门禁；在副本里只读调用 check_delta("002837.SZ", 新结论)，新结论为看空、看多、中性三种都不触发翻转警告（测试记录被读成无方向），72 小时内真实分析该代码的真翻转会被盖住；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:944 — 更正记录称两条已知边界“都有钉现状的用例，库哪天变了会变红”（运行档案 task.md 3.3 第 8 条同样写法），对空串 finish_reason 那条不属实：tests/test_upstream_1215_003_stream_gap_flags.py:565 只钉了结果（空串收尾落到中断标注），没有钉库的机制。把库的转换函数换成会把空串 finish_reason 放进 metadata 的版本后，这条用例照样成立，因为 openai_client.py:154 的 if metadata.get("finish_reason") 对空串为假、不会记录；delta 为 null 那条（同文件 555 行）确实会变红；证据：副本里 monkeypatch BaseChatOpenAI._convert_chunk_to_generation_chunk 模拟两种未来的库，输出为 `FUTURE: keeps '' … empty-string finish -> interrupted=True truncated=False`，而 `FUTURE: keeps delta:null … delta:null + length -> interrupted=False truncated=True`；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/openai_client.py:56 — 断流 WARNING 原样打印 base_url，地址里带 userinfo 或查询串密钥时密钥明文进日志。既有第 232 行的 print 在每次构造客户端时打印同一个地址，所以不是新增的暴露面，但本卡又多了一处；证据：副本里以 https://<占位密钥>@openrouter.ai/api/v1 与 https://api.openai.com/v1?key=<占位密钥> 构造客户端并回放一条无 finish_reason 的流，各有一条 WARNING，占位密钥出现在日志正文里；同一次断流只有一条日志，级别 WARNING，完整流零条；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/openai_client.py:44 — 范围判断在几种用户真实可能填的写法下判为范围外，只打 WARNING 不标注：裸域名带查询串 https://api.deepseek.com?x=1（带斜杠的 https://api.deepseek.com/?x=1 反而算）、带 userinfo、显式端口 :443、http://、尾点域名 https://api.deepseek.com./v1。另外 base_url 留空、由环境变量 OPENAI_BASE_URL 指到 DeepSeek 时（.env.example 第 2 行写明兼容该变量），SDK 实际把请求发到 https://api.deepseek.com/v1/ 而 self.openai_api_base 是 None，同样不标注。设置页预置的两个地址，以及带尾斜杠、大小写、首尾空白的写法都能匹配，“模型名不参与判断”成立；证据：副本里对 _flags_interruption 枚举 35 个写法，上述 5 个返回 False；经 create_llm_client(…).get_llm() 构造的生产实例上 openai_api_base 与配置逐字相同（含首尾空白，不规范化），provider 为 xai、openrouter、ollama 时是各自的固定地址；设 OPENAI_BASE_URL 后 root_async_client.base_url 为 https://api.deepseek.com/v1/ 而 openai_api_base 为 None；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/openai_client.py:165 — 新分支只认“一次 finish_reason 都没出现”，提供方自述没写完的收尾值仍然静默：finish_reason 为 sensitive、content_filter、network_error、insufficient_system_resource 时既不标注也不打任何日志，带它的方案不降级。这是 UPSTREAM-1208-003 卡（docs/TASKS.md:640）写明“不在本卡范围”的取舍，本卡没有扩展，卡的已知边界里也没有列，建议另立卡；证据：副本里在启用地址上回放“正文加对应收尾分片”四种值，输出都是 flagged=False truncated=False plan_incomplete=False logs=[]，对照无 finish_reason 的同一正文是 flagged=True plan_incomplete=True 且有一条 [LLM Interruption]；提供方是否真会发这些值，仓库里没有样本，属按提供方文档的推断，代码行为已复现；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_003_stream_gap_flags.py:147 — 我做的 36 个变异里 5 个存活，新文件 61 条加 002、1208-003 两个文件共 272 条照绿：中断标注文案改字（“连接”改“链路”）；标注去掉开头的两个换行、不再独立成段；has_text 只认字符串正文（正文为内容块数组时不标注）；范围放宽到 https://任意@api.deepseek.com/v1 这类带 userinfo 的形似地址；日志级别升到 ERROR。前三个不改当前生产路径的行为（文案是否触发解析关键词的检查按常量动态进行），后两个是没有用例锁住的边界；证据：逐个变异后跑上述三个测试文件，这 5 个都是 exit=0、272 passed，其余 31 个都有变红的用例（去掉新分支 14 条变红，含两条真实链路用例；范围恒真 9、恒假 18；标注换回截断常量 9；质检只认截断 7、只认中断 48）；verified

**已记为卡的处置、核实后成立的事项**

- 断流二（delta 为 null 的收尾分片）：卡、代码、库源码一致（`base.py:1125`）。它在启用地址上现在落到中断标注并降级；正常结束若这样收尾也会被标成中断，样本两家不发这种分片（两份样本 delta_none_events 都是 0）。002 第 2 轮复审员“finish_reason 被库保留”的说法在本环境复现不出来，002 第 1 轮“识别不出”的说法与实测一致。choice 缺 `delta` 键的分片经 SDK 之后等同 delta 为 null，同样被库丢弃。
- 空串 finish_reason：卡与库源码一致（`base.py:1133`）。“钉现状”的说法见上面发现。
- 已持仓且方案不完整时的离场口径：持仓大于 0 时断流的系统动作是 WAIT/等待人工复核，允许动作仍是“持有， 止损触发， 减仓触发， 观察”，与截断标注逐行相同，待孟定。
- 质检条目文案沿用“交易方案被截断”：中断的方案在报告里显示“交易方案被截断，待人工复核”，字面原因不准，但没有出现“长度上限”之类只适用于截断的原因说明，与卡一致。
- 传输层异常断开：RemoteProtocolError、ReadTimeout、ReadError 在首个分片之后原样抛出，不重试、不标注、不打 [LLM Interruption]；[DONE] 之后的异常不抛。API 层两条路径（api/main.py:3216 多周期路径再抛；3532 单周期路径吞掉异常后 3541 行取 final_trade_decision 抛 KeyError）最终都落到 3657 行的任务失败，是失败即停而不是放行。这条划法可以接受。docs/DEVLOG.md 本卡条目“连接在 [DONE] 之前断开时库不报错”只对响应体干净结束成立，措辞过宽。
- 范围外地址（MiMo、智谱非 coding 端点、OpenAI 等）断流不标注只告警：卡的明文取舍，实测如此。注意设置页的“智谱 AI”预设在范围外。

**对抗探针与变异（证据摘要，均在临时副本里做）**

- 误标方向：29 种流的形状各打 5 个地址。推理加正文加 stop（带 usage）、content 为分段数组、只有工具调用、末尾 choices 为空只带 usage、[DONE] 前有空 delta 对象、带 usage 的收尾分片、stop 落在 role 与 content 为 null 的分片上、finish 为 sensitive 或 content_filter、CRLF、keep-alive 注释行，在启用地址上都不标注也不告警。会标注的只有：全流无 finish_reason（有无 [DONE] 都一样）、delta 为 null 或缺 delta 键的收尾分片、空串 finish_reason、最后一个 data 事件缺结尾空行。
- 降级链路（真实客户端到交易员节点到风控经理节点）：交易员断流在持仓 0、持仓大于 0、持仓未知三种状态下都是 WAIT/等待人工复核、报告等级行带“交易方案被截断，待人工复核”、无“条件候选”，与截断标注时逐行相同；范围外地址同样断流是 WAIT/观察、不降级。投资方案带标注、风控正文带标注（RISK_JUDGE 之后、JSON 中间、之前）都降级；风控经理的流式清洗过滤器对标注分片原样放行。
- 标注惰性：对 7 段文本、30 个解析键做差分，追加标注后只有 `_is_truncated_plan`（设计目标）与两个清洗器的返回文本不同，后者另行确认标注完整保留；其余 27 个键（裁决、决策关键词、数据不足、门禁、冲突、方向、执行动作、质检其它字段、持仓动作校验、报告服务的结构化抽取等）不变。“中断、连接、断开、写完、完整结论”在报告解析代码里没有作为输入关键词出现；frontend/src 里没有“截断”“输出中断”字样。
- 样本回放：重建的正文与样本事件数、delta 键分布、finish_reason 位置、usage、[DONE] 一致（智谱 104 个数据事件、DeepSeek 33 个），占位符按字符数等长。
- 断网护栏：本机有指向回环的代理变量，护栏对 asyncio 的 open_connection、create_connection、非阻塞 sock_connect、getaddrinfo，以及 httpx 默认客户端（有无代理）都立即抛 RuntimeError，不挂起。
- 卡与文档：diff 只落在卡的允许路径内，两个既有测试文件、prompts、rate_limiter.py 都没改；trade_setup.py 只动了 `_is_truncated_plan`。61 条、507、19 个变异（主会话档案 M01 至 M07、M09 至 M20）、全量前后数字都与事实相符。DEVLOG 本卡条目里的复审结论、入库内容、入库记录仍是占位符。

**未覆盖**

- 没有访问网络与真实模型接口。启用范围内两家在长输出、撞长度上限、内容审核、不同模型（深档模型等）下的收尾形状没有样本，“正常结束一定发 finish_reason”是从各一次、正文两个字的样本推出来的；这类误标只能靠线上的 [LLM Interruption] 日志观察。
- 前端只做了文字检索，没有启动前端看标注的实际渲染。
- 002 与 1208-003 的三个既有测试文件没有被改，我只把它们当回归跑了，没有逐条复审。
- Anthropic、Google、MiMo 客户端（范围外）的断流只验证了 MiMo 地址经 UnifiedChatOpenAI 只告警，其余没有深入。
- 全量套件只在副本里跑（不带 .env、.git），23 条既有失败没有逐条在工作树核对。
- 主会话转述的授权（孟让连续领卡到 12-17 09:00）我没有途径核实；本次复审只读，时间不在每天 14:00 到 18:00 的时段内。