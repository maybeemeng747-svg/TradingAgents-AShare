FAIL

范围指纹开始与结束两次一致，HEAD 始终为 76613f5，暂存区为空。默认参数（不带 `--expect-rows`）下，我没有找到会删错、删多、删少、删坏的路径。阻断项有两个：一个参数误用路径上的真实缺陷，以及备份之后全部失败路径的测试缺口。

## 门禁

- `.venv/bin/python scripts/subagent_guard.py scope scripts/cleanup_tradeflow_test_signals.py tests/test_cleanup_tradeflow_test_signals.py`，开始与结束各一次：退出码 0，末行均为 `DIGEST 043caeb2372218431f5942c0903b013abe4f7f92e0468ec45f48b972ac18b457`。
- `scripts/isolated_pytest.sh tests/test_cleanup_tradeflow_test_signals.py tests/test_conftest_prod_db_guard.py`，开始与结束各一次：退出码 0，末行分别为 `16 passed in 4.28s` 和 `16 passed in 4.31s`。两遍前后生产库 `stat -f '%z %m' tradeflow.db` 均为 `4087808 1796654052`。
- `git diff --check`：退出码 0，无输出。两个被审文件未跟踪，该命令不覆盖，另跑 `git diff --no-index --check /dev/null <文件>`：无空白错误输出（退出码 1 只表示有差异）。
- 生产库默认预演，仅一次，不带 `--apply` 与 `--db`：`.venv/bin/python scripts/cleanup_tradeflow_test_signals.py` 退出码 0，`total: 36 selected (expected 36): MATCH`，stderr 为空。运行前后 stat 相同，目录内无新增 `tradeflow.db-*`；直接读文件头第 18、19 字节为 1/1，确认是 rollback-journal 模式。
- 预演选中的 id 为 671–686 与 691–710，与授权的 9 批各 4 行一致。9 个目标秒是 2026-07-07T03:13:55、07-09T15:32:14、07-10T03:15:54、07-14T00:24:42、07-16T03:09:35、07-29T17:33:46、09-16T12:52:49、12-07T22:33:35、12-07T22:34:12。
- 临时库探针（`mktemp -d` 目录，已删除；表结构逐字取自 `tradingagents/tradeflow/candidate_engine.py` 的生产 DDL，另含六百多行范围外同形态测试行和 candidates、daily_plans 表）。结果如下。
  - 预演：退出码 0，列出的 36 个 id 与独立 SQL oracle 一致，库字节、大小、mtime 不变，无附属文件；2026-07-15 批次一行未列。
  - `--apply` 成功：退出码 0，恰好删除 36 个目标 id，其他表行摘要不变，`integrity_check` 为 ok；备份含全部 708 行信号，`quick_check` 为 ok。
  - 写锁被别的连接持有：退出码 1，约 5.2 秒后在 `BEGIN IMMEDIATE` 报 `database is locked`，零删除。
  - 成功后再次 `--apply`：退出码 2，`selected_row_count_mismatch`，库 stat 不变，不产生第二份备份。
  - 某批第 4 行 `status` 改成 `done`：预演退出码 2（`batch_row_count_mismatch ... found 3`，选中 32）；`--apply` 退出码 2，库字节不变，备份目录未创建。
  - 其他回滚路径均零删除：读连接持 SHARED 锁阻塞提交（库字节不变）、事务内重选不一致（退出码 2）、删除行数不符（退出码 1）。
  - 参数与权限误用均退出码 1 且零删除：备份目录不可用，库不存在、为空文件、非库文件、目录，库目录只读。
  - `created_at` 形态：空格分隔、过短、NULL、大写状态、偏一秒时选中数下降并拒绝；带时区后缀或恰 19 位时仍为 36。
  - 并发：14 次带写入线程的 `--apply` 全部恰好删 36 行，并发插入的行全部保留。109 次双 `--apply`（同时或延迟启动）都是恰一个成功、另一个回滚，无部分删除，存活备份均为删除前副本。
  - 按生产预演输出 1:1 重建的副本（含夹在中间的 id 687–690）：预演列出相同的 36 个 id 与 9 个目标秒，`--apply` 只删这 36 行。

## 发现

