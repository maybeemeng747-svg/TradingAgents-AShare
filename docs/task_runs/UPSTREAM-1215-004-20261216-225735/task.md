# UPSTREAM-1215-004 运行档案（DeepSeek V4 Pro 恢复可选）

## 1. 领卡（2026-12-16 22:58）

- 授权：孟 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”前半句说的是 UPSTREAM-1208-004；本卡的授权是后半句——连续领卡。UPSTREAM-1215-003 入库（`7e7a69f`、`8892d10`）之后按队列领这张；本卡第 1 轮 FAIL 后的返工在规则给的两轮之内。全程在 14:00–18:00 之外；不 push。
- `claim --run-dir` 选中本卡（pick order 第一张），`write-status` 记为 `in_progress — 2026-12-16 22:58 领卡（孟让连续领卡到 12-17 09:00）`（先在临时副本上试跑，只改这一行）。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `8892d10`。
- 立卡背景：孟 2026-12-15 18:2x 说“第 2 点，你可以恢复可选啊”，从 `UPSTREAM-1208-017` 里拆出。

## 2. 原型与验证（主会话，2026-12-16 21:3x 至 21:5x 在 003 复审期间只在仓库外副本里做，22:58 领卡后在新副本上复核；主会话的自述，不是证据）

- 做法与 1208-003 至 1215-003 相同：仓库外副本（rsync 配方，不带 `.git`、`.venv`、`node_modules`、`*.db*`、`.env*`、`logs`、`eval_results`、`dist`、`.zcode`），`proto/patch_proto_r1.py.txt` 对 HEAD 的 `model_catalog.py` 做三处整段替换（每处断言旧文恰好出现一次），测试文件整体替换；已核对与 `round1/` 的两个副本逐字节相同、可由 HEAD `8892d10` 复现。
- 代码改动只有三处：`MODEL_API_CATALOG_VERSION` 由 `2026-09-15` 升到 `2026-12-16`；`_DEEPSEEK_LEGACY_MODEL_NAMES` 去掉 `deepseek-v4-pro`，加两行注释；其余不动。`canonicalize_deepseek_model` 的函数体没有改。
- 按名字判断的分支核对：仓库里按 DeepSeek 模型名分支的只有 `UnifiedChatOpenAI._is_reasoning_model`（`deepseek-flash` 或 `deepseek-v4-` 开头），对 `deepseek-v4-pro` 仍然成立（不传 `temperature`）；前端只有设置页预置（`frontend/src/pages/Settings.tsx`）写死 `deepseek-flash`，不动。`MODEL_API_CATALOG_VERSION` 的消费者只有那个测试文件（前端不读模型目录接口的版本号）。
- 现状核对：`python scripts/audit_llm_config.py`（只读、脱敏）——运行配置只有一份（智谱 Coding Plan），四个 key scope 里两个是 DeepSeek 的；没有保存着的 `deepseek-v4-pro`。
- 顺带看到、不在本卡范围：`docs/MODEL_API_CATALOG.md` 的智谱 coding 一行写的模型名与代码目录里的预置不一致（`UPSTREAM-1208-017` 的范围）。

### 2.1 新测试文件 `tests/test_deepseek_v41_upgrade.py`（46 条，原 6 条）

1. 目录预置仍是 Flash、版本号是当天（1）。
2. `deepseek-flash`、`deepseek-v4-flash`、`deepseek-v4-pro`、`DeepSeek-V4-Pro` 都是推理模型（1）。
3. 三个退役名字在官方端点改写（3 个名字 × 3 种写法 = 9）、在别处不改写（3 × 4 = 12）。
4. V4 Pro 在官方端点原样透传（3 种写法 × 2 个地址 = 6）、在别处不动（4）。
5. 形似域名不算官方端点（1）。
6. 直接建客户端：退役名字被改写（1）；V4 Pro 保留、`get_llm()` 建出来的实例模型名就是它、不传 `temperature`（1）。
7. 运行时配置：四档全是退役名字时全部改写（1）；任一档存着 V4 Pro 时那一档保留、其余照旧（4）；V4 Pro 与退役名字混在一行配置里（1）。
8. 退役名字的匹配不分大小写与首尾空白（3）。
9. 前端预置仍是 Flash、不是 V4 Pro（1）。

