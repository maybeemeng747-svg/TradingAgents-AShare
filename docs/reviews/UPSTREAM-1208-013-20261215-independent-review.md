PASS

## 门禁

复审在本机时间 18:00 之后进行（开始 18:00:34，结束守卫 18:26:53）。结论只基于我自己重跑的命令、探针与变异；主会话的说明和运行档案里的记录没有作为证据使用，scope 快照只用来和我自己算出的指纹比对。

范围核对。HEAD 76e9501，分支 local/tradingagents-custom，暂存区为空。`scripts/subagent_guard.py scope --against docs/task_runs/UPSTREAM-1208-013-20261215-165317/scope-before-review-r1.txt -- <七个路径>` 在开始与结束各跑一次，退出码都是 0，DIGEST 都是 20c73c53…，七个路径逐行一致。`git status --short` 开始与结束完全相同。探针和变异只在 mktemp -d 建的临时副本里做，用完已删除，工作树里没有新增文件。

工作树里只跑了第 1、2 条，都经 scripts/isolated_pytest.sh，前置了 PYTHONDONTWRITEBYTECODE=1（只是不往工作树写字节码，不改测试行为）：

1. `scripts/isolated_pytest.sh tests/test_config_ds_schedule_r1.py tests/test_m006_gated_deep_ta.py tests/test_deepseek_v41_upgrade.py tests/test_upstream_1208_013_deepseek_unblock.py`：退出码 0，最后一行 `135 passed in 16.78s`。用例数对得上：HEAD 上三个旧文件 45+63+6=114，两个旧文件各净增 2 条，新文件 17 条，只有重命名、没有删除。
2. `scripts/isolated_pytest.sh tests/test_v003_tradeflow_acceptance_replay.py`：退出码 0，最后一行 `84 passed in 0.64s`。
3. `git diff --check HEAD`：退出码 0，无输出。新文件行尾空白 0 行，末字节 0x0a。
4. `python -m py_compile`，五个文件各一次：退出码都是 0（PYTHONPYCACHEPREFIX 指向临时目录）。

临时副本（rsync 排除 .git、.venv、node_modules、数据库、.env 等，159M，确认不含 .env 与任何 .db）：第 1 条同样 135 passed；相关回归 tests/test_strategy_config.py 退出码 0，`42 passed in 19.91s`；我写的 10 条探针退出码 0。

探针（撤销授权是否还拦）。经 StrategyConfig 撤销、直接构造且屏蔽表为空，两条路径对 deepseek-flash、DeepSeek-Flash、DEEPSEEK-CHAT、deepseek-v4-pro、Deepseek_Reasoner 五种写法全部 BLOCKED，原因都是“未获DeepSeek显式授权(deep_ta_deepseek_authorized=False)”；model="" 走 default_model 的路径两条路径都拦；撤销与显式屏蔽表并存时 deepseek 与 doubao 拦、glm-4-flash 放行；连续两次调用结果相同且 dispatcher 状态不变；from_config 不改动传入的 cfg。

变异（缩写：r1 指 tests/test_config_ds_schedule_r1.py，m006 指 tests/test_m006_gated_deep_ta.py，新 指 tests/test_upstream_1208_013_deepseek_unblock.py；r1::Config 指 TestDeepSeekExplicitAuthorizationConfig，r1::Gate 指 TestDeepSeekGateDecisions，新：:Default、新：:Revoke、新：:Other 分别指 TestDefaultAllowsDeepseek、TestRevocationBlocksDeepseek、TestOtherBlockedModelsUnaffected）。其中 M08b、M12、M13、M14、M16、M17 六个是我补的，其余 11 个是派发说明要求的。

