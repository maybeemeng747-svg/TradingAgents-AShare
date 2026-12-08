PASS

范围指纹开始与结束两次一致，HEAD 始终为 76613f5，暂存区为空。第 1 轮两条阻断项已消除，本轮没有发现会删错、删多、删少、删坏的路径，也没有 P0 到 P2 级问题，只剩建议级遗留项。PASS 不等于批准对生产库执行删除。

## 门禁

- `.venv/bin/python scripts/subagent_guard.py scope scripts/cleanup_tradeflow_test_signals.py tests/test_cleanup_tradeflow_test_signals.py`，开始与结束各一次：退出码 0，末行均为 `DIGEST 661ce53c028aa51557bfe544c655a7599f48dc90b4e0667377f75a4a9930ec13`。
- `scripts/isolated_pytest.sh tests/test_cleanup_tradeflow_test_signals.py tests/test_conftest_prod_db_guard.py`，开始与结束各一次：退出码 0，末行分别为 `29 passed in 9.87s` 和 `29 passed in 10.75s`。两遍前后生产库 `stat -f '%z %m' tradeflow.db` 均为 `4087808 1796654052`。
- `git diff --check`：退出码 0。两个文件未跟踪，另跑 `git diff --no-index --check /dev/null <文件>`，无空白错误输出。
- 生产库默认预演，仅一次：退出码 0，`total: 36 selected (expected 36): MATCH`，stderr 为空。9 个目标秒、36 个 id（671–686、691–710）、标的与信号类型与第 1 轮逐行相同；前后 stat 相同，无附属文件。
- 生产库只读行数统计（派发允许，`mode=ro`，前后 stat 相同）：按 docstring 写明的口径（4 只标的、证据交易日 2026-06-02、不在 9 个目标秒）正好 472 行，其中 2026-06-04 至 2026-07-15 为 412 行，2026-06-02 当天 60 行，没有其他日期。2026-07-15 恰好 4 行（id 687–690，一次运行跨 15:11:32 与 15:11:33 两秒）。主会话改的这段与事实自洽。
- 选择规则未变：常量与授权范围逐项相同（第 89–110 行）；12 种形态变异（空格分隔、过短、NULL、带时区、恰 19 位、大写状态、整数、偏一秒、第 5 行、同日第二批、第 4 行 status 为 done、目标行全无）结果与第 1 轮逐一相同，任何不符都是退出码 2、零删除、不建备份。
- 按本轮生产预演输出 1:1 重建的副本（含 id 687–690）：预演列出相同的 36 个 id 与 9 个目标秒，`--apply` 只删这 36 行。
- 第 1 轮缺陷的修复：成功 `--apply` 之后立即 `--apply --expect-rows 0`，退出码 0，不建备份、不开事务，原备份仍含全部 36 个目标行。库里还有行时带 `--expect-rows 0` 仍是退出码 2。微秒级同名冲突时第二方以 `ERROR: backup failed, nothing deleted: backup target already exists, refusing to overwrite` 退出码 1 结束，第一份备份完好。
- 一次成功 `--apply` 的连接日志共 6 次 `sqlite3.connect`：规划、备份源、副本校验、提交后复核 4 次是 `mode=ro`，对库以可写方式打开的只有删除事务那一次，与声明一致。
- 失败路径（临时库，`mktemp -d`，已删除）：
  - 写锁被占：JSON 加一行 ERROR，退出码 1，committed false，零删除，备份是删除前副本。
  - 读连接阻塞提交：同上，库字节不变。
  - 事务内重选不一致：退出码 2；删除行数不符：退出码 1。两者都是零删除。
  - 提交后复核失败（剩余行数不为 0，或复核连接抛 sqlite3.Error）：JSON 的 executed 与 committed 均为 true，ERROR 行指向备份，删除确实已提交。
  - 库不存在、空文件、文本文件、目录：各一行 ERROR，退出码 1，无 traceback，不建备份目录。备份目录是普通文件时同样退出码 1 且零删除。
- 并发：带写入线程的 `--apply` 14 次全部恰好删 36 行，并发插入的行全部保留。双 `--apply` 同时或延迟启动共 210 次，每次恰一个成功，无部分删除，成功者的备份完好；约 10 次两进程落在同一微秒，输家按上面的同名冲突报错退出。
- 输出形态可以稳定解析：
  - 预演是纯文本。
  - 成功与空操作只有 JSON。
  - 行数不符的拒绝只有 JSON，带 refused，退出码 2。
  - 备份前或备份中的失败只有一行 `ERROR:`，不是 JSON。
  - 备份后、提交前的失败是 JSON 加恰好一行 ERROR。
  - 提交后复核失败是 JSON 加一行 ERROR。
  - 所有 sqlite3 异常路径 stderr 为空，只有非 sqlite 异常带 traceback。
  - 退出码 1 对应三种 stdout 形态，消费方要按内容判断：先去掉末尾的 ERROR 行，再尝试 json.loads，失败则按文本处理。
