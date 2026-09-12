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


# ── [SCORE-004 修复轮 1] 六条真实失败路径回归（2026-09-13 review）──────────


class TestFixRound1ReviewFindings:
    def test_1_falsified_held_position_keeps_reduce_exit(self):
        # [P1] 核心证伪只禁新增风险，已持仓的 REDUCE/EXIT 必须保留
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            thesis={"core_thesis_falsified": True},
            position={"has_position": True},
            requested_actions=["ENTER", "REDUCE", "EXIT"],
        )
        veto = next(v for v in result["vetoes"] if v["veto_code"] == "CORE_THESIS_FALSIFIED")
        assert "REDUCE" not in veto["blocked_actions"]
        assert "EXIT" not in veto["blocked_actions"]
        assert "ENTER" in veto["blocked_actions"]
        semantics = result["action_semantics"]
        assert "REDUCE" in semantics["allowed_actions"]
        assert "EXIT" in semantics["allowed_actions"]
        assert "ENTER" not in semantics["allowed_actions"]

    def test_1b_falsified_flat_position_still_maps_exit_to_wait(self):
        # 无持仓 + 证伪：退出语义安全映射 WAIT（不得输出持仓动作）
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            thesis={"core_thesis_falsified": True},
            position={"has_position": False},
            requested_actions=["ENTER", "REDUCE", "EXIT"],
        )
        assert result["action_semantics"]["mapped_actions"] == {
            "REDUCE": "WAIT", "EXIT": "WAIT",
        }

    def test_2_buy_level4_without_inputs_fails_closed(self):
        # [P1] 请求 Level 4 但缺输入：缺数据不得视为满足
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["BUY_LEVEL_4"],
        )
        veto = next(
            v for v in result["vetoes"] if v["veto_code"] == "LEVEL4_EVIDENCE_INSUFFICIENT"
        )
        assert "BUY_LEVEL_4" in veto["blocked_actions"]
        assert "BUY_LEVEL_4" not in result["action_semantics"]["allowed_actions"]
        assert any("未提供" in r or "缺数据" in r for r in veto["evidence_refs"])

    def test_2b_risk_level4_without_inputs_fails_closed(self):
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["RISK_LEVEL_4"],
        )
        veto = next(
            v for v in result["vetoes"] if v["veto_code"] == "LEVEL4_EVIDENCE_INSUFFICIENT"
        )
        assert "RISK_LEVEL_4" in veto["blocked_actions"]
        assert "RISK_LEVEL_4" not in result["action_semantics"]["allowed_actions"]

    def test_3_dual_side_level4_failure_merges(self):
        # [P1] Buy/Risk 双侧同时失败：合并为单条，blocked 与 refs 双侧俱全
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["BUY_LEVEL_4", "RISK_LEVEL_4"],
            buy_level_inputs={**_level4_buy_inputs(), "trend_confirmed": False},
            risk_level_inputs={
                "source_coverage": 95,
                "evidence_coverage": 95,
                "broke_support": False,
                "main_capital_outflow_days": 0,
                "volume_breakdown": False,
            },
        )
        level4 = [v for v in result["vetoes"] if v["veto_code"] == "LEVEL4_EVIDENCE_INSUFFICIENT"]
        assert len(level4) == 1, "同码否决必须合并为一条"
        merged = level4[0]
        assert "BUY_LEVEL_4" in merged["blocked_actions"]
        assert "RISK_LEVEL_4" in merged["blocked_actions"]
        # 双侧原因都保留（两条不同来源的 note 合并）
        assert len(merged["evidence_refs"]) >= 2
        assert len(set(merged["evidence_refs"])) == len(merged["evidence_refs"])

    def test_4_over_concentration_blocks_confirm_and_attack(self):
        # [P1] 超配禁止一切增加风险暴露的动作（含确认仓/进攻仓）
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"position_weight": 35, "max_position_weight": 30},
            requested_actions=["CONFIRM", "ATTACK"],
        )
        veto = next(
            v for v in result["vetoes"]
            if v["veto_code"] == "POSITION_OVER_CONCENTRATION"
        )
        assert "CONFIRM" in veto["blocked_actions"]
        assert "ATTACK" in veto["blocked_actions"]
        assert result["action_semantics"]["allowed_actions"] == []

    def test_5_low_coverage_blocks_level4_actions(self):
        # [P1] 覆盖 <70% 时 Level 4 动作（85% 门槛）也必须被阻断
        result = evaluate_unified_vetoes(
            evidence={"source_coverage": 60, "evidence_coverage": 60},
            requested_actions=["ENTER", "BUY_LEVEL_4", "RISK_LEVEL_4"],
        )
        veto = next(
            v for v in result["vetoes"] if v["veto_code"] == "EVIDENCE_COVERAGE_LOW"
        )
        assert "BUY_LEVEL_4" in veto["blocked_actions"]
        assert "RISK_LEVEL_4" in veto["blocked_actions"]
        semantics = result["action_semantics"]
        assert semantics["allowed_actions"] == []

    def test_6_has_position_not_treated_as_unknown(self):
        # [P2] 公开契约 position.has_position：已持仓 + 含强动作 + 覆盖达标
        # → 不得出现"持仓状态未知"的误判
        result = evaluate_unified_vetoes(
            evidence={
                "source_coverage": 95,
                "evidence_coverage": 95,
                "contains_strong_action": True,
            },
            position={"has_position": True},
        )
        assert result["blocked"] is False

    def test_6b_unknown_position_strong_action_still_flagged(self):
        # 对照：真正未知持仓 + 强动作 → 证据否决 refs 含"持仓状态未知"
        result = evaluate_unified_vetoes(
            evidence={
                "source_coverage": 95,
                "evidence_coverage": 95,
                "contains_strong_action": True,
            },
            position={"has_position": None},
        )
        veto = next(
            v for v in result["vetoes"] if v["veto_code"] == "EVIDENCE_COVERAGE_LOW"
        )
        assert any("持仓状态未知" in r for r in veto["evidence_refs"])


