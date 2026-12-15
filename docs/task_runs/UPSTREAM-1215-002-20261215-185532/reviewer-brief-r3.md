# 独立复审派发说明 r3 —— UPSTREAM-1215-002 第二轮修复后的第 3 轮（截断的交易方案一律降级为等待人工复核）

## 一、复审对象

相对 HEAD 的未提交 diff，仍是四个路径：

- `tradingagents/agents/utils/trade_setup.py`
- `tradingagents/agents/utils/readiness_score.py`
- `tradingagents/agents/managers/risk_manager.py`
- `tests/test_upstream_1215_002_truncated_plan_downgrade.py`（新文件，104 条）

三个源文件相对第 2 轮一个字节都没变（指纹与 `round2/target-sha256.txt` 相同）；本轮只换了测试文件。任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-002:`，“复审记录”一行续写了第 2 轮的结论与处置，“已知边界”补了一条待孟定的事项。前两轮的报告在 `docs/reviews/UPSTREAM-1215-002-20261215-r1-independent-review.md`、`…-r2-independent-review.md`。本任务运行档案 `docs/task_runs/UPSTREAM-1215-002-*/`（主会话的自述，不是证据）。

轮次更正：第 2 轮派发说明里主会话写过“这是规则允许的最后一轮”，那是数错了。规则原文是“判 FAIL：修复后重新测试、重新派发复审，最多两轮；仍不通过则停止为 NEEDS_HUMAN”——第 1 轮 FAIL 之后的修复与第 2 轮复审是第一轮，本轮是第二轮，也就是真正的最后一轮。

## 二、第 2 轮的结论与本轮做了什么（供定位，不是证据）

第 2 轮 FAIL，两条 P2 加两条 P3。逐条的处置：

1. **P2，断网护栏在本机代理环境下拦不住**（测试文件:382）：改了。autouse fixture `_no_network` 加封 `socket.socket.connect` 与 `connect_ex`；原来那行 `create_connection` 去掉——变异抽查显示去掉它用例不变，因为它总是先走 `getaddrinfo`，封了域名解析就足够。新增 `TestNetworkGuard` 三条：裸 socket 的 `connect`/`connect_ex` 被拦；域名解析与 `create_connection` 被拦；`asyncio.open_connection("127.0.0.1", 1)` 被拦（数字地址，事件循环发非阻塞连接，就是 httpx 走代理的那条路）。目标故意用回环地址的 1 端口：护栏要是失效，结果是一次被拒绝的本机连接，不是真实连接。你第 2 轮的场景主会话在仓库外副本上复现了：删掉传 `http_async_client`/`http_client` 的两行之后，三条真实链路用例变红，原因是护栏抛的 `RuntimeError: network blocked by test`；把护栏整段去掉再跑同一条链路，变红的原因变成 `httpx.ConnectError`（记录在本档案 `proto/guard-scenario-r3.txt`，主会话的自述）。
2. **P2，持仓未知时执行等级区块的新文案没有用例**（测试文件:296）：改了。`test_execution_block_says_reference_only` 按空仓与持仓未知参数化；新增 `test_explanation_comes_right_after_the_header_lines`（三种持仓状态）；新增 `test_holder_block_changes_by_the_explanation_line_only`（已持仓时除了说明行逐字不变）；真实的风控经理节点与真实的模型客户端链路各加一条持仓未知的用例（`user_context` 为空，就是定时分析的状态）。
3. **建议级，另有三处没有被锁住**：改了。空仓的禁止动作含 HOLD、REDUCE、EXIT、减仓、清仓、止损（三个 Buy Level）；说明行紧跟三行表头（上一条）；已持仓的 Buy Level 行不改（上一条）；已持仓与持仓未知的提示保留“交易方案被截断，结论不完整”。
4. **建议级，已持仓时折叠的诊断区里对 Risk Level 有三种说法**：没有改。这是风险口径：系统动作一律“WAIT/等待人工复核”是孟的要求，离场动作不进禁止动作是返工时的取舍，两者放在一起就有这个结果。主会话不在这两轮修复里自行改风险口径，已在卡上记为已知边界，写明两种收口方式请孟定：(A) 截断时离场仍按 Risk Level，说明行对已持仓改成“入场相关等级仅供参考，离场动作仍按 Risk Level”；(B) 截断时离场也等人工复核，就绪度区块对已持仓也只允许观察。孟定下来之前维持现状。请你独立判断记成“待孟定”够不够，还是应当算发现。

测试文件由 89 条变成 104 条。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`（主会话在仓库外副本上跑出来是 1276 条全过）
2. `scripts/isolated_pytest.sh tests/test_upstream_1208_003_llm_resilience.py`（主会话跑出来 107 条全过）
3. `git diff --check`
4. 四个 Python 文件各自 `python -m py_compile`

