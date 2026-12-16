# 独立复审派发说明 r2 —— UPSTREAM-1215-003（流式输出漏标补齐：结束标记之前断开的流）

## 一、复审对象

相对 HEAD（`ff7c8f0`）的未提交 diff。代码三个路径：

- `tradingagents/llm_clients/openai_client.py`（相对第 1 轮没有变，指纹 `1dce5d64…`）
- `tradingagents/agents/utils/trade_setup.py`（相对第 1 轮没有变，指纹 `06d54802…`）
- `tests/test_upstream_1215_003_stream_gap_flags.py`（新文件，61 条变成 69 条，指纹 `5867e73c…`）

文档：`docs/TASKS.md`（本卡的更正记录加了第二处、新增复审记录；新立一张 proposed 卡 `UPSTREAM-1216-004`）、`docs/DEVLOG.md`（本卡条目改准，并加了第 1 轮 FAIL 与返工一段；第 2 轮结论处是占位符）、`docs/LLM_API_USAGE.md`（“使用边界”那条的说法改准）、运行档案 `docs/task_runs/UPSTREAM-1215-003-20261215-190318/`（主会话的自述，不是证据；`task.md` 第 4 节是第 1 轮与返工的记录，`round2/` 是本轮的测试文件副本，`proto/mutation-r2.txt`、`proto/gate-copy-r2.txt` 是本轮的验证）。第 1 轮报告 `docs/reviews/UPSTREAM-1215-003-20261216-r1-independent-review.md` 是你第 1 轮的原文，不用重审。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-003:`。这是第 2 轮复审：第 1 轮 FAIL 之后的返工，规则给的两轮修复名额用了一轮；本轮 PASS 就入库（本地提交，不 push），再 FAIL 就停下交孟。

## 二、第 1 轮的结论与本轮做了什么（供定位，不是证据）

第 1 轮：FAIL，P2=1、P3=6。

1. **P2，零分片的响应走不到标注那一步**：本轮两个源文件没有动。返工只改用例与文档——那条把 `astream_with_retry` 换成空生成器的用例删掉，换成走真实库的三种空响应（空正文、只有 `[DONE]`、只有空行），断言库抛 `ValueError: No generation chunks were returned`、不打 `[LLM Interruption]`，把“失败即停”钉住；“有分片但没正文只打 WARNING”保留（只有推理分片就断开，你第 1 轮确认这一种子情形真实可达）。卡的更正记录加第二处（实现要点第 (4)(5) 条的说法不属实，卡上原文保留、以更正记录为准），`docs/LLM_API_USAGE.md` 与 DEVLOG 的说法改准。
2. **新测试文件把结论写进包目录下的 delta log**：文件里加 autouse fixture `_isolated_delta_log`，把 `delta_check.DELTA_LOG_DIR` 指到本用例的 `tmp_path`；走真实风控经理节点的那条用例断言结论落在那里。只管这一个文件——门禁里别的文件（UPSTREAM-1215-002 的等）仍会写，那是 `UPSTREAM-1215-006` 的事（主会话已只在副本里试过全局 fixture 的做法，没有并进本卡）。
3. **空串 finish_reason 那条“钉现状”的说法不属实**：用例补上“没有任何分片的 metadata 带空串”的断言；卡与 DEVLOG 的说法保留（现在两条都同时钉机制与结果）。请你用第 1 轮模拟“未来的库”的办法再看一次：保留空串的库应当让这条变红。
4. **断流 WARNING 原样打印 base_url**：没有改码，卡的复审记录里记为已知边界（既有的构造客户端 `print` 打印的是同一个地址）。
5. **范围的几种写法判为范围外**：没有改码；范围表加了六行，把带 userinfo、显式端口、`http://`、裸域名带查询串、尾点域名钉为范围外，类说明写明是本卡的已知边界。base_url 留空靠 `OPENAI_BASE_URL` 的写法只在卡上记为边界，没有用例。
6. **别的收尾值不标注不告警**：没有改码、没有扩本卡范围；另立 proposed 卡 `UPSTREAM-1216-004`（在 `docs/TASKS.md` 里，`UPSTREAM-1216-003` 之后），待孟定。
7. **你第 1 轮存活的 5 个变异**：补了三处用例——正文是内容块数组时照样标注、范围表加带 userinfo 的地址、断言日志级别是 WARNING 且同一次断流只有一条；仍存活的两个（中断标注改一个字、去掉开头的两个换行）记为接受：用例按常量比对，文案本身是契约。主会话本轮的 26 个变异在 `proto/mutation-r2.txt`。

