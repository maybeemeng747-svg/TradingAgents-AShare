FAIL

**门禁**

- 门禁 1：在临时副本里（rsync，不带 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist）跑 `PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python scripts/isolated_pytest.sh tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py -q`。退出码 0，最后一行 `181 passed in 36.73s`，日志里没有对外 HTTP 请求行。
- 门禁 2：`git diff --check`。退出码 0，无输出。
- 门禁 3：`PYTHONPYCACHEPREFIX=<临时目录> .venv/bin/python -m py_compile tradingagents/llm_clients/model_catalog.py`，同法编译 `tests/test_deepseek_v41_upgrade.py`（字节码落临时目录，工作树没写文件）。两个退出码都是 0，无输出。
- 相关 12 个测试文件（门禁六个加 test_api_smoke.py、test_p0_p1_acceptance.py、test_e_series_fixes.py 与 1215-003 的三个文件），副本里用死代理 127.0.0.1:9 封外网。改动后退出码 0，最后一行 `598 passed, 158 warnings in 38.70s`。两个 Python 文件换回 HEAD 版本再跑，退出码 0，最后一行 `558 passed, 158 warnings in 38.47s`。两次都没有对 testserver 以外地址的请求。数字 46、181、558 变 598、多出 40 条都对得上。
- 改动前后差分（HEAD 版与工作区版的 `canonicalize_deepseek_model`，49 种模型写法乘 49 种 base_url 写法，含大小写、首尾与 Unicode 空白、形似域名、userinfo、端口、空串、None、数字、bytes、容器）：退出码 0。2401 对里 2247 对不变，154 对变了，变的全部是 strip().lower() 等于 deepseek-v4-pro 且地址归一后落在官方端点上的输入，其余输入 0 对变化。官方端点集合与目录条目前后相同，版本号由 2026-09-15 变 2026-12-16。
- 变异（只跑 tests/test_deepseek_v41_upgrade.py，46 条）：22 个里 20 个变红。说明点名的七个全部被杀：
  - 把 V4 Pro 加回退役别名：12 条红。
  - 拿掉 deepseek-chat、deepseek-reasoner、deepseek-v4-flash：分别 6、5、7 条红。
  - 去掉端点判断：13 条红。
  - 只认 /v1：4 条红。
  - 版本号改回：1 条红（test_catalog_uses_current_flash_model_for_both_tiers）。
  - deepseek-v4- 不再算推理模型：2 条红（test_current_and_legacy_v4_names_are_reasoning_models、test_direct_client_keeps_v4_pro_without_network_call）。
  - 目录深档改成 V4 Pro：1 条红（test_catalog_uses_current_flash_model_for_both_tiers）。
  - 另有大小写、strip、地址归一、地址前缀与子串匹配、OpenAIClient 不再改写、运行时改写跳过 ultra 档、前端预置改成 V4 Pro（快档与深档各一）都被杀。
  - 存活两个：对剩下三个退役名字做前缀匹配（见建议级发现），以及 get_llm 恒传 temperature。后者是等价变异，`UnifiedChatOpenAI.__init__` 会把推理模型的 temperature 弹掉，最终请求一样不带它，所以 `temperature is None` 那条断言证明的是最终请求参数，`model_name` 那条只是复述 client.model。
  - 按运行档案原文复跑 M09（name[:10] 前缀）：12 failed、34 passed，与档案一致。复原后基线 46 passed。
- 探针一（副本里经 scripts/isolated_pytest.sh，socket 级拦截外网）：设置页保存路径，4 条通过，最后一行 `4 passed, 8 warnings in 1.37s`。
- 探针二（同上）：名字变体、校验与使用是否一致、四档映射、TradeFlow 闸门、报错文案。第一次整文件 7 通过 1 失败，失败是我把 `check_deep_ta_gate` 的参数写错，改正后单跑该条通过，`1 passed in 0.04s`。
- `.venv/bin/python scripts/audit_llm_config.py`（只读脱敏，说明允许）：退出码 0，最后一行 `  OPENAI_BASE_URL=<unset>`。库里只有一份运行配置（智谱 Coding Plan，glm-5.3-flash 与 glm-5.4），没有保存着的 deepseek-v4-pro，四个 key scope 里两个是 DeepSeek 的。
- `.venv/bin/python scripts/task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`：退出码 0，本卡没有诊断。
- 复审前后工作树：HEAD 仍是 8892d10，暂存区为空，两个 Python 文件的 sha256 与运行档案的 scope 快照一致。tradingagents.db、-wal、-shm 与 tradeflow.db 的大小和修改时间前后一致。prompts、前端、scheduler、api、default_config 没有改动，.env 系列的修改时间仍是 8 月 11 日及更早。delta_log 最新文件停在 22:15，早于领卡时间。两个临时目录已删除。
- 复审员自己的一次越界，如实记录：探针一初版的第 4 个场景没有替换 `create_llm_client`，设置页保存路径的同步探测拿占位密钥 fixture-fail-closed 向 https://api.deepseek.com/v1/chat/completions 发了一次真实请求，对方回 401。这违反了说明第五节“不访问网络与真实模型接口”。没有用真实密钥，没有成功调用，没有费用。之后所有探针都加了 socket 级外网拦截。

