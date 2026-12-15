# UPSTREAM-1208-003 运行档案

- **任务**：模型调用韧性——截断检测、重试范围、并发上限可配（P2）
- **开工**：2026-12-15 10:57。孟当天上午指示“继续下一张卡”；`claim` 第一张就是本卡。
- **允许修改**（按 2026-12-15 更正后的卡）：`tradingagents/llm_clients/openai_client.py`、`tradingagents/llm_clients/rate_limiter.py`、新增 `tests/test_upstream_1208_003_llm_resilience.py`、本任务运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- **禁止修改**：模型配置与厂商目录、prompts、强动作门禁、生产数据库、调度配置。
- **验收命令**：`scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`

## 1. 开工前核对（10:57）

- `git status --short --branch`：干净，HEAD `d70c6f7`，本地领先远端 15 个；只有两个未跟踪文件 `docs/reviews/session-archive-20261207-*.md`（孟其它会话留下的，不碰）。
- 孟是否在用 TA：后端两份日志都停在 12-14 18:14:40，没有在用。时间在 14:00–18:00 高峰段之外。
- `claim` → `UPSTREAM-1208-003`；`write-status` 写成 in_progress。第一次写成了“11:0x 开工”，实际是 10:57，随即用 `write-status` 更正。
- 为什么是这张而不是 DeepSeek 配置（`UPSTREAM-1208-013`）：013 还是 proposed，卡上写着范围与“是否恢复 V4 Pro 可选”要孟确认，领不了；003 是解析器给出的第一张 ready。
- `protected` 快照 25 行：`protected-before-worker.txt`；`git status --short`：`status-before-worker.txt`。

## 2. 读代码发现的事实（10:58 至 11:12）

1. **主分析路径不走重试，也不走并发信号量。** 7 个分析师、多空研究员、三个风控辩论、研究总监、风控经理、交易员（`tradingagents/agents/` 下 14 处）和意图解析的流式取数（`api/main.py:5682`）都是 `async for chunk in llm.astream(...)`；`UnifiedChatOpenAI` 只重写了 `invoke` 和 `ainvoke`。走 `invoke`/`ainvoke` 的只有 `graph/reflection.py:42`、`graph/intent_parser.py:681`、`graph/signal_processing.py:714`、`api/main.py:5800/6691/6743`、`api/services/report_service.py:1168`（预热、配置探测等）。构造时又传了 `max_retries=0` 把 SDK 自带重试关掉。结论：分析进行中一次 429 或连接错误会直接抛给 agent，卡上原来的 (1)(2) 两项即使做了，也盖不到任何一份报告。
2. **日志可见性。** `/tmp/tradingagents-backend.err` 里有 12-14 18:05 的 `[LLM Retry] 429 error (attempt 1/3)…`（WARNING）与 `retries exhausted`（ERROR）各带时间戳；INFO 级的 `[RateLimiter] Thread semaphore initialized` 没有出现。所以截断与非法环境变量的提示要用 WARNING。
3. **库的行为**（langchain-openai 1.1.9、langchain-core 1.2.28、openai 2.26.0、httpx 0.28.1，读的是 `.venv` 里装的源码）：
   - 非流式：`base.py:1518-1522` 把 `finish_reason` 放进 `generation_info`，再进 `AIMessage.response_metadata`。
   - 流式：`base.py:1133-1134` 只在有 `finish_reason` 的那个分片上放进 `generation_info`；langchain-core `chat_models.py:727` 把它并进 `AIMessageChunk.response_metadata`。流结束时核心库还会补一个空分片，它的 `response_metadata` 是 `{"chunk_position": "last"}`（`chat_models.py:748-763`）。
   - 流式的 HTTP 请求发生在第一个分片之前：`base.py:1586` `response = await self.async_client.create(**payload)` 在任何 `yield` 之前；出错时核心库只做 `on_llm_error` 然后原样 `raise`（`chat_models.py:764-777`），`_handle_openai_api_error` 也是原样 `raise`。所以“首个分片之前重试”在库这一层是成立的。
