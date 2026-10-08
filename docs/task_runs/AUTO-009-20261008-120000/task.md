# AUTO-009 运行档案 — 人工阻塞状态解析 fail-closed 补修

- **任务卡**：docs/TASKS.md `### AUTO-009: 人工阻塞状态解析 fail-closed 补修（P1）`
- **开始时间**：2026-10-08（用户授权一小时补修包第 1 项）
- **上游审计**：2026-10-02 项目审计 F10

## 根因

`scripts/task_dependency_resolver.py::_classify_status` 在状态含
"blocked"/"等待" 时，**完成词检查（✓/闭环/已由）先于人工标记检查**：
`blocked-human — NEEDS_HUMAN，等待人工确认闭环` 命中 "闭环" 被判
`done` → 进入 done_ids → 下游 `blocked-auto + auto_release=true` 子任务
绕过人工门禁被释放/领取。

## 修复（# [AUTO-009] explicit_blocked_status_precedence）

blocked 分支内优先级重排：

1. 人工阻塞标记（blocked-human/blocked_human/needs_human/need_human/
   人工/战略暂停/strategic/human）最优先 → `blocked_human`，绝不因
   说明词判 done；
2. 显式 blocked-auto 标记次之 → `blocked_auto`，说明词完成语不能让它
   提前算 done（只能按真实依赖释放）；
3. 无人工、无显式 blocked-auto 标记的 `blocked — 已由 X 闭环` 保留为
   历史完成写法兼容（既有用例 `test_done_via_closure_status` 钉死）。

## 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 71 passed（54 项既有 + 9 项新增；5 项 ShellIntegration 夹具缺 guard 为记录在案的预存问题，与本任务无关，未触碰真实脚本环境） | 0 |
| `task_dependency_resolver.py dry-run --tasks-file docs/TASKS.md`（修复前后各一次 + 重复两次） | 解析聚合不变（done 307/324，零误伤）；输出逐字节一致（幂等） | 0 |
| `git diff --check` | 干净 | 0 |

## 新增回归（TestExplicitBlockedStatusPrecedence，9 项）

1. F10 原样复现：父 blocked_human、不进 done_ids
2. F10 下游不可领取（pick_next 为 None）
3. release 命令对人工阻塞父任务不释放子任务（tmp 文件断言）
4. blocked-auto 描述带完成词 → 仍 blocked_auto、不可领取
5. 真实前置 done 后该 blocked-auto 才被释放（tmp 文件 RELEASED 断言）
6. 标题完成词（已闭环 ✓）vs 显式 blocked-human → 阻塞获胜
7. 正常 done 父任务 + blocked-auto 子任务既有放行不变（pick + release）
8. 历史完成写法兼容明确用例（无人工标记仍 done）
9. 重复解析幂等

## 边界说明

- 3 个 ShellIntegration 夹具缺 guard 失败为预存问题（5651e14 引入
  guard 未更新 fixture），任务卡明确不得掩盖也不得据此改真实脚本环境。
- 只改 resolver 与测试文件，未触碰其它任务状态、自动开发脚本超时/
  模型配置、真实调度配置。

## Review 状态

待独立复审（GLM-5.3，按用户指定工作流）。PASS 前不标 done、不进入
SCORE-005A。

## 修复轮 2（2026-10-08，对应 GLM-5.3 独立复审）

### 复审结论

FAIL——6 条确认发现（1×P1 + 2×P2 + 3×P3），全部经独立确认员复现。

