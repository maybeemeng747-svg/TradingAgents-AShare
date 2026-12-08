FAIL

存在 3 条已确认的 P2（其中 1 条是上一轮 P2 的未关闭部分），无 P0/P1。上一轮两条 P1 仍成立。

## 门禁

| 命令 | 退出码 | 输出最后一行 |
|---|---|---|
| 后端 11 文件隔离门禁（派发原命令，含 `KNOWLEDGE_ROOT` 指向空临时目录） | 0 | `555 passed in 3.28s` |
| `cd frontend && ./node_modules/.bin/tsc --noEmit` | 0 | 无输出 |
| `cd frontend && ./node_modules/.bin/vitest run` | 0 | `Tests  224 passed (224)`（16 files） |
| `vite build --outDir <临时目录>`（为不写仓库改了输出目录） | 0 | `✓ built in 1.51s` |
| `git diff --check` | 0 | 无输出 |

- **日历对抗**：用临时 pytest 插件把时钟拨到 2027-06-01，跑 SCORE-006、005A/B/C/D、001/001B/001B-R1 共 8 个文件，退出码 0，`362 passed`。新增测试不依赖真实“现在”。
- **现场**：复审期间 `HEAD` 一直是 `f800ae5`，暂存区为空，我没有改任何仓库文件。真实知识库快照目录探针前后指纹一致（路径、mtime、大小）。生产库主文件 mtime 早于本次复审。
- **并行改动**：复审期间工作树被其他进程改动，包括 `docs/TASKS.md`（21:18）、`docs/AUTO_DEV_PLAN.md`，以及新增的 `scripts/*.py`、`tests/test_subagent_guard.py` 等。SCORE-006 范围内文件的 mtime 都早于复审开始。

## 发现

### P2-1　真实知识库 15 个标的的既有快照从可读变成 FAILED（兼容破坏，方向是 fail-closed）
- **位置**：`tradingagents/dataflows/research_score_snapshot.py:1055-1067`，`tradingagents/dataflows/research_snapshot_integrity.py:32-33`。
- **问题**：文件名含 `--` 就按正式快照处理，必须带 `contract_version=1.0.0` 和批准回执，否则整只标的 FAILED。真实目录里 2026-08-15 发布的 15 个标的使用同样的正式命名并带 `.hmac` sidecar，但没有这些字段。结果不取决于有没有 trusted key。
- **与文档不符**：验收记录第 7 行写“已有非正式旧契约的普通文件名仍走原 loader”。真实符号目录里没有普通文件名的快照。真实 smoke 只测了 603127.SH。
- **证据**（只读，基线 loader 与候选 loader 跑真实目录，analysis_time 取现在）：

| 标的 | 基线 `f800ae5` | 候选 |
|---|---|---|
| 14 个标的（002409、002428、600141、600206、600378、600392、600584、601869、603078、603186、603256、603650、605589） | HAS_DATA | FAILED / `FORMAL_VERSION_UNSUPPORTED` |
| 600703.SH | LOW_CONFIDENCE | FAILED / `FORMAL_VERSION_UNSUPPORTED` |
| 603127.SH、603629.SH | HAS_DATA、LOW_CONFIDENCE | FAILED / `FORMAL_KEY_UNAVAILABLE`（我的进程没有 key） |

- 605589.SH 的正文能通过候选的契约校验（88.67 / 31.6），被拒只因为文件名。
- **需要人决定**：这批旧快照是继续可消费（需要适配旧 sidecar 格式 `hmac-sha256:<hex>`），还是由知识库侧迁入 `legacy/` 并在验收记录里写明。
- verified（带 key 时 603127、603629 的结果除外，见“未覆盖”）。

### P2-2　候选列表新增裁决，但输入不完整，与详情不一致
- **位置**：`api/services/tradeflow_service.py:1379-1381`（本次新增）；回退渲染在 `frontend/src/components/TradeFlowCandidateDrawer.tsx:175` 的 `const data = detail ?? candidate` 和 `:286`。
- **问题**：列表路径没有注入研究快照，也没有 `evidence`，所以每个列表项都是 `research_card=missing`、四卡全 null。详情路径有研究快照。抽屉在详情返回前，以及详情请求失败时，会一直用列表载荷渲染面板，把没查的研究卡显示成“缺数据”。本次改动前列表没有裁决，面板不会提前出现。
- **与文档不符**：运行档案第 51 行写“候选列表/详情走同一只读 enrichment”。
- **附带**：列表项的 `resolve_candidate_confirmation_context` 永远返回空，这次列表注入对结果没有作用，只多了每项约 618 字节。
- **证据**（TestClient，隔离库，605589.SH）：
  - `GET /v1/tradeflow/candidates?date=2026-07-15`：`has_adjudication=True … 'research_card': 'missing' … score_cards` 四项全是 null。
  - `GET /v1/tradeflow/candidates/605589.SH?date=…`：`score_cards` 研究两项 85.0 / 88.0，`research_score_change.delta` 为 -10.0 / 0.0。
