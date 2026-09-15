# [SCORE-005] playbook_stage_mapper
"""四卡结果 + 否决结果 → PLAYBOOK-001 七阶段与动作语义的确定性映射。

输入四卡（研究卡两项独立慢变量 / 入场时机 / 组合适配 / 分数变化）、
当前生命周期阶段与 SCORE-004 ``evaluate_unified_vetoes`` 的否决结果，
映射到 PLAYBOOK-001 七阶段（observe/trial/confirm/attack/hold/risk/
exit），同时保留 WAIT/ENTER/HOLD/REDUCE/EXIT 为底层兼容动作。

硬约束（任务卡 SCORE-005 + 修复轮 1/2）：
  - **研究卡量纲**：真实 ``research_score_snapshot`` 提供两个独立的
    0-100 慢变量（``research_evidence_confidence`` / ``thesis_quality``），
    本映射直接消费两个独立字段，**不做隐式平均、不合成单一研究分**
    （ADR-007 四卡分层）。"研究分高"= 两项均已知且均 ≥70；
    "研究分低"= 任一已知且 <50。任一缺失记 RESEARCH_SCORE_PARTIAL，
    双双缺失记 RESEARCH_SCORE_UNKNOWN——均不回退 hold。
  - **动作级否决语义**：先算候选阶段，再按各 veto 的 ``blocked_actions``
    判断该阶段动作是否被禁；只禁 CONFIRM 的 veto 不取消 TRIAL。
    梯子降级链 attack→confirm→trial→observe 逐级核对。
  - **七阶段 ↔ Buy/Risk Level 对应**（修复轮 2）：observe≈L0/1、
    trial≈L2（BUY_LEVEL_2）、confirm≈L3（BUY_LEVEL_3）、attack≈L4
    （BUY_LEVEL_4/ADD_RISK/RISK_LEVEL_4）。``_stage_blocked_by`` 按
    该对应关系消费 SCORE-004 的完整动作语义——LEVEL4 veto 不得被
    attack 阶段绕过。
  - **生命周期状态机（修复轮 2）**：``current_playbook_stage`` 输入
    区分"重复首次建仓"与"持仓后的阶段升级"。已持仓时梯子目标按
    observe(0)→trial(1)→confirm(2)→attack(3) 只能前进一步
    （SEQUENTIAL_CLAMP）；current==target 维持现状（HOLD）；
    current 未知时已持仓一律 hold（不得无据升级）。
  - **结构化输入严格归一化（fail-closed）**：veto_result 缺失/非字典、
    ``blocked`` 非布尔或与 ``vetoes`` 不一致、vetoes 项畸形或
    ``blocked_actions`` 缺失/非字符串列表、has_position 非
    True/False/None、entry_timing_ok / portfolio_allowed 非布尔——
    一律 observe+WAIT 并记结构冲突码。
  - **未知阶段绝不回退为 hold**；**缺持仓不得生成持仓动作**（含持仓
    未知时不伪称"明确未持仓"）。
  - **知识分不能单独触发 trial/confirm/attack**；分数 up 不是确认
    触发器（confirm 只看证据类数）。进攻阶段的撤退/反证条件写入
    ``invalidation_conditions``，不冒充升级依据。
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
    normalize_playbook_stage,
)
from tradingagents.tradeflow.playbook_contract import (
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

# [SCORE-005 修复轮 2] 七阶段 ↔ Buy/Risk Level 对应关系：
#   observe ≈ L0/L1（观察/禁止开仓）、trial ≈ L2（条件试仓）、
#   confirm ≈ L3（确认加仓）、attack ≈ L4（进攻仓，含 ADD_RISK）。
# 阶段被 veto 阻断的判定：blocked_actions 与该阶段的动作同义词集合
# 相交（含对应 Level 动作），LEVEL4 veto 因此不得被 attack 绕过。
_STAGE_ACTIONS: Dict[str, Tuple[str, ...]] = {
    STAGE_OBSERVE: ("WAIT",),
    STAGE_TRIAL: ("TRIAL", "ENTER", "BUY_LEVEL_2"),
    STAGE_CONFIRM: ("CONFIRM", "ENTER", "BUY_LEVEL_3"),
    STAGE_ATTACK: ("ATTACK", "ENTER", "BUY_LEVEL_4", "ADD_RISK", "RISK_LEVEL_4"),
    STAGE_HOLD: ("HOLD",),
    STAGE_RISK: ("REDUCE",),
    STAGE_EXIT: ("EXIT",),
}

#: SCORE-004 契约中的已知动作全集（含各 Level 动作）
_KNOWN_ACTIONS = {a.upper() for actions in _STAGE_ACTIONS.values() for a in actions}

# 梯子顺序（用于生命周期只能前进一步的限制）
_LADDER_ORDER = {STAGE_OBSERVE: 0, STAGE_TRIAL: 1, STAGE_CONFIRM: 2, STAGE_ATTACK: 3}


def _read_0_100(value: Any) -> Optional[float]:
    """读取 0-100 分值；非数值/NaN/越界返回 None（未知，不得猜）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value < 0 or value > 100:
        return None
    return value


