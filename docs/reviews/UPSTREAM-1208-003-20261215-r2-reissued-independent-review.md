PASS

**门禁**

复审对象与工作树一致：三个被审文件的 sha256 与主会话 r2 的 scope 快照相同（测试文件 `bee28d84…`、openai_client `a7c7bc97…`、rate_limiter `0ce5dbf5…`）。复审前后工作树指纹一致（HEAD `d70c6f7`，`git status --short` 不变，`git diff | shasum -a 256` 前后都是 `4d61f4c7…`，暂存区为空）。生产库 mtime 未变。改动只落在允许路径内。

1. 门禁 1，副本里跑：`PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python bash scripts/isolated_pytest.sh <卡上的七个文件> -q`。退出码 0，最后一行 `234 passed in 37.99s`。
2. 门禁 2，工作树里只读跑：`git diff --check`。退出码 0，无输出。
3. 门禁 3，副本里跑：`python -m py_compile` 两个模块。退出码都是 0。

我的探针、变异脚本与原始输出都在 `/tmp/ta-review-r2-files.NEBYBe/`，三个临时副本已删。重建办法同第 1 轮，探针拷到副本 `tests/` 下经 `isolated_pytest.sh <文件> -q -s -W ignore` 跑。

第 1 轮八条逐条核对：

- 上一轮的那条 P1（空正文截断被算成中性票）已修。真实节点探针重跑：`length_thinking_only` 下市场分析师、多头研究员、激进风控、交易员、研究总监五个节点的输出与 HEAD 基线逐项相同（报告为空、无标注、无崩溃），`length`（非空正文）的标注照常出现。
- `probe_empty_variants.py`（真实库经真实市场分析师节点，再进研究总监计票与基本面门禁）回答“正文为空的其它写法”：
  - 真正为空的写法与 HEAD 逐项一致：只有思考、只有 role 加 finish、空 content 分片加 finish（流式三种），`content` 为 null 或空串（非流式两种）。报告都是空串、不计票、不进门禁，日志是“未在正文标注（正文为空或不是纯文本）”。
  - 只有空白（换行、空格、不换行空格、零宽空格、制表换行）、只有标点、只有 Markdown 标题、只有 VERDICT 注释、注释半截：现在和 HEAD 一样被计票（中性，或注释里的方向）并进门禁，文本多了标注，计票与门禁结论不变。见下面第 4 条。
  - `content` 是分块列表：非流式不标注，文本与 HEAD 相同。见下面第 3 条。
- 第 1 轮的 `probe_consensus.py` 与 `probe_fundgate.py` 在最终代码上重跑，输出与第 1 轮相同；它们是手工把标注接到空文本上，最终代码不再产出这种文本，结果不对应可达状态。端到端结论以上面两条为准。
- 两个信号量不一致已修：`async created under env=5, env changed to 7, thread created` 得 async 5、thread 5（第 1 轮是 5 和 7）。`_get_async_semaphore` 加锁后，8 线程各 200 次加一个事件循环 50 次同时创建：无死锁，两边同一个对象。
- 代码标注已补：两个模块共 7 处，含 `astream_with_retry`（rate_limiter.py:295）、`astream`（openai_client.py:101）、写回上限处（rate_limiter.py:110）。
- 走真实库的用例已补：`TestRealLibraryErrors` 有区分力。把 408/409 改成不重试，真实库的 408、409 两条变红；5xx 不重试，四条变红；首个分片后也重试，断流那条变红；4xx 归成 5xx，五条 4xx 变红；连接错误退避从 2 秒改成 1 秒，真实库连接错误那条变红；替身改成 SDK 缺省重试，真实库十条变红。
- 基本面门禁那条随 P1 一起消失：只有思考的截断报告 `gate_ran=False`，与 HEAD 相同。
- 记在卡上的三条已知边界（`[DONE]` 之前干净关闭、`delta` 为空的 finish 分片、截断决策不参与门禁）没有改，代码上行为与第 1 轮相同。

第 1 轮的 66 场景真实库矩阵重跑：35 个场景因改动而变（重试类、非空正文的截断标注、403 配瞬时文案），31 个与基线相同；标注只出现在 10 个有非空正文的 length 场景里，非空正文的标注路径没有被返工影响。30 个变异在最终代码上全部仍被杀死。取消与提前退出探针重跑：真实挂起替身下三个场景与基线相同（`CancelledError` 传播、请求 1 次、不重试）；消费者 break 或抛异常时无警告。

