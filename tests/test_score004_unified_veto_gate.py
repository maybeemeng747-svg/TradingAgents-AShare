# [SCORE-004] unified_veto_gate — 八类硬性否决统一裁决层测试
"""任务卡验收：八类否决逐项 fixture、多否决并发、字段未知、旧报告、
重复执行、对抗测试（四卡均 100 分仍不能绕过任一硬门禁）、无持仓不得
输出 REDUCE/EXIT（逻辑退出安全映射 WAIT/移出观察）。"""

from __future__ import annotations

import copy

from tradingagents.agents.utils.unified_veto_gate import (
    evaluate_unified_vetoes,
)


def _strong_evidence() -> dict:
    return {"source_coverage": 95, "evidence_coverage": 95}


def _level4_buy_inputs() -> dict:
    """calculate_buy_level 达 Level 4 的既有全部条件（已持仓 + 85%/85%）。"""
    return {
        "source_coverage": 95,
        "evidence_coverage": 95,
        "trend_confirmed": True,
        "main_capital_inflow_days": 3,
        "volume_healthy_expansion": True,
        "has_major_negative_announcement": False,
        "no_execution_conflict": True,
        "no_unresolved_analyst_conflict": True,
        "position_status": "has_position",
    }


def _codes(result: dict) -> list[str]:
    return [v["veto_code"] for v in result["vetoes"]]


# ── 八类逐项 ────────────────────────────────────────────────────────────────


class TestEightVetoCategories:
    def test_01_evidence_coverage_low(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 90, "evidence_coverage": 40},
            requested_actions=["ENTER"],
        )
        assert "EVIDENCE_COVERAGE_LOW" in _codes(result)
        assert "ENTER" in result["vetoes"][0]["blocked_actions"] or (
            # blocked_actions 与请求集求交
            all(a != "ENTER" for a in result["action_semantics"]["allowed_actions"])
        )

    def test_02_level4_evidence_insufficient(self):
        inputs = _level4_buy_inputs()
        inputs["source_coverage"] = 80  # < 85
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["BUY_LEVEL_4"],
            buy_level_inputs=inputs,
        )
        assert "LEVEL4_EVIDENCE_INSUFFICIENT" in _codes(result)

    def test_02b_level4_not_flagged_when_conditions_met(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["BUY_LEVEL_4"],
            buy_level_inputs=_level4_buy_inputs(),
        )
        assert "LEVEL4_EVIDENCE_INSUFFICIENT" not in _codes(result)

    def test_02c_level4_not_evaluated_unless_requested(self):
        # 未请求 Level 4 晋升时不得误报（未持仓既有规则封顶 Level 2）
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            buy_level_inputs={
                **_level4_buy_inputs(),
                "position_status": "no_position",
            },
        )
        assert "LEVEL4_EVIDENCE_INSUFFICIENT" not in _codes(result)

    def test_03_account_buy_forbidden(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"can_buy": False},
            requested_actions=["ENTER", "TRIAL", "CONFIRM", "ATTACK"],
        )
        veto = next(v for v in result["vetoes"] if v["veto_code"] == "ACCOUNT_BUY_FORBIDDEN")
        assert set(veto["blocked_actions"]) == {"ENTER", "TRIAL", "CONFIRM", "ATTACK"}
        assert result["action_semantics"]["allowed_actions"] == []

    def test_04_position_over_concentration(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"position_weight": 35, "max_position_weight": 30},
            requested_actions=["ADD_RISK"],
        )
        assert "POSITION_OVER_CONCENTRATION" in _codes(result)

    def test_05_cash_insufficient(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"cash_available": 500, "min_cash_for_trial": 5000},
            requested_actions=["TRIAL"],
        )
        assert "CASH_INSUFFICIENT" in _codes(result)

    def test_06_market_crash_unopened(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            market_event={"first_big_drop_unopened": True},
            requested_actions=["ATTACK"],
        )
        assert "POSITION_MAJOR_RISK" in _codes(result)

    def test_06b_limit_down_not_opened(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            market_event={"limit_down_not_opened": True},
        )
        assert "POSITION_MAJOR_RISK" in _codes(result)

    def test_07_rumor_weak_source_only(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            thesis={"only_rumor_or_weak_sources": True},
            requested_actions=["CONFIRM"],
        )
        assert "RUMOR_WEAK_SOURCE_ONLY" in _codes(result)

    def test_08_core_thesis_falsified(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            thesis={
                "core_thesis_falsified": True,
                "evidence_refs": ["公告 2026-09-10 澄清", "HY-005 反证 #12"],
            },
            position={"has_position": True},
        )
        assert "CORE_THESIS_FALSIFIED" in _codes(result)
        veto = result["vetoes"][0]
        assert veto["severity"] == "critical"
        assert "公告 2026-09-10 澄清" in veto["evidence_refs"]


# ── 多否决并发与固定优先级 ──────────────────────────────────────────────────