# ── [SCORE-004 修复轮 2] 稳定契约锁定：veto 字段集合严格相等 ────────────────


class TestStableVetoContract:
    VETO_KEYS = {
        "veto_code", "severity", "priority",
        "evidence_refs", "blocked_actions", "reason",
    }

    def test_every_veto_has_exactly_the_contract_keys(self):
        # 单否决场景：字段集合严格等于稳定契约（多余内部字段视为污染）
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            account={"can_buy": False},
            requested_actions=["ENTER"],
        )
        for veto in result["vetoes"]:
            assert set(veto.keys()) == self.VETO_KEYS, veto

    def test_dual_side_level4_merge_keeps_exact_keys(self):
        # 双侧 Level 4 失败合并后：仍是单条，且字段集合严格等于契约
        # （回归：修复轮 1 曾在 veto 内残留内部字段 level4_side，
        #   合并后还错误保留 "buy"，与同时阻断 Buy/Risk 不符）
        result = evaluate_unified_vetoes(
            evidence=_strong_evidence(),
            requested_actions=["BUY_LEVEL_4", "RISK_LEVEL_4"],
            buy_level_inputs={**_level4_buy_inputs(), "trend_confirmed": False},
            risk_level_inputs={
                "source_coverage": 95,
                "evidence_coverage": 95,
                "broke_support": False,
                "main_capital_outflow_days": 0,
                "volume_breakdown": False,
            },
        )
        level4 = [
            v for v in result["vetoes"]
            if v["veto_code"] == "LEVEL4_EVIDENCE_INSUFFICIENT"
        ]
        assert len(level4) == 1
        assert set(level4[0].keys()) == self.VETO_KEYS
        assert "level4_side" not in level4[0]
        # 双侧阻断语义不因字段清理而丢失
        assert "BUY_LEVEL_4" in level4[0]["blocked_actions"]
        assert "RISK_LEVEL_4" in level4[0]["blocked_actions"]

    def test_all_eight_codes_conform_to_contract(self):
        # 八类逐一触发，全部满足 exact-key 契约
        scenarios = [
            dict(evidence={"source_coverage": 10, "evidence_coverage": 10}),
            dict(
                evidence=_strong_evidence(),
                requested_actions=["BUY_LEVEL_4"],
                buy_level_inputs={**_level4_buy_inputs(), "source_coverage": 60},
            ),
            dict(evidence=_strong_evidence(), account={"can_buy": False}),
            dict(
                evidence=_strong_evidence(),
                account={"position_weight": 99, "max_position_weight": 30},
            ),
            dict(
                evidence=_strong_evidence(),
                account={"cash_available": 0, "min_cash_for_trial": 1},
            ),
            dict(evidence=_strong_evidence(), market_event={"first_big_drop_unopened": True}),
            dict(evidence=_strong_evidence(), thesis={"only_rumor_or_weak_sources": True}),
            dict(evidence=_strong_evidence(), thesis={"core_thesis_falsified": True}),
        ]
        seen_codes: set[str] = set()
        for kwargs in scenarios:
            result = evaluate_unified_vetoes(**kwargs)
            for veto in result["vetoes"]:
                assert set(veto.keys()) == self.VETO_KEYS, veto
                seen_codes.add(veto["veto_code"])
        assert seen_codes == {
            "CORE_THESIS_FALSIFIED", "POSITION_MAJOR_RISK",
            "ACCOUNT_BUY_FORBIDDEN", "POSITION_OVER_CONCENTRATION",
            "CASH_INSUFFICIENT", "EVIDENCE_COVERAGE_LOW",
            "LEVEL4_EVIDENCE_INSUFFICIENT", "RUMOR_WEAK_SOURCE_ONLY",
        }

    def test_module_docstring_example_runs_without_keyerror(self):
        # 模块 docstring 的使用示例必须可执行（回归：曾读取不存在的
        # 顶层 result["blocked_actions"] 抛 KeyError）
        import doctest
        import tradingagents.agents.utils.unified_veto_gate as module

        result = doctest.testmod(module, verbose=False)
        assert result.failed == 0
