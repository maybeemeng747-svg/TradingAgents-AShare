# [SCORE-005] playbook_stage_mapper — 七阶段确定性映射测试
"""任务卡验收：四类映射规则、持仓/未持仓、分数不变/上升/下降、冲突与
证伪组合；回放 WAIT/ENTER/HOLD/REDUCE/EXIT；旧字段兼容且未知阶段不回
退 hold。含修复轮 1 的五项 finding 回归（研究卡量纲/动作级 veto/结构
归一化/原因码准确性/证据数 unknown 区分）。"""

from __future__ import annotations

import copy

import pytest

from tradingagents.tradeflow.playbook_contract import FORBIDDEN_STRONG_WORDS
from tradingagents.tradeflow.playbook_stage_mapper import (
    map_playbook_stage,
)

VETO_THESIS = {
    "blocked": True,
    "vetoes": [{"veto_code": "CORE_THESIS_FALSIFIED", "blocked_actions": [
        "ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK"]}],
}
VETO_EVIDENCE = {
    "blocked": True,
    "vetoes": [{"veto_code": "EVIDENCE_COVERAGE_LOW", "blocked_actions": [
        "ENTER", "TRIAL", "CONFIRM", "ATTACK", "BUY_LEVEL_4", "RISK_LEVEL_4"]}],
}
# [修复轮 1 finding 2] 动作级 veto：RUMOR 只禁 CONFIRM，TRIAL 不受影响
VETO_RUMOR = {
    "blocked": True,
    "vetoes": [{"veto_code": "RUMOR_WEAK_SOURCE_ONLY", "blocked_actions": ["CONFIRM"]}],
}
# POSITION_MAJOR_RISK 只禁 ATTACK
VETO_MARKET_RISK = {
    "blocked": True,
    "vetoes": [{"veto_code": "POSITION_MAJOR_RISK", "blocked_actions": ["ATTACK"]}],
}
NO_VETO = {"blocked": False, "vetoes": []}

KEYS = {
    "playbook_stage", "playbook_action_label", "execution_action",
    "stage_reason_codes", "upgrade_conditions", "downgrade_conditions",
    "invalidation_conditions",
}


def _base(**overrides):
    """规则 2 梯子全绿基线：研究卡双高 + 时机合格 + 组合允许 + 无 veto。"""
    kwargs = dict(
        research_evidence_confidence=90,
        thesis_quality=90,
        entry_timing_ok=True,
        portfolio_allowed=True,
        score_change="flat",
        veto_result=NO_VETO,
        has_position=False,
        confirm_evidence_count=0,
    )
    kwargs.update(overrides)
    return map_playbook_stage(**kwargs)


def _codes(result: dict) -> list[str]:
    return result["stage_reason_codes"]


# ── 规则 1：研究分高但时机差 ────────────────────────────────────────────────


class TestRule1ScoreHighTimingBad:
    def test_flat_position_observes(self):
        result = _base(entry_timing_ok=False, has_position=False)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "TIMING_NOT_READY" in _codes(result)

    def test_held_position_holds_when_no_risk(self):
        result = _base(entry_timing_ok=False, has_position=True)
        assert result["playbook_stage"] == "hold"
        assert result["execution_action"] == "HOLD"
        assert "HOLD_NO_RISK" in _codes(result)


# ── 规则 2：全绿梯子 + 动作级否决 ───────────────────────────────────────────


class TestRule2Ladder:
    def test_trial_without_confirm_evidence(self):
        result = _base(confirm_evidence_count=0)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_TRIAL" in _codes(result)
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in _codes(result)

    def test_confirm_requires_two_evidence_classes(self):
        result = _base(confirm_evidence_count=2)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_CONFIRM" in _codes(result)

    def test_confirm_not_triggered_by_one_evidence_class(self):
        result = _base(confirm_evidence_count=1)
        assert result["playbook_stage"] == "trial"

    def test_attack_requires_confirm_status_and_retreat_condition(self):
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_ATTACK" in _codes(result)

    def test_attack_blocked_without_retreat_condition(self):
        result = _base(confirm_evidence_count=2, has_confirm_status=True,
                       has_retreat_condition=False)
        assert result["playbook_stage"] == "confirm"


class TestActionLevelVetoGating:
    """[修复轮 1 finding 2] 先算候选阶段，再按 blocked_actions 逐级核对。"""

    def test_rumor_veto_only_blocks_confirm_trial_still_enters(self):
        # RUMOR_WEAK_SOURCE_ONLY 只禁 CONFIRM：TRIAL 不得被连带取消
        result = _base(veto_result=VETO_RUMOR)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"
        assert "DEMUX_TRIAL_BLOCKED_BY_VETO" not in _codes(result)

    def test_rumor_veto_demotes_confirm_candidate_to_trial(self):
        # 候选是 confirm（两类证据），被 RUMOR 禁掉 → 降级到 trial
        result = _base(confirm_evidence_count=2, veto_result=VETO_RUMOR)
        assert result["playbook_stage"] == "trial"
        assert "DEMUX_CONFIRM_BLOCKED_BY_VETO" in _codes(result)
        assert "LADDER_TRIAL" in _codes(result)

    def test_market_risk_veto_only_blocks_attack_trial_still_enters(self):
        # POSITION_MAJOR_RISK 只禁 ATTACK：trial/confirm 照常
        result = _base(veto_result=VETO_MARKET_RISK)
        assert result["playbook_stage"] == "trial"

    def test_confirm_candidate_not_blocked_by_market_risk(self):
        result = _base(confirm_evidence_count=2, veto_result=VETO_MARKET_RISK)
        assert result["playbook_stage"] == "confirm"

    def test_full_block_veto_yields_observe(self):
        # EVIDENCE_COVERAGE_LOW 禁 ENTER/TRIAL/CONFIRM/ATTACK → observe+WAIT
        result = _base(veto_result=VETO_EVIDENCE)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "ENTRY_BLOCKED" in _codes(result)
        assert "VETO_ACTIVE" in _codes(result)


# ── 规则 3：研究分下降 / 冲突反证增加 ───────────────────────────────────────


