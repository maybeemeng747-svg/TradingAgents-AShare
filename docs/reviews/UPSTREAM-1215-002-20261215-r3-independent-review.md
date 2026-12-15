PASS

## 门禁

复审时间 21:19–21:45（本机时间），在 18:00 之后，不触发高峰时段条款；派发说明第七节那段转述我用不上，也没有当作依据。工作区 `/Users/maybee/TradingAgents-AShare`，分支 local/tradingagents-custom，HEAD `146f7f909c057cbb940c81bc8559cf3828a441d9`，开始与结束相同，暂存区为空。实验全部在 `mktemp -d` 的 `/tmp/ta-review-1215-002-r3.CaK4Rb` 里做（after / mut），rsync 排除 .git、.venv、*.db*、.env*、logs、eval_results、node_modules、dist；副本跑完已删，探针脚本、插件、日志与结果留在该目录的 `probes/`、`plugins/`、`mut-logs/`、`*.log`、`*.json`。结束时的核对：`git status --short` 与开始逐行相同，六个文件 sha256 相同，`subagent_guard.py protected --against` 与 `scope --against` 都是退出码 0，工作树里自 21:19 起没有任何文件被改。轮次按派发说明的更正理解：本轮是第二轮修复后的复审，也就是规则里的最后一轮。

源文件没有变：trade_setup.py f9e7a0cd…、readiness_score.py 79c557f9…、risk_manager.py c9071357… 与我第 2 轮开始和结束记的指纹相同；测试文件 8389461b…，607 行。

重跑的门禁。两条测试门禁在字节相同的临时副本里跑（四个文件 sha256 与上面一致；第 1 条门禁会改写所在树的 delta_log，见发现里第一条）：

1. `PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py -q`，退出码 0，末行 `1276 passed in 40.16s`，日志里 `TA_PYTEST_PROD_DB_GUARD` 0 次。新文件 `--co` 收集到 104 条。
2. 同上，`tests/test_upstream_1208_003_llm_resilience.py -q`，退出码 0，末行 `107 passed in 2.35s`，守卫 0 次。
3. `git diff --check`（工作树，只读），退出码 0，无输出。新测试文件未跟踪，这条命令覆盖不到它，我另外查了行尾空白 0 行、制表符 0 个、以换行结尾。
4. 四个文件各自 `PYTHONPYCACHEPREFIX=<临时目录> .venv/bin/python -m py_compile <文件>`，退出码都是 0。

自己补的证据（都在临时副本里）：

- **护栏**（第二道护栏是我自己的插件，把 `socket.getaddrinfo`、`socket.socket.connect/connect_ex/sendto` 换成记数后抛错，报错文案与文件护栏的不同）：
  - 未改动的文件、代理环境变量原样继承：104 条全过，第二道护栏零命中。
  - 删掉传 `http_async_client`/`http_client` 的两行、代理环境变量原样继承：3 条真实链路用例变红，原因都是文件自带护栏抛的 `RuntimeError: network blocked by test`，栈经 `httpcore/_async/http_proxy.py:288` 到 `selector_events.py:659` 的 `sock.connect(address)`；第二道护栏零命中。
  - 未改动的文件、去掉代理环境变量：104 条全过，零命中。三条护栏自测在没有代理的路径上同样成立。
  - 护栏改成不是 autouse（并删掉那两行）、去掉代理变量、第二道护栏在：护栏自测 3 条全部变红，报的是第二道护栏的文案；真实链路 3 条也被第二道护栏截在域名解析。另两组只选两条连接自测、不带第二道护栏（一组去掉代理变量、一组原样）：都是 `ConnectionRefusedError: [Errno 61] Connection refused ('127.0.0.1', 1)`。`lsof -iTCP:1 -sTCP:LISTEN` 与 `netstat` 都没有 1 端口的监听。
  - 第 2 轮那个“第二道护栏”插件会替换 `socket.create_connection`，与新文件里 `socket.create_connection` 那句断言相冲（报的是我的文案），本轮的第二道护栏不再碰它。
