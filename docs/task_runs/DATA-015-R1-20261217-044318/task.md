# DATA-015-R1 运行档案（涨停池 cn_astock 兜底失效补修）

## 1. 领卡（2026-12-17 04:43）

- 授权：卡是 2026-12-11 主会话根据侧会话交接起草的（交接编号 VA-A1），当时三条核对命令已实测复核；孟 2026-12-16 19:1x 说“……然后一直领卡继续做，到明天早上 9 点之前都一直领卡继续做。”UPSTREAM-1215-001 入库（`c9db030`、`5dd6937`）之后领这张。全程在 14:00–18:00 之外；不 push。
- 换序说明：解析器的 pick order 里这张卡排在最前（P2、无依赖）。验收里有一条“白天复跑三条核对命令”，夜里做不了；而它一旦领卡、候选留在工作树，后面的卡就没法做。所以本夜把它排到最后（已在卡上补记）。
- **本夜做到哪**：候选落地、门禁与变异、独立复审。验收里的“白天复跑三条核对命令”留到白天；在那之前不提交，卡的状态写明停在哪。
- `write-status` 记为 `in_progress — 2026-12-17 04:43 领卡（孟让连续领卡到 12-17 09:00）；本夜只做到候选通过独立复审，白天复跑三条核对命令之后才提交`（先在临时副本上试跑，只改这一行）。基线：`protected-before.txt`、`status-before.txt`。领卡时的 HEAD 是 `5dd6937`。

## 2. 事实、修法与范围（主会话；主会话的自述，不是证据）

- **事实**（2026-12-11 午夜实测，侧会话与主会话各做一遍，记录在 `docs/DEVLOG.md` 2026-12-11 条）：首选的东财 datacenter 报表 `RPTA_WEB_ZTZS_ZTPOOL` 已下线，两个日期都回 `9501 报表配置不存在`；兜底的 push2ex `getTopicZTPool` 按原参数回 `rc 102`——`ut` 残缺与缺分页参数是两个独立原因，只补一样分别是 102 与 205，两样都补才 `rc 0`。`data` 为 null 时 `d.get("data", {}).get("pool", [])` 抛 AttributeError，被内层 except 接住后返回 `ZT_POOL_FAILED`。接口返回的 `qdate` 恒为它最新可用的一天；请求日期晚于它时原样返回最新一天的池子。
- **修法**（五个文件）：
  1. `tradingagents/dataflows/providers/cn_astock_provider.py`：`get_zt_pool` 改成直接走 push2ex（请求形状与 AKShare 1.18.30 相同：完整 `ut`、`dpt=wz.ztzt`、`Pageindex=0`、`pagesize=10000`、`sort=fbt:asc`、`date`），删掉 datacenter 首选路径；模块级加 `_ZT_POOL_RETENTION_DAYS = 31` 与 `_zt_pool_day`。五种返回（这是第 1 轮候选的写法；原先写“四种”却列了五项，返工后的写法见第 5 节）：`rc` 非 0 或 `data` 不是字典 → `ZT_POOL_FAILED`（写明 `rc`）；请求日期晚于 `qdate` → `ZT_POOL_NORMAL_NO_DATA: 当日数据未更新（接口最新可用日是 …）`；空池且早于保留窗口 → `ZT_POOL_NORMAL_NO_DATA: 该日期早于接口的保留窗口（…）`；空池 → `ZT_POOL_NORMAL_NO_DATA: 当日无涨停股票（…）`；有数据 → `ZT_POOL_HAS_DATA: 涨停池（Eastmoney push2ex，共 N 只，数据日 {qdate}）：` 加最多 30 行。请求异常与非 JSON 响应体都是失败文案。
  2. `tradingagents/graph/data_collector.py`：`_infer_source_status` 加 `ZT_POOL_NORMAL_NO_DATA` / `ZT_POOL_FAILED` / `ZT_POOL_HAS_DATA` 三个标记（三行判断）。**为什么超出卡面字面的范围**：卡的执行约束写的是“核对 `data_collector._infer_source_status` 对新文案的分类”。核对结果：分类器对这三种标记没有显式判断，`ZT_POOL_NORMAL_NO_DATA` 的文字按兜底规则被判成 `HAS_DATA`。这是既有缺口，原先走不到（datacenter 下线后总是落进 FAILED）；本卡之后“当日数据未更新”会经常出现（盘前以当天为分析日时每次都是），不改就会把无数据报成有数据。所以补了分支，并在卡上补记。
  3. `tradingagents/dataflows/live_smoke.py`：`_smoke_single_endpoint` 原先只认 `LHB_NORMAL_NO_DATA`，涨停池的无数据文案会被报成 OK 且 `has_data=True`。卡面实现要点第 5 条要求把冒烟清单的 `cn_astock/zt_pool` 条目按新形状核对，核对时发现这一点，条件里加上 `ZT_POOL_NORMAL_NO_DATA`。
  4. `tradingagents/dataflows/fixture_replay.py`：两份 fallback 夹具的示例文字改成 push2ex 的形状（原来写的是已下线的 datacenter 报表）。
  5. `tests/test_data015_zt_pool.py`：`TestProviderZtPool` 整类重写（删掉只为 datacenter 写的用例），`TestLiveSmokeZtPool` 加一条。
- **没有动的**：`cn_akshare` 主路径与它的日期口径（`UPSTREAM-1211-001`）；`tradingagents/dataflows/source_catalog.py` 里 fallback 条目的 `fields`（`SECURITY_CODE` 等）与 `notes`（“东财 datacenter + push2ex …”）还是 datacenter 时代的描述——没有代码消费它们，不在卡面范围，报孟。`NO_PROXY` 是模块级共享字典，`requests` 在 `trust_env` 打开时会把环境里的代理设置就地并进调用方传入的字典（`all`、`no`、`ws`、`wss` 四个键），套件里只要有别的测试先发过一次没打桩的真实请求它就变了——既有行为，`http`/`https` 两个键仍是 `None`（这里原先接着写“不影响走直连”，第 1 轮复审指出不成立：环境里有 `ALL_PROXY` 时 requests 合并环境代理设置会删掉值为 None 的键，带 `proxies=NO_PROXY` 的请求实际走本机代理 127.0.0.1:7897，见第 5 节）；新用例因此只断言这两个键。

## 3. 原型验证（主会话的自述，不是证据；都在仓库外副本里做，输出在 `proto/`）

- 领卡前的复验（2026-12-17 03:57 至 04:01，HEAD `3fab0f9` 的干净副本）：五个源文件自更早那次验证以来没有变（`git diff --stat 68d622f HEAD -- …` 为空），用 `proto/patch_proto_r1.py.txt` 重新生成的五个目标文件与更早验证过的副本逐字节相同；卡的门禁 `225 passed`、`tests/test_data_p1_astock_live_smoke.py` `76 passed`、相关 26 个文件 `2 failed, 1762 passed`、10 个变异全部变红，数字与更早那次一致。领卡时 HEAD 已是 `5dd6937`，比复验时多的两个提交只动了 UPSTREAM-1215-001 的两个测试文件与文档。下面引用的 `proto/` 文件是这次复验的输出（改动前的基线是更早在未打补丁的副本上跑的，`proto/gate-baseline-r1.txt`）；副本本身在入库前后已删。
- 卡的门禁 `tests/test_data015_zt_pool.py tests/test_data_source_catalog.py tests/test_data_source_replay.py`：改动前 `211 passed`（`proto/gate-baseline-r1.txt`），改动后 `225 passed`（`proto/gate-copy-r1.txt`）。
- 相关 26 个测试文件（凡提到 `fixture_replay`、`_infer_source_status`、`get_zt_pool` 或 `live_smoke` 的，清单在 `proto/related-files-r1.txt`）：改动前 `2 failed, 1748 passed`（`proto/gate-baseline-r1.txt`），改动后 `2 failed, 1762 passed`（`proto/related-after-r1.txt`）；两条失败改动前后相同（`test_data025_research_report_sources.py::TestCLI::test_cli_fixture_dry_run`、`test_data027_research_source_smoke.py::TestCLI::test_cli_fixture_dry_run`，都是找不到名为 `python` 的可执行文件，TEST-HYGIENE-002 里的既有失败）。`tests/test_data_p1_astock_live_smoke.py` 76 条全过（`proto/gate-copy-r1.txt` 的第二段）。
- 变异（`proto/mutation-r1.txt`，`proto/mutate_r1.py.txt`），10 个全部变红：`ut` 用回残缺值；去掉 `pagesize`；请求日期晚于 `qdate` 时不再按“未更新”处理；`data` 为 null 不再是失败文案；采集器去掉 ZT_POOL 的三个判断；冒烟清单把无数据报成 OK；忽略保留窗口；日期带着横线发出去；任何空池都报“当日无涨停股票”；表头不写 `qdate`。
- 合跑时抓到并改掉的一处：新用例原先断言 `proxies` 等于 `{"http": None, "https": None}`，卡的门禁单跑是绿的，相关 26 个文件合跑时红——原因见第 2 节最后一条。改成只断言 `http`、`https` 两个键是 `None` 之后合跑全过。
- 目标文件：`round1/`（五个文件，指纹见 `round1/target-sha256.txt`），由 `proto/patch_proto_r1.py.txt` 对 HEAD 的文件做整段替换得到（每处断言旧文恰好出现一次）。

