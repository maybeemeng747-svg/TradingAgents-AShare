# UPSTREAM-1208-004 运行档案

- **任务**：辩论历史重复注入与评级解析边界（P2）
- **开工**：2026-12-15 21:56。孟 2026-12-08 转达交接材料立卡；2026-12-15 18:4x 说“好了，那你开始做吧”，UPSTREAM-1215-002 入库并重启之后按队列领到这张卡。
- **允许修改**（按卡，领卡后更正）：`tradingagents/agents/utils/debate_utils.py`、`tradingagents/graph/signal_processing.py`、`tradingagents/agents/researchers/bull_researcher.py` 与 `bear_researcher.py`（各只限传给模板的 `history` 一处与 import）、新增 `tests/test_upstream_1208_004_debate_and_rating_parsing.py`、本运行档案、`docs/TASKS.md`、`docs/DEVLOG.md`。
- **禁止修改**：`tradingagents/prompts/`（需走审批）、强动作门禁与评分逻辑、生产数据库。
- **验收命令**：见任务卡“验收方式”（14 个文件）。

## 1. 开工前核对（21:56）

- HEAD `fd6231f`，与 `myfork` 同步；工作树只有两个孟其它会话留下的未跟踪文件 `docs/reviews/session-archive-20261207-*.md`，不碰。UPSTREAM-1215-002 已于 21:50 入库，后端与调度器 21:53 已重启。
- 孟是否在用 TA：后端访问日志停在 21:53 的验活请求，没有分析在跑。孟当天特批、没有 14:00–18:00 的限制。
- `claim` → `UPSTREAM-1208-004`（P2，解析器顺序里的第一张）；`write-status` 写成 in_progress。`protected` 快照：`protected-before-worker.txt`；`git status --short`：`status-before-worker.txt`。

## 2. 读代码看到的事实（21:58 至 22:05）

1. **重复注入**：`update_debate_state_with_payload`（`debate_utils.py`）把最新发言 `"{speaker_label}: {cleaned_response}"` 追加进 `history`（`_append_history`，换行拼接），同一段写进 `current_response`。多头节点（`bull_researcher.py`）把两者都传给模板，模板里是 `辩论历史:{history}` 与 `上轮空头观点:{current_response}`；空头节点同理。配置缺 `prompt_language` 时走英文模板，同样是两个占位符。
2. **评级解析**：`_extract_decision_keyword` 在 `has_position=False` 时一律先返回 HOLD（空仓不靠关键词入场），关键词分类只在 `has_position` 为 None 或 True 时走到。走到的情形下：`最终评级：买入`、`强烈买入`、`评级：强烈卖出`、`**买入**` 都是 UNKNOWN；`建议：**Sell**-off` 是 SELL、`**Buy**back` 是 BUY、`SELL*condition` 是 SELL；单独一行 `清仓` 本来就是 SELL。
3. `_extract_decision_keyword` 的标签列表有三处（研究方向、旧版显式覆盖、关键词兜底），卡上点名的是关键词兜底那一处（L974–981）；本卡只改这一处。
4. 上游参考（simonlin1212/TradingAgents-astock 的 `tradingagents/agents/utils/rating.py`，GitHub 上只读查看）：右边界写成 `(?!\*{0,2}词字符)`，星号放在前瞻内部；先消耗星号再判断会回溯，`**Sell**-off` 仍会判成 SELL。

## 3. 方案与取舍

- 历史去重落在代码侧的一个小函数，两个研究员节点调用；不改提示词模板，不改 `history` 在状态里的内容（研究总监、`bull_history` 等照旧读完整的）。
- 评级解析四处改动都是收紧或补齐：英文边界更严（`**Buy**back`、`SELL*condition` 不再是动作词），中文标签与评级短语补齐。标签的值优先于前文里的动作词——`前期建议卖出止盈。最终评级：买入` 由 SELL 变 BUY，`可逢低买入。最终评级：持有` 由 BUY 变 HOLD，与 `最终建议` 的既有优先级一致。
- 没有做的：风险辩论那一侧有没有同样的重复注入没有查；另外两处标签列表没有加评级（研究方向读的是方向词，旧版显式覆盖只认裁决与建议）。