- **护栏不是没触发**：把风控经理节点单独跑一遍、让每次解析打印调用栈，节点里的 `_resolve_name_from_ticker` 会经 akshare 走 `requests` 发真实请求——有代理变量时解析代理地址 127.0.0.1，没有时解析 finance.sina.com.cn 与 query.sse.com.cn。正常门禁里这些调用被文件护栏在域名解析那一步拦下，异常被 `_resolve_name_from_ticker` 的 `except Exception: pass` 吞掉。也就是说护栏在正常门禁里是实打实在工作的，而真实节点用例自己察觉不到护栏坏掉，全靠那三条自测。
- **封堵范围**：`ssl.SSLSocket.connect` 与同步 `httpx.Client(trust_env=True)` 走代理这两条路，也被文件护栏的同一组封堵拦下（回环不可达端口，什么都没有离开进程）。
- **副作用**：`_no_network` 只定义在这个测试模块里。带一个“每个用例整段拆除之后护栏必须已经还原”的检查插件（它会抓到人为种下的泄漏），跑新文件加第 2 轮那 13 个相关文件共 537 条：还原问题 0 条，535 通过，2 条失败是既有的那两条；把新文件排在 13 个文件前面再跑一遍，结果相同。
- **变异**：第 2 轮的 26 个加本轮新做的 26 个，见“发现”一节的表。
- **第 2 轮的 89 条对现在的 104 条**（第 2 轮的文件取自运行档案，sha256 与我第 2 轮开始和结束记的 6bf87250… 相同，才算数）：按语法树逐个函数比对，测试函数 29 变 38，没有被删的；两边都有的函数里断言与 `pytest.raises` 共 73 处，逐字都在；唯一改了函数体的旧用例是 `test_execution_block_says_reference_only`（加了持仓状态参数化，四条断言原样）；其余参数化装饰器都没变；新增函数里 14 条断言加 5 处 `pytest.raises`。改动的辅助函数只有 `_risk_manager_state`（`current_position: int | None = 0`，为空时 `user_context` 是空字典）、`TestRealStreamToFinalDecision._final`（多一个 `current_position` 参数）、`_no_network`（去掉 `create_connection` 那一行，加两行套接字封堵），新增 `_execution_lines` 与 `TARGET`。主会话说的“删掉的只有参数化改写的函数头、两处辅助函数签名和护栏里多余的一行，断言 73 处变 87 处”与我核出来的一致。
- **行为抽查**：把第 2 轮的 23 个真实节点场景（研究总监、交易员、风控经理三个节点都挂 `get_llm()` 造出来的同一个 `UnifiedChatOpenAI` 实例，只换 HTTP 传输）在本轮的树上重跑，18 个汇总字段与最终决策全文（归一时间戳后）与我第 2 轮的结果零差异；用仓库的 TypeScript 把 `reportText.ts` 离线转译后喂真实文本，默认可见的仍只有风控经理正文加系统执行结论四行。持仓未知、截断、门禁通过、Buy Level 2、Risk Level 0：系统动作 WAIT/等待人工复核，执行等级区块是“当前动作 WAIT/等待人工复核 | 参考等级：Buy Level 2（条件试仓）”，允许动作“持有处理， 止损触发， 减仓触发， 观察”。
- **范围**：相对 HEAD 的改动仍是 risk_manager.py、readiness_score.py、trade_setup.py、`docs/TASKS.md`、`docs/DEVLOG.md` 加未跟踪的新测试；`tradingagents/llm_clients`、prompts、`api`、`frontend`、`scheduler` 无差异、无未跟踪文件；`openai_client.py` 与 HEAD 相同。卡上“允许修改”“禁止修改”与 diff 一致，状态 in_progress、`human_gate：false`、`auto_release：false`。
- **两条既有失败**：13 个相关文件在本轮的树上跑，仍是 `tests/test_decision_replay.py::TestReplay603256::test_semantics` 与 `tests/test_c003_short_strategy_filter.py::TestRiskManagerStreamNoLeak::test_no_raw_short_token_reaches_tracker` 这两条，源文件自第 2 轮起没变，与本卡无关。