- M01 StrategyConfig.deep_ta_blocked_models 默认改回 ("deepseek",)（strategy_config.py:192）：6 条变红。r1::Config::test_default_config_authorizes_deepseek_and_blocks_nothing、::test_to_dict_includes_authorization_switch；m006::TestStrategyConfigDeepTA::test_default_values；新：:Default::test_config_defaults、::test_module_level_default_config、::test_to_dict_reports_the_decision。变红的全是直接断言默认值的用例，没有闸门决策用例变红，因为授权时 from_config 会把 deepseek 剔除。
- M02 StrategyConfig.deep_ta_deepseek_authorized 默认改回 False（:200）：14 条变红。r1::Config::test_default_config_authorizes_deepseek_and_blocks_nothing、::test_from_config_default_allows_deepseek、::test_to_dict_includes_authorization_switch；r1::Gate::test_gate_allows_deepseek_by_default；m006::TestDeepTADispatcher::test_from_config_default、::test_from_config_custom；m006::TestCheckDeepTAGate::test_from_config_carries_authorization_flag；m006::TestFullDeepTAWorkflow::test_deepseek_dispatched_by_default；新：:Default 的 test_config_defaults、test_module_level_default_config、test_from_config_defaults、test_from_config_default_dispatches_deepseek_flash、test_default_model_path、test_to_dict_reports_the_decision。
- M03 DeepTADispatcher.blocked_models 默认改回 ("deepseek",)（gated_deep_ta.py:88）：5 条变红。r1::Config::test_dispatcher_class_default_authorizes_deepseek；r1::Gate::test_direct_construction_default_allows_deepseek；m006::TestDeepTADispatcher::test_default_init；m006::TestCheckDeepTAGate::test_deepseek_allowed_by_default；新：:Default::test_dispatcher_class_defaults。
- M04 DeepTADispatcher.deepseek_authorized 默认改回 False（:93）：5 条变红，与 M03 同一组。
- M05 去掉 from_config 的加回分支（:120-121）：3 条变红。r1::Config::test_from_config_unauthorized_readds_deepseek_fail_closed；新：:Revoke::test_revoke_via_strategy_config_fail_closed_on_empty_list、::test_revoke_does_not_mutate_the_declared_config。
- M06 去掉闸门里的授权判断（:197-203）：8 条变红。r1::Gate::test_direct_construction_cannot_bypass_revoked_authorization；m006::TestCheckDeepTAGate::test_deepseek_blocked_once_authorization_is_revoked、::test_blocked_model_default_model_deepseek、::test_empty_blocked_models_tuple；新：:Revoke::test_revoke_reason_names_the_switch、::test_revoke_via_direct_construction_with_empty_list、::test_revoke_via_direct_construction_ignores_model_case、::test_revoke_via_direct_construction_on_default_model_path。
- M07 授权判断按原大小写匹配（:197）：1 条变红，新：:Revoke::test_revoke_via_direct_construction_ignores_model_case。
- M08 from_config 不读授权开关、恒为 True（:110）：8 条变红。r1::Config::test_from_config_unauthorized_readds_deepseek_fail_closed；r1::Gate::test_gate_blocks_deepseek_when_authorization_is_revoked；m006::TestCheckDeepTAGate::test_from_config_carries_authorization_flag；m006::TestFullDeepTAWorkflow::test_deepseek_blocked_once_authorization_is_revoked；新：:Revoke::test_revoke_via_strategy_config_fail_closed_on_empty_list、::test_revoke_reason_names_the_switch、::test_revoke_does_not_mutate_the_declared_config；新：:Other::test_listed_model_blocked_while_deepseek_is_revoked。
- M08b 同一处恒为 False：12 条变红。r1::Config::test_from_config_default_allows_deepseek、::test_from_config_authorized_removes_only_deepseek、::test_from_config_authorized_does_not_mutate_declared_config；r1::Gate::test_gate_allows_deepseek_by_default、::test_gate_allows_deepseek_when_authorized；m006::TestDeepTADispatcher::test_from_config_default、::test_from_config_custom；m006::TestCheckDeepTAGate::test_from_config_carries_authorization_flag；m006::TestFullDeepTAWorkflow::test_deepseek_dispatched_by_default；新：:Default::test_from_config_defaults、::test_from_config_default_dispatches_deepseek_flash、::test_default_model_path。
- M09 不把开关带到 dispatcher（:125）：4 条变红。r1::Config::test_from_config_unauthorized_readds_deepseek_fail_closed；m006::TestCheckDeepTAGate::test_from_config_carries_authorization_flag；新：:Revoke::test_revoke_via_strategy_config_fail_closed_on_empty_list、::test_revoke_reason_names_the_switch。
- M10 from_config 不读屏蔽表（:111）：6 条变红。r1::Config::test_from_config_authorized_removes_only_deepseek；r1::Gate::test_gate_blocks_other_models_without_authorization_relevance；m006::TestDeepTADispatcher::test_from_config_custom；新：:Revoke::test_revoke_does_not_mutate_the_declared_config；新：:Other::test_listed_model_still_blocked_under_default_config、::test_listed_model_blocked_while_deepseek_is_revoked。
- M11 闸门里屏蔽表循环失效（:204-208）：5 条变红。r1::Gate::test_gate_blocks_other_models_without_authorization_relevance；m006::TestCheckDeepTAGate::test_authorized_dispatcher_still_respects_explicit_block_list；新：:Other::test_listed_model_still_blocked_under_default_config、::test_listed_model_blocked_while_deepseek_is_revoked、::test_direct_construction_keeps_the_explicit_list。
- M12 闸门授权判断不过滤模型名（:197）：2 条变红，新：:Other::test_listed_model_blocked_while_deepseek_is_revoked、::test_switch_does_not_govern_other_models。
- M13 授权时不再剔除 deepseek（:116-119）：3 条变红。r1::Config::test_from_config_authorized_removes_only_deepseek、::test_from_config_authorized_does_not_mutate_declared_config；m006::TestDeepTADispatcher::test_from_config_custom。
- M14 加回时写成 "DeepSeek"（:121）：3 条变红，与 M05 同一组。
- M16 第 110 行的 getattr 回退值 False 改成 True：存活，219 passed。
- M17 第 111 行的 getattr 回退值 ("deepseek",) 改成空：存活，219 passed。