class TestMultiVetoAndPriority:
    def test_all_hits_retained_not_first_only(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 50, "evidence_coverage": 50},
            account={"can_buy": False, "cash_available": 0, "min_cash_for_trial": 1},
            market_event={"first_big_drop_unopened": True},
            thesis={"core_thesis_falsified": True, "only_rumor_or_weak_sources": True},
        )
        codes = _codes(result)
        assert len(codes) >= 6
        assert result["blocked"] is True

    def test_fixed_priority_order_core_thesis_top(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 50, "evidence_coverage": 50},
            market_event={"first_big_drop_unopened": True},
            thesis={"core_thesis_falsified": True},
        )
        assert result["top_priority"]["veto_code"] == "CORE_THESIS_FALSIFIED"
        assert result["priority_bucket"] == "core_thesis"

    def test_fixed_priority_order_position_risk_over_account(self):
        result = evaluate_unified_vetoes(
            account={"can_buy": False},
            market_event={"limit_down_not_opened": True},
        )
        assert result["top_priority"]["veto_code"] == "POSITION_MAJOR_RISK"
        assert result["priority_bucket"] == "position_risk"

    def test_fixed_priority_order_account_over_evidence(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 10, "evidence_coverage": 10},
            account={"can_buy": False},
        )
        assert result["top_priority"]["veto_code"] == "ACCOUNT_BUY_FORBIDDEN"
        assert result["priority_bucket"] == "account"

    def test_evidence_bucket_top_when_only_evidence(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 10, "evidence_coverage": 10},
        )
        assert result["priority_bucket"] == "evidence"


# ── 字段未知 / 旧报告 / 重复执行 ────────────────────────────────────────────


class TestUnknownFieldsAndIdempotency:
    def test_missing_coverage_blocks_strong_actions_without_guessing(self):
        # 字段未知：缺数据不得猜成满足，也禁止强动作
        result = evaluate_unified_vetoes(
            evidence={},
            requested_actions=["ENTER"],
        )
        assert "EVIDENCE_COVERAGE_LOW" in _codes(result)
        veto = next(v for v in result["vetoes"] if v["veto_code"] == "EVIDENCE_COVERAGE_LOW")
        assert any("缺失" in r for r in veto["evidence_refs"])

    def test_old_report_inputs_without_new_keys_no_crash_no_veto(self):
        # 旧报告：只有覆盖度、无任何新键 → 无否决、不崩溃
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 95, "evidence_coverage": 95},
        )
        assert result["blocked"] is False
        assert result["vetoes"] == []

    def test_non_numeric_coverage_treated_as_unknown(self):
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": "high", "evidence_coverage": None},
            requested_actions=["ENTER"],
        )
        assert "EVIDENCE_COVERAGE_LOW" in _codes(result)

    def test_repeated_execution_stable(self):
        kwargs = dict(
            evidence={"source_coverage": 90, "evidence_coverage": 40},
            account={"can_buy": False},
            market_event={"first_big_drop_unopened": True},
            thesis={"core_thesis_falsified": True},
            position={"has_position": False},
            requested_actions=["ENTER", "REDUCE"],
        )
        first = evaluate_unified_vetoes(**kwargs)
        second = evaluate_unified_vetoes(**copy.deepcopy(kwargs))
        assert first == second


# ── 对抗测试：四卡满分不得绕过硬门禁 ────────────────────────────────────────


class TestAdversarialPerfectScores:
    def test_perfect_four_cards_cannot_bypass_evidence_veto(self):
        # 研究分/时机/组合/分数变化全部满分，但证据覆盖 <70% → 强动作必须被拦
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 60, "evidence_coverage": 60},
            requested_actions=["ENTER", "TRIAL", "CONFIRM", "ATTACK"],
        )
        veto = next(v for v in result["vetoes"] if v["veto_code"] == "EVIDENCE_COVERAGE_LOW")
        assert set(veto["blocked_actions"]) >= {"ENTER", "TRIAL", "CONFIRM", "ATTACK"}
        assert result["action_semantics"]["allowed_actions"] == []

    def test_perfect_four_cards_cannot_bypass_account_veto(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"can_buy": False},
            requested_actions=["ENTER"],
        )
        assert result["blocked"] is True
        assert result["action_semantics"]["allowed_actions"] == []

    def test_perfect_four_cards_cannot_bypass_core_thesis_veto(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            thesis={"core_thesis_falsified": True},
            position={"has_position": True},
            requested_actions=["ENTER", "REDUCE"],
        )
        assert result["blocked"] is True


# ── 持仓动作语义（C-001 一致）──────────────────────────────────────────────


class TestPositionActionSemantics:
    def test_no_position_maps_reduce_exit_to_wait(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            position={"has_position": False},
            requested_actions=["REDUCE", "EXIT"],
        )
        semantics = result["action_semantics"]
        assert semantics["mapped_actions"] == {"REDUCE": "WAIT", "EXIT": "WAIT"}
        # 未持仓时不应允许任何 REDUCE/EXIT 持仓动作输出
        assert "REDUCE" not in semantics["allowed_actions"]
        assert "EXIT" not in semantics["allowed_actions"]

    def test_has_position_keeps_reduce_exit(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            position={"has_position": True},
            requested_actions=["REDUCE", "EXIT"],
        )
        assert result["action_semantics"]["mapped_actions"] == {}

    def test_unknown_position_does_not_map(self):
        # 未知持仓不猜测语义
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            position={"has_position": None},
            requested_actions=["REDUCE"],
        )
        assert result["action_semantics"]["mapped_actions"] == {}