4. **报告解析靠关键词。** `graph/signal_processing.py` 的 `_is_data_insufficient`（数据不足/缺失/不全/有限、无法/未能…判断、证据不足）、`_has_gate_failure`（Strong Action Gate 未通过、系统动作…、未持仓…）；`agents/utils/agent_states.py` 的 `extract_verdict`（`<!-- VERDICT: {...} -->` 注释）；`api/services/report_service.py` 的 `_extract_verdict`、`_extract_confidence_regex`（置信度：N%）。标注的措辞必须避开这些词。
5. **没有别的牵连。** 仓库里没有任何地方读 `chunk_position`；没有用 `with_structured_output`；各分析师都把流式分片当纯文本拼接（`full_content += content`）。
6. **运行中的后端不带 `--reload`**（`ps` 看到 `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000`），工作树里改 Python 文件不会影响正在跑的服务；改动要重启后端才生效。

## 3. 任务卡更正（11:29）

原卡是 2026-12-08 起草的，把调用路径当成了 `invoke`。按卡的本意（模型调用韧性）更正，只改文档：

- “描述”补第 (4) 条，写明上面第 1 条事实。
- “实现要点”重写为四点：截断（三条路径、写进正文、措辞约束、范围只限长度类结束原因）；重试（状态码优先、408/409/连接类、新增 `connection` 类别、总耗时有上界）；`astream` 首个分片前重试、之后不重试、不接入信号量；环境变量的优先级与非法值处理。
- “允许修改”去掉“报告落盘或日志位置”（标注写在消息正文里，不需要动它们），加上新测试文件。
- 实现工第一轮之后又收掉一处：主会话原本顺手把 `.env.example` 列进了允许修改，想让模板里多一行说明；守卫脚本 `scripts/subagent_guard.py` 把 `.env.*` 列为任务期间不得变动的红线，还拒绝读它的内容做指纹。不绕这道闸——`.env.example` 已恢复为 HEAD 内容，不纳入本卡，环境变量的说明放在代码注释、卡与 DEVLOG 里。
- “验收方式”写明命令与要覆盖的点；“预计耗时”按 90 分钟；加一条“更正记录”。
- 更正后的任务池在临时副本上用解析器读过：356 张卡，没有阻断问题，没有元数据非法的卡。

没有扩大到的地方：`astream` 的并发上限（会让分析变慢，也有嵌套调用死锁的风险，留给孟定）；`sensitive`、`content_filter` 等非长度类的异常结束原因。

## 4. 方案与取舍

- **截断标注写进消息正文**，不另建登记表、不动报告落盘。agents 把分片正文拼成报告，正文里带了标注，报告就带了；前端与飞书、邮件导出都读同一份正文。另一种做法（客户端登记截断事件、落盘时附注）要跨模块传运行标识，超出允许修改的范围。
- **`astream` 只在首个分片之前重试。** 连接失败与 HTTP 状态错误都发生在请求阶段；已经交出分片之后调用方已经消费了一部分，透明重试会重复输出，所以照原样抛。流式路径不接入并发信号量，和改动前一致。
- **状态码优先于错误文案。** 这是“按 OpenAI SDK 的同一套判据”的直接含义：SDK 只看状态码与异常类型。原实现里 401 的报错只要文案里碰巧有 `timeout` 就会被重试。没有状态码时先按异常类型（openai/httpx 的连接与超时异常、内置 `ConnectionError`/`TimeoutError`），再按文案。
- **新增一个 `connection` 类别**（连接类错误与 408/409），重试 1 次、等 2 秒；原有三类的次数与等待不变。各类别各有预算，总量有上界：最多 7 次尝试、累计等待 12 秒。
- **重试的判断抽成一个 `_plan_retry`**，同步、异步、流式三个循环共用；原先两个循环里各有一份相同的判断，再加一份流式的就有三份。两个 `retries_done` 字面量改成按 `RETRY_CONFIG` 生成，免得新增类别时漏改出现 `KeyError` 盖掉原始错误。
- **环境变量在首次创建信号量时读取**：显式调用 `set_max_concurrent`/`configure_semaphore` 优先，其次 `TA_MAX_CONCURRENCY`，最后缺省 3；空白视为未设置；非正整数回退缺省并告警。后端用 `load_dotenv()`，写进 `.env` 即可，不用改 launchd（`.env.example` 不改，见第 3 节）。