### 2.2 验证结果（副本）

- 卡的门禁（`proto/gate-copy-r1.txt`）：`tests/test_deepseek_v41_upgrade.py tests/test_config_fallback.py tests/test_b001r1_mimo_config_routing.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_upstream_1208_013_deepseek_unblock.py`，`181 passed`。
- 相关回归（`proto/related-before.txt`、`proto/related-after-r1.txt`）：门禁六个文件加 `tests/test_api_smoke.py`、`tests/test_p0_p1_acceptance.py`、`tests/test_e_series_fixes.py` 与 003 的三个测试文件，改动前 `558 passed`、改动后 `598 passed`，没有失败。
- 变异（`proto/mutation-r1.txt`，`proto/mutate.py.txt`）：11 个全部变红。
- 这张卡的全量没有在副本里重跑：代码改动只在 `model_catalog.py` 的常量，按模型名分支的地方已逐处核对（见上），相关 12 个测试文件改动前后没有失败。
- 实现工落地后的核对（主会话，23:04）：HEAD 仍是 `8892d10`、暂存区为空、`docs/` 之外只有两个路径、两个文件的指纹与 `round1/target-sha256.txt` 相同、受保护文件前后一致、工作树里卡的门禁 181 passed、`git diff --check` 无输出、两个文件 `py_compile` 通过；这张卡的门禁没有改写包目录下 delta log 的文件（两个测试正文的修改时间仍是 22:15，是 003 的门禁写的）。范围指纹 `scope-before-review-r1.txt`（DIGEST `e1658dec…`）。卡的登记里补了一条：模型名是否仍在售没有 live 验证，名字无效时 4xx 不重试、分析失败，不会静默。
- 派复审时本机时间 23:0x，后端没有已建立的连接。

## 3. 第 1 轮独立复审（23:05 至 23:35）与返工