class TestRule3ScoreDownOrConflict:
    def test_held_position_risk_reduce(self):
        result = _base(has_position=True, score_change="down")
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "REDUCE"
        assert "SCORE_DOWN" in _codes(result)

    def test_flat_position_blocked_entry(self):
        result = _base(has_position=False, score_change="down")
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "ENTRY_BLOCKED" in _codes(result)
        assert "REMOVED_FROM_RESEARCH_CANDIDATES" in _codes(result)

    def test_non_thesis_veto_held_position_holds_with_veto_noted(self):
        # [修复轮 1] 动作级语义：入场型 veto 对已持仓只是"备注"，
        # 不得强行触发 REDUCE（退出由分数下降/证伪驱动）
        result = _base(has_position=True, veto_result=VETO_EVIDENCE)
        assert result["playbook_stage"] == "hold"
        assert result["execution_action"] == "HOLD"
        assert "VETO_NOTED" in _codes(result)
        assert "EVIDENCE_COVERAGE_LOW" in _codes(result)

    def test_score_down_with_veto_held_position_goes_risk(self):
        # 分数下降 + veto 并存：risk+REDUCE，两类原因码都在
        result = _base(has_position=True, score_change="down", veto_result=VETO_EVIDENCE)
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "REDUCE"
        assert "SCORE_DOWN" in _codes(result)
        assert "VETO_ACTIVE" in _codes(result)

    def test_low_research_score_treated_conservatively(self):
        result = _base(has_position=True, thesis_quality=40)
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "REDUCE"


# ── 规则 4：核心假设证伪 → exit ─────────────────────────────────────────────