## 发现

这一轮没有 P0 到 P2 的发现。下面三条都是建议级。

- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:417 — 真实节点用例会把测试结论写进所在树的运行时翻转记录 `tradingagents/portfolio/analysis/delta_log/002837.SZ.json`，而线上后端的 C-005 翻转检测读的就是这个文件；这是全套测试的既有行为，但本文件的真实节点用例是第 2 轮返工才加进来的，属于本轮复审范围；证据：在临时副本里把 delta_log 还原成真实工作树的样子，只跑新文件，002837.SZ.json 被改写，时间戳是这次运行，结论正文是“同意交易员方案。…执行质检…止损价：9.2”，也就是 `TestRealStreamToFinalDecision::test_complete_stream_is_untouched` 留下的；`isolated_pytest.sh` 与 `tests/conftest.py` 都没有隔离这个目录；真实工作树里这两个文件现在的内容是 21:18:46 与 21:18:47 写入的测试正文——002837 那份与本卡测试文本一致，301200 那份（“建议减仓，止损价：26.5。”）与 `tests/test_readiness_score.py` 的夹具一致，发生在我开始前一分钟，不是我写的，说明有人在真实工作树里跑过测试，与派发说明里“仓库外副本”的说法对不上，来源请主会话查；用生产的 `check_delta` 只读地看这两条：002837 被读成中性，72 小时内真实结论不触发翻转警告（真翻转被盖住），301200 被读成看空，真实的看多结论会触发一次翻转警告并把“建议减仓，止损价：26.5。”当成上一版结论引用；既有门禁文件也写同一个目录（test_readiness_score.py 与 test_trade_setup.py 写 301200，test_f001_report_execution_fixes.py 与 test_c003_short_strategy_filter.py 写 002837），所以根因在隔离脚本与 conftest，不在本卡允许修改的路径里，另立卫生卡合适；本文件内两行就能自保（在 autouse 夹具里把 `risk_manager.check_delta` 与 `save_conclusion` 换成空操作，或把 `DELTA_LOG_DIR` 指到临时目录）；真实工作树里那两份记录怎么处理（删掉还是等 72 小时过期）请主会话与孟定；没有升级成阻断级的理由：不写生产库、不改系统动作与决策、只影响折叠诊断区里的一行警告，且是项目规则里记在案的既有副作用；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:455 — 两条真实节点的持仓未知用例没有把“持仓未知”这个状态钉住，也不检查持仓未知的执行等级区块是不是只多了说明行、只改了 Buy Level 行；证据：把 `_risk_manager_state` 里 `current_position is None` 的分支改成建成空仓（`{"current_position": 0}`），104 条全绿——那两条用例断言的都是空仓也会印出的文案；给持仓未知在截断下多印一行（“- ⚠️ 参考等级不可执行”），104 条也全绿；节点对持仓未知其实印得出只属于它的文字（“- 报告等级：… · 持仓未知 · …”“- ⚠️ 持仓状态未知，Buy Level 上限为 2，Risk Level 上限为 3”），建议两条用例各加一句断言认它，并照已持仓那条的写法比一下截断前后的行；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_upstream_1215_002_truncated_plan_downgrade.py:596 — 护栏自测里域名解析那一句的目标是 `example.invalid`，不是回环地址：护栏一旦失效，两条连接自测的后果确实只是一次被拒绝的本机连接（上面两组不带第二道护栏的实验），这一句的后果却是一次真的域名查询，虽然查的是保留域名、连不出任何东西；我没有不带第二道护栏跑它；证据：护栏不是 autouse 时带第二道护栏跑，这一句被截在 `getaddrinfo('example.invalid')`；换成回环数字地址同样能证明域名解析被封（事件循环对 127.0.0.1 的解析也走 `getaddrinfo`，本轮实验里第二道护栏记到过这类调用），最坏后果就 purely 是本机的了；verified

对派发说明第四节其余几项的结论：

