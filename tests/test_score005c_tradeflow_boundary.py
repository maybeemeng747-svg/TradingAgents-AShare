# [SCORE-005C-R1] stage_decision_ui — HTTP 边界回归（R1 返工）
"""证明 ``playbook_stage_adjudication`` 能穿透 TradeFlow 候选 API 的
pydantic response_model 边界且不被扭曲。

P1 背景（独立复审 SCORE-005C R1）：``TradeFlowCandidateItem`` /
``TradeFlowCandidateDetail`` 此前未声明该字段，pydantic 默认 ignore →
``tradeflow_service`` 注入到 service dict 的七阶段裁决载荷在 HTTP 边界
被剥离，前端七阶段面板永远拿不到数据。service 层注入断言见
``test_score005a_stage_service_adapter.py``（停在字段死亡点之前）；
本文件把断言推进到 response_model 边界。
"""

from __future__ import annotations

from api.tradeflow_schemas import (
    TradeFlowCandidateDetail,
    TradeFlowCandidateItem,
)

# 生产形状的完整七阶段裁决载荷：键集合与 playbook_stage_mapper._build +
# stage_service_adapter（stage_data_status / input_status / unsupported_enums
# 叠加层）一致。
FULL_SEVEN_STAGE_ADJUDICATION = {
    "playbook_stage": "observe",
    "playbook_action_label": "观察",
    "execution_action": "WAIT",
    "stage_reason_codes": ["RESEARCH_CARD_MISSING", "TIMING_CARD_MISSING"],
    "upgrade_conditions": ["产业/客户订单/业绩至少两类证据增强后可升确认仓"],
    "downgrade_conditions": [],
    "invalidation_conditions": ["试错止损即降回观察"],
    "stage_data_status": "input_degraded",
    "input_status": {
        "research_card": "missing",
        "entry_timing_card": "missing",
        "portfolio_fit_card": "unknown",
        "veto_result": "missing",
        "position": "unknown",
        "current_stage": "missing",
    },
    "unsupported_enums": [],
}


def test_detail_boundary_keeps_seven_stage_adjudication():
    """复审探针翻转：完整载荷经 response_model 校验后存活且逐键不变。"""
    payload = {
        "symbol": "002353.SZ",
        "name": "杰瑞股份",
        "action": "OBSERVE",
        "playbook_stage_adjudication": FULL_SEVEN_STAGE_ADJUDICATION,
    }
    dumped = TradeFlowCandidateDetail.model_validate(payload).model_dump()
    # 字段存活（此前 survive: False）
    assert "playbook_stage_adjudication" in dumped
    # 不扭曲：deep-equal 原载荷（含中文文案 / 嵌套 input_status / 空列表）
    assert dumped["playbook_stage_adjudication"] == FULL_SEVEN_STAGE_ADJUDICATION
    # 同批字段不被边界校验扭曲
    assert dumped["symbol"] == "002353.SZ"
    assert dumped["name"] == "杰瑞股份"
    assert dumped["action"] == "OBSERVE"


def test_item_boundary_keeps_seven_stage_adjudication():
    """列表项边界（TradeFlowDailyPlanResponse / CandidatesResponse 等嵌套
    复用 Item）同样放行七阶段裁决载荷。"""
    payload = {
        "symbol": "600519.SH",
        "playbook_stage_adjudication": FULL_SEVEN_STAGE_ADJUDICATION,
    }
    dumped = TradeFlowCandidateItem.model_validate(payload).model_dump()
    assert "playbook_stage_adjudication" in dumped
    assert dumped["playbook_stage_adjudication"] == FULL_SEVEN_STAGE_ADJUDICATION


def test_absent_adjudication_defaults_to_none_not_empty_shell():
    """未注入时默认 None——不得误造 ``{}`` 空壳让前端误渲染。"""
    for model in (TradeFlowCandidateItem, TradeFlowCandidateDetail):
        dumped = model.model_validate({"symbol": "X"}).model_dump()
        assert "playbook_stage_adjudication" in dumped
        assert dumped["playbook_stage_adjudication"] is None