class TestRule4ThesisFalsified:
    def test_held_position_exit(self):
        result = _base(has_position=True, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"
        assert "VETO_CORE_THESIS_FALSIFIED" in _codes(result)
        assert result["invalidation_conditions"]

    def test_flat_position_exit_maps_to_wait_and_removed(self):
        result = _base(has_position=False, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "WAIT"
        assert "EXIT_MAPPED_TO_WAIT_NO_POSITION" in _codes(result)
        assert "REMOVED_FROM_RESEARCH_CANDIDATES" in _codes(result)

    def test_thesis_veto_beats_perfect_ladder(self):
        result = _base(has_position=True, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"


# ── [修复轮 1 finding 1] 研究卡量纲：两个独立 0-100 字段 ────────────────────


class TestResearchCardScale:
    def test_real_scale_values_not_unknown(self):
        # 真实快照 0-100 值（如 78）不得被判为未知
        result = _base(research_evidence_confidence=78, thesis_quality=82)
        assert result["playbook_stage"] in ("trial", "confirm", "attack")
        assert "RESEARCH_SCORE_UNKNOWN" not in _codes(result)

    def test_both_fields_required_for_high(self):
        # 单项高不构成"研究分高"（不合成分、不做隐式平均）
        result = _base(research_evidence_confidence=95, thesis_quality=60)
        assert result["playbook_stage"] == "observe"
        assert "RESEARCH_SCORE_PARTIAL" not in _codes(result)

    def test_one_field_low_is_conservative(self):
        result = _base(research_evidence_confidence=90, thesis_quality=30,
                       has_position=True)
        assert result["playbook_stage"] == "risk"
        assert "RESEARCH_SCORE_LOW" in _codes(result)

    def test_partial_card_marks_partial_not_unknown(self):
        result = _base(research_evidence_confidence=90, thesis_quality=None)
        assert result["playbook_stage"] == "observe"
        assert "RESEARCH_SCORE_PARTIAL" in _codes(result)
        assert "RESEARCH_SCORE_UNKNOWN" not in _codes(result)

    def test_out_of_range_value_is_unknown(self):
        result = _base(research_evidence_confidence=140, thesis_quality=90)
        assert "RESEARCH_SCORE_PARTIAL" in _codes(result)  # 140 不可读 → partial


# ── [修复轮 1 finding 3] 结构归一化 fail-closed ─────────────────────────────


class TestStructuralNormalization:
    def test_blocked_true_with_empty_vetoes_fails_closed(self):
        # 审核 fault-injection：blocked=true、vetoes=[] 不得进入 trial+ENTER
        result = _base(veto_result={"blocked": True, "vetoes": []})
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "VETO_STRUCTURE_CONFLICT" in _codes(result)

    def test_non_dict_veto_result_fails_closed(self):
        result = _base(veto_result="blocked")
        assert result["execution_action"] == "WAIT"
        assert "VETO_STRUCTURE_CONFLICT" in _codes(result)

    def test_inconsistent_blocked_flag_fails_closed(self):
        result = _base(veto_result={"blocked": False, "vetoes": [
            {"veto_code": "EVIDENCE_COVERAGE_LOW", "blocked_actions": ["ENTER"]},
        ]})
        assert result["execution_action"] == "WAIT"
        assert "VETO_BLOCKED_VETOTES_INCONSISTENT" in _codes(result)

    def test_malformed_veto_item_fails_closed(self):
        result = _base(veto_result={"blocked": True, "vetoes": ["ENTER"]})
        assert result["execution_action"] == "WAIT"
        assert "VETO_ITEM_MALFORMED" in _codes(result)

    def test_string_false_position_fails_closed_not_ladder(self):
        # [P1] has_position="false" 不得被当成明确未持仓进入梯子
        result = _base(has_position="false")
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "POSITION_STATUS_INVALID" in _codes(result)

    def test_thesis_veto_with_unknown_position_honest_reason(self):
        # [P1] 证伪 + 持仓未知：不得伪称"明确未持仓"
        result = _base(has_position=None, veto_result=VETO_THESIS)
        assert result["execution_action"] == "WAIT"
        assert "EXIT_MAPPED_TO_WAIT_POSITION_UNKNOWN" in _codes(result)
        assert "EXIT_MAPPED_TO_WAIT_NO_POSITION" not in _codes(result)


# ── [修复轮 1 finding 4/5] 原因码准确性 ─────────────────────────────────────


class TestReasonCodeAccuracy:
    def test_low_score_without_veto_not_marked_veto_active(self):
        # [P2] 低分但无 veto：不得输出 VETO_ACTIVE
        result = _base(research_evidence_confidence=90, thesis_quality=30,
                       has_position=False)
        assert "VETO_ACTIVE" not in _codes(result)
        assert "RESEARCH_SCORE_LOW" in _codes(result)

    def test_score_down_without_veto_not_marked_veto_active(self):
        result = _base(has_position=True, score_change="down")
        assert "VETO_ACTIVE" not in _codes(result)
        assert "SCORE_DOWN" in _codes(result)

    def test_missing_confirm_evidence_count_is_unknown_not_insufficient(self):
        # [P2] None = 尚未提供 ≠ 明确为零
        result = _base(confirm_evidence_count=None)
        assert result["playbook_stage"] == "trial"
        assert "CONFIRM_EVIDENCE_COUNT_UNKNOWN" in _codes(result)
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" not in _codes(result)

    def test_zero_confirm_evidence_count_is_insufficient(self):
        result = _base(confirm_evidence_count=0)
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in _codes(result)
        assert "CONFIRM_EVIDENCE_COUNT_UNKNOWN" not in _codes(result)


# ── 未知/旧字段/五动作回放/契约 ─────────────────────────────────────────────


class TestUnknownAndMissingFields:
    def test_unknown_score_never_falls_back_to_hold(self):
        result = map_playbook_stage(has_position=True, veto_result=NO_VETO)
        assert result["playbook_stage"] != "hold"
        assert result["playbook_stage"] == "observe"

    def test_old_report_minimal_inputs_no_crash(self):
        # 旧报告：只有研究卡两项，无任何新键 → 不崩溃、observe+WAIT
        result = map_playbook_stage(
            research_evidence_confidence=60, thesis_quality=60,
        )
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert set(result.keys()) == KEYS

    def test_unknown_position_never_generates_position_action(self):
        for kwargs in (
            {"research_evidence_confidence": 90, "thesis_quality": 90,
             "entry_timing_ok": True, "portfolio_allowed": True},
            {"research_evidence_confidence": 90, "thesis_quality": 90,
             "score_change": "down"},
            {"research_evidence_confidence": 20, "thesis_quality": 20},
        ):
            result = map_playbook_stage(has_position=None, **kwargs)
            assert result["execution_action"] == "WAIT", kwargs

    def test_repeated_execution_stable(self):
        kwargs = dict(
            research_evidence_confidence=90, thesis_quality=90,
            entry_timing_ok=True, portfolio_allowed=True,
            score_change="down", veto_result=VETO_EVIDENCE,
            has_position=True, confirm_evidence_count=1,
        )
        first = map_playbook_stage(**kwargs)
        second = map_playbook_stage(**copy.deepcopy(kwargs))
        assert first == second


class TestActionReplayAndContract:
    def test_five_execution_actions_replay(self):
        # WAIT：研究卡未知
        assert map_playbook_stage(veto_result=NO_VETO)["execution_action"] == "WAIT"
        # ENTER：全绿梯子试错
        assert _base()["execution_action"] == "ENTER"
        # HOLD：已持仓无风险
        assert _base(has_position=True, entry_timing_ok=False)["execution_action"] == "HOLD"
        # REDUCE：已持仓分数下降
        assert _base(has_position=True, score_change="down")["execution_action"] == "REDUCE"
        # EXIT：已持仓证伪
        assert _base(has_position=True, veto_result=VETO_THESIS)["execution_action"] == "EXIT"

    def test_stage_label_has_no_forbidden_strong_words(self):
        for result in (
            _base(confirm_evidence_count=2, has_confirm_status=True,
                  has_retreat_condition=True),
            _base(has_position=True, score_change="down"),
            _base(has_position=True, veto_result=VETO_THESIS),
            map_playbook_stage(has_position=True),
        ):
            for word in FORBIDDEN_STRONG_WORDS:
                assert word not in result["playbook_action_label"]

    def test_result_keys_exact_and_idempotent(self):
        kwargs = dict(
            research_evidence_confidence=90, thesis_quality=90,
            entry_timing_ok=True, portfolio_allowed=True,
            score_change="down", veto_result=VETO_EVIDENCE,
            has_position=True, confirm_evidence_count=1,
        )
        first = map_playbook_stage(**kwargs)
        assert set(first.keys()) == KEYS
        second = map_playbook_stage(**copy.deepcopy(kwargs))
        assert first == second


# ── [SCORE-005 修复轮 2] 安全输入 fail-open 封堵 ────────────────────────────


class TestFixRound2FailOpen:
    def test_missing_veto_result_fails_closed(self):
        # [P1] SCORE-004 结果缺失：不得当成"无否决"进入梯子
        result = map_playbook_stage(
            research_evidence_confidence=90, thesis_quality=90,
            entry_timing_ok=True, portfolio_allowed=True,
            has_position=False, confirm_evidence_count=0,
        )
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "VETO_RESULT_MISSING" in _codes(result)

    def test_string_false_timing_never_enters_ladder(self):
        # [P1] entry_timing_ok="false"（字符串垃圾）不得触发建仓
        result = map_playbook_stage(
            research_evidence_confidence=90, thesis_quality=90,
            entry_timing_ok="false", portfolio_allowed=True,
            has_position=False, veto_result=NO_VETO,
        )
        assert result["execution_action"] == "WAIT"
        assert result["playbook_stage"] == "observe"
        assert "ENTRY_TIMING_INVALID" in _codes(result)

    def test_string_false_portfolio_never_enters_ladder(self):
        result = map_playbook_stage(
            research_evidence_confidence=90, thesis_quality=90,
            entry_timing_ok=True, portfolio_allowed="false",
            has_position=False, veto_result=NO_VETO,
        )
        assert result["execution_action"] == "WAIT"
        assert "PORTFOLIO_ALLOWED_INVALID" in _codes(result)

    def test_veto_item_missing_blocked_actions_fails_closed(self):
        # [P1] blocked_actions 缺失：结构畸形 → fail-closed
        result = _base(veto_result={"blocked": True, "vetoes": [
            {"veto_code": "RUMOR_WEAK_SOURCE_ONLY"},
        ]})
        assert result["execution_action"] == "WAIT"
        assert "VETO_ITEM_MALFORMED" in _codes(result)

    def test_veto_item_string_blocked_actions_fails_closed(self):
        # [P1] blocked_actions 传成字符串：不得逐字符误匹配
        result = _base(veto_result={"blocked": True, "vetoes": [
            {"veto_code": "RUMOR_WEAK_SOURCE_ONLY", "blocked_actions": "CONFIRM"},
        ]})
        assert result["execution_action"] == "WAIT"
        assert "VETO_ITEM_MALFORMED" in _codes(result)


# ── [SCORE-005 修复轮 2] 七阶段 ↔ Level 对应：attack 不得绕过 LEVEL4 veto ──


class TestFixRound2Level4Bypass:
    def test_level4_veto_demotes_attack_candidate(self):
        # [P1] LEVEL4_EVIDENCE_INSUFFICIENT 禁 BUY_LEVEL_4/ADD_RISK：
        # attack 候选必须被降级，不得绕过
        veto = {"blocked": True, "vetoes": [
            {"veto_code": "LEVEL4_EVIDENCE_INSUFFICIENT",
             "blocked_actions": ["BUY_LEVEL_4", "RISK_LEVEL_4"]},
        ]}
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            veto_result=veto,
        )
        assert result["playbook_stage"] != "attack"
        assert result["playbook_stage"] == "confirm"
        assert "DEMUX_ATTACK_BLOCKED_BY_VETO" in _codes(result)

    def test_add_risk_veto_also_blocks_attack(self):
        veto = {"blocked": True, "vetoes": [
            {"veto_code": "POSITION_OVER_CONCENTRATION",
             "blocked_actions": ["ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK"]},
        ]}
        result = _base(veto_result=veto)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"


# ── [SCORE-005 修复轮 2] 生命周期状态机：持仓后阶段可以真实前进 ─────────────


class TestFixRound2LifecycleProgression:
    def test_held_with_unknown_stage_stays_hold(self):
        result = _base(has_position=True, confirm_evidence_count=2,
                       has_confirm_status=True, has_retreat_condition=True)
        # 无 current_playbook_stage：不得无据升级
        assert result["playbook_stage"] == "hold"
        assert result["execution_action"] == "HOLD"
        assert "ALREADY_POSITION_STAGE_UNKNOWN" in _codes(result)

    def test_trial_to_confirm_with_unknown_attack_signals(self):
        # [修复轮 6] confirm 只需证据明确（≥2）：confirm/retreat 未知
        # 只影响 attack 候选，不阻断 trial→confirm
        result = _base(
            has_position=True,
            current_playbook_stage="trial",
            confirm_evidence_count=2,
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "ENTER"
        assert "STAGE_DOWNGRADED" not in _codes(result)

    def test_trial_progresses_to_confirm_with_explicit_flag(self):
        # 确认标志明确 True + 两类证据 → 前进一步到 confirm
        result = _base(
            has_position=True,
            current_playbook_stage="trial",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "ENTER"
        assert "STAGE_PROGRESSION" in _codes(result)
        assert "SEQUENTIAL_CLAMP" in _codes(result)

    def test_confirm_progresses_to_attack_with_status_and_retreat(self):
        result = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_ATTACK" in _codes(result)

    def test_progression_clamped_to_one_step(self):
        # trial 直接要 attack：只允许前进一步到 confirm
        result = _base(
            has_position=True,
            current_playbook_stage="trial",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "confirm"
        assert "SEQUENTIAL_CLAMP" in _codes(result)

    def test_sustained_stage_keeps_current_and_holds(self):
        # current==target：维持现状——playbook_stage 保留 confirm，
        # 仅 execution_action=HOLD（修复轮 3：不得断链成 hold）
        result = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=False,
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_SUSTAINED" in _codes(result)

    def test_unknown_signals_freeze_confirm_stage(self):
        # [修复轮 5] 未知信号：冻结 confirm 阶段 + *_UNKNOWN 原因码
        result = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_SUSTAINED" in _codes(result)
        assert "CONFIRM_STATUS_UNKNOWN" in _codes(result)
        assert "RETREAT_CONDITION_UNKNOWN" in _codes(result)

    def test_progression_blocked_by_veto_sustains_hold(self):
        # 晋升目标被 veto 拦截：维持 hold 并注明阻断来源
        result = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            veto_result=VETO_MARKET_RISK,  # 只禁 ATTACK
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "PROGRESSION_BLOCKED_BY_POSITION_MAJOR_RISK" in _codes(result)

    def test_invalid_current_stage_fails_closed(self):
        result = _base(has_position=True, current_playbook_stage="yolo")
        assert result["execution_action"] == "WAIT"
        assert "CURRENT_PLAYBOOK_STAGE_INVALID" in _codes(result)


# ── [SCORE-005 修复轮 2] 进攻条件归位 invalidation_conditions ───────────────


class TestFixRound2AttackConditions:
    def test_attack_retreat_condition_in_invalidation_not_upgrade(self):
        # [P2] 撤退/反证是风险条件：不得写进 upgrade_conditions
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "attack"
        joined_upgrade = "".join(result["upgrade_conditions"])
        assert "撤退" not in joined_upgrade
        joined_downgrade = "".join(result["downgrade_conditions"])
        assert "撤退" in joined_downgrade


# ── [SCORE-005 修复轮 3] 持仓未知/累计前置/稳态保留/严格证据数 ───────────────


class TestFixRound3FlatLadderGate:
    def test_unknown_position_never_enters_trial_ladder(self):
        # [P1] has_position=None：不得进入建仓梯子生成 trial+ENTER
        result = _base(has_position=None)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "POSITION_UNKNOWN_NO_POSITION_ACTION" in _codes(result)
        assert "LADDER_TRIAL" not in _codes(result)

    def test_unknown_position_with_attack_candidate_also_blocked(self):
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            has_position=None,
        )
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"


class TestFixRound3CumulativePrerequisites:
    def test_rumor_veto_blocks_confirm_prereq_of_attack(self):
        # [P1] RUMOR 禁 CONFIRM：attack 候选必须继承前置门禁降级到 trial
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            veto_result=VETO_RUMOR,
        )
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"
        assert "DEMUX_ATTACK_BLOCKED_BY_VETO" in _codes(result)

    def test_cash_veto_blocks_trial_prereq_full_block(self):
        # [P1] CASH_INSUFFICIENT 禁 TRIAL：梯子全链阻断 → observe+WAIT
        veto = {"blocked": True, "vetoes": [
            {"veto_code": "CASH_INSUFFICIENT", "blocked_actions": ["TRIAL"]},
        ]}
        result = _base(
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            veto_result=veto,
        )
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "ENTRY_BLOCKED" in _codes(result)

    def test_confirm_candidate_inherits_trial_gate(self):
        # confirm 候选继承 trial 门禁：RUMOR 禁 CONFIRM → 降级 trial
        result = _base(confirm_evidence_count=2, veto_result=VETO_RUMOR)
        assert result["playbook_stage"] == "trial"


class TestFixRound3SustainedKeepsStage:
    def test_sustained_confirm_keeps_stage_and_can_progress_later(self):
        # [P1] 确认稳态：playbook_stage 保留 confirm（不得断链成 hold）
        sustained = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=False,
        )
        assert sustained["playbook_stage"] == "confirm"
        assert sustained["execution_action"] == "HOLD"
        assert "STAGE_SUSTAINED" in _codes(sustained)

        # 断链回归：稳态 confirm 后满足进攻条件 → 必须能升 attack
        progressed = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert progressed["playbook_stage"] == "attack"
        assert progressed["execution_action"] == "ENTER"

    def test_progression_blocked_keeps_current_stage(self):
        # 晋升被 veto 拦截：同样保留 confirm 阶段（不落 hold）
        result = _base(
            has_position=True,
            current_playbook_stage="confirm",
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
            veto_result=VETO_MARKET_RISK,
        )
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "PROGRESSION_BLOCKED_BY_POSITION_MAJOR_RISK" in _codes(result)

    def test_sustained_trial_keeps_stage(self):
        result = _base(
            has_position=True,
            current_playbook_stage="trial",
            has_confirm_status=False,
            has_retreat_condition=False,
        )
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_SUSTAINED" in _codes(result)


class TestFixRound3StrictEvidenceCount:
    @pytest.mark.parametrize("bad", ["abc", True, -3, 1.9, [], {}])
    def test_invalid_counts_fail_closed(self, bad):
        # [P2] 非法值：CONFIRM_EVIDENCE_COUNT_INVALID + fail-closed，
        # 不得伪装成"证据不足"
        result = _base(confirm_evidence_count=bad)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "CONFIRM_EVIDENCE_COUNT_INVALID" in _codes(result)

    def test_zero_still_insufficient_not_invalid(self):
        # 对照：明确为零 ≠ 非法值
        result = _base(confirm_evidence_count=0)
        assert result["playbook_stage"] == "trial"
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in _codes(result)

    def test_none_still_unknown_not_invalid(self):
        # 对照：尚未提供 ≠ 非法值
        result = _base(confirm_evidence_count=None)
        assert result["playbook_stage"] == "trial"
        assert "CONFIRM_EVIDENCE_COUNT_UNKNOWN" in _codes(result)


# ── [SCORE-005 修复轮 5] 未知≠退化；安全状态保留 ────────────────────────────


class TestFixRound5UnknownFreeze:
    def test_confirm_with_unknown_evidence_freezes_not_downgrades(self):
        # [P1] evidence_count=None 是"未取得数据"，不得降级
        result = _base(has_position=True, current_playbook_stage="confirm",
                       confirm_evidence_count=None)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" not in _codes(result)
        assert "EVIDENCE_COUNT_UNKNOWN" in _codes(result)

    def test_attack_unknown_confirm_with_explicit_decline_downgrades(self):
        # [修复轮 6 finding 3] 明确证据退化（ev=0）优先于未知字段：
        # attack + ev0 + confirm=None → 降级 trial（不再"保持 attack"）
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=None)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" in _codes(result)
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in _codes(result)

    def test_attack_unknown_confirm_without_decline_freezes_at_attack(self):
        # 对照：证据明确 ≥2 且仅 confirm 未知 → 冻结 attack（不降级）
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=None, confirm_evidence_count=2)
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "HOLD"
        assert "CONFIRM_STATUS_UNKNOWN" in _codes(result)
        assert "STAGE_DOWNGRADED" not in _codes(result)

    def test_attack_with_unknown_retreat_freezes_not_downgrades(self):
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=True, has_retreat_condition=None,
                       confirm_evidence_count=2)
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" not in _codes(result)
        assert "RETREAT_CONDITION_UNKNOWN" in _codes(result)

    def test_unknown_freeze_still_escalates_when_signals_complete(self):
        # 冻结不是终点：信号补齐后仍可正常升级
        result = _base(has_position=True, current_playbook_stage="confirm",
                       confirm_evidence_count=None, entry_timing_ok=True)
        # 确认升级需要证据类数 ≥2（明确）——未知只冻结，不升级
        assert result["playbook_stage"] == "confirm"
        explicit = _base(has_position=True, current_playbook_stage="confirm",
                         confirm_evidence_count=2, has_confirm_status=True,
                         has_retreat_condition=True)
        assert explicit["playbook_stage"] == "attack"