def _normalize_strict_bool(value: Any) -> Optional[bool]:
    """严格布尔归一化：True/False 原样；其余（None/字符串/数字）→ None。"""
    if value is True or value is False:
        return value
    return None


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
    """严格归一化 SCORE-004 否决结果（[修复轮 2] fail-closed 加严）。

    结构非法时返回冲突列表——调用方必须 observe+WAIT：
      - veto_result 为 None（SCORE-004 结果缺失）或非字典
      - ``blocked`` 非布尔；与 ``vetoes`` 的有无不一致
      - veto 项非 dict、缺 veto_code，或 ``blocked_actions`` 缺失/
        非列表/含非字符串项（字符串会被逐字符误匹配）
    """
    conflicts: List[str] = []
    if veto_result is None:
        return [], ["VETO_RESULT_MISSING"]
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
        actions = item.get("blocked_actions")
        # [SCORE-005 修复轮 4] 动作列表必须非空且全部属于已知动作枚举：
        # 空列表/未知动作会让 _stage_blocked_by 永不命中 → fail-open
        if not isinstance(actions, list) or not actions:
            conflicts.append("VETO_ITEM_MALFORMED")
            continue
        if any(
            not isinstance(a, str) or a.upper() not in _KNOWN_ACTIONS
            for a in actions
        ):
            conflicts.append("VETO_ITEM_MALFORMED")
            continue
        normalized.append(item)
    if not conflicts and blocked != bool(normalized):
        conflicts.append("VETO_BLOCKED_VETOTES_INCONSISTENT")
    return normalized, conflicts