## 4. 实现工落地与守卫（主会话，2026-12-17 04:44 至 04:47）

- 实现工（`flash-worker`，沿用同一个子代理）按 `worker-brief-r1.md` 做了五次 `cp` 整体替换。返回第一行写的是“通过”（说明要求四选一，它没有按格式写），自称指纹与清单一致、卡的门禁 `225 passed`、冒烟清单 `76 passed`。它的返回是待核验声明，下面是主会话自己核对的结果。
- 守卫（04:45）：HEAD 仍是 `5dd6937`；暂存区 0 个文件；五个文件指纹与 `round1/target-sha256.txt` 逐行一致；`protected` 输出与 `protected-before-worker-r1.txt` 相同（`protected-after-worker-r1.txt`）；`git status` 相对领卡时只多了五个 ` M`（`status-after-worker-r1.txt`）。实现工又把临时目录的路径记在了 `/tmp/ta0015_w.txt`（`/tmp` 根目录），它自称已删，主会话核对确实不在了。
- 工作树门禁（04:45 至 04:46）：卡的门禁三个文件 `225 passed in 7.30s`，`tests/test_data_p1_astock_live_smoke.py` `76 passed in 23.32s`（`gate-worktree-r1.txt`）。`git diff --check` 无输出。卡的门禁（三个文件）是离线的；冒烟清单那个文件不是——`TestAcceptanceDataP1AstockLiveSmoke::test_max_three_symbols` 会打开 `TA_LIVE_DATA_SMOKE` 调真实的 `run_live_smoke`，一次运行 27 次外部请求尝试（这里原先写“两条门禁都是离线的”，是第 1 轮复审指出的不实之处，返工时改准；带这类用例的运行见第 5 节）。
- 范围指纹（`scope-before-review-r1.txt`，五个路径）：`DIGEST 34f83f8e820880bd2dcb7c78b98030a510171d130d4141e8dff154de5478fbde`。派复审时后端没有已建立的连接（这张卡改的四个生产文件在后端重启之前不会被加载）。
- 本夜不提交：复审 PASS 之后候选留在工作树，卡的状态改成“复审通过、待白天核对”；文档（运行档案、复审报告、DEVLOG、TASKS.md）单独提交。

## 5. 第 1 轮独立复审 FAIL 与返工（主会话）

- 报告 `docs/reviews/DATA-015-R1-20261217-r1-independent-review.md`（04:46 至 05:19），解析器原文 `FAIL P0=0 P1=0 P2=4 P3=4`（退出码 1；其中一条 P3 标为 unconfirmed）。复审返回后主会话核对（05:20）：HEAD 仍是 `5dd6937`、暂存区为空、五个文件指纹与 `round1/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r1.txt`，DIGEST `34f83f8e…`）、受保护文件相同（`protected-after-review-r1.txt`）、`git status` 只多了报告文件（`status-after-review-r1.txt`）。
- 四条 P2（返工都改了）：
  1. **响应认不出时归成正常而不是失败**（`cn_astock_provider.py`）：`qdate` 缺失或认不出而池非空时返回 `ZT_POOL_HAS_DATA`“数据日 未知”，“未更新”的判断静默失效；`pool` 不是列表（null、缺失、字典、字符串）时返回“当日无涨停股票”。
  2. **用例空转**（`tests/test_data015_zt_pool.py`）：“`rc` 非 0”只和 `data` 为 null 一起测，把 `str(rc) != "0"` 整条删掉门禁仍全绿；保留窗口常量改成 3 天门禁也仍全绿。
  3. **证据里的 vendor 写错**（`data_collector.py`）：涨停池由 cn_astock 兜底送到时，raw evidence 仍写 vendor=akshare、endpoint=stock_zt_pool_em。既有代码，但 HEAD 上兜底总是失败、走不到；本卡让兜底真能出数据之后它第一次成为线上可见的错标，与 DATA-015 的验收“fallback 成功显示 vendor=cn_astock”相反。
  4. **门禁不是离线的**：冒烟清单文件里的 `test_max_three_symbols` 每次运行 27 次外部请求尝试，相关 26 个文件里另有四条用例走真实请求（一次合计 61 次）；运行档案第 4 节“两条门禁都是离线的”对冒烟清单那条不成立，也与卡面“联网核对白天做一次并记录”相悖。
- 四条 P3：(1) `day = date.replace("-", "")` 挪到了 try 外面，`date` 不是字符串时方法直接抛 AttributeError；(2) `ZT_POOL_FAILED` 不在 `tradingagents/dataflows/interface.py` 的 `_STRUCTURED_FAILURE_MARKERS` 里，主路径与兜底都失败时 `route_to_vendor` 抛 RuntimeError，卡面要求写明的 `rc` 到不了情绪分析师和证据（既有行为，在卡面字面范围之外——这一条返工没有改，报孟）；(3) 卡面说 `qdate`“是接口最新可用日”，实现却把它写进表头当作池子的数据日，两句话至少有一句不对，只能白天联网核对（unconfirmed）；(4) 主会话把 `NO_PROXY` 记为“`http`、`https` 仍是 None，不影响走直连”，在本机不成立——环境里有 `ALL_PROXY` 时 requests 的 `merge_setting` 会删掉值为 None 的键，选中的代理是 `http://127.0.0.1:7897`；白天的三条核对命令用 `curl --noproxy`（直连），与代码在这台机器上的实际路径不一致（这一条返工没有改代码，文档已改准）。
- **联网这件事，如实记**：
  - 复审员自报违反了“不访问网络”：派发说明要它重跑冒烟清单与相关 26 个文件，而这两组里有上面说的既有联网用例；它前 8 次不带护栏跑，之后两次“带护栏”的重跑因为护栏放行回环地址（本机代理在 127.0.0.1:7897）也没拦住，另有一个护栏自检脚本发了 2 次真实请求；合计约 370 次（按后来硬护栏逐条拦下的记录推算），是否都到达对端无从确认。目标全是公开行情端点（东财七个域名、巨潮的 POST、腾讯、财联社、雪球、同花顺、深交所、新浪），含 `push2ex.eastmoney.com/getTopicZTPool`；没有模型厂商。最后它用硬护栏（清掉代理变量）重跑了三条门禁，结果与之前一致；探针都在真护栏下跑。
  - 主会话与实现工自己也有份，而且事先不知道：第 3 节的原型验证与第 4 节的工作树门禁里，带冒烟清单文件的运行 4 次（副本 c、副本 f、实现工在工作树、主会话在工作树），带相关 26 个文件的运行 5 次（副本 c 两次、d、e 的基线、f）；按复审员逐条拦下的记录折算，约 108 + 305 = 413 次请求尝试，目标同类，同样没有模型厂商。这与主会话自己写的“夜里不做联网核对”相悖。返工之后的所有运行都带 `guard/nonet_plugin.py`（socket 级护栏，导入时自测）。
  - 复审员另报告：它往 `/tmp/.__x` 写过一个临时文件，随即删除。
