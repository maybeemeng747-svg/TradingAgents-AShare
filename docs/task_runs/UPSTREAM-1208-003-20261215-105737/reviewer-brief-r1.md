# 独立复审派发说明 r1 —— UPSTREAM-1208-003 模型调用韧性（llm_resilience）

## 一、复审对象

相对 HEAD `d70c6f7` 的未提交改动：

- `tradingagents/llm_clients/rate_limiter.py`
- `tradingagents/llm_clients/openai_client.py`
- `tests/test_upstream_1208_003_llm_resilience.py`（新文件）
- 文档：`docs/TASKS.md` 里 `### UPSTREAM-1208-003:` 这张卡（状态行与 2026-12-15 的更正）、本运行档案目录

实现工分四轮把主会话验证过的目标文件落到工作树（r1 四个文件；r2 恢复 `.env.example` 并给测试文件加一组用例；r3 把 `openai_client.py` 里两处不该有的改动改回原样；r4 把两条走真实库的用例改成按生产的构造参数建替身）。这份说明的第一次派发在 6 分钟后被主会话叫停——当时主会话刚发现 r4 要修的那个验证漏洞，范围要变；那一次没有报告、没有判定。`.env.example` 现在与 HEAD 内容相同，只是修改时间变了——守卫的 `protected` 快照里它那一行因此与开工时的基线不同（大小相同、内容指纹等于 HEAD），其余红线文件逐字节一致。

## 二、任务卡今天更正过，请一并审

任务卡是 2026-12-08 起草的，当时把模型的调用路径当成 `invoke`。今天开工后发现：全部 agent 都用 `async for chunk in llm.astream(...)` 消费模型（`tradingagents/agents/` 下 14 处，另加 `api/main.py:5682`），而 `UnifiedChatOpenAI` 只重写了 `invoke`/`ainvoke`，构造时又传了 `max_retries=0`。于是主会话把 `astream` 的重试与截断标注补进了卡的范围，见卡上的“实现要点”“验收方式”“更正记录”。

请判断：这个更正本身站不站得住（是不是卡的本意，有没有借机扩大范围）；按更正后的卡，该做的有没有漏。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`（主会话跑出来是 215 条全过）。测试只能经这个脚本跑。
2. `git diff --check`。
3. 两个模块各自 `python -m py_compile`。

## 四、必须做的检查（你的任务是找失败，不是找批准）

1. **真实库的行为。** 新用例里有几条用 `httpx.MockTransport` 走真实库（`_FakeProvider`）。请照这个办法自己造响应核对。注意生产里 `OpenAIClient.get_llm()` 传了 `max_retries=0`；不传的话 openai SDK 缺省自己重试 2 次，用例会替我们的重试“代劳”而照样通过——主会话的第一版用例就栽在这里，请核对新版确实堵住了。要核对的点：首个分片之前的 429、5xx、408、409、超时、连接错误是否重试，400/401/403/404/422 是否第一次就抛；已经交出分片之后的断流是否原样抛；流式与非流式两种响应里 `finish_reason` 是否真的进了 `response_metadata`（包括智谱风格的流：第一个分片只有 role、带 `reasoning_content` 的思考分片、`choices` 为空的用量分片）；`stop`、`tool_calls` 有没有被误标。
2. **接到真实 agent 上。** 挑两三个真实的 agent 节点（例如市场分析师、多空研究员、交易员或基金经理），让它们拿到被截断的流：报告正文末尾有没有标注、有没有崩溃、`actual_model` 还取不取得到。
3. **相对改动前的回归。** 每次重试都会多一次 `on_chat_model_start`，有没有依赖回调计数的代码受影响；`config` 与关键字参数是否原样透传；调用方提前退出或任务被取消时的行为；同步的 `stream()` 路径没动，确认没有牵连；`invoke` 的 DEBUG 日志；MiMo 客户端这条路径；`_max_concurrent` 缺省值从 3 变成 `None` 之后，既有调用方（现有测试、`configure_semaphore`、异步信号量）有没有被改变语义；`get_semaphore()` 在多线程下首次创建是否安全。
4. **标注措辞与下游解析。** `graph/signal_processing.py` 的 `_is_data_insufficient`、`_has_gate_failure`、研究方向的判定，`agents/utils/agent_states.py` 的 `extract_verdict`，`api/services/report_service.py` 的 `_extract_verdict`、`_extract_confidence_regex`，`api/main.py:5693` 附近的意图解析正则——标注追加在一段被截断的正文后面，会不会让它们得出与改动前不同的结论（改动前是静默的半截正文）。前端拿到这段正文怎么显示，按代码推断即可。
5. **卡上的要求逐条对**：标注同时在日志与正文里；状态码优先；408/409 与连接类重试；总耗时有上界；环境变量在首次创建信号量前生效、缺省 3、非法值回退并告警；`astream` 不接入信号量；代码标注 `# [UPSTREAM-1208-003] llm_resilience`；改动只在允许的路径里。
6. **变异**：自己挑，至少覆盖重试判断、首个分片前后、截断判定、环境变量解析。主会话做过 25 个（脚本与结果在本档案里），你可以不重复，但不要只看它的结论。
7. 主会话的说明、运行档案与实现工的返回都不是证据。运行档案 `probes/` 下有主会话做的五个真实节点的前后对照（`main_agent_nodes_probe.py`），可以拿来参考或推翻，不要直接采信。

## 五、约束

- 只读：工作树里的文件一个都不要改。实验只在 `mktemp -d` 的临时副本里做（可以用 `rsync -a` 拷仓库，排除 `.git`、`.venv`、`node_modules`、`frontend/node_modules`、数据库文件与 `.env`；在副本里用 `PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python bash scripts/isolated_pytest.sh …`）。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与任何密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。
- 本机时间 14:00 到 18:00 是高峰时段，不跑重活。如果到 13:50 还没做完，就停下来，把已经得到的结论按格式返回，没做完的列在“未覆盖”一节。

## 六、报告格式

第一行只写 PASS、FAIL、UNKNOWN 之一；下面分“门禁”“发现”“未覆盖”三节；方括号级别标签只出现在发现行的行首，其它任何位置都不要出现，非发现行不要以级别开头。发现要带可复现的证据（命令、输出、文件与行号）。