**发现**

共 5 条：2 条行为偏差级，都在文档与卡面文字，代码不用改；3 条建议级。

- [P2] /Users/maybee/TradingAgents-AShare/docs/LLM_API_USAGE.md:76 — 本卡只改了第 74 行，紧随其后的第 76 行原样留着，仍写“旧的 deepseek-v4-pro 等名字仍按上面的规则改写成 deepseek-flash，所以现在实际用不到 V4 Pro，要不要让它恢复可选待孟定（UPSTREAM-1208-017）”，与第 74 行新增的“自 2026-12-16 起可选、不再被改写”在同一节里正反并存。这份文档是 AGENTS.md 规定动模型前必读的两份之一，实现要点第 (6) 条要求它写明 V4 Pro 可选。按规则第 10 步，复审通过后它不在允许改动的豁免名单里，降成建议级就会原样入库；证据：`git diff -- docs/LLM_API_USAGE.md` 只有第 74 行一处，第 76 行原文如上，代码侧 `canonicalize_deepseek_model('deepseek-v4-pro', 'https://api.deepseek.com/v1')` 现返回原名（改动前后差分 154 对变化全部是 V4 Pro 在官方端点上）；verified
- [P2] /Users/maybee/TradingAgents-AShare/docs/TASKS.md:962 — 登记里写“用户在设置页保存这个模型名时，warmup 探测（如果没关）会当场报错”，对深档不成立。保存时的同步探测只测常规模型（/Users/maybee/TradingAgents-AShare/api/main.py:6676 取 quick_think_llm 在先），后台 warmup 只要有一个模型应答就不抛（api/main.py:6770-6774），返回值被 `_run_config_warmup` 丢弃（api/main.py:6779-6787）。把推理模型填成 deepseek-v4-pro、常规模型留预置的 deepseek-flash 时，即使提供方拒绝这个名字，保存也返回 200 并提示“模型配置已保存，后台正在预热 2 个模型。”，失败只进服务端 WARNING，用户要到第一次分析失败才看得到。这句话是卡上为“不做 live 验证”写的兜底说明，前提是错的；证据：临时副本里的探针，假提供方对 deepseek-v4-pro 回 400 Model Not Exist。深档 V4 Pro 加常规模型 Flash 的 PATCH /v1/config 返回 200，假客户端收到的探测模型只有 deepseek-flash，两次保存各记一条 `LLM Warmup model=deepseek-v4-pro failed` 的 WARNING。只有常规模型也填 V4 Pro 时才返回 400“模型连接验证失败…”且不落库。手动的 POST /v1/config/warmup 才在 results 里给出 V4 Pro 的报错。同一探针确认库里存原名、读取时才改写（存 deepseek-chat 与 deepseek-reasoner，GET /v1/config 显示两个 deepseek-flash）；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/llm_clients/model_catalog.py:206 — V4 Pro 原样透传时不裁首尾空白，设置页的校验与分析路径用的不是同一个名字。warmup 与探测用 strip 后的名字（api/main.py:6570、6581、6676），分析路径用原名（/Users/maybee/TradingAgents-AShare/tradingagents/graph/trading_graph.py:96-116 直接取 config）。带空白的名字也不再被判为推理模型（openai_client.py:187 的 startswith），于是“测试连接”可以通过，而分析把带空白的名字发给提供方并附带 temperature。改动前这种写法会被改成 deepseek-flash，测试第 62 到 64 行把“含首尾空白原样返回”钉成了契约。建议透传前至少 strip，或把这条写成已知边界；证据：探针 `OpenAIClient(model=' deepseek-v4-pro ', base_url=官方 /v1).get_llm()` 得 model_name=' deepseek-v4-pro '、temperature=0.0，而 `_warmup_model_targets` 对同一配置给出 ('deepseek-v4-pro', ['推理模型'])。不带空白与大小写变体 temperature 都是 None；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/MODEL_API_CATALOG.md:36 — “价格高于 Flash”在仓库里找不到依据，/Users/maybee/TradingAgents-AShare/docs/LLM_API_USAGE.md:74 是同一句。唯一的口径是 DEVLOG 第 287 行（2026-12-07 条）的“V4 Pro 继续单独在售、计费不变”，没有与 Flash 的价格比较，也没有官方价格页链接。DEVLOG 本卡条目（第 10 行）说两份文档写了“以 DeepSeek 官网为准”，两份文档里没有这六个字。我按约束不能联网，无法核实。建议补“以 DeepSeek 官网价格页为准”或链接；证据：`git grep -i "v4.?pro"` 在 docs 下除历史与档案外只有这两处新增说法，`grep -c "以 DeepSeek 官网为准"` 在两份文档里都是 0，两份文档里 pricing 与官方价格页链接都是 0 处；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_deepseek_v41_upgrade.py:44 — 没有用例钉住模型名是精确匹配：把匹配改成“以退役名字开头即改写”后 46 条全绿。这是既有行为，不在本卡改动内，但本卡把这个文件扩成了钉别名行为的专门文件，补一条（例如 deepseek-chat-v2、deepseek-reasoner-2 原样返回）成本很低；证据：变异把 `normalized_model.lower() in _DEEPSEEK_LEGACY_MODEL_NAMES` 改成 `any(normalized_model.lower().startswith(n) for n in ...)`，退出码 0，46 passed；verified