### 发现 → 修复对照

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P1 | 历史兼容分支 `"✓"/"闭环"/"已由"` 独立 OR——进行时写法 `等待 X 闭环`（如 `blocked — 等待 SCORE-005A 闭环`）被判 done，端到端可提前释放下游（rc=0 改写文件）；距真实池在用写法仅一个同义词距离 | 兼容收窄为被动完成式 `"已由"`：`blocked — 等待 X 闭环` 等全部落 blocked_auto；`blocked — 已由 X 闭环` 保留 done（既有用例钉死） |
| 2 | P2 | 主动前缀正则先于 blocked 分支：`ready — blocked-human，等待孟确认` 判 ready 可被 claim 直接领取（fail-open，端到端复现；需人工手写矛盾状态、真实池无实例） | ready 前缀后置人工标记检查（blocked-human/needs_human/等待人工/人工确认/人工门禁/strategic/human）→ blocked_human；done 前缀不做覆盖（真实池存在 `done — …NEEDS_HUMAN…` 合法完成写法） |
| 3 | P2 | `release --task-id` 无条件 done_ids.add：传入 blocked-human 任务 ID 即翻转其 auto_release 下游（预存自 AUTO-007 初版，无自动可达路径，既有用例钉死"刚领取状态行未重写"信任场景） | 目标任务解析分类为 blocked_human/blocked_auto → 拒绝作为释放依据并 exit 1（fail-stop）；in_progress/done/unknown/不存在保持既有信任语义；既有"状态行未重写"用例不受影响 |
| 4 | P3 | 实现提交漏 DEVLOG 补记（AGENTS.md 代码修改后规则） | 本轮补记（轮 1 + 轮 2 一并入档，独立 docs 提交） |
| 5 | P3 | 与 #3 同根因的既有滥用面记录 | 已由 #3 修复覆盖 |
| 6 | P3 | 否定语境"无需人工"误命中 blocked_human（fail-closed 方向、真实池 0 命中）；纯英文/全角写法落 unknown（方向安全） | 接受为文档化权衡：均为保守方向、unknown 不可领取不可释放、真实池零命中，不值得为边角写法加复杂度 |

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 80 passed（新增 9 项轮 2 回归；累计轮 1+2 新增 18 项） | 0 |
| 真实池 dry-run 新旧分类对比（git show 17f4c62^ 旧版 vs 当前） | 分类翻转 NONE；done 307/307 不变；两次运行逐字节一致（幂等） | 0 |
| `git diff --check` | 干净 | 0 |

## 修复轮 3（2026-10-08，对应 GLM-5.3 轮 2 复审）

### 复审结论

FAIL——7 条确认发现（1×P1 + 3×P2 + 3×P3），全部经独立确认员复现。
核心教训：词表匹配自由文本判定 done 本质是打地鼠，三轮复审每轮都能
构造新措辞绕过。

### 结构化重构（替代词表补丁）

| # | 级别 | 发现 | 修复 |
|---|---|---|---|
| 1 | P1 | "已由" 收窄仍是裸子串：`blocked — 已由 SCORE-005A 跟进中，等待闭环`（移交/进行时措辞）判 done，下游可领取 | **整体移除自由文本→done**：done 只由显式 `done` 前缀产生；blocked 分支完成词兼容删除（含"已由"被动式）；`collect_done_ids` 移除标题/状态自由文本兜底，只认 status_kind==done |
| 2 | P2 | ready 前缀人工标记词表缺裸"人工"：`ready — 等待孟人工复核`/`移交人工处理` 等仍判 ready 可领取 | ready 分支重构：显式机器标记 → blocked_human；其余阻塞/等待/人工/战略/待确认/待复核软性词 → **unknown**（矛盾元数据 fail-closed，不可领取不可作释放依据）；纯完成语说明不影响 ready（轮 1 原始用例保留） |
| 3 | P2 | release REFUSE 是黑名单：纯英文人工阻塞（unknown 分类）作 --task-id 仍可翻转下游；证伪轮 2"unknown 方向安全"权衡（仅对 claim 面） | release 信任层**黑名单改白名单**：仅 in_progress（刚领取）/done/ready（legacy）可作释放依据；blocked_human/blocked_auto/proposed/unknown/不存在一律 REFUSE exit 1（幽灵 ID 同时落实 "Never treat a missing dependency as PASS"） |
| 4 | P2 | proposed/幽灵 ID 作 --task-id 被信任（release 路径无 missing-dep 校验） | 同 #3 白名单覆盖 |
| 5 | P3 | ready 词表缺裸"人工"（与 #2 同面） | 同 #2 覆盖 |
| 6 | P3 | 标题含"等待人工确认"而状态行干净 ready 仍可领取（分类只吃状态行） | 接受为设计取舍：状态行是领取判定真源（TASKS.md 状态规则约定），真实池零命中；扫描标题会误伤"无需人工"类标题 |
| 7 | P3 | 全角/纯英文写法落 unknown 后被 release 信任 | 同 #3 白名单覆盖（unknown 拒绝） |

