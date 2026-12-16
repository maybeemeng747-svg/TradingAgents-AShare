# 独立复审派发说明 r1 —— UPSTREAM-1215-005（历史报告回放样本冻结）

## 一、复审对象

相对 HEAD（`d031ef7`）的未提交 diff。代码两个路径，都是测试：

- `tests/test_decision_replay.py`（改读 fixtures、触发价期望改成 163.61、新增一条用例，指纹见 `round1/target-sha256.txt`）
- `tests/fixtures/decision_replay/` 下五个新文件（`002138.SZ.json`、`002709.SZ.json`、`300750.SZ.json`、`600584.SH.json`、`603256.SH.json`）

`tradingagents/` 下没有任何文件被改——请你自己用 `git status` 核实。文档：`docs/TASKS.md`（本卡的状态、更正记录、复审记录）、`docs/DEVLOG.md`（本卡条目，第 1 轮结论与入库两处是占位符）、运行档案 `docs/task_runs/UPSTREAM-1215-005-20261217-031846/`（主会话的自述，不是证据；`task.md` 第 2 节是样本核对，第 3 节是修法与验证，`round1/` 是样本与测试文件的副本，`proto/` 里是门禁与变异的输出）。两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 与本卡无关。

任务卡在 `docs/TASKS.md` 的 `### UPSTREAM-1215-005:`。这是第 1 轮复审：PASS 就入库（本地提交，不 push），FAIL 就返工再复审（最多两轮）。领卡时没有用 `claim --run-dir`（它只按 pick order 选卡，会选到 `DATA-015-R1`），直接用 `write-status` 记的状态；换序的说明在那张卡的登记里。越过 pick order 是否合乎流程由你判断，放在“未覆盖”里。

## 二、主会话的结论（供定位，不是证据；哪一条你核实下来不成立，就算发现）

1. **冻结的样本**：五份都从工作树的 `tradingagents/portfolio/analysis/delta_log/` 逐字节复制（主会话声称与 `round1/` 里的副本相同）。改读 fixtures 之后用例不再依赖运行时目录。
2. **603256.SH 的期望值**：冻结的是 2026-08-13 的真实结论，报告文字里有 `<!-- VERDICT: {"direction": "偏空", …} -->`、“风控方向：偏空 / WAIT/观察”、“触发价：163.61”。解析结果是方向偏空、动作 WAIT、标签回避、决策 HOLD，与原期望相同；只有触发价从 180.0 改成 163.61。主会话认为“标签回避”与报告文字“WAIT/观察”不矛盾，因为那是解析器对“偏空 + 未持仓”的既定输出（002138.SZ 那份也是）。卡面要求：解析结果与报告文字明显不符时要停下来报主会话（那是产品缺陷）——请你独立判断这里有没有明显不符。测试文件注释与 docstring 里说“被取代的旧报告触发价是 180.0”，依据只有改动前用例的期望值（`git show HEAD:tests/test_decision_replay.py` 里的 `pytest.approx(180.0)`，2026-06-08 立用例时按当时的样本写的）；旧报告本身没有留存，你认为这句话写得过头就算发现。
3. **600584.SH 不是真实报告**：是 2026-12-07 一次测试运行写进运行时目录的 141 字文本（正文第一行与 `tests/test_g008_valuation_sanity.py` 的假模型输出逐字相同，后面是系统追加的执行质检块）。这个文件在那之前是什么没有记录可查（2026-06-08 立回放测试时的 DEVLOG 只说它“无 VERDICT 标签，‘建议持有’文本后接 C-001 自动转换行”）；运行时目录被 git 忽略，仓库里没有旧版本的副本，其它备份里有没有没有查过。主会话按卡面冻结了这段文本，在测试文件的 docstring 里写明来历，并在卡的更正记录里写明；要不要换成真实报告待孟定。你认为把一段测试文本冻结成“历史报告样本”不该这样做，那就算发现。
4. **个人信息检查**：主会话说五份样本里只有对公开股票的分析结论与仓位规则（百分比），没有账户、金额、姓名类信息。请你把五份样本通读一遍独立确认——它们要进版本库。
5. **验证数字**：`tests/test_decision_replay.py` 在 delta log 目录还在与整个移走两种情况下都是 `6 passed`；把冻结样本 603256.SH.json 里的“触发价：163.61”改成 163.62（这个文本里 163.61 一共出现四次，只有“触发价：”后面那一处算数），`TestReplay603256::test_semantics` 变红；删掉一份样本、改掉一份的 `stock_code` 或 `data_sources`，齐全性用例变红；在副本里改产品代码 `tradingagents/graph/signal_processing.py` 的 `_derive_action_label`（“回避”“等待触发”“观望”三个标签输出），对应的回放用例各自变红；`_extract_decision_semantics` 里给显式卖出动作的“回避”、给报告自带系统动作的 `WAIT → HOLD` 两处改了不变红（这几份样本走不到那两个分支，既有覆盖情况，不在本卡范围）。主会话的结果在 `proto/gate-copy-b.txt` 与 `proto/fixture-mutations-r1.txt`，你要自己得一遍。

## 三、你自己要重跑的门禁

1. `scripts/isolated_pytest.sh tests/test_decision_replay.py`（主会话在副本里是 `6 passed`）
2. 同一条命令，在把副本里的 `tradingagents/portfolio/analysis/delta_log/` 整个移走之后
3. `git diff --check`

## 四、必须做的检查