- **第 2 轮两条 P2 是否真的修掉**：都修掉了。护栏见门禁；持仓未知的文案——第 2 轮存活的五个变异现在都有变红的用例：

| 第 2 轮存活的变异 | 本轮结果 | 变红的用例 |
|---|---|---|
| Buy Level 行只对空仓改（持仓未知退回条件候选） | 3 红 | `test_execution_block_says_reference_only[unknown]`、`TestRealRiskManagerNode::test_unknown_position_gets_the_reference_wording`、`TestRealStreamToFinalDecision::test_cut_stream_for_an_unknown_position_ends_in_waiting_for_human_review` |
| Buy Level 行对已持仓也改 | 1 红 | `test_holder_block_changes_by_the_explanation_line_only` |
| 说明行挪到区块末尾 | 4 红 | `test_explanation_comes_right_after_the_header_lines` 三种持仓状态、`test_holder_block_changes_by_the_explanation_line_only` |
| 空仓的禁止动作丢掉持仓动作 | 3 红 | `test_flat_account_is_banned_from_position_actions` 三个 Buy Level |
| 已持仓一侧的提示丢了截断说明 | 2 红 | `test_position_side_keeps_the_truncation_wording_in_its_message` 两种状态 |

- **针对护栏的新变异**（都带着第二道护栏跑，没有一次真实连接）：

| 变异 | 结果 | 变红的用例 |
|---|---|---|
| 去掉 `connect` 的封堵 | 2 红 | `test_socket_connects_are_stopped`、`test_asyncio_connects_are_stopped`；第二道护栏记到 2 次对 ('127.0.0.1', 1) 的连接尝试 |
| 去掉 `connect_ex` 的封堵 | 1 红 | `test_socket_connects_are_stopped` |
| 护栏改回第 2 轮的形状（只封 `getaddrinfo` 与 `create_connection`） | 2 红 | 同第一条 |
| 去掉 `getaddrinfo` 的封堵 | 1 红 | `test_name_resolution_and_create_connection_are_stopped`；再把它那句 `getaddrinfo` 断言也删掉，仍红（`create_connection` 那句兜住） |
| 护栏报错文案改掉 | 3 红 | 三条自测 |
| 护栏不再是 autouse | 3 红 | 三条自测 |
| `connect`/`connect_ex` 的封堵改成不报错的空操作 | 2 红 | 两条连接自测 |
| 去掉 `get_realtime_quotes` 那一行 | 全绿 | 这个文件里没有用例走到行情刷新，等价 |
| 自测目标换成本机代理在听的 7897 端口 | 护栏在时全绿 | 按构造测不出来；护栏去掉后带第二道护栏跑，两条连接自测对 ('127.0.0.1', 7897) 的连接尝试被第二道护栏截住——真实环境里那就是一次真连接，所以回环 1 端口这个常量只能靠评审看住 |
| `match` 放宽成任意报错 | 全绿 | 近等价：护栏真失效时报的是 ConnectionRefusedError，照样红 |
| 删掉 `getaddrinfo` 那句断言 | 全绿 | 冗余断言 |
| 删掉 asyncio 那句断言、删掉 `connect_ex` 那句断言 | 各 1 红 | 用例自己因护栏抛错而失败 |

