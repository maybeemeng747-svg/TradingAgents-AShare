# [SCORE-005] playbook_stage_mapper
"""四卡结果 + 否决结果 → PLAYBOOK-001 七阶段与动作语义的确定性映射。

输入四卡（研究卡两项独立慢变量 / 入场时机 / 组合适配 / 分数变化）与
SCORE-004 ``evaluate_unified_vetoes`` 的否决结果，映射到 PLAYBOOK-001
七阶段（observe/trial/confirm/attack/hold/risk/exit），同时保留
WAIT/ENTER/HOLD/REDUCE/EXIT 为底层兼容动作。

硬约束（任务卡 SCORE-005 + 修复轮 1）：
  - **研究卡量纲**：真实 ``research_score_snapshot`` 提供两个独立的
    0-100 慢变量（``research_evidence_confidence`` / ``thesis_quality``），
    本映射直接消费两个独立字段，**不做隐式平均、不合成单一研究分**
    （ADR-007 四卡分层）。"研究分高"= 两项均已知且均 ≥70；
    "研究分低"= 任一已知且 <50。任一缺失记 RESEARCH_SCORE_PARTIAL，
    双双缺失记 RESEARCH_SCORE_UNKNOWN——均不回退 hold。
  - **动作级否决语义**：先算候选阶段，再按各 veto 的 ``blocked_actions``
    判断该阶段动作是否被禁；只禁 CONFIRM 的 veto 不取消 TRIAL。
    梯子降级链 attack→confirm→trial→observe 逐级核对。
  - **结构化输入严格归一化（fail-closed）**：veto_result 非字典、
    ``blocked`` 与 ``vetoes`` 不一致、vetoes 含非 dict 项、has_position
    非 True/False/None（如字符串 "false"）——一律 observe+WAIT 并记
    VETO_STRUCTURE_CONFLICT / POSITION_STATUS_INVALID。
  - **未知阶段绝不回退为 hold**；**缺持仓不得生成持仓动作**（含持仓
    未知时不伪称"明确未持仓"——证伪映射 WAIT 时如实区分）。
  - **知识分不能单独触发 trial/confirm/attack**；分数 up 不是确认
    触发器（confirm 只看证据类数）。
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

from typing import Any, Dict, List, Optional, Tuple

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

# 研究卡档位（0-100，两独立慢变量）：两项均 ≥70 视为高；任一已知 <50 视为低
RESEARCH_CONFIDENCE_HIGH = 70
RESEARCH_THESIS_HIGH = 70
RESEARCH_SCORE_LOW = 50

EXECUTION_ACTIONS = ("WAIT", "ENTER", "HOLD", "REDUCE", "EXIT")


def _read_0_100(value: Any) -> Optional[float]:
    """读取 0-100 分值；非数值/NaN/越界返回 None（未知，不得猜）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value < 0 or value > 100:
        return None
    return value


def _normalize_position(value: Any) -> Tuple[Optional[bool], Optional[str]]:
    """严格三态归一化；非法输入返回 (None, POSITION_STATUS_INVALID)。"""
    if value is True:
        return True, None
    if value is False:
        return False, None
    if value is None:
        return None, None
    return None, "POSITION_STATUS_INVALID"


