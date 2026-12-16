# 独立复审派发说明 r1 —— UPSTREAM-1215-003（流式输出漏标补齐：结束标记之前断开的流）

## 一、复审对象

相对 HEAD（`ff7c8f0`）的未提交 diff。代码三个路径：

- `tradingagents/llm_clients/openai_client.py`
- `tradingagents/agents/utils/trade_setup.py`
- `tests/test_upstream_1215_003_stream_gap_flags.py`（新文件，61 条）

文档四个路径：`docs/TASKS.md`（本卡的状态与更正记录）、`docs/DEVLOG.md`（本卡的条目，复审结论处是占位符）、`docs/LLM_API_USAGE.md`（“使用边界”加一条）、运行档案 `docs/task_runs/UPSTREAM-1215-003-20261215-190318/`（主会话的自述，不是证据）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-003:`。这是本卡第 1 轮复审；PASS 就入库（本地提交，不 push）。

## 二、这张卡做了什么（供定位，不是证据）

1. **要补的漏标**：流式答案的响应体在 `[DONE]` 之前正常结束时，库不报错、流里一次 `finish_reason` 都没出现。UPSTREAM-1208-003 只认 `finish_reason` 为 `length` 一类的截断，这种答案没有任何标注，下游把它当成完整报告。2026-12-15 经孟授权采的两次真实调用的原始流（智谱 coding 端点、DeepSeek 官方 `/v1`；MiMo 返回 401，没有样本）显示两家正常结束都在最后一个数据分片上带 `finish_reason: "stop"`。
2. **`openai_client.py`**：新增 `INTERRUPTED_NOTICE`、启用范围 `_INTERRUPTION_FLAG_BASE_URLS`、`_flags_interruption(base_url)`、`_log_interruption`；`UnifiedChatOpenAI.astream` 在截断分支之后加 `elif finish_reason is None:` 一支——已经吐出过正文且地址在启用范围内，就在末尾追加一个带中断标注的分片（带最后一个分片的 metadata）；否则只打 WARNING `[LLM Interruption]`。范围按 base_url 判断、不按模型名。`invoke`、重试、截断标注没有改。
3. **`trade_setup.py`**：只改 `_is_truncated_plan`，同时比对截断标注与中断标注；带它的方案照 UPSTREAM-1215-002 的做法降级为“等待人工复核”。质检条目的文案沿用“交易方案被截断，结论不完整，需人工复核。”——卡把 `trade_setup.py` 的改动限定为“只限认中断标注”，没有为中断另写条目。
4. **卡的更正记录**：卡上“登记”里 2026-12-15 的补记说 `delta` 为 null 的收尾分片其 `finish_reason` 被库保留——主会话在本环境实测不属实（`langchain_openai/chat_models/base.py:1125` `if choice["delta"] is None: return None`），补记作废，断流二仍是已知边界。另记一条同类边界：`finish_reason` 为空串时库不把它放进 metadata（`base.py:1133` 是 `if finish_reason := …`）。两条都有钉现状的用例。
5. **范围边界（请重点看第 1 条检查）**：新分支只盖“响应体正常结束、流里没有 `finish_reason`”。传输层的异常断开（读到一半抛 `httpx.RemoteProtocolError`、`ReadError`、`ReadTimeout`、`ConnectionError`）是原样抛给调用方的，首个分片之后不重试——这是 1208-003 的既有行为，既有用例 `tests/test_upstream_1208_003_llm_resilience.py::test_disconnect_after_the_first_chunk_is_raised_not_retried` 钉着；主会话的探针在运行档案 `proto/probe_transport.py.txt`。
6. **主会话自己出过、已被抓到的错**在运行档案 `task.md` 3.5（补丁锚点、跑了全量、两处用例断言写错、一个多余的 `.rstrip("/")`、一个库看不见所以撤回的“保守”改动）。派复审前主会话还给新测试文件加了一条“解析器非常量”的自测，又自查去掉三个没用到的名字，让实现工换过两次这个文件（`worker-brief-r1b.md`、`worker-brief-r1c.md`）。实现工的返回是待核验声明，主会话核对过：三个文件的指纹与 `round1/target-sha256.txt` 相同，`docs/` 之外只有这三个路径，受保护文件前后一致。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`（主会话在工作树与副本里跑出来都是 507 passed）
2. `git diff --check`
3. 三个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **误标是这张卡最重的风险**：在启用的两家地址上，只要有一种“正常结束”的流会在流里一次 `finish_reason` 都不出现，每一次分析的方案都会被降级成等待人工复核。请自己构造流的形状去打：推理分片加正文；正文分片的 `content` 是分段数组；只有工具调用；最后一个分片 `choices: []` 只带 usage；`[DONE]` 之前有一个 `delta` 为空对象的分片；带 usage 的收尾分片；`delta: null` 的收尾分片（现在会落到中断标注而不是截断标注——你认为这不可接受就算发现）。传输层异常断开不标注、直接抛异常，这条边界如不成立或者你认为不该这样划，也算发现。
2. **范围判断**：`_flags_interruption` 自己推一遍并枚举（大小写、首尾空白、末尾斜杠、路径前缀、形似域名、带查询串或 userinfo 的地址）；在 `OpenAIClient.get_llm()` 构造出来的实例上核对 `self.openai_api_base` 就是配置里的 base_url，base_url 为空时怎样。“按地址不按模型名”在真实配置下会不会漏——比如设置页里把 DeepSeek 的地址填成别的写法。
3. **降级链路**：真实的模型客户端→交易员节点→风控经理节点，持仓 0、持仓大于 0、持仓未知三种状态下断流的最终决策各是什么。主会话的探针（`proto/probe_positions.py.txt`）：三种都是“系统动作：等待人工复核”，持仓时允许动作仍是“持有, 止损触发, 减仓触发, 观察”，与 1215-002 的现状一致——已持仓且方案不完整时的离场口径仍待孟定（proposed 卡 `UPSTREAM-1215-007`）。投资方案、交易员方案、风控正文三段分别带标注时的结果；分析师报告带标注时不降级，是不是符合卡。
4. **两条已知边界**：卡上更正记录说的与代码、库源码是否一致；钉现状的两条用例是不是真的在钉库的行为；002 第 2、3 轮复审员的说法你能不能复现——能复现就算发现。
5. **标注文案**：自己到报告解析的各处关键词（信号处理、风控经理门禁、报告服务、执行质检）去查“输出中断”“连接”“断开”“写完”“完整结论”会不会被任何一处读到；前端有没有按文字识别截断标注的地方（主会话查过 `frontend/src`，没查到）。
6. **日志**：WARNING 的内容会不会带出密钥（base_url 里若含 userinfo）；同一次断流会不会重复打日志；日志级别对不对。
7. **测试是否空转**：样本回放是不是真按样本的形状回放（占位符长度、事件数、`finish_reason` 的位置）；`TestRealStreamToFinalDecision` 是不是真的走了真实库与真实节点（把 `openai_client.INTERRUPTED_NOTICE` 改掉、把新分支去掉，看哪些用例变红）；`TestNoticeIsInert` 的比对说明不说明问题；断网护栏在这台机器上封不封得住（代理变量、asyncio 的非阻塞 connect）。
8. **变异**：至少——新分支去掉；不管 `has_text` 就标注；范围函数恒真、恒假；前缀不带路径边界；`.strip()`、`.lower()` 去掉；日志降到 info；标注分片不带 metadata；把标注换回 `TRUNCATED_NOTICE`；质检只认一种标注、按关键词认、不去开头空白。逐个确认有变红的用例并报出是哪条（主会话的 19 个在 `proto/mutation-r1.txt`）。
9. **卡与文档**：卡的允许修改与实际 diff 是否一致（现有两个测试文件没有改）；DEVLOG、`LLM_API_USAGE.md`、卡的更正记录里的数字（61 条、507、19 个变异、全量的数字）与事实是否一致；`tradingagents/prompts/`、`rate_limiter.py` 没被碰；全程离线、无生产库写入。
10. **既有失败**：门禁六个文件应当全绿。全量套件在 HEAD `ff7c8f0` 就有 23 条红的（清单在运行档案 `proto/full-suite.txt`），你如果在副本里跑全量或跑相关文件，失败集合应当与改动前相同。
11. 三个视角都要走一遍：实现者；用户操作（网页上一次分析里某个 Agent 的流断了，报告和最终决策会显示什么；“交易方案被截断，待人工复核”这句话对中断的方案说不说得通；定时任务里同样的情形）；风控与数据真实性（有没有哪种断流会被当成完整结论放行；范围外的地址——包括 MiMo——断了仍然不标注，这是有意的取舍，卡上写了，你认为不该接受就算发现）。
12. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明。

## 五、约束

只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试（要跑就在临时副本里跑）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。生产库文件（`tradeflow.db`、`tradingagents.db-wal`）的修改时间会随线上后端的请求变化，与你无关，不要碰任何数据库文件。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录并写明处置的事项（断流二、空串 `finish_reason`、已持仓且方案不完整时的离场口径、质检条目文案沿用“被截断”），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 晚上，本机时间 21:3x，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断。
