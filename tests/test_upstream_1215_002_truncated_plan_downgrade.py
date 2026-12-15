# [UPSTREAM-1215-002] truncated_plan_downgrade — tests
"""孟 2026-12-15：交易方案被截断时不能给出可操作的决策。

Covers:
1. 执行质检识别截断标注——按常量比对，三段文本任一带标注都算；模型自己写到“截断”不算。
2. 系统动作一律“WAIT/等待人工复核”：空仓、持仓、持仓未知，Risk Level 0–4，门禁通过与未通过。
3. 探针的六种截断位置：带标注的都降级；完整方案的结果与改动前逐项相同。
4. 决策与语义跟着走：关键词决策是 HOLD，三层语义的执行动作是 WAIT。
5. 等级区块跟着降级：不授权任何入场，执行等级写明仅供参考（第 1 轮复审的 P2）。
6. 真实的模型客户端、交易员节点、风控经理节点串起来，标注从流里走到最终决策；标注穿过节点里的清洗仍能到执行质检。
"""

from __future__ import annotations

import asyncio
import json
import socket
from unittest.mock import MagicMock

import httpx
import pytest

import tradingagents.llm_clients.openai_client as openai_client
from tradingagents.agents.managers.risk_manager import (
    _format_visible_execution_summary,
    create_risk_manager,
)
from tradingagents.agents.trader.trader import create_trader
from tradingagents.agents.utils.debate_utils import strip_tagged_json
from tradingagents.agents.utils.readiness_score import (
    ShortSellingStreamFilter,
    format_execution_block,
    format_readiness_score,
)
from tradingagents.agents.utils.trade_setup import (
    TRUNCATED_PLAN_BLOCKER,
    build_trade_quality_check,
    format_trade_quality_check,
)
from tradingagents.graph.signal_processing import (
    _extract_decision_keyword,
    _extract_decision_semantics,
)
from tradingagents.llm_clients.openai_client import TRUNCATED_NOTICE

MARKER = "<!-- TA_SYSTEM_DIAGNOSTICS_START -->"
PLAN_LINES = [
    "最终交易决策：BUY",
    "入场区间：10.00-10.50",
    "止损价：9.20",
    "仓位：不超过 20%",
    "不交易情形：若放量跌破 9.50 元则放弃",
]
RM_BODY = "同意交易员方案：条件入场。"
GATE_PASSED = {"passed": True, "failures": []}
GATE_FAILED = {"passed": False, "failures": ["event_risk_block_open"]}
DOWNGRADED = "- 系统动作：WAIT/等待人工复核"


def _plan(keep: int, *, marked: bool) -> str:
    plan = "\n".join(PLAN_LINES[:keep])
    return plan + TRUNCATED_NOTICE if marked and plan else plan


def _check(**texts):
    return build_trade_quality_check(user_context={"current_position": 0}, **texts)


def _summary(check, *, position_status="no_position", risk_level=0, buy_level=2, gate=GATE_PASSED):
    return _format_visible_execution_summary(
        trade_quality_check=check,
        gate=gate,
        position_status=position_status,
        buy_level=buy_level,
        risk_level=risk_level,
    )


def _action(summary: str) -> str:
    return [line for line in summary.splitlines() if line.startswith("- 系统动作")][0]


def _final_response(check) -> str:
    """Assemble the text the way the risk manager does."""
    return (
        RM_BODY
        + "\n\n"
        + MARKER
        + "\n"
        + format_trade_quality_check(check)
        + "\n\n"
        + _summary(check)
    )


