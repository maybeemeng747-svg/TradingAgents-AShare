# 独立复审派发说明 r2 —— UPSTREAM-1208-003（第 2 轮，也是规则允许的最后一轮）

## 一、第 1 轮结论与本轮对象

第 1 轮判 FAIL（P1=1、P3=7），报告在 `docs/reviews/UPSTREAM-1208-003-20261215-r1-independent-review.md`。本轮请对**相对 HEAD（`d70c6f7`）的完整 diff** 重新下结论，不只是看增量：

- `tradingagents/llm_clients/rate_limiter.py`
- `tradingagents/llm_clients/openai_client.py`
- `tests/test_upstream_1208_003_llm_resilience.py`（新文件）

任务卡 `docs/TASKS.md` 里 `### UPSTREAM-1208-003:` 的“实现要点”第 1 点补了一句“正文为空的截断不往正文里写标注”，并加了一条“复审记录”。

## 二、相对第 1 轮改了什么（供定位，不是证据）

- **P1（正文为空的截断被算成一张中性票）**：`_mark_truncated` 只在正文非空时追加标注，正文为空就保持为空；`astream` 记录流里是否出现过正文（`has_text`），被截断且写过正文才补标注分片；`_log_truncation` 多一个 `marked` 参数，日志写明“已在正文末尾标注”还是“未在正文标注（正文为空或不是纯文本）”。用例：新增 `TestTruncatedEmptyAnswer` 四条——`invoke` 保持为空、`astream` 不补标注、走真实库的“只有思考没有正文”、真实的市场分析师节点拿到空报告时 `_build_consensus_block` 的结果与没有这份报告相同；措辞用例里原先“标注单独出现时读成中性”的断言换成了“带不带标注解析结果相同”。
- **P3（两个信号量可能不一致）**：`_get_async_semaphore` 在 `_semaphore_lock` 里创建信号量，并把解析出的上限记回 `_max_concurrent`；用例 `test_async_and_thread_semaphores_share_one_limit`。
- **P3（缺代码标注）**：`astream_with_retry` 与 `astream` 上方各加一行 `# [UPSTREAM-1208-003] llm_resilience`，写回上限那一行也有。
- **P3（走真实库的用例覆盖面）**：新增 `TestRealLibraryErrors`——429/500/502/503/504/408/409 首个分片之前重试，400/401/403/404/422 第一次就抛，连接错误重试，首个分片之后断流原样抛且不重试；`_FakeProvider` 多了 `first_status` 与 `thinking_only` 两个开关。
- **没有改、记在卡上的已知边界**：服务端在 `[DONE]` 之前干净关闭连接时没有 `finish_reason`，不标注；带 `finish_reason` 但 `delta` 为空的分片被库整片丢弃，不标注；截断的最终决策仍按正文解析成 BUY/SELL/HOLD，标注不参与任何门禁。DEVLOG 在入库时写。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_llm_rate_limiter.py tests/test_mimo_client.py tests/test_deepseek_v41_upgrade.py tests/test_market_analyst.py tests/test_b001r1_mimo_config_routing.py tests/test_config_fallback.py`（主会话跑出来是 234 条全过）
2. `git diff --check`
3. 两个模块各自 `python -m py_compile`

## 四、必须做的检查

1. 第 1 轮八条逐条核对。P1 是否真的修掉：请把你的 `probe_consensus.py`、`length_thinking_only` 节点探针与 `probe_fundgate.py` 在最终代码上重跑。“正文为空”还有别的写法——只有空白字符、只有 VERDICT 注释、只有标点、`content` 是分块列表——各自现在是被跳过还是被算票，与改动前是否一致。
2. 你第 1 轮的 66 场景真实库矩阵、30 个变异、取消与提前退出的探针，在最终代码上全部重跑。
3. 新增的真实库矩阵用例是否真有区分力：把实现改坏（例如 `has_text` 恒为真、`marked = isinstance(content, str)`、去掉写回 `_max_concurrent`、日志无论是否标注都说已标注），各自应让哪条用例变红，请自己跑出来。
4. 完整 diff 相对改动前有没有新的行为变化：非空正文的截断标注路径有没有被这次返工影响；`_log_truncation` 的措辞是否与事实一致；`_get_async_semaphore` 加锁之后在事件循环里有没有死锁或阻塞的可能。
5. 主会话的说明不是证据。

## 五、约束

同第 1 轮：只读；实验只在 `mktemp -d` 的临时副本里做；不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。

本机时间 14:00 到 18:00 是高峰时段，不跑重活。如果到 13:45 还没做完，就停下来，把已经得到的结论按格式返回，没做完的列在“未覆盖”一节。

## 六、报告格式

同第 1 轮：第一行只写 PASS、FAIL、UNKNOWN 之一；门禁、发现、未覆盖三节；除发现行的行首标签外，任何位置都不要出现方括号级别标签，非发现行不要以级别开头。你的任务是找失败，不是找批准。
