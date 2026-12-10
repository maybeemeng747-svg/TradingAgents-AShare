# AUTO-009 实现工返工说明 r12（第 3 轮独立复审 FAIL 后，孟特批的一轮修复）

工作区：`/Users/maybee/TradingAgents-AShare`。第 3 轮独立复审判 FAIL（一级 1 条、二级 2 条、三级 5 条），报告原文在 `docs/reviews/AUTO-009-20261210-r3-independent-review.md`，请先读它的「发现」一节。这是孟在两轮修复名额之外特批的一轮：修完要过第 4 轮独立复审，再不过整批停下等人工。所以每一条都要做扎实，不要顺手重构，不要为了过用例放宽断言，也不要自行改规则——规则是主会话用真实任务池验证过的，照下面的写法实现。

按 A → B → C → D → E → F 的顺序做。做不完就回报 `PARTIAL` 并写明停在哪一条，不要赶工。

## 允许修改的路径

- `scripts/task_dependency_resolver.py`
- `tests/test_auto009_resolver_hardening.py`、`tests/test_auto009_loop_e2e.py`、`tests/test_auto009_human_gate.py`、`tests/test_auto007_dependency_aware_claim.py`（最后一个只在既有断言因规则变化必须更新时才动）

**循环脚本 `scripts/auto_dev_loop.sh` 本轮不改代码**（E 只给它补用例）。不改 `docs/`、`.zcode/` 下的任何文件，不改 `.gitignore`。不 `git add`、不提交、不 stash。不在真实工作区运行 `scripts/auto_dev_loop.sh`。不运行解析器的 `migrate --apply`、`release`（不带 `--dry-run`）、`write-status` 指向真实的 `docs/TASKS.md`——要核对真实任务池就先复制到 `/tmp` 再对副本跑。测试一律经 `scripts/isolated_pytest.sh`。代码注释继续用 `# [AUTO-009] explicit_human_gate` 标注。

## A（一级）开头列表之外的字段行不再被静默忽略

复审员的发现：字段行只认卡片开头那一段列表，写在列表之外的字段行被静默忽略，而且三个方向都是放行——段落之后补写的 `depends_on`、卡片末尾追加的 `human_gate：true`、改写在后面的状态行都不生效，卡照常被领取、能写到 done；状态行本身被丢时连诊断都没有。另一条相关的二级：缩进的代码围栏或 HTML 块的开头行被当作缩进行跳过，其后顶格的示例行被当成字段。

主会话定的新规则（三条，照做）：

**A1. 开头列表补一条终止条件。** 现在的扫描是“空行与缩进行跳过、第 0 列 `- ` 列表项是字段行、其它第 0 列内容终止”。改成：**缩进行若是“块的开头行”就终止**，其余缩进行（嵌套的列表子项、续行文字）照旧跳过。块的开头行指去掉首尾空白后：

- 以三个及以上反引号、或三个及以上波浪线开头（代码围栏）；
- 或以 `$$` 开头（公式块）；
- 或以 `<` 开头且后一个字符是字母、`!`、`?`、`/`（HTML 块、注释、声明、处理指令、任意标签）；
- 或以 `#` 开头（标题）。

```python
def _is_block_opener(line: str) -> bool:
    s = line.strip()
    if s.startswith(("```", "~~~", "$$")):
        return True
    if s[:1] == "<":
        return len(s) > 1 and (s[1] in "!?/" or s[1].isalpha())
    return s[:1] == "#"
```

在 `_card_header_lines` 的缩进分支里调用它（是块开头就 `break`）。`parse_tasks`、`_status_line_of_section`、`cmd_write_status` 共用这一个函数，不要另写第二份判断。

**A2. 字段样子的行：要么是字段，要么有诊断，不存在被静默忽略的。**

检查范围：从卡片正文第一行起，到**下一张卡的标题行**（`_SECTION_RE` 的下一个匹配的起点）或文件末尾止——与解析器自己的分段完全一致，中间的 `---`、`####`、`##` 都不算终点（21:5x 更正：初稿写的是“到下一行 1–3 级标题”，那样围栏里的 `## ` 或不成卡的 `### 备注` 会截断检查范围，其后的字段行既不是字段也没有诊断）。这个范围分两段：**卡片段落**（解析器认的卡体 `m.group(3)`，到下一行顶格 `###`、`####` 或 `---` 之前）与**附属文字**（段落结束之后、下一张卡之前）。