class TestQualityCheckDetectsTruncation:
    @pytest.mark.parametrize("field", ["investment_plan", "trader_plan", "final_decision"])
    def test_notice_in_any_report_downgrades_the_check(self, field):
        texts = {
            "investment_plan": "看好长期逻辑。",
            "trader_plan": _plan(5, marked=False),
            "final_decision": RM_BODY,
        }
        texts[field] = texts[field] + TRUNCATED_NOTICE
        check = _check(**texts)
        assert check["do_not_trade_if"][0] == TRUNCATED_PLAN_BLOCKER
        assert check["action"] == "等待人工复核"

    def test_quality_section_lists_the_blocker_first(self):
        check = _check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)
        section = format_trade_quality_check(check)
        assert "- 禁止交易条件：" + TRUNCATED_PLAN_BLOCKER in section
        assert "- 系统动作：等待人工复核" in section

    def test_blocker_comes_before_the_reasons_it_causes(self):
        # 截在止损价之前时，缺止损这类条件是截断的结果；截断要排在最前面。
        check = _check(trader_plan=_plan(2, marked=True), final_decision=RM_BODY)
        assert check["do_not_trade_if"] == [
            TRUNCATED_PLAN_BLOCKER,
            "无法从报告中解析出明确止损价。",
            "做多方案缺少明确止损或失效条件。",
        ]

    @pytest.mark.parametrize(
        "words",
        [
            "该涨势在前期高点处被截断。",
            "数据不完整，结论仅供参考。",
            "输出被截断",
            "以上内容不是完整结论。",
        ],
    )
    def test_model_words_about_truncation_do_not_count(self, words):
        check = _check(trader_plan=_plan(4, marked=False) + "\n" + words, final_decision=RM_BODY)
        assert TRUNCATED_PLAN_BLOCKER not in check["do_not_trade_if"]
        assert check["action"] == "等待触发"

    def test_detection_follows_the_notice_constant(self, monkeypatch):
        # 标注文案换了，判定跟着常量走；照抄旧文案的实现对这里不成立。
        monkeypatch.setattr(openai_client, "TRUNCATED_NOTICE", "【测试用标注】not-the-real-notice")
        plan = _plan(4, marked=False)
        assert _check(trader_plan=plan + "【测试用标注】not-the-real-notice", final_decision=RM_BODY)["action"] == "等待人工复核"
        assert _check(trader_plan=plan + TRUNCATED_NOTICE, final_decision=RM_BODY)["action"] == "等待触发"


class TestSystemActionIsAlwaysDowngraded:
    @pytest.mark.parametrize("position_status", ["no_position", "has_position", "unknown"])
    @pytest.mark.parametrize("risk_level", [0, 1, 2, 3, 4])
    @pytest.mark.parametrize("gate", [GATE_PASSED, GATE_FAILED], ids=["gate_passed", "gate_failed"])
    def test_every_combination_waits_for_human_review(self, position_status, risk_level, gate):
        check = _check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)
        summary = _summary(check, position_status=position_status, risk_level=risk_level, gate=gate)
        assert _action(summary) == DOWNGRADED

    def test_without_the_notice_the_same_inputs_are_actionable(self):
        check = _check(trader_plan=_plan(4, marked=False), final_decision=RM_BODY)
        assert _action(_summary(check)) == "- 系统动作：ENTER/条件入场"
        assert _action(_summary(check, position_status="has_position", risk_level=4)) == "- 系统动作：立即清仓"

    def test_levels_are_still_reported(self):
        check = _check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)
        summary = _summary(check, position_status="has_position", risk_level=4, buy_level=3, gate=GATE_FAILED)
        assert "- 强动作门禁：未通过" in summary
        assert "- Buy Level：3" in summary
        assert "- Risk Level：4" in summary