def _normalize_vetoes(
    veto_result: Any,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """严格归一化 SCORE-004 否决结果。

    返回 ``(vetoes, conflicts)``。结构非法（非字典 / blocked 非布尔 /
    blocked 与 vetoes 不一致 / vetoes 含非 dict 或缺 veto_code 项）时
    返回冲突列表——调用方必须 fail-closed。
    """
    conflicts: List[str] = []
    if veto_result is None:
        return [], conflicts
    if not isinstance(veto_result, dict):
        return [], ["VETO_RESULT_NOT_A_DICT"]
    blocked = veto_result.get("blocked")
    vetoes = veto_result.get("vetoes")
    if not isinstance(blocked, bool):
        conflicts.append("VETO_BLOCKED_NOT_BOOL")
    if not isinstance(vetoes, list):
        conflicts.append("VETO_LIST_NOT_A_LIST")
        vetoes = []
    normalized: List[Dict[str, Any]] = []
    for item in vetoes:
        if not isinstance(item, dict) or not item.get("veto_code"):
            conflicts.append("VETO_ITEM_MALFORMED")
            continue
        normalized.append(item)
    if not conflicts and blocked != bool(normalized):
        conflicts.append("VETO_BLOCKED_VETOTES_INCONSISTENT")
    return normalized, conflicts


def _stage_actions(stage: str) -> Tuple[str, ...]:
    """候选阶段的动作同义词集合（与 SCORE-004 blocked_actions 对接）。"""
    if stage == STAGE_ATTACK:
        return ("ATTACK", "ENTER")
    if stage == STAGE_CONFIRM:
        return ("CONFIRM", "ENTER")
    if stage == STAGE_TRIAL:
        return ("TRIAL", "ENTER")
    if stage == STAGE_HOLD:
        return ("HOLD",)
    if stage == STAGE_RISK:
        return ("REDUCE",)
    if stage == STAGE_EXIT:
        return ("EXIT",)
    return ("WAIT",)


def _stage_blocked_by(stage: str, vetoes: List[Dict[str, Any]]) -> Optional[str]:
    """返回第一个阻断该阶段动作的 veto_code；无则 None。"""
    actions = set(_stage_actions(stage))
    for veto in vetoes:
        blocked = {str(a).upper() for a in (veto.get("blocked_actions") or [])}
        if actions & blocked:
            return str(veto.get("veto_code"))
    return None


def map_playbook_stage(
    *,
    research_evidence_confidence: Any = None,
    thesis_quality: Any = None,
    entry_timing_ok: Any = None,
    portfolio_allowed: Any = None,
    score_change: Any = None,
    veto_result: Any = None,
    has_position: Any = None,
    confirm_evidence_count: Any = None,
    has_confirm_status: Any = None,
    has_retreat_condition: Any = None,
) -> Dict[str, Any]:
    """确定性映射（详见模块 docstring 的约束与返回契约）。"""

    # ── 0. 严格归一化（fail-closed）─────────────────────────────────
    has_position, position_conflict = _normalize_position(has_position)
    vetoes, veto_conflicts = _normalize_vetoes(veto_result)
    if position_conflict or veto_conflicts:
        # 结构冲突/非法输入统一 observe+WAIT（含 CORE_THESIS 语义不可信时）
        reasons: List[str] = []
        if position_conflict:
            reasons.append("POSITION_STATUS_INVALID")
        if veto_conflicts:
            reasons.append("VETO_STRUCTURE_CONFLICT")
            reasons.extend(veto_conflicts)
        return _build(
            STAGE_OBSERVE, "WAIT", reasons,
            ["修正否决结果/持仓状态结构后重新评估"], [], [],
        )

    # ── 1. 研究卡（两独立 0-100 慢变量，不合成分）───────────────────
    rec = _read_0_100(research_evidence_confidence)
    thesis = _read_0_100(thesis_quality)
    score_known = rec is not None and thesis is not None
    score_high = score_known and rec >= RESEARCH_CONFIDENCE_HIGH \
        and thesis >= RESEARCH_THESIS_HIGH
    score_low = (
        (rec is not None and rec < RESEARCH_SCORE_LOW)
        or (thesis is not None and thesis < RESEARCH_SCORE_LOW)
    )
    score_partial = not score_known and (rec is not None or thesis is not None)

    thesis_falsified = any(
        v.get("veto_code") == "CORE_THESIS_FALSIFIED" for v in vetoes
    )
    other_vetoes = [v for v in vetoes if v.get("veto_code") != "CORE_THESIS_FALSIFIED"]

    reason_codes: List[str] = []
    upgrade: List[str] = []
    downgrade: List[str] = []
    invalidation: List[str] = []

    # ── 2. 否决优先：核心假设证伪 → exit ─────────────────────────────
    if thesis_falsified:
        reason_codes.append("VETO_CORE_THESIS_FALSIFIED")
        if has_position is True:
            stage, action = STAGE_EXIT, "EXIT"
        elif has_position is False:
            stage, action = STAGE_EXIT, "WAIT"
            reason_codes.append("EXIT_MAPPED_TO_WAIT_NO_POSITION")
            reason_codes.append("REMOVED_FROM_RESEARCH_CANDIDATES")
        else:
            # 持仓未知：如实记录，不得伪称"明确未持仓"
            stage, action = STAGE_EXIT, "WAIT"
            reason_codes.append("EXIT_MAPPED_TO_WAIT_POSITION_UNKNOWN")
        invalidation.append("核心投资假设已证伪")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 3. 未知研究卡：observe（绝不回退 hold）───────────────────────
    if not score_known:
        reason_codes.append(
            "RESEARCH_SCORE_PARTIAL" if score_partial else "RESEARCH_SCORE_UNKNOWN"
        )
        if other_vetoes:
            reason_codes.append("VETO_NOTED")
            reason_codes.extend(
                sorted({str(v.get("veto_code")) for v in other_vetoes})
            )
        stage, action = STAGE_OBSERVE, "WAIT"
        upgrade.append("补齐研究评分（两项 0-100）后重新评估")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 4. 规则 3：研究分下降 / 冲突反证增加 / 研究分低 ──────────────
    score_down = score_change == "down"
    # [SCORE-005 修复轮 1] 非证伪 veto 不在此整体阻断——候选阶段确定后
    # 由 _stage_blocked_by 按该 veto 的 blocked_actions 做动作级核对
    conservative_down = score_down or score_low
    if conservative_down:
        if score_down:
            reason_codes.append("SCORE_DOWN")
        if score_low:
            reason_codes.append("RESEARCH_SCORE_LOW")
        if other_vetoes:
            reason_codes.append("VETO_ACTIVE")
            reason_codes.extend(
                sorted({str(v.get("veto_code")) for v in other_vetoes})
            )
        if has_position is True:
            stage, action = STAGE_RISK, "REDUCE"
            blocked_by = _stage_blocked_by(STAGE_RISK, other_vetoes)
            if blocked_by:
                stage, action = STAGE_HOLD, "HOLD"
                reason_codes.append(f"REDUCE_BLOCKED_BY_{blocked_by}")
            else:
                reason_codes.append("RISK_STAGE_REDUCE")
                downgrade.append("研究分下降且冲突/反证增加，进入风控减仓")
        elif has_position is False:
            stage, action = STAGE_OBSERVE, "WAIT"
            reason_codes.append("ENTRY_BLOCKED")
            reason_codes.append("REMOVED_FROM_RESEARCH_CANDIDATES")
            downgrade.append("研究分下降且冲突/反证增加，阻断进入并移出候选")
        else:
            stage, action = STAGE_OBSERVE, "WAIT"
            reason_codes.append("POSITION_UNKNOWN_NO_POSITION_ACTION")
        return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

    # ── 5. 规则 1：研究分高但时机/组合未就绪 ─────────────────────────
    if score_high:
        if not entry_timing_ok:
            reason_codes.append("TIMING_NOT_READY")
            stage, action = _hold_or_observe(has_position)
            if has_position is True:
                reason_codes.append("HOLD_NO_RISK")
            upgrade.append("入场时机触发价确认后重新评估")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)
        if not portfolio_allowed:
            reason_codes.append("PORTFOLIO_BLOCKED")
            stage, action = _hold_or_observe(has_position)
            if has_position is True:
                reason_codes.append("HOLD_NO_RISK")
            downgrade.append("组合适配不允许，等待仓位空间")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

        # ── 6. 规则 2：梯子（仅明确未持仓），随后动作级 veto 核对 ────
        if has_position is True:
            reason_codes.append("HOLD_NO_RISK")
            reason_codes.append("ALREADY_POSITION_NO_REENTRY")
            if other_vetoes:
                # 已持仓时非证伪 veto 只拦入场动作，如实备注不改变持有
                reason_codes.append("VETO_NOTED")
                reason_codes.extend(
                    sorted({str(v.get("veto_code")) for v in other_vetoes})
                )
            upgrade.append("已持仓不重复建仓；按持有管理并跟踪证伪信号")
            return _build(
                STAGE_HOLD, "HOLD", reason_codes, upgrade, downgrade, invalidation,
            )
        if has_position is None:
            reason_codes.append("POSITION_UNKNOWN_NO_POSITION_ACTION")
            upgrade.append("确认持仓状态后重新评估")
            return _build(
                STAGE_OBSERVE, "WAIT", reason_codes, upgrade, downgrade, invalidation,
            )

        candidate = STAGE_TRIAL
        if has_confirm_status is True and has_retreat_condition is True:
            candidate = STAGE_ATTACK
        elif _evidence_classes(confirm_evidence_count) >= 2:
            candidate = STAGE_CONFIRM
        if candidate == STAGE_TRIAL:
            # [SCORE-005 修复轮 1] 区分"明确为零"与"尚未提供"
            if confirm_evidence_count is None:
                reason_codes.append("CONFIRM_EVIDENCE_COUNT_UNKNOWN")
            else:
                reason_codes.append("CONFIRM_EVIDENCE_INSUFFICIENT")

        # 动作级否决核对：沿 attack→confirm→trial 降级链找第一个未被
        # blocked_actions 禁止的阶段；trial 也被禁则 observe+WAIT。
        chain = [STAGE_ATTACK, STAGE_CONFIRM, STAGE_TRIAL]
        start = chain.index(candidate)
        final_stage = None
        for stage_option in chain[start:]:
            blocker = _stage_blocked_by(stage_option, other_vetoes)
            if blocker is None:
                final_stage = stage_option
                break
        if final_stage is None:
            reason_codes.append("ENTRY_BLOCKED")
            reason_codes.append("VETO_ACTIVE")
            return _build(
                STAGE_OBSERVE, "WAIT", reason_codes, upgrade, downgrade, invalidation,
            )
        if final_stage != candidate:
            reason_codes.append(f"DEMUX_{candidate.upper()}_BLOCKED_BY_VETO")
        reason_codes.append(f"LADDER_{final_stage.upper()}")
        upgrade, downgrade = _ladder_conditions(final_stage, upgrade, downgrade)
        return _build(
            final_stage, "ENTER", reason_codes, upgrade, downgrade, invalidation,
        )

    # ── 7. 研究分中等/偏低（无 veto、无下降）────────────────────────
    reason_codes.append("RESEARCH_SCORE_NOT_HIGH")
    if score_low:
        reason_codes.append("RESEARCH_SCORE_LOW")
    if score_partial:
        reason_codes.append("RESEARCH_SCORE_PARTIAL")
    if has_position is True:
        stage, action = STAGE_HOLD, "HOLD"
        reason_codes.append("HOLD_NO_RISK")
        if score_low:
            downgrade.append("研究分偏低，建议跟踪证据变化")
    else:
        stage, action = STAGE_OBSERVE, "WAIT"
        upgrade.append("研究分提升且时机合格后重新评估")
    return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)


def _hold_or_observe(has_position: Optional[bool]) -> Tuple[str, str]:
    if has_position is True:
        return STAGE_HOLD, "HOLD"
    return STAGE_OBSERVE, "WAIT"


def _evidence_classes(value: Any) -> int:
    """读取确认证据类数；None/非法返回 -1 表示"未提供"（不等于零）。"""
    if value is None:
        return -1
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


def _ladder_conditions(
    stage: str, upgrade: List[str], downgrade: List[str]
) -> Tuple[List[str], List[str]]:
    if stage == STAGE_CONFIRM:
        upgrade.append("出现高赔率窗口且已有明确撤退条件后可升进攻仓")
        downgrade.append("确认证据减少或被反证则降回试错/观察")
    elif stage == STAGE_ATTACK:
        upgrade.append("高赔率窗口兑现后按 PLAYBOOK 持有管理")
        retreat_note = "撤退条件触发或确认证据被反证则降级风控"
        if retreat_note not in upgrade:
            upgrade.append(retreat_note)
    else:
        upgrade.append("产业/客户订单/业绩至少两类证据增强后可升确认仓")
        downgrade.append("试错止损即降回观察")
    return upgrade, downgrade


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