九项检查的结论：

1. 任务卡核对。实现要点五条都落实：两个默认值在 StrategyConfig 与 DeepTADispatcher 上同步翻转；from_config 的代码逻辑与闸门判断没动（diff 里三个 hunk 只改了默认值和注释）；预置没动；测试覆盖默认放行、两条撤销路径、其它模型照旧拦；两份文档各加一段或一句。允许修改之内只动了七个路径和范围外的 docs/TASKS.md；禁止修改的范围（tradingagents/llm_clients/、模型配置读取路径、prompts、前端、.env、数据库、调度配置）在工作区状态里一个都没出现。
2. 依赖方。仓库内导入 gated_deep_ta 模块的只有三个测试文件（test_m006、test_config_ds_schedule_r1、test_v003）加新文件；tradeflow/__init__.py 没有 re-export；candidate_engine.py、plan_runner.py、schemas.py 里的命中全是任务标注注释和 deep_ta_status 这类列名。生产代码构造 StrategyConfig 只有模块级的 DEFAULT_STRATEGY_CONFIG，没有 from_dict 或反序列化入口，to_dict 在生产代码里没有调用方。“这道闸没有生产调用方”在仓库内成立。生产代码里也没有第二处 DeepSeek 专项拦截，其余命中是别名改写、推理模型判定和预检脚本的告警。
3. 撤销授权仍然拦，见上面探针；去加回分支与去闸门授权判断分别见 M05、M06。
4. 区分力，见上面变异。17 条新用例里每一条都至少被一个变异杀掉。
5. 默认授权的新边界。默认授权下把 deepseek 写进 deep_ta_blocked_models，经 from_config 会被剔除并放行；直接构造 DeepTADispatcher(blocked_models=("deepseek",)) 却会拦。“怎么重新拦”的可操作说法（把开关设为 False）在 strategy_config.py:189-191 和 docs/LLM_API_USAGE.md:75 是对的；gated_deep_ta.py 的模块说明有一句与代码相反，见发现。getattr 回退值按未授权处理，方向保守，目前没有实际影响，但没有用例钉住，见发现。
6. 文档核对。两档预置都是 deepseek-flash（model_catalog.py:71-72，Settings.tsx 由 tests/test_deepseek_v41_upgrade.py 钉着）属实；两个默认 True、屏蔽表为空属实；“没有生产路径调用”属实；“旧的 deepseek-v4-pro 等名字仍改写成 deepseek-flash”对照 canonicalize_deepseek_model 属实，限定是只在官方端点生效，上文第 73 行和新段落都没有写明这一点；“现在实际用不到 V4 Pro”在官方端点上成立，与本次改动无关，是既有行为。MODEL_API_CATALOG.md:36 的备注属实。LLM_API_USAGE.md:75 引用的 DEVLOG 条目不存在，见发现。
7. 风控与数据真实性。解开的只有这道没有调用方的闸，没有涉及当前运行的智谱配置或模型切换；五个测试文件里没有网络或 LLM 调用代码，隔离脚本用占位密钥和临时库，conftest 守卫下门禁全绿说明没有连接生产库的尝试；工作区状态里没有 llm_clients、前端、.env、数据库。
8. 用户操作。想在 TradeFlow 深度分析里用 DeepSeek：这道闸现在不需要做任何事，而且它本来就不在任何运行路径上，实际用哪个模型由调用方和 TA 的模型配置决定，不在改动范围内。不想用：经 StrategyConfig 把 deep_ta_deepseek_authorized 设为 False，或直接构造时传 deepseek_authorized=False。这两个字段没有配置文件或接口入口，只能在代码里传参；文档同一段已写明没有生产路径调用，但“把授权开关设为 False”没有说明在哪里设。

