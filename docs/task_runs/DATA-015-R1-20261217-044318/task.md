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
