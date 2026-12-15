FAIL

**门禁**

复审对象与工作树一致：三个被审文件在副本里与工作树逐字节相同（测试文件 sha256 `57550d98…`，与主会话 scope 快照相同）。复审前后工作树指纹一致（HEAD `d70c6f7`，`git status --short` 八行不变，`git diff | shasum -a 256` 前后都是 `7b3a3af8…`，暂存区为空）。生产库 mtime 未变（tradingagents.db 2026-09-30、tradeflow.db 2026-12-08）。

1. 门禁 1，副本里跑：`PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python bash scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py -q`。退出码 0，最后一行 `215 passed in 37.02s`。
2. 门禁 2，工作树里只读跑：`git diff --check`。退出码 0，无输出。
3. 门禁 3，副本里跑：`python -m py_compile` 两个模块。退出码都是 0。

我自己的探针（脚本与原始输出都在 `/tmp/ta-review-1208-003-files.UsJARj/`，三个临时副本已删）。重建办法：按说明的 rsync 建副本，把探针脚本拷到副本 `tests/` 下，经 `isolated_pytest.sh <文件> -q -s -W ignore` 跑。同一探针在“两个模块换回 HEAD”的基线副本上跑一遍做前后对照。

- 真实库矩阵（`probe_reallib.py`，66 个场景，httpx.MockTransport，生产构造参数）：首个分片之前，429 请求 4 次且 `on_chat_model_start` 4 次；500/502/503/504/408/409/ReadTimeout/WriteTimeout/PoolTimeout/ConnectError 都是请求 2 次；400/401/403/404/405/410/413/422/301/307 都是请求 1 次；404 配瞬时文案请求 1 次，429 配致命文案请求 4 次（状态码优先）。基线里全是请求 1 次，唯 403 配 "rate limit 429 timeout" 文案请求 4 次（旧行为按文案误重试，已修）。已交出分片之后断流抛 `httpx.ReadError`，请求 1 次，与基线相同。
- 截断元数据：标准流、智谱风格（首分片只有 role、带 `reasoning_content` 的分片、`finish_reason` 分片）、带空 `choices` 用量分片的流，`finish_reason` 都进了 `response_metadata`，标注出现，`stop`/`tool_calls`/`sensitive`/`content_filter` 不标注。
- SDK 代劳对照：不传 `max_retries=0` 时同一个"429 一次后成功”也是请求 2 次，但 `on_chat_model_start` 只有 1 次、退避是 SDK 自己的（0.40 秒）；新用例断言 `sleep == [call(1.0)]` 且替身与生产实例的 `max_retries` 对齐，把这条堵住了。
- 真实节点（`probe_nodes.py`，市场分析师、多头研究员、激进风控、交易员、研究总监，LLM 由生产 `get_llm()` 产出后只换传输层）：完整输出前后逐项相同；截断时报告字段以标注结尾、无崩溃；`429 后截断` 请求 2 次、退避 1 秒；`429 一直` 请求 4 次、退避 1/2/4 秒后抛出；基线这两种都是请求 1 次直接抛。
- 解析差分（`probe_parsers.py`，25 段截断文本 × 22 个下游函数，552 对）：`_is_data_insufficient`、`_has_gate_failure`、`_infer_research_direction`、`_extract_decision_keyword`、`_extract_decision_semantics`、两个 `extract_verdict`、置信度与价格正则、`extract_tagged_json`、风控裁决 verdict、意图解析正则加标注前后全部相同；差异只有正文里多了标注，以及下面第一条发现里的空正文。
- 取消与提前退出（`probe_cancel.py`、`probe_cancelcause.py`）：等首字节时取消、流中途取消、退避中取消，`CancelledError` 都原样传播、请求 1 次、响应体关闭，与基线相同。我第一版探针用协程冒充响应体，得出“取消被转成 APIConnectionError 并重试”，是替身缺陷造成的假阳性，已撤回。消费者 `break` 或抛异常时 `on_llm_error` 从 1 次变 0 次，无警告；仓库里没有依赖回调计数的代码。
- 其它回归：同步 `stream()` 没动（429 直接抛、无标注，与基线相同）；同步 `invoke` 的 DEBUG 日志含标注并有 WARNING；MiMo 两个模型都产出 `UnifiedChatOpenAI`、`max_retries=0`、重试与标注生效；`TA_MAX_CONCURRENCY` 的 None/空白回 3 无告警，3.5/three/0/-2/1e3/0x10/超长数字回 3 并告警，16 线程首次创建拿到同一个对象。
- 变异（`mutate.py`，30 个，覆盖重试判断、首个分片前后、截断判定、环境变量解析、替身与生产的 `max_retries`）：30 个全部被新测试文件杀死。

任务卡更正站得住：原卡的两项（截断标注、重试范围）在 agents 全走 `astream`、`max_retries=0` 的前提下盖不到任何一份报告，补 `astream` 是让原卡生效而不是扩大；并发信号量明确没扩大并留给孟另定；“允许修改”从开放描述收成封闭清单，是收窄。更正后卡上的要求逐条都有实现，只有 DEVLOG 还没写环境变量说明。另需孟知道：全部 agent 走 `astream`，所以 `TA_MAX_CONCURRENCY` 管不到 agent 的模型调用，只影响同步 `invoke`（信号处理、`api/main.py` 三处）。

**发现**

