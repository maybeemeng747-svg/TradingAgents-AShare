PASS
结论只对范围指纹 afbde0c236b92bdef40c8e6a0a7b00d2a61a0846b02d9b7d40a58c3bed2d1e3a 对应的工作树有效：HEAD 38b9f80，暂存区为空，起止两次指纹一致。首轮的阻塞发现（采样间隔 0 死循环与入口不校验、线程异常无人接住）都已修好，我独立重跑的探针没有再找到任何能让后端长时间循环或留下失控线程的请求；本轮没有阻塞级别的发现，剩下的是边界、可观测性和测试强度方面的建议。api/main.py 只改了声明的三处，回测的列表、读取、删除路由逐字节未动。

## 门禁
- 指纹（开始）：`.venv/bin/python scripts/subagent_guard.py scope api/main.py api/services/backtest_service.py tests/test_upstream1208_001_backtest_submit.py`，退出码 0，末行 `DIGEST afbde0c236b92bdef40c8e6a0a7b00d2a61a0846b02d9b7d40a58c3bed2d1e3a`。
- 指纹（结束）：同一命令，退出码 0，末行相同；HEAD 仍为 38b9f807ddb24b8c31f20d3cf8ba32fdf8256499，暂存区 0 个文件。
- 指定门禁：`scripts/isolated_pytest.sh tests/test_upstream1208_001_backtest_submit.py tests/test_api_smoke.py`，退出码 0，末行 `116 passed in 18.60s`（本任务 29 条加 smoke 87 条）。
- 指定门禁：`git diff --check`，退出码 0，无输出；未跟踪的测试文件无行尾空白、无制表符、无回车、末尾有换行。
- 变异与探针的做法：`git archive HEAD` 导出到 mktemp 目录，覆盖三个工作树文件（cmp 逐字节一致），全部经 isolated_pytest.sh 运行，结束后删除副本，工作树没有任何改动。本文件在副本里连跑 3 次都是 `29 passed`，与 smoke 反序合跑是 `116 passed`。
- 穷举对比（自写脚本，独立于主会话的实现）：间隔 1 到 365、起点星期一到日、34 种跨度共 86870 组；1900 到 2100 年随机 300000 组，其中 20000 组同时对比逐字循环；0001 年起点 7665 组；0001 到 0999 年随机 20000 组。与一个按 7 步周期用整数算术写成的参考实现零差异。最坏也只需要 44 步就会抛出上限错误或得到非空结果，步数上限 217 有余量，而且只在结果为空时才生效。与不带步数上限的逐字循环唯一的差别是 104 组纯周末、终点到 9999-12-31 的组合：现在的实现返回空列表，逐字循环会撞上日期上界抛 OverflowError。
- 接口矩阵（副本内 TestClient，鉴权走真实登录流程，线程体换成记录器）：53 种非法输入全部 422、不登记任务、不起线程，最慢 4.6 毫秒，其中 47 种由请求模型拒绝、6 种由服务层经端点映射拒绝；25 种合法输入全部 200 且恰好起一个线程（闰日、月末、年末、0999 与 1000 年、恰好 30 个采样日都在内）；不带令牌、错误令牌、Basic 头都是 401。
- 首轮五类探针在修复副本里的响应：`sample_interval` 为 0 与 -1 都是 422（请求模型的 greater_than_equal）；不合法日期 422；起止倒序 422（服务层的起止顺序检查）；1990-01-01 至 2026-12-31 间隔 1 的超大范围 422（采样日上限）；周末起点加极端跨度 0001-01-06 至 9999-12-31 间隔 7 回 200、total_dates=0，线程起来后立刻结束。五类请求的延迟都在 5 毫秒以内，没有一个登记下非法任务或留下线程。
- 变异（逐个改副本里的源码后跑本任务的 29 条用例，括号内是失败条数）：去掉循环内越界即抛（5）；去掉步数上限（1）；步数上限改成 41、30、5（4、4、7）；上限比较把大于等于改成大于（1）；失败态改成重新抛出、去掉 error（各 2）；去掉 365 上界、起止顺序、symbol、total_dates 回 0（1、2、2、2）；端点把 422 改成 500（3）；整个绕开校验器（8）。
- 服务层探针：外部调用全部替身后经真实线程跑通，任务到 completed、stats 正确；某一日分析抛错时该日记录带 error、任务仍然 completed；真实线程里 `_compute_stats` 抛错后状态为 failed；校验最慢 0.12 毫秒。
- 同类缺陷扫描：AST 扫描工作树 573 个 py 文件（单模块内顶层函数与 self、cls 方法，按名字解析），位置参数与关键字重复的命中 0；同一脚本在 HEAD 导出上恰好命中 /Users/maybee/TradingAgents-AShare/api/services/backtest_service.py:237。
- api/main.py 的范围：diff 只有 3 个块（import 一行、BacktestRequest、submit_backtest）；列表、读取、删除路由整块与 HEAD 逐字节一致（24 行）；POST 的装饰器与签名（含 `Depends(_require_api_user)`）与 HEAD 逐字节一致；测试文件里没有 dependency_overrides，也没有任何鉴权替身。