## 4. 主会话在仓库外副本上的预先验证（22:05 至 22:15，派实现工之前）

副本 `/tmp/ta-proto004` 开头的临时目录（HEAD `fd6231f` 的工作树加 `proto/patch_proto.py.txt`）。详细记录在 `proto/verification.txt`，要点：

- 边界表 38 条：17 条变了、21 条不变，全部符合预期。
- 卡的门禁 14 个文件 816 passed、2 条既有失败；相关 18 个测试文件改动前后失败集合相同（8 条既有失败）。
- 变异 12 个全部变红，含“先消耗星号再前瞻”的错误修法。
- 中途出的错两处：rf-string 里的大括号被当成格式占位符，英文边界整个失效（边界表抓到）；仓库外的探针默认读到 venv 里 editable 安装的仓库代码（探针改成把副本路径放到 `sys.path` 最前）。

## 5. 实现工 r1 与主会话核验（22:15 至 22:22）

- 派发前（22:15）：HEAD `fd6231f`、暂存区为空；`protected` 与开工快照逐行一致。派发说明 `worker-brief-r1.md`：五次复制，目标内容与指纹来自 `round1/`。
- 实现工 22:18 返回“通过”：五个文件的指纹与 `round1/target-sha256.txt` 一致，卡的门禁 `2 failed, 816 passed`（退出码 1，两条是预告的既有失败），`git diff --check` 无输出，`docs/` 之外只有五个路径。它读 diff 与派发说明第二节逐项对得上，另指出说明里门禁类用例的计数写成“4 条”，实际是 5 个测试函数、7 条实例，总数 70 条不变——派发说明的笔误，记在这里。
- 主会话核验：HEAD 仍是 `fd6231f`，暂存区为空；`git status --short` 与开工相比只多出五个路径、`docs/DEVLOG.md`、`docs/TASKS.md` 与本档案目录（`status-after-worker-r1.txt`）；五个文件按 `round1/target-sha256.txt` 重算指纹一致；`protected` 与开工快照逐行一致（`protected-after-worker-r1.txt`）；工作树里重跑卡的门禁 14 个文件 `2 failed, 816 passed`，跑前跑后 `protected` 一致；五个文件 `py_compile` 通过；`git diff --check` 无输出；`git diff --stat HEAD`：四个源文件 38 行新增、4 行删除。
- DEVLOG 条目在派复审之前先写入（复审结论的两处留了占位）。
- 范围指纹（复审前）：`scope-before-review-r1.txt`，五个路径，摘要见文件末行。

## 6. 第 1 轮独立复审 FAIL 与收窄（23:03 至 23:15）

- 复审员 22:25 至 22:56，报告 `docs/reviews/UPSTREAM-1208-004-20261215-r1-independent-review.md`，解析器判定 FAIL（P0=0、P1=1、P2=4、P3=4）。主会话复核：复审期间 `scope --against` 退出码 0，`protected` 与 `git status` 同派发前快照逐行相同。
- 发现的要点与主会话的复核：
  - P1：只有星号的前缀按句首处理，让收尾星号绕过了名词短语保护——在带第 1 轮改动的工作树上 `**卖出**压力较大` 是 SELL、`**买入**信号尚未出现` 是 BUY。属实。
  - P2 四条：“评级”作语境词把评级下调的叙述句读成动作（`评级由买入下调至中性` 由 HOLD 变 BUY）；“强烈买入”“强烈卖出”作复合动作，否定句与新闻口吻都判成动作；新标签取第一处“评级：”；标签优先级与新词只加在决策路径，三层语义没有同步。在主会话的工作树上逐条复现，属实。
  - P3 四条：风险辩论一侧有同样的重复注入；任务卡领卡后扩大了允许修改；表自检与节点用例的断言不足；评级解析在真实数据上没有可观察的收益——`tradingagents/prompts/` 里没有“评级”“强烈买入”“强烈卖出”（主会话 grep 确认），`delta_log` 下 46 份文件里含这些写法的 0 份（主会话只读扫描确认；按 find 计数多算了一个隐藏文件，可见的是 45 份，见第 8 节）；卡上“清仓原先返回 UNKNOWN”与事实不符。