- 文档里复审员指出的三处：返回“分四种”实际列了五种；派发说明把 TASKS.md 的换序与范围补记算进未提交 diff（实际已在 HEAD，未提交的只有状态行）；第 4 节的“两条门禁都是离线的”（已在原处改准）。
- 复审员独立做的、与主会话结论一致或补足的：基线 211 / 76 / 1748 与候选 225 / 76 / 1762 都对上；主会话的 10 个变异全部变红，另加 11 个（URL、dpt、sort、Pageindex、proxies、timeout、Referer、User-Agent、pool 截断、未更新文案、qdate 带横线不处理）全部变红；请求形状与已安装的 AKShare 1.18.30 逐项一致（参数是六个，派发说明写七个）；五种返回的分类都对；HEAD 对照：同一段无数据文案在 HEAD 上被判成 HAS_DATA、冒烟报 OK 且有数据；采集器三个判断的位置（排在 RATINGS、REPORT、BUYBACK、FUND_FLOW、MARGIN 之后，LHB、公告和通用规则之前）；既有用例除 `TestProviderZtPool`、`TestLiveSmokeZtPool` 外一条断言没变；`cn_akshare_provider.py` 没改。它顺带指出一处没有用例的行为变化：涨停池明细里出现 error、不可用、获取失败这类字样（比如股票简称）时，HEAD 会判成 FAILED，现在因为显式判断在前判成 HAS_DATA——方向是对的。
- **返工（规则内的第 1 轮）**，三个文件相对第 1 轮候选有改动（`live_smoke.py`、`fixture_replay.py` 不变）：
  1. `cn_astock_provider.py` 的 `get_zt_pool` 改成认不出就失败：请求日期不是纯日期写法（含 None、带尾巴的字符串）→ `ZT_POOL_FAILED`“请求日期认不出”，不发请求；`qdate` 读不出来 → `ZT_POOL_FAILED`“响应里没有可识别的数据日”；`pool` 不是列表或有不是对象的项 → `ZT_POOL_FAILED`；只有 `qdate` 等于请求日期才返回 `ZT_POOL_HAS_DATA`；请求日期早于 `qdate` 而池非空 → `ZT_POOL_FAILED`“接口返回的数据日与请求日期不一致”（这是复审员对那条 unconfirmed P3 给的稳妥做法：两种口径下都不会把别的日子的池子当成当天）；请求日期早于 `qdate` 而池为空 → 照旧按保留窗口分“当日无涨停股票”与“早于接口的保留窗口”。`_zt_pool_day` 放宽到认 `20261216 00:00:00` 这种带钟点的写法（只取开头八位日期），其余照旧。
  2. `data_collector.py` 的 `build_raw_evidence` 给 `zt_pool` 加一个分支，与 lhb、announcements 等一样：有当前提供方的结果时 vendor 写实际命中的那一家（`provider_hits`）。结果：vendor=cn_astock、endpoint=`push2ex.eastmoney.com/getTopicZTPool`（目录里登记的兜底端点）、fallback_from=cn_akshare。这一处超出卡面字面的“只改 cn_astock 的涨停池兜底、相关测试与冒烟清单”，已在卡上补记。
  3. `tests/test_data015_zt_pool.py`：删掉钉住 fail-open 路径的 `test_missing_qdate_still_answers`，新增 19 个用例（`rc` 非 0 且数据看起来可用、`qdate` 读不出来的四种、`qdate` 带钟点、`pool` 不是列表的四种、`pool` 里有不是对象的项、请求日期认不出的五种、别的日子的池子、更早日期的空池、保留窗口的边界 31 天与 32 天），参数化分类用例加两行（`qdate` 缺失、`pool` 为 null 都是失败文案、触发降级），新增 `TestRawEvidenceNamesTheVendorThatAnswered` 三条（兜底命中、兜底的“未更新”文案、主路径命中不变）。

## 6. 返工后的验证（主会话，仓库外副本 `ta-proto-data015r2.hS4kNB`，用 `git archive HEAD` 干净导出后打第 1 轮、第 2 轮补丁；主会话的自述，不是证据）

- 第 2 轮候选的五个文件与指纹在 `round2/`，由 `proto/patch_proto_r1.py.txt` 再加 `proto/patch_proto_r2.py.txt` 得到。
- 卡的门禁（三个文件，本身离线）：`248 passed`（第 1 轮 225；`proto/gate-copy-r2a.txt`）。
- 冒烟清单文件带护栏（`-p nonet_plugin`）：`76 passed`，拦下 27 次外连尝试（`proto/gate-copy-r2b.txt`）。
- 相关 26 个文件带护栏：`2 failed, 1785 passed`，两条失败与改动前相同，拦下 62 次外连尝试（`proto/related-after-r2.txt`）。
- 变异（`proto/mutation-r2.txt`，`proto/mutate_r2.py.txt`）21 个全部变红：第 1 轮的 9 个（M01 至 M08、M10）在新代码上重跑；复审员存活的几个——不看 `rc`（N01，`test_nonzero_rc_is_a_failure_even_when_the_data_looks_usable` 红）、保留窗口改成 3 天（N02，`test_retention_window_edge` 红）、`pool` 不是列表当空池（N03，4 条红）、`qdate` 读不出时拿请求日期顶替（N04，5 条红）、请求日期不检查（N05，5 条红）与只拒 None（N06，1 条红）；新增分支各一个——别的日子的非空池当成当天（N07）、不检查对象项（N08）、`qdate` 回到只认八位数字（N09）、去掉证据里的 vendor 分支（N10，3 条红）、失败文案不再像失败（N11）、请求日期早于 `qdate` 不比较（N12）。M03 第一次因为锚点缩进写错没有打上，改正后单独重跑：4 条红（`proto/mutation-r2-m03.txt`）。还原后 `248 passed`。
- 没有做的：白天的那三条核对命令；`push2ex` 盘中与收盘后的表现；`qdate` 的真实格式与“请求更早的交易日时它等于什么”（决定 N07 那条分支在线上会不会经常触发）。另有两处主会话自己看到、没有动的：池超过 30 只时只列前 30 行、表头写的是总数（与第 1 轮相同，复审员没有提）；`rc` 是浮点 `0.0` 这类不是整数 0 也不是字符串 `"0"` 的写法会被当成 `rc` 非 0（认不出就失败，偏保守）。主会话在副本里带护栏试过的形状：`qdate` 是整数、带钟点都读得出；`pool` 是空字典、`data` 是列表、`rc` 缺失都是失败文案；请求日期带前后空白或换行能读出，带钟点被拒。

## 7. 返工后的实现工落地、守卫与派复审前的核对（主会话，2026-12-17 05:35 至 05:38）

- 实现工（同一位，`SendMessage`）按 `worker-brief-r2.md` 做了三次 `cp` 整体替换（provider、collector、tests），返回 PASS：指纹与 `round2/target-sha256.txt` 一致，卡的门禁 `248 passed in 10.40s`，冒烟清单带护栏 `76 passed in 18.94s`、`TA_NONET_GUARD: blocked attempts = 27`，没有出网；它返回里把“早于接口的保留窗口”写成了“未更新”，是它的转述不准，以代码为准。
- 主会话核对（05:37）：HEAD 仍是 `5dd6937`、暂存区为空、五个文件指纹与 `round2/target-sha256.txt` 逐行一致、受保护文件前后一致（`protected-after-worker-r2.txt`）、`git status` 前后相同（`status-after-worker-r2.txt`）。
- 工作树门禁，两条都带护栏（`gate-worktree-r2.txt`）：卡的门禁 `248 passed in 10.29s`、拦下 0 次；冒烟清单 `76 passed in 18.91s`、拦下 27 次。`git diff --check` 无输出。
- 范围指纹（`scope-before-review-r2.txt`，五个路径）。相关 26 个文件带护栏的结果是副本里的 `proto/related-after-r2.txt`（`2 failed, 1785 passed`，拦下 62 次），工作树里没有跑。
- 派第 2 轮复审（规则允许的最后一轮）：说明在 `reviewer-brief-r2.md`，所有 pytest 命令都要求带 `-p nonet_plugin`。

## 8. 第 2 轮独立复审 PASS，停在安全点（主会话，2026-12-17 06:06）

