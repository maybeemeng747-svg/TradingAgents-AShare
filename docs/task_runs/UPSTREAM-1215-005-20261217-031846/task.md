# UPSTREAM-1215-005 运行档案（历史报告回放样本冻结）

## 1. 领卡（2026-12-17 03:19）

- 授权：孟 2026-12-15 18:4x 听完解释后说“立卡是可以的”（当天立卡，从 TEST-HYGIENE-002 拆出）；孟 2026-12-16 19:1x 说“……然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”UPSTREAM-081-002-R2 入库（`decc180`、`d031ef7`）之后领这张。全程在 14:00–18:00 之外；不 push。
- `write-status` 记为 `in_progress — 2026-12-17 03:19 领卡（孟让连续领卡到 12-17 09:00）`（先在临时副本上试跑，只改这一行）。没有用 `claim --run-dir`：它只按 pick order 选卡，会选到 `DATA-015-R1`；本卡是 ready、无依赖，直接记状态（换序的说明在 `DATA-015-R1` 的登记里）。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `d031ef7`。

## 2. 样本核对（主会话 2026-12-17 00:5x 只读核对；主会话的自述，不是证据）

- 五份样本从工作树的 `tradingagents/portfolio/analysis/delta_log/` 逐字节复制，文件里的时间戳：002709.SZ 2026-05-16、300750.SZ 2026-05-14、002138.SZ 2026-05-20、603256.SH 2026-08-13、600584.SH 2026-12-07。
- **600584.SH 不是真实报告**：文件里是一段 141 字的文本（“建议持有。假设约25.30元”加一段执行质检），时间戳 2026-12-07T23:16:00。这段文本的正文第一行与 `tests/test_g008_valuation_sanity.py` 里的假模型输出逐字相同，后面是系统追加的执行质检块——是不带隔离的测试启动了真实的风控经理节点，把结论写进了运行时目录（与 2026-12-07 测试写入事故是同一晚，见 TEST-HYGIENE-001）。这个文件在那之前是什么，没有记录可查：2026-06-08 立回放测试时的 DEVLOG 只说 600584.SH“无 VERDICT 标签，‘建议持有’文本后接 C-001 自动转换行”，形状与此相近；运行时目录被 git 忽略，仓库里没有旧版本的副本，Time Machine 或其它备份里有没有，没有查过。卡面描述里把五份都当成“历史报告”，对这一份不成立（卡上的更正记录在领卡时又更正了一遍：原先写“原样本已被覆盖、无法恢复”，是没有依据的说法）；它对得上，是因为用例的期望（无 VERDICT 标签 → 中性 / 观望）也适用于这段测试文本。处置：按卡面第 (1) 条冻结“当前的 delta_log”，但在测试文件的模块 docstring 与类说明里写明来历；要不要换成一份真实报告，报孟定。已在本卡的更正记录里写明。
- **603256.SH 的期望值**：冻结的是 2026-08-13 的真实结论。报告文字：`<!-- VERDICT: {"direction": "偏空", "reason": "派发与资金信号偏空，维持空仓等待"} -->`、“风控方向：偏空 / WAIT/观察”、“触发价：163.61”、`⚠️ [C-001] 未持仓状态，以下持仓动作不适用：止损、清仓。已自动降级为观察（WAIT）。`。解析结果（`_extract_decision_semantics`）：持仓 False、触发价 163.61、方向偏空、动作 WAIT、标签回避、决策 HOLD——方向、动作、标签、决策与原期望相同，只有触发价从 180.0 改成 163.61。标签“回避”是解析器对“偏空 + 未持仓”的既定输出（002138.SZ 那份也是），与报告文字里的“WAIT/观察”不矛盾。“被它取代的旧报告触发价是 180.0”这句话的依据只有改动前用例的期望值（`git show HEAD:tests/test_decision_replay.py` 第 115 行，`pytest.approx(180.0)`，2026-06-08 立用例时按当时的样本写的）与 2026-12-07 全量清点的记录（DEVLOG“断言触发价 180.0，样本提取得 163.61”）；旧报告本身没有留存，没法直接核对。
- **个人信息检查**：五份样本只有对公开股票的分析结论与仓位规则（百分比），没有账户、金额、姓名类信息；603256.SH 与 002138.SZ 里有“当前持仓 0 / 仓位上限 0%”，是当时分析输入的持仓状态。
- 其余三份（002709.SZ、300750.SZ、002138.SZ）的解析结果与原期望一致，没有改。

## 3. 修法与原型验证（主会话，仓库外副本 `/tmp/ta-proto1215-005b.1wG8KI`；主会话的自述，不是证据）