## 5. 主会话在仓库外副本上的预先验证（11:12 至 12:08）

副本在 `/tmp/ta-proto003.*`（不含 `.git`、`.venv`、数据库与 `.env`），测试走副本自己的 `scripts/isolated_pytest.sh`。

- 基线：三个模块 untouched 时 `test_llm_rate_limiter.py`、`test_mimo_client.py`、`test_deepseek_v41_upgrade.py` 88 条全过（第一次少拷了 `frontend/`，有一条读前端文件的用例报找不到文件，补上后通过）。
- 原型：两个模块改完、新增测试文件后，七个测试文件 208 条全过（新文件 81 条）。既有的 `tests/test_llm_rate_limiter.py` 一行没改也全过。
- 新用例放到改动前的两个模块上：55 失败、21 通过。通过的 21 条都是“行为不变”的守卫（400/401/403/404/422 不重试、超时/429/5xx 的分类、非截断输出不动、没有元数据的结果不报错）。
- 用假 HTTP 传输（`httpx.MockTransport`）走真实库的离线用例：第一次请求回 429，重试后拿到 `finish_reason: length` 的流，分片依次是“前半段”“后半段”、空的收尾分片、标注分片，标注分片带着 `model_name`；非流式返回 `finish_reason: length` 的 JSON 时 `invoke` 的正文末尾带标注。
- 原型过程中自己踩到并修掉的三处：常量名拼写不一致（`DEFAULT_MAX_CONCURRENT` 写成了 `…_CONCURRENCY`）；收尾分片的 `response_metadata` 是 `{"chunk_position": "last"}`，不是空的，“保留最后一个非空元数据”的写法会把模型名丢掉，改成逐片合并；一条参数化用例把“401 立刻抛出”写成了期望成功。
- 变异抽查（脚本 `main_mutate.py`，结果 `main-mutation-r1/r2/r3-results.txt`）：25 个变异最终全部变红。第一轮两个问题：M03 的锚点写错没跑上（修正后变红）；M05“去掉按异常类型识别连接错误”存活——所有用例的文案都能被模式命中，补了两条“只有类型能认出来”的用例（`ConnectionAbortedError(53, "Software caused connection abort")`、空消息的 `TimeoutError()`）后变红。第二轮 M23“环境变量名拼错”存活——用例用的是模块常量而不是对外承诺的名字，把用例改成字面量 `TA_MAX_CONCURRENCY` 并加一条断言后变红。第一轮脚本还把捕获日志里以 `ERROR` 开头的行误记成失败用例，第二轮修正。
- 仓库里没有留下任何实验文件；最终入库的三个文件与指纹在本档案的 `round5/` 下，`round1/`（原名 `target/`）、`round2/`、`round3/`、`round4/` 是前几轮用过的版本。
- **12:02 自查发现并修掉的一个验证漏洞**：两条走真实库的用例与主会话的 agent 探针，构造模型实例时没带 `max_retries=0`，而生产里 `OpenAIClient.get_llm()` 是带的。不带的话 openai SDK 缺省自己重试 2 次，于是把改动前的模块换进副本跑探针，五个节点也都显示“重试了 2 次”，对照是假的。修正：替身改用与 `get_llm()` 相同的参数；加一条“替身与生产构造逐项一致”的用例；重试用例加断言“`asyncio.sleep` 恰好调用一次、参数 1.0”。修正后把改动前的两个模块换进副本重跑：真实库的两条用例变红（第一个 429 直接抛 `openai.RateLimitError`；非流式没有标注），新代码上新文件 88 条全过。
- **接到真实 agent 节点上的对照**（`probes/main_agent_nodes_probe.py`，输出 `probes/main-agent-nodes-probe-result.txt`）：市场分析师、多头研究员、激进风控、交易员、研究总监五个真实节点，走真实库与假 HTTP 传输（第一次请求 429，之后是 `finish_reason: length` 的流，带思考分片）。改动前五个节点全部在第一个 429 处抛 `RateLimitError`；改动后每个节点 2 次请求，日志里有 `[LLM Retry] 429 error (attempt 1/3)` 与 `[LLM Truncation]`，输出字段（`market_report`、`investment_plan`、`trader_investment_plan`、辩论历史与当前发言、`judge_decision`）末尾都带标注。

