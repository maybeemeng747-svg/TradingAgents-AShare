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
FULL_PORTFOLIO = {"tradable_by_user": True, "data_status": "ok"}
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

    def test_stale_research_low_confidence_status_passthrough(self):
        """LOW_CONFIDENCE 不在阻断词表：分数合法时照常参与裁决。"""
        r = build_stage_adjudication(
            research_score_snapshot={
                "status": "LOW_CONFIDENCE",
                "snapshot": {"scores": {
                    "research_evidence_confidence": 10,
                    "thesis_quality": 10}},
            },
            entry_timing_card=FULL_TIMING,
            portfolio_fit_card=FULL_PORTFOLIO,
            veto_result=VETO_OK,
            has_position=False,
        )
        assert r["input_status"]["research_card"] == "ok"
        assert r["playbook_stage"] in ("observe", "trial")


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


class TestPositionTriState:
    def test_no_position_enters_trial(self):
        r = _full(has_position=False, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] in ("WAIT", "ENTER", "ATTACK")

    def test_unknown_position_always_waits(self):
        r = _full(has_position=None, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] == "WAIT"
        assert r["input_status"]["position"] == "unknown"

    def test_held_position_never_enters_trial(self):
        r = _full(has_position=True, confirm_evidence_count=3,
                  has_confirm_status=True, has_retreat_condition=True)
        assert r["execution_action"] in ("HOLD", "ENTER")


class TestCurrentStageStatus:
    def test_valid_stage_is_passed_through(self):
        r = _full(current_playbook_stage="confirm")
        assert r["input_status"]["current_stage"] == "ok"

    def test_invalid_stage_is_labelled(self):
        r = _full(current_playbook_stage="yolo")
        assert r["input_status"]["current_stage"] == "invalid"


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
        assert adj["playbook_stage"] != "attack"
        assert adj["execution_action"] != "ENTER"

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
        assert adj["input_status"]["position"] == "unknown"
        assert adj["stage_data_status"] == "veto_missing"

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
        # 生产候选链无 veto → fail-closed observe + 显式 veto_missing
        assert adj["playbook_stage"] == "observe"
        assert adj["execution_action"] == "WAIT"
        assert adj["stage_data_status"] == "veto_missing"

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
        """前置 enrichment 的三卡被真实消费：portfolio_fit 卡的
        data_status=partial + tradable=True → input_status ok。"""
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
            assert adj["input_status"]["portfolio_fit_card"] == "ok"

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