字段样子的行：既不是开头列表里的规范字段行（不匹配四个规范字段正则 `_STATUS_FIELD_RE`、`_DEPENDS_ON_FIELD_RE`、`_AUTO_RELEASE_FIELD_RE`、`_HUMAN_GATE_FIELD_RE` 中的任何一个），且去掉首尾空白后匹配下面的正则。列表标记（`-`、`*`、`+`、或数字加点或括号）加可选的粗体星号、字段名，后面是行尾、空白、冒号、逗号或括号。缩进与否都算，没加粗也算。

```python
_STRAY_FIELD_RE = re.compile(
    r"^(?:[-*+]|\d{1,9}[.)])\s*\*{0,2}\s*"
    r"(?P<name>status|状态|depends_on|auto_release|human_gate)"
    r"\*{0,2}(?:$|[\s：:,（(])",
    re.IGNORECASE,
)
```

列表标记必须有（`**状态**：done` 这种没有列表标记的行不算字段样子的行；代码块里 `status = …` 这种正文也不算）。

判定（字段名取 `name` 组，小写；`状态` 记作 `status`）：

| 位置 | 字段名 | 卡片状态 | 结果 |
|---|---|---|---|
| 卡片段落里 | 任意 | 任意 | 记诊断 `stray_field_line` |
| 附属文字里 | `human_gate` | 任意 | 记诊断 `stray_field_line` |
| 附属文字里 | 任意 | 不是 `done` | 记诊断 `stray_field_line` |
| 附属文字里 | `status` / `depends_on` / `auto_release` | `done` | 记进 `Task.tail_field_lines`（只提示，不让卡失效） |

- `stray_field_line` 与其它诊断一样进 `Task.issues`，一张卡最多记一次；有它的卡不可领取、不可释放、不可当已完成依赖（走现有的 `issues` 逻辑，不用另写）。
- `Task` 增加 `tail_field_lines: tuple[str, ...] = ()`（放在最后，带默认值；写注释说明是“done 卡附属文字里的历史字段行，不是这张卡的字段”）。同一字段名只记一次，按出现顺序。
- 为什么 done 卡的附属文字要留这个口子：真实任务池里有 5 张 done 卡（F-001、HY-009、KB-018、KB-020、FUND-007A）正卡字段之后有一段 `#### 历史说明：<被合并的卡>`，保留着那张卡的完整字段行。一律记诊断会让它们不能当依赖，迁移审计也对不上。`human_gate` 不留口子，因为它是唯一能收回权限的字段。
- 报告两处：`claim` 在现有的 `WARN metadata_invalid` 之后加一行 `"[AUTO-007] WARN tail_field_lines (done cards; history, not card fields): " + 逗号分隔的卡号`（没有就不印）；`dry-run` 在 `## Metadata-invalid cards` 小节之后加一个小节 `## Done cards with field-looking lines after the card section (history; not card fields)`，每卡一行 `- \`ID\` [字段名逗号分隔]`，没有就印 `- (none)`。
- 模块 docstring 里“Field lines are the card's LEADING top-level list”那一段、`_card_header_lines` 与 `parse_tasks` 的 docstring 按新规则改写（写清三条规则和为什么 done 卡的附属文字只提示）。

实现提示：在 `parse_tasks` 里，每张卡取到 `body` 后这样算检查范围与段落行数（注意卡体不含结尾那个换行）：

```python
# parse_tasks 里先把所有卡找齐，再逐卡处理：
matches = list(_SECTION_RE.finditer(text))
for idx, m in enumerate(matches):
    ...
    region_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
    region_text = text[m.start(3):region_end]
body_line_count = len(body.split("\n"))
run_lines = {li for li, _ in top_lines}
FIELD_RES = (_STATUS_FIELD_RE, _DEPENDS_ON_FIELD_RE, _AUTO_RELEASE_FIELD_RE, _HUMAN_GATE_FIELD_RE)
outside = []   # (字段名, "section" 或 "tail")
for i, line in enumerate(region_text.split("\n")):
    if i in run_lines and any(rx.match(line) for rx in FIELD_RES):
        continue        # 开头列表里的规范字段行：走正常的字段逻辑
    sm = _STRAY_FIELD_RE.match(line.strip())
    if sm is None:
        continue
    raw = sm.group("name").lower()
    name = "status" if raw == "状态" else raw
    zone = "section" if (i in run_lines or i < body_line_count) else "tail"
    outside.append((name, zone))
```