## 6. 实现工四轮与主会话核验（11:47 至 12:11）

- **r1（11:47 派，11:49 回）**：说明 `worker-brief-r1.md`，四个文件整体替换为 `target/` 下的内容。返回第一行 PASS：指纹一致、208 条全过、`git diff --check` 无输出（约 29 万 token、17 次工具调用、158 秒）。主会话核验：HEAD 未变、暂存区为空、`git status` 只多四个路径、四个指纹与目标相同。
- **守卫发现一处要处理**：`protected` 快照与开工时不一致，差异只在 `.env.example` 一行（大小 2000 变成 2196）。守卫脚本把 `.env.*` 列为任务期间不得变动的红线，`scope` 与 `index` 还拒绝读它的内容做指纹。处置：不绕这道闸，把 `.env.example` 恢复为 HEAD 内容，从卡与目标里拿掉（见第 3 节）。恢复之后这一行的大小回到 2000、内容指纹等于 HEAD 的 blob（`f29788d1…`），只有修改时间与开工时不同；其余 24 行逐字节一致。
- **r2（11:52 派，11:54 回）**：说明 `worker-brief-r2.md`——恢复 `.env.example`；测试文件换成 `round2/` 的版本，多一组 6 条参数化用例（半截的决策文本带不带标注，`SignalProcessor.process_signal` 的结果相同；主会话先在副本上用 5 段半截文本乘以带不带持仓跑过，10 种组合结果都不变）。返回 PASS：214 条全过（约 32 万 token、10 次工具调用、94 秒）。主会话核验：HEAD 未变、暂存区为空、三个指纹相同、`.env.example` 指纹等于 HEAD blob。
- **主会话读 diff 发现两处不该有的改动**：`ainvoke` 的文档字符串被误写成与 `invoke` 相同的一句；`astream` 后多了一个空行。在仓库外副本上改回原样并重跑，214 条全过。
- **r3（11:55 派，11:57 回）**：说明 `worker-brief-r3.md`，只替换 `openai_client.py`。返回 PASS：214 条全过（约 34 万 token、8 次工具调用、81 秒）。
- **r3 之后的主会话核验（11:58 至 11:59）**：HEAD `d70c6f7` 未变；暂存区为空；`git status` 在 `docs/` 之外只有三个路径；三个文件指纹与 `round3/target-sha256.txt` 相同（`rate_limiter.py` `479aedcd…`、`openai_client.py` `92c0db8a…`、测试文件 `bb01960d…`）；`protected` 与 r3 之前一致；`py_compile` 通过；`git diff --check` 无输出；工作树里重跑七个测试文件 214 passed（新文件 87 条、36 个测试函数）。相对 HEAD：`openai_client.py` 加 57 行、删 1 行（import）；`rate_limiter.py` 加 162 行、删 57 行。`scope` 快照 `scope-before-review-r1.txt`，指纹 `5ca8cd2a…`。
- - **第一次复审派发（12:00）被主会话叫停（12:06）**：派出去 6 分钟后主会话发现第 5 节末尾那个验证漏洞，范围要变，用 `TaskStop` 停掉。那一次没有报告、没有判定，不计入修复轮次。停后核对：HEAD 未变、暂存区为空、`scope` 指纹仍是 `5ca8cd2a…`、`protected` 未变。
- **r4（12:09 派，12:10 回）**：说明 `worker-brief-r4.md`，只替换测试文件（`round4/`）。返回 PASS：215 条全过（约 30 万 token、6 次工具调用、72 秒）。
- **r4 之后的主会话核验（12:11）**：HEAD 未变；暂存区为空；`git status` 路径不变；`protected` 与 r4 之前一致；三个文件指纹——两个模块同 r3，测试文件 `57550d98…`；`py_compile` 与 `git diff --check` 通过；工作树里重跑 215 passed（新文件 88 条、37 个测试函数）。`scope` 快照 `scope-before-review-r1b.txt`，指纹 `52209476…`。
- 派发前后孟都没有在用 TA（后端日志停在 12-14 18:14:40）。

