FAIL
结论只对范围指纹 aa3b53bd0f88e0a2b4aaeef27171d53463ba55a07efdbc2332010df8fcdc8b30 对应的工作树有效：HEAD 38b9f80，暂存区为空，起止两次指纹一致。diff 本身没有问题：一行修复与任务卡和上游参照修法一致，无超范围改动，两条新测试确实钉住了缺陷，主会话列出的声明全部复核成立。判 FAIL 的原因在 diff 的后果：这次修复让此前必崩的 POST /v1/backtest 第一次真正可用，同一文件里既有的输入路径随之变成可达的失败路径，其中一条是任一登录用户一个请求就能留下的死循环，而任务池里没有卡覆盖它。这些路径的代码都在修复之前就存在，是否随本卡一起堵上需要用户决定，所以按级别如实列出。

## 门禁
- 指纹（开始）：`.venv/bin/python scripts/subagent_guard.py scope api/services/backtest_service.py tests/test_upstream1208_001_backtest_submit.py`，退出码 0，末行 `DIGEST aa3b53bd0f88e0a2b4aaeef27171d53463ba55a07efdbc2332010df8fcdc8b30`。
- 指纹（结束）：同一命令，退出码 0，末行相同；HEAD 仍为 38b9f807ddb24b8c31f20d3cf8ba32fdf8256499，暂存区 0 个文件，`git status --porcelain` 与开始时逐行一致；复审用的 mktemp 目录已全部删除。
- 指定门禁：`scripts/isolated_pytest.sh tests/test_upstream1208_001_backtest_submit.py tests/test_api_smoke.py`，退出码 0，末行 `89 passed in 15.64s`（新测试 2 条加 smoke 87 条）。
- 指定门禁：`git diff --check`，退出码 0，无输出。
- 变异一（未改工作树）：`git archive HEAD` 导出到 mktemp 目录并放入新测试文件，在副本里跑 `PYTHON=<仓库 .venv 的 python> scripts/isolated_pytest.sh tests/test_upstream1208_001_backtest_submit.py -q --tb=short`，退出码 1，末行 `2 failed in 1.44s`；两条都是 `TypeError: _set() got multiple values for argument 'job_id'`，提交用例落在副本的 backtest_service.py:237。
- 变异二（保留仅位置签名，删掉 submit 里的 job_id 关键字）：退出码 1，末行 `1 failed, 1 passed`，提交用例 `KeyError: 'job_id'`。
- 变异三（原签名，删掉 job_id 关键字）：退出码 1，末行 `2 failed`。
- 调用形态探针（修复副本，7 条通过）：`inspect.signature` 显示 job_id 为 POSITIONAL_ONLY；用星号展开同时传位置 job_id 和关键字 job_id 时，job_id 落进任务字典；只按关键字调用 `_set(job_id="abc", status="pending")` 与 `functools.partial(_set, job_id="abc")(status="pending")` 现在抛 TypeError（Python 3.12 的文案是 missing 1 required positional argument）；后续四处 `_set` 不会覆盖已存的 job_id。仓库里调用 `_set` 的只有本文件 5 处，全部按位置传；引用 backtest_service 的代码只有 /Users/maybee/TradingAgents-AShare/api/main.py:6445 和新测试文件。
- 一致性探针（修复副本，5 条通过）：线程目标在构造时就绑定替身，线程收到的 8 个参数与 submit 入参逐项相等；两次提交后 list_jobs、get_job、delete_job 与字典键一致；把分析、取价全部换成替身后跑真实的 `_run_backtest`，结束时 job_id 仍等于字典键，状态 completed；把两条新测试原样重放并拦截 trading_graph、dataflows.interface、akshare 的导入，命中 0 次，说明守护线程到不了真实回测或模型。
- 接口探针（副本内 TestClient，`_run_backtest` 换成记录器）：修复副本 `POST /v1/backtest` 返回 200 和 job_id，未修复副本返回 500；新测试连跑 3 次以及与 smoke 文件反序合跑均通过（`89 passed`）。
- 同类缺陷扫描：AST 扫描工作树 573 个 py 文件（单模块内顶层函数与 self、cls 方法，按名字解析），位置参数与关键字重复的命中 0；同一脚本在未修复副本上恰好命中 backtest_service.py:237，说明扫描能识别这一类缺陷。

