# [SCORE-005A] stage_service_adapter — 七阶段裁决生产服务接线验收测试
"""覆盖完整四卡、缺一卡、FAILED/STALE、无持仓、已持仓、未知持仓、
veto 和 resolver 异常；断言报告与候选详情对同一输入输出一致。

[SCORE-005A 修复轮 2] 按独立复审要求补齐两个生产 service helper 的
真实接线路径测试：
  - attach_report_stage_adjudication：真实报告 result_data 形状
    （SCORE-001B api dict + PLAYBOOK-001 契约），断言契约阶段/持仓
    被真实读取、STALE 高分不得升级、resolver 异常 fail-closed、
    旧报告向后兼容；
  - _enrich_candidate_with_stage_adjudication：经 get_candidate_detail
    真实 tf sqlite 路径，断言候选链不再编造 has_position=False。
"""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

from api.services.stage_service_adapter import build_stage_adjudication

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FULL_SNAP = {
    "status": "HAS_DATA",
    "snapshot": {"scores": {
        "research_evidence_confidence": 85, "thesis_quality": 75}},
}
FULL_TIMING = {"entry_timing": 80, "data_status": "ok"}
# [修复轮 3] 放行 True 需要账户关键事实全部明确无阻断
FULL_PORTFOLIO = {
    "tradable_by_user": True,
    "position_overweight": False,
    "insufficient_cash": False,
    "data_status": "ok",
}
VETO_OK = {"blocked": False, "vetoes": []}


def _full(**overrides):
    kwargs = dict(
        research_score_snapshot=FULL_SNAP,
        entry_timing_card=FULL_TIMING,
        portfolio_fit_card=FULL_PORTFOLIO,
        veto_result=VETO_OK,
        has_position=False,
        current_playbook_stage=None,
        confirm_evidence_count=None,
    )
    kwargs.update(overrides)
    return build_stage_adjudication(**kwargs)


class TestCompleteCards:
    def test_full_cards_reach_trial_enter_with_clean_status(self):
        r = _full()
        assert r["playbook_stage"] == "trial"
        assert r["execution_action"] == "ENTER"
        assert r["stage_data_status"] == "ok"
        assert r["input_status"] == {
            "research_card": "ok",
            "entry_timing_card": "ok",
            "portfolio_fit_card": "ok",
            "veto_result": "ok",
            "position": "ok",
            "current_stage": "missing",
        }

    def test_same_input_produces_same_output(self):
        assert _full() == _full()


