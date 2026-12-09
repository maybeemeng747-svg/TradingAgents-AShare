# AUTO-009 实现工返工说明 r10（一处与规则不一致的小修，加注释对齐）

r9 的交付主会话已核验：四个测试文件 129 / 240 / 120 / 9，共 498 条全绿；主会话的 28 项绕过探针全部通过。只剩一处与规则不一致，改动很小，不要顺手重构。

## 1. `_card_header_lines` 的“跳过标题行”只应作用于卡片自己的标题行

现状：函数在 `idx == 0` 且该行是标题（`^#{1,6}\s`）时无条件跳过。`parse_tasks` 传进去的是不含标题的正文，所以**正文第一行是更深的标题**时它也被当成标题跳过，后面的字段行被识别。主会话复现：卡片正文是 `#### 备注`、`- **状态**：in_progress — claimed X`、`- **human_gate**：false` 时，解析结果是 in_progress + false（字段被识别），而对同一张卡 `write-status` 报 `status line for T not found`——解析与写入两条路径不一致，也与规则的文字（“更深的标题”属于终止内容）不一致。

要求：

1. 给 `_card_header_lines` 加一个显式关键字参数（例如 `has_title: bool = False`）：只有 `has_title=True` 且第 0 行是标题行时才跳过第 0 行。`parse_tasks` 传正文时不跳过；`_status_line_of_section` 与 `cmd_write_status` 传入的是带标题行的整段文本，传 `has_title=True`。返回的行下标仍相对于传入的文本。
2. docstring 写清：规则从卡片正文第一行非空内容算起；传入整段文本时由调用方声明带标题。
3. 测试（`tests/test_auto009_resolver_hardening.py`）：
   - 改 `test_card_header_lines_title_forms_skipped`：带标题的整段文本（`### T: x (P1)\n- **状态**：ready\n`）以 `has_title=True` 调用得到第 1 行；`"#### T: 备注\n- **状态**：ready\n"` 以默认参数调用得到空列表（正文第一行是更深的标题，终止）。
   - 新增一条一致性用例：卡片正文第一行是 `#### 备注`，其后是状态行与字段行 → 解析结果是状态未知、字段缺失、不可领取；`claim` 输出 `NONE|||`；`write-status` 退出码 1、文件逐字节不变。
4. 自检变异（真实施加并回报）：把 `has_title` 判断去掉、恢复成无条件跳过第 0 行的标题——上面两条用例应变红。

## 2. 注释与 docstring 对齐新规则（只改文字）

把仍然按旧规则措辞的说明改成与新规则一致：`parse_tasks` 的 docstring（“fields are recognised on top-level bullet lines only (fenced code blocks, indented list items and quote lines are prose…)”一节）、`_status_line_of_section`、`_flip_status_to_ready`、`_insert_human_gate` 的 docstring，以及 `_STATUS_FIELD_RE` 等四个重复计数正则上方与 `parse_tasks` 循环上方提到 “top-level line” 的注释。统一说法：字段行只认卡片开头那一段顶层列表（规则见 `_card_header_lines`），其后的围栏、HTML、引用、段落都不是字段。不改任何逻辑。

## 允许修改的路径

`scripts/task_dependency_resolver.py`、`tests/test_auto009_resolver_hardening.py`。不改其它文件，不改 `docs/`、`.zcode/`。不 `git add`、不提交、不 stash。

## 测试

```bash
cd /Users/maybee/TradingAgents-AShare
scripts/isolated_pytest.sh tests/test_auto007_dependency_aware_claim.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_human_gate.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_resolver_hardening.py -q --tb=short -p no:cacheprovider
scripts/isolated_pytest.sh tests/test_auto009_loop_e2e.py -q --tb=short -p no:cacheprovider
git diff --check
```

四个文件全绿（基线 129 / 240 / 120 / 9；这一轮加一条用例）。真实池只读核对：`migrate` 的汇总行仍是 `346; write: 0; keep: 328; unresolved: 18`，`claim` 仍是 `UPSTREAM-1208-003`，`docs/TASKS.md` 的 sha256 仍是 `a6e13b93…`。

## 回报

改动位置（函数、行号）、四条命令的退出码与汇总行、真实池核对的实际输出、自检变异的实际结果、任何偏离。