## 7. 独立复审派发（第 1 轮，12:12）

- 12:12 派 `independent-reviewer`（全新上下文），派发说明 `reviewer-brief-r1.md`（12:00 那次用的是同一份，之后按 r4 更新过）。派发前快照：HEAD `d70c6f7`、暂存区为空、`scope` 指纹 `52209476…`、`protected` 25 行（`protected-after-worker-r4.txt`）、孟没有在用 TA。复审期间主会话不改这三个文件，也不在工作树里跑测试。

## 8. 独立复审第 1 轮：FAIL（2026-12-15 12:41 返回）

- **守卫**：HEAD `d70c6f7` 未变、暂存区为空、`scope` 指纹 `52209476…` 未变、`protected` 未变。报告原文 `cp` 自 ZCode 记录的子代理输出：`docs/reviews/UPSTREAM-1208-003-20261215-r1-independent-review.md`（sha256 `aab2d547…`）。`parse_independent_review.py` 判 `FAIL P0=0 P1=1 P2=0 P3=7`，退出码 1。约 954 万 token、97 次工具调用、29 分钟。
- **复审员自己做的**：真实库 66 个场景的矩阵（生产构造参数）、截断元数据的四种流形态、“SDK 代劳”对照（不传 `max_retries=0` 时请求也是 2 次，但 `on_chat_model_start` 只有 1 次）、五个真实节点（LLM 由生产 `get_llm()` 产出后只换传输层）、25 段截断文本乘 22 个下游函数共 552 对解析差分、取消与提前退出、其它回归、30 个变异全部被杀；并认定任务卡的更正站得住（补 `astream` 是让原卡生效而不是扩大范围）。
- **主会话逐条核对**（全部认可）：

| # | 级别 | 发现 | 主会话核对 | 状态 |
|---|---|---|---|---|
| 1 | P1 | 正文为空的截断（思考阶段就撞到长度上限）加上标注后变成非空文本，绕过 `research_manager.py:69-73` 的“空报告跳过”，被 `extract_verdict` 算成一张“中性”票并进入共识块 | 读代码确认 `if not text: continue` 只跳过空串；在副本上把第 1 轮复审时的模块换回去跑新用例，“正文为空”四条全红。根因是“标注写进正文”这个做法没有想到正文可以为空 | 返工 |
| 2 | P3 | 走真实库的用例只覆盖“429 一次后截断”，其它错误路径只有替身级用例 | 认 | 补了矩阵 |
| 3 | P3 | 异步信号量创建时没有把解析值写回 `_max_concurrent`，之后线程信号量可能读到另一个上限（改动前恒一致） | 认，本次改动引入 | 返工 |
| 4 | P3 | 服务端在 `[DONE]` 之前干净关闭连接时，流被当作正常结束，不标注 | 认；卡按 `finish_reason` 判定，不在范围 | 未改，记在卡上 |
| 5 | P3 | 带 `finish_reason` 但 `delta` 为空的分片被库整片丢弃，不标注 | 认；库的行为，与改动前相同 | 未改，记在卡上 |
| 6 | P3 | 空的基本面报告原本跳过 FUND-004A 门禁，只有标注的报告会进门禁 | 认；随第 1 条的修法消失——正文为空不再变成“只有标注” | 随第 1 条解决 |
| 7 | P3 | `astream_with_retry` 与 `astream` 缺代码标注注释 | 认 | 返工 |
| 8 | P3 | DEVLOG 没有本任务条目 | 入库时写 | 待办 |

