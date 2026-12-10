# AUTO-009 实现工补充说明 r15（主会话在最终树上做了 88 个变异之后）

工作区：`/Users/maybee/TradingAgents-AShare`。r14 之后主会话在最终树的仓库外副本上做了三轮变异（64 + 19 + 5 个）：代码本身没有发现缺陷，存活的不等价变异全部是**用例没钉住**。这一轮只补测试。

允许修改的路径：**只有 `tests/test_auto009_resolver_hardening.py`**。解析器、另外三个测试文件、循环脚本都不改。不 `git add`、不提交；测试经 `scripts/isolated_pytest.sh`。**不需要做自检变异**——主会话有自己的变异清单，返回后由主会话跑。

通则：只加用例；既有用例的断言一条都不要放宽，唯一的例外是 A1（把一条写得不够严的断言改严）。新用例的写法、夹具、断言风格照本文件里已有的用例（`pool`、`raw_card`、`card`、`_write`、`_by_id`、`_resolver`）。

按 A → B → C → D → E → F 的顺序做。

## A（`TestStrayDirectionBehaviors`）`claim` 的 WARN 行要逐行相等

**A1（改严一条既有断言）** `test_done_card_tail_history_fields_stay_usable` 里现在写的是子串断言：

```python
assert (
    "[AUTO-007] WARN tail_field_lines (done cards; history, not "
    "card fields): D" in claim.stderr
)
```

把 `tail_cards` 改成列错卡（列没有历史说明的卡，比如 `DOWN`）时这条断言仍然成立——`card fields): D` 是 `card fields): DOWN` 的前缀。改成逐行相等：

```python
warn_lines = [ln for ln in claim.stderr.splitlines()
              if ln.startswith("[AUTO-007] WARN tail_field_lines")]
assert warn_lines == [
    "[AUTO-007] WARN tail_field_lines (done cards; history, not "
    "card fields): D"
]
```

**A2（新）** `test_claim_warn_lists_exactly_the_done_cards_with_tail_lines`：卡池里放五张卡，按这个顺序——done 卡 D1（`#### 历史说明：OLD-1` 之后有 `- **状态**：done`）、ready 卡 R1（没有附属文字）、done 卡 D2（`#### 历史说明：OLD-2` 之后有 `- **depends_on**：A`）、proposed 卡 P1（字段 false，没有附属文字）、done 卡 D3（没有附属文字）。`claim` 退出码 0、输出 `R1|` 开头；stderr 里以 `[AUTO-007] WARN tail_field_lines` 开头的行**恰好一行**，整行等于 `[AUTO-007] WARN tail_field_lines (done cards; history, not card fields): D1, D2`（按文档顺序，不带 R1、P1、D3）。

## B（放 `TestStrayDirectionBehaviors`）done 卡附属文字的去重与大小写

**B1** `test_tail_field_names_recorded_once_in_first_seen_order`：done + false 卡，`#### 历史说明：OLD-1` 之后依次是 `- **状态**：done`、`- **状态**：done`，再一段 `#### 历史说明：OLD-2` 之后依次是 `- **depends_on**：A`、`**depends_on**：B`、`- **auto_release**：true`。预期：`issues == ()`；`tail_field_lines == ("status", "depends_on", "auto_release")`（每个字段名只记一次，按第一次出现的顺序）；`dry-run` 的小节里是 `` `D` [status,depends_on,auto_release] ``（整行相等）。

**B2** `test_done_card_tail_upper_case_gate_is_diagnosed`：done + false 卡，附属文字（`#### 历史说明：OLD-2` 之后）里是 `- **HUMAN_GATE**：true`。预期：`issues == ("stray_field_line",)`、`tail_field_lines == ()`、不在 `collect_done_ids` 里、`release --task-id D` 退出码 1 且 stderr 含 `metadata_invalid:stray_field_line`、文件逐字节不变。写法照 `test_done_card_tail_human_gate_is_diagnosed`。

**B3** `test_done_card_tail_upper_case_status_is_history`：done + false 卡，附属文字里是 `- **STATUS**：done`。预期：`issues == ()`、`tail_field_lines == ("status",)`（小写归一）；在 `collect_done_ids` 里。

## C（`TestIndentedSubitemsStayFields`）单独的 `<` 不是块的开头行

`test_lone_angle_bracket_lines_are_not_block_openers`，参数化四种**缩进行**（前面带两个空格的缩进）：`  <`、`  <>`、`  < `、`  <1`。每种插在状态行与字段行之间：