class TestFixRound5ExplicitDeclineStillDowngrades:
    def test_confirm_with_explicit_zero_evidence_downgrades(self):
        # 全信号明确：证据明确为零 → 降级 trial
        result = _base(has_position=True, current_playbook_stage="confirm",
                       confirm_evidence_count=0, has_confirm_status=False,
                       has_retreat_condition=False)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" in _codes(result)
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in _codes(result)

    def test_attack_with_explicit_confirm_loss_downgrades_to_confirm(self):
        # 全信号明确：确认状态明确失效 → attack 降级 confirm
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=False, has_retreat_condition=False,
                       confirm_evidence_count=2)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" in _codes(result)


class TestFixRound5SafetyStatesPreserved:
    def test_risk_stage_survives_timing_gate(self):
        # [P1] risk 是安全状态：时机数据缺失不得自动解除为 hold
        result = _base(has_position=True, current_playbook_stage="risk",
                       entry_timing_ok=False)
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "HOLD"

    def test_exit_stage_survives_timing_gate(self):
        result = _base(has_position=True, current_playbook_stage="exit",
                       entry_timing_ok=False)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "HOLD"

    def test_exit_stage_survives_portfolio_gate(self):
        result = _base(has_position=True, current_playbook_stage="exit",
                       portfolio_allowed=False)
        assert result["playbook_stage"] == "exit"

    def test_risk_stage_survives_invalid_evidence_count(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       confirm_evidence_count="abc")
        assert result["playbook_stage"] == "risk"
        assert "CONFIRM_EVIDENCE_COUNT_INVALID" in _codes(result)

    def test_attack_stage_survives_portfolio_gate(self):
        # 修复轮 4 已覆盖 confirm；此处补 attack 完整性
        result = _base(has_position=True, current_playbook_stage="attack",
                       portfolio_allowed=False, confirm_evidence_count=2,
                       has_confirm_status=True, has_retreat_condition=True)
        assert result["playbook_stage"] == "attack"

    def test_trial_stage_survives_timing_and_portfolio_gates(self):
        # [验收标准 3] 普通门禁保留 trial
        for gate in ({"entry_timing_ok": False}, {"portfolio_allowed": False}):
            result = _base(has_position=True, current_playbook_stage="trial",
                           **gate)
            assert result["playbook_stage"] == "trial", gate
            assert result["execution_action"] == "HOLD"

    def test_confirm_stage_survives_timing_and_portfolio_gates(self):
        # [验收标准 3] 普通门禁保留 confirm（不抹成 hold 断链）
        for gate in ({"entry_timing_ok": False}, {"portfolio_allowed": False}):
            result = _base(has_position=True, current_playbook_stage="confirm",
                           confirm_evidence_count=2, **gate)
            assert result["playbook_stage"] == "confirm", gate
            assert result["execution_action"] == "HOLD"

    def test_attack_stage_survives_timing_gate(self):
        # [验收标准 3] 普通门禁保留 attack
        result = _base(has_position=True, current_playbook_stage="attack",
                       entry_timing_ok=False, confirm_evidence_count=2,
                       has_confirm_status=True, has_retreat_condition=True)
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "HOLD"