22:1x 更正（第三处）：初稿写的是“开头列表里的行一律跳过”，那样开头列表**之内**的近似写法（例如漏了粗体的 `- depends_on：X`、字段名后带括号的 `- **状态**（历史）：done`）仍会被静默忽略。改成只跳过“开头列表里且匹配某个规范字段正则”的行；开头列表里的近似写法算段落里的字段样子的行（位置是 section）。真实任务池开头列表的 3112 行里没有这种行，零影响。

`status_kind` 算出来之后再按上表分类（`stray_field_line` 在 `issues` 里只加一次）。

**A3. 测试**（放 `tests/test_auto009_resolver_hardening.py`，新建几个类，类名里能看出测的是什么）：

1. **块开头终止**：参数化块开头行——```` ``` ````、```` ```python ````、`~~~`、`~~~md`、```` ```` ````、`$$`、`<!-- x -->`、`<!--`、`<?xml version="1.0"?>`、`<!DOCTYPE html>`、`<!ELEMENT x>`、`<![CDATA[`、`<div>`、`<pre>`、`<script>`、`<style>`、`<textarea>`、`<table>`、`<p>`、`<custom-tag attr="1">`、`</div>`、`<a href="x">`、`# 备注`、`#### 备注`——乘以缩进（1 个空格、2 个、3 个、4 个、1 个制表符）。卡片是 `- **状态**：ready`、缩进的块开头行、然后一行顶格的 `- **human_gate**：false`。断言：`human_gate is None`、`issues == ("stray_field_line",)`、不可领取、`claim` 退出码 1 且 stderr 有 `stray_field_line`。再直接测 `_card_header_lines`：这些行之前的字段行返回、之后的不返回。
2. **缩进的列表子项不终止**（真实池的形状）：`- **背景**：` 后面两行 `  - 子项`、`    - 更深的子项`、一行制表符缩进的子项、一行续行文字，然后 `- **优先级**：P0`、`- **状态**：done`、`- **human_gate**：false` → 解析为 done、False、`issues == ()`、`tail_field_lines == ()`。另一种形状：`- **设计输入**：` 后三行 `  1. …`，然后 `- **depends_on**：X`、`- **auto_release**：false` → 依赖与 auto_release 都读到了。
3. **字段样子的行的矩阵**：字段名（`状态`、`status`、`depends_on`、`auto_release`、`human_gate`）× 位置 × 卡片状态（ready、in_progress、proposed、blocked-auto 带 `auto_release：true`、blocked-human、done）。位置九种，行都写成规范的顶格 `- **字段名**：值`，插在卡片的字段之后：
   - 段落里：一行 `一段说明。` 之后；
   - 段落里：顶格围栏 ```` ``` ```` 之内；
   - 段落里：单行注释 `<!-- 说明 -->` 之后；
   - 段落里：引用行 `> 说明` 之后；
   - 段落里：表格（`| a | b |` 与分隔行）之后；
   - 段落里：空列表项 `-` 之后；
   - 段落里：缩进的围栏 `  ``` ` 之内（复审员那条二级的写法）；
   - 附属文字：`#### 备注` 之后；
   - 附属文字：`---` 之后（这张卡要是任务池里的最后一张卡，或者后面紧跟别的卡）。

   每个组合断言 `issues` 里有没有 `stray_field_line`、`tail_field_lines` 的内容，与上表一致（done + 附属文字 + 非 human_gate 的三种是 `tail_field_lines` 含该字段名、`issues == ()`；其余全是 `issues == ("stray_field_line",)`、`tail_field_lines == ()`）。
4. **三个放行方向各自的行为**（不复用上面的夹具，直接走命令）：
   - ready + false 的卡，`- **depends_on**：X` 写在一行段落之后，X 是 in_progress：`claim` 退出码 1、输出不是这张卡、stderr 有 `METADATA_INVALID` 与 `stray_field_line`；
   - ready + false 的卡，卡末追加 `- **human_gate**：true`：`claim` 不输出它；`write-status --status "done -- commit abc"` 退出码 0 后，这张卡不在 `collect_done_ids` 里，拿它当 `release --task-id` 的依据被拒；
   - ready + false 的卡，卡末追加 `- **状态**：blocked-human`：`claim` 不输出它；
   - done + false 的卡，卡片段落里追加一行 `- **状态**：done`：不在 `collect_done_ids` 里，依赖它的下游卡不被领取；
   - done + false 的卡，附属文字里（`#### 历史说明：OLD-1` 之后）有 `- **状态**：done`、`- **depends_on**：A`、`- **auto_release**：true`：在 `collect_done_ids` 里，依赖它的下游卡可被领取，`release --task-id` 以它为依据退出码 0，`dry-run` 的新小节列出它和三个字段名，`claim` 的 stderr 有那行 `WARN tail_field_lines`；
   - done + false 的卡，附属文字里有 `- **human_gate**：true`：不在 `collect_done_ids` 里，`release` 被拒；
   - 状态行本身写在段落之后的卡：状态 unknown、`issues == ("stray_field_line",)`，`dry-run` 的 `## Metadata-invalid cards` 列出它。