class TestProbeCutPoints:
    @pytest.mark.parametrize("keep", [1, 2, 3, 4])
    def test_marked_cut_is_downgraded(self, keep):
        check = _check(trader_plan=_plan(keep, marked=True), final_decision=RM_BODY)
        assert _action(_summary(check)) == DOWNGRADED

    @pytest.mark.parametrize(
        "keep, expected_action",
        [
            (0, "- 系统动作：WAIT/观察"),
            (1, "- 系统动作：WAIT/观察"),
            (2, "- 系统动作：WAIT/观察"),
            (3, "- 系统动作：ENTER/条件入场"),
            (4, "- 系统动作：ENTER/条件入场"),
            (5, "- 系统动作：WAIT/观察"),
        ],
    )
    def test_unmarked_results_match_the_probe(self, keep, expected_action):
        # 改动前的结果（主会话 2026-12-15 17:20 的探针）：截在止损价之后反而成了条件入场。
        check = _check(trader_plan=_plan(keep, marked=False), final_decision=RM_BODY)
        assert _action(_summary(check)) == expected_action

    def test_complete_plan_check_is_unchanged(self):
        check = _check(trader_plan=_plan(5, marked=False), final_decision=RM_BODY)
        assert check == {
            "setup_type": "持仓风控",
            "execution_mode": "条件触发",
            "action": "等待触发",
            "entry_range": "10.00-10.50",
            "trigger_price": None,
            "stop_loss_price": 9.2,
            "stop_loss_label": "",
            "entry_intent": False,
            "exit_intent": False,
            "conditional_entry_intent": False,
            "user_constraints": [],
            "do_not_trade_if": [],
            "conflicts": [],
        }


class TestDecisionFollowsTheSystemAction:
    def test_keyword_decision_is_hold(self):
        check = _check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)
        text = _final_response(check)
        assert _extract_decision_keyword(text, has_position=False) == "HOLD"
        assert _extract_decision_keyword(text, has_position=True) == "HOLD"

    def test_semantics_wait_for_human_review(self):
        check = _check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)
        semantics = _extract_decision_semantics(_final_response(check), has_position=False)
        assert semantics.execution_action == "WAIT"
        assert semantics.decision == "HOLD"

    def test_unmarked_plan_still_reads_as_buy(self):
        check = _check(trader_plan=_plan(4, marked=False), final_decision=RM_BODY)
        assert _extract_decision_keyword(_final_response(check), has_position=False) == "BUY"