class TestMissingCards:
    def test_all_missing_fails_closed_to_observe(self):
        r = build_stage_adjudication(has_position=False)
        assert r["playbook_stage"] == "observe"
        assert r["execution_action"] == "WAIT"
        assert r["stage_data_status"] == "veto_missing"
        assert r["input_status"]["research_card"] == "missing"
        assert r["input_status"]["entry_timing_card"] == "missing"
        assert r["input_status"]["portfolio_fit_card"] == "missing"

    def test_missing_entry_timing_still_adjudicates(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "missing"
        assert r["playbook_stage"] in ("observe", "trial", "confirm")

    def test_missing_portfolio_fit_labels_missing(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "missing"
        assert r["playbook_stage"] in ("observe", "trial", "confirm")


class TestFailedAndStaleResearchCard:
    def test_failed_research_card_ignores_carried_scores(self):
        """FAILED 快照即使仍携带高分也被视为未知，不得驱动升级。"""
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "FAILED",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "failed"
        assert r["execution_action"] != "ENTER"
        assert r["playbook_stage"] != "attack"

    def test_stale_research_high_scores_do_not_escalate(self):
        """[修复轮 2 P1] STALE + 高分坏数据 → 研究卡置 stale，不得
        生成 attack + ENTER。"""
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "STALE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "stale"
        assert r["playbook_stage"] == "observe"
        assert r["execution_action"] == "WAIT"

    def test_stale_research_low_confidence_does_not_pass_through(self):
        """[修复轮 3 P1] LOW_CONFIDENCE 不在 HAS_DATA 白名单：残留高分
        不得消费，不得产生强动作。"""
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "LOW_CONFIDENCE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "low_confidence"
        assert r["playbook_stage"] != "attack"
        assert r["execution_action"] != "ENTER"

    def test_non_has_data_statuses_never_consume_scores(self):
        """[修复轮 3 P1] 白名单制：NORMAL_NO_DATA/BROKEN/缺状态 + 高分
        一律视为未知。"""
        for status, label in (
            ("NORMAL_NO_DATA", "normal_no_data"),
            ("BROKEN", "broken"),
            ("", "missing"),
        ):
            snap = {
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            }
            if status:
                snap["status"] = status
            r = build_stage_adjudication(
                research_score_snapshot=snap,
                entry_timing_card=FULL_TIMING,
                portfolio_fit_card=FULL_PORTFOLIO,
                veto_result=VETO_OK,
                has_position=False,
            )
            assert r["input_status"]["research_card"] == label, status
            assert r["execution_action"] != "ENTER", status


class TestResearchScoreRangeValidation:
    """[修复轮 5 P2] HAS_DATA 快照分数必须过 0-100 范围/NaN 校验，
    超界分不得标 ok（mapper 会判 RESEARCH_SCORE_UNKNOWN 冻结，
    顶层状态与原因码不得自相矛盾）。"""

    @pytest.mark.parametrize("rec", [150, 999, -10, float("nan")])
    def test_out_of_range_scores_are_invalid(self, rec):
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "HAS_DATA",
                "snapshot": {"scores": {
                    "research_evidence_confidence": rec,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "invalid"
        assert r["playbook_stage"] == "observe"
        assert r["execution_action"] == "WAIT"
        assert r["stage_data_status"] == "input_degraded"
        assert "RESEARCH_SCORE_UNKNOWN" in r["stage_reason_codes"]

    def test_in_range_scores_still_ok(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "ok"
        assert r["stage_data_status"] == "ok"


class TestEntryTimingStatusGate:
    def test_unknown_data_status_with_high_score_yields_none(self):
        """[修复轮 2 P1] data_status 非 ok/partial 时高分不产生 True。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"entry_timing": 90, "data_status": "unknown"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "unknown"

    def test_partial_status_is_usable(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"entry_timing": 80, "data_status": "partial"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "partial"
        assert r["playbook_stage"] == "trial"

    def test_failed_status_without_score_keeps_failure_label(self):
        """[修复轮 3 P2] 状态先行：failed 卡无分值也保留 failed，
        不得降级成 missing。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "failed"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "failed"

    def test_stale_status_without_score_keeps_stale_label(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "stale"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "stale"

    def test_usable_status_without_score_is_missing(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "ok"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "missing"

    def test_uppercase_failed_keeps_failure_label(self):
        """[修复轮 5 P3] stale/failed 大小写不敏感。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "FAILED"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "failed"
        assert r["stage_data_status"] == "failed"

    def test_uppercase_ok_is_not_laundered(self):
        """[修复轮 5 P3] "OK" 是词表外写法：不得洗成健康标签，
        分值也不得被消费。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "OK", "entry_timing": 90},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "invalid"

    def test_nan_score_is_invalid_not_false(self):
        """[修复轮 5 P3] NaN 分值不得洗成明确的"时机未就绪"事实。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={
                "data_status": "ok", "entry_timing": float("nan")},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "invalid"

    def test_out_of_range_score_is_invalid(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "ok", "entry_timing": 150},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["entry_timing_card"] == "invalid"


class TestPortfolioStatusNormalization:
    def test_status_is_normalized_string_not_list(self):
        """[修复轮 2 P2] portfolio 状态必须是归一化字符串。"""
        r = _full()
        status = r["input_status"]["portfolio_fit_card"]
        assert isinstance(status, str)
        assert status == "ok"

    def test_context_unknown_facts_yield_unknown(self):
        """生产真实形状：卡片存在但账户事实全 None → unknown。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={
                "tradable_by_user": None,
                "position_overweight": None,
                "insufficient_cash": None,
                "data_status": "partial",
            },
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "unknown"

    def test_missing_data_status_card_yields_missing(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "data_status": "missing"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "missing"

    def test_explicit_block_yields_false_ok(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": False,
                                "data_status": "ok"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "ok"

    def test_unknown_status_with_tradable_true_yields_unknown(self):
        """[修复轮 3 P1] data_status=unknown + tradable=True 不得放行。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "data_status": "unknown"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "unknown"
        assert r["execution_action"] != "ENTER"

    def test_invalid_status_with_tradable_true_yields_unknown(self):
        """[修复轮 3 P1] 非法状态值 + tradable=True 不得放行。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "data_status": "BROKEN"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "broken"
        assert r["execution_action"] != "ENTER"

    def test_context_unknown_card_never_allows(self):
        """[修复轮 3 P1] context_unknown=True 时 tradable=True 不得放行。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "context_unknown": True,
                                "data_status": "ok"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "unknown"
        assert r["execution_action"] != "ENTER"

    def test_partial_clarity_facts_never_allow(self):
        """[修复轮 3 P1] 关键事实未全部明确（超配未知）→ 不放行。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "position_overweight": None,
                                "insufficient_cash": False,
                                "data_status": "ok"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "unknown"

    def test_explicit_block_beats_context_unknown(self):
        """明确阻断事实是保守方向：context_unknown=True 仍生效。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": False,
                                "context_unknown": True,
                                "data_status": "ok"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "ok"

    def test_uppercase_ok_card_is_not_laundered(self):
        """[修复轮 5 P3] "OK" 不得借小写形态洗成健康标签：
        放行值拒绝消费的同时标签必须可见降级。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "position_overweight": False,
                                "insufficient_cash": False,
                                "data_status": "OK"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["portfolio_fit_card"] == "invalid"
        assert r["execution_action"] != "ENTER"


class TestPositionTriState:
    def test_no_position_full_signals_attacks(self):
        """[修复轮 5 钉死弱断言] 未持仓 + ev≥2 + 确认/撤退明确 =
        mapper 梯子的合法 attack+ENTER（旧断言 in (WAIT,ENTER,ATTACK)
        连 observe+WAIT 都接受，名实不符）。"""
        r = _full(has_position=False, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["playbook_stage"] == "attack"
        assert r["execution_action"] == "ENTER"

    def test_unknown_position_always_waits(self):
        r = _full(has_position=None, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] == "WAIT"
        assert r["input_status"]["position"] == "unknown"

    def test_held_position_full_signals_holds(self):
        """[修复轮 5 钉死弱断言] 已持仓 + 满信号 = hold+HOLD（旧断言
        in (HOLD,ENTER) 允许 ENTER，与"never enters trial"命名矛盾）。"""
        r = _full(has_position=True, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True,
                  position_fact_status="ok")
        assert r["playbook_stage"] == "hold"
        assert r["execution_action"] == "HOLD"

    def test_position_status_default_passthrough_is_documented(self):
        """[修复轮 5] 完全未提供 position_fact_status（None）= 文档化
        旧行为：has_position 原样透传（adapter 直连调用的既有契约）。"""
        r = _full(has_position=False, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["input_status"]["position"] == "ok"
        assert r["playbook_stage"] == "attack"


class TestPositionStatusTypeGate:
    """[修复轮 5 P2] 提供了但非法的 position_fact_status 不得静默绕过门控。"""

    @pytest.mark.parametrize("bad_status", [True, 123, ""])
    def test_non_string_status_forces_fail_closed(self, bad_status):
        r = _full(
            has_position=False,
            position_fact_status=bad_status,
            confirm_evidence_count=3,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert r["input_status"]["position"] == "invalid"
        assert r["playbook_stage"] != "attack"
        assert r["execution_action"] != "ENTER"

    def test_non_string_status_with_held_claim_also_fails_closed(self):
        r = _full(
            has_position=True,
            position_fact_status=True,
            confirm_evidence_count=3,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert r["execution_action"] == "WAIT"


class TestCurrentStageStatus:
    def test_valid_stage_is_passed_through(self):
        r = _full(current_playbook_stage="confirm")
        assert r["input_status"]["current_stage"] == "ok"

    def test_invalid_stage_is_labelled(self):
        r = _full(current_playbook_stage="yolo")
        assert r["input_status"]["current_stage"] == "invalid"


class TestDegradedInputStatusSummary:
    """[修复轮 4 P2] 输入失败时 stage_data_status 绝不标 ok。"""

    def test_stale_research_summarizes_stale(self):
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "STALE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["stage_data_status"] == "stale"
        assert r["execution_action"] == "WAIT"

    def test_failed_research_summarizes_failed(self):
        r = build_stage_adjudication(
            research_score_snapshot={"status": "FAILED"},
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["stage_data_status"] == "failed"

    def test_low_confidence_research_summarizes_input_degraded(self):
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "LOW_CONFIDENCE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["stage_data_status"] == "input_degraded"

    def test_failed_timing_summarizes_failed(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"data_status": "failed"},
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["stage_data_status"] == "failed"

    def test_unknown_portfolio_summarizes_input_degraded(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card={"tradable_by_user": True,
                                "data_status": "unknown"},
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["stage_data_status"] == "input_degraded"

    def test_healthy_inputs_summarize_ok(self):
        r = _full(current_playbook_stage="confirm")
        assert r["stage_data_status"] == "ok"

    def test_production_shape_no_veto_still_shows_degradation(self):
        """[修复轮 5 P2] 生产形态（veto 缺失）下降级不再被 veto_missing
        掩盖；veto 状态在 input_status 始终可见。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card={"entry_timing": 90,
                               "data_status": "BROKEN"},
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["stage_data_status"] == "input_degraded"
        assert r["input_status"]["veto_result"] == "missing"
        assert r["input_status"]["entry_timing_card"] == "broken"

    def test_veto_missing_sole_problem_still_labeled_veto_missing(self):
        """veto 是唯一问题时仍标 veto_missing。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["stage_data_status"] == "veto_missing"


class TestVetoMissingStatus:
    def test_missing_veto_is_labelled_veto_missing(self):
        """[修复轮 2 P2] veto 缺失时 stage_data_status 必须显式标注，
        不得伪装成 ok。"""
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["playbook_stage"] == "observe"
        assert r["execution_action"] == "WAIT"
        assert r["stage_data_status"] == "veto_missing"
        assert "VETO_RESULT_MISSING" in r["stage_reason_codes"]

    def test_malformed_veto_is_labelled_veto_missing(self):
        r = _full(veto_result={"blocked": "yes"})
        assert r["stage_data_status"] == "veto_missing"


class TestVetoCodePreservation:
    def test_all_score004_codes_survive_wrapper(self):
        """遍历全部 SCORE-004 veto code：安全包装后不丢失。"""
        all_codes = [
            "CORE_THESIS_FALSIFIED", "POSITION_MAJOR_RISK",
            "ACCOUNT_BUY_FORBIDDEN", "POSITION_OVER_CONCENTRATION",
            "CASH_INSUFFICIENT", "EVIDENCE_COVERAGE_LOW",
            "LEVEL4_EVIDENCE_INSUFFICIENT", "RUMOR_WEAK_SOURCE_ONLY",
        ]
        for code in all_codes:
            r = build_stage_adjudication(
                research_score_snapshot=FULL_SNAP,
                entry_timing_card=FULL_TIMING,
                portfolio_fit_card=FULL_PORTFOLIO,
                veto_result={"blocked": True, "vetoes": [
                    {"veto_code": code, "blocked_actions": ["ENTER"]}]},
                has_position=False,
            )
            assert code in r.get("stage_reason_codes", []), (
                f"{code} 经安全包装后丢失"
            )
            assert r["stage_data_status"] != "veto_missing"


class TestResolverError:
    def test_resolver_exception_fails_closed(self):
        def _raise(*args, **kwargs):
            raise RuntimeError("simulated resolver crash")

        with patch(
            "api.services.stage_service_adapter.map_playbook_stage",
            side_effect=_raise,
        ):
            result = build_stage_adjudication(
                research_score_snapshot=FULL_SNAP,
                entry_timing_card=FULL_TIMING,
                portfolio_fit_card=FULL_PORTFOLIO,
                has_position=False,
            )
        assert result["playbook_stage"] == "observe"
        assert result["execution_action"] == "WAIT"
        assert any(
            c.startswith("STAGE_RESOLVER_ERROR:")
            for c in result.get("stage_reason_codes", [])
        )
        assert result["stage_data_status"] == "fail_closed_resolver"


# ── [SCORE-005A 修复轮 2] 生产 service helper 真实接线路径 ────────────────


class TestReportContextExtraction:
    def test_reads_contract_stage_and_position(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_stage": "trial",
            "playbook_contract": {"current_position_pct": 5},
        })
        assert ctx["current_playbook_stage"] == "trial"
        assert ctx["has_position"] is True

    def test_zero_pct_means_no_position(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_stage": "observe",
            "playbook_contract": {"current_position_pct": 0},
        })
        assert ctx["has_position"] is False

    def test_qty_facts_derive_position(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "core_position_qty": 0, "tactical_position_qty": 0},
        })
        assert ctx["has_position"] is False
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "core_position_qty": 1000, "tactical_position_qty": 0},
        })
        assert ctx["has_position"] is True

    def test_conflicting_position_facts_fail_closed(self):
        """[修复轮 3 P1] pct=0 + 正数持仓数量互相矛盾 → unknown +
        position_conflict，绝不择一采信。"""
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "current_position_pct": 0,
                "core_position_qty": 100, "tactical_position_qty": 0},
        })
        assert ctx["has_position"] is None
        assert ctx["position_fact_status"] == "position_conflict"

    def test_single_positive_qty_conflicts_with_zero_pct(self):
        """[修复轮 4 P1] 任一明确正数量都与 pct=0 构成冲突——不要求
        两个数量字段同时存在。"""
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "current_position_pct": 0,
                "core_position_qty": 100, "tactical_position_qty": None},
        })
        assert ctx["has_position"] is None
        assert ctx["position_fact_status"] == "position_conflict"

    def test_single_zero_qty_consistent_with_zero_pct(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "current_position_pct": 0,
                "core_position_qty": 0, "tactical_position_qty": None},
        })
        assert ctx["has_position"] is False
        assert ctx["position_fact_status"] == "ok"

    def test_position_fact_status_gates_mapper_input(self):
        """[修复轮 4 P1] position_fact_status 是 mapper 输入门控：
        直接传 has_position=False + position_conflict 不得绕过
        fail-closed 生成入场动作。"""
        r = _full(
            has_position=False,
            position_fact_status="position_conflict",
            confirm_evidence_count=3,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert r["playbook_stage"] != "attack"
        assert r["execution_action"] != "ENTER"
        assert r["input_status"]["position"] == "position_conflict"

    def test_non_ok_position_status_forces_none(self):
        """[修复轮 4 P1] unknown/missing 状态同样强制 has_position=None。"""
        for label in ("unknown", "missing"):
            r = _full(
                has_position=True,
                position_fact_status=label,
                confirm_evidence_count=3,
                has_confirm_status=True,
                has_retreat_condition=True,
            )
            assert r["execution_action"] == "WAIT", label

    def test_ok_position_status_passes_value_through(self):
        r = _full(
            has_position=True,
            position_fact_status="ok",
            confirm_evidence_count=3,
            has_confirm_status=True,
            has_retreat_condition=True,
        )
        assert r["execution_action"] in ("HOLD", "ENTER", "ATTACK")

    def test_consistent_position_facts_are_ok(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "current_position_pct": 5,
                "core_position_qty": 100, "tactical_position_qty": 0},
        })
        assert ctx["has_position"] is True
        assert ctx["position_fact_status"] == "ok"
        ctx = extract_report_stage_context({
            "playbook_contract": {
                "current_position_pct": 0,
                "core_position_qty": 0, "tactical_position_qty": 0},
        })
        assert ctx["has_position"] is False
        assert ctx["position_fact_status"] == "ok"

    def test_missing_facts_yield_none_never_false(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "playbook_contract": {"current_position_pct": None},
        })
        assert ctx["has_position"] is None
        assert extract_report_stage_context({})["has_position"] is None

    def test_invalid_stage_not_passed_through(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({"playbook_stage": "yolo"})
        assert ctx["current_playbook_stage"] is None

    def test_veto_read_if_present(self):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        ctx = extract_report_stage_context({
            "veto_result": {"blocked": False, "vetoes": []},
        })
        assert ctx["veto_result"] == {"blocked": False, "vetoes": []}
        assert extract_report_stage_context({})["veto_result"] is None
        assert extract_report_stage_context(
            {"veto_result": "garbage"})["veto_result"] is None


class TestReportServiceWiring:
    """真实调用 attach_report_stage_adjudication（生产报告链 helper）。"""

    def _report(self, **extra):
        payload = {
            "symbol": "002353.SZ",
            "research_score_snapshot": dict(FULL_SNAP),
        }
        payload.update(extra)
        return payload

    def test_contract_stage_and_position_are_read(self):
        from api.services.report_service import attach_report_stage_adjudication
        enriched = attach_report_stage_adjudication(self._report(
            playbook_stage="trial",
            playbook_contract={"current_position_pct": 5},
        ))
        adj = enriched["playbook_stage_adjudication"]
        assert adj["input_status"]["current_stage"] == "ok"
        assert adj["input_status"]["position"] == "ok"
        assert adj["input_status"]["research_card"] == "ok"
        # 报告链今天没有 SCORE-004 veto：显式标注 veto_missing，
        # mapper 据此 fail-closed observe，而不是伪装成正常裁决
        assert adj["input_status"]["veto_result"] == "missing"
        assert adj["stage_data_status"] == "veto_missing"
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "WAIT"

    def test_stale_high_scores_cannot_escalate_through_report_path(self):
        from api.services.report_service import attach_report_stage_adjudication
        enriched = attach_report_stage_adjudication(self._report(
            research_score_snapshot={
                "status": "STALE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 95,
                    "thesis_quality": 90}},
            },
            playbook_stage="trial",
            playbook_contract={"current_position_pct": 0},
        ))
        adj = enriched["playbook_stage_adjudication"]
        assert adj["input_status"]["research_card"] == "stale"
        assert adj["stage_data_status"] == "stale"
        assert adj["playbook_stage"] != "attack"
        assert adj["execution_action"] != "ENTER"

    def test_conflicting_position_facts_fail_closed_through_report_path(
        self,
    ):
        """[修复轮 3 P1] 冲突持仓事实经真实报告 helper：has_position
        置 None + input_status.position=position_conflict 审计可见。"""
        from api.services.report_service import attach_report_stage_adjudication
        enriched = attach_report_stage_adjudication(self._report(
            playbook_stage="trial",
            playbook_contract={
                "current_position_pct": 0,
                "core_position_qty": 100, "tactical_position_qty": 0},
        ))
        adj = enriched["playbook_stage_adjudication"]
        assert adj["input_status"]["position"] == "position_conflict"
        assert adj["execution_action"] == "WAIT"
        assert adj["playbook_stage"] == "observe"

    def test_strong_action_gate_keys_untouched(self):
        from api.services.report_service import attach_report_stage_adjudication
        payload = self._report(
            decision="BUY",
            execution_action="BUY",
            playbook_stage="trial",
            playbook_contract={"current_position_pct": 5},
        )
        enriched = attach_report_stage_adjudication(payload)
        assert enriched["decision"] == "BUY"
        assert enriched["execution_action"] == "BUY"
        # 原 dict 不被就地修改（只读 enrichment）
        assert "playbook_stage_adjudication" not in payload

    def test_resolver_crash_through_report_path_fails_closed(self):
        from api.services.report_service import attach_report_stage_adjudication

        def _raise(*args, **kwargs):
            raise RuntimeError("simulated resolver crash")

        with patch(
            "api.services.stage_service_adapter.map_playbook_stage",
            side_effect=_raise,
        ):
            enriched = attach_report_stage_adjudication(self._report(
                playbook_stage="trial",
                playbook_contract={"current_position_pct": 5},
            ))
        adj = enriched["playbook_stage_adjudication"]
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "WAIT"
        assert adj["stage_data_status"] == "fail_closed_resolver"

    def test_legacy_report_without_new_fields_stays_backward_compatible(self):
        from api.services.report_service import attach_report_stage_adjudication
        enriched = attach_report_stage_adjudication({"symbol": "600000.SH"})
        adj = enriched["playbook_stage_adjudication"]
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "WAIT"
        assert adj["input_status"]["current_stage"] == "missing"
        # 无契约 → 持仓事实状态精确标 missing（区别于契约存在但事实不足的 unknown）
        assert adj["input_status"]["position"] == "missing"
        assert adj["stage_data_status"] == "veto_missing"

    def test_veto_wired_future_contract_pins_trial_enter(self):
        """[修复轮 5 钉死覆盖缺口] SCORE-004/002/003 未来接入生产链后
        的报告契约：合法 veto + 契约持仓事实 + 完整三卡经
        read-if-present 被真实消费 → 裁决可达 trial+ENTER（复审探针
        复现过该行为但此前无任何测试覆盖）。"""
        from api.services.report_service import attach_report_stage_adjudication
        enriched = attach_report_stage_adjudication(self._report(
            veto_result={"blocked": False, "vetoes": []},
            entry_timing_card={"entry_timing": 80, "data_status": "ok"},
            portfolio_fit_card={
                "tradable_by_user": True,
                "position_overweight": False,
                "insufficient_cash": False,
                "data_status": "ok",
            },
            playbook_stage="observe",
            playbook_contract={"current_position_pct": 0},
        ))
        adj = enriched["playbook_stage_adjudication"]
        assert adj["playbook_stage"] == "trial"
        assert adj["execution_action"] == "ENTER"
        assert adj["stage_data_status"] == "ok"
        assert adj["input_status"]["veto_result"] == "ok"
        assert adj["input_status"]["position"] == "ok"
        assert adj["input_status"]["entry_timing_card"] == "ok"
        assert adj["input_status"]["portfolio_fit_card"] == "ok"

    def test_non_dict_passthrough(self):
        from api.services.report_service import attach_report_stage_adjudication
        assert attach_report_stage_adjudication(None) is None
        assert attach_report_stage_adjudication("junk") == "junk"