5. **写法的变体**（每种都要 `stray_field_line`），两个位置各测一遍——(a) ready 卡、一行段落之后；(b) **开头列表之内**，插在状态行与字段行之间：缩进两个空格、缩进一个制表符、星号做列表标记、加号做列表标记、标记后不留空格（`-**depends_on**：X`）、数字编号（`1. ` 与 `1) `）、没加粗（`- depends_on：X`）、没有分隔符（`- **depends_on** X`）、只有字段名（`- **depends_on**`）、字段名后带括号说明（`- **状态**（历史）：done`）。位置 (b) 里注意：星号、加号、不留空格、数字编号这几种在开头列表里不是 `- ` 列表项，它们会终止开头列表，其后的规范字段行也成了字段样子的行——断言卡不可领取即可，字段值是什么不要求。正向对照：开头列表里的规范字段行（`- **状态**：ready`、`- **human_gate**：false`、`- **depends_on**：D`、`- **auto_release**：true`，含字段名大小写混写与冒号前带空白的写法）永远不会被当成字段样子的行。
6. **不该被当成字段样子的行**（同一位置插入后 `issues == ()`、`tail_field_lines == ()`，卡照常可领取）：`- **状态机**设计：…`、`- **status_code**：x`、`- **状态说明**：…`、`- **human_gate**字段必须显式`、引用行 `> - **状态**：done`、表格行 `| - **状态** | done |`、句子 `说明：把 **human_gate** 改成 true`、`- 把 human_gate 改成 true`。参数化。
7. **归属与检查范围的终点**：
   - 卡 A（done）的 `####` 之后有 `- **状态**：done`，紧跟卡 B（ready + false，字段干净）→ A 的 `tail_field_lines == ("status",)`、B 的 `issues == ()`、B 可被领取；`Task.body` 不含 `####` 之后的内容，也不含 `---` 之后的内容（钉住卡片段落的两个终止符）。
   - 检查范围到下一张卡的标题行为止，中间的这些行都不是终点——每个变体各一条用例，ready 卡 T 的字段之后依次是这些行、然后一行 `- **depends_on**：X`，断言 T 带 `stray_field_line`：`#### 备注`；`---`；`---` 之后一行 `## A. 章节`；一个顶格围栏，围栏里一行 `## 示例`、一行 `### 备注`、一行 `### : 示例`，围栏之后才是那行 `depends_on`（T 仍是 ready + false，没有被截断）；紧挨着的下一张是真卡 `### U: 任务` 时，U 的字段干净、`depends_on` 那行算在 T 的附属文字里。
   - 最后一张卡之后到文件末尾的内容（例如 `---` 与 `## 说明`）也算最后一张卡的附属文字。

**A 的自检变异**（真实施加，回报哪条用例变红）：
- `_is_block_opener`：从元组里去掉 ```` "```" ````；去掉 `"~~~"`；去掉 `"$$"`；`<` 分支只认字母（去掉 `!?/`）；`<` 分支只认 `!?/`（去掉字母）；去掉 `#` 那一行。
- `_card_header_lines`：删掉缩进分支里的块开头判断。
- `_STRAY_FIELD_RE`：五个字段名逐个删掉；`[-*+]` 改成 `[-]`；去掉数字编号那一段；两处 `\*{0,2}` 改成 `\*\*`；`(?:$|[\s：:,（(])` 改成 `(?:$|[：:,])`。
- 分类：位置一律当 `tail`；位置一律当 `section`；去掉 `name != "human_gate"`；把 `status_kind == "done"` 改成 `!= "done"`；把跳过条件改回“开头列表里的行一律跳过”（即去掉 `and any(rx.match(line) for rx in FIELD_RES)`，并把位置判断里的 `i in run_lines or` 一并去掉）。
- 检查范围的终点：改成“到下一行 1–3 级标题为止”（即用一个 `^#{1,3}(?=[ \t]|$)` 的多行正则从卡体末尾往后找），A3 第 7 条里 `## ` 与 `### 备注` 两个变体应变红。
- 报告：删掉 `claim` 的 WARN 行；删掉 `dry-run` 的小节。

