PASS

**门禁**

实验全部在 `mktemp -d` 的副本 `/tmp/ta-review1215-005.u1Q64H` 里做（rsync 配方同派发说明），跑完已删除；副本里的包路径优先于 editable 指向（探针里断言了 `signal_processing.__file__` 在副本内）。

1. 门禁一（delta_log 目录还在，45 个文件）：`PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX=$COPY/pyc bash scripts/isolated_pytest.sh tests/test_decision_replay.py -q --no-header -p no:cacheprovider -rA`；退出码 0；末行 `6 passed in 1.23s`。
2. 门禁二（`mv tradingagents/portfolio/analysis/delta_log $COPY/delta_log_moved` 之后，同一条命令）：退出码 0；末行 `6 passed in 1.00s`。
3. 门禁三（仓库工作树，只读）：`git diff --check`；退出码 0；无输出。
4. 带网络护栏复跑门禁一：`-p guard_plugin`（审计钩子加 socket 级替换，脚本第一步自测六个入口都被拦，用回环字面量）；退出码 0；末行 `6 passed in 1.02s`；会话内 0 次套接字事件。卡的门禁确实离线。

只读核对（仓库工作树）：

- 五份 fixtures 与工作树 delta_log 同名文件 `cmp` 逐字节相同，与 `round1/` 副本相同；`shasum -a 256 -c round1/target-sha256.txt` 五行 OK；测试文件指纹 `4a551963…` 与清单一致；六个路径与 `scope-before-review-r1.txt` 逐行一致。
- AST 比对 HEAD 与工作树：没有删用例；`TestReplay002138`、`TestReplay002709`、`TestReplay300750`、`TestReplay600584` 的函数体相同；`TestReplay603256` 只有 `pytest.approx(180.0)` 变 `pytest.approx(163.61)`，没有加容差；两个辅助函数相同。
- `git status --short tradingagents/ api/ scripts/` 无输出；HEAD `d031ef7`，暂存区 0 个文件，复审前后 `git status` 相同，工作树 delta_log 五份指纹未变。
- 样本进库：`git check-ignore -v` 五个文件无匹配（`.gitignore:270` 只挡 `tradingagents/portfolio/`）；最大 7568 字节。五份通读，没有邮箱、网址、IP、密钥、账号、姓名，仓位都是百分比，金额是公开市场数据；002138.SZ 那份提到“总裁离婚”及股权质押事件，是对公开新闻的不具名引用。
- `scripts/task_dependency_resolver.py dry-run`：退出码 0，无阻断问题；前后 `docs/TASKS.md` 指纹相同。

**发现**

- [P3] /Users/maybee/TradingAgents-AShare/tests/test_decision_replay.py:133 — `TestReplay603256` 的类说明仍写“绝对禁止建仓……C-001 等待触发”，与冻结样本对不上；证据：`grep -c "绝对禁止" tests/fixtures/decision_replay/603256.SH.json` 输出 0；样本写的是“审核判定：有条件通过（revise）”“未持仓最终动作统一为 WAIT/观察”（出现 5 次），正文有右侧、左侧两套建仓计划，C-001 行是“已自动降级为观察（WAIT）”，“等待触发”在“系统动作”那一行；本次 diff 在同一个类里改了期望并加了注释（第 142 至 143 行），类说明没有按冻结样本核对，描述的是被取代的旧报告；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/DEVLOG.md:9 — “这几份样本没有自带系统动作”与样本文字不符（运行档案 `task.md` 第 21 行同句）；证据：四份真实报告的执行质检块都有“- 系统动作：等待触发”，600584.SH 有“- 系统动作：人工复核”；真正的原因是 `_extract_generated_execution_block` 要求同时有“执行质检”和“系统执行结论”两个标题，五份都没有后一个，`_extract_generated_execution_action` 才返回 None；在副本里放宽这一条后 `TestReplay603256` 报 `assert '等待触发' == '回避'`、`TestReplay600584` 报 `assert '等待人工复核' == '观望'`（2 failed, 4 passed）；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/task_runs/UPSTREAM-1215-005-20261217-031846/task.md:12 — 603256.SH 标签的核对依据写的是“解析器对偏空加未持仓的既定输出，所以不矛盾”，这不是卡面要求的以报告文字为准的核对，也没有列入待孟知情；证据：样本里“回避”出现 0 次，动作一律写作 WAIT/观察（5 次）与“系统动作：等待触发”；解析器一旦读到自带的系统动作，标签就是“等待触发”（上面那个变异可复现）；我的独立判断是方向、执行动作、决策与报告一致，只有标签字面不同，不构成方向或动作层面的明显不符，但这一条应当让孟看到；verified

三条都是建议级。更高严重度没有发现，下面是试过的探针（副本里，每次变异前先还原，还原后都是 6 passed）：