- `tests/fixtures/decision_replay/` 下放五份样本（`round1/`，指纹见 `round1/target-sha256.txt`）；`tests/test_decision_replay.py` 改读 fixtures（`FIXTURE_DIR`），模块 docstring 写明冻结的来历与 600584.SH 那一份的情况；`TestReplay603256` 的触发价期望改成 163.61（注释写明依据）；新增 `TestFrozenFixtures.test_all_five_samples_are_frozen_and_loadable`（五份齐全、都能加载、`stock_code` 与文件名对应、`data_sources` 是 `["risk_manager"]`）。没有删用例，没有放宽断言，没有给容差留后门。
- 验证（`proto/gate-copy-b.txt`，领卡前在 HEAD `d031ef7` 的干净副本里重做了一遍）：`scripts/isolated_pytest.sh tests/test_decision_replay.py`，副本里 delta_log 目录还在时 `6 passed`，把整个目录移走之后还是 `6 passed`。
- 夹具变异：删掉一份样本（2 条红：齐全性用例与读不到文件的那条）；把一份的 `stock_code` 改掉（1 条红）；把 `data_sources` 改掉（1 条红）。把冻结样本 603256.SH.json 里的“触发价：163.61”改成 163.62，`TestReplay603256::test_semantics` 变红（`assert 163.62 == 163.61 ± 1.6e-04`）。这个文本里 163.61 一共出现四次，只有“触发价：”后面那一处算数——主会话第一次用 `sed` 只换了该行第一处，没有变红，换成按“触发价：163.61”整串替换才红；记录里两段都留着。
- 产品代码变异（只在副本里改 `tradingagents/graph/signal_processing.py`，确认回放保护还在）：`_derive_action_label` 里“偏空/看空 + 未持仓 + WAIT”的标签从“回避”改成“观望”，`TestReplay603256` 与 `TestReplay002138` 变红；“偏多 + WAIT”的标签从“等待触发”改成“观望”，`TestReplay002709` 与 `TestReplay300750` 变红；“中性 + 无触发价 + 未持仓 + WAIT”的标签从“观望”改成“持有”，`TestReplay600584` 变红。另有两处改了不变红：`_extract_decision_semantics` 里给显式卖出动作的“回避”那一行、给报告自带系统动作的 `WAIT → HOLD` 那一行——这是既有覆盖情况，不在本卡范围，如实记下。（这里原先写的原因是“这几份样本没有自带系统动作”，第 1 轮复审指出不成立：四份真实报告的执行质检块里都有“系统动作：等待触发”，600584.SH 有“系统动作：人工复核”；走不到那个分支是因为 `_extract_generated_execution_block` 要求诊断标记之后同时有“执行质检”和“系统执行结论”两个标题，五份都是旧格式、只有前一个。复审员在副本里放宽这一条后，`TestReplay603256` 报 `assert '等待触发' == '回避'`、`TestReplay600584` 报 `assert '等待人工复核' == '观望'`。入库时改准。）

## 5. 第 1 轮独立复审与入库（主会话）

- 报告 `docs/reviews/UPSTREAM-1215-005-20261217-r1-independent-review.md`（03:26 至 03:42），解析器原文 `PASS`（退出码 0），P0=0、P1=0、P2=0、P3=3。复审返回后主会话核对（03:44）：HEAD 仍是 `d031ef7`、暂存区为空、六个文件的指纹与 `round1/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r1.txt`，DIGEST `8452d0ea…`）、受保护文件相同（`protected-after-review-r1.txt`）、`git status` 只多了报告文件（`status-after-review-r1.txt`）；运行时 delta log 的清单指纹不变。
- 三条建议级，按规则没有改码（范围指纹一变结论就作废）：
  1. `TestReplay603256` 的类说明仍写“绝对禁止建仓……C-001 等待触发”，对不上冻结样本（样本里“绝对禁止”出现零次，写的是“审核判定：有条件通过（revise）”“未持仓最终动作统一为 WAIT/观察”，C-001 行是“已自动降级为观察（WAIT）”，“等待触发”在“系统动作”那一行）。主会话在第 3 节核对的是解析结果，没有回头核对类说明。
  2. 第 3 节与 DEVLOG 里“这几份样本没有自带系统动作”的说法不成立（已在原处改准，见第 3 节末尾的括注）。
  3. 第 2 节给 603256.SH 标签“回避”写的依据是“解析器的既定输出”，不是卡面要求的以报告文字为准的核对，也没有列入待孟知情。复审员的独立判断：方向、执行动作、决策与报告一致，只有标签字面不同，不构成方向或动作层面的明显不符；应当让孟看到。已写进卡的复审记录与给孟的汇报。

  第 1 条与下面的覆盖缺口立了 proposed 卡 `UPSTREAM-1217-002`。