- **针对新增持仓未知用例的新变异**：节点对持仓未知不算 `plan_truncated`，2 红（两条真实节点用例）；系统动作降级跳过持仓未知，12 红；持仓未知那一行又说回条件候选，3 红；那一行丢掉“参考等级”只留等待前缀，3 红；持仓未知一侧的提示丢掉截断说明，1 红；持仓未知在截断下仍允许条件试仓，7 红；说明行挪到 Opportunity Score 之后，4 红；已持仓的 Risk Level 行在截断下被改，1 红。存活的只有上面建议级第二条里的两个。第 2 轮的其余 21 个变异本轮仍然全部变红。
- **护栏自测的真实性与副作用**：三条自测在护栏不在时都会失败，报错文案必须就是护栏那一句，不是任意失败都能过；`socket.socket.connect` 的封堵由 monkeypatch 在每个用例结束时删掉（检查插件 0 条还原问题），只作用于本模块的 104 条；文件里三条走事件循环的用例照常通过，自管道不受影响；TLS 套接字与同步 httpx 也被拦。
- **三个视角**：实现者——夹具是模块内的函数级 autouse，目标是回环 1 端口，旧断言没有变松（上面逐条比对）；用户操作——源文件没变，默认可见的结论与我第 2 轮确认的相同（23 个场景零差异，前端切分结果相同）；风控与数据真实性——全程离线（门禁八个文件带第二道护栏 1276 条全过，命中的只有既有用例对 127.0.0.1 的 5 次回环解析），没有生产库写入，护栏失效时的最坏后果见上面建议级第三条；另外发现测试结论会写进运行时的翻转记录，见建议级第一条。
- **主会话与运行档案的说法**：没有当证据。DEVLOG 里“主会话 33 个变异全部变红”是自述，以上是我自己跑的；`proto/guard-scenario-r3.txt` 没有读。

## 已知边界核实（不计发现）

- **已持仓时折叠诊断区里对 Risk Level 的三种说法（卡上写明待孟定）**：记录属实、写得够。卡上把三种说法原样列出，说明行对持仓一侧说过了头，给了两种收口的写法，并写明孟定下来之前维持现状（系统动作一律等待人工复核，离场动作不进禁止动作）。我的判断是不该算发现：默认可见的系统动作按的是孟那句“截断时不能给出任何可操作的决策”，实现要点第 (2) 条明写 Risk Level 2/3/4 都盖过，第 1 轮、第 2 轮都按这个口径复审过；待定的只是离场到底跟着 Risk Level 走还是也等人工复核，这是风险口径，不该由主会话或复审员替孟定；现状本身是“交给人”的保守方向，Risk Level 一行在网页上照旧可见。提醒两点：卡的 `human_gate` 是 false，解析器不会替孟把住这一条，收口汇报时要把它单独摆到孟面前（003 收口时写“留给孟定的事项”的做法可以照用）；选 (B) 会改行为，要另立卡，选 (A) 只改一句文案。
- **其余边界在卡上的记录没有变**：第 2 轮核实过的五句（照抄标注、正文为空的截断、anthropic 与 google 客户端、未闭合的机读注释、Bark 与看板及原因码另立卡）逐句仍在卡上。Bark 与看板、原因码那张“另立卡”到 21:44 仍不在 `docs/TASKS.md` 里（1215-005、006 是另外两件），收口前要立出来。
- **正文为空的截断**（第 2 轮实证，源文件没变，结论沿用）：交易员一个字没写而研究方案带完整入场条件时仍是“ENTER/条件入场”。卡名是“一律”，提醒孟确认时看着这一条。

## 未覆盖

- 真实浏览器、真实模型、FastAPI 进程都没有跑；网页结论来自静态阅读、离线转译的 `reportText.ts` 和真实文本。企业微信、Bark、持仓看板本轮没有重跑，源文件没变，引用第 2 轮。
- 护栏自测里域名解析那一句，我没有在不带第二道护栏的情况下跑（那会发出一次真实查询）；它的失效后果是按代码与带护栏的实验推断的。
- 真实工作树里 21:18 那次把测试正文写进 delta_log 的测试运行是谁跑的、跑的什么，我没有查，也查不了；我只确认它发生在我开始之前、与我无关。
- 全量测试没跑（按约束）。`scripts/isolated_pytest.sh` 与 `tests/conftest.py` 为什么不隔离 delta_log、别的测试文件还有哪些会写，没有系统排查。
- 风控经理打回重写的多轮循环没有跑真实图；生产当前用的提供方没有核实；英文提示词没看。
- `docs/TASKS.md` 里 UPSTREAM-1215-003 那张卡的改动与 003 的运行档案不在范围，没有审；`docs/DEVLOG.md` 只读了本卡那一段，里面 `{REVIEW_VERIFICATION}` 占位符要等这份报告。