## 发现
- [P1] api/services/backtest_service.py:64 — `_get_trading_dates` 遇到 `sample_interval=0` 永不返回且内存持续增长，负数以 OverflowError 结束，`submit()`（:226-259）和 `api/main.py:6448-6475` 都不校验；修复前 `submit()` 必抛 TypeError，这条路径不可达，修复后任一登录用户或 API Token 发一次 `POST /v1/backtest` 带 `sample_interval: 0` 就能在后端进程里留下一个删任务也停不掉的守护线程。代码是既有的，但由本次修复首次打通，任务池无卡覆盖；校验可以写在 `submit()` 入口（该文件在本卡允许路径内），接口层回 422 需要动禁改文件 `api/main.py`，扩卡还是另立卡请用户决定。证据：副本内子进程调用 `_get_trading_dates("2026-01-05", "2026-01-06", 1)` 返回 2 个日期；参数为 0 时 2 秒未返回，被杀时 RSS 156544 KB，独立进程采样 RSS 为 54MB（0.5 秒）、123MB（1.6 秒）、229MB（3.0 秒）、371MB（5.0 秒）且线程仍在跑；参数为 -1 时 0.60 秒后 OverflowError: date value out of range；带登录态的 TestClient 提交 `sample_interval` 为 0 和 -1 都返回 200，原值进入线程参数；verified
- [P2] api/services/backtest_service.py:188 — `_run_backtest` 先写 status=running 再解析日期，线程里的异常没人接住，任务永久停在 running 且 error=None，失败被显示成进行中；修复前同样不可达，现在一个格式不对的日期就能触发。证据：`submit("600519.SH", "2026-01-05", "not-a-date", ...)` 之后线程以 ValueError 结束，get_job 返回 status=running、error=None；TestClient 提交 `end_date="not-a-date"` 返回 200；verified
- [P3] api/main.py:6479 — `GET /v1/backtest` 与按 id 的 GET、DELETE 没有鉴权也没有属主校验，第二个用户能读到第一个用户的任务；修复前任务表恒空，这三条路由是空壳，修复后开始承载真实任务。同文件 121 条路由里 48 条没有鉴权依赖，除这三条外还有 45 条（含整组 tradeflow 读写接口），且 `api/main.py` 是本卡禁改文件，所以只建议单独立卡，不计入本 diff。证据：TestClient 不带 Authorization 时列表 200、按 id 读取 200、DELETE 200，换另一个用户的 Token 读取也是 200；代码默认入口 `api/main.py:8880` 绑定 0.0.0.0；verified
- [P3] api/services/backtest_service.py:253 — 采样日数量和并发线程数都没有上限：每次提交起一个裸守护线程，逐日跑完整分析，删任务不会停线程，采样日的多少直接决定 LLM 调用次数。证据：`1990-01-01` 到 `2026-12-31`、间隔 1 的提交返回 200，`_get_trading_dates` 给出 9654 个日期；真实 LLM 用量按红线没有测；verified
- [P3] tests/test_upstream1208_001_backtest_submit.py:17 — 建议补一条 TestClient 层的 `POST /v1/backtest` 回归（把 `_run_backtest` 换成替身），并给 list_jobs、delete_job 对 job_id 的断言；任务卡只要求 submit() 层，现有两条用例已满足验收，所以只作建议。证据：`tests/` 下除本文件外没有任何文件引用 backtest_service 或 /v1/backtest，接口层目前没有回归；verified

## 未覆盖
- 真实回测执行路径（`_run_single_analysis` 到 TradingAgentsGraph、LLM 与行情取数）按红线没有运行，线程在真实失败下的表现未验证。
- 线上后端的实际启动方式和绑定地址没有核实，只读了代码默认入口；按要求没有探测进程，线上进程何时加载修复后的代码也未验证。
- 同类缺陷扫描只按单模块名字解析，跨模块调用和非 self、cls 的属性调用没有解析。
- 只在 `docs/TASKS.md` 里检索了回测相关任务卡（只有 001 命中），没有检索其它文档里是否已有加固计划。
- 多进程部署下内存任务表的一致性没有评估。
- 范围之外的收口文档：复审时 `docs/DEVLOG.md` 和运行档案的证据段尚未更新，不在指纹范围内，仅作提示。