- 处置（规则允许两轮修复，这是第一轮）：把评级解析那一半收掉，只留没有误判风险的两处——辩论历史去重与英文动作词边界（只减少匹配）。这是把卡上写的范围缩小，卡上已写明提交时要孟知情；孟要是仍要认“最终评级：买入”这类语句，另立卡连同三层语义那条路径一起做，并排除第三方评级的口吻。风险辩论一侧的重复注入入库后另立 proposed 卡。
- 返工内容：`signal_processing.py` 相对 HEAD 只剩英文边界那一行与注释；`debate_utils.py` 与两个研究员节点与第 1 轮相同；测试文件重写为 109 条（边界表 71 行：3 行变了、68 行不变，复审员的反例都在表里；表自检只认三条英文行变了；变了的三行三层语义与决策一致；节点返回完整历史、英文模板各补用例）。
- 主会话在仓库外副本上的验证（`proto/verification-r2.txt`）：新文件 109 条全过；卡的门禁 14 个文件 855 passed、2 条既有失败；相关 18 个文件 845 passed、8 条既有失败；13 个变异全部变红，其中 M03 到 M07 是把复审员否掉的改动加回去，每一个都让反例变红。

## 7. 实现工 r2 与主会话核验（23:13 至 23:16）

- 派发前（23:12）：HEAD `fd6231f`、暂存区为空；`protected` 与第 1 轮实现工之后逐行一致；`git status --short` 比那时只多出第 1 轮的复审报告。快照 `protected-before-worker-r2.txt`、`status-before-worker-r2.txt`。派发说明 `worker-brief-r2.md`：两次复制，续用第 1 轮的那个实现工。
- 实现工 23:15 返回 PASS：五个文件的指纹与 `round2/target-sha256.txt` 一致（三个与第 1 轮相同），卡的门禁 `2 failed, 855 passed`（退出码 1，两条是预告的既有失败），`git diff --check` 无输出，`docs/` 之外仍是五个路径；它读了 diff，`signal_processing.py` 相对 HEAD 只剩英文边界那一行与四行注释，测试文件 109 条逐项对得上。
- 主会话核验：HEAD 仍是 `fd6231f`，暂存区为空；`git status --short` 与派发前逐行一致（`status-after-worker-r2.txt`）；五个文件按 `round2/target-sha256.txt` 重算指纹一致；`protected` 与派发前逐行一致（`protected-after-worker-r2.txt`）；工作树里重跑卡的门禁 14 个文件 `2 failed, 855 passed`，跑前跑后 `protected` 一致；五个文件 `py_compile` 通过；`git diff --check` 无输出；`git diff --stat HEAD`：四个源文件 32 行新增、3 行删除。
- 范围指纹（复审前）：`scope-before-review-r2.txt`，五个路径，摘要见文件末行。DEVLOG 条目已按收窄后的内容重写（复审结论的两处仍是占位）。

## 8. 第 2 轮独立复审 FAIL 与返工（23:42 至 00:15）

