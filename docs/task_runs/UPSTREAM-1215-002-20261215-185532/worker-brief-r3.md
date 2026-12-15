# 实现工派发说明 r3 —— UPSTREAM-1215-002 第二轮修复（第 2 轮独立复审 FAIL 之后）

## 一、背景

第 2 轮独立复审判 FAIL，两条 P2 都在测试文件里，源文件的行为复审员确认是对的：

1. 测试文件里的断网护栏在这台机器上拦不住：本机环境里有指向本机端口的代理变量，httpx 走代理路径时用非阻塞的 `socket.connect` 直连代理，既不解析域名也不走 `create_connection`，原来的护栏一次都不触发。现在不出事只是因为假 HTTP 挂在上一层。
2. 持仓未知时执行等级区块的新文案没有任何用例断言，把它改回去全套照绿。

本轮只换测试文件，三个源文件不动（指纹与 `round2/target-sha256.txt` 相同）。目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification-r3.txt`，主会话的自述，不是证据）。

## 二、要做的事：一个文件，整体替换

`tests/test_upstream_1215_002_truncated_plan_downgrade.py`（覆盖现在那份）← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round3/test_upstream_1215_002_truncated_plan_downgrade.py.txt`

相对现在的内容改了什么（供你读 diff 时对照，不是让你自由发挥）：

- 护栏：autouse fixture `_no_network` 加封 `socket.socket.connect` 与 `connect_ex`，去掉多余的那行 `create_connection`（它总是先走 `getaddrinfo`，封了域名解析就足够）；新增 `TestNetworkGuard` 三条——裸 socket 的 `connect`/`connect_ex` 被拦、域名解析与 `create_connection` 被拦、asyncio 对数字地址的非阻塞连接被拦（就是 httpx 走代理的那条路）。
- 执行等级区块：`test_execution_block_says_reference_only` 按空仓与持仓未知参数化；新增 `test_explanation_comes_right_after_the_header_lines`（三种持仓状态，说明行紧跟三行表头）、`test_holder_block_changes_by_the_explanation_line_only`（已持仓时除了说明行逐字不变）。
- 就绪度区块：新增 `test_flat_account_is_banned_from_position_actions`（三个 Buy Level）、`test_position_side_keeps_the_truncation_wording_in_its_message`（已持仓与持仓未知）。
- 真实节点：`_risk_manager_state` 的 `current_position=None` 表示没有给持仓信息（`user_context` 为空，持仓状态未知）；新增真实风控经理节点与真实模型客户端链路各一条持仓未知的用例。
- 测试文件由 89 条变成 104 条。

## 三、自检

1. `shasum -a 256 tests/test_upstream_1215_002_truncated_plan_downgrade.py`，与 `round3/target-sha256.txt` 一致。
2. `shasum -a 256 tradingagents/agents/utils/trade_setup.py tradingagents/agents/utils/readiness_score.py tradingagents/agents/managers/risk_manager.py`，与 `round2/target-sha256.txt` 的前三行一致（这三个文件本轮不动）。
3. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，预期 `1276 passed`、退出码 0（照这个写法直接运行，不要在 zsh 里取 `PIPESTATUS`）。
4. `git diff --check` 无输出。
5. `git status --short`：与派发前相比不应有任何新增路径。

## 四、约束

- 只做上面一次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/llm_clients/`、`api/`、前端。
- `docs/` 下的任何文件都不要改；`docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、四个文件的 sha256、门禁的用例数与末行原文、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
