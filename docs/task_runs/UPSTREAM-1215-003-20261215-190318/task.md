# UPSTREAM-1215-003 运行档案（领卡之前只做了采流）

## 1. 三次真实调用的原始流（2026-12-15 19:03，领卡之前）

- 授权：孟 18:2x 说“那你就列一个卡吧，然后做 3 次真实调用的原始流”；主会话向孟说明了每家一次、共三次、失败不自动重试、每次只生成几十个 token。
- 做法：`live-stream-samples/raw_stream_probe.py`。密钥在进程内经应用自己的解析函数（`auth_service.get_user_provider_api_key`）取得后直接交给 HTTP 客户端，不打印、不落盘；数据库用 SQLite 在线备份接口从只读连接做一份临时快照，生产库文件没有被读写连接打开，快照跑完即删；记录里的错误正文与异常文案都过了一遍去密钥的替换。输出只有流的结构（每个事件的键、`delta` 的键与类型、`finish_reason`、usage、有无 `[DONE]`）和模型回复的那两个字。
- 中途出过的错：前两次运行都没有发出任何请求——第一次在查“哪个用户有密钥”那一句写错了查询；第二次读不到 `.env` 里的加密口令（脚本在仓库外，`load_dotenv()` 没按工作目录找），三家都报 NO_KEY 后跳过；第三次修好了取密钥，但脚本里的 `httpx` 是在函数内导入的，第一次调用在发请求之前就抛了 `NameError`。之后用一把无效密钥重放同一段代码路径确认就是这个原因（服务端回 401，不耗额度），修掉之后才正式发出三次请求。
- 结果：
  - 智谱 coding 端点，`glm-5.3-flash`：HTTP 200，105 个数据事件加 `data: [DONE]`；推理分片的 `delta` 是对象（`role` 加 `reasoning_content`），最后一个数据分片 `delta = {"role": "assistant", "content": ""}`、`finish_reason: "stop"`、同一个分片带 usage；没有 `delta` 为 null 的分片。首字节 1.02 秒，共 1.98 秒。
  - DeepSeek 官方 `/v1`，`deepseek-flash`：HTTP 200，34 个数据事件加 `data: [DONE]`；推理分片的 `delta.content` 是 null 但 `delta` 本身是对象；最后一个数据分片 `delta = {"content": "", "reasoning_content": null}`、`finish_reason: "stop"`、同一个分片带 usage；没有 `delta` 为 null 的分片。首字节 0.22 秒，共 0.41 秒。
  - MiMo token-plan 端点，`mimo-v2.5`：HTTP 401，`{"error": {"message": "Invalid API Key", "code": "401", "type": "invalid_key"}}`，没有样本。设置页里这把 MiMo Key 已经失效。
- 对补法的结论（已写回任务卡）：两家有样本的提供方正常结束时都在最后一个数据分片上带 `finish_reason`，所以“流正常结束却一次都没出现 `finish_reason`”对它们是可靠的异常信号，断流一的标注可以启用；MiMo 没有样本，不启用。两份样本里都没有 `delta` 为 null 的收尾分片，断流二没有证据，不再做。
- 没有取到的：长度上限处的收尾格式（两份都是 `finish_reason: "stop"`）；MiMo 的样本。
- 同一时段生产库的写入：19:03:07 `tradingagents.db-wal` 的修改时间变了，只读核对是 `user_tokens.last_used_at` 更新到 19:03:07（后端访问日志同刻有一条持仓导入试跑的页面请求），是孟在网页上操作时运行中的后端写的，与本探针无关。

## 2. 领卡

（待领卡时续写。）
