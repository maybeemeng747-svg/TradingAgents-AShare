#!/usr/bin/env python3
"""只读探针：交易员方案在不同位置被截断时，执行质检、系统动作与最终决策分别是什么。

在仓库外副本里运行（cwd 与 sys.path 都指向副本），不碰工作树。
用法：python probe_trunc.py <copy_root>
"""
from __future__ import annotations

import json
import os
import sys

COPY = os.path.abspath(sys.argv[1])
os.chdir(COPY)
sys.path.insert(0, COPY)

from tradingagents.agents.managers.risk_manager import _format_visible_execution_summary  # noqa: E402
from tradingagents.agents.utils.trade_setup import (  # noqa: E402
    build_trade_quality_check,
    format_trade_quality_check,
)
from tradingagents.graph.signal_processing import _extract_decision_keyword  # noqa: E402
from tradingagents.llm_clients.openai_client import TRUNCATED_NOTICE  # noqa: E402

MARKER = "<!-- TA_SYSTEM_DIAGNOSTICS_START -->"
PLAN_LINES = [
    "最终交易决策：BUY",
    "入场区间：10.00-10.50",
    "止损价：9.20",
    "仓位：不超过 20%",
    "不交易情形：若放量跌破 9.50 元则放弃",
]
RM_BODY = "同意交易员方案：条件入场。"
KEYS = [
    "action",
    "execution_mode",
    "entry_intent",
    "conditional_entry_intent",
    "trigger_price",
    "stop_loss_price",
    "entry_range",
    "do_not_trade_if",
    "conflicts",
]


def run(plan: str):
    check = build_trade_quality_check(
        investment_plan="",
        trader_plan=plan,
        final_decision=RM_BODY,
        user_context={"current_position": 0},
    )
    summary = _format_visible_execution_summary(
        trade_quality_check=check,
        gate={"passed": True, "failures": []},
        position_status="no_position",
        buy_level=2,
        risk_level=0,
    )
    final_response = RM_BODY + "\n\n" + MARKER + "\n" + format_trade_quality_check(check) + "\n\n" + summary
    decision = _extract_decision_keyword(final_response, has_position=False)
    return check, summary, decision


rows = []
notice_changed = 0
for keep in range(0, len(PLAN_LINES) + 1):
    plan = "\n".join(PLAN_LINES[:keep])
    plain = run(plan)
    marked = run(plan + TRUNCATED_NOTICE if plan else "")
    same = (
        {k: plain[0].get(k) for k in KEYS} == {k: marked[0].get(k) for k in KEYS}
        and plain[1] == marked[1]
        and plain[2] == marked[2]
    )
    if not same:
        notice_changed += 1
    action_line = [ln for ln in plain[1].splitlines() if ln.startswith("- 系统动作")][0]
    rows.append(
        {
            "kept_lines": keep,
            "last_kept": PLAN_LINES[keep - 1] if keep else "(空)",
            "check.action": plain[0].get("action"),
            "execution_mode": plain[0].get("execution_mode"),
            "trigger_price": plain[0].get("trigger_price"),
            "stop_loss_price": plain[0].get("stop_loss_price"),
            "entry_range": plain[0].get("entry_range"),
            "do_not_trade_if": plain[0].get("do_not_trade_if"),
            "system_action": action_line,
            "decision_keyword": plain[2],
            "notice_changes_anything": not same,
        }
    )

for r in rows:
    print(
        f"kept={r['kept_lines']} | check.action={r['check.action']} | stop={r['stop_loss_price']} | range={r['entry_range']} | "
        f"blockers={len(r['do_not_trade_if'])} | {r['system_action']} | keyword={r['decision_keyword']} | notice_changes={r['notice_changes_anything']}"
    )
print("rows where the notice changed the check, the system action or the decision:", notice_changed)