# ── [SCORE-005 修复轮 7] 全局安全不变量 / 严格三态 / 明确失效优先 ────────────


class TestFixRound7GlobalSafetyInvariant:
    """安全阶段保护是全局不变量：结构非法、veto 缺失、研究分缺失、
    分数下降等所有普通分支都不得把 risk/exit 改写为 hold/observe/trial
    （exit 亦不得降回 risk）。"""

    def test_risk_survives_invalid_timing_type(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       entry_timing_ok="false")
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "HOLD"
        assert "ENTRY_TIMING_INVALID" in _codes(result)
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)

    def test_risk_survives_missing_veto_result(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       veto_result=None)
        assert result["playbook_stage"] == "risk"

    def test_risk_survives_missing_research_score(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       research_evidence_confidence=None, thesis_quality=None)
        assert result["playbook_stage"] == "risk"
        assert "RESEARCH_SCORE_UNKNOWN" in _codes(result)

    def test_exit_survives_score_down_not_demoted_to_risk(self):
        result = _base(has_position=True, current_playbook_stage="exit",
                       score_change="down")
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "HOLD"

    def test_risk_survives_score_down(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down")
        assert result["playbook_stage"] == "risk"

    def test_exit_survives_veto_missing(self):
        result = _base(has_position=True, current_playbook_stage="exit",
                       veto_result=None)
        assert result["playbook_stage"] == "exit"


class TestFixRound7StrictTriState:
    def test_attack_survives_string_confirm_status(self):
        # [P1] 脏值不得当作 False 改变生命周期：冻结 attack + INVALID
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status="false")
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "HOLD"
        assert "CONFIRM_STATUS_INVALID" in _codes(result)

    def test_attack_survives_string_retreat_condition(self):
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_retreat_condition="false")
        assert result["playbook_stage"] == "attack"
        assert "RETREAT_CONDITION_INVALID" in _codes(result)

    def test_confirm_stage_survives_string_confirm_status(self):
        result = _base(has_position=True, current_playbook_stage="confirm",
                       has_confirm_status="false")
        assert result["playbook_stage"] == "confirm"
        assert "CONFIRM_STATUS_INVALID" in _codes(result)