- 复审员 23:17 至 23:42，报告 `docs/reviews/UPSTREAM-1208-004-20261215-r2-independent-review.md`，解析器判定 FAIL（P0=0、P1=0、P2=1、P3=3）。主会话复核：复审期间 `scope --against` 退出码 0（摘要 `70a18311…` 不变），`protected` 与 `git status` 同派发前快照逐行相同。
- 发现的要点与主会话的复核：
  - P2：英文边界收得过紧——`建议：**SELL**-退出` 由 SELL 变 UNKNOWN，三层语义仍是偏空/REDUCE/SELL；`**BUY**-限价`、`最终建议：**BUY**-分批` 同理；取舍没有用例钉住。主会话用同一份探针跑改动前、r2、r3 三棵树复现，属实（`proto/rating-before-r3.txt`、`proto/rating-r2.txt`、`proto/rating-after-r3.txt`）。
  - P3 三条：空头节点缺“返回完整历史”的断言（复审员的 M12b 全绿）；表里两行既有的错读或矛盾没有标明；卡与 DEVLOG 的 46 份与磁盘的 45 份对不上。属实。份数的差异查清：`find` 计数多算了一个隐藏文件 `delta_log/.json`（stock_code 为空，2026-05-13 生成，3936 字节）；`delta_check.py` 按 stock_code 拼路径取文件、不列目录，这条孤儿记录不进别的股票的核对。不删除，待孟定。
- 处置（第 2 轮修复，规则内的最后一轮；再 FAIL 即 `NEEDS_HUMAN`）：英文边界换成复审员在副本上验证过的形状 `(?!\*{0,2}(?:[A-Z0-9_]|-[A-Z0-9]))(?!-)`；范围不变（仍在“英文动作词的右边界”之内）。代价如实入表：`最终建议：不建议**BUY**-limit` 由 HOLD 变 UNKNOWN（与 `**Sell**-off` 靠规则分不开），作为第 4 行变了的行。用例补到 144 条，验证记录 `proto/verification-r3.txt`（主会话的自述）：卡的门禁 `2 failed, 890 passed`，相关 20 个文件改动前后失败集合相同，26 个变异 24 个变红。
- 派发前（00:08）：HEAD `fd6231f`、暂存区为空。`protected` 与第 2 轮实现工之后相比只有 `tradingagents.db-wal` 一行不同（大小不变，修改时间 00:06:58）。只读归因：后端访问日志 `/tmp/tradingagents-backend.log` 在 00:06 前后有一串 `POST /v1/portfolio/imports/dry-run` 与两次 `POST /v1/portfolio/imports`（200），更早还有一次 000811.SZ 的分析启动过（宏观、主力分析师 START）；写入来自线上后端正在服务的请求，不是本会话（本会话这一段的测试都在仓库外副本里跑，副本不带数据库文件）。00:10 复查：后端进程只有监听套接字、没有已建立的连接，CPU 0%。新的基线 `protected-before-worker-r3.txt`、`status-before-worker-r3.txt`。派发说明 `worker-brief-r3.md`：两次复制，续用同一个实现工。派复审员之前再确认一次后端是否空闲（后端的分析与子代理走同一个额度池）。

## 9. 实现工 r3 与主会话核验（00:12 至 00:20）

- 实现工 00:15 返回 PASS：五个文件的指纹与 `round3/target-sha256.txt` 一致（三个与前两轮相同），卡的门禁 `2 failed, 890 passed in 41.44s`（退出码 1，两条是预告的既有失败），`git diff --check` 无输出，`docs/` 之外仍是五个路径；它读了 diff，源文件与测试文件的逐类计数（81+5+4+8+7+17+8+6+8 = 144）与派发说明对得上，没有对不上的地方。
- 主会话核验（00:15 至 00:16）：HEAD 仍是 `fd6231f`，暂存区为空；`git status --short` 与派发前逐行一致（`status-before-worker-r3.txt`）；五个文件按 `round3/target-sha256.txt` 重算指纹一致；`protected` 与派发前逐行一致（`protected-after-worker-r3.txt`，生产库 WAL 这一轮没有再变）；五个文件 `py_compile` 通过；`git diff --check` 无输出；工作树里重跑卡的门禁 14 个文件 `2 failed, 890 passed in 32.38s`，跑前跑后 `protected` 一致；`git diff --stat HEAD`：四个源文件 34 行新增、3 行删除（新测试文件未跟踪，不计在内）。跑门禁前确认后端进程没有已建立的连接。
- 范围指纹（复审前）：`scope-before-review-r3.txt`，五个路径，摘要见文件末行。DEVLOG 条目已按第 2 轮返工后的内容更新（复审结论的两处仍是占位）。派发说明 `reviewer-brief-r3.md`，续用同一个复审员；这是规则允许的最后一轮复审，再判 FAIL 就停下标 `NEEDS_HUMAN`。

