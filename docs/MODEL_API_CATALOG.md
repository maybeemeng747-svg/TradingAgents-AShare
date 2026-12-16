# 模型 API 调用目录

> 统一记录项目知道如何调用的模型端点。实际 API Key 存在用户加密配置或环境变量中，本文和接口都不包含密钥。

代码目录：`tradingagents/llm_clients/model_catalog.py`

API 目录：`GET /v1/config/model-catalog`

使用规则：`docs/LLM_API_USAGE.md`

脱敏审计脚本：

```bash
python scripts/audit_llm_config.py
```

## 推荐默认

2026-12-08 起本机 TA 日常分析使用 **智谱 Coding Plan**：深档 GLM-5.4（研究员、交易员、研究总监、风控经理等决策角色），快档 GLM-5.3-Flash（信息收集、意图解析、报告抽取）。它与 ZCode 共用同一个额度池；需要把 TA 用量与代码执行器分开时改用 **DeepSeek V4.1 Flash**（两档均 `deepseek-flash`）。当前本机配置：

| 字段 | 值 |
|------|----|
| provider | `openai` |
| base_url | `https://open.bigmodel.cn/api/coding/paas/v4` |
| quick_model | `glm-5.3-flash` |
| deep_model | `glm-5.4` |
| key_scope | `openai:https://open.bigmodel.cn/api/coding/paas/v4` |

## 已整理端点

| id | 名称 | provider | base_url | quick | deep | 备注 |
|----|------|----------|----------|-------|------|------|
| `openai` | OpenAI | `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` | `gpt-4o` | 官方 OpenAI |
| `zhipu` | Zhipu AI | `openai` | `https://open.bigmodel.cn/api/paas/v4` | `glm-4.5-air` | `glm-4.5` | 标准智谱 |
| `zhipu-coding` | Zhipu Coding Plan | `openai` | `https://open.bigmodel.cn/api/coding/paas/v4` | `glm-5.3-flash` | `glm-5.4` | 本机当前默认（2026-12-08 两模型探测通过，默认带思考） |
| `deepseek` | DeepSeek V4.1 Flash | `openai` | `https://api.deepseek.com/v1` | `deepseek-flash` | `deepseek-flash` | 备选；与代码执行器分开用量时使用，优先空闲时段运行；孟 2026-12-15 确认两档都用 Flash，TradeFlow 深度分析不再默认拦截 DeepSeek；`deepseek-v4-pro` 自 UPSTREAM-1215-004 入库并重启后端之后可选（填它就原样使用、不再改写成 `deepseek-flash`；价格以 DeepSeek 官网价格页为准，按立卡时的口径高于 Flash；预置仍是 Flash；第一次用之前先在设置页点一次“测试连接”——保存时的同步探测不测推理模型） |
| `moonshot` | Moonshot AI (Kimi) | `openai` | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` | `moonshot-v1-32k` | Kimi |
| `xiaomi-mimo` | Xiaomi MiMo | `mimo` | `https://api.xiaomimimo.com/v1` | `mimo-v2.5` | `mimo-v2.5-pro` | MiMo 专用适配器 |
| `xiaomi-token-plan` | Xiaomi MiMo Token Plan | `mimo` | `https://token-plan-cn.xiaomimimo.com/v1` | `mimo-v2.5` | `mimo-v2.5-pro` | Token Plan，MiMo 专用适配器 |
| `dashscope` | Alibaba DashScope | `openai` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | `qwen-max` | OpenAI 兼容 |
| `siliconflow` | SiliconFlow | `openai` | `https://api.siliconflow.cn/v1` | 自填 | 自填 | 依 route 决定模型名 |
| `anthropic` | Anthropic Claude | `anthropic` | 空 | `claude-haiku-4-5` | `claude-sonnet-4-5` | Anthropic SDK |
| `google` | Google Gemini | `google` | 空 | `gemini-2.5-flash` | `gemini-2.5-pro` | Google SDK |
| `openrouter` | OpenRouter | `openrouter` | `https://openrouter.ai/api/v1` | 自填 | 自填 | 费用随 route |
| `ollama` | Ollama | `ollama` | `http://localhost:11434/v1` | 自填 | 自填 | 本地模型，无托管 API token 成本 |

## 调用路径

- 主分析：`TradingAgentsGraph` 根据 runtime config 创建 quick/deep/mid/ultra LLM。
- 意图解析：`api/main.py` 使用 `quick_think_llm`。
- 报告结构化提取：`api/services/report_service.py` 使用 `quick_think_llm`。
- 设置页 warmup：`/v1/config` 变更模型或手动 `/v1/config/warmup` 时会调用模型做探测。
- VLM 截图识别：`api/services/vlm_service.py` 读取 `TA_VLM_*`，默认智谱视觉模型。

## 避免误耗 token

- 改模型配置时，如果不想自动 warmup，前端或 API 请求传 `warmup=false`。
- 定时任务使用 `docs/SCHEDULER_TOKEN_GUARD.md` 里的开关。
- DeepSeek 使用峰谷定价；批量分析优先安排在北京时间工作日 `09:00-12:00`、`14:00-18:00` 之外或周末。
