# 独立复审派发说明 r2 —— UPSTREAM-1215-004（DeepSeek V4 Pro 恢复可选）

## 一、复审对象

相对 HEAD（`8892d10`）的未提交 diff。代码两个路径，都相对第 1 轮变了：

- `tradingagents/llm_clients/model_catalog.py`（指纹 `87a687d0…`）
- `tests/test_deepseek_v41_upgrade.py`（46 条变成 64 条，指纹 `c69e3336…`）

文档：`docs/TASKS.md`（本卡的登记改准、新增更正记录与复审记录；新立 proposed 卡 `UPSTREAM-1216-005`；`UPSTREAM-1208-017` 的登记补记目录版本号已由本卡升到 `2026-12-16`）、`docs/DEVLOG.md`（本卡条目，第 2 轮结论与入库两处是占位符）、`docs/LLM_API_USAGE.md`、`docs/MODEL_API_CATALOG.md`、运行档案 `docs/task_runs/UPSTREAM-1215-004-20261216-225735/`（主会话的自述，不是证据；`task.md` 第 3、4 节是第 1 轮、返工与落地后的记录，`round2/` 是本轮两个文件的副本，`proto/` 里有本轮的变异脚本与结果）。第 1 轮报告 `docs/reviews/UPSTREAM-1215-004-20261216-r1-independent-review.md` 是你第 1 轮的原文，不用重审。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-004:`。这是第 2 轮复审：第 1 轮 FAIL 之后的返工，规则给的两轮修复名额用了一轮；本轮 PASS 就入库（本地提交，不 push），再 FAIL 就停下交孟。

## 二、第 1 轮的结论与本轮做了什么（供定位，不是证据）

第 1 轮：FAIL，P2=2、P3=3。

1. **P2，`docs/LLM_API_USAGE.md` 同一节里正反并存**：第 76 行那句改成与第 74 行一致（V4 Pro 已由本卡恢复可选）；第 74 行补三点提醒与生效条件——价格以 DeepSeek 官网价格页为准（按立卡时的口径高于 Flash，仓库里没有官方价格页的依据）；推理模型填成 V4 Pro 后中档与 ultra 档也跟着用它；保存设置时的同步探测只测常规模型，第一次用之前先在设置页点一次“测试连接”。“测试连接”按钮调的是 `POST /v1/config/warmup`（`frontend/src/pages/Settings.tsx` 第 322 行附近），这个接口逐个模型探测并把每个模型的报错放进结果——请你自己核实这句话。
2. **P2，卡上“保存这个模型名时 warmup 探测会当场报错”不属实**：卡的登记已按事实改写（同步探测只测常规模型，后台 warmup 的失败只进服务端日志，名字无效要到第一次分析才暴露；“测试连接”会逐个模型探测）；另立 proposed 卡 `UPSTREAM-1216-005`（保存设置时不探测推理模型，拟 P3，待孟定）。没有改 `api/main.py`（不在本卡范围）。落地之后主会话又改准了一处说法：第一次分析时的报错文案是有条件的——`api/main.py` 的 `_ANALYSIS_ERROR_HINTS` 那条正则命中（例如提供方回“Model Not Exist”）才显示“配置的模型名称不被服务商支持”，别的措辞只显示脱敏后的原始错误；`docs/LLM_API_USAGE.md`、卡的登记、`UPSTREAM-1216-005` 的描述三处原先写成无条件，现在都带上了条件。
3. **P3，V4 Pro 透传时不裁首尾空白**：代码改了——`canonicalize_deepseek_model` 在官方端点上先判退役别名、再判 V4 Pro，两者都不分大小写与首尾空白，V4 Pro 返回官方写法 `deepseek-v4-pro`（新常量 `_DEEPSEEK_V4_PRO_MODEL`）；非官方端点照旧原样返回。理由：设置页的 warmup 用 `.strip()` 后的名字，分析路径用原名；退役别名的匹配本来就是不分大小写与首尾空白、返回官方写法。这是相对卡上“原样传给提供方”的一处变化，卡上更正记录写明了。大小写也归一，是主会话的决定——你认为这算不该有的“改写”、或提供方有区分大小写的别的型号，那就算发现。
4. **P3，“价格高于 Flash”没有依据**：两份文档改成“以 DeepSeek 官网价格页为准，按立卡时的口径高于 Flash”；DEVLOG 里“两份文档写了以官网为准”的错误说法已改正。
5. **P3，退役名字的精确匹配没有用例**：加了五条（`deepseek-chat-v2`、`deepseek-reasoner-2`、`deepseek-v4-flash-1101`、`deepseek-chatbot`、`prefix-deepseek-chat` 原样返回），你第 1 轮存活的那个变异现在变红。
6. 测试文件 46 条变 64 条：V4 Pro 的五种写法在两个官方地址上都返回官方写法；只有精确的名字才算 V4 Pro；带空白与大写的 V4 Pro 经 `OpenAIClient` 构造后是官方写法且不传 `temperature`。
7. **你第 1 轮自己报告的那次越界**（探针用占位密钥向 DeepSeek 发了一次真实请求、回 401）已如实记在卡上、DEVLOG 与运行档案里，由孟知情。本轮请不要再发生：见第五节第一条。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py`（主会话在副本里跑出来是 199 passed）
2. `git diff --check`
3. 两个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **两条 P2 是否真的收口**：全仓库再搜一遍 `v4-pro`、`V4 Pro`、`deepseek-v4`（docs、frontend、scripts、skills、api 都算），还有没有哪一处仍写 V4 Pro 不可选或被改写；卡的登记现在的说法与 `api/main.py` 的实际行为逐句一致吗（同步探测测什么、后台 warmup 的失败去了哪里、手动的“测试连接”测什么、失败显示在哪里）。
2. **归一化的后果**：改动前后的差分再做一次（这次 V4 Pro 的大小写与空白变体在官方端点上的结果变成官方写法）；有没有哪个输入的结果从“能用”变成“不能用”；设置页保存的名字、`GET /v1/config` 显示的名字、运行时实际用的名字三者之间是什么关系（不回写数据库——请核实并写明显示的是库里存的原名还是归一后的名字）；`_is_reasoning_model` 对归一后的名字成立。
3. **新用例是否空转**；变异至少——V4 Pro 透传那一支去掉、按输入原样返回、按前缀匹配、退役名字按前缀匹配、匹配不分大小写被去掉、端点判断去掉——逐个确认有变红的用例并报出是哪条。
4. **文档**：三点提醒与生效条件的说法是否准确；`MODEL_API_CATALOG.md` 那一行；DEVLOG 里不再有错误的说法；数字（64 条、199、558 变 616、14 个变异）对不对。
5. **新立的 `UPSTREAM-1216-005`** 的内容与事实是否一致。
6. **既有约束**：`tradingagents/prompts/`、当前运行的智谱配置、`.env*`、生产数据库没被碰；全程离线。
7. 三个视角再走一遍，重点放在本轮变了的东西上：实现者；用户操作（在设置页把推理模型填成 `deepseek-v4-pro`、`DeepSeek-V4-Pro`、带空格的写法，保存、点“测试连接”、跑一次分析，各会看到什么）；风控与数据真实性（这张卡不碰交易逻辑与门禁；确认没有任何线上数据被写、当前运行的配置没有被改）。
8. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；你第 1 轮报告里的结论可以引用，本轮的改动要自己重跑。

## 五、约束

- **不访问网络与真实模型接口，这条要落实到探针的每一行**：凡是会走到 HTTP 的代码路径（设置页保存、warmup、`create_llm_client`、`validate_model` 等），探针里必须先把会发请求的客户端替换成假的，或者加 socket 级拦截（封 `socket.getaddrinfo`、`socket.socket.connect`、`connect_ex`，并用回环地址自测护栏生效），再运行；不要假设“这个路径应该不会被调用”。不要调用 DeepSeek、智谱、任何厂商，不做 warmup。`python scripts/audit_llm_config.py` 是只读的脱敏脚本，可以运行，不要改它。
- 只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑全量测试（要跑就在临时副本里跑）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；第 1 轮复审报告原文不改；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑，并且只在临时副本里跑，不在仓库工作树里跑；不碰任何数据库文件与 `tradingagents/portfolio/`。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录或复审记录并写明处置的事项（模型名没有 live 验证、保存设置不探测推理模型另立卡、其它厂商的预置与默认配置留给 UPSTREAM-1208-017、文档里智谱 coding 一行的模型名与代码目录不一致），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 深夜，本机时间 23:5x，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断。