## B（二级）release 翻转与 migrate 插行的行首锚定补用例

复审员的发现：把 `_flip_status_to_ready` 与 `_insert_human_gate` 定位正则里的 `^` 去掉，501 条仍全绿。补两条（放 `TestCardLocatingAnchors`）：

1. 任务池里有一张文档卡排在真卡之前，卡里是一个缩进的整卡示例（示例的 ID 与真卡相同，缩进的标题行如 `  ### CHILD: 示例`，示例的字段行顶格：`- **状态**：blocked-auto — 示例`、`- **auto_release**：true`、`- **depends_on**：BASE`）。BASE 是 done + false，真卡 CHILD 是 blocked-auto + `auto_release：true` + 依赖 BASE + false。`release --task-id BASE` 之后：真卡 CHILD 的状态行变成 `ready`，输出 `RELEASED CHILD -> ready`，文档卡里示例的那一行逐字节不变。
2. 同样把缩进的示例排在真卡 X（done、还没有字段行）之前：`migrate --apply` 把 `- **human_gate**：false` 插在真卡 X 的状态行之后，示例里没有插入。

自检变异：两个定位正则里的 `^` 各去掉一次，对应用例变红。

## C（三级）标题与定位正则里的空白不许跨行

复审员的发现：`###` 单独一行再写 `T: x`，或 `### T` 换行再写 `: x`，解析器把它当成卡 T（可领取），`write-status` 却报找不到状态行。把 `_SECTION_RE` 与三处定位正则（`_flip_status_to_ready`、`_insert_human_gate`、`cmd_write_status`）里标题部分的 `\s` 改成 `[ \t]`，并且**标题必须与 ID 同一行**（标题组用 `[^\n]+?`；这个正则带 DOTALL，`.` 是能跨行的）：

```python
r"^###[ \t]+([A-Za-z0-9][\w-]*)[ \t]*:[ \t]*([^\n]+?)\n(.*?)(?=\n###|\n---|\Z)"
r"(^###[ \t]+" + re.escape(task_id) + r"[ \t]*:[ \t]*[^\n]+?\n.*?)(?=\n###|\n---|\Z)"
```

（卡体那部分不动；冒号前允许空白的既有行为保留。主会话核对过真实任务池：346 张卡的 ID、标题、卡体逐项相同。）22:0x 更正：初稿只换了 `\s`，标题组仍能跨行，`### T:` 后换行再写标题时解析与写入不一致，所以加了“标题同一行”。

测试：三种不成卡的写法，后面都跟着规范的字段行——`###` 单独一行再写 `T: x`；`### T` 换行再写 `: x`；`### T:` 后面直接换行、下一行是 `标题`。断言 `parse_tasks` 里没有这张卡；`write-status` 报 `task T not found`、退出码 1、文件不变；`release --task-id T` 报 no such task；`migrate` 的表格里没有它。再加正向：`### T: x`、`### T : x`、`###\tT:\tx` 照常是卡。自检变异：四处标题与定位正则里的 `[ \t]` 各改回 `\s`、`[^\n]` 改回 `.`，对应用例变红。

## D（三级）原子写在任何一步失败都清理临时文件

现在 `_write_text_atomic` 只在替换失败时清理；写入或 fsync 失败会留下 `TASKS.md.tmp-auto009`，循环脚本的工作树检查会因此拒绝下一次启动。改成：

```python
tmp = path.parent / (path.name + ".tmp-auto009")
try:
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
except BaseException:
    try:
        tmp.unlink(missing_ok=True)
    except OSError:
        pass
    raise
```

docstring 改成如实说法（任何一步失败都清理；进程被强杀时的残留是已知残余）。测试（放 `TestAtomicWrite`）：让 `os.fsync` 抛 `OSError`；让写入抛磁盘满（打补丁让文件对象的 `write` 抛 `OSError(errno.ENOSPC, …)`）；写入过程中抛 `KeyboardInterrupt`。三种都断言：异常照常抛出、目标文件逐字节不变、目录里没有 `*.tmp-auto009`。自检变异：把清理挪回只包住 `os.replace`，对应用例变红。

## E（三级）循环脚本与原子写里没有用例的守卫（只加用例）