**未覆盖**

- 模型名没有 live 验证（卡面写明不做）。我的判断：可以按“可选”入库，但要改正上面第二条的卡面文字，并把这件事记成已知边界。
  - 依据只有 DEVLOG 第 287 行一句转述，没有链接，距今 9 天。
  - 失败是响的：4xx 不重试（tests/test_upstream_1208_003_llm_resilience.py:327 钉着 400、401、422），分析师节点不包 try（market_analyst.py:77），`_run_job_inner` 在 api/main.py:3657 把任务记为 failed 并调 `mark_report_failed`，不会静默换模型或给空报告。
  - 提供方回“Model Not Exist”时，用户看到“配置的模型名称不被服务商支持（可能已下线或改名）。请在「设置」中更换模型名称。”（api/main.py:2840）。回别的措辞（例如 404 Invalid model requested）时只有脱敏后的原始错误，没有可操作提示。
  - 唯一安静的一步是保存，见第二条发现。建议两份文档写明“首次使用前先点一次测试连接”，或等孟授权后做 1 次 live 探测。
- 全量测试没有跑。依据是 `git grep`：仓库里除本测试文件与 model_catalog.py 的注释外，代码、夹具、其它测试都不再引用 deepseek-v4-pro，没有测试读两份文档，没有测试断言版本号。
- DEVLOG 本卡条目含 4 个占位符（REVIEW_TITLE、REVIEW_VERIFICATION、LANDING_CONTENT、LANDING_RECORD），我审的不是替换后的文本。其中已有的数字我都独立复跑过，属实。
- 生效条件：后端与调度器重启后才加载新代码，两份文档却无条件写“自 2026-12-16 起可选”。重启前填 V4 Pro 仍会被换成 deepseek-flash，设置页重新读取会显示 deepseek-flash。
- V4 Pro 的真实耗时、费用、提供方是否接受大小写变体，离线无法验证。DeepSeek 地址的任务超时不分模型（api/main.py:1020-1024），与 Flash 相同。
- 用户操作视角里不构成发现的结论：
  - 推理模型填 deepseek-v4-pro 后，中档与 ultra 档也跟着变成 V4 Pro（api/main.py:2107-2109）。研究员、交易员、研究总监、风控经理、两个分析师与风控辩论都用它，只有快档还是 Flash，界面上没有这一层的费用提示。
  - 切换到带默认模型的预置会覆盖两个输入框（frontend/src/pages/Settings.tsx:202-203），V4 Pro 不会被带过去。
  - 硅基流动与自定义预置没有默认模型，手填的名字会留到新地址，这和其它名字一样，不是新问题。
  - TradeFlow 闸门对 V4 Pro 与 Flash 一视同仁：默认放行，授权开关设 False 时两个都拦，屏蔽表可以只拦 V4 Pro。
- 版本号的消费者核实无误：只有 `get_model_api_catalog()` 与本测试文件。前端全树没有调用 /v1/config/model-catalog，也不读版本号，没有缓存或其它副作用。
- 卡面范围外、核实仍成立的两条：MODEL_API_CATALOG.md 智谱 coding 一行写 glm-5.3-flash 与 glm-5.4，代码目录与前端预置是 glm-4.5-air 与 glm-5-turbo；DEFAULT_CONFIG 默认值仍是 gpt-4o 与 gpt-4o-mini。都属于 UPSTREAM-1208-017。
- 时间与授权：我 23:05 开始、23:35 收尾，不在 14:00 到 18:00。“连续领卡到 12-17 09:00”是主会话的转述，我无法核实，也不影响本次复审结论。