- [P2] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:422 — 空选择时提交后复核误报失败，并可能覆盖唯一的删除前备份。`remaining` 的哨兵值 -1 在 id 列表为空时不会被循环重置；第 478–479 行允许 `--expect-rows 0` 通过行数核对，进入备份和事务。备份文件名只精确到秒且以可覆盖方式打开（第 306–309 行），同一秒内的第二次 `--apply` 会原地覆盖已有备份。证据：临时库先 `--apply` 退出 0（备份含 708 行信号），同一秒内再执行 `--apply --expect-rows 0 --backup-dir <同一目录>`，退出码 1，stdout 含 `"executed": true`、`"verified": false`，末行为 `ERROR: post-commit verification failed (remaining=-1, deleted=0); restore from <同一备份路径> if needed`；随后该备份只剩 672 行，36 个目标行为 0/36。默认参数的单次执行不受影响（109 次双 `--apply` 未复现备份被覆盖）；verified
- [P2] /Users/maybee/TradingAgents-AShare/tests/test_cleanup_tradeflow_test_signals.py:505 — 失败路径与重复 `--apply` 没有被测试钉住，全部 CLI 断言只有退出码 0 和 2。零覆盖的有：备份之后的每条失败分支（第 384 行 `BEGIN IMMEDIATE`、第 392 行事务内重选不一致、第 406 行删除行数不符回滚、第 445 行提交后复核失败、第 356 行备份失败）；库不存在或不是库文件时的退出码 1；“成功后再次 `--apply` 被拒且不产生第二份备份”（第 505 行的重复执行只重跑了预演）；上一条缺陷所在的空选择分支。证据：`grep -c` 对测试文件统计 backup failed、selection changed、rolled back、verification failed、database is locked、Traceback 均为 0；`grep -n returncode` 只有 `== 0` 与 `== 2`。我用临时库探针确认这些行为本身正确（见门禁），所以这是覆盖缺口；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:130 — 只读预演对 WAL 模式的库会在库旁生成附属文件。证据：临时库执行 `PRAGMA journal_mode=WAL` 并关闭全部连接后无附属文件；默认预演退出 0 后多出 0 字节的 `tradeflow.db-wal` 与 32768 字节的 `tradeflow.db-shm`，再次预演后仍保留；库文件字节与 mtime 不变。生产库是 rollback-journal 模式，实测预演后无附属文件，不受影响；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:384 — 备份成功之后才失败的 `--apply` 以原始 traceback 退出，不输出 JSON 报告，也不说明已落盘的备份，与备份前失败的 `ERROR: ... nothing deleted` 文本契约不一致。证据：三个临时库探针的末行分别是 `sqlite3.OperationalError: database is locked`（第 384 行，等满约 5 秒的默认 busy timeout）、同样的报错（第 413 行 COMMIT，被一条持 SHARED 锁的读连接阻塞）、`sqlite3.OperationalError: attempt to write a readonly database`（库目录只读）。三者均零删除、库字节不变，但备份目录各留下一份 `tradeflow.pre-test-signal-cleanup-*.db`；verified

## 未覆盖

- 真实生产库只执行了授权的那一次默认预演，没有以任何其他方式打开。“没有外键、触发器或其他表引用这些 id”只在代码层面核实：`tradingagents/tradeflow` 与 `api` 的 DDL 里没有 `CREATE TRIGGER`、`REFERENCES` 或 `signal_id`，唯一写入方是 `tradingagents/tradeflow/observe_runner.py:173` 的 INSERT。未在真实库上复核。
- 36 行的 evidence_json 证据交易日没有核对：脚本有意不读，预演也不输出。我只能确认 id、标的、created_at 秒与授权一致。
- 没有探测运行中的后端进程。并发只用临时库上的写入线程和持锁连接模拟；真实后端的持锁习惯和它自身的 busy timeout 未知。
- 按红线没有执行真实 `--apply`。生产库上的备份写入、4 MB 库的备份耗时和 `quick_check` 只在临时库上验证。
- `docs/TASKS.md` 与 `docs/DEVLOG.md` 里没有本次改动的任务卡或日志条目，范围只能对照派发说明。工作区其余未提交改动不属于本次范围，未审。
- 测试覆盖情况是用 grep 枚举 CLI 调用与断言的退出码得出的，没有用 coverage 工具量化。
- 门禁和我的探针导入脚本模块时，会在 `scripts/__pycache__/` 下写一个被 .gitignore 忽略的字节码缓存文件，我没有清理它。除此之外仓库内没有新增或改动的文件。
- 本结论只对上述范围指纹对应的工作树有效，不构成对删除生产数据的批准。