## 10. 第 3 轮独立复审 FAIL，停止为 NEEDS_HUMAN（01:15 至 01:40）

- 复审员 2026-12-16 00:30 前后至约 01:20，报告 `docs/reviews/UPSTREAM-1208-004-20261216-r3-independent-review.md`，解析器判定 FAIL（P0=0、P1=0、P2=1、P3=1）。主会话复核：复审期间 `scope --against scope-before-review-r3.txt` 退出码 0（摘要 `8f7382b7…` 不变），`protected` 与 `git status` 同派发前快照逐行一致（复审报告末尾说 `git status` 从 11 项变成 12 项、没查清是哪一项；主会话的快照显示复审前后都是 12 项，没有新增）。
- 发现与主会话的复核：
  - P2：新前瞻把“收尾星号后面是 ASCII 字母或数字”一律当成更长的英文词；以数字开头的说明（`**SELL**-5%止损`、`**BUY**2成仓`）和以英文字母开头的中文说明（`**SELL**-ATR止损`）其实是真实动作词后面的说明文字，相对改动前由读出变成读不出。属实——第 2 轮的探针只试了连字符后面是汉字的句子，主会话没有想到以数字或字母开头的说明，逐字符对照的判据也把这一类写成了“应当去掉”。复审员在副本上验证过一个修法（数字不算词的一部分；连字符分支只去掉“ASCII 这一段后面不是汉字”的）。
  - P3：`**BUY**-limit` 这一类被接受为取舍，但卡上没写它的后果。属实，已写进卡的复审记录。
- 处置：规则第 55 行——两轮修复名额用完仍不通过，停止为 `NEEDS_HUMAN`。卡的状态经 `write-status` 写成 `blocked-human — NEEDS_HUMAN…`，`human_gate` 随之是 `true`（先在临时副本上试跑，只改这两行）；按先例（UPSTREAM-1208-002、AUTO-009）只入库文档，候选改动留在工作树未暂存未提交。不 push（孟 12-15 的 push 授权按当天执行）。不领下一张卡，队列停在 `UPSTREAM-1215-003` 之前。
- 给孟的三个选项：(A) 授权再修一轮——按复审员验证过的形状改前瞻（一处正则）、补表与逐字符对照的判据，再派第 4 轮复审；(B) 把英文边界拆出去另立卡，这张卡只留历史去重（三轮都核实成立），仍要再派一轮复审确认缩小后的 diff；(C) 其它。
- 顺带立了两张 proposed 卡：`UPSTREAM-1216-001`（风险辩论一侧的重复注入）、`UPSTREAM-1216-002`（决策关键词路径的三条已知弱点）；批次表里 003、004 两行的状态对齐（003 早已入库，表里还写着 ready）。
- 收尾：候选改动的三份完整副本留在 `round1/`、`round2/`、`round3/`（代码没有入库，这里是候选内容的留存）；仓库外的副本与 `/tmp/ta-stage/u004/` 在文档入库后删除，脚本与输出已存进 `proto/`。

## 11. 孟特批第 3 轮修复（12-16 19:12 至 19:40）

