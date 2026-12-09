# AUTO-009 实现工返工说明 r4（修复轮 1 的两处小补，主会话复验时发现）

工作区：`/Users/maybee/TradingAgents-AShare`。你上一轮（r3）的交付主会话已核验：四个测试文件 419 条全绿，守卫全过，逐字节重建一致，真实池 `migrate` 只读计划 write 0 / keep 328 / unresolved 18。这一轮只补两处，都是小改，不要顺手重构。

## 允许修改的路径（仅此三个）

- `scripts/task_dependency_resolver.py`
- `tests/test_auto009_resolver_hardening.py`
- `tests/test_auto009_human_gate.py`（仅当现有断言需要随之更新）

其余一律不动：不改 `docs/TASKS.md`、不改 `scripts/auto_dev_loop.sh`、不改 `tests/test_auto009_loop_e2e.py` 与 `tests/test_auto007_dependency_aware_claim.py`、不改协议文档。不 `git add`、不提交、不 stash。

## 补 1：`migrate` 的点名一节要把 keep 行也算进去

现状：`cmd_migrate` 末尾的 “Done cards whose status text carries human-handling notes” 一节只列 `write` 行（`_migrate_rows` 只在 write 分支给 done 卡设 `gate_markers`）。任务池一旦迁移过，这张卡变成 keep 行，再跑 `migrate` 这一节就打印 `(none)`——而池里其实有这样的卡（真实池里至少 10 张 done 卡的状态说明带人工处理字样，逐卡记录见同目录 `migration-history-notes.md`）。输出说“没有”是不实的。

要求：

1. `_migrate_rows`：keep 行（已有合法字段、无诊断、ID 唯一）如果状态是 `done`、字段值是 `false`、状态说明命中门禁字样，也给 `row["gate_markers"]` 赋值。字段值是 `true` 的 done 卡本来就会因 `human_gate_conflict` 落到 unresolved，不要给它们设 `gate_markers`。
2. `cmd_migrate`：`named` 改为“所有带 `gate_markers` 的行”，不再限定 `action == "write"`。节的标题与每行的格式保持不变。
3. 行为必须满足：对“迁移前的池”跑 `--apply` 与对“迁移后的池”只读跑，这一节点名的卡完全相同（幂等）。

测试（放在 `tests/test_auto009_resolver_hardening.py`）：

- done 卡、状态说明带门禁字样、已有 `- **human_gate**：false`：不带 `--apply` 的 `migrate` 输出要点名它，汇总行是 `keep: 1`。
- 同一张卡在 `--apply` 之后再只读跑一次：点名不变（钉住幂等）。
- 把 `named` 改回只取 write 行，上面两条用例必须变红。

## 补 2：门禁字样表补两个词

`_GATE_MARKERS` 现有 `待复核`、`孟复核`，但拦不住最常见的写法 `等用户复核`；同理 `待确认` 拦不住 `等用户确认`。这两个方向都是“拒绝写入、列未决”，加词只会更保守，不会放宽任何权限。

要求：

1. `_GATE_MARKERS` 加入 `"复核"`、`"用户确认"`（保留现有各项，顺序不限）。
2. 只影响两件事，保持不变：ready / blocked-auto 卡的状态说明命中字样 → `unresolved_gate_in_status_text`，`--apply` 不给它写字段；done 卡命中字样 → 只是点名。词表仍然绝不用于授予权限。

测试：

- `ready — 等用户复核后执行`（无字段）→ 未决，`unresolved_gate_in_status_text`；`--apply` 后文件逐字节不变。
- `ready — 等用户确认范围`（无字段）→ 同上。
- 现有的“ready 卡状态说明不含字样 → 写 false”用例必须继续通过（比如 `ready — 2026-12-08 用户指示布置`；没有这样的用例就补一条，防止加词后误拦）。
- 如果现有用例把 `_GATE_MARKERS` 整个元组钉死了，更新那条断言。
- 从 `_GATE_MARKERS` 里删掉 `"复核"`，上面 `等用户复核` 那条必须变红。

## 真实池只读核对（必须做，结果原样回报）

```bash
cd /Users/maybee/TradingAgents-AShare
.venv/bin/python scripts/task_dependency_resolver.py migrate --tasks-file docs/TASKS.md > /tmp/auto009-migrate-r4.out 2>&1; echo "rc=$?"
tail -1 /tmp/auto009-migrate-r4.out
sed -n '/^## Done cards whose status text/,$p' /tmp/auto009-migrate-r4.out
```

预期：退出码 0；汇总行仍是 `- tasks parsed: 346; write: 0; keep: 328; unresolved: 18`；点名一节不再是 `(none)`，列出若干张 done 卡（主会话按宽口径人工读过的是 15 张，词表 narrower，工具的词表更窄，点名的数量可能少于 15，这是正常的——把实际列出的卡号全部回报即可）。`docs/TASKS.md` 在这一步前后必须逐字节不变（跑完用 `git diff --stat -- docs/TASKS.md` 之前和之后对比，或记下 sha256 前后对比）。绝不对 `docs/TASKS.md` 用 `--apply`。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
git diff --check
```

四个文件都要全绿（上一轮基线是 129 / 238 / 46 / 6，共 419；这轮只会增加）。

## 回报格式（如实，命令与退出码照抄）

1. 改了哪些文件、每处改动的位置（函数名与行号）。
2. 四条测试命令各自的退出码与汇总行。
3. 真实池只读核对的实际输出（汇总行、点名一节的全部卡号、`docs/TASKS.md` 前后 sha256 是否一致）。
4. “改坏哪处、哪条用例变红”清单：至少包含 (a) `named` 改回只取 write 行；(b) 删掉 `"复核"`。如果你没有真的施加这两个变异去确认，就写“未验证”，不要凭推断填。
5. 任何你拿不准、偏离本说明或没能完成的地方。做不完就回报 `PARTIAL` 并说明停在哪。