class TestLevelBlocksFollowTheDowngrade:
    """等级区块不能一边说等待人工复核、一边写允许条件试仓。"""

    SCORE = {"data_completeness": 90, "confidence": "high", "summary": "样本结论", "blockers": []}
    LEVELS = dict(
        source_coverage=80, evidence_coverage=70, confidence="HIGH",
        opportunity_score=70, risk_level=4, buy_level=2, position_status="no_position",
    )
    ENTRY = {"买入", "加仓", "追涨", "条件试仓", "确认建仓", "积极建仓"}
    EXITS = {"持有", "持有处理", "卖出", "止损触发", "减仓触发", "减仓", "清仓", "止损", "EXIT", "REDUCE"}

    @staticmethod
    def _line(text: str, prefix: str) -> str:
        return [line for line in text.splitlines() if line.startswith(prefix)][0]

    @classmethod
    def _allowed(cls, block: str) -> set:
        return set(cls._line(block, "- 允许动作：").split("：", 1)[1].split(", "))

    @classmethod
    def _forbidden(cls, block: str) -> set:
        return set(cls._line(block, "- 禁止动作：").split("：", 1)[1].split(", "))

    @pytest.mark.parametrize("position_status", ["no_position", "has_position", "unknown"])
    @pytest.mark.parametrize("buy_level", [0, 2, 3])
    @pytest.mark.parametrize("entry_gate_blocked", [False, True])
    def test_readiness_block_authorizes_no_entry(self, position_status, buy_level, entry_gate_blocked):
        block = format_readiness_score(
            self.SCORE,
            position_status=position_status,
            entry_gate_blocked=entry_gate_blocked,
            buy_level=buy_level,
            risk_level=0,
            plan_truncated=True,
        )
        assert not self._allowed(block) & self.ENTRY
        assert self.ENTRY <= self._forbidden(block)
        assert "交易方案被截断，待人工复核" in self._line(block, "- 报告等级：")
        assert "需人工复核" in block

    def test_flat_account_may_only_observe(self):
        block = format_readiness_score(self.SCORE, position_status="no_position", buy_level=2, risk_level=0, plan_truncated=True)
        assert self._allowed(block) == {"观察"}

    @pytest.mark.parametrize("buy_level", [0, 2, 3])
    def test_flat_account_is_banned_from_position_actions(self, buy_level):
        block = format_readiness_score(
            self.SCORE, position_status="no_position", buy_level=buy_level, risk_level=0, plan_truncated=True
        )
        assert {"HOLD", "REDUCE", "EXIT", "减仓", "清仓", "止损"} <= self._forbidden(block)

    @pytest.mark.parametrize("position_status", ["has_position", "unknown"])
    def test_position_side_keeps_the_truncation_wording_in_its_message(self, position_status):
        block = format_readiness_score(
            self.SCORE, position_status=position_status, buy_level=3, risk_level=0, plan_truncated=True
        )
        assert "交易方案被截断，结论不完整，需人工复核" in block

    def test_flat_account_is_not_told_about_exit_actions(self):
        block = format_readiness_score(self.SCORE, position_status="no_position", buy_level=2, risk_level=0, plan_truncated=True)
        assert "离场动作" not in block

    @pytest.mark.parametrize("position_status", ["has_position", "unknown"])
    def test_exit_actions_of_a_position_that_may_exist_are_kept(self, position_status):
        base = format_readiness_score(self.SCORE, position_status=position_status, buy_level=3, risk_level=0)
        cut = format_readiness_score(
            self.SCORE, position_status=position_status, buy_level=3, risk_level=0, plan_truncated=True
        )
        # a truncated plan must never take exit actions away from someone who may hold
        assert (self._allowed(base) & self.EXITS) <= self._allowed(cut)
        assert not self._allowed(cut) & self.ENTRY
        assert not (self._forbidden(cut) - self._forbidden(base)) & self.EXITS
        assert "离场动作仍按 Risk Level 执行" in cut

    def test_readiness_block_unchanged_without_truncation(self):
        with_default = format_readiness_score(self.SCORE, position_status="no_position", buy_level=2, risk_level=0)
        with_false = format_readiness_score(
            self.SCORE, position_status="no_position", buy_level=2, risk_level=0, plan_truncated=False
        )
        assert with_default == with_false
        assert self._line(with_default, "- 允许动作：") == "- 允许动作：观察, 条件试仓"
        assert "交易方案被截断" not in with_default

    @staticmethod
    def _execution_lines(**overrides) -> list:
        return format_execution_block(**{**TestLevelBlocksFollowTheDowngrade.LEVELS, **overrides}).splitlines()

    @pytest.mark.parametrize("position_status", ["no_position", "unknown"])
    def test_execution_block_says_reference_only(self, position_status):
        # 持仓未知是没有给持仓信息时的默认状态，定时分析就走这一条。
        block = "\n".join(self._execution_lines(position_status=position_status, plan_truncated=True))
        assert "- ⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论" in block
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：Buy Level 2" in block
        assert "条件候选" not in block
        # 风险等级照旧显示：离场信号是信息，不是秘密。
        assert "Risk Level 4" in block

    @pytest.mark.parametrize("position_status", ["no_position", "unknown", "has_position"])
    def test_explanation_comes_right_after_the_header_lines(self, position_status):
        lines = self._execution_lines(position_status=position_status, plan_truncated=True)
        assert lines[3] == "- Confidence：HIGH"
        assert lines[4] == "- ⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论"

    def test_holder_block_changes_by_the_explanation_line_only(self):
        # 对已持仓“当前动作 WAIT”不是事实（离场仍按 Risk Level），所以它的 Buy Level 行不改。
        before = self._execution_lines(position_status="has_position")
        after = self._execution_lines(position_status="has_position", plan_truncated=True)
        assert after[:4] == before[:4]
        assert after[4] == "- ⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论"
        assert after[5:] == before[4:]
        assert "- Buy Level：Buy Level 2（" in "\n".join(after[5:])

    def test_execution_block_unchanged_without_truncation(self):
        with_default = format_execution_block(**self.LEVELS)
        with_false = format_execution_block(plan_truncated=False, **self.LEVELS)
        assert with_default == with_false
        assert "交易方案被截断" not in with_default
        assert "- Buy Level：当前动作 WAIT/观察 | 条件候选：Buy Level 2" in with_default

    def test_new_wording_does_not_touch_decision_parsing(self):
        readiness = format_readiness_score(self.SCORE, position_status="no_position", buy_level=2, risk_level=0, plan_truncated=True)
        execution = format_execution_block(plan_truncated=True, **self.LEVELS)
        for base, expected in (
            (_final_response(_check(trader_plan=_plan(4, marked=True), final_decision=RM_BODY)), "HOLD"),
            (_final_response(_check(trader_plan=_plan(4, marked=False), final_decision=RM_BODY)), "BUY"),
        ):
            assert _extract_decision_keyword(base, has_position=False) == expected
            assert _extract_decision_keyword(base + readiness + "\n\n" + execution, has_position=False) == expected


