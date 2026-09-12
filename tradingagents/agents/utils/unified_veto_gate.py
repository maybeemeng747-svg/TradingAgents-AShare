# [SCORE-004] unified_veto_gate
"""八类硬性否决统一裁决层。

把研究证据覆盖、账户/权限、持仓重大风险、证据质量（传闻/弱源）和
核心假设证伪汇总成单一 ``vetoes`` 裁决结果：四卡（研究分/入场时机/
组合适配/分数变化）分数再高也不得绕过任一否决项。

设计约束（任务卡 SCORE-004）：
  - **复用不重写**：证据覆盖与冲突检查复用
    ``readiness_score.get_strong_action_gate``；Level 4 条件复用
    ``readiness_score.calculate_buy_level``（85%/85% + 既有全部条件）。
  - **只收紧不放宽**：既有 70%/85% 阈值原样沿用；冲突时取更保守结果。
  - **输出稳定契约**：``veto_code / severity / evidence_refs /
    blocked_actions / reason``；保留全部命中否决项，不只返回第一条。
  - **门禁优先级固定**：核心假设证伪 > 持仓重大风险 > 权限/账户否决 >
    证据否决 > 时机否决。
  - **缺数据不得猜**：覆盖度未知按"证据否决"处理（禁止强动作），
    不编造数值。
  - **持仓动作语义**：无持仓时不得输出 REDUCE/EXIT 持仓动作；
    逻辑退出语义安全映射为 WAIT/移出观察（与 C-001 一致）。
  - 纯确定性：不调用 LLM、不联网、不读写数据库。

使用示例::

    >>> from tradingagents.agents.utils.unified_veto_gate import (
    ...     evaluate_unified_vetoes,
    ... )
    >>> result = evaluate_unified_vetoes(
    ...     evidence={"source_coverage": 90, "evidence_coverage": 40},
    ...     account={"can_buy": False},
    ... )
    >>> result["blocked"]
    True
    >>> result["vetoes"][0]["blocked_actions"]
    ['ENTER', 'TRIAL', 'CONFIRM', 'ATTACK']
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from tradingagents.agents.utils.readiness_score import (
    calculate_buy_level,
    calculate_risk_level,
    get_strong_action_gate,
)

# ── 否决代码与固定优先级 ─────────────────────────────────────────────
# 优先级序（任务卡固定）：核心假设证伪 > 持仓重大风险 > 权限/账户否决 >
# 证据否决 > 时机否决。数值越小优先级越高。
VETO_PRIORITY: Dict[str, int] = {
    "CORE_THESIS_FALSIFIED": 0,      # 核心假设证伪
    "POSITION_MAJOR_RISK": 1,        # 持仓重大风险（首次大跌/跌停未打开）
    "ACCOUNT_BUY_FORBIDDEN": 2,      # 权限：用户不可买
    "POSITION_OVER_CONCENTRATION": 3,  # 账户：持仓超配禁止加风险
    "CASH_INSUFFICIENT": 4,          # 账户：现金不足禁止新增试错
    "EVIDENCE_COVERAGE_LOW": 5,      # 证据：核心覆盖 < 70%
    "LEVEL4_EVIDENCE_INSUFFICIENT": 6,  # 证据：Level 4 要求 85%/85% + 既有条件
    "RUMOR_WEAK_SOURCE_ONLY": 7,     # 证据：仅传闻/弱来源禁止确认仓
}

_SEVERITY_BY_CODE: Dict[str, str] = {
    "CORE_THESIS_FALSIFIED": "critical",
    "POSITION_MAJOR_RISK": "critical",
    "ACCOUNT_BUY_FORBIDDEN": "high",
    "POSITION_OVER_CONCENTRATION": "high",
    "CASH_INSUFFICIENT": "medium",
    "EVIDENCE_COVERAGE_LOW": "high",
    "LEVEL4_EVIDENCE_INSUFFICIENT": "medium",
    "RUMOR_WEAK_SOURCE_ONLY": "high",
}

_REASON_BY_CODE: Dict[str, str] = {
    "CORE_THESIS_FALSIFIED": "核心假设被公告澄清或事实反证，进入风控/退出候选",
    "POSITION_MAJOR_RISK": "首次大跌或跌停未打开，禁止进攻仓",
    "ACCOUNT_BUY_FORBIDDEN": "用户当前不可买，禁止 ENTER/试错/确认/进攻",
    "POSITION_OVER_CONCENTRATION": "当前持仓超配，禁止继续增加风险暴露",
    "CASH_INSUFFICIENT": "可用现金不足，禁止新增试错仓",
    "EVIDENCE_COVERAGE_LOW": "证据覆盖任一核心门禁低于 70%，禁止强动作",
    "LEVEL4_EVIDENCE_INSUFFICIENT": "Level 4 要求 source/evidence 均 ≥85% 及既有全部条件",
    "RUMOR_WEAK_SOURCE_ONLY": "仅传闻/弱来源支撑，禁止确认仓",
}

# 各否决默认阻断的动作集合（调用方可通过 request_actions 交集收紧）
# [SCORE-004 修复轮 1] CORE_THESIS_FALSIFIED 只禁新增风险，保留已持仓的
# REDUCE/EXIT（风险退出必须始终可用）；POSITION_OVER_CONCENTRATION 补齐
# CONFIRM/ATTACK（超配禁止一切增加风险暴露的动作）；EVIDENCE_COVERAGE_LOW
# 补齐 BUY_LEVEL_4/RISK_LEVEL_4（<70% 时 85% 门槛必然不满足）。
_BLOCKED_ACTIONS_BY_CODE: Dict[str, tuple] = {
    "CORE_THESIS_FALSIFIED": ("ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK"),
    "POSITION_MAJOR_RISK": ("ATTACK",),
    "ACCOUNT_BUY_FORBIDDEN": ("ENTER", "TRIAL", "CONFIRM", "ATTACK"),
    "POSITION_OVER_CONCENTRATION": (
        "ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK",
    ),
    "CASH_INSUFFICIENT": ("TRIAL",),
    "EVIDENCE_COVERAGE_LOW": (
        "ENTER", "TRIAL", "CONFIRM", "ATTACK", "BUY_LEVEL_4", "RISK_LEVEL_4",
    ),
    "LEVEL4_EVIDENCE_INSUFFICIENT": ("BUY_LEVEL_4", "RISK_LEVEL_4"),
    "RUMOR_WEAK_SOURCE_ONLY": ("CONFIRM",),
}

_EVIDENCE_CODES = ("EVIDENCE_COVERAGE_LOW", "LEVEL4_EVIDENCE_INSUFFICIENT",
                   "RUMOR_WEAK_SOURCE_ONLY")
_ACCOUNT_CODES = ("ACCOUNT_BUY_FORBIDDEN", "POSITION_OVER_CONCENTRATION",
                  "CASH_INSUFFICIENT")


def _coverage_value(evidence: Dict[str, Any], key: str) -> Optional[int]:
    """读取覆盖度；缺字段返回 None（未知不得猜成 0 或 100）。"""
    value = evidence.get(key)
    if isinstance(value, (int, float)) and value == value:  # NaN 防御
        return int(value)
    return None


def _clamp_actions(requested: Optional[List[str]], blocked: tuple) -> List[str]:
    """默认阻断集合与调用方请求动作集求交；未提供请求集时用默认全集。"""
    if requested:
        return [a for a in blocked if a in requested]
    return list(blocked)


def evaluate_unified_vetoes(
    *,
    evidence: Optional[Dict[str, Any]] = None,
    account: Optional[Dict[str, Any]] = None,
    market_event: Optional[Dict[str, Any]] = None,
    thesis: Optional[Dict[str, Any]] = None,
    position: Optional[Dict[str, Any]] = None,
    requested_actions: Optional[List[str]] = None,
    buy_level_inputs: Optional[Dict[str, Any]] = None,
    risk_level_inputs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """统一硬性否决裁决。

    参数（全部可选；缺字段按未知处理，不得编造）：
        evidence: ``source_coverage`` / ``evidence_coverage``（0-100），
            以及强动作门禁的冲突开关（fund_flow_unit_verified 等，语义与
            ``get_strong_action_gate`` 一致，默认通过）。
        account: ``can_buy``（用户可买权限）、``position_weight`` 与
            ``max_position_weight``（超配判定）、``cash_available`` 与
            ``min_cash_for_trial``（试错现金下限）。
        market_event: ``first_big_drop_unopened`` / ``limit_down_not_opened``
            （首次大跌或跌停未打开 → 禁进攻仓）。
        thesis: ``core_thesis_falsified``（核心假设被澄清/反证）及
            ``evidence_refs``。
        position: ``has_position``（None = 未知，不参与持仓动作语义改写）。
        requested_actions: 调用方拟执行的动作集（ENTER/TRIAL/CONFIRM/
            ATTACK/REDUCE/EXIT/BUY_LEVEL_4/RISK_LEVEL_4/ADD_RISK）；
            缺省时 vetoes 携带各否决的默认阻断全集。
        buy_level_inputs / risk_level_inputs: 请求 Level 4 晋升时复用
            ``calculate_buy_level`` / ``calculate_risk_level`` 的完整入参
            （85%/85% 与趋势/量能/主力流向/公告/冲突等既有条件），
            不平行重写表达式；仅在 requested_actions 含 BUY_LEVEL_4 /
            RISK_LEVEL_4 时评估。

    返回:
        {
            "blocked": bool,                 # 是否存在任一否决
            "vetoes": [ {veto_code, severity, priority, evidence_refs,
                         blocked_actions, reason}, ... ],  # 全部命中项
            "top_priority": {"veto_code", "priority"} | None,
            "priority_bucket": "core_thesis" / "position_risk" /
                "account" / "evidence" / "timing" / None,  # 最高优先级桶
            "action_semantics": {            # C-001 一致的持仓动作语义
                "requested_actions": [...],
                "allowed_actions": [...],
                "mapped_actions": {原动作: 映射后动作},  # REDUCE/EXIT→WAIT
            },
        }
    """
    evidence = dict(evidence or {})
    account = dict(account or {})
    market_event = dict(market_event or {})
    thesis = dict(thesis or {})
    position = dict(position or {})

    vetoes: List[Dict[str, Any]] = []

    def _add(code: str, evidence_refs: List[str]) -> None:
        vetoes.append(
            {
                "veto_code": code,
                "severity": _SEVERITY_BY_CODE[code],
                "priority": VETO_PRIORITY[code],
                "evidence_refs": list(evidence_refs),
                "blocked_actions": _clamp_actions(
                    requested_actions, _BLOCKED_ACTIONS_BY_CODE[code]
                ),
                "reason": _REASON_BY_CODE[code],
            }
        )

    # ── 1. 核心假设证伪（最高优先级）─────────────────────────────────
    if thesis.get("core_thesis_falsified") is True:
        refs = [str(r) for r in (thesis.get("evidence_refs") or [])]
        _add("CORE_THESIS_FALSIFIED", refs)

    # ── 2. 持仓重大风险：首次大跌/跌停未打开 ─────────────────────────
    if (
        market_event.get("first_big_drop_unopened") is True
        or market_event.get("limit_down_not_opened") is True
    ):
        _add("POSITION_MAJOR_RISK", [])

    # ── 3. 权限/账户否决 ────────────────────────────────────────────
    if account.get("can_buy") is False:
        _add("ACCOUNT_BUY_FORBIDDEN", [])
    weight = account.get("position_weight")
    max_weight = account.get("max_position_weight")
    if (
        isinstance(weight, (int, float))
        and isinstance(max_weight, (int, float))
        and weight > max_weight
    ):
        _add("POSITION_OVER_CONCENTRATION", [])
    cash = account.get("cash_available")
    min_cash = account.get("min_cash_for_trial")
    if (
        isinstance(cash, (int, float))
        and isinstance(min_cash, (int, float))
        and cash < min_cash
    ):
        _add("CASH_INSUFFICIENT", [])

    # ── 4. 证据否决：复用既有门禁，不重写阈值 ────────────────────────
    source = _coverage_value(evidence, "source_coverage")
    evidence_cov = _coverage_value(evidence, "evidence_coverage")
    coverage_unknown = source is None or evidence_cov is None
    # [SCORE-004 修复轮 1] 公开契约是 position.has_position（布尔），
    # 统一派生为 get_strong_action_gate 的三态；不再读取 position.status
    _has_pos = position.get("has_position")
    if _has_pos is True:
        position_status = "has_position"
    elif _has_pos is False:
        position_status = "no_position"
    else:
        position_status = "unknown"
    gate = get_strong_action_gate(
        source_coverage=0 if source is None else source,
        evidence_coverage=0 if evidence_cov is None else evidence_cov,
        fund_flow_unit_verified=bool(evidence.get("fund_flow_unit_verified", True)),
        fund_flow_not_mixed=bool(evidence.get("fund_flow_not_mixed", True)),
        no_execution_field_conflict=bool(
            evidence.get("no_execution_field_conflict", True)
        ),
        no_unresolved_analyst_conflict=bool(
            evidence.get("no_unresolved_analyst_conflict", True)
        ),
        no_execution_zone_conflict=bool(
            evidence.get("no_execution_zone_conflict", True)
        ),
        position_status=position_status,
        contains_strong_action=bool(evidence.get("contains_strong_action", False)),
        name_mismatch=bool(evidence.get("name_mismatch", False)),
    )
    if coverage_unknown or not gate["passed"]:
        # 缺数据不得猜：覆盖未知与不足同样禁止强动作，原因注明未知来源
        reasons = list(gate["failures"])
        if coverage_unknown:
            reasons.append(
                "source/evidence_coverage 缺失（未知不得视为满足）"
            )
        veto = {
            "veto_code": "EVIDENCE_COVERAGE_LOW",
            "severity": _SEVERITY_BY_CODE["EVIDENCE_COVERAGE_LOW"],
            "priority": VETO_PRIORITY["EVIDENCE_COVERAGE_LOW"],
            "evidence_refs": reasons,
            "blocked_actions": _clamp_actions(
                requested_actions,
                _BLOCKED_ACTIONS_BY_CODE["EVIDENCE_COVERAGE_LOW"],
            ),
            "reason": _REASON_BY_CODE["EVIDENCE_COVERAGE_LOW"],
        }
        vetoes.append(veto)

    # Level 4：仅当调用方请求 Level 4 晋升时评估（未持仓/未知在既有规则中
    # 本就封顶 Level 2，不应视为否决）。复用 calculate_buy_level /
    # calculate_risk_level 的既有全部条件（85%/85% + 趋势/量能/主力流向/
    # 公告/冲突），不平行重写表达式。
    wants_buy_level4 = bool(requested_actions) and "BUY_LEVEL_4" in requested_actions
    wants_risk_level4 = (
        bool(requested_actions) and "RISK_LEVEL_4" in requested_actions
    )
    # [SCORE-004 修复轮 1] Level 4 缺输入一律 fail-closed：缺失数据不能
    # 证明满足 85% 门槛，跳过校验等于放行。
    if wants_buy_level4:
        if buy_level_inputs:
            level_result = calculate_buy_level(**buy_level_inputs)
            buy_ok = level_result.get("level") == 4
            buy_ref = (
                level_result.get("note")
                or "buy_level 未达 4：既有条件不满足（含 85%/85%）"
            )
        else:
            buy_ok = False
            buy_ref = "请求 BUY_LEVEL_4 但未提供 buy_level_inputs（缺数据不得视为满足）"
        if not buy_ok:
            vetoes.append({
                "veto_code": "LEVEL4_EVIDENCE_INSUFFICIENT",
                "severity": _SEVERITY_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
                "priority": VETO_PRIORITY["LEVEL4_EVIDENCE_INSUFFICIENT"],
                "evidence_refs": [buy_ref],
                "blocked_actions": _clamp_actions(
                    requested_actions,
                    _BLOCKED_ACTIONS_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
                ),
                "reason": _REASON_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
            })
    if wants_risk_level4:
        if risk_level_inputs:
            risk_result = calculate_risk_level(**risk_level_inputs)
            risk_ok = risk_result.get("level") == 4
            risk_ref = (
                risk_result.get("note")
                or "risk_level 未达 4：既有条件不满足（含 85%/85%）"
            )
        else:
            risk_ok = False
            risk_ref = "请求 RISK_LEVEL_4 但未提供 risk_level_inputs（缺数据不得视为满足）"
        if not risk_ok:
            vetoes.append({
                "veto_code": "LEVEL4_EVIDENCE_INSUFFICIENT",
                "severity": _SEVERITY_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
                "priority": VETO_PRIORITY["LEVEL4_EVIDENCE_INSUFFICIENT"],
                "evidence_refs": [risk_ref],
                "blocked_actions": _clamp_actions(
                    requested_actions,
                    _BLOCKED_ACTIONS_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
                ),
                "reason": _REASON_BY_CODE["LEVEL4_EVIDENCE_INSUFFICIENT"],
            })

    # ── 5. 证据质量：仅传闻/弱来源禁止确认仓 ────────────────────────
    if thesis.get("only_rumor_or_weak_sources") is True:
        _add("RUMOR_WEAK_SOURCE_ONLY", [])

    # ── 汇总：去重、按固定优先级排序 ────────────────────────────────
    # [SCORE-004 修复轮 1] 同码否决合并：blocked_actions 与 evidence_refs
    # 取并集（如 Buy/Risk 双侧同时失败时不得丢掉任一侧的阻断或原因），
    # 其余字段取首个非空值。
    merged_by_code: Dict[str, Dict[str, Any]] = {}
    for v in vetoes:
        code = v["veto_code"]
        existing = merged_by_code.get(code)
        if existing is None:
            merged_by_code[code] = dict(v)
            continue
        for action in v["blocked_actions"]:
            if action not in existing["blocked_actions"]:
                existing["blocked_actions"] = existing["blocked_actions"] + [action]
        for ref in v["evidence_refs"]:
            if ref not in existing["evidence_refs"]:
                existing["evidence_refs"] = existing["evidence_refs"] + [ref]

    deduped: List[Dict[str, Any]] = [
        merged_by_code[code]
        for code in sorted(merged_by_code, key=lambda c: (VETO_PRIORITY[c], c))
    ]

    top = deduped[0] if deduped else None
    priority_bucket = None
    if top is not None:
        code = top["veto_code"]
        if code == "CORE_THESIS_FALSIFIED":
            priority_bucket = "core_thesis"
        elif code == "POSITION_MAJOR_RISK":
            priority_bucket = "position_risk"
        elif code in _ACCOUNT_CODES:
            priority_bucket = "account"
        elif code in _EVIDENCE_CODES:
            priority_bucket = "evidence"
        else:
            priority_bucket = "timing"

    # ── 持仓动作语义（与 C-001 一致）────────────────────────────────
    requested = list(requested_actions or [])
    has_position = position.get("has_position")
    blocked_by_vetoes = {a for v in deduped for a in v["blocked_actions"]}
    allowed = [a for a in requested if a not in blocked_by_vetoes]
    mapped: Dict[str, str] = {}
    if has_position is False:
        for action in requested:
            if action in ("REDUCE", "EXIT"):
                # 无持仓不得输出 REDUCE/EXIT 持仓动作：映射为 WAIT
                # （逻辑退出语义 → WAIT/移出观察），并从 allowed 排除
                mapped[action] = "WAIT"
                if action in allowed:
                    allowed.remove(action)

    return {
        "blocked": bool(deduped),
        "vetoes": deduped,
        "top_priority": (
            {"veto_code": top["veto_code"], "priority": top["priority"]}
            if top
            else None
        ),
        "priority_bucket": priority_bucket,
        "action_semantics": {
            "requested_actions": requested,
            "allowed_actions": allowed,
            "mapped_actions": mapped,
        },
    }