- 报告 `docs/reviews/DATA-015-R1-20261217-r2-independent-review.md`（05:37 至 06:05），解析器原文 `PASS`（退出码 0），P0=0、P1=0、P2=0、P3=3。复审返回后主会话核对（06:06）：HEAD 仍是 `5dd6937`、暂存区为空、五个文件指纹与 `round2/target-sha256.txt` 相同、范围指纹与派复审前相同（`scope-after-review-r2.txt`，DIGEST `c286106d…`）、受保护文件相同（`protected-after-review-r2.txt`）、`git status` 只多了报告文件（`status-after-review-r2.txt`）。
- 三条建议级，按规则没有改码（范围指纹一变结论就作废）：
  1. 运行档案第 2 节还留着第 1 轮指出的两句话（“四种返回”后面列了五种；“`http`/`https` 两个键仍是 None，不影响走直连”），而别处都写“文档已改准”——停点前已在原处改准（第 2 节第 1 条与最后一条）。
  2. 第 2 轮派发说明把登记里的“换序、范围”补记算进未提交 diff，与第 1 轮派发说明同一处走样：`git diff -- docs/TASKS.md` 只有三处（状态行、登记行末尾追加的返工补记 (3)(4)、新增的复审记录），(1)(2) 已在 HEAD（提交 `c9db030`）。派发说明是历史记录，没有改，在这里更正。
  3. “认不出就失败”只做到“项是对象”这一层：`pool` 里的项没有 `c`、`n`、`zdp`、`lbc` 这些键时（空对象、字段改名）仍返回有数据，表头写“共 N 只”，明细是空行，`record_count`=N。接口字段一旦改名，情绪分析师会拿到“共 N 只”加 N 行空白、证据记成 HAS_DATA。复审员建议项里读不出代码时按认不出生成失败文案。这一条没有改：要改就得再复审一轮，规则里的两轮已经用完；报孟定（白天核对之后、入库之前要不要特批一轮）。
- 复审员独立做的：三条门禁全部带护栏（卡的门禁 248 passed 拦下 0 次；冒烟清单 76 passed 拦下 27 次；相关 26 个文件 2 failed, 1785 passed 拦下 62 次），另外 unset 了六个代理环境变量；拦下的 27 次与 62 次逐条归属到五条既有用例（冒烟清单 27；`test_hk001_market_boundary.py` 两条 17 加 16；`test_data014_policy_news_fixture.py` 1；`test_data_collection_completion.py` 1），候选新增或改动的用例外连尝试为 0；`test_data024_fund_flow_source_probe.py::TestCli` 四条会派生不带护栏的子解释器，加 `sitecustomize` 护栏后主进程与子进程都装上了、拦截 0 条；基线 211 → 248 对上；分类表探针（整数、浮点、带钟点、带时区的 `qdate` 都读得出；`rc` 为 0.0、False、缺失是失败；`data` 为 []、{}、null 是失败；`qdate` 为斜杠写法、14 位、毫秒时间戳、布尔、列表读不出；`pool` 为字典、缺失、元组、[None] 是失败；请求日期十一种写法被拒且不发请求，带首尾空白、换行、整数能读出）；证据里的 vendor 用采集器真实的 `_run_bounded_fetch` 验证（兜底回正常池 vendor=cn_astock、endpoint=`push2ex.eastmoney.com/getTopicZTPool`、fallback_from=cn_akshare；“未更新”“空池”“保留窗口”同样；主路径正常时 cn_akshare / stock_zt_pool_em / None；两条路都失败时 FAILED、vendor 为空、error 是 RuntimeError 文案）；别的键在 32 种组合里只有 zt_pool 不同；HEAD 对照（请求日更新而接口回别的日子的池子、`qdate` 缺失时 HEAD 返回 HAS_DATA；pool 为 null 或空池时 HEAD 的无数据文案被判成 HAS_DATA）；变异 56 个，48 个变红——第 1 轮存活的五个逐个确认现在变红，主会话说的 21 个各做了一个等价全部变红；存活的 7 个是等价变异或方向保守（C05：明细含 error、不可用、获取失败字样时判 FAILED，偏保守，第 1 轮提过仍没有用例）；既有用例除 `TestProviderZtPool`、`TestRawEvidenceNamesTheVendorThatAnswered`、`TestLiveSmokeZtPool` 外逐函数相同；文档数字 248、76、27、1785、62、21、211 都对上，“认不出就失败”那段与代码逐条对得上。
- 复审员对那条取舍的判断：“只在 `qdate` 等于请求日期时返回有数据”可以接受——代价只落在“AKShare 已经失败、分析日早于最新交易日、池非空”这一种情况，结果是失败而不是错标；白天核对时应请求一个窗口内的过去交易日：`qdate` 等于请求日，这条规则在线上不触发；等于最新日而池非空，就要在“失败”与“写明无法确认数据日的无数据文案”之间再定。
- 复审员指出的数字出入：“复审员存活的 6 个”里，第 1 轮报告点名的存活变异是 5 个（N04 对应的那条第 1 轮是被 `test_missing_qdate_still_answers` 拦下的），另有 2 个等价的；联网账的 9 次运行只能从存档输出里对上 4 次（副本 c、d 与实现工在工作树的运行没有存档输出），所以“约 413 次”是折算，无法证实或证伪；26 个文件的拦截次数随整轮时限浮动（它数到 62，第 1 轮复审员记 61）。另：`tests/test_data015_zt_pool.py` 里“整数 `qdate` 能读出”与“字符串 "0" 被接受”两个行为有用例之外的探针证据、没有用例。
- 复审员自己报告的过程偏差：为了看 `dry-run` 的输出，把输出重定向到 `/tmp/.ta_dryrun_out_<pid>`（`/tmp` 根目录），看完即删；在工作树里跑了一次只读的 `task_dependency_resolver.py dry-run`。本轮没有网络违规。
- **停点**：候选留在工作树（五个文件未提交，范围指纹 `c286106d…`），卡的状态写明“复审通过、待白天核对”；文档单独提交（`round1/`、`round2/` 的整文件副本这次保留——代码还没进版本库，它们是备份；入库时再去掉）。
- 文档提交记录：提交 `b49ded5`（本地，未 push；HEAD 比 `myfork/local/tradingagents-custom` 多 16 个提交）。暂存的 58 个路径都在 `docs/` 下（两份复审报告、运行档案、DEVLOG、TASKS.md）；五个代码文件没有暂存、没有提交，仍在工作树，范围指纹与第 2 轮复审前相同（DIGEST `c286106d…`）。`task_dependency_resolver.py dry-run`（在临时副本上跑）无阻断问题。入库后只读核对：HEAD `b49ded5`，工作树里是五个未提交的代码文件加两个别人留下的未跟踪文件。（`status-after-docs-commit.txt`）白天要做的事：(1) 复跑三条核对命令（`curl --noproxy '*'`），结果记进本档案；(2) 请求一个保留窗口内的过去交易日，看 `qdate` 等于请求日还是最新日；(3) 看盘中与收盘后 `qdate` 的表现；(4) 核对无误后入库（五个文件加运行档案收尾），入库前再比对一次范围指纹。后台重启会直接加载工作树里的这五个文件——白天核对之前不要重启后端。

## 9. 白天核对：三条命令复现，另查出第 2 轮候选的一条规则与事实不符（主会话，2026-12-18 11:02 至 11:35；原始输出在 `proto/daytime-*`）

- **授权与范围**：孟 2026-12-18 11:0x 说“白天复跑 DATA-015-R1 的三条 curl”。用户本人直接交代的任务，不在每天 14:00–18:00 的限制之内。联网只对东财两个公开数据端点发 GET，不调用模型：`curl` 39 次（`--noproxy '*'` 直连 38 次：11:09:37 至 11:10:19 共 24 次，11:14:10 至 11:14:35 共 14 次；11:18:06 按后端进程的环境经本机代理 1 次），另在仓库外副本里用候选代码的真实方法发 14 次（第 2 轮候选 7 次、第 3 轮候选 7 次）；合计 53 次。收盘后（15:06 之后）后台再采 3 次，结果追加在本节末尾。
- **三条核对命令全部复现**（`proto/daytime-check-20261218.log.txt` 是每条命令与元信息——入库时加了 `.txt` 后缀，避开 `.gitignore` 的 `*.log`，两份复审派发说明与响应体文件头里写的 `daytime-check-20261218.log` 指的就是它；`proto/daytime-bodies-20261218.txt` 是响应体原文，白天 39 个、收盘后补 3 个，`proto/daytime-summary-20261218.txt` 是逐个响应的 `rc`、`qdate`、池子只数与代码清单；脚本在 `proto/daytime_*.txt`）：
  1. datacenter 报表 `RPTA_WEB_ZTZS_ZTPOOL`（HEAD 里 `get_zt_pool` 的首选路径，`_eastmoney_datacenter` 的参数形状），两个日期（12-18、12-17）都是 HTTP 200、`{"version":null,"result":null,"success":false,"message":"报表配置不存在,RPTA_WEB_ZTZS_ZTPOOL","code":9501}`，两次响应体逐字节相同。
  2. push2ex `getTopicZTPool` 按 HEAD 的原参数（`ut=7eea3edcaed734bea9tele`、`dpt=wz.ztzt`、`Ession`、`date`）：`rc 102`，`data` 为 null。只把 `ut` 换成完整值仍是 `rc 102`；只补 `Pageindex=0&pagesize=10000&sort=fbt:asc` 是 `rc 205`；两样都补才 `rc 0`。
  3. 两样都补（`Ession` 留着）与候选代码的请求形状（不带 `Ession`，`sort` 的冒号编成 `%3A`）都是 `rc 0`。