### 行为变化说明（供复审核可）

- **移除完成词兼容是破坏性变更**：无 done 前缀的"闭环/已由 X 闭环"状态
  不再算 done（→ blocked_auto/unknown）。真实池实测零翻转（含闭环/已由
  的状态行全部 done 开头；4 个空状态 unknown 任务本就不在 done_ids），
  done 307/307 不变、picker 输出一致（SCORE-005A）、幂等。
- 未来若确有"无前缀历史完成写法"需要认账，必须人工把状态行改为显式
  `done` 前缀——这是有意的 fail-closed 代价。

### 测试结果

| 命令 | 结果 | 退出码 |
|---|---|---:|
| `pytest tests/test_auto007_dependency_aware_claim.py -q -k 'not TestShellIntegration'` | 90 passed（更新 7 项旧兼容钉死用例为 fail-closed 契约 + 新增 7 项轮 3 回归；三轮累计新增 25 项） | 0 |
| `pytest ... -k 'TestShellIntegration'` | 3 failed/2 passed——预存夹具缺 guard，与本任务无关且未触碰 | — |
| 真实池新旧分类对比（1e0ff1b vs 本轮） | 翻转 NONE；done 307/307；pick_next 一致；幂等 | 0 |
| `git diff --check` | 干净 | 0 |

## 修复轮 3 复审结论（2026-10-08，GLM-5.3）

FAIL——10 条确认发现（1×P1 + 4×P2 + 5×P3），全部经独立确认员复现。
门禁 90 passed。按项目规则（P1/P2 correctness finding → 立即停止）与
用户一小时预算约定，标记 **NEEDS_HUMAN**，SCORE-005A 未领取。

### 阻断级发现（全部独立确认）

1. [P1] ready 前缀软词表仍可绕过："等孟复核"/"paused pending confirm"/
   "搁置"/"暂停"/"待定" 等矛盾措辞判 ready，claim 端到端直接领取——
   距轮 1 拦截的措辞仅一字之差。
2. [P2] blocked 分支人工词表不含决策人名与英文等待词："等孟拍板"/
   "awaiting Meng" 判 blocked_auto 可领取；真实池先例 B-002-R1 的唯一
   保护是 NEEDS_HUMAN 子串本身。
3. [P2] done/in_progress 前缀忽略其后矛盾说明（与 ready 分支不对称）：
   "done — 等待孟复核后才能释放下游" 判 done → release + claim 全链
   放行；但收紧会翻转真实池 7 条 "done — …人工…" 合法完成行——需要
   孟裁决（方案 A/B/C 见任务卡状态）。
4. [P2] cmd_release 不执行 claim 的 missing-dep/cycle 一致性门禁：
   claim 因幽灵依赖 fail-stop 的 ready 目标仍被接受为释放依据并翻转
   下游。
5. [P2] 与 #1 同面的词表残留（复审员独立评级 P2，与 P1 条目合并看）。

### 非阻断（P3×5）

suggest_next_tasks 口径漂移（真实池 312 vs 307，AUTO-009 自己被 suggest
误计入 done）、ready 未开工形态可作 release 依据（legacy 文档化信任）、
done+人工说明组合边界（前缀唯一真源的设计推论，真实池 7 条均为真
done）、done+CJK 连写解析怪癖（fail-closed 方向）。

### 三轮累计状态

- 提交：17f4c62（轮 1）→ 1e0ff1b（轮 2）→ d787bf4（轮 3），全部保留。
- 测试：54 → 80 → 90 passed（三轮累计新增 36 项回归）。
- 真实池全程零误伤：done 307 稳定、分类零翻转、picker 输出一致、幂等。
- 未 push；SCORE-005B~D 与人工门禁未动；SCORE-005A 修复轮 6 未领取。