- verified（HTTP 输出和代码路径已核对，没有做浏览器实测）。

### P2-3　上一轮 P2 只关闭了报告入口，候选入口和自动报告入口仍没有生产者
- **位置**：`api/services/stage_service_adapter.py:252-267`；`tests/test_score006_integration.py:208-228`。
- **已关闭（报告）**：`POST /v1/reports` 的 `playbook_contract` 或 `create_report` 的显式参数可以传入三项确认事实，经 `create_report` 落库再读回。
  - 2/True/True 加已持仓在 confirm、四卡高、无 veto，得到 attack/ENTER。
  - 无事实得到 confirm/HOLD，`frozen_unknown`。
  - 0 得到 trial/HOLD，`STAGE_DOWNGRADED`。
  - 缺一个键得到 `CONFIRM_STATUS_UNKNOWN`。
  - `"true"`、`"2"`、`True`、-1 分别得到 `CONFIRM_STATUS_INVALID` 或 `CONFIRM_EVIDENCE_COUNT_INVALID`。
  - 报告自身的 `execution_action` 始终是 BUY，没有被改写。
- **未关闭**：
  - 生产代码里没有任何地方写这三项或 `confirmation_context`，全仓检索只找到消费方和测试。自动分析链路的 `create_report` 调用（`api/main.py:3337`、`:3598`）也不传 `playbook_contract`。
  - 候选侧的测试仍是把 `evidence.confirmation_context` 直接塞进内存 dict，再截获 `build_stage_adjudication` 的入参。
  - 候选路径先判 `has_position=None` 就返回 `POSITION_UNKNOWN_NO_POSITION_ACTION`，确认事实对阶段和动作没有影响，只有非法证据数会改原因码。
- **文档表述诚实**：验收记录和运行档案都写了“候选可信来源…仍未闭环”。但 `docs/TASKS.md` 卡片里“P2 接线补修…尚待复审”不能记成全部关闭，需要人决定是立后续任务补生产者，还是接受为已知缺口。
- verified。

### P3
1. **待提交更新会被吞掉**（`api/services/report_service.py:1095-1105`）。`attach_persisted_stage_for_response` 用 `set_committed_value`，调用方尚未 flush 的裁决更新会被当成已提交而丢失。复现：先改 `row.playbook_stage_adjudication`，调用该函数，再 commit，库里还是旧值 `{"playbook_stage": "observe"}`。现有两个调用点都没有待提交改动，目前不会触发。
2. **版本号没升**（`api/services/report_service.py:1018`）。载荷多了 `score_cards` 和 `research_score_change`，`STAGE_ADJUDICATION_VERSION` 仍是 1，与“键集变化就升版”的注释不一致。
3. **trusted key 的环境变量没有文档**（`research_snapshot_integrity.py:42-49`）。`ZCODE_SNAPSHOT_HMAC_KEY`、`_KEY_ID`、`_KEYRING` 只出现在代码和测试里，`.env.example` 和 docs 都没有。没有 key 时所有正式命名快照都是 FAILED，而不是基线的 HAS_DATA。
4. **delta 的展示没有做范围校验**（`stage_service_adapter.py:525-526`）。驱动 `score_change` 时校验了 ±100，但写进载荷的 `delta` 是原样复制，-130 会出现在响应里，只靠前端过滤。
5. **同日多版本时间戳完全相同时，选哪个取决于目录顺序**（`research_score_snapshot.py:1115`）。实测选回了被取代的 v01（94 分，没有下降 delta），v02 是 40 分。真实发布时间带微秒，实际很难撞上。
6. **测试偏弱**：
   - `test_score006_integration.py:307-316` 用 monkeypatch 让枚举函数抛错。我用真实 `chmod 000` 目录验证过，符号目录和嵌套子目录都返回 `FAILED/FORMAL_STORE_ENUMERATION_FAILED`。
   - `:329-354` 只断言了 API 的 `direction=down`。我补验了适配层，持仓得到 risk/REDUCE 加 `SCORE_DOWN`，未持仓得到 observe/WAIT。
   - 候选确认字段没有经过 `get_candidate_detail` 或 HTTP 的往返。我手工验证过：落库的 `evidence.confirmation_context` 能穿过详情边界。
