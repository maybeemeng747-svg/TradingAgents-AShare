# [SCORE-005A] stage_service_adapter
"""七阶段裁决生产服务适配层。

把 SCORE-005 的纯函数裁决器（``map_playbook_stage``）接入 TA 报告与
TradeFlow 候选详情的只读服务链：生产响应使用同一个七阶段真源，本模块
只做字段映射与 fail-closed 状态标注，**不在 service 层复制阈值或重新
解释四卡**。

输入（全部可选；缺失按未知处理，绝不编造）：
  - research_score_snapshot: [SCORE-001B] ``snapshot_to_api_dict`` 输出
    （研究卡两独立 0-100 慢变量在 ``snapshot.scores``）；
  - entry_timing_card: [SCORE-002] ``entry_timing_to_dict`` 输出；
  - portfolio_fit_card: [SCORE-003] ``portfolio_fit_to_dict`` 输出
    （含 tradable_by_user / position_overweight / insufficient_cash
    显式三态事实）；
  - veto_result: [SCORE-004] ``evaluate_unified_vetoes`` 输出；
  - has_position / current_playbook_stage: 调用方上下文三态。

fail-closed 契约：resolver 异常 → observe+WAIT + STAGE_RESOLVER_ERROR；
veto 输入缺失/结构非法 → observe+WAIT + veto_missing 状态；SCORE-001B
快照仅 ``HAS_DATA`` 白名单允许消费分数（[修复轮 3] 其余状态一律未知，
残留高分不得驱动升级）；SCORE-002 卡 data_status 非 ok/partial → 时机
视为未知（stale/failed 保留真实失败标签）；SCORE-003 卡放行 True 需要
状态可用 + context_unknown=False + 账户关键事实全部明确无阻断；持仓
显式事实互相矛盾 → None + position_conflict（[修复轮 3] 不择一采信）；
证据未知 → 冻结当前阶段 + EVIDENCE_COUNT_UNKNOWN；confirm/retreat
未知 → 冻结当前阶段（不升级）。只读：不写数据库、不调用 LLM。

``extract_report_stage_context`` 负责从报告 result_data 读取现有显式
上下文（PLAYBOOK-001 契约阶段/持仓数值事实、SCORE-004 veto
read-if-present、两卡 read-if-present），service 层不得硬编码替代。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from tradingagents.tradeflow.playbook_contract import is_valid_playbook_stage
from tradingagents.tradeflow.playbook_stage_mapper import map_playbook_stage

# [SCORE-005A] 入场时机"合格"的生产阈值——本适配层是七阶段门禁对该
# 卡片的唯一消费契约（SCORE-002 卡片本身不产出判定字段，阈值只在
# 这一处定义，供报告与候选详情共用）
ENTRY_TIMING_OK_MIN = 70.0

STAGE_INPUT_RESEARCH = "research_card"
STAGE_INPUT_ENTRY_TIMING = "entry_timing_card"
STAGE_INPUT_PORTFOLIO = "portfolio_fit_card"
STAGE_INPUT_VETO = "veto_result"
STAGE_INPUT_POSITION = "position"
STAGE_INPUT_STAGE = "current_stage"


def _read_0_100(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value < 0 or value > 100:
        return None
    return value


def _extract_research_scores(
    research_score_snapshot: Any,
) -> Tuple[Optional[float], Optional[float], str]:
    """从 SCORE-001B api dict 提取两独立研究慢变量（0-100）。

    [SCORE-005A 修复轮 3] 白名单制：仅顶层 ``status == "HAS_DATA"`` 的
    快照允许消费携带的分数；STALE / FAILED / NORMAL_NO_DATA /
    LOW_CONFIDENCE / 未知或缺失状态下一律视为未知（返回小写状态标签），
    残留高分不得驱动升级。
    """
    if not isinstance(research_score_snapshot, dict):
        return None, None, "missing"
    status = str(research_score_snapshot.get("status") or "")
    if status != "HAS_DATA":
        return None, None, (status.lower() or "missing")
    snap = research_score_snapshot.get("snapshot")
    if not isinstance(snap, dict):
        return None, None, "invalid"
    scores = snap.get("scores")
    if not isinstance(scores, dict):
        return None, None, "invalid"
    rec = scores.get("research_evidence_confidence")
    thesis = scores.get("thesis_quality")
    if not isinstance(rec, (int, float)) or isinstance(rec, bool):
        return None, None, "invalid"
    if not isinstance(thesis, (int, float)) or isinstance(thesis, bool):
        return None, None, "invalid"
    return float(rec), float(thesis), "ok"


def _extract_entry_timing_ok(
    entry_timing_card: Any,
) -> Tuple[Optional[bool], str]:
    """从 SCORE-002 卡片提取入场时机三态。

    [SCORE-005A 修复轮 3] 先归一化卡片状态、再校验分值：``data_status``
    为 stale/failed 时即使无分值也保留真实失败原因（不得降级成
    missing）；只有 ok/partial 的卡片允许产生 True/False 判定。
    阈值 ENTRY_TIMING_OK_MIN 只在此一处定义。
    """
    if not isinstance(entry_timing_card, dict):
        return None, "missing"
    data_status = str(entry_timing_card.get("data_status") or "")
    if data_status in ("stale", "failed"):
        return None, data_status
    if data_status == "missing":
        return None, "missing"
    if data_status not in ("ok", "partial"):
        return None, data_status or "unknown"
    value = entry_timing_card.get("entry_timing")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "missing"
    return (float(value) >= ENTRY_TIMING_OK_MIN), data_status


def _extract_portfolio_allowed(
    portfolio_fit_card: Any,
) -> Tuple[Optional[bool], str]:
    """从 SCORE-003 卡片显式事实推导组合允许三态。

    [SCORE-005A 修复轮 3] ``True``（放行）必须同时满足：卡片状态可用
    （ok/partial）、``context_unknown`` 非 True、账户关键事实全部明确
    且无阻断（``tradable_by_user=True`` 且 ``position_overweight=False``
    且 ``insufficient_cash=False``）。任一关键事实未知 → None（未知），
    高分卡不得借未知上下文放行进攻动作。明确阻断事实
    （tradable=False / overweight=True / insufficient=True）仍直接
    → False（阻断是保守方向，不依赖其余事实）。
    """
    if not isinstance(portfolio_fit_card, dict):
        return None, "missing"
    data_status = str(portfolio_fit_card.get("data_status") or "")
    if data_status == "missing":
        return None, "missing"
    if data_status in ("stale", "failed"):
        return None, data_status
    if data_status not in ("ok", "partial"):
        return None, (data_status.lower() or "unknown")
    tradable = portfolio_fit_card.get("tradable_by_user")
    overweight = portfolio_fit_card.get("position_overweight")
    insufficient = portfolio_fit_card.get("insufficient_cash")
    if tradable is False:
        return False, "ok"
    if overweight is True or insufficient is True:
        return False, "ok"
    if portfolio_fit_card.get("context_unknown") is True:
        return None, "unknown"
    if tradable is True and overweight is False and insufficient is False:
        return True, "ok"
    return None, "unknown"


def extract_stage_inputs(
    *,
    research_score_snapshot: Any = None,
    entry_timing_card: Any = None,
    portfolio_fit_card: Any = None,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """把三张卡归一化为 map_playbook_stage 入参与逐卡 input_status。"""
    inputs: Dict[str, Any] = {}
    input_status: Dict[str, str] = {}

    rec, thesis, research_status = _extract_research_scores(
        research_score_snapshot
    )
    if research_score_snapshot is None:
        research_status = "missing"
    inputs["research_evidence_confidence"] = rec
    inputs["thesis_quality"] = thesis
    input_status[STAGE_INPUT_RESEARCH] = research_status or "missing"

    timing_ok, timing_status = _extract_entry_timing_ok(entry_timing_card)
    inputs["entry_timing_ok"] = timing_ok
    input_status[STAGE_INPUT_ENTRY_TIMING] = timing_status or "missing"

    portfolio_allowed, portfolio_status = _extract_portfolio_allowed(
        portfolio_fit_card
    )
    inputs["portfolio_allowed"] = portfolio_allowed
    input_status[STAGE_INPUT_PORTFOLIO] = portfolio_status or "missing"

    return inputs, input_status


def extract_report_stage_context(
    result_data: Any,
) -> Dict[str, Any]:
    """[SCORE-005A 修复] 从报告 result_data 读取现有显式七阶段上下文。

    只读取结构化显式字段，不从自由文本猜测（PLAYBOOK-001 契约与
    SCORE-004 read-if-present）：
      - current_playbook_stage ← ``result_data["playbook_stage"]``
        （``is_valid_playbook_stage`` 校验，非法值不透传）；
      - has_position ← 契约显式数值事实（``current_position_pct`` 与
        ``core_position_qty``/``tactical_position_qty``）。[修复轮 3]
        两类事实同时存在且互相矛盾（如 pct=0 但正数持仓数量）→
        None + ``position_fact_status="position_conflict"``（fail-closed，
        绝不择一采信）；事实不足 → None（unknown）；
      - veto_result ← ``result_data["veto_result"]``（read-if-present，
        供 SCORE-004 未来接入生产链，今天缺省为 None 并如实标注）；
      - entry_timing_card / portfolio_fit_card ← 同名键 read-if-present。

    返回 dict 含 ``position_fact_status``（missing/unknown/ok/
    position_conflict），由报告接线透传给 ``build_stage_adjudication``
    记入 input_status 供审计。
    """
    ctx: Dict[str, Any] = {
        "current_playbook_stage": None,
        "has_position": None,
        "position_fact_status": "missing",
        "veto_result": None,
        "entry_timing_card": None,
        "portfolio_fit_card": None,
    }
    if not isinstance(result_data, dict):
        return ctx

    veto = result_data.get("veto_result")
    if isinstance(veto, dict):
        ctx["veto_result"] = veto

    stage = result_data.get("playbook_stage")
    if stage not in (None, "") and is_valid_playbook_stage(stage):
        ctx["current_playbook_stage"] = stage

    timing_card = result_data.get("entry_timing_card")
    if isinstance(timing_card, dict):
        ctx["entry_timing_card"] = timing_card
    fit_card = result_data.get("portfolio_fit_card")
    if isinstance(fit_card, dict):
        ctx["portfolio_fit_card"] = fit_card

    contract = result_data.get("playbook_contract")
    if not isinstance(contract, dict):
        return ctx

    def _clean_non_negative(value: Any) -> Optional[float]:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        value = float(value)
        return value if value >= 0 else None

    pct = _clean_non_negative(contract.get("current_position_pct"))
    core = _clean_non_negative(contract.get("core_position_qty"))
    tactical = _clean_non_negative(contract.get("tactical_position_qty"))
    explicit_qtys = [q for q in (core, tactical) if q is not None]

    if pct is not None and explicit_qtys:
        # [修复轮 4] 任一明确正数量都与 pct=0 构成冲突——不要求
        # 两个数量字段同时存在（pct=0 + core=100 + tactical=None
        # 曾被误判为未持仓）
        pct_has = pct > 0
        qty_has = any(q > 0 for q in explicit_qtys)
        if pct_has != qty_has:
            # [修复轮 3] 显式事实互相矛盾 → fail-closed，不择一采信
            ctx["has_position"] = None
            ctx["position_fact_status"] = "position_conflict"
        else:
            ctx["has_position"] = pct_has
            ctx["position_fact_status"] = "ok"
    elif pct is not None:
        ctx["has_position"] = pct > 0
        ctx["position_fact_status"] = "ok"
    elif explicit_qtys:
        ctx["has_position"] = any(q > 0 for q in explicit_qtys)
        ctx["position_fact_status"] = "ok"
    else:
        ctx["has_position"] = None
        ctx["position_fact_status"] = "unknown"
    return ctx


def build_stage_adjudication(
    *,
    research_score_snapshot: Any = None,
    entry_timing_card: Any = None,
    portfolio_fit_card: Any = None,
    veto_result: Any = None,
    has_position: Any = None,
    current_playbook_stage: Any = None,
    confirm_evidence_count: Optional[int] = None,
    has_confirm_status: Any = None,
    has_retreat_condition: Any = None,
    position_fact_status: Any = None,
) -> Dict[str, Any]:
    """[SCORE-005A] 调用七阶段裁决器并包装为可审计的服务载荷。

    返回契约：mapper 全字段 + ``stage_data_status``（ok / frozen_unknown
    / downgraded / fail_closed_resolver / veto_missing）+ ``input_status``
    （逐卡）。所有异常 fail-closed 为 observe+WAIT，绝不默认 HOLD。

    ``position_fact_status``：调用方从显式持仓事实推导的状态。
    [修复轮 4] 它是 mapper 输入门控而非展示标签——非 "ok"（冲突/
    未知/缺失等）时强制 mapper 使用 ``has_position=None``（fail-closed），
    "ok" 时才放行调用方给的 ``has_position``；未传时保持旧推导。
    同时作为 ``input_status.position`` 的审计标签。

    ``stage_data_status`` 汇总（[修复轮 4] 含输入降级）：
    fail_closed_resolver / veto_missing / failed / stale /
    frozen_unknown / downgraded / input_degraded / ok——输入失败时
    绝不标 ok。
    """
    inputs, input_status = extract_stage_inputs(
        research_score_snapshot=research_score_snapshot,
        entry_timing_card=entry_timing_card,
        portfolio_fit_card=portfolio_fit_card,
    )
    inputs["veto_result"] = (
        veto_result if isinstance(veto_result, dict) else None
    )
    # [SCORE-005A 修复轮 4] position_fact_status 是 mapper 输入门控而
    # 非展示标签：调用方声明持仓事实不可用（冲突/未知/缺失）时强制
    # mapper 使用 has_position=None——直接传入 has_position=False +
    # position_conflict 不得绕过 fail-closed（否则已有持仓可能再收
    # 到入场动作）。
    position_status_label = (
        position_fact_status
        if isinstance(position_fact_status, str) and position_fact_status
        else None
    )
    if position_status_label is not None and position_status_label != "ok":
        inputs["has_position"] = None
    else:
        inputs["has_position"] = has_position
    inputs["current_playbook_stage"] = current_playbook_stage
    inputs["confirm_evidence_count"] = confirm_evidence_count
    inputs["has_confirm_status"] = has_confirm_status
    inputs["has_retreat_condition"] = has_retreat_condition

    input_status[STAGE_INPUT_VETO] = (
        "ok" if isinstance(inputs["veto_result"], dict) else "missing"
    )
    if position_status_label is not None:
        input_status[STAGE_INPUT_POSITION] = position_status_label
    else:
        input_status[STAGE_INPUT_POSITION] = (
            "ok" if has_position is not None else "unknown"
        )
    if current_playbook_stage in (None, ""):
        input_status[STAGE_INPUT_STAGE] = "missing"
    elif is_valid_playbook_stage(current_playbook_stage):
        input_status[STAGE_INPUT_STAGE] = "ok"
    else:
        input_status[STAGE_INPUT_STAGE] = "invalid"

    try:
        adjudication = map_playbook_stage(**inputs)
    except Exception as exc:  # [SCORE-005A] resolver 异常 fail-closed
        adjudication = {
            "playbook_stage": "observe",
            "playbook_action_label": "观察",
            "execution_action": "WAIT",
            "stage_reason_codes": [
                f"STAGE_RESOLVER_ERROR:{type(exc).__name__}"
            ],
            "upgrade_conditions": [],
            "downgrade_conditions": [],
            "invalidation_conditions": [],
        }

    codes_list = list(adjudication.get("stage_reason_codes") or [])
    # [SCORE-005A 修复] resolver 异常 → fail_closed（不得标 ok）；
    # [修复轮 4] 再按 input_status 汇总输入降级——显式失败（failed/
    # stale）优先于 veto_missing（生产 veto 恒缺失，否则坏数据标签
    # 永远被掩盖；veto 状态在 input_status.veto_result 中始终可见），
    # 其余不健康输入统一 input_degraded，杜绝"输入失败但裁决状态 ok"。
    healthy = ("ok", "partial", "missing")
    degraded = [
        s
        for s in input_status.values()
        if isinstance(s, str) and s not in healthy
    ]
    if any(c.startswith("STAGE_RESOLVER_ERROR:") for c in codes_list):
        stage_data_status = "fail_closed_resolver"
    elif any(s == "failed" for s in degraded):
        stage_data_status = "failed"
    elif any(s == "stale" for s in degraded):
        stage_data_status = "stale"
    elif "VETO_STRUCTURE_CONFLICT" in codes_list:
        stage_data_status = "veto_missing"
    elif any(
        c in ("EVIDENCE_COUNT_UNKNOWN", "CONFIRM_STATUS_UNKNOWN",
              "RETREAT_CONDITION_UNKNOWN")
        for c in codes_list
    ):
        stage_data_status = "frozen_unknown"
    elif "STAGE_DOWNGRADED" in codes_list:
        stage_data_status = "downgraded"
    elif degraded:
        stage_data_status = "input_degraded"
    else:
        stage_data_status = "ok"

    payload = dict(adjudication)
    payload["stage_data_status"] = stage_data_status
    payload["input_status"] = dict(input_status)
    return payload


def evidence_unknown_flags(adjudication: Dict[str, Any]) -> bool:
    """结果是否因未知数据被冻结（EVIDENCE_COUNT_UNKNOWN 存在即视为
    证据未知冻结路径）。"""
    return "EVIDENCE_COUNT_UNKNOWN" in (
        adjudication.get("stage_reason_codes") or []
    )
