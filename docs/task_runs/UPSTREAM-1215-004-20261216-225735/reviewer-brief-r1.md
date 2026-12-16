# 独立复审派发说明 r1 —— UPSTREAM-1215-004（DeepSeek V4 Pro 恢复可选）

## 一、复审对象

相对 HEAD（`8892d10`）的未提交 diff。代码两个路径：

- `tradingagents/llm_clients/model_catalog.py`
- `tests/test_deepseek_v41_upgrade.py`（由 6 条改成 46 条）

文档四个路径：`docs/TASKS.md`（本卡的状态）、`docs/DEVLOG.md`（本卡的条目，复审结论与入库两处是占位符）、`docs/LLM_API_USAGE.md`、`docs/MODEL_API_CATALOG.md`，以及运行档案 `docs/task_runs/UPSTREAM-1215-004-20261216-225735/`（主会话的自述，不是证据）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-004:`。这是本卡第 1 轮复审；PASS 就入库（本地提交，不 push）。

## 二、这张卡做了什么（供定位，不是证据）

1. **背景**：`model_catalog.py` 的 `_DEEPSEEK_LEGACY_MODEL_NAMES` 把 `deepseek-v4-pro` 与 `deepseek-chat`、`deepseek-reasoner`、`deepseek-v4-flash` 一起列为退役别名，`canonicalize_deepseek_model` 在 DeepSeek 官方端点上把它们一律改写成 `deepseek-flash`；`api/main.py` 读配置（`_canonicalize_runtime_model_aliases`）与 `OpenAIClient.__init__` 建客户端时都走这一步，所以 V4 Pro 实际选不到。孟 2026-12-15 18:2x 说“第 2 点，你可以恢复可选啊”，当天立卡；两档预置保持 `deepseek-flash`。
2. **代码改动只有三处**：`MODEL_API_CATALOG_VERSION` 由 `"2026-09-15"` 升到 `"2026-12-16"`；`_DEEPSEEK_LEGACY_MODEL_NAMES` 去掉 `"deepseek-v4-pro"`（上面加两行注释）；其余不动——函数体、目录条目、预置都没改。
3. **测试文件 46 条**：三个退役名字在官方端点改写、在别处不改写；V4 Pro 在官方端点原样透传、在别处不动；形似域名不算官方端点；直接建客户端时 V4 Pro 不被换掉、按推理模型构造（不传 `temperature`）；运行时配置四档里任一档保存的 V4 Pro 都保留、旁边的退役名字照旧改写；退役名字的匹配不分大小写与首尾空白；前端预置仍是 Flash。
4. **文档**：两份使用文档写明 V4 Pro 可选、价格高于 Flash、预置仍是 Flash。
5. **主会话的现状核对与范围外观察**：`python scripts/audit_llm_config.py`（只读、脱敏）显示数据库里只存着一份运行配置（智谱 Coding Plan），没有保存着的 `deepseek-v4-pro`；仓库里按 DeepSeek 模型名分支的只有 `UnifiedChatOpenAI._is_reasoning_model`；`docs/MODEL_API_CATALOG.md` 的智谱 coding 一行写的模型名与代码目录里的预置不一致，属于 `UPSTREAM-1208-017` 的范围，本卡没有碰。
6. **没有做的**（卡上写明）：其它厂商的预置与默认配置；live 调用验证模型名。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py`（主会话在副本里跑出来是 181 passed）
2. `git diff --check`
3. 两个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **行为变化的边界**：除了 `deepseek-v4-pro`，还有没有哪个输入的结果变了——对 `(model, base_url)` 做改动前后的对照（三个退役名字、V4 Pro、大小写与首尾空白的变体、官方端点的几种写法、非官方端点、空值、`None`、非字符串），确认恰好只有 `deepseek-v4-pro` 在官方端点上的结果由 `deepseek-flash` 变成原样返回。
2. **保存着的旧配置与下游**：`_canonicalize_runtime_model_aliases` 与 `OpenAIClient.__init__` 两条路径都核对；有没有哪里把改写结果回写数据库（卡上说“不回写”，请自己确认）；`deepseek-v4-pro` 被透传之后，仓库里所有按模型名判断的分支对它是否都成立——自己 grep 一遍（推理模型判定、`validate_model`、设置页 warmup、用量或价格表、报告里显示的模型名、TradeFlow 深度分析的授权开关与屏蔽表），不要只看主会话列的那一处。
3. **没有 live 验证这件事**：`deepseek-v4-pro` 这个名字现在在 DeepSeek 官方端点上是否真实可用，仓库里没有证据。如果它其实已经下线，用户选了它会怎样失败、界面会看到什么——如实判断这算不算缺口、该不该记为已知边界或另立卡。
4. **版本号**：`MODEL_API_CATALOG_VERSION` 还有哪些消费者；模型目录接口返回的版本号变了，前端会不会有缓存失效或别的副作用（主会话说前端没有读这个版本号，请核实）。
5. **测试是否空转**：参数化的期望值是不是从被测函数抄来的；“范围外不改写”的期望是不是原样返回这种常数断言；`test_direct_client_keeps_v4_pro_without_network_call` 里对 `get_llm()` 的断言证明的是什么。变异至少——把 `deepseek-v4-pro` 加回退役别名、把另外三个名字之一也拿掉、把端点判断去掉、只认 `/v1`、把版本号改回去、`deepseek-v4-` 不再算推理模型、把目录预置的深档改成 V4 Pro——逐个确认有变红的用例并报出是哪条。
6. **文档**：两份文档里新增的说法与代码、与前端预置是否一致；“价格高于 Flash”这一句仓库里只有卡与 2026-12-08 的 DEVLOG 口径作依据，没有链接到官方价格页——你认为不该这么写就算发现。
7. **预置与默认配置没有被动**：后端目录条目、前端 `frontend/src/pages/Settings.tsx` 的预置、`DEFAULT_CONFIG`、`.env.example`。
8. **卡与文档**：卡的允许修改与实际 diff 是否一致；`tradingagents/prompts/`、当前运行的智谱配置、`.env*`、生产数据库没被碰；数字（46 条、181、558 变 598、11 个变异）对不对。
9. 三个视角都要走一遍：实现者；用户操作（在设置页把深档填成 `deepseek-v4-pro` 之后发生什么；填成 `DeepSeek-V4-Pro` 呢；在 DeepSeek 预置与别的预置之间切换时会不会把 V4 Pro 带进去；用 V4 Pro 跑一次分析的耗时与费用提示）；风控与数据真实性（这张卡不碰交易逻辑与门禁——确认没有任何线上数据被写、当前运行的配置没有被改）。
10. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明。

## 五、约束

只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口（包括不调用 DeepSeek、不做 warmup）；不跑全量测试（要跑就在临时副本里跑）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑，并且只在临时副本里跑，不在仓库工作树里跑；不碰任何数据库文件与 `tradingagents/portfolio/`。`python scripts/audit_llm_config.py` 是只读的脱敏脚本，可以运行，但不要改它。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 卡上写明不做的事（其它厂商的预置与默认配置、live 验证模型名）与范围外的观察（文档里智谱 coding 一行的模型名与代码目录不一致），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 晚上，本机时间 23:0x，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断。
