# AUTO-009 实现工返工说明 r5（只补测试：原子写在 release 与 write-status 两条路径上没有用例）

工作区：`/Users/maybee/TradingAgents-AShare`。r4 的交付主会话已核验（四个测试文件 129 / 238 / 51 / 6，合计 424 条全绿）。这一轮**只加测试，不改任何实现代码**。

## 允许修改的路径（仅此一个）

- `tests/test_auto009_resolver_hardening.py`

不改 `scripts/task_dependency_resolver.py`、不改 `scripts/auto_dev_loop.sh`、不改其它测试文件与文档。不 `git add`、不提交、不 stash。

## 背景

主会话在仓库外副本做变异抽查，发现 `TestAtomicWrite` 只钉住了 `migrate --apply` 这一条路径：

- 把 `cmd_write_status` 末尾的 `_write_text_atomic(tasks_file, new_content)` 改成直接 `tasks_file.write_text(new_content, encoding="utf-8")`，424 条仍然全绿（存活）。
- `cmd_release` 里的 `_write_text_atomic(tasks_file, new_text)` 同样没有用例直接钉住（只有 `migrate` 那条故障注入用例间接拦住了“把助手函数整个改坏”的变异）。

## 要补的用例（放进 `TestAtomicWrite`，写法参照现有的 `test_migrate_apply_refuses_when_replace_fails`）

1. `test_release_refuses_when_replace_fails`：池里有 `BASE`（done，字段 false）与 `CHILD`（blocked-auto，依赖 BASE，`auto_release：true`，字段 false）。用 `monkeypatch.setattr(R.os, "replace", boom)` 让 `os.replace` 抛 `OSError`；在进程内调用 `R.main(["release", "--tasks-file", str(f), "--task-id", "BASE"])`，断言抛出 `OSError`，且文件内容与调用前逐字节相同。
2. `test_write_status_refuses_when_replace_fails`：一张 `ready` + 字段 false 的卡；同样让 `os.replace` 抛错；在进程内调用 `R.main(["write-status", "--tasks-file", str(f), "--task-id", "T", "--status", "blocked-human — NEEDS_HUMAN"])`，断言抛出 `OSError`，文件逐字节不变。
3. 现有 `test_no_tmp_residue_after_normal_writes`：在 `release` 与 `migrate --apply` 之后再加一次正常的 `write-status`（例如把某张卡写成 `blocked-human — NEEDS_HUMAN`），仍然断言目录里没有 `*.tmp-auto009` 残留。也可以另写一条用例，二选一。

不要为了让用例通过去改实现。如果你认为上面的预期行为与现有实现不符，停下来回报，写明实际行为。

## 必须真实施加并回报的变异

在临时副本上施加（不要在真实工作区改实现代码；改了必须恢复并用 `git diff --stat` 证明）：

- (a) `cmd_write_status` 的 `_write_text_atomic(tasks_file, new_content)` 改成 `tasks_file.write_text(new_content, encoding="utf-8")` → 第 2 条用例应变红。
- (b) `cmd_release` 的 `_write_text_atomic(tasks_file, new_text)` 改成 `tasks_file.write_text(new_text, encoding="utf-8")` → 第 1 条用例应变红。
- (c) `_write_text_atomic` 里删掉 `os.replace(tmp, path)` → 第 1、2 条应变红。

没有真施加就写“未验证”。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
git diff --check
```

## 回报格式（如实，命令与退出码照抄）

1. 新增用例的名称与行号；有没有改任何实现代码（应为没有）。
2. 四条测试命令的退出码与汇总行。
3. 三个变异的实际结果（哪条用例变红）；没真施加的写“未验证”。
4. 任何偏离或未完成之处。做不完回报 `PARTIAL`。