以上凡是没有改码、只记为边界的处置，你认为不该这样处置，那就算发现。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py tests/test_upstream_1215_002_truncated_plan_downgrade.py tests/test_trade_setup.py tests/test_mimo_client.py tests/test_market_analyst.py tests/test_upstream_1215_003_stream_gap_flags.py`（主会话在副本里跑出来是 515 passed）
2. `git diff --check`
3. 三个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 1 轮的 P2 是否真的收口**：三种空响应走真实库的结果；卡、`docs/LLM_API_USAGE.md`、DEVLOG、新测试文件的 docstring 里关于“没有正文”的说法现在是否处处准确（哪一种只打 WARNING、哪一种分析失败）；“分析失败”这个结局从用户操作视角能不能接受——你第 1 轮追过 API 层两条路径（多周期路径再抛、单周期路径吞掉后取字段抛 KeyError，都落到任务失败），请再确认没有任何一条路径把这种失败变成一份看着完整的报告。
2. **新测试文件的自保**：在副本里跑这个文件前后比对包目录下 `tradingagents/portfolio/analysis/delta_log/` 的文件清单与修改时间，确认本文件不再写那里；真实链路用例里那条“结论落在临时目录”的断言是不是真的在证明这件事（把 fixture 去掉看它会不会红）；文件里还有没有别的没还原的状态。
3. **新增与改动的用例是否空转**：内容块数组那条——真实库把分段数组当正文放行了吗，断言是不是在证明“算作已写出正文”；userinfo 那一行钉的是范围外的写法，你觉得应该算范围内的话就算发现；日志级别与单条的断言去掉之后哪个变异会漏。
4. **记为边界、没有改码的四条**（base_url 原样进日志、范围的几种写法与 `OPENAI_BASE_URL`、别的收尾值、两个存活的变异）：卡与 DEVLOG 的写法是否准确、与代码行为是否一致；别的收尾值那一条，智谱文档里确有的 `sensitive` 一类值不标注不告警，仅另立 proposed 卡而不在本卡修，你认不认。
5. **变异**：至少——去掉 fixture；去掉空串那条的机制断言；`has_text` 只认字符串正文；范围放宽到带 userinfo 的地址；日志级别改成 ERROR；把三种空响应的用例改回“空生成器”的写法（看它是否仍然过——过了就说明新用例没有钉住真实路径）。逐个确认有变红的用例并报出是哪条。
6. **卡与文档**：更正记录第二处、复审记录、新立的 `UPSTREAM-1216-004` 的内容与事实是否一致；数字（69 条、515、26 个变异 24 个变红、全量的数字）对不对；`tradingagents/prompts/`、`rate_limiter.py` 没被碰；两个源文件的指纹与第 1 轮相同。
7. **既有失败**：门禁六个文件应当全绿；全量套件在 HEAD `ff7c8f0` 就有 23 条红的，失败集合应当与改动前相同（主会话返工后在副本里是 `23 failed, 15634 passed, 21 skipped`，清单在运行档案 `proto/full-suite.txt`）。
8. 三个视角都要再走一遍，重点放在本轮变了的东西上：实现者；用户操作（分析里某个 Agent 的流断开时报告与最终决策显示什么；响应为空时分析怎样失败、界面会看到什么）；风控与数据真实性（有没有哪种断流会被当成完整结论放行；全程离线、无生产库写入）。
9. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；你第 1 轮报告里的结论可以引用，本轮的改动要自己重跑。

## 五、约束

只读；实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`、`node_modules`、`dist`），跑完删掉；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前；不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不访问网络与真实模型接口；不跑全量测试（要跑就在临时副本里跑）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；`docs/reviews/UPSTREAM-1215-003-20261216-r1-independent-review.md` 不改；任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。生产库文件（`tradeflow.db`、`tradingagents.db-wal`）与包目录下的 `tradingagents/portfolio/analysis/delta_log/` 在仓库工作树里都不要写：前者会随线上后端的请求变化，后者是线上的 C-005 数据——在仓库工作树里不要跑会启动真实节点的测试，要跑就在副本里跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的更正记录或复审记录、并写明处置的事项（断流二、空串 finish_reason、base_url 原样进日志、范围的几种写法与 `OPENAI_BASE_URL`、别的收尾值另立卡、已持仓且方案不完整时的离场口径、质检条目文案沿用“被截断”、门禁里别的文件仍写 delta log），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-16 晚上，本机时间 22:2x，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断。