## 发现

- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/tradeflow/gated_deep_ta.py:21 — 新增的模块说明写着“a model listed in deep_ta_blocked_models is blocked regardless of that switch”，对 DeepSeek 与代码相反：默认授权下把 deepseek 写进屏蔽表，from_config 会把它剔除，闸门放行且没有任何提示，而直接构造 DeepTADispatcher(blocked_models=("deepseek",)) 会拦，同一个意图两条路径结果相反；证据：副本里探针 StrategyConfig(deep_ta_blocked_models=("deepseek",)) 经 from_config 得 dispatcher.blocked_models=()、闸门对 deepseek-flash 的 allowed=True，写 "DeepSeek" 同样放行，写 "deepseek-flash" 才保留并拦（原因“被默认屏蔽”）；剔除行为由既有用例 r1::Config::test_from_config_authorized_removes_only_deepseek 钉住，本 diff 在 m006:132-134 还把断言改成 ("doubao",) 并注明 deepseek 被丢弃；这与 strategy_config.py:189-191 和 docs/LLM_API_USAGE.md:75 的正确说法（把开关设为 False）不一致；当前没有生产调用方，运行时影响为零，建议删掉或改写这半句并写明屏蔽表里的 deepseek 在授权时不生效；verified
- [P3] /Users/maybee/TradingAgents-AShare/docs/LLM_API_USAGE.md:75 — 新增段落写“改动见 docs/DEVLOG.md 的 UPSTREAM-1208-013 条”，但这个条目不存在，照现状提交会留下一个断链；证据：`git status --short -- docs/DEVLOG.md` 无输出，`grep -c UPSTREAM-1208-013 docs/DEVLOG.md` 得 0；规则第 7 步要求在派发复审前更新 DEVLOG，建议入库时补上条目；verified
- [P3] /Users/maybee/TradingAgents-AShare/tradingagents/tradeflow/gated_deep_ta.py:110 — from_config 对缺字段对象的两个回退值仍是旧默认（开关按 False、屏蔽表按 ("deepseek",)），与新默认相反，而且没有任何用例钉住；方向是失败关闭，StrategyConfig 字段齐全，生产没有调用方，所以目前没有实际影响；证据：把第 110 行回退值改成 True（M16）、第 111 行改成空（M17）后五个文件 219 passed；探针传 SimpleNamespace()、空 dict、object() 都得到 deepseek_authorized=False、blocked_models=('deepseek',)、闸门拦；建议补一条用例锁定“缺字段按未授权处理”；verified

## 未覆盖

- docs/TASKS.md 不在复审范围，没有审。事实是它的改动不止状态行：还有 UPSTREAM-1215-002 的整张新卡和另一张卡的登记补记，与派发说明“只是状态行”的说法不符。
- 没有跑全量测试。除五个门禁文件和 tests/test_strategy_config.py 之外的回归没有跑。
- “孟 2026-12-15 定了这两件事”本身无法验证，只能对照任务卡。
- “没有生产调用方”只就仓库内的已跟踪文件和未跟踪的非忽略文件成立，仓库之外的调用方（外部技能配置、脚本）看不到。
- 几处既有行为没有深究，也没有列为发现：STRATEGY_CONFIG_VERSION 仍是 v1.0，两个默认值翻转没有升版本；开关传字符串 "False" 时 bool() 得 True（没有反序列化入口）；屏蔽表里有非字符串项时闸门第 205 行抛 AttributeError；授权判断和屏蔽表匹配都是子串匹配。
- 预检脚本对含 deepseek 的改动文件只告警，没有运行它。
- docs/task_runs/UPSTREAM-1208-013-20261215-165317/ 下的运行档案（含 round1、proto）没有读，按约束不作为证据。