- **`qdate` 的真实口径**（决定第 2 轮那条规则在线上会不会误判）：以最新日 12-18 为准，**任何请求日期 `qdate` 都回 `20261218`**（JSON 整数，不是字符串；盘中 11:09 就已经是当天），而 **`pool` 是所请求那一天的池子**：
  | 请求日期 | `rc` | `qdate` | 池子只数 |
  |---|---|---|---|
  | 20261218（当天，盘中 11:09:48） | 0 | 20261218 | 41 |
  | 20261217 / 20261216 / 20261215 / 20261214 | 0 | 20261218 | 48 / 32 / 40 / 50 |
  | 20261213（周日）/ 20261212（周六） | 0 | 20261218 | 0 / 0 |
  | 20261211 / 20261204 | 0 | 20261218 | 57 / 37 |
  | 20261210 / 20261209 / 20261208 / 20261207 | 0 | 20261218 | 59 / 53 / 108 / 51 |
  | 20261203 / 20261202 / 20261201 / 20261130 | 0 | 20261218 | 88 / 85 / 65 / 226 |
  | 20261127 / 20261126 / 20261125 / 20261124 / 20261123 / 20261120 / 20261118 / 20261117 / 20261116 / 20261113 / 20261016 | 0 | 20261218 | 全是 0 |
  | 20261221 / 20261225 / 20270101（未来日期） | 0 | 20261218 | 41 / 41 / 41，代码清单与当天 11:09 那次完全相同 |

  池子确实是“所请求那一天”的，有三条证据：(a) 14 个过去交易日各回一个不同的池子，只数互不相同，与当天池子的代码重叠很小（12-04 是 0/37，12-16 是 2/32，12-17 是 11/48，11-30 是 7/226）；(b) 同一只股票的连板数逐日递增——002045 国光电器在 12-16、12-17、12-18 的池子里分别是连板 1、2、3，600376 首开股份是 3、4，000586 汇源通信在 12-17、12-18 是 2、3（`proto/probe-r3-candidate-20261218.txt`）；(c) 请求 12-10 回 59 只，与 2026-12-11 午夜那次（当时最新日就是 12-10）记下的“最新一天的池子（59 只）”对得上。所以卡面那句“`qdate` 是接口最新可用日，不是所请求的日期”是对的；第 1 轮复审那条标为 unconfirmed 的 P3（实现把 `qdate` 写进表头当数据日）到此了结：`qdate` 不是数据日，数据日是请求日期。
- **保留窗口**：以 12-18 为最新日，最早有数据的一天是 11-30（把 12-18 算作第 1 个交易日，它是第 15 个），11-27 及更早都是空池。只观察到这一次，接口按什么规则截断（交易日个数还是别的）没有定。第 2 轮候选里 `_ZT_POOL_RETENTION_DAYS = 31`（自然日）偏大：21 至 31 个自然日前的交易日拿到的是“当日无涨停股票（非交易日或盘后未更新）”，而真实原因是接口不再保留。
- **盘中表现**：`qdate` 盘中就是当天，池子是实时快照——当天池子在 11:09:48 是 41 只，11:14:35 是 42 只，11:18:06 是 42 只，11:19:15 与 11:33:52 都是 43 只，代码清单逐次略有出入。收盘后的采样见本节末尾。
- **代码的真实路径**：后端进程（pid 83925）的环境里带着 `ALL_PROXY`、`HTTP_PROXY`、`HTTPS_PROXY` 等变量，本机代理在 127.0.0.1:7897 上监听，所以 `requests.get(..., proxies=NO_PROXY)` 实际走代理（第 1 轮复审的 P3）。经代理那一次请求（11:18:06）同样 `rc 0`、`qdate 20261218`、42 只；两次用候选代码真实方法发的 14 次请求也都拿到了数据。也就是说，白天核对用直连、线上走代理，两条路都通。
- **第 2 轮候选在真实接口上的表现**（`proto/probe-r2-candidate-20261218.txt`，HEAD 导出加第 2 轮候选的副本，`python -S` 启动以避开 editable 安装的导入钩子，探针 `proto/probe_candidate.py.txt`）：请求 `2026-12-18` 回有数据（43 只，数据日 2026-12-18）；请求 `2026-12-17`、`2026-12-16`、`2026-11-30` 都回 `ZT_POOL_FAILED: …接口返回的数据日（2026-12-18）与请求日期（2026-12-17）不一致…`——把合法数据当成了失败，文案说的事实也不成立；`2026-12-13`（周日）与 `2026-11-27` 都回“当日无涨停股票（非交易日或盘后未更新）”（后者是交易日，真实原因是超出保留范围）；`2026-12-21` 回“当日数据未更新”（对）。
- **线上什么时候会请求过去交易日**：分析日默认取市场当天（`api/main.py` 的 `_resolve_analysis_trade_date`），只有显式传 `trade_date`、或在问题里把某一天点名为分析日时才会是过去日；定时任务在非交易日退到上一个交易日（`_resolve_scheduled_trade_date`），那种情况下请求日与接口最新日相同。所以误判只在“显式指定过去交易日、且 AKShare 一路失败”时触发——范围不大，但用户走得到，而且第 2 轮复审员对那条取舍的判断本来就以这次核对为准：等于最新日而池非空，要再定。
- **决定：不按第 2 轮候选入库，做第 3 轮返工**。复审员给的两个选项是“失败”与“写明无法确认数据日的无数据文案”；这次核对多查出一件事——池子就是请求那一天的——所以有第三种做法，也就是卡面实现要点第 2 条原本的写法：`qdate` 只用来判断“请求日晚于接口最新可用日”，池子的数据日写请求日期。主会话认为这在本卡范围之内（没有新增文件，还是那五个路径），不需要孟先定；但范围指纹会变，第 2 轮的 PASS 作废，返工后要再过一轮独立复审。
- **第 3 轮候选**（五个文件与指纹在 `round3/`；相对第 2 轮改了三个文件，`data_collector.py` 与 `live_smoke.py` 逐字节不变；由 `proto/patch_proto_r3.py.txt` 对第 2 轮候选做整段替换得到）：
  - `cn_astock_provider.py`：删掉 `_ZT_POOL_RETENTION_DAYS` 与“请求日早于 `qdate` 且池非空 → 失败”“早于保留窗口 → 无数据”两段；空池统一一句不猜原因的文案 `ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（非交易日、早于接口保留范围的日期、当日确实没有涨停股，接口都返回空池）。`；表头的数据日写请求日期。请求日期校验、请求形状、`rc` 与 `data` 的判断、`qdate` 读不出就失败、`pool` 不是列表或有不是对象的项就失败、请求日晚于 `qdate` 的“当日数据未更新”，都与第 2 轮相同。
  - `tests/test_data015_zt_pool.py`：`TestProviderZtPool` 里六处断言或名字跟着改，参数化分类用例加两行（过去交易日非空池 → HAS_DATA；过去交易日空池 → NORMAL_NO_DATA），删掉钉 31 天常量的 `test_retention_window_edge`，“别的日子的池子不当成当天”换成 `test_pool_for_an_earlier_trading_day_is_shown_as_that_day`，冒烟清单用例里的空池样例文字换成新文案。
  - `fixture_replay.py`：空池夹具的示例文字与描述。