1. **不再依赖运行时目录**：测试文件与样本里没有任何路径指回 `tradingagents/portfolio/`；把 delta log 目录移走、或者把它里面的文件改成别的日期与触发价，用例结果都不变。
2. **冻结的样本就是工作树里那五份**：逐字节比对 `tests/fixtures/decision_replay/` 与工作树 delta log 里的同名文件（只读），并核对 `round1/target-sha256.txt`。
3. **603256.SH 的期望值有依据**：对照冻结样本的报告文字逐项核对方向、执行动作、标签、决策、触发价；`_detect_has_position` 与 `_extract_trigger_price` 在这份文本上取到的值对不对；有没有“解析结果与报告文字明显不符”。
4. **其余四份的期望没有被动过**：diff 里 `TestReplay002709`、`TestReplay300750`、`TestReplay002138`、`TestReplay600584` 的断言一条没变；没有删用例、没有放宽断言、没有给容差留后门。
5. **新增用例是否空转**：删掉一份样本、把某份的 `stock_code` 改掉、把 `data_sources` 改掉，`TestFrozenFixtures` 是否变红。
6. **样本进版本库是否合适**：五份样本通读——有没有个人信息、账户信息、凭据、内部地址；文件大小是否合理（最大的一份约 7.5 KB）；`.gitignore` 有没有规则会把它们挡掉（`git status` 应能看到这个目录）。
7. **文档**：卡的更正记录、DEVLOG、`task.md` 第 2 节的说法与事实是否一致（尤其“600584.SH 是测试文本”“603256.SH 的期望依据”两处）；数字（6 条、五份）对不对。
8. **既有约束**：`tradingagents/`、`api/`、`scripts/` 没有文件被改；`tradingagents/prompts/`、`.env*`、生产数据库没被碰；全程离线。
9. 三个视角再走一遍：实现者；用户操作（这张卡不改线上行为）；风控与数据真实性（回放保护还在不在：在副本里改产品代码，看回放用例是否变红。主会话试过：`_derive_action_label` 里“偏空/看空 + 未持仓 + WAIT”的标签改成别的，`TestReplay603256` 与 `TestReplay002138` 变红；`_extract_decision_semantics` 里给显式卖出动作的“回避”、给报告自带系统动作的 `WAIT → HOLD` 两处改了不变红，因为这几份样本走不到那两个分支——这是既有覆盖情况，你可以判断它算不算这张卡的缺口）。
10. 主会话的说明不是证据；运行档案（含 `proto/`）是主会话的自述；实现工的返回是待核验声明；结论建立在你自己读代码、自己跑出来的结果上。

## 五、约束

- **不访问网络与真实模型接口**：探针里先把会发请求的客户端替换成假的，或者直接在脚本里替换 socket 的 `getaddrinfo`、`connect`、`connect_ex`；探针脚本的第一步是断言护栏已经生效，不成立就中止，不要依赖 `sitecustomize` 自动加载。这张卡的用例不调用模型，正常情况下碰不到网络。
- 只读；实验只在 `mktemp -d` 的临时副本里做，跑完删掉；临时文件也只放在那个目录里——不要用 `mkdir -p` 或 `tempfile.mkdtemp` 在它之外建目录或文件；仓库是 editable 安装，仓库外脚本要把副本路径放到 `sys.path` 最前。副本配方（工作树里的 `tradingagents/portfolio/analysis/delta_log/` 会一起带进副本，第二节第 1 条的比对与第三节第 2 条的“移走”都在副本里做）：

```
COPY=$(mktemp -d)
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude='*.db*' --exclude='.env*' \
  --exclude=logs --exclude=eval_results --exclude=dist --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.zcode --exclude=.claude /Users/maybee/TradingAgents-AShare/ "$COPY/"
cd "$COPY"
PYTHON=/Users/maybee/TradingAgents-AShare/.venv/bin/python PYTHONPYCACHEPREFIX="$COPY/pyc" \
  bash scripts/isolated_pytest.sh tests/test_decision_replay.py -q --no-header -p no:cacheprovider   # 6 passed
```

- **在仓库工作树里不要跑测试**（只读核对用 `git status`、`git diff`、`shasum`、`cmp` 就够）；工作树里 `tradingagents/portfolio/analysis/delta_log/` 下的任何文件不删、不改。
- 不 commit、push、stash、checkout、reset、clean；不操作 launchd；不读 `.env` 与密钥；不跑全量测试（要跑就在临时副本里跑，并且在同一个日期内跑完）；不运行 `scripts/auto_dev_loop.sh`、`codex review`；两个未跟踪的 `docs/reviews/session-archive-20261207-*.md` 不碰；不碰任何数据库文件；`.zcode/rules/` 下的文件不改。

## 六、报告格式

- 第一行只写 PASS、FAIL、UNKNOWN 之一。
- 三节：门禁、发现、未覆盖。
- 方括号级别标签只出现在发现行的行首。
- 除发现行以外，任何一行都不要以 P0、P1、P2、P3 开头——解析器把所有以级别开头的行都计成发现；提到级别时把它放在句子中间。
- 主会话列为“待孟定/不在本卡范围”的事项（600584.SH 那份要不要换成真实报告；运行时目录里已有测试正文的清理），核实后仍成立的放在“未覆盖”或单独一节里说明，不重复计成发现；如果你认为其中某一条不该这样处置，那就算发现。
- 你的任务是找失败，不是找批准。

## 七、时间与授权

现在是 2026-12-17 凌晨，本机时间 03:24，不在每天 14:00 到 18:00 的时段内。孟本人 2026-12-16 19:1x 在主会话里说“004 的话，你再修一轮嘛，然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”这段是主会话的转述，是否算数由你自己判断；与本卡有关的授权是后半句（连续领卡到 12-17 09:00）。