def _stage_blocked_by(stage: str, vetoes: List[Dict[str, Any]]) -> Optional[str]:
    """返回第一个阻断该阶段动作的 veto_code；无则 None。"""
    actions = set(_STAGE_ACTIONS.get(stage, ("WAIT",)))
    for veto in vetoes:
        blocked = {a.upper() for a in (veto.get("blocked_actions") or [])}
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
    current_playbook_stage: Any = None,
    confirm_evidence_count: Any = None,
    has_confirm_status: Any = None,
    has_retreat_condition: Any = None,
) -> Dict[str, Any]:
    """确定性映射入口（详见模块 docstring 的约束与返回契约）。

    [SCORE-005 修复轮 7/10] 出口统一施加全局安全状态不变量；入口对
    confirm/retreat 脏值**归一化为未知并记录 *_INVALID 标记**（不再
    早退）——核心证伪门禁优先裁决，标记合并进最终原因码供审计。
    """
    # [SCORE-005 修复轮 10] 入口归一化：脏值 → 未知 + INVALID 标记
    confirm_invalid = (
        has_confirm_status is not None
        and not isinstance(has_confirm_status, bool)
    )
    retreat_invalid = (
        has_retreat_condition is not None
        and not isinstance(has_retreat_condition, bool)
    )
    invalid_markers = (
        ["CONFIRM_STATUS_INVALID"] if confirm_invalid else []
    ) + (["RETREAT_CONDITION_INVALID"] if retreat_invalid else [])
    norm_confirm = None if confirm_invalid else has_confirm_status
    norm_retreat = None if retreat_invalid else has_retreat_condition

    result = _map_playbook_stage_inner(
        research_evidence_confidence=research_evidence_confidence,
        thesis_quality=thesis_quality,
        entry_timing_ok=entry_timing_ok,
        portfolio_allowed=portfolio_allowed,
        score_change=score_change,
        veto_result=veto_result,
        has_position=has_position,
        current_playbook_stage=current_playbook_stage,
        confirm_evidence_count=confirm_evidence_count,
        has_confirm_status=norm_confirm,
        has_retreat_condition=norm_retreat,
    )

    # [SCORE-005 修复轮 10] 全局安全状态不变量（risk/exit 保留）
    result = _apply_safety_stage_invariant(
        result, has_position=has_position, current_stage=current_playbook_stage,
    )

    # [SCORE-005 修复轮 11] 统一合并：INVALID 标记 + 全部命中 veto code
    # ——先于任何 fail-closed 返回执行，确保所有路径（含脏字段冻结）
    # 都保留真实否决原因，不再依赖 VETO_ 前缀或固定白名单猜测
    veto_codes: List[str] = []
    raw_vetoes = (
        veto_result.get("vetoes") if isinstance(veto_result, dict) else None
    )
    if isinstance(raw_vetoes, list):
        # [SCORE-005 修复轮 13] 仅在确为列表时提取（内层归一化已对
        # 非列表 fail-closed——外层重复遍历不得崩溃）
        for v in raw_vetoes:
            if isinstance(v, dict) and v.get("veto_code"):
                veto_codes.append(str(v["veto_code"]))
    veto_codes = sorted(set(veto_codes))

    codes = list(result.get("stage_reason_codes") or [])
    for c in invalid_markers + veto_codes:
        if c not in codes:
            codes.append(c)
    result["stage_reason_codes"] = codes

    if invalid_markers:
        # [SCORE-005 修复轮 12] CORE_THESIS 证伪裁决优先：inner 产出的
        # exit 阶段保留（已持仓 EXIT / 未持仓 WAIT + 移出候选，任务卡
        # 规则 4），标记已并入原因码——不被 _frozen_held_stage 覆盖成
        # observe 造成阶段与原因矛盾
        if result.get("playbook_stage") == STAGE_EXIT:
            return result
        # 脏字段 fail-closed：未持仓 observe+WAIT；已持仓保留合法当前
        # 阶段并冻结 HOLD；SAFETY_STAGE_PRESERVED 仅用于 risk/exit
        # 安全阶段（trial/confirm/attack 冻结不冒充安全保留），且去重
        stage, action = _frozen_held_stage(has_position, current_playbook_stage)
        if stage in ("risk", "exit") and "SAFETY_STAGE_PRESERVED" not in codes:
            codes.append("SAFETY_STAGE_PRESERVED")
        # [SCORE-005 修复轮 14] 冻结时清理动作派生原因（RISK_STAGE_REDUCE
        # 等），保留事实码、安全保留码、当前阶段码与结构化 veto code
        codes = [
            c for c in codes
            if c in _FACTUAL_KEEP_CODES
            or c.startswith("VETO_")
            or c == "SAFETY_STAGE_PRESERVED"
            or c.startswith("CURRENT_STAGE_")
            or c in veto_codes
        ]
        return _build(stage, action, codes, [], [], [])
    return result


_SAFETY_STAGES = ("risk", "exit")


# [SCORE-005 修复轮 8] 安全状态保留时可保留的事实性原因码（输入信号
# 与 veto code）；动作/迁移类原因（RISK_STAGE_REDUCE、LADDER_*、
# STAGE_PROGRESSION 等）在覆盖时剔除
_FACTUAL_KEEP_CODES = frozenset({
    "SCORE_DOWN", "RESEARCH_SCORE_LOW", "RESEARCH_SCORE_UNKNOWN",
    "RESEARCH_SCORE_PARTIAL", "RESEARCH_SCORE_NOT_HIGH",
    "EVIDENCE_COUNT_UNKNOWN", "CONFIRM_STATUS_UNKNOWN",
    "RETREAT_CONDITION_UNKNOWN", "CONFIRM_STATUS_LOST",
    "RETREAT_CONDITION_LOST", "CONFIRM_EVIDENCE_INSUFFICIENT",
    "CONFIRM_EVIDENCE_COUNT_UNKNOWN", "CONFIRM_EVIDENCE_COUNT_INVALID",
    "CONFIRM_STATUS_INVALID", "RETREAT_CONDITION_INVALID",
    "ENTRY_TIMING_UNKNOWN", "ENTRY_TIMING_INVALID",
    "PORTFOLIO_ALLOWED_UNKNOWN", "PORTFOLIO_ALLOWED_INVALID",
    "VETO_RESULT_MISSING", "VETO_RESULT_NOT_A_DICT",
    "VETO_BLOCKED_NOT_BOOL", "VETO_LIST_NOT_A_LIST",
    "VETO_ITEM_MALFORMED", "VETO_BLOCKED_VETOTES_INCONSISTENT",
    "VETO_STRUCTURE_CONFLICT", "VETO_ACTIVE", "VETO_NOTED",
    "VETO_CORE_THESIS_FALSIFIED", "ENTRY_BLOCKED",
    "HOLD_NO_RISK", "ALREADY_POSITION_STAGE_UNKNOWN",
    "POSITION_UNKNOWN_NO_POSITION_ACTION", "POSITION_STATUS_INVALID",
    "CURRENT_PLAYBOOK_STAGE_INVALID",
})