本轮新增 21 个变异，51 个合计杀死 45 个。说明点名的四个都按预期变红：
- `has_text` 恒为真：`astream_appends_no_notice_when_nothing_was_written`、`real_library_thinking_only_answer_stays_empty`、`empty_report_is_not_a_vote_for_the_research_manager` 三条变红。
- `marked = isinstance(content, str)`：`invoke_keeps_an_empty_answer_empty` 变红。
- 去掉写回 `_max_concurrent`：`async_and_thread_semaphores_share_one_limit` 变红。
- 日志恒说已标注：invoke 与 astream 两条路径各让对应的空正文用例变红。

`_log_truncation` 的措辞与事实一致：空正文时是“未在正文标注”，有正文时是“已在正文末尾标注”，流式与非流式都核对过。

**发现**

- [P3] tests/test_upstream_1208_003_llm_resilience.py:289 — 端到端用例的共识断言没有区分力：`others` 六份都是无 VERDICT 的“正文”，全算中性，多一张中性票不改变 `_build_consensus_block` 的结果，所以它对第 1 轮的缺陷文本（只有标注）也成立；证据：`_build_consensus_block({"market_report": 标注, **others}) == _build_consensus_block(dict(others))` 为 True（`probe_r2_extra.py`）；删掉这条断言（变异 N23）和删掉 `assert report == ""`（N24）各自都存活；空报告不投票的行为由另外三条用例锁住（`has_text` 恒为真时它们变红）；要让这条断言有效，`others` 需要带方向分歧；verified
- [P3] tradingagents/llm_clients/rate_limiter.py:108-112 — `_get_async_semaphore` 这次加的锁与写回没有并发用例；证据：去掉 `with _semaphore_lock`（变异 N08）后新测试文件 107 条仍全过；探针 `probe_r2_extra.py` 的争用场景无死锁、两边同一个对象；verified
- [P3] tradingagents/llm_clients/openai_client.py:51 — 非流式对 `content` 是分块列表的截断既不标注也没有用例；证据：真实库 `invoke: content list, with text` 文本不变、日志“未在正文标注（正文为空或不是纯文本）”；把判定改成 `bool(content)`（变异 N10）存活，而这时会执行列表加字符串；生产 `get_llm()` 不设 `output_version`，`content` 恒为字符串；verified
- [P3] tradingagents/llm_clients/openai_client.py:51 — 只有空白、只有标点、只有 VERDICT 注释的截断仍被研究总监计票并触发基本面门禁，与改动前一致，属既有边界，但卡的“复审记录”没有把它列进已知边界；这类正文加不加标注也没有用例锁定；证据：`probe_empty_variants.py` 九种写法在最终代码与 HEAD 上都是 `voted=True`、`gate_ran=True`；把判定改成 `content.strip()`（变异 N12）存活；verified
- [P3] docs/DEVLOG.md:1 — 环境变量说明仍未写进 DEVLOG，说明里写的是入库时写；证据：`git status --short -- docs/DEVLOG.md` 无输出，`grep -c "TA_MAX_CONCURRENCY" docs/DEVLOG.md` 得 0；verified

**未覆盖**

- 真实提供方（智谱、MiMo、DeepSeek）的真实流格式与错误形态未实测，全部是按文档形态构造的替身响应；不联网。
- 真实浏览器、SSE 与“停止”按钮未实测。
- `output_version` 为 v1（分块内容）的流式路径：标注分片是字符串而其它分片是列表，但真实市场分析师节点在 HEAD 与最终代码上都抛 TypeError，这条路径本来就不可用，没有再往下看。
- 取消探针里 `cancelled_while_waiting_first_byte` 的“取消被吞”仍是替身缺陷造成的假阳性（用协程冒充响应体），不是取消行为；真实挂起替身下前后一致。
- 真实库用例没有覆盖超时（`ReadTimeout`、`WriteTimeout`、`PoolTimeout`）、流中途的 SSE error 事件、空响应体；我的 66 场景矩阵确认这些路径现在行为正确，但库升级后没有用例会变红。
- 主会话的变异与探针没有重跑；全量测试、Anthropic 与 Google 客户端路径按规则没有跑。
- “只有空白”的截断在现网的发生率没有数据。