class TestCandidateDetailRealPath:
    """经 get_candidate_detail 真实 tf sqlite 路径验证候选接线。"""

    def _seed(self, tmp_path):
        from tradingagents.tradeflow.candidate_engine import (
            init_db,
            save_candidate,
        )
        from tradingagents.tradeflow.schemas import Candidate

        db_path = str(tmp_path / "tf_stage_adjudication.db")
        init_db(db_path)
        save_candidate(
            Candidate(
                symbol="002353.SZ",
                name="杰瑞股份",
                strategy_tags=["VCP"],
                primary_strategy="VCP",
                score=55.0,
                trigger_price=36.77,
                invalid_price=34.5,
                need_deep_ta=True,
                trade_date="2026-05-30",
                tier="A",
                composite_score=60.0,
            ),
            db_path,
        )
        return db_path

    def test_candidate_detail_attaches_stage_adjudication(self, tmp_path):
        from api.services.tradeflow_service import get_candidate_detail

        db_path = self._seed(tmp_path)
        result = get_candidate_detail(
            "002353.SZ", "2026-05-30", tf_db_path=db_path
        )
        assert result["status"] == "ok"
        detail = result["candidate"]
        adj = detail.get("playbook_stage_adjudication")
        assert isinstance(adj, dict)
        # 生产候选链无 veto（input_status.veto_result=missing 如实可见），
        # 且 portfolio/position 事实降级 → [修复轮 5] 顶层汇总为
        # input_degraded（不再被 veto_missing 掩盖坏数据原因），
        # mapper 据此 fail-closed observe
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "WAIT"
        assert adj["stage_data_status"] == "input_degraded"
        # [修复轮 5 钉死] 生产候选链真实形状逐键断言（防断言注水回潮）
        assert adj["input_status"] == {
            "research_card": "missing",
            "entry_timing_card": "missing",
            "portfolio_fit_card": "unknown",
            "veto_result": "missing",
            "position": "unknown",
            "current_stage": "missing",
        }

    def test_candidate_position_is_never_fabricated(self, tmp_path):
        """[修复轮 2 P1] 候选详情链没有持仓上下文：position 状态必须是
        unknown（has_position=None），不得编造 False。"""
        from api.services.tradeflow_service import get_candidate_detail

        db_path = self._seed(tmp_path)
        result = get_candidate_detail(
            "002353.SZ", "2026-05-30", tf_db_path=db_path
        )
        adj = result["candidate"]["playbook_stage_adjudication"]
        assert adj["input_status"]["position"] == "unknown"

    def test_candidate_cards_flow_into_adjudication(self, tmp_path):
        """前置 enrichment 的三卡被真实消费：生产组合卡账户事实未知
        （tradable=True 但超配/现金未明确）→ [修复轮 3] 不放行
        （portfolio 状态 unknown，不得借未知上下文升级）。"""
        from api.services.tradeflow_service import get_candidate_detail

        db_path = self._seed(tmp_path)
        result = get_candidate_detail(
            "002353.SZ", "2026-05-30", tf_db_path=db_path
        )
        detail = result["candidate"]
        adj = detail["playbook_stage_adjudication"]
        timing_card = detail.get("entry_timing_card")
        if isinstance(timing_card, dict) and timing_card.get(
            "data_status"
        ) in ("ok", "partial"):
            assert adj["input_status"]["entry_timing_card"] in (
                "ok", "partial")
        else:
            assert adj["input_status"]["entry_timing_card"] in (
                "missing", "unknown")
        fit_card = detail.get("portfolio_fit_card")
        if isinstance(fit_card, dict) and fit_card.get(
            "tradable_by_user"
        ) is True:
            # 生产卡片无显式超配/现金事实 → 不放行
            assert adj["input_status"]["portfolio_fit_card"] == "unknown"
            assert adj["execution_action"] != "ENTER"

    def test_candidate_enricher_never_raises(self):
        """enricher 对脏输入静默降级，不阻断候选详情主链。"""
        from api.services.tradeflow_service import (
            _enrich_candidate_with_stage_adjudication,
        )
        assert _enrich_candidate_with_stage_adjudication({})[
            "playbook_stage_adjudication"
        ] is not None
        dirty = {"entry_timing_card": "junk", "portfolio_fit_card": 42,
                 "research_score_snapshot": object()}
        out = _enrich_candidate_with_stage_adjudication(dirty)
        assert isinstance(out.get("playbook_stage_adjudication"), dict)
        assert out["playbook_stage_adjudication"]["playbook_stage"] == (
            "observe")