def _apply_safety_stage_invariant(
    result: Dict[str, Any],
    *,
    has_position: Any,
    current_stage: Any,
) -> Dict[str, Any]:
    """[SCORE-005 修复轮 7] 全局安全状态不变量。

    已持仓且当前阶段为 risk/exit 时，任何分支（结构非法、研究分未知、
    证据退化/未知、普通门禁）都不得把阶段改写为 hold/observe/trial，
    exit 亦不得降回 risk——恢复 hold/梯子必须有明确的风险解除/重新
    验证事件（本任务不存在该事件）。CORE_THESIS 明确证伪 → exit 属于
    安全升级，允许。
    """
    if has_position is not True:
        return result
    preserved = normalize_playbook_stage(current_stage)
    if preserved not in _SAFETY_STAGES:
        return result
    stage = result.get("playbook_stage")
    # [SCORE-005 修复轮 11] CORE_THESIS 驱动的 exit+EXIT 保留（任务卡
    # 规则 4：已持仓 exit + EXIT）——证伪不得被改写成 HOLD
    if preserved == STAGE_EXIT and stage == STAGE_EXIT \
            and result.get("execution_action") == "EXIT":
        return result
    if preserved == "risk" and stage == STAGE_EXIT:
        # 明确证伪信号驱动的安全升级（risk → exit 终态）
        return result
    guarded = dict(result)
    guarded["playbook_stage"] = preserved
    guarded["playbook_action_label"] = PLAYBOOK_STAGE_LABELS[preserved]
    guarded["execution_action"] = "HOLD"
    # [SCORE-005 修复轮 8] 同步重建原因码与条件：剔除与保留阶段冲突的
    # 动作/迁移原因（如 RISK_STAGE_REDUCE、"进入风控减仓"）与迁移条件，
    # 保留事实性输入信号与 veto code
    old_codes = list(guarded.get("stage_reason_codes") or [])
    guarded["stage_reason_codes"] = [
        c for c in old_codes if c in _FACTUAL_KEEP_CODES or c.startswith("VETO_")
    ] + ["SAFETY_STAGE_PRESERVED", f"CURRENT_STAGE_{preserved.upper()}"]
    guarded["upgrade_conditions"] = []
    guarded["downgrade_conditions"] = []
    return guarded