- 授权原话（主会话聊天，19:12 看到）：“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”按规则第 55 行，两轮修复名额已经用完，这一轮是孟特批的，只批一轮；被豁免的只是轮数上限，第 3 轮复审的 FAIL 结论不改判，P2 与 P3 都要修。同时孟让连续领卡到 2026-12-17 09:00（主会话看到消息时本机时间是 12-16 19:12，“明天早上 9 点”按 12-17 09:00 理解；全部在每天 14:00 至 18:00 之外）。push 没有提到，继续只做本地提交。
- 解除门禁：`human_gate` 按孟的明确授权由主会话手改回 `false`，再经 `write-status` 把状态写成 `in_progress — 2026-12-16 19:15 孟特批第 3 轮修复（原话见复审记录），主会话续做`（先在临时副本上试跑，只改状态行；解析器 dry-run 无诊断）。
- 文档提交 `cd92cc3`（01:2x，只含卡的状态、三份复审报告、运行档案、DEVLOG、两张 proposed 卡、批次表两行）留在本地，没有 push。
- 派发前（19:28）：HEAD `cd92cc3`、暂存区为空。`protected` 与第 3 轮复审后相比只有 `tradeflow.db` 一行不同（4087808 → 4091904 字节，修改时间 2026-12-16 16:21:56）。只读归因：后端访问日志 `/tmp/tradingagents-backend.log` 的修改时间也是 16:21，最后一条是 `POST /v1/tradeflow/discovery`（200），白天还有 `POST /v1/tradeflow/observe/run`、`POST /v1/tradeflow/review/generate`；是线上后端服务网页请求的正常写入，不是本会话（本会话 01:23 至 19:12 没有操作，恢复后的所有测试都在不带数据库文件的仓库外副本里跑）。新基线 `protected-before-worker-r4.txt`。
- 重建副本：`/tmp/ta-proto004.ZPyCdh`（rsync；五个文件的指纹与 `round3/target-sha256.txt` 一致）；上一轮的副本与暂存目录在 01:4x 已删除。
- 返工内容与主会话的验证见 `proto/verification-r4.txt`。目标在 `round4/`，指纹 `round4/target-sha256.txt`。派发说明 `worker-brief-r4.md`：两次复制，续用同一个实现工。主会话中途出的错两处（rf-string 的转义、测试判据的回溯）都被探针或用例抓到，也记在那份验证记录里。

## 12. 实现工 r4 与主会话核验（12-16 19:30 至 19:40）

- 实现工 19:33 返回 PASS：五个文件的指纹与 `round4/target-sha256.txt` 一致（三个与前几轮相同），卡的门禁 `2 failed, 941 passed in 19.26s`（退出码 1，两条是预告的既有失败），`git diff --check` 无输出，`docs/` 之外仍是五个路径；它读了 diff，源文件与测试文件的逐类计数（100+5+8+22+7+23+16+6+8 = 195）与派发说明对得上，没有对不上的地方。
- 主会话核验（19:33 至 19:35）：HEAD 仍是 `cd92cc3`，暂存区为空；`git status --short` 与派发前相比只多出主会话自己在快照之后写的 `reviewer-brief-r4.md`；五个文件按 `round4/target-sha256.txt` 重算指纹一致；五个文件 `py_compile` 通过；`git diff --check` 无输出；工作树里重跑卡的门禁 14 个文件 `2 failed, 941 passed in 26.50s`，跑前跑后 `protected` 一致，`TA_PYTEST_PROD_DB_GUARD` 命中 0 次；`git diff --stat HEAD -- tradingagents`：四个源文件 36 行新增、3 行删除。跑门禁前确认后端进程没有已建立的连接。
- 受保护文件：`protected-after-worker-r4.txt` 与派发前相比只有 `tradingagents.db-wal` 一行不同（大小不变，修改时间 19:31:31）。只读归因：后端访问日志 `/tmp/tradingagents-backend.log` 19:31 新增四行——两次 `POST /v1/portfolio/imports/dry-run`、一次 `POST /v1/portfolio/imports`（200）、一次 `GET /v1/portfolio/imports`；是线上后端服务持仓导入请求的写入，与 12-16 00:06 那次同类，不是实现工（隔离护栏命中 0 次，副本不带数据库文件）。新基线 `protected-after-worker-r4.txt`。
- 范围指纹（复审前）：`scope-before-review-r4.txt`，五个路径，摘要见文件末行。DEVLOG 条目已写（复审结论的两处仍是占位）。派发说明 `reviewer-brief-r4.md`，续用同一个复审员；孟只批了这一轮，再判 FAIL 就停下交孟。