# ── [SCORE-005A 修复轮 6] 持仓三态最小事实回归矩阵（P1）──────────────────
# 核心不变量：一个仓位为零 ≠ 完全未持仓。缺失数量绝不能补成 0；
# 证明未持仓需要权威 pct=0（且无正数量矛盾）或 core+tactical 完整且全 0。


class TestPositionFactMatrixRound6:
    """任务卡 12 行精确回归矩阵：逐条断言 has_position +
    position_fact_status（禁止宽断言）。"""

    _ABSENT = object()

    @classmethod
    def _ctx(cls, pct=_ABSENT, core=_ABSENT, tactical=_ABSENT):
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        contract = {}
        if pct is not cls._ABSENT:
            contract["current_position_pct"] = pct
        if core is not cls._ABSENT:
            contract["core_position_qty"] = core
        if tactical is not cls._ABSENT:
            contract["tactical_position_qty"] = tactical
        return extract_report_stage_context(
            {"playbook_contract": contract}
        )

    def test_row1_partial_zero_core_is_unknown(self):
        """修复点：无 pct + core=0 + tactical 缺失/None → 持仓未知。"""
        for tac in (self._ABSENT, None):
            ctx = self._ctx(core=0, tactical=tac)
            assert ctx["has_position"] is None, tac
            assert ctx["position_fact_status"] == "unknown", tac

    def test_row2_partial_zero_tactical_is_unknown(self):
        """对称输入：无 pct + core 缺失/None + tactical=0 → 持仓未知。"""
        for core in (self._ABSENT, None):
            ctx = self._ctx(core=core, tactical=0)
            assert ctx["has_position"] is None, core
            assert ctx["position_fact_status"] == "unknown", core

    def test_row3_both_zero_without_pct_proves_no_position(self):
        ctx = self._ctx(core=0, tactical=0)
        assert ctx["has_position"] is False
        assert ctx["position_fact_status"] == "ok"

    def test_row4_positive_core_proves_position(self):
        for tac in (self._ABSENT, None):
            ctx = self._ctx(core=100, tactical=tac)
            assert ctx["has_position"] is True, tac
            assert ctx["position_fact_status"] == "ok", tac

    def test_row5_positive_tactical_proves_position(self):
        for core in (self._ABSENT, None):
            ctx = self._ctx(core=core, tactical=100)
            assert ctx["has_position"] is True, core
            assert ctx["position_fact_status"] == "ok", core

    def test_row6_zero_core_positive_tactical_proves_position(self):
        ctx = self._ctx(core=0, tactical=100)
        assert ctx["has_position"] is True
        assert ctx["position_fact_status"] == "ok"

    def test_row7_all_missing_is_unknown(self):
        for pct in (self._ABSENT, None):
            for core in (self._ABSENT, None):
                for tac in (self._ABSENT, None):
                    ctx = self._ctx(pct=pct, core=core, tactical=tac)
                    assert ctx["has_position"] is None, (pct, core, tac)
                    assert ctx["position_fact_status"] == "unknown", (
                        pct, core, tac)

    def test_row8_zero_pct_with_positive_qty_conflicts(self):
        for tac in (self._ABSENT, None, 0):
            ctx = self._ctx(pct=0, core=100, tactical=tac)
            assert ctx["has_position"] is None, tac
            assert ctx["position_fact_status"] == "position_conflict", tac
        for core in (self._ABSENT, None, 0):
            ctx = self._ctx(pct=0, core=core, tactical=100)
            assert ctx["has_position"] is None, core
            assert ctx["position_fact_status"] == "position_conflict", core

    def test_row9_positive_pct_partial_zero_is_not_conflict(self):
        """pct 权威：pct>0 + 部分零数量 → 已持仓 ok（不得误判冲突）。"""
        for tac in (self._ABSENT, None):
            ctx = self._ctx(pct=5, core=0, tactical=tac)
            assert ctx["has_position"] is True, tac
            assert ctx["position_fact_status"] == "ok", tac
        for core in (self._ABSENT, None):
            ctx = self._ctx(pct=5, core=core, tactical=0)
            assert ctx["has_position"] is True, core
            assert ctx["position_fact_status"] == "ok", core

    def test_row10_zero_pct_both_zero_is_no_position(self):
        ctx = self._ctx(pct=0, core=0, tactical=0)
        assert ctx["has_position"] is False
        assert ctx["position_fact_status"] == "ok"

    def test_row11_zero_pct_alone_is_no_position(self):
        for core in (self._ABSENT, None):
            for tac in (self._ABSENT, None):
                ctx = self._ctx(pct=0, core=core, tactical=tac)
                assert ctx["has_position"] is False, (core, tac)
                assert ctx["position_fact_status"] == "ok", (core, tac)

    def test_row12_positive_pct_alone_is_position(self):
        ctx = self._ctx(pct=8)
        assert ctx["has_position"] is True
        assert ctx["position_fact_status"] == "ok"

    def test_round6_probe_exact_shape_is_unknown(self):
        """任务卡探针原形：部分零数量曾产出 False/ok（trial+ENTER）。"""
        from api.services.stage_service_adapter import (
            extract_report_stage_context,
        )
        rd = {"playbook_contract": {
            "current_position_pct": None, "core_position_qty": 0,
            "tactical_position_qty": None}}
        ctx = extract_report_stage_context(rd)
        assert ctx["has_position"] is None
        assert ctx["position_fact_status"] == "unknown"