def _map_playbook_stage_inner(
    *,
    research_evidence_confidence: Any = None,
    thesis_quality: Any = None,
    entry_timing_ok: Any = None,
    portfolio_allowed: Any = None,
    score_change: Any = None,
    veto_result: Any = None,
    has_position: Any = None,
    current_playbook_stage: Any = None,
    confirm_evidence_count: Any = None,
    has_confirm_status: Any = None,
    has_retreat_condition: Any = None,
) -> Dict[str, Any]:
    """确定性映射（详见模块 docstring 的约束与返回契约）。"""

    # ── 0. 严格归一化（fail-closed）─────────────────────────────────
    has_position, position_conflict = _normalize_position(has_position)
    vetoes, veto_conflicts = _normalize_vetoes(veto_result)
    if position_conflict or veto_conflicts:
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

    timing = _normalize_strict_bool(entry_timing_ok)
    portfolio = _normalize_strict_bool(portfolio_allowed)
    timing_invalid = entry_timing_ok is not None and timing is None
    portfolio_invalid = portfolio_allowed is not None and portfolio is None

    current_stage = normalize_playbook_stage(current_playbook_stage)
    current_invalid = (
        current_playbook_stage not in (None, "")
        and current_stage is None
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

    # ── 3. 输入结构非法：fail-closed（fail-open 禁止）────────────────
    # veto_result 缺失（SCORE-004 结果未知）与时机/组合非布尔一并在此
    # 拦截；研究分未知独立处理（见分支 4，不混入结构冲突）。
    structural: List[str] = []
    if veto_result is None:
        structural.append("VETO_RESULT_MISSING")
    if timing_invalid:
        structural.append("ENTRY_TIMING_INVALID")
    if portfolio_invalid:
        structural.append("PORTFOLIO_ALLOWED_INVALID")
    if current_invalid:
        structural.append("CURRENT_PLAYBOOK_STAGE_INVALID")
    if structural:
        fail_codes = list(structural)
        if other_vetoes:
            fail_codes.extend(sorted({str(v.get("veto_code")) for v in other_vetoes}))
        return _build(
            STAGE_OBSERVE, "WAIT", fail_codes,
            ["修正缺失/非法输入后重新评估"], [], [],
        )

    # ── 4. 未知研究卡：observe（绝不回退 hold）───────────────────────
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

    # ── 5. 规则 3：研究分下降 / 冲突反证增加 / 研究分低 ──────────────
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

    # ── 6. 规则 1：研究分高但时机/组合未就绪 ─────────────────────────
    if score_high:
        # [SCORE-005 修复轮 2] 严格布尔：True=就绪；False/None/垃圾一律
        # 不就绪（None 额外记 UNKNOWN 码），任何情形都不得进入梯子
        if timing is not True:
            reason_codes.append("TIMING_NOT_READY")
            if timing is None:
                reason_codes.append("ENTRY_TIMING_UNKNOWN")
            stage, action = _frozen_held_stage(has_position, current_stage)
            if has_position is True:
                reason_codes.append("HOLD_NO_RISK")
            upgrade.append("入场时机触发价确认后重新评估")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)
        if portfolio is not True:
            reason_codes.append("PORTFOLIO_BLOCKED")
            if portfolio is None:
                reason_codes.append("PORTFOLIO_ALLOWED_UNKNOWN")
            stage, action = _frozen_held_stage(has_position, current_stage)
            if has_position is True:
                reason_codes.append("HOLD_NO_RISK")
            downgrade.append("组合适配不允许，等待仓位空间")
            return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)

        # timing/portfolio 均 True → 进入生命周期状态机（修复轮 2/3）
        # [SCORE-005 修复轮 3] 确认证据数严格接受非负整数；其余值
        # fail-closed（None=未提供单独记 UNKNOWN，不与明确为零混淆）
        evidence_count, count_error = _normalize_evidence_count(
            confirm_evidence_count
        )
        if count_error:
            reason_codes.append(count_error)
            stage, action = _frozen_held_stage(has_position, current_stage)
            if has_position is True:
                reason_codes.append("HOLD_NO_RISK")
            return _build(
                stage, action, reason_codes,
                ["提供非负整数证据类数后重新评估"], [], [],
            )
        if has_position is True:
            # 已持仓：进入阶段升级状态机（trial→confirm→attack 可真实前进）
            # [SCORE-005 修复轮 5] 传原始三态：None 在函数内归一化为
            # "未知 → 冻结当前阶段"，不得在门口压成 False 触发误降级
            return _progression_for_held(
                current_stage=current_stage,
                vetoes=other_vetoes,
                has_confirm_status=has_confirm_status,
                has_retreat_condition=has_retreat_condition,
                evidence_count=evidence_count,
            )
        if has_position is None:
            # [SCORE-005 修复轮 3] 持仓未知：不得进入建仓梯子生成 ENTER
            reason_codes.append("POSITION_UNKNOWN_NO_POSITION_ACTION")
            upgrade.append("确认持仓状态后重新评估")
            return _build(
                STAGE_OBSERVE, "WAIT", reason_codes, upgrade, downgrade, invalidation,
            )
        # 明确未持仓：首次建仓梯子（含动作级 veto 降级链）
        return _entry_ladder(
            vetoes=other_vetoes,
            confirmed=has_confirm_status is True,
            retreat_ready=has_retreat_condition is True,
            evidence_count=evidence_count,
        )

    # ── 7. 研究分中等/偏低（无 veto、无下降）────────────────────────
    reason_codes.append("RESEARCH_SCORE_NOT_HIGH")
    if score_low:
        reason_codes.append("RESEARCH_SCORE_LOW")
    if score_partial:
        reason_codes.append("RESEARCH_SCORE_PARTIAL")
    if has_position is True:
        # [SCORE-005 修复轮 5] 研究分中等：保留已持仓的合法梯子阶段，
        # 只冻结动作 HOLD（不得把 confirm/attack 抹成 hold 断链）
        stage, action = _frozen_held_stage(has_position, current_stage)
        reason_codes.append("HOLD_NO_RISK")
        if score_low:
            downgrade.append("研究分偏低，建议跟踪证据变化")
    else:
        stage, action = STAGE_OBSERVE, "WAIT"
        upgrade.append("研究分提升且时机合格后重新评估")
    return _build(stage, action, reason_codes, upgrade, downgrade, invalidation)