- 复审员自己撤回的一条假阳性：它第一版取消探针用协程冒充响应体，得出“取消被转成 `APIConnectionError` 并重试”，查明是替身缺陷后撤回；修正后的结论是与改动前相同。
- 复审员列的未覆盖：真实提供方的流格式与错误形态；流中途的 SSE error 事件（中文文案的 `openai.APIError` 不重试、英文 “rate limit” 会重试）；前端显示按代码推断；截断的最终决策仍按正文解析、标注不参与门禁；邮件、飞书导出与通知渲染；LangSmith 追踪下每次重试多一个 run；全量测试、Anthropic 与 Google 客户端路径。

## 9. 返工与实现工 r5（12:42 至 12:50）

- **修法（主会话定）**：正文为空的截断不往正文里写标注——`invoke`/`ainvoke` 保持 `content` 为空，`astream` 不补标注分片，只打 WARNING；日志写明“已在正文末尾标注”还是“未在正文标注（正文为空或不是纯文本）”。理由：下游把任何非空文本当成一份真报告，标注不能改变“这份输出算不算空”；要让报告里看得出“某个 agent 什么都没写出来”，得动研究总监等消费方，超出本卡。
- **一并修掉的**：`_get_async_semaphore` 在 `_semaphore_lock` 里创建信号量，并把解析出的上限记回 `_max_concurrent`；`astream_with_retry` 与 `astream` 上方补代码标注。
- **新增用例 19 条**：`TestTruncatedEmptyAnswer` 四条（`invoke` 保持为空；`astream` 不补标注；走真实库的“只有思考没有正文”；真实的市场分析师节点拿到空报告时 `_build_consensus_block` 的结果与没有这份报告相同）；`TestRealLibraryErrors` 十四条（429/500/502/503/504/408/409 首个分片之前重试，400/401/403/404/422 第一次就抛，连接错误重试，首个分片之后断流原样抛且不重试）；信号量一致性一条。措辞用例里原先“标注单独出现时读成中性”的断言换成“带不带标注解析结果相同”——复审员指出那一条等于把 P1 的行为固定成了期望。`_FakeProvider` 多了 `first_status` 与 `thinking_only` 两个开关。
- **主会话在副本上的验证**：七个测试文件 234 条全过（新文件 107 条）；把新用例放到第 1 轮复审时的模块上，恰好“正文为空”四条与信号量一致性一条变红（5 失败、102 通过）；放到改动前的模块上 77 失败、30 通过；五个针对性变异全部变红——`invoke` 往空正文里也写标注、`astream` 没写正文也补标注、不记录是否出现过正文、日志无论是否标注都说已标注、异步信号量不写回上限。写用例时踩到一处：模拟断流的响应体不能带 `[DONE]`，带了 SDK 就把它当成正常结束。
- **任务卡**：“实现要点”第 1 点补上正文为空的处理；加“复审记录”一条。任务池在临时副本上用解析器读过，356 张卡，没有阻断问题。
- **r5（12:48 派，12:50 回）**：说明 `worker-brief-r5.md`，三个文件整体替换为 `round5/`。返回 PASS：指纹一致、234 条全过（约 50 万 token、10 次工具调用、99 秒）。
- **主会话核验（12:50）**：HEAD 未变；暂存区为空；`git status` 路径不变；`protected` 与 r5 之前一致；三个文件指纹与 `round5/target-sha256.txt` 相同（`rate_limiter.py` `0ce5dbf5…`、`openai_client.py` `a7c7bc97…`、测试文件 `bee28d84…`）；`py_compile` 与 `git diff --check` 通过；工作树里重跑 234 passed；代码标注两个模块里共 7 处。`scope` 快照 `scope-before-review-r2.txt`，指纹 `787639d5…`。

## 10. 独立复审派发（第 2 轮，12:51，规则允许的最后一轮）