## 13. 第 4 轮独立复审 PASS 与入库（12-16 20:26 至 20:50）

- 复审员 19:35 至 20:25，报告 `docs/reviews/UPSTREAM-1208-004-20261216-r4-independent-review.md`，第一行 PASS，解析器判定 PASS（P3=4）。主会话复核：复审期间 `scope --against scope-before-review-r4.txt` 退出码 0（摘要 `2a138d05…` 不变）；`git status --short` 与派发前相比只多出主会话自己写的五个档案文件。
- 受保护文件：`protected-after-review-r4.txt` 与实现工之后相比只有 `tradingagents.db-wal` 一行不同（大小不变，修改时间 20:00:08）。只读归因：后端访问日志 20:00 新增两行 `POST /v1/portfolio/imports/dry-run`（200），是线上网页操作的写入，不是复审员（它只在临时副本里跑，副本不带数据库文件）。
- 复审员独立重跑的要点：卡的门禁 `2 failed, 941 passed`；相关 20 个文件失败集合相同；截获模块真正编译出的正则确认就是声称的那一个；两轮枚举共 9547200 个串，相对改动前新增匹配 0、被去掉的全部落在写明的那一类里，另写了一个不用正则的判断函数与测试判据逐一对照，不一致 0；15 个代码变异全部变红。
- 四条 P3 与处置（都不改码——PASS 后不为建议级改码）：(1) 卡上取舍的两句说窄了，已把卡上的文字改准；按大小写区分另立卡评估。(2) 逐字符对照够不到“ASCII 串后面是汉字”那一支；另立卡补。(3) DEVLOG、派发说明与本档案验证记录里的数目写错（实际 11 个字符、15 种更长后缀）：DEVLOG 与验证记录已更正，两份派发说明保持发出时的原样。(4) 模型没给 `round_summary` 时兜底摘要让最新一条发言在下一轮提示词里仍出现两次（本卡之前就有的行为）；另立卡。新卡 `UPSTREAM-1216-003`（P3，proposed）。
- 入库：卡的状态经 `write-status` 写成 `done`（先在临时副本上试跑；解析器 dry-run 无诊断）；`round4/` 的两个整文件副本在入库前去掉，只留指纹与说明（内容与入库的源文件逐字节相同，可由 `round3/` 的副本加 `proto/patch_proto_r4.py.txt`、`proto/edit_test_r4.py.txt` 复现）；暂存五个代码文件、四份复审报告、本档案的新增与改动文件、DEVLOG、TASKS.md（本卡的块、批次表第 3、4 行、新立的 `UPSTREAM-1216-003`），`index --against` 与 `git diff --cached --check` 之后提交。不 push（孟没有提到 push）。提交号与 `release` 的结果记在下一节。

## 14. 入库记录（12-16 20:50）

- 提交 `13a212c`（本地，未 push；连同 `cd92cc3` 比 `myfork` 多 2 个提交）。30 个文件：五个代码文件、第 4 轮复审报告、本档案的新增与改动文件（`round4/` 只留指纹与说明）、DEVLOG、TASKS.md（本卡的块、批次表第 4 行、新立的 `UPSTREAM-1216-003`）。
- 暂存的五个代码文件与第 4 轮复审前的范围指纹逐字节相同（`index --against scope-before-review-r4.txt` 退出码 0，摘要 `2a138d05…`）；`git diff --cached --check` 无输出；TASKS.md 相对上一个提交只有本卡的块、批次表第 4 行与新卡不同。
- `release --task-id UPSTREAM-1208-004`：无下游任务，未写入；工作树里只剩两个孟其它会话留下的未跟踪文件。
- 生效条件：后端与调度器进程重启后才加载新代码，要不要重启等孟定。