7. **嵌套空 `confirmation_context` 会遮蔽顶层事实**（`stage_service_adapter.py:227-230`），结果是未知，方向保守。
8. **验收记录措辞**：第 18 行“仅一份正式快照”不准确，真实目录还有已撤销的 `603629.SH.20260829.v01`。

### 核对通过、没有发现问题的对抗项
- **验签顺序**：
  - 篡改 `as_of` 到未来、改正文字节、改前版字节、缺 sidecar、sidecar 不是 JSON、body 不是 JSON，全部 FAILED，没有回退到旧快照或旧 loader。
  - 合法签名但 `as_of` 在未来，或批准时间晚于分析时间，按点时跳过。
  - 未来正式快照加旧快照并存时，返回 NORMAL_NO_DATA。
- **路径与符号链接**：body、sidecar、符号目录是符号链接，或正式文件在下一层目录，全部 FAILED。符号 `../revocations`、`DRAFTS`、`drafts`、`.`、`..`、`/`、空串都不会逃逸。drafts 目录在两种布局下都被排除。
- **撤销**：撤销最新版得到 FAILED；撤销前版则没有 delta；`revoked_at` 晚于分析时间时不生效；撤销目录不可读、是文件、是符号链接、记录缺字段、记录损坏、同名子目录，全部 FAILED。
- **密钥**：缺 key、key 太短、keyring 缺 key_id、keyring 不是合法 JSON、keyring 是列表，全部 FAILED。结果载荷里没有出现 key 明文， integrity 模块没有日志语句。
- **其他签名正文**：33 种畸形或带禁止字段的正文全部 FAILED，没有异常逃出 loader。嵌套 300 到 5000 层的签名正文正常，篡改后 FAILED。
- **veto 不变量**：四卡全高加确认事实，跑 3 种 delta 状态乘 8 种 veto，再分持仓和未持仓。没有任何结果进入被该 veto 封禁的阶段，例如首次大跌只封 ATTACK，结果是 confirm/ENTER。
- **缺数据与动作隔离**：
  - 研究快照缺失、NO_DATA、FAILED、STALE、LOW_CONFIDENCE 时，研究卡是 None，阶段是 observe/WAIT，不是 HOLD。显式 0 分保留为 0。
  - 发布者自报的 direction 或 delta 不驱动 `SCORE_DOWN`，只有已验证的 delta 才会。
  - 快照 API 输出里没有动作字段。时机变化只改时机卡和阶段，研究卡不变。
- **HTTP 边界**：`score_cards`、`research_score_change`、`unsupported_enums` 能穿过 `ReportResponse` 和 `TradeFlowCandidateDetail`。
- **旧报告**：列空且正文无载荷时返回 null。正文有载荷时回读，落库不变。未知枚举原样保留并加标记。GET 和 POST 之后旧行的落库值不变。
- **候选缺确认来源**：`positive_category_count`、价格边界、`observe_state`、顶层确认键都不会被借用，解析结果为空。
- **空数据与非计划日**：非计划日、远期日期返回 0 条或 no_data，不崩溃。
- **真实产物**：603127 v02 的 JSON、HMAC、MD，以及两份批准文件的 SHA-256，都与释放申请一致。正文通过候选的契约校验。代码、测试、前端里没有 603127 的引用，人工复盘证据没有被自动注入的路径。

## 未覆盖
- **HMAC 验签**：trusted key 在我的进程里不可得（只检查了是否存在，没有读 `.env`）。603127 v02 和 603629 v01 带key时的 HAS_DATA / REVOKED 结论是 unconfirmed。我验证了哈希与释放留证一致、正文通过契约校验、缺 key 时 fail-closed。
- **生产进程是否配置了 trusted key**：unconfirmed。
- **“272 条旧行”只读核对**：没有打开生产库，只用隔离库验证了同类行的行为。
- **真实回放**：同日候选、账户权限与预算、市场否决证据，以及正式 delta 的第二份快照，属于另行处理的证据门禁，本次不判定。
- **前端**：抽屉闪烁和详情失败时的表现是按代码路径和 HTTP 输出推出来的，没有做浏览器实测。
- **范围外文件**：`AGENTS.md`、`.zcode/`、`docs/DEVLOG.md` 等没有评价。入库时需要选择性暂存，工作树里还有其他任务的新文件。