- 续派第 1 轮的复审员（它保留自己的探针与变异清单），派发说明 `reviewer-brief-r2.md`。派发前快照：HEAD `d70c6f7`、暂存区为空、`scope` 指纹 `787639d5…`、`protected` 25 行（`protected-after-worker-r5.txt`）、孟没有在用 TA。说明里写明到 13:45 没做完就停。复审期间主会话不改这三个文件，也不在工作树里跑测试。

## 11. 独立复审第 2 轮：PASS（2026-12-15 13:03 返回）

- **守卫**：HEAD `d70c6f7` 未变、暂存区为空、`scope` 指纹 `787639d5…` 未变、`protected` 未变。约 562 万 token、27 次工具调用、12 分钟。
- **复审员自己做的**：第 1 轮八条逐条核对——P1 已修（五个真实节点在“只有思考”的截断下，输出与 HEAD 基线逐项相同：报告为空、无标注、无崩溃）；两个信号量一致（async 5、thread 5），8 线程加一个事件循环同时创建无死锁、拿到同一个对象；代码标注 7 处；新增的真实库矩阵用例有区分力（把 408/409、5xx 改成不重试，首个分片后也重试，4xx 归成 5xx，连接错误退避改 1 秒，替身改成 SDK 缺省重试——各自都有真实库用例变红）；基本面门禁那条随 P1 消失；记在卡上的三条已知边界行为与第 1 轮相同。66 场景真实库矩阵重跑（35 个场景因改动而变，31 个与基线相同；标注只出现在有非空正文的 10 个 length 场景里）；30 个变异仍全部被杀；本轮新增 21 个变异，合计 51 个杀死 45 个；说明点名的四个都按预期变红；`_log_truncation` 的措辞与事实一致。
- **格式问题与重发**：报告第一行是 PASS，但 `parse_independent_review.py` 对原始文本判 `FAIL P0=0 P1=1 P2=0 P3=5`、退出码 1——“门禁”一节第 15 行以“P1”开头（“- P1（空正文截断被算成中性票）已修。”，是在叙述上一轮那条已修），解析器把行首的级别一律计成发现。处置：主会话不改报告、也不改判；请同一个复审员按格式原样重发（不重做复审、不改结论与证据），只把那一行的开头改成“上一轮的那条 P1”。重发稿与原始文本只差这一行（`diff` 只有 15c15）。两份都留档：原始 `docs/reviews/UPSTREAM-1208-003-20261215-r2-independent-review.md`（sha256 `a8f83b1f…`，解析器 FAIL）、重发 `docs/reviews/UPSTREAM-1208-003-20261215-r2-reissued-independent-review.md`（sha256 `75c6b232…`，解析器 PASS、退出码 0）。有效结论以重发稿加解析器为准。
- **五条建议级**（都没有改码：PASS 后不为建议级改码，范围指纹一变结论就作废）：

| # | 位置 | 内容 | 处置 |
|---|---|---|---|
| 1 | 测试文件 `test_truncated_empty_report_is_not_a_vote_for_the_research_manager` | 共识断言没有区分力：另外六份报告都是无 VERDICT 的“正文”、全算中性，多一张中性票不改变 `_build_consensus_block` 的结果；空报告不投票由另外三条用例锁住 | 未改，留给后续 |
| 2 | `rate_limiter.py` `_get_async_semaphore` | 这次加的锁与写回没有并发用例（去掉锁后 107 条仍全过）；复审员自己的争用探针无死锁 | 未改，留给后续 |
| 3 | `openai_client.py` `_mark_truncated` | 非流式对 `content` 是分块列表的截断既不标注也没有用例；生产 `get_llm()` 不设 `output_version`，正文恒为字符串 | 未改 |
| 4 | 同上 | 只有空白、标点或 VERDICT 注释的截断仍被研究总监计票并触发基本面门禁——改动前就如此；卡的“复审记录”原先没把它列进已知边界 | 未改，已列入卡与 DEVLOG 的已知边界 |
| 5 | `docs/DEVLOG.md` | 环境变量说明要写进 DEVLOG | 入库时写 |