## 发现
首轮发现的处置判定（逐条）：
- 首轮阻塞项一（采样间隔 0 死循环、负数溢出、入口不校验）：已解决。接口对 0、-1、366、非整数回 422；`_validate_submit_args` 是 `submit()` 的第一句，在登记和起线程之前；`_get_trading_dates` 自带间隔守卫、循环内越界即抛和 217 步上限；恰好 30 个采样日被接受、第 31 个被拒绝。
- 首轮阻塞项二（线程异常无人接住、任务永久 running）：已解决。真实线程里的未预期异常落为 status=failed、error、finished_at；逐日那层 try/except 与 HEAD 只差缩进，行为经探针确认未变。
- 首轮建议项三（读取与删除路由无鉴权、无并发与线程上限）：按声明未在本卡修改，相关路由逐字节未动，留给 UPSTREAM-1208-016；采样日数量上限已在本卡加上，并发线程数仍然没有上限。
- 首轮建议项四（补接口层回归）：已补，5 条 422 加 1 条 200，走真实登录流程。
- 主会话的穷举结论：独立复核成立，但只覆盖 0001 年起的组合，终点贴近 9999-12-31 的组合见下面第一条。实现工关于变异验红的说法对上限、步数上限、失败态、422 映射成立，对另外几处守卫不成立，见下面第三条。
本轮发现（都是建议，不影响放行）：
- [P3] api/services/backtest_service.py:88 — 终点贴近日期上界时 `cur += timedelta(days=interval_days)` 抛的是 OverflowError 而不是 ValueError，端点的映射接不住，回 500 的纯文本 Internal Server Error；不登记任务、不起线程，属于失败关闭，但与非法输入回 422 的约定不一致。证据：副本里起止都是 9999-12-31（间隔 1 和 365）、9999-12-04 至 9999-12-31 间隔 7、9999-01-01 至 9999-12-31 间隔 30 都回 500；末 400 天内起点的 384704 种组合里有 252105 种抛 OverflowError；同在 9999 年但远离上界的用例回 200。建议把日期限定在合理区间，或在端点把 OverflowError 一并映射；verified
- [P3] api/services/backtest_service.py:286 — 失败态只保留 `str(exc)[:300]`，异常类型和回溯都丢了，模块没有 logger，包了 catch-all 之后线程异常不再经 threading.excepthook 进日志，任务一旦被删除这条错误也就没了；api/main.py 里后台失败的惯例是 logger.error 带 traceback（832 至 833 行）。证据：真实线程里让 `_compute_stats` 抛 RuntimeError 后 status=failed、error 只有 stats exploded，threading.excepthook 未被调用，caplog 没有任何记录；KeyError 会被记成 'decision'；verified
- [P3] tests/test_upstream1208_001_backtest_submit.py:86 — 非法参数用例只断言抛 ValueError、不看消息，好几处守卫单独去掉后 29 条用例仍然全绿。证据（副本内逐个变异后跑本文件，失败条数都是 0，并单独打印了是哪条错误顶替的）：去掉 `_get_trading_dates` 自身的间隔守卫后，115 行那条用例被上限错误满足；去掉校验器里的 bool 判断后，True 被当成 1，测试用的长区间又由上限错误拒绝，换短区间就被受理；去掉日期回环检查后，2026-1-5 被起止顺序检查按字符串比较顺带拒绝，换成起止一致的 2026-1-5 到 2026-1-6 就被受理；去掉 `Field(ge=1, le=365)`（两个字段各一次）、把接口的日期 field_validator 改成直接返回，同样全绿，因为服务层会接住；去掉校验器的下界 1 只让 hold_days 的两条失败。另外没有任何用例断言任务能走到 completed，或某日出错后任务继续。上限、步数上限、30 与 31 的边界、失败态、起止顺序、symbol、365 上界、total_dates 和接口 422 映射这些核心行为的变异都能被抓住。建议给 raises 加 match，并补一条到 completed 的成功路径用例；verified
- [P3] api/services/backtest_service.py:126 — 校验层有三个小缺口：采样不到任何交易日的提交被受理，任务会以 completed 结束且没有记录，周末起点配 7 的倍数间隔时很常见；symbol 两侧空白通过校验但原样保存；未来日期照常受理并会真的跑分析。证据：接口提交 2026-01-10 至 2026-06-30 间隔 7 回 200、total_dates=0；带空格的 600519.SH 原样存进 symbol；2027-01-04 至 2027-03-29 回 200、total_dates=13。这些是既有的采样与语义，任务卡禁改回测算法，所以只作建议；verified
- [P3] api/services/backtest_service.py:34 — 供 UPSTREAM-1208-016 参考，不计入本卡：任务在运行中被删除后线程不会停，后续写入会把条目重建为缺少 job_id、symbol、created_at 的残缺任务并出现在 list_jobs 里，新的失败态也会触发。证据：副本里让分析阻塞、删除任务、再放行，list_jobs 返回一条只有 completed_dates、finished_at、records、stats、status 的任务，失败路径下是另一组五个字段；verified

## 未覆盖
- 真实回测与 LLM 按红线没有运行；`selected_analysts` 和 `config_overrides` 的内容没有校验，这部分行为未验证。通过校验的请求仍会各起一个线程跑最多 30 次完整分析，线程数上限属于 016。
- 线上后端的启动方式与监听地址没有核实，按要求未探测进程；线上进程何时加载修复后的代码未验证。
- JSON 里的 Infinity、NaN 字面量会让本接口回 500，`/v1/analyze` 同样如此，属框架层的既有共性而非本 diff 引入，没有计入发现。
- 年份小于 1000 的日期依赖 strftime 对 %Y 的补零；本机（macOS，Python 3.12）实测 0001 与 0999 年被接受，其它平台没有验证，而两条用例用了 0001 年的日期。
- 运行档案 /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1208-001-20261208-214812/task.md 的范围段（16 至 17 行）仍写禁止 api/main.py，证据段仍是待补；任务卡表格行仍写一行修复加一条回归测试。这些不在指纹范围内，仅作提示。
- AST 扫描只按单模块名字解析，跨模块调用和非 self、cls 的属性调用没有解析。