class TestReportChainPositionFactRound6:
    """真实报告 helper attach_report_stage_adjudication 验证。"""

    def _report(self, contract):
        return {
            "symbol": "002353.SZ",
            "research_score_snapshot": dict(FULL_SNAP),
            "veto_result": {"blocked": False, "vetoes": []},
            "entry_timing_card": {"entry_timing": 80, "data_status": "ok"},
            "portfolio_fit_card": {
                "tradable_by_user": True,
                "position_overweight": False,
                "insufficient_cash": False,
                "data_status": "ok",
            },
            "playbook_stage": "observe",
            "playbook_contract": contract,
        }

    def _adj(self, contract):
        from api.services.report_service import (
            attach_report_stage_adjudication,
        )
        enriched = attach_report_stage_adjudication(self._report(contract))
        return enriched["playbook_stage_adjudication"]

    def test_partial_zero_qty_waits_never_enters(self):
        """矩阵 #1/#2 形状经真实报告 helper → 持仓未知必 observe+WAIT。"""
        for contract in (
            {"current_position_pct": None, "core_position_qty": 0,
             "tactical_position_qty": None},
            {"current_position_pct": None, "core_position_qty": None,
             "tactical_position_qty": 0},
        ):
            adj = self._adj(contract)
            assert adj["playbook_stage"] == "observe", contract
            assert adj["execution_action"] == "WAIT", contract
            assert adj["input_status"]["position"] == "unknown", contract
            assert adj["stage_data_status"] == "input_degraded", contract

    def test_legal_no_position_complete_contract_still_enters_trial(self):
        """合法完整未持仓对照：pct=0 双数量 0 + 满卡 + 合法 veto
        保持既有合法动作 trial+ENTER（不得机械改 WAIT）。"""
        adj = self._adj({"current_position_pct": 0,
                         "core_position_qty": 0,
                         "tactical_position_qty": 0})
        assert adj["playbook_stage"] == "trial"
        assert adj["execution_action"] == "ENTER"
        assert adj["input_status"]["position"] == "ok"
        assert adj["stage_data_status"] == "ok"

    def test_legal_held_position_keeps_hold_action(self):
        """合法已持仓对照保持既有动作：current_stage 保留 + HOLD
        （修复轮 5 既有链路行为：证据未知冻结），不得 ENTER。"""
        adj = self._adj({"current_position_pct": 5,
                         "core_position_qty": 100,
                         "tactical_position_qty": 0})
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "HOLD"
        assert adj["input_status"]["position"] == "ok"
        assert adj["stage_data_status"] == "frozen_unknown"

    def test_positive_pct_partial_zero_not_conflict(self):
        """矩阵 #9 经真实链：pct 权威 → 已持仓 HOLD，非冲突。"""
        adj = self._adj({"current_position_pct": 5,
                         "core_position_qty": 0,
                         "tactical_position_qty": None})
        assert adj["input_status"]["position"] == "ok"
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "HOLD"
        assert "POSITION_UNKNOWN_NO_POSITION_ACTION" not in (
            adj["stage_reason_codes"])