def _prerequisite_chain(stage: str) -> List[str]:
    """[SCORE-005 修复轮 3] 阶段的累计前置链。

    attack 必须继承 trial + confirm 的门禁；confirm 必须继承 trial 的
    门禁——前置阶段被 veto 阻断时，下游阶段不得绕过。
    """
    if stage == STAGE_ATTACK:
        return [STAGE_TRIAL, STAGE_CONFIRM, STAGE_ATTACK]
    if stage == STAGE_CONFIRM:
        return [STAGE_TRIAL, STAGE_CONFIRM]
    return [stage]


def _stage_blockers(stage: str, vetoes: List[Dict[str, Any]]) -> List[str]:
    """返回阻断该阶段动作的全部 veto code（保留具体否决原因）。"""
    actions = set(_STAGE_ACTIONS.get(stage, ("WAIT",)))
    blockers: List[str] = []
    for veto in vetoes:
        blocked = {a.upper() for a in (veto.get("blocked_actions") or [])}
        if actions & blocked:
            blockers.append(str(veto.get("veto_code")))
    return blockers


def _cumulatively_blocked(stage: str, vetoes: List[Dict[str, Any]]) -> Optional[str]:
    """累计前置核对：返回第一个阻断前置链中任一动作的 veto_code。"""
    for prerequisite in _prerequisite_chain(stage):
        blocker = _stage_blocked_by(prerequisite, vetoes)
        if blocker is not None:
            return blocker
    return None


def _entry_ladder(
    *,
    vetoes: List[Dict[str, Any]],
    confirmed: bool,
    retreat_ready: bool,
    evidence_count: int,
) -> Dict[str, Any]:
    """未持仓：首次建仓梯子（含动作级 + 累计前置 veto 降级链）。"""
    reason_codes: List[str] = []
    candidate = STAGE_TRIAL
    # [SCORE-005 修复轮 14] attack 候选需证据明确 ≥2：确认/撤退满足但
    # 证据明确不足（0/1）时采弱动作 trial，不得 attack+ENTER
    if confirmed and retreat_ready and evidence_count is not None and evidence_count >= 2:
        candidate = STAGE_ATTACK
    elif evidence_count is not None and evidence_count >= 2:
        candidate = STAGE_CONFIRM
    if candidate == STAGE_TRIAL:
        # 调用方已在严格校验后区分 None（UNKNOWN）与 0（INSUFFICIENT）
        if evidence_count is None:
            reason_codes.append("CONFIRM_EVIDENCE_COUNT_UNKNOWN")
        elif evidence_count < 2:
            reason_codes.append("CONFIRM_EVIDENCE_INSUFFICIENT")

    chain = [STAGE_ATTACK, STAGE_CONFIRM, STAGE_TRIAL]
    start = chain.index(candidate)
    final_stage = None
    blockers: List[str] = []
    for stage_option in chain[start:]:
        # 每级独立判断"自身+前置链"是否被禁；同时收集解释用 veto code
        for prerequisite in _prerequisite_chain(stage_option):
            blockers.extend(_stage_blockers(prerequisite, vetoes))
        if _cumulatively_blocked(stage_option, vetoes) is None:
            final_stage = stage_option
            break
        blockers = sorted(set(blockers))
    if final_stage is None:
        reason_codes.append("ENTRY_BLOCKED")
        reason_codes.append("VETO_ACTIVE")
        reason_codes.extend(blockers)
        return _build(
            STAGE_OBSERVE, "WAIT", reason_codes, [], [], [],
        )
    if final_stage != candidate:
        reason_codes.append(f"DEMUX_{candidate.upper()}_BLOCKED_BY_VETO")
    if blockers:
        reason_codes.extend(sorted(set(blockers)))
    reason_codes.append(f"LADDER_{final_stage.upper()}")
    upgrade, downgrade = _ladder_conditions(final_stage, [], [])
    return _build(
        final_stage, "ENTER", reason_codes, upgrade, downgrade, [],
    )