class TestFixRound7ExplicitLossBeatsUnknownEvidence:
    def test_attack_explicit_confirm_loss_beats_unknown_evidence(self):
        # [P1] confirmed 明确 False 是明确的攻击失效信号：
        # 不得被 evidence_count=None 掩盖而维持 attack
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=False, confirm_evidence_count=None)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "STAGE_DOWNGRADED" in _codes(result)
        assert "CONFIRM_STATUS_LOST" in _codes(result)

    def test_attack_explicit_retreat_loss_beats_unknown_evidence(self):
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=True, has_retreat_condition=False,
                       confirm_evidence_count=None)
        assert result["playbook_stage"] == "confirm"
        assert "STAGE_DOWNGRADED" in _codes(result)

    def test_unknown_signals_without_explicit_loss_still_freeze(self):
        # 对照：全未知（无明确失效）→ 冻结 attack，不升级也不降级
        result = _base(has_position=True, current_playbook_stage="attack",
                       has_confirm_status=None, has_retreat_condition=None,
                       confirm_evidence_count=None)
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "HOLD"
        assert "EVIDENCE_COUNT_UNKNOWN" in _codes(result)


# ── [SCORE-005 修复轮 8] 入口三态校验覆盖 / 包装器原因码重建 / 撤退失效码 ────


class TestFixRound8EntryTriStateCoverage:
    def test_flat_position_with_string_confirm_status_fails_closed(self):
        # [P1] 未持仓路径曾绕过三态校验：confirm+ENTER → 现在 fail-closed
        result = _base(has_position=False, has_confirm_status="false")
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "CONFIRM_STATUS_INVALID" in _codes(result)

    def test_flat_position_with_string_retreat_condition_fails_closed(self):
        result = _base(has_position=False, has_retreat_condition="false")
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "RETREAT_CONDITION_INVALID" in _codes(result)

    def test_not_ready_gate_with_string_confirm_status_fails_closed(self):
        # timing/portfolio 提前返回路径同样无法绕过入口校验
        result = _base(has_position=True, current_playbook_stage="confirm",
                       confirm_evidence_count=2, has_confirm_status="false",
                       entry_timing_ok=False)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "CONFIRM_STATUS_INVALID" in _codes(result)


class TestFixRound8InvariantRebuildsReasons:
    def test_exit_score_down_reasons_rebuilt_not_contradictory(self):
        # [P1] current=exit + score_down：阶段保留 exit、动作冻结 HOLD，
        # 原因码不得再携带 RISK_STAGE_REDUCE/进入风控减仓等矛盾语义
        result = _base(has_position=True, current_playbook_stage="exit",
                       score_change="down")
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "HOLD"
        assert "RISK_STAGE_REDUCE" not in _codes(result)
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)
        assert "CURRENT_STAGE_EXIT" in _codes(result)
        # 事实性输入信号保留（SCORE_DOWN 是真实输入）
        assert "SCORE_DOWN" in _codes(result)
        # 迁移条件同步清空（不再宣称"进入风控减仓"）
        assert result["downgrade_conditions"] == []

    def test_risk_score_down_reasons_rebuilt(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down")
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "HOLD"
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)
        assert "RISK_STAGE_REDUCE" not in _codes(result)


