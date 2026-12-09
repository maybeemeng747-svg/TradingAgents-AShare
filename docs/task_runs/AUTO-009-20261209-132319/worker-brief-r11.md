# AUTO-009 实现工返工说明 r11（只加强一条用例：冒号前带空格的标题在三条写入路径上都要钉住）

r10 的交付主会话已核验（四个测试文件 129 / 240 / 121 / 9，共 499 条全绿）。主会话变异第 4 轮（90 个）还有两个存活的变异不是等价的，都指向同一条用例写得不严：`test_space_before_colon_parsed_and_writable`。

## 两个存活的变异

1. `_flip_status_to_ready` 的定位正则从 `^###\s+ID\s*:` 改回 `^###\s+ID:`（冒号前不再允许空白）——499 条仍全绿。没有任何用例让 `release` 去翻转一张标题写成 `### CHILD : …` 的卡。实际行为：这张卡永远不会被释放，`release` 还打印“no downstream tasks to release”（失败方向，但静默）。
2. `_insert_human_gate` 的定位正则同样改回——499 条仍全绿。既有用例里那张 `### T : 标题带空格` 的卡**本来就带** `- **human_gate**：false`，`migrate --apply` 对它无事可做就退出码 0，后面的断言是空转的。

## 要求（只改 `tests/test_auto009_resolver_hardening.py`，不改任何实现代码）

把 `test_space_before_colon_parsed_and_writable` 加强或拆成几条，使下面三件事都各自被钉住：

- 解析：`### T : 标题带空格 (P1)` 能被解析成卡 `T`（现有断言保留）。
- `write-status`：对它写入成功，状态行整行等于新文本（现有断言保留）。
- `migrate --apply`：用一张**不带** `human_gate` 字段的 `### M : …` 卡，断言退出码 0，且字段行恰好插在状态行的下一行（整份文件逐字节等于“原文在状态行后插入一行”的预期结果）。
- `release`：池里 `### BASE :`（done + 字段 false）与 `### CHILD :`（blocked-auto、依赖 BASE、`auto_release：true`、字段 false），`release --task-id BASE` 退出码 0、输出 `RELEASED CHILD`，CHILD 的状态行整行等于 `- **状态**：ready`，字段行原样保留。

自检变异（真实施加并回报）：上述两个定位正则各自改回 `:` ——对应的新断言必须变红；恢复后全绿。

## 约束

不改 `scripts/`、不改其它测试文件、不改 `docs/`、`.zcode/`。不 `git add`、不提交、不 stash。测试一律经 `scripts/isolated_pytest.sh`。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
git diff --check
```

四个文件全绿（基线 129 / 240 / 121 / 9）。

## 回报

改动位置（用例名与行号）、四条命令的退出码与汇总行、两个自检变异的实际结果、任何偏离。