- [P1] tradingagents/agents/managers/research_manager.py:69-73 — 正文为空的截断报告（思考阶段就撞到长度上限）经 `openai_client.py:113` 变成只有标注的非空文本，绕过这里的 `if not text: continue`，被 `extract_verdict` 计成一张“中性”票并进入共识块，等于把失败写成了中性；证据：节点探针 `length_thinking_only / market_analyst` 在改动后 `market_report` 以标注结尾（基线为空）；`probe_consensus.py` 直接调 `_build_consensus_block`，7 个场景 6 个变化——“2 看多 + 5 空”从无共识块变成“多数方向：中性（5/7），market_analyst + sentiment_analyst 孤立偏多，已降权”，“4 看多 + 2 看空 + 1 空”的少数派从“偏空 2 份”变成“中性 1 份”，两份看空的分歧提示消失，“6 看多 + 1 空”从无共识块变成凭空的“少数方向中性，已降权”；新用例 tests/test_upstream_1208_003_llm_resilience.py:593 把 `extract_verdict(notice) == ("中性", "低")` 固定为期望，601-624 行只测非空正文，没有空正文用例；同一机制在 tradingagents/graph/signal_processing.py:697-698 上表现为 `has_position` 为 True 或 None 时空文本的 HOLD 变成 UNKNOWN（主链路的决策文本总带诊断块，未单列）；verified
- [P3] tests/test_upstream_1208_003_llm_resilience.py:274-376 — 走真实库的用例只覆盖“429 一次后截断”与非流式截断，超时、连接错误、408/409、5xx、4xx 不重试、首个分片后断流都只有 `_FakeAstream` 直接抛异常的替身级用例；证据：我的真实库矩阵里这些路径现在行为正确（上面门禁），但异常类型由 openai 2.26.0、httpx 0.28.1、langchain-openai 1.1.9 决定，库升级后替身用例不会变红；verified
- [P3] tradingagents/llm_clients/rate_limiter.py:107-108 — 异步信号量创建时没有把解析值写回 `_max_concurrent`，之后线程信号量会重新读环境变量或取显式值，两个信号量可能不一致（改动前恒一致）；证据：`probe_regress.py` 输出 `async created under env=5, env changed to 7, thread created` 得 `"async": 5, "thread": 7`；verified
- [P3] tradingagents/llm_clients/openai_client.py:103-110 — 服务端在 `[DONE]` 之前干净关闭连接时，流被当作正常结束：无异常、无 `finish_reason`、不标注，静默的半截正文依旧；证据：真实库场景 `mid:clean_EOF_before_DONE_no_finish_chunk` 改动后与基线都是 `OK content=['', '前半段', ''] notice=False`；不在卡的范围（卡按 `finish_reason` 判定），属断流缺口；verified
- [P3] tradingagents/llm_clients/openai_client.py:104-107 — 带 `finish_reason` 的分片若 `delta` 为 null 或缺 `delta` 键，langchain-openai 1.1.9 整片丢弃，截断不标注；证据：场景 `fr:finish_delta_null` 与 `fr:finish_delta_key_missing` 都是 `notice=False`，与基线相同；真实提供方是否这样发未验证；verified
- [P3] tradingagents/graph/setup.py:33-34 — 空的基本面报告原本跳过 FUND-004A 门禁，只有标注的报告会进门禁并可能被整篇替换成“基本面语义门禁已触发”，截断标注随之丢失；证据：`probe_fundgate.py` 空文本返回 `{}`，只有标注时返回替换后的 `fundamentals_report`、`is_valid: false`、2 个 blocker（探针的数据池是空的，真实数据下的判定未验证）；方向偏保守；verified
- [P3] tradingagents/llm_clients/rate_limiter.py:291-320 — 新增的 `astream_with_retry` 与 `openai_client.py:93-113` 的 `astream` 没有 `# [UPSTREAM-1208-003] llm_resilience` 标注注释，标注只出现在 rate_limiter.py 的 29、124、128 行和 openai_client.py 的 17 行；证据：`grep -n "UPSTREAM-1208-003"` 两个模块共 4 处；verified
- [P3] docs/DEVLOG.md:1 — 卡要求环境变量说明写进 DEVLOG，当前 DEVLOG 没有本任务条目；证据：`git status --short -- docs/DEVLOG.md` 无输出，`grep -n "TA_MAX_CONCURRENCY" docs/DEVLOG.md` 无匹配；verified

**未覆盖**

- 真实提供方（智谱、MiMo、DeepSeek）的真实流格式与错误形态未实测：不访问网络，全部是按文档形态构造的替身响应。`delta` 为 null 的提供方、流中途的 SSE error 事件在真实环境下的样子未知。
- 流中途的 SSE error 事件只做了信息性观察：首个事件是中文“您的API调用频率过高”或“模型推理超时”的 `openai.APIError` 不会重试（请求 1 次），英文 "rate limit" 文案会重试；是否该重试不在卡的范围，未列为发现。
- 前端显示按代码推断：`frontend/src` 没有“输出被截断”的特殊处理，标注会作为报告最后一段普通文本显示；真实浏览器、SSE 与“停止”按钮未实测。
- 截断的最终交易决策仍按正文解析成 BUY/SELL/HOLD，标注不参与任何门禁（差分里 `_extract_decision_keyword` 加标注前后相同）。这是卡的范围决定，是否要把截断决策降级为等待或人工复核需孟另定。
- 邮件、飞书导出里各自的 `_extract_verdict` 与报告服务正则相同但未单独跑差分；通知推送对标注的渲染未看。
- LangSmith 或 LangGraph tracer 下每次重试多一个 run 的外观未看。
- 主会话的 25 个变异与五个节点前后对照未重跑，只参考了它搭节点的办法。
- 全量测试、Anthropic 与 Google 客户端路径按规则没有跑，也不在范围。
- 第一条发现里“空正文截断”在现网的发生率没有数据，卡自己也写明没有实测过是否真的发生过截断。