- 结论：FAIL，P2=2、P3=3（解析器原文 `FAIL P0=0 P1=0 P2=2 P3=3`，退出码 1）。复审前后的守卫一致：HEAD `8892d10`、暂存区为空、范围指纹 `e1658dec…`（`scope-after-review-r1.txt`）、受保护文件（`protected-after-review-r1.txt`）。报告原文 `docs/reviews/UPSTREAM-1215-004-20261216-r1-independent-review.md`，由复审员的输出文件 `cp` 而来（13,500 字节）。复审员是全新上下文的 independent-reviewer。
- 两条 P2 都在文档与卡面文字，代码不用改：(1) `docs/LLM_API_USAGE.md` 只改了第 74 行，第 76 行原样留着“旧的 deepseek-v4-pro 等名字仍按上面的规则改写成 deepseek-flash，所以现在实际用不到 V4 Pro，要不要让它恢复可选待孟定”——同一节里正反并存；(2) 卡的登记里“用户在设置页保存这个模型名时，warmup 探测（如果没关）会当场报错”对推理模型不成立——主会话写这句时只看到 `_should_trigger_config_warmup` 的开关，没有读探测函数；复审员用假提供方实测：深档 V4 Pro 加常规模型 Flash 时保存返回 200，探测只发了 `deepseek-flash`，V4 Pro 的失败只在服务端 WARNING 里。
- 三条 P3：V4 Pro 原样透传时不裁首尾空白（校验用 strip 后的名字，分析路径用原名；带空白的名字不再被判成推理模型，会附带 temperature）；“价格高于 Flash”在仓库里没有依据，DEVLOG 说两份文档写了“以官网为准”不属实；没有用例钉住退役名字是精确匹配。
- 复审员独立做的：改动前后 2401 对输入差分，只有 V4 Pro 在官方端点上的 154 对变了；22 个变异 20 个变红（存活的两个：退役名字按前缀匹配——即上面的第三条 P3；`get_llm` 恒传 temperature——等价变异，`UnifiedChatOpenAI.__init__` 会把推理模型的 temperature 弹掉）；设置页保存路径的探针（假提供方对 V4 Pro 回 400）；`scripts/audit_llm_config.py`；`task_dependency_resolver.py dry-run`。
- **复审员自己报告的一次越界**：探针初版的第 4 个场景没有替换 `create_llm_client`，设置页保存路径的同步探测拿占位密钥 `fixture-fail-closed` 向 `https://api.deepseek.com/v1/chat/completions` 发了一次真实请求，对方回 401；没有用真实密钥、没有成功调用、没有费用；之后它的探针都加了 socket 级拦截。这违反了派发说明第五节的约束。主会话的处置：如实记在这里、DEVLOG 与给孟的汇报里；不在本卡范围内追责或改规则。给后面复审员的派发说明里把“不访问网络”的约束再写具体：探针必须替换掉会发请求的客户端，或者加 socket 级拦截。
- 返工（规则第 55 行给的两轮里的第 1 轮；主会话决定，不改判复审结论）：
  - 两份文档与卡面改准（见卡的更正记录与复审记录）；新立 proposed 卡 `UPSTREAM-1216-005`（保存设置时不探测推理模型）。
  - `model_catalog.py`：透传改成归一到官方写法——`canonicalize_deepseek_model` 在官方端点上先判退役别名，再判 `deepseek-v4-pro`（不分大小写与首尾空白），返回常量 `_DEEPSEEK_V4_PRO_MODEL`；非官方端点照旧原样返回。相对第 1 轮候选多了常量与函数体里的四行。主会话读代码核对的依据：`api/main.py` 的 `_warmup_model_names`、`_warmup_model_targets`、`_probe_runtime_config` 都对模型名做了 `.strip()`，分析路径直接取配置里的原名；`UnifiedChatOpenAI._is_reasoning_model` 用 `startswith("deepseek-v4-")`，带前导空白的名字判不上。
  - 测试文件 46 条变 64 条：V4 Pro 的五种写法（官方写法、两种大写、首尾半角与全角空白、制表符）在两个官方地址上都返回官方写法（10 条）；`deepseek-v4-prox`、`deepseek-v4-pro-2`、`my-deepseek-v4-pro`、`v4-pro` 原样返回（8 条）；带空白与大写的 V4 Pro 经 `OpenAIClient` 构造后是官方写法、不传 `temperature`（1 条）；五个像退役名字的更长名字不被改写（5 条）。
- 返工后的验证（副本，`proto/gate-copy-r2.txt`、`proto/mutation-r2.txt`、`proto/related-after-r2.txt`）：新文件 64 条；卡的门禁 199 passed；相关 12 个测试文件 616 passed（改动前 558）；14 个变异全部变红（`proto/mutate_r2.py.txt`）。目标可由 HEAD `8892d10` 加 `proto/patch_proto_r2.py.txt` 复现，与 `round2/` 的两个副本逐字节相同。

## 4. 实现工落地第 2 轮（23:46 至 23:49）与派复审前的核对（主会话）