- **第 3 轮候选在副本里的验证**（HEAD `0e34f7d` 用 `git archive` 干净导出后放入第 3 轮五个文件；主会话的自述，输出在 `proto/`；每条 pytest 都带 `-p nonet_plugin`，输出里有 `TA_NONET_GUARD: effective`）：卡的门禁 `249 passed`、拦下 0 次（`proto/gate-copy-r3.txt`）；冒烟清单 `76 passed`、拦下 27 次（`proto/smoke-copy-r3.txt`）；相关 26 个文件 `2 failed, 1786 passed`、拦下 62 次，两条失败与改动前相同（`proto/related-after-r3.txt`）；五个文件 `py_compile` 通过。变异（`proto/mutation-r3.txt`，`proto/mutate_r3.py.txt`）22 个全部变红、还原后 `249 passed`：第 2 轮里还适用的 17 个（M01 至 M06、M08、M10、N01、N03 至 N06、N08 至 N11），加第 3 轮新增分支的 5 个——请求日不等于 `qdate` 就报未更新（Q01，4 条红）、表头用 `qdate` 当数据日（Q02，1 条红）、空池不再拦下（Q03，5 条红）、空池用有数据的标记（Q04，5 条红）、空池文案像失败（Q05，5 条红）。第 2 轮的 M07、N02、N07、N12 针对的代码已经删掉，不再适用。
- **第 3 轮候选在真实接口上的表现**（`proto/probe-r3-candidate-20261218.txt`）：`2026-12-18` 回有数据 43 只；`2026-12-17`、`2026-12-16`、`2026-11-30` 回有数据 48、32、226 只，数据日都是请求日期；`2026-12-13`（周日）与 `2026-11-27` 回新的空池文案；`2026-12-21` 回“当日数据未更新”。
- **这次核对带出来、没有在本卡处理的事**（报孟）：(1) 盘中拿到的是实时快照，表头只写“数据日 2026-12-18”，没有说明未定型——主路径（AKShare）也是这样，属于 `UPSTREAM-1211-001`（proposed）要定的口径；(2) 保留范围实测约 15 个交易日，卡面写的“约一个月”不准（已在新文案里改成“早于接口保留范围的日期”，不写天数）；(3) 明细里涨跌幅是接口原值（如 `9.967320442199707%`），没有取整——与 HEAD 相同，不在本卡范围；(4) 探针第一次运行时 `tradingagents` 解析到了真仓库（editable 安装的导入钩子；命名空间包，没有 `__init__.py`），探针开头的断言把它拦下、没有发请求；改成 `python -S` 并把副本路径放在 `sys.path` 最前之后才跑。写探针时照这个做。
- **收尾时的三个采样（收盘后）**：原定 15:06 之后采，孟 12:1x 说“高峰期的话停止开发 你记一下”，改到 18:05 之后采，结果另补。

## 10. 第 3 轮实现工落地、独立复审 FAIL，停在安全点（主会话，2026-12-18 11:38 至 12:40）

