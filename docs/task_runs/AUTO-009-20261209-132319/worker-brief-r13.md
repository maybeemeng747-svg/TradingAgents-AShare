# AUTO-009 实现工补充说明 r13（主会话核验 r12 之后）

工作区：`/Users/maybee/TradingAgents-AShare`。r12 的代码与测试主会话已经核验过：绕过探针 89 项全过，真实任务池只读审计干净（346 张卡、可当作已完成的 314 张、分类零翻转、`claim` 仍是 `UPSTREAM-1208-003`、迁移的逐字节重建成立）。主会话另外在仓库外副本做了 42 个变异，39 个有用例变红，**3 个存活**——其中两个是用例缺口，一个暴露了两条用例在空转。这份说明只补这些，外加三处注释与两条补钉的用例。允许修改的路径、铁律与 r12 相同（只改解析器与四个测试文件；循环脚本不改；不 `git add`、不提交；测试经 `scripts/isolated_pytest.sh`）。

按 A → B → C → D → E 的顺序做。

## A（用例缺口）release 翻转与 migrate 插行的定位正则：畸形示例排在真卡之前

主会话的变异：把 `_flip_status_to_ready` 与 `_insert_human_gate` 的定位正则改回 `r"(^###\s+" + re.escape(task_id) + r"\s*:.*?)(?=\n###|\n---|\Z)"`（空白可以跨行、标题组可以跨行），现在的用例全绿。区分输入是这样一段写在真卡之前的畸形示例（标题行只有 `### ID:`，冒号后直接换行，下一行就是状态行）：

```
### DOC: 文档卡 (P3)
- **优先级**：P3
- **状态**：proposed — 文档
示例如下：

### CHILD:
- **状态**：blocked-auto — 示例
- **auto_release**：true
- **depends_on**：BASE

### CHILD: 真卡 (P2)
…
```

现在的正则（`[ \t]` 加 `[^\n]+?`）不会把 `### CHILD:` 后直接换行的写法当成卡头，所以找到的是真卡；改坏后的正则会先匹配到示例那一段（`.*?` 跨过换行），去改示例。补两条（放 `TestCardLocatingAnchors`，写法参照 r12 B 的两条）：

1. 上面这种畸形示例排在真卡 CHILD 之前，BASE 是 done + false，真卡 CHILD 是 blocked-auto + `auto_release：true` + 依赖 BASE + false。`release --task-id BASE` 之后：真卡 CHILD 的状态行是 `ready`，输出 `RELEASED CHILD -> ready`，示例那三行逐字节不变。
2. 同样的畸形示例（示例 ID 与真卡 X 相同，示例里是 `- **状态**：done — commit abc`）排在真卡 X（done、还没有字段行）之前。`migrate --apply` 把 `- **human_gate**：false` 插在真卡 X 的状态行之后，示例里没有插入（整份文件与预期逐字节相等）。

再加一条 `write-status` 的同款：畸形示例排在真卡之前，`write-status --task-id X --status "done -- commit abc"` 改的是真卡 X 的状态行，示例不变。

自检变异：三个定位正则各改回 `\s` 加 `.*?`（或只改回其中一样），对应用例变红。

## B（用例空转）原子写的“磁盘满”与“被中断”两条用例要真的建出临时文件

`test_atomic_write_cleans_tmp_when_write_is_disk_full` 与 `test_atomic_write_cleans_tmp_when_interrupted` 里，替身 `open` 直接返回一个假文件对象，磁盘上从来没有出现过 `TASKS.md.tmp-auto009`——所以把清理改回“只包住 `os.replace`”、或把 `except BaseException` 改成 `except OSError`，这两条用例都不会红（现在只有 fsync 那一条能抓住前一个变异；后一个变异没有任何用例抓）。改成：替身 `open` 先用真的 `open` 把文件建出来，再返回一个包住真文件对象的替身，它的 `write` 抛错（磁盘满抛 `OSError(errno.ENOSPC, …)`；中断抛 `KeyboardInterrupt`），`__exit__` 里关掉真文件。断言不变（异常照常抛出、目标文件逐字节不变、目录里没有 `*.tmp-auto009`）。

自检变异：把清理挪回只包住 `os.replace`——磁盘满这条也要变红；`except BaseException` 改成 `except OSError`——被中断这条变红。

## C（补钉）字段样子正则不分大小写

`_STRAY_FIELD_RE` 带 `re.IGNORECASE`，但没有用例钉住。在 r12 A3 第 5 条的变体清单里加两条：`- **Status**：done`、`- **HUMAN_GATE**：true`，两个位置（段落之后、开头列表之内）都要 `stray_field_line`。自检变异：去掉 `re.IGNORECASE`，对应用例变红。

## D（补钉并改准注释）顶格的粗体字段名行算字段样子的行

`**depends_on**：X`（行首没有空格，直接是粗体字段名）会被 `_STRAY_FIELD_RE` 命中——第一个 `*` 被当成列表标记。这是有意的（宁可多报），但 `_STRAY_FIELD_RE` 上方的注释写成了“没有列表标记的行（如 ``**状态**：done`` 或 ``status = …``）不算”，与行为不符。改准：不以列表标记字符（`-`、`*`、`+` 或数字编号）开头的行不算（如 `状态：见上文`、`status = …`）；`**状态**：done` 以 `*` 开头，算。并在变体清单里加 `**depends_on**：X`（两个位置），以及 r12 A3 第 6 条的反例清单里加 `状态：见上文`、`status = task.status_kind`（不算）。

## E（注释）三处与事实不符

1. 模块 docstring 里那一条 “Field lines are the card's LEADING top-level list: blank/indented lines are skipped, col-0 ``- `` bullets are field lines, and ANY other col-0 content … ends the list. Fenced examples in a card body cannot masquerade as an explicit field.” 还是 r12 之前的写法。按新规则改写：缩进的块开头行也会终止；列表之外的字段样子的行不再静默忽略——段落里一律 `stray_field_line`，附属文字里只有 done 卡的 `status` / `depends_on` / `auto_release` 进 `tail_field_lines`；开头列表之内的近似写法同样算。顶部 `#` 注释已经是对的，照它的口径写。
2. `parse_tasks` 里分类那段的注释写“真实池 5 张卡带「#### 历史说明：<被合并的卡>」”，实际是 6 张（还有 Q-001）。改成 6 张。
3. `Task.tail_field_lines` 的注释若还写着 5 张，一并改。

## 回报格式

第一行单独一个词：`DONE` 或 `PARTIAL`。然后：改动清单（按 A–E）；四个测试文件各自单跑与反序合跑的命令、退出码、通过数；`bash -n scripts/auto_dev_loop.sh` 与行尾空白自查；自检变异表（A–C 的每一个变异，贴变红的断言那一行）；真实任务池只读核对（预期与 r12 相同：`claim` 仍输出 `UPSTREAM-1208-003`、退出码 0，stderr 的 `WARN tail_field_lines` 列 F-001、HY-009、Q-001、KB-018、KB-020、FUND-007A；`done ids` 314；`Metadata-invalid cards` 是 `(none)`；`migrate` 末尾 `346; write: 0; keep: 328; unresolved: 18`）；风险与没做的部分。