- 不再依赖运行时目录：把副本 delta_log 里五份的时间戳改成 2099、触发价改成 1.23，新测试文件仍 6 passed。对照：HEAD 版测试文件在移走目录后 5 failed（FileNotFoundError），还原后 1 failed（`assert 163.61 == 180.0 ± 1.8e-04`）、4 passed。卡面描述的既有失败成立。
- 新增用例不空转：删 600584.SH.json 或 603256.SH.json 各 2 failed（齐全性加对应回放）；改 002138 的 stock_code、改 603256 的 data_sources、多放一份 000001.SZ.json 各 1 failed（齐全性）；把 002709 改成非法 JSON、把 300750 的 conclusion 清空各 2 failed。
- 卡面验收“改一个触发价数字对应用例变红”：603256 的“触发价：163.61”改成 163.62，`TestReplay603256` 变红；002138 的 41.0 改成 41.1，`TestReplay002138` 变红；把 603256 的 VERDICT 方向改成偏多、删掉它的触发价行，各自变红。只改其余三处 163.61 不红；删掉它的 C-001 行也不红（正文另有“未持仓”字样）。
- 产品代码变异（回放保护）：M1 偏空加未持仓的标签从回避改成观望，603256 与 002138 红；M2 偏多加等待的标签从等待触发改成观望，002709 与 300750 红；M3 中性且无触发价的标签从观望改成持有，600584 红；M6 门禁未通过时决策从 HOLD 改成 SELL、M7 动作从 WAIT 改成 ENTER，五条全红；M10 方向映射把偏空映成中性，603256 与 002138 红；M13 中性且无触发价的标签改成数据不足观察，600584 红。不变红的：M4 显式卖出动作的回避、M5 自带系统动作时 WAIT 的决策（这两条主会话披露过）、M8 “等待触发”不再算门禁未通过、M9 不再剥离 C-001 行、M12 无 VERDICT 时方向回退改成偏多、M14 删掉门禁判断里的 C-001 分支、M15 关闭 VERDICT 解析、M16 `_strip_system_overrides` 整个空转、M17 HOLD 的标签。
- M9 在 `tests/test_decision_semantics.py` 上也是 50 passed；M15 让它 3 条红，M16 让它 2 条红（都带护栏，0 次套接字事件）。
- 603256.SH 的期望值：`_detect_has_position` 取到 False，`_extract_trigger_price` 取到 163.61（“触发价：”后第一处）；解析结果 偏空 / WAIT / 回避 / HOLD，原因码 GATE_BLOCKED、CONFLICT、RISK_FIRST。
- “被取代的旧报告触发价是 180.0”不算过头：提交 `eaffd32` 的 DEVLOG 记录当时 5 passed、603256.SH 回放结果“偏空 / WAIT / 回避”；2026-09-10 的 DEVLOG 记录断言 180.0、样本提取得 163.61；`save_conclusion` 是覆盖写。

**未覆盖**

- 600584.SH 要不要换成真实报告，待孟定；核实后成立。它确实是测试文本：141 字，第一行与 `tests/test_g008_valuation_sanity.py:219` 的假输出逐字相同，时间戳 `2026-12-07T23:16:00`，没有 C-001 行。运行时目录 46 个文件里无 VERDICT 的只有四个，三个是测试文本（002837、301200、600584），唯一的真实报告 `002859.SZ.json`（2026-06-18）解析为偏空 / WAIT / 回避，不是中性 / 观望，所以目录里没有可直接替换的样本，换样本时 `TestReplay600584` 的期望要重新核对。按卡面字面冻结、写明来历、列入待孟定，本地提交可逆，我认为可以接受，没有计成发现。
- 运行时目录里已有测试正文的清理，待孟定（UPSTREAM-1215-006 的范围）；三份仍在。
- 越过 pick order：dry-run 显示可领取顺序是 DATA-015-R1、UPSTREAM-1208-005、UPSTREAM-1215-001；DATA-015-R1 的登记补记写了完整换序理由（白天才能核对；UPSTREAM-1208-005 与它改同一个文件，要等它入库）并标注报孟；主会话用 `write-status` 写状态，字段同步。规则没有写手动领卡必须按 pick order，合乎规则，属规则未明文覆盖的灰区。
- 授权“连续领卡到 12-17 09:00”是主会话的转述，我无法核实。本复审在 03:26 至 03:42 之间进行。
- 既有覆盖缺口（HEAD 上同样存在，不在本卡范围）：上面不变红的九个变异。其中 M9 值得注意：2026-06-08 立回放测试时要保护的“C-001 自动转换行里的清仓不污染方向”，目前回放与 `tests/test_decision_semantics.py` 都钉不住剥离本身，是动作词的上下文要求先挡住了；冻结的 600584.SH 比 2026-06-08 的原样本少了 C-001 行这一维度。五份样本都是旧格式（执行质检块没有“系统执行结论”标题），报告自带系统动作这条路径在回放里没有覆盖。
- 范围外的产品观察：`_text_has_conflict` 把执行质检块里“冲突检查：未发现明显执行时点冲突”的“冲突”判成有冲突，五份样本的 has_conflict 都是 True，等待原因码里因此带 CONFLICT（600584.SH 的文本里只有这一处“冲突”）；回放用例不断言原因码。
- 入库提醒：运行档案 `round1/` 里有五份样本与测试文件的整文件副本（与 fixtures 逐字节相同）；上一张卡入库前去掉了这类副本，本卡若保留，600584.SH 的测试文本会在版本库里出现两份。
- 没有重跑全量，没有查 Time Machine 等备份，没有跑前端。
- 过程说明：我在仓库工作树里只跑了只读命令，没有在工作树里跑测试；`/tmp` 下有 11 个 2026-12-15 的 `ta-isolated.*` 残留目录，不是本次产生的（本次约五十次运行留下的都已被脚本清理），我没有动；`tests/__pycache__/test_decision_replay.cpython-312-pytest-9.0.2.pyc`（03:20:25）是实现工落地后留下的，不是我产生的。