- **复审员列的未覆盖**：真实提供方的流格式与错误形态；真实浏览器、SSE 与“停止”按钮；`output_version` 为 v1 的流式路径（标注分片是字符串而其它分片是列表，但真实节点在 HEAD 与最终代码上都抛 TypeError，这条路径本来就不可用）；取消探针里“等首字节时取消被吞”仍是替身缺陷造成的假阳性；真实库用例没有覆盖超时类异常、流中途的 SSE error 事件、空响应体（复审员的 66 场景矩阵确认这些路径现在行为正确，库升级后没有用例会变红）；全量测试、Anthropic 与 Google 客户端路径。

- **归档**：复审员两轮的探针脚本、变异脚本与原始输出拷在本档案 `probes/reviewer-r1/` 与 `probes/reviewer-r2/` 下（脚本带 `.txt` 后缀，免得被 pytest 捡到）。有 7 个原始文件带行尾空白，`git diff --check` 过不了，没有拷进来：`ta-review-1208-003-probe_regress_patched.txt`、`ta-review-1208-003-probe_parsers.txt`、`ta-review-1208-003-probe_regress_baseline.txt`、`ta-review-1208-003-probe_cancel.py.txt`、`probe_regress_patched.txt`、`probe_r2_extra_baseline.txt`、`probe_parsers_patched.txt`。主会话自己的脚本与输出在 `probes/` 根下与 `main_mutate.py`、`main-mutation-r1/r2/r3-results.txt`。
- **入库时的两处改名**：实现工 r1、r2 用的目标文件原先放在本档案的 `target/` 下，仓库的 `.gitignore` 忽略 `target/`，入库前改名为 `round1/`（`worker-brief-r1.md` 里写的 `target/…` 路径指的就是它）；复审员第 1 轮的门禁日志 `gate1.log` 因为 `.gitignore` 忽略 `*.log`，拷进档案时加了 `.txt` 后缀。

## 12. 入库记录（2026-12-15 13:11）

- 提交 `75c810c`（本地）。范围：两个模块、新测试文件、任务卡（done）、`docs/DEVLOG.md`、两份复审报告与重发稿、本档案（106 个文件；入库前把 `target/` 改名 `round1/`、给复审员的 `gate1.log` 加 `.txt` 后缀，因为仓库的 `.gitignore` 忽略 `target/` 与 `*.log`）。
- 暂存后核对：`subagent_guard.py index --against` 与第 2 轮复审前的 `scope` 快照逐字节一致（`0ce5dbf5…`、`a7c7bc97…`、`bee28d84…`，摘要 `787639d5…`），没有 `UNREVIEWED_STAGED`；收口文档、报告与档案文件共 111 个路径逐个 `--allow-extra` 豁免；`git diff --cached --check` 通过；提交前 `protected` 与复审后一致。
- 入库后：HEAD 的解析器读 HEAD 的任务池（临时副本）`dry-run` 退出码 0、无诊断，356 张卡、done 317 张，`claim` 第一张是 `UPSTREAM-1208-004`；真实任务池上 `release --task-id UPSTREAM-1208-003` 输出 `no downstream tasks to release`、退出码 0、没有写入；提交里三个文件的指纹与复审时的相同；`protected` 未变；工作树只剩两份别的会话留下的未跟踪归档文件。
- 生效：运行中的后端（launchd，不带 `--reload`）没有加载这次改动，重启后才生效；没有重启，时机等孟定。
- push：孟 2026-12-15 授权“等这轮开发完你就 push 吧”。这一轮做完之后 push 到 `myfork`（不是 `origin`），在本记录提交之后执行；结果向孟汇报，不写回仓库。
- 留给孟定的（都不在本卡范围）：重启后端的时机；agents 的流式调用要不要受并发上限管；正文为空的截断要不要在报告里显示出来（要动研究总监等消费方）；截断的最终决策要不要降级为等待或人工复核；`[DONE]` 之前干净断开这类断流要不要也标注；DeepSeek 配置（`UPSTREAM-1208-013`）的范围与“是否恢复 V4 Pro 可选”。
