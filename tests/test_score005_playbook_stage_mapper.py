# [SCORE-005] playbook_stage_mapper — 七阶段确定性映射测试
"""任务卡验收：四类映射规则、持仓/未持仓、分数不变/上升/下降、冲突与
证伪组合；回放 WAIT/ENTER/HOLD/REDUCE/EXIT；旧字段兼容且未知阶段不回
退 hold。"""

from __future__ import annotations

import copy

from tradingagents.tradeflow.playbook_contract import FORBIDDEN_STRONG_WORDS
from tradingagents.tradeflow.playbook_stage_mapper import (
    map_playbook_stage,
)

VETO_THESIS = {
    "blocked": True,
    "vetoes": [{"veto_code": "CORE_THESIS_FALSIFIED"}],
}
VETO_EVIDENCE = {
    "blocked": True,
    "vetoes": [{"veto_code": "EVIDENCE_COVERAGE_LOW"}],
}
NO_VETO = {"blocked": False, "vetoes": []}

KEYS = {
    "playbook_stage", "playbook_action_label", "execution_action",
    "stage_reason_codes", "upgrade_conditions", "downgrade_conditions",
    "invalidation_conditions",
}


def _base(**overrides):
    """规则 2 梯子全绿基线：研究分高 + 时机合格 + 组合允许 + 无 veto。"""
    kwargs = dict(
        research_score=4.5,
        entry_timing_ok=True,
        portfolio_allowed=True,
        score_change="flat",
        veto_result=NO_VETO,
        has_position=False,
        confirm_evidence_count=0,
    )
    kwargs.update(overrides)
    return map_playbook_stage(**kwargs)


# ── 规则 1：研究分高但时机差 ────────────────────────────────────────────────


class TestRule1ScoreHighTimingBad:
    def test_flat_position_observes(self):
        result = _base(entry_timing_ok=False, has_position=False)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "TIMING_NOT_READY" in result["stage_reason_codes"]

    def test_held_position_holds_when_no_risk(self):
        result = _base(entry_timing_ok=False, has_position=True)
        assert result["playbook_stage"] == "hold"
        assert result["execution_action"] == "HOLD"
        assert "HOLD_NO_RISK" in result["stage_reason_codes"]


# ── 规则 2：全绿梯子 trial/confirm/attack ───────────────────────────────────