def _progression_for_held(
    *,
    current_stage: Optional[str],
    vetoes: List[Dict[str, Any]],
    has_confirm_status: Any,
    has_retreat_condition: Any,
    evidence_count: Optional[int],
) -> Dict[str, Any]:
    """已持仓：阶段升级/降级状态机（[SCORE-005 修复轮 13] 最终语义）。

    - current 未知 → hold（不得无据升级/重复建仓），veto 仅备注；
    - **明确证据退化**（evidence_count 明确 0/1）→ 目标 trial，优先于
      一切未知与确认/撤退信号（修复轮 6 finding 3）；
    - **证据未知**（evidence_count=None）→ 冻结当前阶段 + HOLD
      （无法区分升级/维持/降级；trial 亦不得凭未知证据升 confirm）；
      唯一例外：已处于 attack 且 confirm/retreat 明确失效 → 降级
      confirm（修复轮 7 处方：明确失效优先于未知）；
    - 证据明确 ≥2：confirmed+retreat 均 True → attack；confirmed 或
      retreat 明确 False → confirm（attack 前提明确不满足）；任一
      未知 → 冻结当前阶段（attack 待信号补齐）；
    - 晋升只前进一步（SEQUENTIAL_CLAMP）且必须通过累计前置 veto 核对
      （全部命中 veto code 记入原因）；稳态保留 current_stage。
    """
    reason_codes: List[str] = []
    if current_stage is None:
        reason_codes.append("HOLD_NO_RISK")
        reason_codes.append("ALREADY_POSITION_STAGE_UNKNOWN")
        if vetoes:
            reason_codes.append("VETO_NOTED")
            reason_codes.extend(sorted({str(v.get("veto_code")) for v in vetoes}))
        return _build(
            STAGE_HOLD, "HOLD", reason_codes,
            ["确认当前生命周期阶段后可评估升级"], [], [],
        )
    current_rank = _LADDER_ORDER.get(current_stage)
    if current_rank is None:
        # [SCORE-005 修复轮 6] hold/risk/exit 等非梯子安全阶段原样保留：
        # 完整数据路径不得把 risk/exit 自动恢复成 hold
        reason_codes.append("HOLD_NO_RISK")
        reason_codes.append(f"CURRENT_STAGE_{current_stage.upper()}")
        return _build(
            current_stage, "HOLD", reason_codes, [], [], [],
        )

    evidence_unknown = evidence_count is None
    evidence_declined = evidence_count is not None and evidence_count < 2
    confirmed = has_confirm_status is True
    retreat_ready = has_retreat_condition is True
    explicit_confirm_loss = has_confirm_status is False
    explicit_retreat_loss = has_retreat_condition is False
    confirm_unknown = has_confirm_status is None
    retreat_unknown = has_retreat_condition is None

    # ── 1. 明确证据退化：优先于一切未知与确认/撤退信号（修复轮 6
    # finding 3：ev 0/1 与确认/撤退冲突时 fail-closed 采弱动作）─────
    if evidence_declined:
        target = STAGE_TRIAL

    # ── 2. 证据未知：冻结当前阶段；唯 attack 明确失效例外降级 confirm
    # （修复轮 7 处方：明确失效优先于未知）────────────────────────────
    elif evidence_unknown:
        if current_stage == STAGE_ATTACK and (
            explicit_confirm_loss or explicit_retreat_loss
        ):
            target = STAGE_CONFIRM
        else:
            unknown_codes = ["EVIDENCE_COUNT_UNKNOWN"]
            if confirm_unknown:
                unknown_codes.append("CONFIRM_STATUS_UNKNOWN")
            if retreat_unknown:
                unknown_codes.append("RETREAT_CONDITION_UNKNOWN")
            return _build(
                current_stage, "HOLD", sorted(set(unknown_codes)),
                ["取得完整四卡信号后重新评估升级/降级"], [], [],
            )

    # ── 3. 证据明确 ≥2：确认/撤退信号决定 attack/confirm ──────────────
    elif confirmed and retreat_ready:
        target = STAGE_ATTACK
    elif confirm_unknown or retreat_unknown:
        # [SCORE-005 修复轮 13] attack 可得性未知：按当前阶段分层——
        # 已处于 confirm 及以上则冻结当前阶段（attack 待信号补齐，
        # 不凭未知信号升降级）；仍在 trial 则证据明确即可升 confirm
        # （确认门槛只需证据，未知旗标只影响 attack 候选）
        if current_rank is not None and current_rank >= 2:
            unknown_codes = (
                ["CONFIRM_STATUS_UNKNOWN"] if confirm_unknown else []
            ) + (["RETREAT_CONDITION_UNKNOWN"] if retreat_unknown else [])
            return _build(
                current_stage, "HOLD",
                ["STAGE_SUSTAINED"] + sorted(set(unknown_codes)),
                ["取得完整确认/撤退信号后重新评估"], [], [],
            )
        target = STAGE_CONFIRM
    elif confirmed is False or retreat_ready is False:
        target = STAGE_CONFIRM
    else:
        target = STAGE_CONFIRM

    # ── 单一目标-现阶段比较 ──────────────────────────────────────
    target_rank = _LADDER_ORDER[target]
    if target_rank < current_rank:
        reason_codes.append("STAGE_DOWNGRADED")
        if evidence_declined:
            reason_codes.append("CONFIRM_EVIDENCE_INSUFFICIENT")
        if explicit_confirm_loss:
            reason_codes.append("CONFIRM_STATUS_LOST")
        if explicit_retreat_loss:
            reason_codes.append("RETREAT_CONDITION_LOST")
        upgrade, downgrade = _ladder_conditions(target, [], [])
        return _build(target, "HOLD", reason_codes, upgrade, downgrade, [])
    if target_rank == current_rank:
        reason_codes.append("STAGE_SUSTAINED")
        reason_codes.append(f"CURRENT_STAGE_{current_stage.upper()}")
        return _build(
            current_stage, "HOLD", reason_codes,
            ["满足更高阶段条件后将按 PLAYBOOK 前进一步"], [], [],
        )
    clamped_rank = min(target_rank, current_rank + 1)
    target_stage = [
        s for s, r in _LADDER_ORDER.items() if r == clamped_rank
    ][0]
    blockers: List[str] = []
    for prerequisite in _prerequisite_chain(target_stage):
        blockers.extend(_stage_blockers(prerequisite, vetoes))
    blockers = sorted(set(blockers))
    if blockers:
        reason_codes.append(f"PROGRESSION_BLOCKED_BY_{blockers[0]}")
        reason_codes.append("STAGE_SUSTAINED")
        reason_codes.append(f"CURRENT_STAGE_{current_stage.upper()}")
        reason_codes.extend(blockers)
        return _build(
            current_stage, "HOLD", reason_codes,
            [f"{'、'.join(blockers)} 解除后可继续升级"], [], [],
        )
    reason_codes.append("STAGE_PROGRESSION")
    reason_codes.append(f"LADDER_{target_stage.upper()}")
    if clamped_rank != target_rank:
        reason_codes.append("SEQUENTIAL_CLAMP")
    upgrade, downgrade = _ladder_conditions(target_stage, [], [])
    return _build(
        target_stage, "ENTER", reason_codes, upgrade, downgrade, [],
    )