```
- **状态**：ready
{缩进行}
- **human_gate**：false
```

预期：`status_kind == "ready"`、`human_gate is False`、`issues == ()`、`tail_field_lines == ()`、`claim` 退出码 0 且输出以 `T|` 开头；再直接测一次 `_card_header_lines("### T: x (P1)\n- **状态**：ready\n{缩进行}\n- **human_gate**：false\n", has_title=True)`，返回的行下标是 `[1, 3]`。（顶格的 `<` 是“第 0 列的其它内容”，会终止列表，那是另一回事，不在本条里。）

## D（`TestStrayLineVariants` 一带）终结符与“后面还有规范字段名”的行

**D1** `STRAY_VARIANTS` 加一条 `pytest.param("- **状态**(历史)：done", id="name-with-ascii-parenthetical")`（两个位置都测；它在开头列表之内不是规范字段行，照样是近似写法）。

**D2** 新设一组（照 `MIXED_CASE_CANONICAL` 的写法，带注释）：

```python
CANONICAL_OTHER_SEPARATORS = [
    pytest.param("- **状态**: done", id="status-ascii-colon"),
    pytest.param("- **status**: done", id="status-ascii-colon-latin"),
    pytest.param("- **depends_on**: X", id="deps-ascii-colon"),
    pytest.param("- **auto_release**, true", id="release-comma"),
    pytest.param("- **human_gate**: true", id="gate-ascii-colon"),
    pytest.param("- **human_gate**,false", id="gate-comma-no-space"),
]
```

这些写法在开头列表之内是规范字段行（分隔符本来就认半角冒号与逗号），所以只进 `test_variant_after_paragraph_is_stray` 的参数化（段落之后 → `stray_field_line`、依赖不被读取），不进开头列表之内的那组。docstring 里照混合大小写那两条的写法补一句原因。

**D3** `test_in_list_line_with_a_canonical_name_later_is_stray`：卡体只有三行，依次是 `- **状态**：ready`、`- **depends_on** 说明见 **状态**：ready`、`- **human_gate**：false`。第二行行首是粗体字段名、后面是空白，长得像字段；同一行后面还带着一个规范的 `**状态**：`。预期：`t.issues == ("stray_field_line",)`、`t.depends_on == []`、`t.status_kind == "ready"`、`t.human_gate is False`、`t.tail_field_lines == ()`；`claim` 退出码 1、`T|` 不在 stdout 里。

## E（`TestAtomicWrite`）清理失败不盖住原来的错误

`test_cleanup_failure_does_not_mask_the_original_error`：`monkeypatch` 让 `os.fsync` 抛 `OSError(errno.ENOSPC, "disk full")`；再让 `Path.unlink` 在目标是 `*.tmp-auto009` 时抛 `PermissionError(errno.EACCES, "cannot unlink")`（其它路径照常）。调用 `R._write_text_atomic(path, "x")`，用 `pytest.raises(OSError) as excinfo` 接住；断言 `excinfo.value.errno == errno.ENOSPC`（抛出来的是原来的磁盘满，不是清理的 `EACCES`）；目标文件逐字节不变。临时文件这时的状态不作断言（清理失败，它还在）。

## F（`TestHeaderWhitespaceNoCrossLine`）冒号后只有空白的标题行

`test_whitespace_only_title_is_a_card_everywhere`，参数化 `"### T: \n"` 与 `"### T:\t\n"` 两种标题行，后面接 `- **优先级**：P1`、`- **状态**：ready`、`- **human_gate**：false`。预期：解析得到一张卡 `T`，`title == ""`、`status_kind == "ready"`、`human_gate is False`、`issues == ()`；`write-status --task-id T --status "done -- commit abc"` 退出码 0，写完后标题行逐字节不变、状态行是 `- **状态**：done -- commit abc`；再解析：`T` 是 done、字段 false、无诊断。

## 回报格式

第一行单独一个词：`DONE` 或 `PARTIAL`。然后：按 A–F 列新增或改动的用例名；hardening 文件单跑的命令、退出码、通过数（预计 734 passed、0 skipped；比 r14 多 20 条：A2 一条、B 三条、C 一条四参数、D1 两个位置各一条、D2 六条、D3 一条、E 一条、F 一条两参数）；四个文件反序合跑的命令、退出码、通过数（预计 1114 passed、0 skipped）；行尾空白自查；与说明不一致的地方如实写。
