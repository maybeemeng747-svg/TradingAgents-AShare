# AUTO-009 实现工返工说明 r8（两条用例：解析器缺失时写入方与释放函数各自的守卫）

r6、r7 的交付主会话已核验（四个测试文件 129 / 239 / 53 / 7，共 428 条全绿）。主会话的变异第 3c 轮（33 个循环脚本变异体）还剩两个存活的变异不是等价的，需要用例钉住。只加测试，不改任何实现代码。

## 背景（主会话在仓库外副本上的变异结果）

1. `update_task_status` 里“解析器缺失 → 报错并 `return 1`”改成 `return 0`，428 条仍全绿。原因：现有的 `test_resolver_missing_write_refused_exits_harness` 断言的退出码 1、报错文字、文件不变、无新提交，都被**后续步骤的失败**满足了——写入方谎报成功后，`mark_done_and_release` 继续进入释放，`release_downstream` 因同一个原因拒绝，随后 `git commit` 因为 TASKS.md 没变而失败，`|| exit 1` 才让 harness 以 1 退出。用例没有断言“写入方自己拒绝了、没有走到释放”。
2. `release_downstream` 里同样的守卫改成 `return 0`，428 条仍全绿，而且行为真的变了：解析器缺失时释放被静默跳过，函数返回 0，`mark_done_and_release` 把 `RESULT_STATUS` 记成 `DONE`——下游没释放，批次却以为释放成功。

## 要做的改动（只改 `tests/test_auto009_human_gate.py`）

1. 扩展 `test_resolver_missing_write_refused_exits_harness`：在现有断言之外加两条——输出里**没有** `releasing downstream tasks`（没有进入释放步骤）；输出里**没有** `refusing to release without the resolver`（拒绝来自写入方自己，不是释放函数）。第 1 个变异施加时这两条必须变红。
2. 新增一条 harness 用例（放在同一组，命名与现有风格一致，例如 `test_release_downstream_missing_resolver_returns_nonzero`）：`with_resolver=False`，harness 正文只直接调用一次 `release_downstream`，把它的返回码打成一行（例如 `if release_downstream; then echo "RELEASE_RC=0"; else echo "RELEASE_RC=nonzero"; fi`），断言输出含 `RELEASE_RC=nonzero`、含 `refusing to release without the resolver`，TASKS.md 逐字节不变。第 2 个变异施加时这条必须变红。harness 里需要的变量（`RUN_DIR`、`TASK_ID` 等）参照 `_make_harness_repo` 现有的写法。

不要为了让用例通过去改实现。如果你认为上面的预期与现有实现不符，停下来回报实际行为。

## 允许修改的路径（仅此一个）

`tests/test_auto009_human_gate.py`。不改循环脚本、不改解析器、不改其它测试文件与文档。不 `git add`、不提交、不 stash。

## 必须真实施加并回报的变异

在 `/tmp` 副本上施加（真实工作区不留改动），各写明哪条用例变红：

- (a) `update_task_status` 里 `return 1` 改成 `return 0`（只改这一处）。
- (b) `release_downstream` 里 `return 1` 改成 `return 0`（只改这一处）。

注意：harness 用例是通过 `_shell_functions` 从 `LOOP_TEXT`（真实脚本全文）里抽函数体的，所以变异必须施加在真实脚本的副本上并让测试读副本——用你在 r7 用过的“直接调用”方式，或者把测试文件也复制一份并改掉 `LOOP_SCRIPT` 的指向。没有真施加就写“未验证”。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
git diff --check
```

四个文件都要全绿（基线 129 / 239 / 53 / 7；这一轮加一条用例，应为 240）。

## 回报格式（如实）

1. 改动的用例名与行号；确认没有改实现代码。
2. 四条测试命令的退出码与汇总行。
3. 两个变异的实际结果（哪条用例变红）；没真施加的写“未验证”。
4. 任何偏离或未完成之处。
