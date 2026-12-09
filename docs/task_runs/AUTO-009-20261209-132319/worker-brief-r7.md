# AUTO-009 实现工返工说明 r7（一条断言：区分领取调用点的两道防线）

r6 的交付主会话已核验。你在 r6 回报里指出：给 claim 命令加 `|| true` 的变异在空输出守卫落地后不再变红——批次确实停住了，但报的是 `claim returned nothing`，把“claim 失败”误报成“claim 成功但输出为空”。这个区分值得钉住，采纳你的建议。

只改 `tests/test_auto009_loop_e2e.py`：在 `test_scenario_3_claim_failure_is_not_none` 里加一条断言——`"claim failed; stopping batch for human review" in result.stderr`。不改实现，不改其它文件，不 git add、不提交。

验证：真实施加“`parse_ready_tasks` 里 claim 命令加 `|| true`”这个变异，场景 3 必须因这条新断言变红（另外两条新断言不变红是正常的）；恢复后四条测试命令全绿（基线 129 / 239 / 53 / 7，共 428；这条只加断言，条数不变）。回报：改动行号、四条命令的退出码与汇总行、变异的实际结果。