class TestRule2Ladder:
    def test_trial_without_confirm_evidence(self):
        result = _base(has_position=False, confirm_evidence_count=0)
        assert result["playbook_stage"] == "trial"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_TRIAL" in result["stage_reason_codes"]
        # 知识分不能单独触发确认：证据不足必须显式记录
        assert "CONFIRM_EVIDENCE_INSUFFICIENT" in result["stage_reason_codes"]

    def test_confirm_requires_two_evidence_classes(self):
        result = _base(has_position=False, confirm_evidence_count=2)
        assert result["playbook_stage"] == "confirm"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_CONFIRM" in result["stage_reason_codes"]

    def test_confirm_not_triggered_by_one_evidence_class(self):
        result = _base(has_position=False, confirm_evidence_count=1)
        assert result["playbook_stage"] == "trial"

    def test_attack_requires_confirm_status_and_retreat_condition(self):
        result = _base(
            has_position=False,
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert result["playbook_stage"] == "attack"
        assert result["execution_action"] == "ENTER"
        assert "LADDER_ATTACK" in result["stage_reason_codes"]

    def test_attack_blocked_without_retreat_condition(self):
        result = _base(
            has_position=False,
            confirm_evidence_count=2,
            has_confirm_status=True,
            has_retreat_condition=False,
        )
        assert result["playbook_stage"] == "confirm"

    def test_price_rising_alone_cannot_confirm(self):
        # 分数变化 up（价格上涨）不是确认触发器：仍需两类证据增强
        result = _base(
            has_position=False,
            confirm_evidence_count=0,
            score_change="up",
        )
        assert result["playbook_stage"] == "trial"
        assert "LADDER_CONFIRM" not in result["stage_reason_codes"]


# ── 规则 3：研究分下降 / 冲突反证增加 ───────────────────────────────────────


class TestRule3ScoreDownOrConflict:
    def test_held_position_risk_reduce(self):
        result = _base(has_position=True, score_change="down")
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "REDUCE"
        assert "SCORE_DOWN" in result["stage_reason_codes"]

    def test_flat_position_blocked_entry(self):
        result = _base(has_position=False, score_change="down")
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "ENTRY_BLOCKED" in result["stage_reason_codes"]
        assert "REMOVED_FROM_RESEARCH_CANDIDATES" in result["stage_reason_codes"]

    def test_non_thesis_veto_held_position_goes_risk(self):
        result = _base(has_position=True, veto_result=VETO_EVIDENCE)
        assert result["playbook_stage"] == "risk"
        assert "VETO_ACTIVE" in result["stage_reason_codes"]

    def test_non_thesis_veto_flat_position_blocked(self):
        result = _base(has_position=False, veto_result=VETO_EVIDENCE)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"

    def test_low_research_score_treated_conservatively(self):
        result = _base(has_position=True, research_score=2.0)
        assert result["playbook_stage"] == "risk"
        assert result["execution_action"] == "REDUCE"


# ── 规则 4：核心假设证伪 → exit ─────────────────────────────────────────────


class TestRule4ThesisFalsified:
    def test_held_position_exit(self):
        result = _base(has_position=True, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"
        assert "VETO_CORE_THESIS_FALSIFIED" in result["stage_reason_codes"]
        assert result["invalidation_conditions"]

    def test_flat_position_exit_maps_to_wait_and_removed(self):
        result = _base(has_position=False, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "WAIT"
        assert "EXIT_MAPPED_TO_WAIT_NO_POSITION" in result["stage_reason_codes"]
        assert "REMOVED_FROM_RESEARCH_CANDIDATES" in result["stage_reason_codes"]

    def test_thesis_veto_beats_perfect_ladder(self):
        # 证伪否决优先于全绿梯子
        result = _base(has_position=True, veto_result=VETO_THESIS)
        assert result["playbook_stage"] == "exit"
        assert result["execution_action"] == "EXIT"


# ── 未知与缺字段：绝不回退 hold、缺持仓不生成持仓动作 ───────────────────────


class TestUnknownAndMissingFields:
    def test_unknown_score_never_falls_back_to_hold(self):
        result = map_playbook_stage(
            research_score=None,
            veto_result=NO_VETO,
            has_position=True,
        )
        assert result["playbook_stage"] != "hold"
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert "RESEARCH_SCORE_UNKNOWN" in result["stage_reason_codes"]

    def test_old_report_minimal_inputs_no_crash(self):
        # 旧报告：只有研究分，无任何新键 → 不崩溃、observe+WAIT
        result = map_playbook_stage(research_score=3.0)
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert set(result.keys()) == KEYS

    def test_unknown_position_never_generates_position_action(self):
        for kwargs in (
            {"research_score": 4.5, "entry_timing_ok": True, "portfolio_allowed": True},
            {"research_score": 4.5, "score_change": "down"},
            {"research_score": 2.0},
        ):
            result = map_playbook_stage(has_position=None, **kwargs)
            assert result["execution_action"] == "WAIT", kwargs
            assert result["execution_action"] in (
                "WAIT", "ENTER", "HOLD", "REDUCE", "EXIT",
            )

    def test_non_numeric_score_treated_as_unknown(self):
        result = map_playbook_stage(research_score="高", veto_result=NO_VETO)
        assert result["playbook_stage"] == "observe"
        assert "RESEARCH_SCORE_UNKNOWN" in result["stage_reason_codes"]

    def test_non_numeric_confirm_evidence_count_is_unknown(self):
        result = _base(confirm_evidence_count="many")
        assert result["playbook_stage"] == "trial"
        assert "CONFIRM_EVIDENCE_COUNT_UNKNOWN" in result["stage_reason_codes"]


# ── 分数不变/上升 + 五动作回放 + 契约 ───────────────────────────────────────


class TestScoreChangeAndActionReplay:
    def test_score_flat_and_up_keep_ladder(self):
        for change in ("flat", "up"):
            result = _base(has_position=False, confirm_evidence_count=2, score_change=change)
            assert result["playbook_stage"] == "confirm", change

    def test_five_execution_actions_replay(self):
        # WAIT：研究分未知
        assert map_playbook_stage(research_score=None)["execution_action"] == "WAIT"
        # ENTER：全绿梯子试错
        assert _base()["execution_action"] == "ENTER"
        # HOLD：已持仓无风险
        assert _base(has_position=True, entry_timing_ok=False)["execution_action"] == "HOLD"
        # REDUCE：已持仓分数下降
        assert _base(has_position=True, score_change="down")["execution_action"] == "REDUCE"
        # EXIT：已持仓证伪
        assert _base(has_position=True, veto_result=VETO_THESIS)["execution_action"] == "EXIT"

    def test_stage_label_has_no_forbidden_strong_words(self):
        for kwargs in (
            _base(has_position=False, confirm_evidence_count=2,
                  has_confirm_status=True, has_retreat_condition=True),
            _base(has_position=True, score_change="down"),
            _base(has_position=True, veto_result=VETO_THESIS),
            map_playbook_stage(research_score=None, has_position=True),
        ):
            for word in FORBIDDEN_STRONG_WORDS:
                assert word not in kwargs["playbook_action_label"]

    def test_result_keys_exact_and_idempotent(self):
        kwargs = dict(
            research_score=4.5,
            entry_timing_ok=True,
            portfolio_allowed=True,
            score_change="down",
            veto_result=VETO_EVIDENCE,
            has_position=True,
            confirm_evidence_count=1,
        )
        first = map_playbook_stage(**kwargs)
        assert set(first.keys()) == KEYS
        second = map_playbook_stage(**copy.deepcopy(kwargs))
        assert first == second