class _Memory:
    def get_memories(self, *args, **kwargs):
        return []


def _line(text: str, prefix: str) -> str:
    return [line for line in text.splitlines() if line.startswith(prefix)][0]


def _debate_state() -> dict:
    return {
        "history": "", "aggressive_history": "",
        "conservative_history": "", "neutral_history": "",
        "current_aggressive_response": "",
        "current_conservative_response": "",
        "current_neutral_response": "",
        "count": 0, "claims": [], "focus_claim_ids": [],
        "open_claim_ids": [], "resolved_claim_ids": [],
        "unresolved_claim_ids": [], "round_summary": "",
        "round_goal": "", "claim_counter": 0,
    }


def _risk_manager_state(trader_plan: str, current_position: int | None = 0) -> dict:
    """current_position=None is the state of a scheduled analysis: no position info at all."""
    return {
        "company_of_interest": "002837.SZ",
        "trade_date": "2026-08-04",
        "market_report": "技术面报告",
        "sentiment_report": "情绪面报告",
        "news_report": "新闻报告",
        "fundamentals_report": "基本面报告",
        "investment_plan": "方案",
        "trader_investment_plan": trader_plan,
        "user_context": {} if current_position is None else {"current_position": current_position},
        "risk_feedback_state": {"retry_count": 0, "max_retries": 1},
        "risk_debate_state": _debate_state(),
        "investment_debate_state": _debate_state(),
    }


