# [SCORE-005] playbook_stage_mapper
"""四卡结果 + 否决结果 → PLAYBOOK-001 七阶段与动作语义的确定性映射。

输入四卡（研究分 / 入场时机 / 组合适配 / 分数变化）与 SCORE-004
``evaluate_unified_vetoes`` 的否决结果，映射到 PLAYBOOK-001 七阶段
（observe/trial/confirm/attack/hold/risk/exit），同时保留
WAIT/ENTER/HOLD/REDUCE/EXIT 为底层兼容动作。

硬约束（任务卡 SCORE-005）：
  - 只做阶段与动作语义，**不实现**计划仓位百分比或三笔法数量
    （PLAYBOOK-002/003 战略暂停）。
  - **未知阶段绝不回退为 hold**：研究分未知/缺字段映射 observe，
    显式区分"已持有"与"未知/未设置"。
  - **缺持仓不得生成持仓动作**：has_position 未知时 execution_action
    只能是 WAIT。
  - **知识分不能单独触发 trial/confirm/attack**：必须时机合格且组合
    允许；**价格上涨不能单独触发确认**：confirm 需要产业/客户订单/
    业绩至少两类证据增强。
  - 否决优先：核心假设证伪 > 其他否决（沿用 SCORE-004 优先级）；
    无持仓时 EXIT 映射 WAIT 并移出研究/观察候选（不违反 C-001）。
  - 纯确定性：不调用 LLM、不联网、不读写数据库。

返回契约（全部键恒存在）::

    {
        "playbook_stage": "observe|trial|confirm|attack|hold|risk|exit",
        "playbook_action_label": "观察|试错仓|确认仓|进攻仓|持有|风控|退出",
        "execution_action": "WAIT|ENTER|HOLD|REDUCE|EXIT",
        "stage_reason_codes": [...],
        "upgrade_conditions": [...],
        "downgrade_conditions": [...],
        "invalidation_conditions": [...],
    }
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from tradingagents.tradeflow.playbook_contract import (
    PLAYBOOK_STAGE_LABELS,
    STAGE_ATTACK,
    STAGE_CONFIRM,
    STAGE_EXIT,
    STAGE_HOLD,
    STAGE_OBSERVE,
    STAGE_RISK,
    STAGE_TRIAL,
)

# 研究分档位（PLAYBOOK-001 证据评分 0-5）：≥4 视为高，<2.5 视为低
RESEARCH_SCORE_HIGH = 4.0
RESEARCH_SCORE_LOW = 2.5

EXECUTION_ACTIONS = ("WAIT", "ENTER", "HOLD", "REDUCE", "EXIT")


def _read_score(value: Any) -> Optional[float]:
    """读取研究分；非数值/越界返回 None（未知，不得猜）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value < 0 or value > 5:  # NaN / 越界防御
        return None
    return value


