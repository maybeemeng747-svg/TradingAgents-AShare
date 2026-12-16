# LLM API 使用规则

> 这份文档给 OpenClaw、OpenCode、Codex 和后续子 agent 使用。目标是让大家知道当前项目有哪些模型配置，同时避免擅自消耗用户 token 或泄露密钥。

## 先读和先查

任何 agent 如果要改模型、调用模型、排查模型问题，先读：

1. `docs/MODEL_API_CATALOG.md` — 项目支持的模型端点目录
2. 本文件 — 模型 API 使用边界
3. 运行只读审计脚本：

```bash
source .venv/bin/activate
python scripts/audit_llm_config.py
```

脚本只输出 provider、base URL、模型名和 `HAS_KEY/NO_KEY`，不会解密或打印 API Key。

## 当前本机主配置快照

最后审计时间：2026-12-08

| 字段 | 当前值 |
|------|--------|
| provider | `openai` |
| base_url | `https://open.bigmodel.cn/api/coding/paas/v4` |
| quick_model | `glm-5.3-flash` |
| deep_model | `glm-5.4` |
| max_debate_rounds | `2` |
| max_risk_discuss_rounds | `1` |

2026-12-08 由用户决定并授权切换（此前为 DeepSeek `deepseek-v4-flash` / `deepseek-v4-pro`）。两个模型各做过 1 次探测，见 `docs/DEVLOG.md` 2026-12-08 条。

当前主用户保存的 key scope：

| key_scope | 状态 | 备注 |
|-----------|------|------|
| `openai:https://open.bigmodel.cn/api/coding/paas/v4` | `HAS_KEY` | 默认推荐，智谱 Coding Plan |
| `openai:https://token-plan-cn.xiaomimimo.com/v1` | `HAS_KEY` | 小米 MiMo Token Plan |
| `openai:https://api.deepseek.com` | `HAS_KEY` | DeepSeek 旧端点 scope，保留兼容 |
| `openai:https://api.deepseek.com/v1` | `HAS_KEY` | DeepSeek 当前 TA 配置 scope |

## 使用边界

- 定时任务：用户主动创建并启用的定时分析任务可以正常消耗 token。
- 手动分析：用户明确要求“跑一次分析/测试模型/验证报告”时，可以使用当前配置。
- 代码工作：agent 改代码、写测试、做 review 时，不应自行调用付费 LLM API 来完成普通 coding 工作。
- 需要 live LLM 的测试：必须先说明 provider、base_url、模型名、预计调用次数，并向用户确认。
- 模型切换：不要擅自把默认模型切到 DeepSeek、OpenAI、Moonshot 等付费端点；如需切换先问用户。
- 密钥处理：禁止读取、解密、打印、复制、提交任何 API Key 明文。只能使用 `HAS_KEY/NO_KEY` 级别的信息。
- 流式输出的两种标注（2026-12-16，UPSTREAM-1208-003 与 UPSTREAM-1215-003）：`finish_reason` 是 `length`/`max_tokens`/`token_limit` 时，正文末尾追加“【输出被截断】…”；流正常结束却一次都没出现 `finish_reason`、并且已经吐出过正文时，追加“【输出中断】…”——只对采过真实流样本、证明正常结束一定发 `finish_reason` 的地址启用（智谱 coding 端点 `https://open.bigmodel.cn/api/coding/paas/v4`、DeepSeek `https://api.deepseek.com` 及其下的路径），按 base_url 判断、不按模型名；其余地址只打 WARNING `[LLM Interruption]`，不标注。两种标注都会让带它的交易方案降级为“等待人工复核”。有分片但没有吐出任何正文的流（例如只有推理内容就断开）不标注、只打 WARNING；一个分片都没有的响应（空正文、只有 `[DONE]`）由库直接抛异常、分析失败，这是既有行为，不是标注。新增提供方或更换端点地址时，先向孟说明并征得确认后采一次原始流样本（做法与授权记录见 `docs/task_runs/UPSTREAM-1215-003-20261215-190318/task.md` 第 1 节），证明正常结束一定发 `finish_reason` 再加进启用范围。

## 推荐默认

当前本机主配置（2026-12-08 起，用户选择）：智谱 Coding Plan 上决策档用 GLM-5.4、快档用 GLM-5.3-Flash，即上面的「当前本机主配置快照」。

```text
provider=openai
base_url=https://open.bigmodel.cn/api/coding/paas/v4
quick_model=glm-5.3-flash
deep_model=glm-5.4
```

备选是 DeepSeek V4.1 Flash（成本更低，且不与代码执行器抢额度）：

```text
provider=openai
base_url=https://api.deepseek.com/v1
quick_model=deepseek-flash
deep_model=deepseek-flash
```

旧 `deepseek-chat`、`deepseek-reasoner`、`deepseek-v4-flash` 在官方端点上读取配置时改写成 `deepseek-flash`（不回写数据库）。`deepseek-v4-pro` 自 UPSTREAM-1215-004 入库并重启后端之后可选（孟 2026-12-15 定“可以恢复可选”）：在设置页把推理模型填成它就原样使用，不再被改写成 `deepseek-flash`（大小写与首尾空白会归一成官方写法 `deepseek-v4-pro`）；两档预置仍是 `deepseek-flash`。三点提醒：(1) 价格以 DeepSeek 官网价格页为准，按立卡时的口径 V4 Pro 高于 Flash，要省钱不要选它；(2) 推理模型填成 V4 Pro 后，中档与 ultra 档也跟着用它（现有的档位映射规则），界面上没有这一层的费用提示；(3) 保存设置时的同步探测只测常规模型——推理模型的名字若已失效，保存照样成功，失败只进服务端日志，要到第一次分析才报错（提供方回“Model Not Exist”一类措辞时提示“配置的模型名称不被服务商支持”，别的措辞只显示脱敏后的原始错误）。所以第一次用 V4 Pro 之前，先在设置页点一次“测试连接”（它会逐个模型探测并把报错显示出来）。这张卡没有做 live 调用验证模型名。切换模型名时使用 `warmup=false`，避免仅为配置迁移产生一次额外调用。

2026-12-15 孟定：DeepSeek 两档预置都用 `deepseek-flash`，与上面这份备选配置一致；TradeFlow 深度分析不再默认拦截 DeepSeek——`StrategyConfig.deep_ta_deepseek_authorized` 与 `DeepTADispatcher.deepseek_authorized` 默认 `True`、默认屏蔽表为空，要重新拦就把授权开关设为 `False`（改动见 `docs/DEVLOG.md` 的 UPSTREAM-1208-013 条）。两点说明：这道闸目前没有被任何生产路径调用，解禁只是把默认值、测试和文档改成一致；旧的 `deepseek-chat`、`deepseek-reasoner`、`deepseek-v4-flash` 仍按上面的规则改写成 `deepseek-flash`；V4 Pro 已由 UPSTREAM-1215-004 恢复可选（见上一段）。