- 实现工（同一位，`SendMessage`）按 `worker-brief-r3.md` 做了三次 `cp` 整体替换（provider、tests、fixture_replay），返回 PASS。主会话核对（11:40 至 11:42）：HEAD 仍是 `0e34f7d`、暂存区为空、五个文件指纹与 `round3/target-sha256.txt` 逐行一致、受保护文件前后一致（`protected-after-worker-r3.txt`）、`git status` 前后只多了主会话写的文档（`status-after-worker-r3.txt`）；五个文件里没有 `_ZT_POOL_RETENTION_DAYS`、保留窗口、不一致、当日无涨停股票的残留。工作树门禁带护栏（`gate-worktree-r3.txt`）：卡的门禁 `249 passed in 10.35s`、拦下 0 次；冒烟清单 `76 passed in 18.81s`、拦下 27 次。`git diff --check` 无输出。
- 范围指纹 `2066fa01…`（`scope-before-review-r3.txt`）。派第 3 轮复审（11:48，全新上下文的 `independent-reviewer`）：说明在 `reviewer-brief-r3.md`。
- 第 3 轮独立复审（11:48 至 12:31）FAIL，P2=1、P3=2，解析器原文 `FAIL P0=0 P1=0 P2=1 P3=2`（退出码 1），报告 `docs/reviews/DATA-015-R1-20261218-r3-independent-review.md`（`cp` 子代理输出原文，逐字节相同）。复审返回后主会话核对（12:36 至 12:40）：HEAD 仍是 `0e34f7d`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r3.txt`）、`git status` 只多了报告文件（`status-after-review-r3.txt`）；受保护文件只有 `tradingagents.db-wal` 的修改时间变了（12:33:41）——孟 12:12:49 起在跑 000811.SZ 的分析（库里有 running 的报告，后端有连接），线上服务的正常写入，不是红线事件。
- 复审员的结论：第 3 轮独立复审（2026-12-18 11:48 至 12:31）FAIL，P2=1、P3=2，解析器原文 `FAIL P0=0 P1=0 P2=1 P3=2`，报告 `docs/reviews/DATA-015-R1-20261218-r3-independent-review.md`。复审前后的守卫：HEAD、暂存区、范围指纹 `2066fa01…` 一致，`git status` 只多了报告文件；受保护文件只有 `tradingagents.db-wal` 的修改时间变了（孟 12:12 起在跑 TA 分析，线上服务的正常写入）。复审员认可第 3 轮的核心取舍，另做了连板数链条核验（11-30 至 12-18 的 14 次相邻交易日过渡、815 个池子项，零违例；168 只连板数递增的股票当日价除以前一日价是 1.10 或 1.20），并把存档的 31 个响应体分别喂给第 2 轮与第 3 轮的 provider 副本做了对照（第 2 轮把 14 个过去交易日全部判成失败，第 3 轮 15 个有数据、13 个空池、3 个未更新）。判 FAIL 的是一条用例缺口：存档的 34 个 `rc` 为 0 的响应里 `qdate` 全是 JSON 整数，而用例里 24 处 `qdate` 夹具全是字符串；把 `_zt_pool_day` 改成只认字符串，卡的门禁仍 249 passed，喂入 31 个存档响应全部变成失败文案——第 2 轮复审点过、运行档案第 8 节记了“有用例之外的探针证据、没有用例”，第 3 轮改了同一个测试类却没有补。两条建议级：表头总数与只列前 30 行没有用例（复审报告里写“存档的 15 个交易日里 13 个池子超过 30 行”，第 4 轮复审员更正为 15 个全部超过）；docstring 把没有观察到的情形写成了事实（“当日没有涨停股也回空池”、保留长度“两三周”）。未覆盖里值得记的：盘前 `qdate` 何时翻到当天没有观察，如果开盘前 `qdate` 已是当天而池子仍是前一交易日的，现在的代码会把它标成当天（没有证据表明接口会这样回；复审员建议挑一个交易日在 09:00 至 09:35 之间采三次，或者加固成“请求日等于 `qdate`、本机时间早于集合竞价、池子非空时按未更新处理”）；卡面实现要点第 2 条的字面与代码已不一致，建议入库时改准；第 2 轮那条“`pool` 里的项缺键时仍返回有数据”仍成立（存档的 1288 个池子项四个键齐全）。本轮没有网络违规。
- 复审员自报的过程偏差：第 3 条门禁第一次调用时 zsh 把文件清单当成一个参数（退出码 4、没有跑用例，护栏生效、拦下 0 次），改正后重跑；自己写的归属插件有一次开头断言失败、没跑到用例。两次都没有联网；临时副本已删；真实工作树里只执行过 git 的只读命令与 grep。
- **停点**：第 3 轮候选留在工作树（五个文件未提交，范围指纹 `2066fa01…`），第 3 轮复审 FAIL 已记录。孟 12:1x 说“高峰期的话停止开发 你记一下”，当时他 12:12 起在跑 TA 分析（同一个额度池，不派子代理）：14:00–18:00 停工，18:05 之后续工——返工（规则内的第 1 轮：补整数 `qdate` 的用例、补 30 行上限与表头总数的用例、改准 docstring、补缺键项的失败文案）、再复审，通过才入库。返工清单（主会话拟定，未做）：(1) `qdate` 是 JSON 整数的用例（参数化一行或单独一条，钉住 `_zt_pool_day` 对整数输入的读取）；(2) 表头写池子总数、明细只列前 30 行的用例；(3) docstring 只写观察到的事；(4) 第 2 轮那条建议级——`pool` 里的项读不出代码时按认不出生成失败文案（这一轮反正要再复审，顺手补上）；(5) 入库时把卡面实现要点第 2 条改准，并给 `UPSTREAM-1211-001` 补上白天的观察。


## 11. 停工、收盘后采样与第 4 轮返工（主会话，2026-12-18 12:40 至 18:25）

- **停工**：孟 12:1x 说“高峰期的话停止开发 你记一下”，当时他 12:12:49 起在跑 000811.SZ 的分析。主会话 12:40 停工（记忆里记下这条规则；原定 15:06 的收盘后采样会让后台任务在高峰段把主会话唤醒，已停掉），留了一个等到 18:05 的后台脚本（`proto/resume_evening.sh.txt`）：先发三次公开端点的 GET，再退出，借它的完成通知续工。18:05 唤醒时 TA 空闲（今天那条分析已完成）。
- **收盘后采样**（18:05:02 至 18:05:14，`X-full-*`，已并入 `proto/daytime-bodies-20261218.txt`、`daytime-check-20261218.log.txt`、`daytime-summary-20261218.txt`）：请求 12-18 回 50 只（盘中是 41 到 43 只，收盘后定型），12-17 仍是 48 只，12-19（周六，未来日期）回 50 只、字节数与 12-18 相同；`qdate` 收盘后仍是 20261218。至此当天的请求合计 61 次：`curl` 42 次（白天 39 次加收盘后 3 次），候选代码的真实方法 19 次（第 2 轮 7 次、第 3 轮 7 次、第 4 轮 5 次）。
- **第 4 轮返工**（相对第 3 轮改 provider、tests、fixture_replay 三个文件，`data_collector.py` 与 `live_smoke.py` 不变；由 `proto/patch_proto_r4.py.txt` 对第 3 轮候选做整段替换得到）：
  1. 第 3 轮的 P2：`TestProviderZtPool` 新增 `test_qdate_as_a_json_number_is_read`（参数化六行，`qdate` 用整数，覆盖当天有数据、过去交易日有数据、未更新、过去交易日空池、当天空池、缺代码的项失败）、`test_zt_pool_day_reads_the_number_the_endpoint_sends`、`test_item_shaped_like_the_real_answer_is_listed`（存档响应里的一项原文：16 个键、数值不是字符串、一个嵌套对象）、`test_a_code_sent_as_a_number_is_accepted`；参数化分类用例加两行（整数 `qdate` 的有数据；缺代码的项是失败）。
  2. 第 3 轮的建议级：新增 `test_header_counts_the_whole_pool_and_rows_stop_at_thirty`（35 行的池子：表头“共 35 只”，明细 30 行）——钉住的是现有行为。
  3. 第 3 轮的建议级：`get_zt_pool` 的 docstring 与空池分支上的注释只写实测到的事；空池的用户可见文案改成不替接口下断言的写法 `接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。`，夹具、冒烟样例与四处用例同步。
  4. 第 2 轮留下的建议级（第 3 轮复审员说这一轮反正要再复审、可以顺手补上）：`pool` 里有任何一项的代码不是六位数字，返回失败文案 `ZT_POOL_FAILED: …响应里的 pool 有读不出代码的项。`；一项不合规则整个池子按失败处理。用例 `test_pool_item_without_a_readable_code_is_a_failure`（参数化八行）与 `test_one_item_without_a_code_fails_the_whole_pool`。加这条之前主会话离线核对过存档：42 个响应体里带池子的共 1436 个池子项，`c` 全是六位数字的字符串，键集合只有一种——不会误伤真实数据。
- **第 4 轮候选在副本里的验证**（HEAD `0e34f7d` 干净导出后放入五个文件；每条 pytest 都带护栏，输出里有 `TA_NONET_GUARD: effective`）：卡的门禁 `270 passed`、拦下 0 次（`proto/gate-copy-r4.txt`）；冒烟清单 `76 passed`、拦下 27 次（`proto/smoke-copy-r4.txt`）；相关 26 个文件 `2 failed, 1807 passed`、拦下 62 次，两条失败与改动前相同（`proto/related-after-r4.txt`）；三个改动的文件 `py_compile` 通过。变异（`proto/mutation-r4.txt`，`proto/mutate_r4.py.txt`）28 个全部变红、还原后 `270 passed`：第 3 轮的 22 个，加第 3 轮复审员存活的三个——只认字符串的 `qdate`（X11，10 条红）、只列两行（X14）、表头写已列行数（X15）——和代码检查的三个（去掉检查 X16 11 条红、任何非空代码都放行 X17 3 条红、只查第一项 X18 1 条红）。
- **第 4 轮候选在真实接口上的表现**（`proto/probe-r4-candidate-20261218.txt`，18:21 至 18:22）：`2026-12-18` 回有数据 50 只；`2026-12-17` 回 48 只、`2026-11-30` 回 226 只，数据日都是请求日期；`2026-12-13`（周日）回新的空池文案；`2026-12-21` 回“当日数据未更新”。
- **副本里抓到并改掉的**：新写的参数化用例有一行期望写错——把“请求日早于最新日、池非空”还按第 2 轮的旧规则写成“未更新”，第 3 轮起这就是有数据；卡的门禁 1 failed 之后改正、重跑（改正后另加一行真正的“未更新”）。补丁脚本第一次因为锚点少抄了“pool 有”三个字没有打上，断言拦下，没有产生半截文件。
- 实现工（同一位，`SendMessage`，18:23 至 18:25）按 `worker-brief-r4.md` 做了三次 `cp` 整体替换（provider、tests、fixture_replay），返回 PASS：五个文件指纹与 `round4/target-sha256.txt` 一致，卡的门禁 `270 passed in 14.57s`，冒烟清单带护栏 `76 passed in 18.89s`、`TA_NONET_GUARD: blocked attempts = 27`，没有出网。它返回里把空池新文案在用例里的四处说成“两处 TestProviderZtPool、TestLiveSmokeZtPool 的用例、TestZtPoolFixtures 相关”，转述不准：实际是 `TestProviderZtPool` 三处（整句相等）、`TestLiveSmokeZtPool` 一处（样例行），以代码为准。
- 主会话核对（18:25 至 18:26）：HEAD 仍是 `0e34f7d`、暂存区为空、五个文件指纹与 `round4/target-sha256.txt` 逐行一致、受保护文件前后一致（`protected-after-worker-r4.txt`）、`git status` 前后只多了主会话写的文档与两份派发说明（`status-after-worker-r4.txt`）。工作树门禁带护栏（`gate-worktree-r4.txt`）：卡的门禁 `270 passed in 14.63s`、拦下 0 次；冒烟清单 `76 passed in 18.91s`、拦下 27 次。`git diff --check` 无输出。范围指纹 `2066fa01…` → `52df503d…`（`scope-before-review-r4.txt`）。相关 26 个文件带护栏的结果是副本里的 `proto/related-after-r4.txt`（`2 failed, 1807 passed`，拦下 62 次），工作树里没有跑。
- 第 4 轮独立复审（规则里“判 FAIL 后返工再复审，最多两轮”的第 1 轮；18:27 派出，全新上下文；说明在 `reviewer-brief-r4.md`）：PASS（2026-12-18 18:27 至 19:00；P0=0、P1=0、P2=0、P3=6，解析器原文 `PASS`，退出码 0，报告 `docs/reviews/DATA-015-R1-20261218-r4-independent-review.md`）。复审前后的守卫一致：HEAD `0e34f7d`、暂存区为空、范围指纹 `52df503d…`、受保护文件、`git status` 只多了报告文件。复审员独立做的：三条门禁全部带护栏并套了系统沙箱禁网（270 passed 拦下 0 次；76 passed 拦下 27 次；1807 passed 加 2 条既有失败、拦下 62 次），另跑了 7 个提到涨停池的测试文件（314 passed）；自己解析存档的 42 个响应体（1436 个池子项的代码全是六位数字字符串，其中北交所 11 项），把 37 个 `rc` 为 0 的响应体逐个喂给候选——15 个有数据、13 个空池、4 个未更新、失败 0 个；同进程里把 `_zt_pool_day` 换成只认字符串，32 个全部变成失败文案；连板数链条核验（823 个池子项零违例）；主会话的 28 个变异各做了等价的全部变红，另加 7 个里4 个变红；真实路由路径下（主路径失败、兜底命中、两条路都失败）的证据与冒烟结果逐项核对；第 3 轮的阻断项确认收口。六条建议级按规则没有改码（范围指纹一变结论就作废；前三条是这一轮新写进去的数字与规则上的小出入）：(1) 用例注释里“15 个交易日里 13 个池子超过 30 行”数错了，实际 15 个全部超过（第 3 轮复审报告、DEVLOG 与运行档案里有同一个错数，文档已在入库时改准，用例注释留给 `DATA-015-R2`）；(2)“六位数字”这条规则只有“非空且长度为 6”被用例钉住，“数字”那一半没有——正则改成 `.{6}` 或 `\d{5,6}` 用例仍全绿，`\d` 还匹配全角数字，校验时去空白而输出时不去；(3) docstring 的“fifteen trading days back”差一（往前数是 14 个交易日，把 12-18 算作第 1 个才是第 15 个）；(4) 表头的“共 N 只”数的是行数——收盘后请求 12-17 的那份 48 行里只有 46 个不同代码（000881 两行价格不同，001317 两行相同），而且这份与 11:09 那份成分不同（001208、600444 不再出现）：接口在一天之内改写过过去交易日的池子，候选多算 2 只，建议按不同代码计数、同一代码两行内容不同时按认不出处理；(5) 代码读得出而名称、涨跌幅、连板数缺失或改名时仍返回有数据，明细是空字段行；(6) DEVLOG 与卡上补记 (5) 里描述现行行为的几处停在第 3 轮——已在入库时改准。未覆盖：盘前 `qdate` 何时翻到当天没有观察（建议挑一个交易日在 09:00 至 09:35 采三次；如果开盘前 `qdate` 已是当天而池子仍是前一交易日的，现在的代码会把它标成当天）；接口改写过去交易日池子的规律、12-17 真实的收盘池是哪一份，存档回答不了；第 4 轮候选当时没有跑全量（复审员补跑了 7 个文件）。
- 复审员自报的过程偏差：第 3 条门禁头两次没有跑成（多传了一个参数、归属插件调用了这版 pytest 里没有的方法），几次探针因笔误在开跑几行后中止，变异 N10 第一次锚点少删一行；都在任何联网可能的步骤之前，护栏生效、拦下 0 次。在 mktemp 目录之外写过一个记副本路径的文件，下一条命令里就删了；开始时跑过一次没带 `GIT_OPTIONAL_LOCKS` 的 `git status`（暂存内容前后都是空的）。真实工作树里只执行过只读命令；临时副本已删。本轮没有网络违规。
- 报告落盘：`cp` 子代理输出原文到 `docs/reviews/DATA-015-R1-20261218-r4-independent-review.md`（22776 字节，逐字节相同），解析器原文 `PASS`、退出码 0。复审返回后主会话核对（19:02）：HEAD 仍是 `0e34f7d`、暂存区为空、范围指纹与派复审前相同（`scope-after-review-r4.txt`，DIGEST `52df503d…`）、受保护文件相同（`protected-after-review-r4.txt`）、`git status` 只多了报告文件（`status-after-review-r4.txt`）。

## 12. 入库（主会话，2026-12-18 19:05 起）

- 入库的是第 4 轮候选，一个字节都没有再改：五个文件指纹与 `round4/target-sha256.txt` 相同，范围指纹 `52df503d…` 与复审前相同。六条建议级按规则没有改码；其中要改代码的五条立了 proposed 卡 `DATA-015-R2`，文档上的两处（用例注释里的错数除外）在入库时改准。
- 入库时改准的文档：本卡实现要点第 2 条按白天核对的结论改写（原文字面留在登记 (5) 的叙述里）；登记 (5) 里空池文案的括注；DEVLOG 里描述现行行为的几处（第 4 轮补的代码检查、空池文案、门的数字 270、现状）；`UPSTREAM-1211-001` 的描述补上白天的观察、状态行改准；第 3 轮复审报告里的“13 个池子超过 30 行”在第 4 轮复审报告里已更正，报告原文不动。
- 运行档案收尾：`round1/` 至 `round4/` 的整文件副本入库前去掉（各留 `README.txt` 与 `target-sha256.txt`）；第 4 轮的五个文件就是入库的文件。
- 全量对照（主会话的自述，不是证据）：19:03 至 19:10，HEAD `0e34f7d` 加第 4 轮候选，仓库外副本，同一个日期内跑完，两层断网——pytest 插件 `-p nonet_plugin` 加系统 `sandbox-exec` 禁网（子解释器也管住；不带 sitecustomize，所以没有 `test_subagent_guard` 那条护栏造成的失败）；记录在 `proto/full-suite-r4.txt` 与 `proto/full-suite-r4.failed.txt`。结果 `23 failed, 15771 passed, 21 skipped in 432.92s`，拦下 647 次。23 条失败 = 21 条既有失败（与 `proto/full-suite-r2.txt` 那次的清单相同）加 2 条护栏造成的（1215-002、1215-003 两个文件各自的 `TestNetworkGuard::test_name_resolution_and_create_connection_are_stopped`，本护栏先于它们的自测换了入口；2026-12-17 实测不带护栏重跑这两个文件是 173 passed）；本卡没有带出新的失败。（归档前把 `proto/full-suite-r4.txt` 的行尾空白去掉了，共 163 行，都是 pytest 输出里的；内容没有改。）通过数比第 2 轮候选那次多 23：本卡新增的 22 条用例，加 `test_subagent_guard` 那条这次是绿的。
- 暂存核对：五个代码文件的暂存指纹与复审前的范围指纹 `52df503d…` 相同（`index-guard.txt`；这个守卫的 `--allow-extra` 只认单个文件，运行档案目录下的文件是逐个豁免的，第一次按目录传时报了满屏 `UNREVIEWED_STAGED`，查明是这一个原因后重跑）；`git diff --cached --check` 报的 326 处都在 `proto/full-suite-r4.txt` 这一个原始输出文件里，代码文件没有。
- 状态与释放：任务卡由 `write-status` 写成 `done`（先在临时副本上试，只改一行；`human_gate` 是 false）；`release --task-id DATA-015-R1` 的结果是“no downstream tasks to release”（本卡 `auto_release: false`；`UPSTREAM-1211-001` 依赖本卡但还是 proposed，没有被自动动）。`dry-run`（临时副本）：375 张卡、无元数据问题，pick order 里下一个是 `UPSTREAM-1208-005`（它改的是同一个 `cn_astock_provider.py`，现在可以做了）。
- 提交与入库后核对：提交号要提交之后才有，记在下面“文档提交记录”里。

### 文档提交记录

- 入库提交 `e64dddd`（2026-12-18 19:12，本地，未 push；HEAD 比 `myfork/local/tradingagents-custom` 多 19 个提交）。88 个路径：五个代码文件（指纹与 `round4/target-sha256.txt` 相同）、第 3、4 轮复审报告、运行档案（去掉了 `round1/`、`round2/` 的整文件副本共 10 个文件，新增第 3、4 轮的说明与指纹、白天核对与全量对照的原始输出、四轮的守卫快照与派发说明；`proto/daytime-check-20261218.log` 改名加了 `.txt` 后缀，避开 `.gitignore` 的 `*.log`）、`docs/TASKS.md`（本卡的状态与记录、新立的 `DATA-015-R2`、`UPSTREAM-1211-001` 的描述与状态）、`docs/DEVLOG.md`。
- 入库后只读核对（19:13）：HEAD `e64dddd`，暂存区为空，工作树里只有两个别人留下的未跟踪文件与本档案的状态快照（`status-after-landing.txt`）；HEAD 里五个代码文件的指纹与 `round4/target-sha256.txt` 相同；`task_dependency_resolver.py dry-run`（在临时副本上跑）375 张卡、无元数据问题，pick order 里下一个是 `UPSTREAM-1208-005`；受保护文件与复审后相同。后端没有重启（重启后才加载新代码）。