def map_playbook_stage(
    *,
    research_score: Any = None,
    entry_timing_ok: Any = None,
    portfolio_allowed: Any = None,
    score_change: Any = None,
    veto_result: Optional[Dict[str, Any]] = None,
    has_position: Any = None,
    confirm_evidence_count: Any = None,
    has_confirm_status: Any = None,
    has_retreat_condition: Any = None,
) -> Dict[str, Any]:
    """确定性映射（详见模块 docstring 的约束与返回契约）。"""

    score = _read_score(research_score)
    score_high = score is not None and score >= RESEARCH_SCORE_HIGH
    score_low = score is not None and score < RESEARCH_SCORE_LOW
    timing_ok = entry_timing_ok is True
    portfolio_ok = portfolio_allowed is True
    change = score_change if score_change in ("up", "down", "flat") else None
    confirmed = has_confirm_status is True
    retreat_ready = has_retreat_condition is True
    try:
        evidence_classes = int(confirm_evidence_count) if confirm_evidence_count is not None else 0
    except (TypeError, ValueError):
        evidence_classes = 0
        evidence_classes_unknown = True
    else:
        evidence_classes_unknown = False

    reason_codes: List[str] = []
    upgrade: List[str] = []
    downgrade: List[str] = []
    invalidation: List[str] = []

    veto_codes = {
        v.get("veto_code")
        for v in ((veto_result or {}).get("vetoes") or [])
        if isinstance(v, dict)
    }
    thesis_falsified = "CORE_THESIS_FALSIFIED" in veto_codes
    other_veto = bool(veto_codes - {"CORE_THESIS_FALSIFIED"})

    # ── 1. 否决优先：核心假设证伪 → exit ─────────────────────────────
    if thesis_falsified:
        reason_codes.append("VETO_CORE_THESIS_FALSIFIED")
        if has_position is True:
            stage, action = STAGE_EXIT, "EXIT"
        else:
            # 未持仓：EXIT 映射 WAIT 并移出研究/观察候选（不违反 C-001）
            stage, action = STAGE_EXIT, "WAIT"
            reason_codes.append("EXIT_MAPPED_TO_WAIT_NO_POSITION")
            reason_codes.append("REMOVED_FROM_RESEARCH_CANDIDATES")
        invalidation.append("核心投资假设已证伪")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 2. 未知研究分：observe（绝不回退 hold）───────────────────────
    if score is None:
        reason_codes.append("RESEARCH_SCORE_UNKNOWN")
        if other_veto:
            reason_codes.append("VETO_ACTIVE")
        stage, action = STAGE_OBSERVE, "WAIT"
        upgrade.append("补齐研究评分后重新评估")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 3. 规则 3：研究分下降或冲突/反证增加 ─────────────────────────
    score_down = change == "down" or score_low
    if score_down and other_veto:
        reason_codes.extend(["SCORE_DOWN", "VETO_ACTIVE"])
    elif score_down or other_veto:
        reason_codes.append("SCORE_DOWN" if change == "down" else "VETO_ACTIVE")
    if score_down or other_veto:
        if has_position is True:
            stage, action = STAGE_RISK, "REDUCE"
            reason_codes.append("RISK_STAGE_REDUCE")
            downgrade.append("研究分下降且冲突/反证增加，进入风控减仓")
        elif has_position is False:
            stage, action = STAGE_OBSERVE, "WAIT"
            reason_codes.append("ENTRY_BLOCKED")
            reason_codes.append("REMOVED_FROM_RESEARCH_CANDIDATES")
            downgrade.append("研究分下降且冲突/反证增加，阻断进入并移出候选")
        else:
            # 缺持仓：不得生成持仓动作（REDUCE→WAIT）
            stage, action = STAGE_OBSERVE, "WAIT"
            reason_codes.append("POSITION_UNKNOWN_NO_POSITION_ACTION")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 4. 规则 1/2：研究分高时的梯子 ────────────────────────────────
    if score_high:
        if not timing_ok:
            reason_codes.append("TIMING_NOT_READY")
            if has_position is True:
                stage, action = STAGE_HOLD, "HOLD"
                reason_codes.append("HOLD_NO_RISK")
            else:
                stage, action = STAGE_OBSERVE, "WAIT"
            upgrade.append("入场时机触发价确认后重新评估")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)
        if not portfolio_ok:
            reason_codes.append("PORTFOLIO_BLOCKED")
            if has_position is True:
                stage, action = STAGE_HOLD, "HOLD"
                reason_codes.append("HOLD_NO_RISK")
            else:
                stage, action = STAGE_OBSERVE, "WAIT"
            downgrade.append("组合适配不允许，等待仓位空间")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

        # 时机合格 + 组合允许 + 无 veto：梯子 trial/confirm/attack。
        # [SCORE-005] 梯子入场以"明确未持仓"为前提（F-001-R1 同源约束）：
        # 已持仓不重复建仓（hold），持仓未知不生成任何持仓/入场动作。
        if has_position is True:
            stage, action = STAGE_HOLD, "HOLD"
            reason_codes.append("HOLD_NO_RISK")
            reason_codes.append("ALREADY_POSITION_NO_REENTRY")
            upgrade.append("已持仓不重复建仓；按持有管理并跟踪证伪信号")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)
        if has_position is None:
            stage, action = STAGE_OBSERVE, "WAIT"
            reason_codes.append("POSITION_UNKNOWN_NO_POSITION_ACTION")
            upgrade.append("确认持仓状态后重新评估")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)
        if confirmed and retreat_ready:
            stage, action = STAGE_ATTACK, "ENTER"
            reason_codes.append("LADDER_ATTACK")
            upgrade.append("高赔率窗口兑现后按 PLAYBOOK 持有管理")
            invalidation.append("撤退条件触发或确认证据被反证则降级风控")
        elif evidence_classes >= 2:
            stage, action = STAGE_CONFIRM, "ENTER"
            reason_codes.append("LADDER_CONFIRM")
            upgrade.append("出现高赔率窗口且已有明确撤退条件后可升进攻仓")
            downgrade.append("确认证据减少或被反证则降回试错/观察")
        elif evidence_classes_unknown or evidence_classes < 2:
            # 知识分/价格上涨不能单独触发确认：证据增强不足 → 试错
            stage, action = STAGE_TRIAL, "ENTER"
            reason_codes.append("LADDER_TRIAL")
            if evidence_classes_unknown:
                reason_codes.append("CONFIRM_EVIDENCE_COUNT_UNKNOWN")
            else:
                reason_codes.append("CONFIRM_EVIDENCE_INSUFFICIENT")
            upgrade.append("产业/客户订单/业绩至少两类证据增强后可升确认仓")
            downgrade.append("试错止损即降回观察")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 5. 研究分中等/偏低（无 veto、无下降）────────────────────────
    if has_position is True:
        stage, action = STAGE_HOLD, "HOLD"
        reason_codes.append("HOLD_NO_RISK")
        if score_low:
            reason_codes.append("RESEARCH_SCORE_LOW")
            downgrade.append("研究分偏低，建议跟踪证据变化")
    else:
        stage, action = STAGE_OBSERVE, "WAIT"
        reason_codes.append("RESEARCH_SCORE_NOT_HIGH")
        if score_low:
            reason_codes.append("RESEARCH_SCORE_LOW")
        upgrade.append("研究分提升且时机合格后重新评估")
    return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)


def _build(
    stage: str,
    action: str,
    reason_codes: List[str],
    upgrade: List[str],
    downgrade: List[str],
    invalidation: List[str],
) -> Dict[str, Any]:
    assert stage in PLAYBOOK_STAGE_LABELS, f"非法阶段: {stage}"
    assert action in EXECUTION_ACTIONS, f"非法底层动作: {action}"
    return {
        "playbook_stage": stage,
        "playbook_action_label": PLAYBOOK_STAGE_LABELS[stage],
        "execution_action": action,
        "stage_reason_codes": reason_codes,
        "upgrade_conditions": upgrade,
        "downgrade_conditions": downgrade,
        "invalidation_conditions": invalidation,
    }