def _hold_or_observe(has_position: Optional[bool]) -> Tuple[str, str]:
    if has_position is True:
        return STAGE_HOLD, "HOLD"
    return STAGE_OBSERVE, "WAIT"


def _frozen_held_stage(
    has_position: Optional[bool],
    current_stage: Optional[str],
) -> Tuple[str, str]:
    """[SCORE-005 修复轮 5] 已持仓 fail-closed：保留**一切合法阶段**
    （含 risk/exit 等安全状态——安全状态不得因时机/组合数据缺失而自动
    解除，恢复到 hold 必须有明确的风险解除/重新验证事件），只把执行
    动作冻结为 HOLD。未持仓 → observe+WAIT；阶段未知/非法 → hold+HOLD。
    """
    if has_position is not True:
        return STAGE_OBSERVE, "WAIT"
    preserved = normalize_playbook_stage(current_stage)
    if preserved is not None:
        return preserved, "HOLD"
    return STAGE_HOLD, "HOLD"


def _normalize_evidence_count(
    value: Any,
) -> Tuple[Optional[int], Optional[str]]:
    """[SCORE-005 修复轮 3] 确认证据类数严格归一化。

    - ``None`` → ``(None, None)``：尚未提供（UNKNOWN，与明确为零区分）；
    - 非负整数 → ``(n, None)``；
    - 其余（字符串/布尔/负数/浮点等）→ ``(None,
      CONFIRM_EVIDENCE_COUNT_INVALID)``——fail-closed，不得伪装成
      "证据不足"。
    """
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, "CONFIRM_EVIDENCE_COUNT_INVALID"
    if isinstance(value, int) and value >= 0:
        return value, None
    return None, "CONFIRM_EVIDENCE_COUNT_INVALID"


def _ladder_conditions(
    stage: str, upgrade: List[str], downgrade: List[str]
) -> Tuple[List[str], List[str]]:
    if stage == STAGE_CONFIRM:
        upgrade.append("出现高赔率窗口且已有明确撤退条件后可升进攻仓")
        downgrade.append("确认证据减少或被反证则降回试错/观察")
    elif stage == STAGE_ATTACK:
        # [SCORE-005 修复轮 2] 撤退/反证是风险条件，写入
        # invalidation_conditions，不冒充升级依据
        upgrade.append("高赔率窗口兑现后按 PLAYBOOK 持有管理")
        downgrade.append("撤退条件触发则降回确认/持有")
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