## 四、必须做的检查

1. **第 2 轮两条 P2 是否真的修掉**：护栏——把你第 2 轮的第二道护栏实验重跑：删掉传 `http_async_client`/`http_client` 的两行，带代理环境变量跑新文件，确认失败原因是文件自带护栏抛的错、你的第二道护栏记到的连接尝试是零次；再去掉代理环境变量跑一遍未改动的文件，确认 `TestNetworkGuard` 三条在无代理的路径上也成立、不是只在代理环境下才过。持仓未知的文案——把你第 2 轮存活的变异重放（见下一条）。
2. **你第 2 轮点名的每个存活变异现在是否变红**：Buy Level 行只对空仓改；Buy Level 行对已持仓也改；说明行挪到区块末尾；空仓的禁止动作丢掉持仓动作；已持仓一侧的提示丢了截断说明。逐个确认有变红的用例并报出是哪条；另做你自己的新变异，特别是针对护栏（去掉 `connect` 或 `connect_ex` 的封堵、把目标换成一个真实可达的地址）和新增的三条持仓未知用例。
3. **源文件没有变**：三个源文件的指纹与第 2 轮相同；第 2 轮你确认过的行为结论（不带标注逐字节不变、带标注的不变量、第 1 轮那条 P2 行为上收口）不需要全部重做，但要抽一两个场景确认本轮换测试文件没有让任何一条既有断言变松（比如把 r2 的 89 条与现在的 104 条逐条对比，原有的断言有没有被删弱）。
4. **护栏自测的真实性与副作用**：`TestNetworkGuard` 用的 `127.0.0.1:1` 在护栏失效时的后果是不是只有一次被拒绝的本机连接；封 `socket.socket.connect` 会不会误伤别的用例（事件循环的自管道、ssl 套接字）——13 个相关文件的回归可以再跑一遍你第 2 轮跑过的那组。
5. **范围**：卡的“允许修改”与“禁止修改”逐项核对；`tradingagents/llm_clients/`、prompts、`api/`、前端、`scheduler` 相对 HEAD 无差异、无未跟踪文件。
6. **卡上新增的已知边界**（已持仓时对 Risk Level 的三种说法，两种收口方式待孟定）是否记清；另请核对第 2 轮你核实过的其余边界在卡上的记录没有变。
7. 两条既有失败（`tests/test_decision_replay.py::TestReplay603256::test_semantics`、`tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker`）仍与本卡无关。
8. 三个视角都要走一遍：实现者（测试文件的 fixture 作用域、目标地址、断言有没有变松）、用户操作（本轮没有改源文件，确认默认可见的结论没有变）、风控与数据真实性（全程离线、无生产库写入、护栏失效时的最坏后果）。
9. 主会话的说明不是证据；运行档案下的记录（含 `proto/`）是主会话的自述，也不是证据；前两轮报告里你自己的结论可以引用，本轮的改动要自己重跑。

## 五、约束

- 只读。实验只在 `mktemp -d` 的临时副本里做（副本里跑测试用它自己的 `scripts/isolated_pytest.sh`，`PYTHON` 指向仓库的 `.venv/bin/python`；副本要带上 `frontend/` 源码但不要 `node_modules`，不要带 `.git`、`.venv`、`*.db*`、`.env*`、`logs`、`eval_results`），跑完删掉副本。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd 服务；不读 `.env` 与密钥；不跑全量测试；不运行 `scripts/auto_dev_loop.sh`、`codex review`。
- 护栏实验不要让任何请求真的离开本机：需要验证“护栏失效”的对照组，只对着回环地址的不可达端口跑，或者继续带着你自己的第二道护栏。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是孟其它会话留下的，不碰。`docs/task_runs/UPSTREAM-1215-003-*`（未跟踪）与 `docs/TASKS.md` 里 1215-003 那张卡的改动不在本轮范围；`docs/TASKS.md` 的 diff 里属于本卡的部分在范围内。
- 复审期间主会话不派实现工、不改本卡范围内的文件。
- 任何 Python 测试都只经 `scripts/isolated_pytest.sh` 跑。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 已记为卡的已知边界、并写明另立卡或待孟定的几条，核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该算边界，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权（2026-12-15）

孟本人当天 17:3x 在主会话里说“今天不是额度重置嘛，所以今天没有 6 点钟的高峰期限制。最后一点额度赶紧用用完嘛。今天是特批”，18:4x 说“好了，那你开始做吧”。本次派发在本机时间 18:00 之后。这段是主会话的转述，是否算数由你自己判断。
