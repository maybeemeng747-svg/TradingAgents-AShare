# 实现工派发说明 r1 —— UPSTREAM-1215-002（截断的交易方案一律降级为等待人工复核）

## 一、背景

孟 2026-12-15：交易方案被截断时不能给出可操作的决策——“万一我整篇分析没有看，只看了他最后的决策操作错了”。UPSTREAM-1208-003 之后，被截断的报告正文末尾有“【输出被截断】…”标注；但系统动作由风控经理按执行质检算出来，不看这个标注。真实交易员节点走真实库的探针：方案在“仓位”一处被截断时，改动前系统动作是“ENTER/条件入场”、决策 BUY。

## 二、要做的事：三个文件，整体替换

目标内容已由主会话在仓库外副本上验证过（卡的门禁八个文件加新文件 1228 条全过；11 个变异全部变红；真实交易员节点探针改动前“ENTER/条件入场 / BUY”、改动后“WAIT/等待人工复核 / HOLD”，记录在本档案 `proto/verification.txt`）。`cp` 一次写到位，目标路径不带 `.txt`：

1. `tradingagents/agents/utils/trade_setup.py` ← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round1/trade_setup.py.txt`
2. `tradingagents/agents/managers/risk_manager.py` ← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round1/risk_manager.py.txt`
3. `tests/test_upstream_1215_002_truncated_plan_downgrade.py`（新文件）← `docs/task_runs/UPSTREAM-1215-002-20261215-185532/round1/test_upstream_1215_002_truncated_plan_downgrade.py.txt`

改动内容（供你读 diff 时对照，不是让你自由发挥）：

- `trade_setup.py`：新增常量 `TRUNCATED_PLAN_BLOCKER`（“交易方案被截断，结论不完整，需人工复核。”）和 `_is_truncated_plan`（函数内惰性 import `openai_client.TRUNCATED_NOTICE`，按常量比对）；`build_trade_quality_check` 里，三段文本（investment_plan、trader_plan、final_decision）任一带标注，就把这条加到 `do_not_trade_if` 最前面，并把 `action` 置为“等待人工复核”。
- `risk_manager.py`：import 多一个 `TRUNCATED_PLAN_BLOCKER`；`_format_visible_execution_summary` 里算出 `plan_truncated`，并在原有分支之前加一个分支：带这条时系统动作一律“WAIT/等待人工复核”。
- 新测试文件 56 条：执行质检识别截断（三段任一、排在最前、模型自己写“截断”不算、判定跟着常量走）；系统动作一律降级（三种持仓状态 × Risk Level 0–4 × 门禁通过与未通过）；探针的六种截断位置回归；完整方案逐项不变；关键词决策与三层语义跟着走。

## 三、自检

1. `shasum -a 256 tradingagents/agents/utils/trade_setup.py tradingagents/agents/managers/risk_manager.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，与 `round1/target-sha256.txt` 逐行一致。
2. `scripts/isolated_pytest.sh tests/test_trade_setup.py tests/test_readiness_score.py tests/test_decision_semantics.py tests/test_f001_report_execution_fixes.py tests/test_p0_p1_acceptance.py tests/test_report_ux003_wait_reason_codes.py tests/test_c005_delta_check.py tests/test_upstream_1215_002_truncated_plan_downgrade.py`，预期 1228 passed，退出码 0。
3. `git diff --check` 无输出。
4. `git status --short`：`docs/` 之外只有这三个路径。

## 四、约束

- 只做上面三次复制；不手改任何文件，不运行任何脚本（`proto/` 下的脚本是主会话在仓库外副本上用的，不要在仓库里运行）。
- 不暂存、不提交；不运行 `git stash`、`git checkout`、`git reset`、`git clean`。
- 不跑全量测试；跑测试只经 `scripts/isolated_pytest.sh`；不访问网络或真实模型接口；不读 `.env`、不改 `.env.example`；不操作 launchd 服务；不碰任何 `.db` 文件、`eval_results/`、`logs/`、`tradingagents/prompts/`、`tradingagents/llm_clients/`、`api/`、前端。
- 两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 是别人留下的，不碰。

## 五、返回内容

第一行写 PASS、PARTIAL、BLOCKED、FAILED 之一，然后是每条命令与退出码、三个文件的 sha256、用例数、`git status --short` 的原文。读 diff 时看到与第二节对不上的地方单独列出。返回是待核验的声明。