class TestFixRound8RetreatLossCode:
    def test_attack_retreat_loss_records_dedicated_code(self):
        # [P2] 撤退条件明确失效：独立 RETREAT_CONDITION_LOST 原因码
        result = _base(has_position=True, current_playbook_stage="attack",
                       confirm_evidence_count=2, has_confirm_status=True,
                       has_retreat_condition=False)
        assert result["playbook_stage"] == "confirm"
        assert "STAGE_DOWNGRADED" in _codes(result)
        assert "RETREAT_CONDITION_LOST" in _codes(result)
        assert "CONFIRM_STATUS_LOST" not in _codes(result)

    def test_retreat_loss_with_unknown_evidence_still_downgrades(self):
        # 撤退明确失效优先于证据未知（修复轮 7 语义 + 独立原因码）
        result = _base(has_position=True, current_playbook_stage="attack",
                       confirm_evidence_count=None, has_confirm_status=True,
                       has_retreat_condition=False)
        assert result["playbook_stage"] == "confirm"
        assert "STAGE_DOWNGRADED" in _codes(result)
        assert "RETREAT_CONDITION_LOST" in _codes(result)


# ── [SCORE-005 修复轮 10] 归一化先行/同阶段规范化/veto code 全保留 ────────────


class TestFixRound10NormalizationBeforeThesis:
    def test_risk_core_thesis_with_dirty_confirm_adjudicates_exit(self):
        # [P1] 畸形 confirm 字段不得吞掉最高优先级的证伪 EXIT：
        # 归一化先行，核心证伪门禁优先裁决 → exit + EXIT + 双原因码
        result = _base(has_position=True, current_playbook_stage="risk",
                       has_confirm_status="false",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "CORE_THESIS_FALSIFIED",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "ADD_RISK"]}]})
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"
        assert "VETO_CORE_THESIS_FALSIFIED" in _codes(result)
        assert "CONFIRM_STATUS_INVALID" in _codes(result)

    def test_exit_core_thesis_with_dirty_fields_keeps_exit(self):
        # [修复轮 11] 已持仓 exit 契约：CORE_THESIS + current=exit →
        # exit + EXIT（脏字段归一化为 INVALID 审计事实，不改写动作）
        result = _base(has_position=True, current_playbook_stage="exit",
                       has_confirm_status="false",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "CORE_THESIS_FALSIFIED",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "ADD_RISK"]}]})
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"
        assert "CONFIRM_STATUS_INVALID" in _codes(result)
        assert "CONFIRM_STATUS_INVALID" in _codes(result)


class TestFixRound10SameStageNormalization:
    def test_exit_timing_false_rebuilds_contradictory_conditions(self):
        # [P1] 同阶段早退不得保留矛盾迁移条件：
        # exit+timing=False → 升级条件不再含"入场时机触发价确认后重新评估"
        result = _base(has_position=True, current_playbook_stage="exit",
                       entry_timing_ok=False)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "HOLD"
        joined_upgrade = "".join(result["upgrade_conditions"])
        assert "入场时机" not in joined_upgrade
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)
        assert "CURRENT_STAGE_EXIT" in _codes(result)

    def test_risk_timing_false_rebuilds_reasons(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       entry_timing_ok=False)
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "HOLD"
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)
        assert "TIMING_NOT_READY" not in _codes(result)


class TestFixRound10VetoCodePreservation:
    def test_risk_score_down_keeps_structured_veto_code(self):
        # [P1] SCORE-004 真实 veto code 不以 VETO_ 开头也必须完整保留
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "EVIDENCE_COVERAGE_LOW",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "BUY_LEVEL_4",
                                                "RISK_LEVEL_4"]}]})
        assert result["playbook_stage"] == "risk"
        assert "EVIDENCE_COVERAGE_LOW" in _codes(result)
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)

    def test_risk_multiple_vetoes_all_preserved(self):
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "EVIDENCE_COVERAGE_LOW",
                            "blocked_actions": ["ENTER"]},
                           {"veto_code": "CASH_INSUFFICIENT",
                            "blocked_actions": ["TRIAL"]}]})
        codes = _codes(result)
        assert "EVIDENCE_COVERAGE_LOW" in codes
        assert "CASH_INSUFFICIENT" in codes


# ── [SCORE-005 修复轮 9] 全量 veto code 遍历 + risk/exit 条件一致性矩阵 ──────


SCORE004_VETO_INVENTORY = [
    # (veto_code, 代表性 blocked_actions)——与 SCORE-004 契约一致
    ("CORE_THESIS_FALSIFIED",
     ["ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK"]),
    ("POSITION_MAJOR_RISK", ["ATTACK"]),
    ("ACCOUNT_BUY_FORBIDDEN", ["ENTER", "TRIAL", "CONFIRM", "ATTACK"]),
    ("POSITION_OVER_CONCENTRATION",
     ["ENTER", "TRIAL", "CONFIRM", "ATTACK", "ADD_RISK"]),
    ("CASH_INSUFFICIENT", ["TRIAL"]),
    ("EVIDENCE_COVERAGE_LOW",
     ["ENTER", "TRIAL", "CONFIRM", "ATTACK", "BUY_LEVEL_4", "RISK_LEVEL_4"]),
    ("LEVEL4_EVIDENCE_INSUFFICIENT", ["BUY_LEVEL_4", "RISK_LEVEL_4"]),
    ("RUMOR_WEAK_SOURCE_ONLY", ["CONFIRM"]),
]


class TestFixRound9FullVetoTraversal:
    """[修复轮 9 标准 3/4] 遍历 SCORE-004 全部 veto code：
    安全包装前后 veto code 集合不丢失。"""

    @pytest.mark.parametrize("code,actions", SCORE004_VETO_INVENTORY)
    def test_every_code_survives_safety_wrapper_on_score_down(self, code, actions):
        # 持仓 risk + score_down（规则 5 → 安全不变量路径）
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": code, "blocked_actions": list(actions)}]})
        assert code in _codes(result), f"{code} 经安全包装后丢失"

    @pytest.mark.parametrize("code,actions", SCORE004_VETO_INVENTORY)
    def test_every_code_survives_gates_path(self, code, actions):
        # timing 未就绪（普通门禁 → _frozen_held_stage 路径）
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="flat", entry_timing_ok=False,
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": code, "blocked_actions": list(actions)}]})
        assert code in _codes(result), f"{code} 经门禁路径丢失"

    def test_multiple_vetoes_all_codes_preserved_together(self):
        # 全部 veto code 同时命中：逐个断言不丢失
        vetoes = [
            {"veto_code": code, "blocked_actions": list(actions)}
            for code, actions in SCORE004_VETO_INVENTORY
        ]
        result = _base(has_position=True, current_playbook_stage="risk",
                       score_change="down",
                       veto_result={"blocked": True, "vetoes": vetoes})
        for code, _ in SCORE004_VETO_INVENTORY:
            assert code in _codes(result), f"{code} 在多 veto 并存时丢失"