- 复审员独立做的、与主会话结论一致或补足的：门禁在 delta log 目录还在与移走之后各 `6 passed`，带 socket 级护栏再跑一遍 0 次套接字事件；五份样本与工作树 delta log 的同名文件逐字节相同；AST 比对确认没有删用例、其余四个回放类的函数体与 HEAD 相同、603256.SH 只把 180.0 换成 163.61 且没有加容差；把副本 delta log 里五份的时间戳与触发价改掉，新测试文件仍是 `6 passed`（HEAD 版在移走目录后 5 条报找不到文件、还原后 1 条红，卡面描述的既有失败成立）；新增用例在删样本、改 `stock_code`、改 `data_sources`、多放一份、非法 JSON、清空 conclusion 时都变红；卡面验收“改一个触发价数字对应用例变红”成立（只改 603256.SH 里其余三处 163.61 不红，删掉它的 C-001 行也不红）；产品代码变异列了 16 个，7 个变红，9 个不变红（两个主会话披露过，两个只在 `tests/test_decision_semantics.py` 上有别处把守，七个在这两个文件里都没有用例把守）；“被取代的旧报告触发价是 180.0”不过头；样本通读，没有个人信息；`task_dependency_resolver.py dry-run` 退出码 0。
- 范围外的产品观察，主会话 03:46 只读核实后立了 proposed 卡 `UPSTREAM-1217-001`（拟 P2，待孟定）：`_text_has_conflict` 的第一个模式 `(?:冲突|矛盾|不一致)` 命中执行质检块里系统自己写的“- 冲突检查：未发现明显执行时点冲突。”（`trade_setup.py` 第 1158 行）。只读探针：`_text_has_conflict` 对这一句返回 True；`compute_wait_reason_codes` 在中性、未持仓、WAIT 的情形下带这个标记返回 `['CONFLICT']`、不带返回 `['NORMAL_NO_DATA']`。调用方两处（`_extract_decision_semantics`、`api/services/report_service.py` 补算原因码的那一段）；`readiness_score.py` 的 `_CONFLICT_PATTERNS` 第一条是同一个写法，那段文字里有没有质检块没有核实。
- 复审员另报告的：`/tmp` 下有 11 个 2026-12-15 的 `ta-isolated.*` 目录（都是 96 字节以下的空壳，不是本次产生的，主会话没有动）；`tests/__pycache__/` 下有实现工落地后留下的 pyc（git 忽略的路径）；`round1/` 里的整文件副本若保留，600584.SH 的测试文本会在版本库里出现两份。
- 入库：`write-status` 记为 done；`round1/` 的整文件副本去掉，只留指纹与说明（五份样本已在 `tests/fixtures/decision_replay/`，测试文件本身已入库）。
- 入库记录：提交 `1980633`（本地，未 push；HEAD 比 `myfork/local/tradingagents-custom` 多 12 个提交）。暂存的六个文件与派复审前的范围指纹逐字节相同（`subagent_guard.py index` 对照 `scope-before-review-r1.txt`，DIGEST `8452d0ea…`，输出在 `index-guard.txt`；其余 24 个暂存路径都是文档与运行档案，其中 `proto/fixture-mutations-r1.txt` 是原始输出，入库前去掉了三行末尾的空白，内容没有别的改动）；`release` 无下游、未写入 TASKS.md；`task_dependency_resolver.py dry-run`（在临时副本上跑）无阻断问题，两张新卡没有被列为元数据无效。入库后只读核对（03:49）：HEAD `1980633`，`git show HEAD:` 的六个文件指纹与复审时相同，工作树里只剩两个别人留下的未跟踪文件（`status-after-landing.txt`）。只改测试与测试样本，线上行为不变，后端与调度器不用重启。

## 4. 实现工落地与守卫（2026-12-17 03:20 至 03:23）

- 实现工（`flash-worker`，沿用同一个子代理）按 `worker-brief-r1.md` 只做了复制：`mkdir -p tests/fixtures/decision_replay`、五次样本 `cp`、一次测试文件 `cp`，文件落盘时间 03:20:16。返回第一行 PASS，自称六个文件指纹与 `round1/target-sha256.txt` 一致、门禁 `6 passed`。它的返回是待核验声明，下面是主会话自己核对的结果。
- 守卫（03:22）：HEAD 仍是 `d031ef7`；暂存区 0 个文件；六个文件指纹与 `round1/target-sha256.txt` 逐行一致；`protected` 输出与 `protected-before-worker-r1.txt` 相同（`protected-after-worker-r1.txt`）；`git status` 相对领卡时只多 ` M tests/test_decision_replay.py` 与 `?? tests/fixtures/decision_replay/`（`status-after-worker-r1.txt`）。
- 工作树门禁（03:23）：`scripts/isolated_pytest.sh tests/test_decision_replay.py -q --no-header -p no:cacheprovider` 退出码 0，末行 `6 passed in 1.06s`（`gate-worktree-r1.txt`）。跑前跑后比对运行时目录 `tradingagents/portfolio/analysis/delta_log/`：文件清单与逐文件内容的汇总指纹都没有变（清单 `d212ef48…`，内容 `1bce847c…`）。`git diff --check` 无输出。
- 范围指纹（`scope-before-review-r1.txt`，六个路径）：`DIGEST 8452d0ea41424bbac05cf8be171790b984f69f033644e739e925d5f73341c578`。
- 过程说明：实现工把两个中间文件写在了 `/tmp/ta1215_005_actual.txt` 与 `/tmp/ta1215_005_gate.txt`（不在 `mktemp -d` 目录里）——给实现工的说明里没有写这条约束（给复审员的说明里有），是主会话的疏漏；两个文件它自称已删，主会话 03:24 核对确实不在了。没有别的越界。
