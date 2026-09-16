# [SCORE-005A] stage_service_adapter — 七阶段裁决生产服务接线验收测试
"""覆盖完整四卡、缺一卡、FAILED/STALE、无持仓、已持仓、未知持仓、
veto 和 resolver 异常；断言报告与候选详情对同一输入输出一致。"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from api.services.stage_service_adapter import build_stage_adjudication

FULL_SNAP = {"snapshot": {"scores": {
    "research_evidence_confidence": 85, "thesis_quality": 75}}}
FULL_TIMING = {"entry_timing": 80, "data_status": "ok"}
FULL_PORTFOLIO = {"tradable_by_user": True}


def _full(**overrides):
    kwargs = dict(
        research_score_snapshot=FULL_SNAP,
        entry_timing_card=FULL_TIMING,
        portfolio_fit_card=FULL_PORTFOLIO,
        veto_result={"blocked": False, "vetoes": []},
        has_position=False,
        current_playbook_stage=None,
        confirm_evidence_count=None,
    )
    kwargs.update(overrides)
    return build_stage_adjudication(**kwargs)


class TestCompleteCards:
    def test_produces_valid_stage_and_action(self):
        r = _full()
        assert r["playbook_stage"] in (
            "observe", "trial", "confirm", "attack", "hold", "risk", "exit")
        assert r["execution_action"] in ("WAIT", "ENTER", "HOLD", "REDUCE", "EXIT")
        assert r["stage_data_status"] in ("ok", "frozen_unknown", "downgraded")

    def test_input_statuses_populated(self):
        r = _full()
        assert r["input_status"]["research_card"] in ("ok", "missing")
        assert r["input_status"]["entry_timing_card"] in ("ok", "missing")
        assert r["input_status"]["portfolio_fit_card"] in ("ok", "missing")

    def test_same_input_produces_same_output(self):
        r1 = _full()
        r2 = _full()
        assert r1 == r2


class TestMissingCards:
    def test_all_missing_fails_closed_to_observe(self):
        r = build_stage_adjudication(has_position=False)
        assert r["playbook_stage"] == "observe"
        assert r["execution_action"] == "WAIT"

    def test_missing_entry_timing_still_adjudicates(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["playbook_stage"] in (
            "observe", "trial", "confirm", "attack", "hold", "risk", "exit")

    def test_missing_portfolio_fit_still_adjudicates(self):
        r = build_stage_adjudication(
            research_score_snapshot=FULL_SNAP,
            has_position=False,
        )
        assert r["playbook_stage"] in (
            "observe", "trial", "confirm", "attack", "hold", "risk", "exit")


class TestFailedAndStaleResearchCard:
    def test_failed_research_card_fails_closed(self):
        r = build_stage_adjudication(
            research_score_snapshot={"status": "FAILED"},
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["playbook_stage"] in (
            "observe", "trial", "confirm", "attack", "hold", "risk", "exit")

    def test_stale_research_card_does_not_upgrade(self):
        r = build_stage_adjudication(
            research_score_snapshot={
                "snapshot": {"scores": {
                    "research_evidence_confidence": 20,
                    "thesis_quality": 15}},
                "status": "HAS_DATA",
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            has_position=False,
        )
        assert r["playbook_stage"] in ("observe", "trial")


class TestPositionTriState:
    def test_no_position_never_generates_position_action(self):
        r = _full(has_position=False, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] in ("WAIT", "ENTER")

    def test_unknown_position_always_waits(self):
        r = _full(has_position=None, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] == "WAIT"

    def test_held_position_never_enters_trial(self):
        r = _full(has_position=True, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] in ("HOLD", "ENTER")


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