- 实现工（`SendMessage` 接第 1 轮那位）按 `worker-brief-r2.md` 两次 `cp` 整体替换，返回 PASS、门禁末行 `199 passed in 36.43s`。主会话核对（23:49）：HEAD 仍是 `8892d10`、暂存区为空、`docs/` 之外只有两个路径（都是 ` M`）、两个文件的指纹与 `round2/target-sha256.txt` 相同（`87a687d0…`、`c69e3336…`）、受保护文件前后一致（`protected-after-worker-r2.txt`）。实现工顺带观察到 `[UPSTREAM-1215-004]` 标签在退役集合上方的注释里、新常量的三行注释不含标签字样——属注释摆放，没有改。
- 工作树里卡的门禁 199 passed（`23:51`），`git diff --check` 无输出，两个文件 `py_compile` 通过；门禁前后包目录下 delta log 的文件清单与修改时间相同（这张卡的门禁不启动真实风控经理节点）。
- 派复审前主会话把自己写进文档的说法对着 `api/main.py` 再核了一遍，改了三处文字（不动代码）：`docs/LLM_API_USAGE.md`、本卡登记、`UPSTREAM-1216-005` 的描述里“第一次分析时报‘配置的模型名称不被服务商支持’”是条件成立的——`_ANALYSIS_ERROR_HINTS` 的那条正则（`Unsupported model|invalid_parameter.*model|model.*not.*(exist|found)`，不分大小写）命中时才给这句提示，别的措辞只显示脱敏后的原始错误；三处都改成带条件的说法。另在 `UPSTREAM-1208-017` 的登记里补记目录版本号已由本卡升到 `2026-12-16`（那张卡的描述写的是立卡时的状态）。核对过的其它说法：`_probe_runtime_config` 只取快档（缺了才取深档）；`_run_config_warmup` 的失败只写 WARNING；`_should_trigger_config_warmup` 触发后后台任务预热常规模型与推理模型；手动的“测试连接”（`frontend/src/pages/Settings.tsx` 第 322 行调 `POST /v1/config/warmup`）逐个模型探测、把每个模型的报错放进结果；用户有覆盖配置时中档与 ultra 档映射到深档；设置页文案“保存模型配置前，系统会先测试连通性”在第 566 行；设置页里没有中档、ultra 档或费用的提示。
- 范围指纹 `scope-before-review-r2.txt`（DIGEST `457636c7…`）。派复审时本机时间 23:5x，后端没有已建立的连接。

## 5. 第 2 轮独立复审（23:55 至 00:28）与入库

- 结论：PASS，P3=2（解析器原文 `PASS`，退出码 0）。复审前后的守卫一致：HEAD `8892d10`、暂存区为空、范围指纹 `457636c7…`（`scope-after-review-r2.txt`）、受保护文件（`protected-after-review-r2.txt`）、`git status` 前后相同（`status-after-review-r2.txt`）。报告原文 `docs/reviews/UPSTREAM-1215-004-20261216-r2-independent-review.md`，由复审员的输出文件 `cp` 而来（15,718 字节）。复审员是全新上下文的 independent-reviewer。
- 两条建议级都没有改码，处置见卡上的复审记录：`test_v4_pro_is_left_alone_elsewhere` 对新加的归一支没有分辨力（留给下次动这个文件时补参数）；DEVLOG 里引用的差分是第 1 轮对透传版做的（入库前已改准）。
- **复审员自己报告的一次越界**：它的网络护栏自测第一次没有生效——Homebrew 的 Python 自带另一个 `sitecustomize` 先被加载，自测脚本没有先断言护栏已加载就往下做外部调用——做了一次 `api.deepseek.com` 的 DNS 解析和一次向 `1.1.1.1:443` 的 TCP 连接尝试（约 75 秒后超时，没有建立连接、没有发出数据），脚本在这一步异常退出；没有向任何模型厂商发 HTTP 请求，没有用任何密钥，没有费用。之后它把自测改成先核对补丁对象、不成立就中止，并补做了阴性对照。主会话的处置：如实记在这里、DEVLOG、卡面与给孟的汇报里；之后给复审员的派发说明加一句“探针脚本开头先断言护栏已生效，不要依赖 `sitecustomize` 自动加载”。
- 复审员在“未覆盖”里指出的一处口径：第 1 节与派发说明第七节引用的 19:1x 原话里，“004 的话，你再修一轮嘛”按 DEVLOG 的 UPSTREAM-1215-003 条目指的是 UPSTREAM-1208-004（19:1x 时本卡还没领），不是本卡返工的授权；本卡的返工在规则给的两轮之内，本卡的授权是那句话的后半句“一直领卡继续做，到明天早上 9 点之前”。第 1 节的写法已在入库前改准。
- 入库：提交 `3d0a65f`（本地，未 push）。入库前 `subagent_guard.py index` 对照 `scope-before-review-r2.txt`：两个代码文件逐字节相同（DIGEST `457636c7…`），其余 47 个暂存路径都是文档与运行档案；`release` 无下游、未写入 TASKS.md。入库后只读核对：HEAD `3d0a65f`，提交里的两个代码文件指纹与复审时相同。`round1/` 与 `round2/` 的整文件副本入库前已去掉（见各自的 README.txt 与指纹）。线上还没加载，要不要重启等孟定。