class TestFixRound9RiskExitConditionMatrix:
    """[修复轮 9 标准 2] risk/exit 的原因码与升级/降级/失效条件一致性矩阵。"""

    @pytest.mark.parametrize("stage", ["risk", "exit"])
    @pytest.mark.parametrize("gate", [
        {"entry_timing_ok": False},
        {"portfolio_allowed": False},
    ])
    def test_gates_preserve_stage_and_clear_transition_conditions(
        self, stage, gate,
    ):
        result = _base(has_position=True, current_playbook_stage=stage, **gate)
        assert result["playbook_stage"] == stage
        assert result["execution_action"] == "HOLD"
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)
        # 迁移条件清空：不得残留"入场时机…重新评估"/"进入风控减仓"
        joined_upgrade = "".join(result["upgrade_conditions"])
        joined_downgrade = "".join(result["downgrade_conditions"])
        assert "入场时机" not in joined_upgrade
        assert "进入风控减仓" not in joined_downgrade

    @pytest.mark.parametrize("stage", ["risk", "exit"])
    def test_score_down_keeps_stage_with_factual_codes(self, stage):
        result = _base(has_position=True, current_playbook_stage=stage,
                       score_change="down")
        assert result["playbook_stage"] == stage
        assert "SCORE_DOWN" in _codes(result)
        assert "SAFETY_STAGE_PRESERVED" in _codes(result)

    def test_core_thesis_escalates_risk_to_exit(self):
        # CORE_THESIS 明确证伪：risk → exit 属安全升级，允许
        result = _base(has_position=True, current_playbook_stage="risk",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "CORE_THESIS_FALSIFIED",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "ADD_RISK"]}]})
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"
        assert "VETO_CORE_THESIS_FALSIFIED" in _codes(result)


# ── [SCORE-005 修复轮 12] 未持仓证伪保留 + SAFETY 去重 ───────────────────────


class TestFixRound12FlatThesisExitPreserved:
    def test_flat_thesis_with_dirty_confirm_keeps_exit_wait(self):
        # [P1] 未持仓证伪：exit + WAIT + 移出候选原因保留，
        # 不得被脏字段冻结改写为 observe（阶段与原因矛盾）
        result = _base(has_position=False, current_playbook_stage="trial",
                       has_confirm_status="false",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "CORE_THESIS_FALSIFIED",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "ADD_RISK"]}]})
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "WAIT"
        assert "EXIT_MAPPED_TO_WAIT_NO_POSITION" in _codes(result)
        assert "REMOVED_FROM_RESEARCH_CANDIDATES" in _codes(result)
        assert "CONFIRM_STATUS_INVALID" in _codes(result)

    def test_flat_thesis_clean_signals_also_preserved(self):
        # 对照：无脏字段时未持仓证伪同样 exit + WAIT
        result = _base(has_position=False, current_playbook_stage="observe",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "CORE_THESIS_FALSIFIED",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "ADD_RISK"]}]})
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "WAIT"


class TestFixRound12SafetyCodeDeduplicated:
    def test_safety_code_appears_exactly_once(self):
        # [P2] risk + 畸形三态 + veto：SAFETY_STAGE_PRESERVED 只出现一次
        result = _base(has_position=True, current_playbook_stage="risk",
                       has_confirm_status="false",
                       veto_result={"blocked": True, "vetoes": [
                           {"veto_code": "EVIDENCE_COVERAGE_LOW",
                            "blocked_actions": ["ENTER", "TRIAL", "CONFIRM",
                                                "ATTACK", "BUY_LEVEL_4",
                                                "RISK_LEVEL_4"]}]})
        codes = _codes(result)
        assert codes.count("SAFETY_STAGE_PRESERVED") == 1
        assert "EVIDENCE_COVERAGE_LOW" in codes


# ── [SCORE-005 修复轮 14] attack 证据门槛 / 冻结原因码过滤 ───────────────────


class TestFixRound14AttackEvidenceGate:
    def test_flat_insufficient_evidence_never_enters_attack(self):
        # [P1] ev 0 + 确认/撤退满足：不得 attack+ENTER（采弱动作 trial）
        result = _base(has_position=False, current_playbook_stage="observe",
                       confirm_evidence_count=0, has_confirm_status=True,
                       has_retreat_condition=True)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"

    def test_flat_one_evidence_never_enters_attack(self):
        result = _base(has_position=False, current_playbook_stage="observe",
                       confirm_evidence_count=1, has_confirm_status=True,
                       has_retreat_condition=True)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"

    def test_flat_sufficient_evidence_still_enters_attack(self):
        # 对照：ev ≥2 + 确认/撤退满足 → attack 照常
        result = _base(has_position=False, current_playbook_stage="observe",
                       confirm_evidence_count=2, has_confirm_status=True,
                       has_retreat_condition=True)
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "ENTER"

    def test_held_attack_gate_consistent_with_flat(self):
        # 已持仓从 observe 起步受 SEQUENTIAL_CLAMP 约束：第一步只能到
        # trial；后续证据补齐再逐步升级（trial→confirm→attack）
        for ev, want in ((0, "trial"), (1, "trial"), (2, "trial"), (3, "trial")):
            result = _base(has_position=True, current_playbook_stage="observe",
                           confirm_evidence_count=ev, has_confirm_status=True,
                           has_retreat_condition=True)
            assert result["playbook_stage"] == want, ev


class TestFixRound14FrozenReasonFilter:
    def test_frozen_confirm_drops_action_derived_reasons(self):
        # [P2] confirm + score_down + 脏 confirm → 冻结 confirm+HOLD，
        # 原因码只保留事实码（SCORE_DOWN/INVALID），剔除
        # RISK_STAGE_REDUCE 与"进入风控减仓"条件
        result = _base(has_position=True, current_playbook_stage="confirm",
                       score_change="down", has_confirm_status="false")
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "HOLD"
        assert "RISK_STAGE_REDUCE" not in _codes(result)
        assert "SCORE_DOWN" in _codes(result)
        assert "CONFIRM_STATUS_INVALID" in _codes(result)
        assert result["downgrade_conditions"] == []

    def test_frozen_exit_drops_action_derived_reasons(self):
        result = _base(has_position=True, current_playbook_stage="exit",
                       score_change="down", has_confirm_status="false")
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "HOLD"
        assert "RISK_STAGE_REDUCE" not in _codes(result)
        assert "SCORE_DOWN" in _codes(result)