class _SingleChunkLLM:
    """风控经理节点用的假模型：只吐一段正文。"""

    BODY = (
        "同意交易员方案。\n"
        "<!-- RISK_JUDGE: {"
        '"verdict":"pass",'
        '"hard_constraints":[],'
        '"soft_constraints":[],'
        '"execution_preconditions":[],'
        '"de_risk_triggers":[],'
        '"revision_reason":""'
        "} -->"
    )

    async def astream(self, _prompt):
        yield MagicMock(content=self.BODY)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Real nodes must never reach the network: a lookup fails loudly instead of hanging.

    Sealing DNS is not enough: behind a proxy, httpx connects straight to the proxy
    with a non-blocking socket connect and resolves nothing, so the socket-level
    connect is sealed as well (TestNetworkGuard locks this; create_connection needs
    no patch of its own, it starts from getaddrinfo).
    """

    def _boom(*args, **kwargs):
        raise RuntimeError("network blocked by test")

    monkeypatch.setattr(socket, "getaddrinfo", _boom)
    monkeypatch.setattr(socket.socket, "connect", _boom)
    monkeypatch.setattr(socket.socket, "connect_ex", _boom)
    monkeypatch.setattr("tradingagents.agents.managers.risk_manager.get_realtime_quotes", MagicMock(invoke=MagicMock(side_effect=_boom)))


class TestRealRiskManagerNode:
    """真实的风控经理节点配假模型：截断的方案走到最终决策时，三处口径一致。"""

    def test_truncated_plan_is_downgraded_everywhere(self):
        node = create_risk_manager(_SingleChunkLLM(), _Memory())
        result = asyncio.run(node(_risk_manager_state(_plan(4, marked=True))))
        final = result["final_trade_decision"]
        assert "- 系统动作：WAIT/等待人工复核" in final
        assert "- 禁止交易条件：" + TRUNCATED_PLAN_BLOCKER in final
        # 这份状态算出来的 Buy Level 是 0、门禁未通过，不带降级时允许动作本来就是“观察”，
        # 所以就绪度区块要认它自己的两处标记。
        assert _line(final, "- 报告等级：").endswith("· 交易方案被截断，待人工复核")
        assert "⚠️ 交易方案被截断，结论不完整，需人工复核；不可据以入场。" in final
        assert _line(final, "- 允许动作：") == "- 允许动作：观察"
        assert "- ⚠️ 交易方案被截断：以下等级与门禁结果仅供人工复核，不构成可执行结论" in final
        # 执行质检里也有一行“- Buy Level：0”，这里认执行等级区块自己那句。
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert _extract_decision_keyword(final, has_position=False) == "HOLD"

    def test_unknown_position_gets_the_reference_wording(self):
        node = create_risk_manager(_SingleChunkLLM(), _Memory())
        state = _risk_manager_state(_plan(4, marked=True), current_position=None)
        final = asyncio.run(node(state))["final_trade_decision"]
        assert "- 系统动作：WAIT/等待人工复核" in final
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert "条件候选" not in final

    def test_untruncated_plan_carries_no_truncation_wording(self):
        node = create_risk_manager(_SingleChunkLLM(), _Memory())
        final = asyncio.run(node(_risk_manager_state(_plan(5, marked=False))))["final_trade_decision"]
        assert "交易方案被截断" not in final
        assert TRUNCATED_PLAN_BLOCKER not in final
        assert "参考等级" not in final


class TestNoticeSurvivesTheNodePath:
    """标注要穿过节点里的清洗才能到执行质检——这里锁住它不会被洗掉。"""

    def test_closed_tagged_json_is_stripped_but_the_notice_stays(self):
        plan = "正文\n<!-- RISK_JUDGE: {\"verdict\":\"pass\"} -->" + TRUNCATED_NOTICE
        cleaned = strip_tagged_json(plan, "RISK_JUDGE")
        assert "RISK_JUDGE" not in cleaned
        # The stripper also eats the newlines in front of the notice; the notice's
        # text itself survives and must still be recognised.
        assert cleaned.endswith(TRUNCATED_NOTICE.strip())
        assert not cleaned.endswith(TRUNCATED_NOTICE)
        assert TRUNCATED_PLAN_BLOCKER in _check(trader_plan=cleaned, final_decision=RM_BODY)["do_not_trade_if"]

    def test_notice_inside_an_unclosed_comment_still_reaches_the_quality_check(self):
        plan = "正文\n<!-- VERDICT: {\"direction\": 看多" + TRUNCATED_NOTICE
        cleaned = strip_tagged_json(plan, "VERDICT")
        assert cleaned == plan.strip()
        assert TRUNCATED_PLAN_BLOCKER in _check(trader_plan=cleaned, final_decision=RM_BODY)["do_not_trade_if"]

    def test_short_selling_stream_filter_passes_the_notice_through(self):
        stream_filter = ShortSellingStreamFilter()
        plan = _plan(4, marked=True)
        pieces = [plan[i : i + 7] for i in range(0, len(plan), 7)]
        out = "".join(stream_filter.feed(piece) for piece in pieces)
        assert not out.endswith(TRUNCATED_NOTICE)  # the tail is held back until finalize
        out += stream_filter.finalize()
        assert out.endswith(TRUNCATED_NOTICE)



class TestRealStreamToFinalDecision:
    """真实的模型客户端（HTTP 是假的）→ 真实的交易员节点 → 真实的风控经理节点：标注从流里走到最终决策。"""

    PLAN = "最终交易决策：BUY\n入场区间：10.00-10.50\n止损价：9.20\n仓位：不超过 20%\n不交易情形：若放量跌破 9.50 元则放弃"

    @staticmethod
    def _sse(text: str, finish_reason: str) -> str:
        def event(delta, finish=None):
            chunk = {
                "id": "chatcmpl-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "glm-5.4",
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

        body = event({"role": "assistant", "content": ""})
        body += "".join(event({"content": text[i : i + 5]}) for i in range(0, len(text), 5))
        return body + event({}, finish_reason) + "data: [DONE]\n\n"

    @classmethod
    def _llm(cls, text: str, finish_reason: str):
        body = cls._sse(text, finish_reason)

        def handler(request):
            return httpx.Response(200, request=request, headers={"content-type": "text/event-stream"}, content=body)

        transport = httpx.MockTransport(handler)
        return openai_client.UnifiedChatOpenAI(
            model="glm-5.4",
            temperature=0,
            max_retries=0,
            timeout=300.0,
            base_url="https://example.invalid/v1",
            api_key="offline-test-key",
            http_async_client=httpx.AsyncClient(transport=transport),
            http_client=httpx.Client(transport=transport),
        )

    def _final(self, trader_text: str, trader_finish: str, current_position: int | None = 0) -> dict:
        state = _risk_manager_state("", current_position)
        trader = create_trader(self._llm(trader_text, trader_finish), _Memory())
        risk = create_risk_manager(_SingleChunkLLM(), _Memory())

        async def go():
            out = dict(state)
            out.update(await trader(out))
            out.update(await risk(out))
            return out

        return asyncio.run(go())

    def test_cut_stream_ends_in_waiting_for_human_review(self):
        result = self._final(self.PLAN[: len(self.PLAN) // 2], "length")
        assert result["trader_investment_plan"].endswith(TRUNCATED_NOTICE)
        blockers = result["metadata"]["trade_quality_check"]["do_not_trade_if"]
        assert TRUNCATED_PLAN_BLOCKER in blockers
        final = result["final_trade_decision"]
        assert "- 系统动作：WAIT/等待人工复核" in final
        assert _line(final, "- 报告等级：").endswith("· 交易方案被截断，待人工复核")
        assert _line(final, "- 允许动作：") == "- 允许动作：观察"
        # 执行质检里也有一行“- Buy Level：0”，这里认执行等级区块自己那句。
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert _extract_decision_keyword(final, has_position=False) == "HOLD"

    def test_cut_stream_for_an_unknown_position_ends_in_waiting_for_human_review(self):
        result = self._final(self.PLAN[: len(self.PLAN) // 2], "length", current_position=None)
        final = result["final_trade_decision"]
        assert "- 系统动作：WAIT/等待人工复核" in final
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert "条件候选" not in final

    def test_complete_stream_is_untouched(self):
        result = self._final(self.PLAN, "stop")
        assert TRUNCATED_NOTICE not in result["trader_investment_plan"]
        assert "交易方案被截断" not in result["final_trade_decision"]



class TestNetworkGuard:
    """The guard has to hold on this machine, proxy or not."""

    # Nothing listens on port 1 of the loopback interface: a guard that fails to
    # stop the call ends in a refused local connection, never in a real one.
    TARGET = ("127.0.0.1", 1)

    def test_socket_connects_are_stopped(self):
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.socket().connect(self.TARGET)
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.socket().connect_ex(self.TARGET)

    def test_name_resolution_and_create_connection_are_stopped(self):
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.getaddrinfo("example.invalid", 443)
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.create_connection(self.TARGET)

    def test_asyncio_connects_are_stopped(self):
        # The path httpx takes behind a proxy: a numeric address, so nothing is
        # resolved, and a non-blocking connect issued by the event loop.
        async def go():
            await asyncio.open_connection(*self.TARGET)

        with pytest.raises(RuntimeError, match="network blocked by test"):
            asyncio.run(go())