- 字节码缓存 `scripts/__pycache__/cleanup_tradeflow_test_signals.cpython-312.pyc` 的 mtime 始终是 20:17:50，是主会话门禁的产物，我的运行没有重写，所以没有删除。

## 发现

- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:354 — 备份步骤没有截止时间：源库被别的连接持续以 PENDING 或 EXCLUSIVE 占用时，`source.backup()` 静默重试，不输出也不退出。证据：临时库上脚本完成规划后由另一进程持 EXCLUSIVE，25 秒后仍在运行、没有任何输出，备份目录里是一个 0 字节占位文件；锁释放后 0.23 秒以退出码 0 完成。写入方被慢读者卡在 PENDING 约 10 秒的一例，同样等到读者释放后 0.19 秒完成。锁在启动前已存在时，规划阶段 5.2 秒后以一行 ERROR、退出码 1 结束，不挂起；崩溃写入方留下的热日志（启动前或规划后出现）也是立即报错、零删除。风险结论：对计划内的单次执行风险低。后端写事务是短事务，PENDING 时长受被阻塞写入方自己的 busy timeout 约束，只有写入进程卡死或大事务落盘才会无限等待；即使发生也只是挂起加 0 字节残留，全程零删除。建议执行时套外部超时，或给备份循环加截止时间；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:349 — 占位文件创建之后备份失败时，备份目录会残留一个输出里不会提及的 .db 文件。证据：三种失败各复现一次，分别是备份源读失败（留 0 字节文件）、热日志出现在规划之后（留 0 字节文件）、副本损坏（留完整大小但打不开的文件）。三者都是 `ERROR: backup failed, nothing deleted: ...`、退出码 1、零删除，输出都没有残留文件路径。0 字节文件的 `PRAGMA quick_check` 与 `integrity_check` 都返回 ok（0 个对象），粗看像有效备份，覆盖回生产库会得到空库。评估：不影响删除安全，风险在事后误当备份使用；建议失败时删除占位文件，或先以 .partial 命名、校验通过后再改名；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:505 — 空操作报告退出码 0，却带 `verified: false`。证据：成功 `--apply` 之后立即执行 `--apply --expect-rows 0`，退出码 0，JSON 为 executed false、nothing_selected true、verified false；/Users/maybee/TradingAgents-AShare/tests/test_cleanup_tradeflow_test_signals.py:585 把 verified false 钉成了预期。退出码与 verified 字段对同一结果给出相反信号，只看 verified 的消费方会对一次合法空操作报警；verified
- [P3] /Users/maybee/TradingAgents-AShare/scripts/cleanup_tradeflow_test_signals.py:344 — 备份文件以 0644 创建，比生产库的 0600 宽。证据：代码写的是 `os.open(..., 0o644)`；临时库里把源库 chmod 成 0600 后执行 `--apply`，生成的备份是 0644（umask 022）。生产库是 `-rw-------`，`var/db_backups` 里既有备份也是 0644，属于沿用现有做法，只是提醒这份备份是生产数据的全量副本；verified
- [P3] /Users/maybee/TradingAgents-AShare/tests/test_cleanup_tradeflow_test_signals.py:767 — 仍有几条备份之后的失败分支没有用例：提交后复核抛 sqlite3.Error（脚本第 631–655 行）、COMMIT 被读者阻塞、事务内重选抛 CleanupError、占位文件之后的备份失败。证据：这些路径我用临时库探针逐一走过，行为都正确（JSON 加一行 ERROR，零删除或如实报告已提交），但没有测试钉住；quick_check 返回字符串而非 ok 的 JSON 拒绝分支（脚本第 519–538 行）我没能触发，我造出的损坏都让 quick_check 直接抛异常，走了单行 ERROR 路径；verified

## 未覆盖

- 按红线没有执行真实 `--apply`。生产库上的备份写入与 4 MB 库的备份耗时只在临时库上验证。
- 生产库只做了一次默认预演和派发允许的只读行数统计，没有读 `sqlite_master`。“没有触发器、外键或其他表引用这些 id”仍只在代码 DDL 层面核实。
- 没有探测后端进程。后端自身的 busy timeout 和持锁习惯未知；挂起风险的结论基于临时库上的跨进程持锁模拟。
- 新用例的有效性靠逐行阅读加探针对照判断：10 个新增用例都在真实的 `run_apply` 或 `_backup_database` 上运行，只替换单一故障点，断言到 JSON 字段、退出码、备份内容和剩余行数，没有发现偏弱或只测替身的。没有用 coverage 工具量化。
- docstring 里 472 行按它自己的口径统计，其中有 45 行是 observe_check，不满足规则 a 的形态；按规则 a 口径的范围外行数是 428。这是口径说明，不是不一致。
- `docs/TASKS.md` 与 `docs/DEVLOG.md` 里有没有本次改动的任务卡或日志条目，本轮没有核对；工作区其余未提交改动不在范围内。
- 本结论只对上述指纹对应的工作树有效，不构成对删除生产数据的批准。