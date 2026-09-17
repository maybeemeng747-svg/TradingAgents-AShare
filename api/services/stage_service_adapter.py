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
快照 STALE/FAILED → 研究分数视为未知（高分坏数据不得驱动升级）；
SCORE-002 卡片 data_status 非 ok/partial → 时机视为未知；证据未知 →
冻结当前阶段 + EVIDENCE_COUNT_UNKNOWN；confirm/retreat 未知 → 冻结当前
阶段（不升级）。只读：不写数据库、不调用 LLM。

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

# [SCORE-005A 修复] SCORE-001B 快照声明这两类状态时，即使 scores 数值仍在，
# 也必须视为坏数据（过期/非法）：不得让高分坏数据驱动 attack 升级。
_SNAPSHOT_BLOCK_STATUSES = ("STALE", "FAILED")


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

    [SCORE-005A 修复] 顶层 ``status`` 为 STALE/FAILED 时，即使快照仍携带
    数值分数也一律视为未知（返回 ``stale`` / ``failed``）——高分坏数据
    不得驱动 attack 升级。
    """
    if not isinstance(research_score_snapshot, dict):
        return None, None, "missing"
    status = str(research_score_snapshot.get("status") or "")
    if status in _SNAPSHOT_BLOCK_STATUSES:
        return None, None, status.lower()
    snap = research_score_snapshot.get("snapshot")
    if not isinstance(snap, dict):
        return None, None, "missing"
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

    [SCORE-005A 修复] 只有 ``data_status`` 明确为 ok/partial 的卡片才允许
    产生 True/False 判定；missing/unknown/未知状态下一律 None（未知）——
    未经验证数据来源的高分不得驱动升级。阈值 ENTRY_TIMING_OK_MIN 只在
    此一处定义。
    """
    if not isinstance(entry_timing_card, dict):
        return None, "missing"
    value = entry_timing_card.get("entry_timing")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "missing"
    value = float(value)
    data_status = str(entry_timing_card.get("data_status") or "")
    if data_status not in ("ok", "partial"):
        return None, data_status or "unknown"
    return (value >= ENTRY_TIMING_OK_MIN), data_status


def _extract_portfolio_allowed(
    portfolio_fit_card: Any,
) -> Tuple[Optional[bool], str]:
    """从 SCORE-003 卡片显式事实推导组合允许三态。

    [SCORE-005A 修复] 返回状态归一化为字符串（missing/stale/failed/
    unknown/ok），不再返回未归一化列表。tradable_by_user=False、
    position_overweight=True、insufficient_cash=True 任一明确成立 →
    False；tradable_by_user=True 且无其他明确 True 阻断 → True；
    卡片缺失/状态坏/事实全 None → None（未知）。
    """
    if not isinstance(portfolio_fit_card, dict):
        return None, "missing"
    data_status = str(portfolio_fit_card.get("data_status") or "")
    if data_status == "missing":
        return None, "missing"
    if data_status in ("stale", "failed"):
        return None, data_status
    tradable = portfolio_fit_card.get("tradable_by_user")
    overweight = portfolio_fit_card.get("position_overweight")
    insufficient = portfolio_fit_card.get("insufficient_cash")
    if tradable is False:
        return False, "ok"
    if overweight is True or insufficient is True:
        return False, "ok"
    if tradable is True:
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
      - has_position ← 契约显式数值事实（``current_position_pct`` 或
        ``core_position_qty``/``tactical_position_qty``），事实不足时
        None（未知），绝不编造 False；
      - veto_result ← ``result_data["veto_result"]``（read-if-present，
        供 SCORE-004 未来接入生产链，今天缺省为 None 并如实标注）；
      - entry_timing_card / portfolio_fit_card ← 同名键 read-if-present。
    """
    ctx: Dict[str, Any] = {
        "current_playbook_stage": None,
        "has_position": None,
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
    if isinstance(contract, dict):
        pct = contract.get("current_position_pct")
        if (
            not isinstance(pct, bool)
            and isinstance(pct, (int, float))
            and float(pct) >= 0
        ):
            ctx["has_position"] = float(pct) > 0
        else:
            core = contract.get("core_position_qty")
            tactical = contract.get("tactical_position_qty")
            qtys = [
                q
                for q in (core, tactical)
                if not isinstance(q, bool) and isinstance(q, (int, float))
            ]
            if qtys and len(qtys) == 2 and all(float(q) >= 0 for q in qtys):
                ctx["has_position"] = any(float(q) > 0 for q in qtys)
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
) -> Dict[str, Any]:
    """[SCORE-005A] 调用七阶段裁决器并包装为可审计的服务载荷。

    返回契约：mapper 全字段 + ``stage_data_status``（ok / frozen_unknown
    / downgraded / fail_closed_resolver / veto_missing）+ ``input_status``
    （逐卡）。所有异常 fail-closed 为 observe+WAIT，绝不默认 HOLD。
    """
    inputs, input_status = extract_stage_inputs(
        research_score_snapshot=research_score_snapshot,
        entry_timing_card=entry_timing_card,
        portfolio_fit_card=portfolio_fit_card,
    )
    inputs["veto_result"] = (
        veto_result if isinstance(veto_result, dict) else None
    )
    inputs["has_position"] = has_position
    inputs["current_playbook_stage"] = current_playbook_stage
    inputs["confirm_evidence_count"] = confirm_evidence_count
    inputs["has_confirm_status"] = has_confirm_status
    inputs["has_retreat_condition"] = has_retreat_condition

    input_status[STAGE_INPUT_VETO] = (
        "ok" if isinstance(inputs["veto_result"], dict) else "missing"
    )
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
    # veto 输入缺失/结构非法 → veto_missing（mapper 的唯一结构冲突
    # 标记是 VETO_STRUCTURE_CONFLICT；合法 veto 命中产生的 VETO_<CODE>
    # 前缀码不算）；
    # 未知信号触发冻结 → frozen_unknown；明确退化 → downgraded
    if any(c.startswith("STAGE_RESOLVER_ERROR:") for c in codes_list):
        stage_data_status = "fail_closed_resolver"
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
