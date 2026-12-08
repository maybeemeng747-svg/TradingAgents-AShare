# UPSTREAM-1208-001 回测提交重复传参必崩修复

- 2026-12-08 21:48（Asia/Shanghai）领取，状态 `in_progress`。来源：用户 2026-12-08 转达侧会话的上游对照调查并指示“布置任务后接着开发”；卡片哈希 `0721457b83e9e400`（领取时卡片文本的 sha256 前 16 位）。
- 基线 HEAD `38b9f80`（已 push 到 `myfork`）。工作树里的未提交改动来源已知：`docs/TASKS.md` 的 push 记录行与本任务领取状态；另有用户另一个会话留下的两份未跟踪归档文档 `docs/reviews/session-archive-20261207-*.md`，不纳入本任务。
- 模型分工：实现 `flash-worker`（GLM-5.3-Flash），独立复审 `independent-reviewer`（GLM-5.4，只读），主会话（GLM-5.4）核验与结论。

## 缺陷与复现（主会话，领取前）

- `api/services/backtest_service.py:27` 定义 `_set(job_id: str, **kwargs: Any)`；`submit()`（`:237-238`）调用时写成 `_set(job_id, job_id=job_id, ...)`，同一个参数传了两遍。入口是 `api/main.py:6458-6474` 的 `POST /v1/backtest`。
- 主会话隔离复现（临时库路径环境变量、不启动线程的实际工作）：`submit("600519.SH", "2026-01-05", "2026-01-06", ["market"], 5, 1, {})` 抛 `TypeError: _set() got multiple values for argument 'job_id'`，登记的任务数为 0。
- `tests/` 下没有任何文件引用 `backtest_service` 或 `/v1/backtest`，所以此前没有测试能发现。
- 参考修法：直接上游 KylinMountain #234（13d3697），把 `job_id` 改成仅位置参数 `_set(job_id: str, /, **kwargs: Any)`。

## 范围

- 允许：`api/services/backtest_service.py`、新增回归测试、本档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- 禁止：`api/main.py`、回测算法与数据源、生产数据库、prompts；不调用真实 LLM，不跑真实回测。
- 2026-12-08 第 1 轮复审后修订：`api/main.py` 允许改 `BacktestRequest` 的字段约束与 `POST /v1/backtest` 的错误映射（原先禁改的理由是其中有 SCORE-006 未提交改动，已随 `c18e9a6` 入库而消失）；读取与删除路由的鉴权、并发线程上限不在本卡，另立 `UPSTREAM-1208-016`。

## 证据

### 实现（flash-worker，GLM-5.3-Flash，共三轮）

- 第 1 轮：`_set(job_id: str, /, **kwargs)`；新增 `tests/test_upstream1208_001_backtest_submit.py` 两条用例。变异验红：修复前两条都因 `TypeError` 失败。
- 第 2 轮（第 1 轮复审之后）：`MAX_BACKTEST_DATES = 30`；`_validate_submit_args`（`symbol` 非空白、日期严格 `YYYY-MM-DD`、起止有序、`hold_days` 与 `sample_interval` 为非 bool 整数且 1..365）；`_get_trading_dates` 的间隔守卫；`_run_backtest` 的失败态；`submit()` 先校验再登记、`total_dates` 写实际采样数；`api/main.py` 的 `BacktestRequest` 约束、严格日期 `field_validator` 与端点 422 映射。测试增至 23 条。
- 第 3 轮（主会话核验第 2 轮时发现的两处）：循环内越界即抛（不再先枚举完再数，极端跨度不再空转数百万次）；循环步数上限 `7 * (MAX_BACKTEST_DATES + 1)`（纯周末起点的极端跨度不再空跑约 52 万次）。新增极端跨度、边界 30 与 31、接口层空白 `symbol` 用例。测试增至 29 条。实现工每轮都做了变异验红并如实报告，最终一轮按规定以 `DONE` 开头返回。

### 主会话核验（2026-12-08）

- 每轮返回后守卫：HEAD `38b9f80`、暂存区为空、新增改动只在三个允许路径、红线路径快照一致。
- 读了全部改动。`_set` 的 5 处调用全部按位置传 `job_id`，仓库内没有其他模块调用它。
- 隔离测试：新测试文件与 `tests/test_api_smoke.py` 合计 `116 passed`（29 + 87），`git diff --check` 退出码 0。
- 穷举核对（一次性脚本，仓库外）：间隔 1..365 × 起点星期一至日 × 11 种跨度共 28,105 组，与不带步数上限的参考实现零差异；`0001-01-01` 至 `9999-12-31` 的 2,555 组全部正常结束，其中 104 组纯周末组合返回空列表，其余按上限拒绝。

### 独立复审（independent-reviewer，GLM-5.4，只读，全新上下文，同一复审员两轮）

- 第 1 轮 **FAIL**：报告 `docs/reviews/UPSTREAM-1208-001-20261208-independent-review.md`，解析器 `FAIL P0=0 P1=1 P2=1 P3=3`。修复本身正确，但它让 `POST /v1/backtest` 第一次真正可用，同文件两条既有路径随之可达：采样间隔 0 死循环且内存持续增长、负数溢出，而入口不校验（P1）；线程异常无人接住，任务永久 running（P2）。另三条建议级：读取与删除路由无鉴权（同文件 121 条路由里 48 条没有鉴权依赖）、采样日与并发线程无上限、建议补接口层回归。
- 第 2 轮 **PASS**：报告 `docs/reviews/UPSTREAM-1208-001-20261208-r2-independent-review.md`，解析器 `PASS`、退出码 0，无 P0–P2，5 条建议级。复审员自跑门禁 `116 passed`；穷举 86,870 组加 30 万组随机，与整数算术写成的参考实现零差异；接口矩阵 53 种非法输入全部 422、25 种合法输入全部 200 且恰好起一个线程；13 种变异各自被对应用例抓住；同类缺陷 AST 扫描 0 命中；确认 `api/main.py` 只改了声明的三处，读取与删除路由逐字节未动。范围指纹两轮分别为 `aa3b53bd…` 与 `afbde0c2…`，复审前后一致。
- 第 2 轮 5 条建议级的处置：均未改码。终点贴近 `9999-12-31` 时抛 `OverflowError`，端点回 500 而不是 422（不登记、不起线程，失败关闭）；失败态只保留 `str(exc)[:300]`，模块没有 logger；若干守卫单独去掉后用例仍然通过（建议给 `pytest.raises` 加 `match`，并补一条到 completed 的成功路径）；采样不到任何交易日的提交、两侧带空白的 `symbol`、未来日期都会被受理（既有语义）；任务在运行中被删除后线程会把残缺条目重建进列表（作为 `UPSTREAM-1208-016` 的参考）。另：两条用例用了公元 1 年的日期，依赖 `strftime` 对 `%Y` 补零，其它平台可能不同，已记入 `TEST-HYGIENE-003`。
- 提交以本档案所在提交为准；未 push（第 2 次 push 的授权已用完，下一次 push 需用户授权）。
