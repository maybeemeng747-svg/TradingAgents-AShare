# 实现工派发说明 r2 —— UPSTREAM-1215-002 返工（第 1 轮独立复审 FAIL 之后）

## 一、背景

第 1 轮独立复审判 FAIL，一条 P2：降级只落在“系统动作”上，同一份最终决策里的执行就绪度区块仍印“允许动作：观察, 条件试仓”，执行等级区块仍印“条件候选：Buy Level 2（条件试仓）”，报告自相矛盾。另有一条建议级指出新用例没有一条从真实节点带标注跑到执行质检。本轮返工让两个等级区块跟着降级，并补真实链路的用例。

目标内容已由主会话在仓库外副本上验证过（记录在本档案 `proto/verification-r2.txt`，主会话的自述，不是证据）。`cp` 一次写到位，目标路径不带 `.txt`。

## 二、要做的事：四个文件，整体替换

1. `tradingagents/agents/utils/trade_setup.py` ← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round2/trade_setup.py.txt`
2. `tradingagents/agents/utils/readiness_score.py` ← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round2/readiness_score.py.txt`
3. `tradingagents/agents/managers/risk_manager.py` ← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round2/risk_manager.py.txt`
4. `tests/test_upstream_1215_002_truncated_plan_downgrade.py`（覆盖 r1 的那份）← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round2/test_upstream_1215_002_truncated_plan_downgrade.py.txt`

相对工作树现在的内容（r1）改了什么（供你读 diff 时对照，不是让你自由发挥）：

- `trade_setup.py`：`_is_truncated_plan` 改成用 `TRUNCATED_NOTICE.strip()` 比对——去掉一段闭合的机读注释的清洗函数会连带吃掉标注前面的换行，标注开头的空白不算它的一部分。
- `readiness_score.py`：`format_readiness_score` 与 `format_execution_block` 各加一个默认 False 的参数 `plan_truncated`。前者在方案被截断时不授权任何入场动作，结构照既有的门禁分支分两种：确定空仓时只允许“观察”、禁止持仓动作；已持仓或持仓未知时只从允许动作里去掉入场类动作，离场动作照旧，提示写“离场动作仍按 Risk Level 执行”；报告等级一行加“交易方案被截断，待人工复核”。后者在方案被截断时顶部加一行“⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论”，空仓与持仓未知的 Buy Level 行写成“当前动作 WAIT/等待人工复核 | 参考等级”。评分、门禁、等级的计算一行没动。
- `risk_manager.py`：`_format_visible_execution_summary` 里由禁止交易条件算出 `plan_truncated`，传给上面两个调用。
- 测试文件 89 条：r1 的 56 条加 r2 的 33 条（等级区块、真实的风控经理节点、真实模型客户端经假 HTTP 到真实交易员节点再到风控经理节点、标注穿过清洗）。

## 三、自检

1. `shasum -a 256 tradingagents/agents/utils/trade_setup.py tradingagents/agents/utils/readiness_score.py tradingagents/agents/managers/risk_manager.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，与 `round2/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，预期 1261 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这四个路径（`tests/test_trade_setup.py` 不应有改动）。

## 四、约束

- 只做上面四次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/llm_clients/`、`api/`、前端。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。`docs/task_runs/UPSTREAM-1215-003-*` 与 `docs/TASKS.md` 里 1215-003 的改动是主会话的别的工作，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、四个文件的 sha256、用例数、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