1. **两处档案追加的 `|| exit 1`**（`mark_done_and_release` 里往 `summary.md` 与 `DEVLOG.md` 追加的那两处）。复用场景 4（释放失败）的夹具，各加一条用例：让追加失败后，循环脚本以非零退出码停住，**没有** `docs: mark … done after auto run` 这个提交，也没有再领取下一张卡。让追加失败的做法自定（例如在 `git init` 之前给脚本副本里更早的那次 `summary.md` 创建改成建一个同名目录；或把追加目标指到一个建不了的路径），但被测的那一行守卫本身不能改。自检变异：各去掉一处 `|| exit 1`，对应用例变红。
2. **原子写的 flush**：给 `os.fsync` 打探针，在它被调用的那一刻从磁盘读临时文件，内容必须已经等于完整的新文本（不是空文件）。自检变异：删掉 `fh.flush()`，用例变红。
3. **制表符缩进的子项**：字段行之间夹一个制表符缩进的列表子项，之后的字段行照常识别（A3 第 2 条里已经有，这里确认它单独存在一条用例，或在那条里断言到位）。自检变异：`line[0] in (" ", "\t")` 改成只认空格，用例变红。

## F 行尾空白

`tests/test_auto009_human_gate.py` 第 169 行有一处行尾空白，去掉。改完对四个测试文件跑 `git diff --check` 的等价检查（未跟踪文件 `git diff --check` 不报，用 `grep -n ' $'` 自查），都不要再有行尾空白。

## 既有用例的预期变了怎么办

新规则会让一批既有用例的预期变化，例如“真字段在前、顶格围栏示例在后”的用例原来断言无诊断、可领取，现在示例行是字段样子的行 → `stray_field_line`、不可领取。处理原则：

- 改预期，不改意图：原来断言“示例不冒充字段”的，继续断言它不是字段（字段值没被示例改掉），再加上“被诊断为 `stray_field_line`”。
- 引用行里的示例（`> - **human_gate**：false`）不是字段样子的行，预期不变。
- `test_card_header_lines_indented_is_never_terminator_or_field`：缩进行仍然永远不会被当成字段；缩进的普通行不终止，块开头行终止（A3 第 1 条）。
- 不要删用例，不要把断言改成“in issues”这种放宽写法。
- 在回报里逐条列出改了预期的既有用例：名称、旧预期、新预期、原因。

## 测试与自检的跑法

四个测试文件各自单跑、再反序合跑一遍，都经 `scripts/isolated_pytest.sh`。自检变异在仓库外副本里做（`rsync` 时排除 `.git`、`.venv`、`node_modules`、`*.db*`、`.env*`、`logs`、`var`、`__pycache__`、`.pytest_cache`；在副本里用 `PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python scripts/isolated_pytest.sh …`），每个变异体先过 `ast.parse`，变异后的源码必须确实不同于原码，原样模式必须恰好出现一次；语法错误导致的失败不算变红。

真实任务池的只读核对（把 `docs/TASKS.md` 复制到 `/tmp` 后对副本跑，回报命令、退出码与关键行）：`claim` 输出的仍是 `UPSTREAM-1208-003|…`、退出码 0，stderr 多出一行 `WARN tail_field_lines`，列的是 F-001、HY-009、Q-001、KB-018、KB-020、FUND-007A（按卡在文档里的顺序；Q-001 是因为它的 `---` 与一个二级标题之后还有一段历史说明）；`dry-run` 的 `done ids` 仍是 314，`## Metadata-invalid cards` 是 `(none)`，新小节列出这六张卡；`migrate`（不带 `--apply`）末尾仍是 `346; write: 0; keep: 328; unresolved: 18`；任何一张卡都不带 `stray_field_line`。对不上就停下来回报，不要改任务池。

## 回报格式

第一行单独一个词：`DONE` 或 `PARTIAL`。然后：

1. 改了哪些文件、每个文件改了什么（按 A–F 对应）。
2. 测试：每个文件的命令、退出码、通过数；反序合跑的命令与结果；`bash -n scripts/auto_dev_loop.sh` 与空白自查的结果。
3. 改了预期的既有用例清单（名称、旧预期、新预期、原因）。
4. 自检变异表：变异、施加位置、哪条用例变红（贴失败的断言那一行）；没变红的如实写“存活”并说明你的判断。
5. 真实任务池只读核对的结果。
6. 你注意到的风险、没做的部分、与这份说明不一致的地方。
