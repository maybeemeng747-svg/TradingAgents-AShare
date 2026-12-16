"""[UPSTREAM-1215-003] stream_gap_flags — tests

流式输出在结束标记之前干净地断开时，正文末尾要有标注。

Covers:
1. 断流一：流正常结束（库不报错）、已经吐出过正文、却一次 finish_reason 都没出现——启用
   范围内的提供方在正文末尾追加中断标注，并打 WARNING。
2. 不标注：流里出现过 finish_reason（正常结束、截断、别的收尾）；有分片但没有吐出任何
   正文（只有推理内容就断开）；地址不在启用范围内——只打 WARNING，正文不动。一个分片都
   没有的响应（空正文、只有 [DONE]）走不到这里：库直接抛异常，分析失败。
3. 启用范围按 base_url 判断：真实流样本证明正常结束一定发 finish_reason 的那两家。
4. 两次真实调用的原始流样本回放：原样回放不标注；掐掉带 finish_reason 的最后一个数据
   分片就标注。
5. 中断标注与截断标注一样：不被当成裁决、门禁失败或数据不足，不改变解析出的信号；带
   它的交易方案降级为等待人工复核；真实的模型客户端 → 交易员 → 风控经理节点串起来，
   标注从流里走到最终决策。
6. 已知边界：库丢弃 delta 为 null 的分片（断流二），它的 finish_reason 也跟着丢；finish_reason
   为空串时库不把它放进 metadata。在启用范围内这两种收尾都落到中断标注上，方案照样降级。
全程离线：真实的 langchain-openai 与 openai 客户端，HTTP 走 httpx.MockTransport。
"""

from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from langchain_core.messages import AIMessageChunk

from tradingagents.agents.managers.risk_manager import create_risk_manager
from tradingagents.agents.trader.trader import create_trader
from tradingagents.agents.utils.trade_setup import (
    TRUNCATED_PLAN_BLOCKER,
    _is_truncated_plan,
    build_trade_quality_check,
)
from tradingagents.graph.signal_processing import SignalProcessor, _extract_decision_keyword
from tradingagents.llm_clients.openai_client import (
    INTERRUPTED_NOTICE,
    TRUNCATED_NOTICE,
    OpenAIClient,
    UnifiedChatOpenAI,
    _flags_interruption,
)

# The two providers whose recorded real streams end with finish_reason: "stop" on the last
# data event. MiMo returned 401, so it has no sample and stays out of scope.
ZHIPU = "https://open.bigmodel.cn/api/coding/paas/v4"
DEEPSEEK = "https://api.deepseek.com/v1"
MIMO = "https://token-plan-cn.xiaomimimo.com/v1"
SAMPLES = (
    Path(__file__).resolve().parents[1]
    / "docs/task_runs/UPSTREAM-1215-003-20261215-190318/live-stream-samples/raw-stream-samples.json"
)

PLAN = "最终交易决策：BUY\n入场区间：10.00-10.50\n止损价：9.20\n仓位：不超过 20%\n不交易情形：若放量跌破 9.50 元则放弃"
# Cut-off decision texts for the parser: a bullish one that runs out of words, a conditional one
# that runs out of words, and a short one that says there is not enough data.
DECISIONS = (
    "## 最终交易决策\n\n**研究方向**: 看多\n\n**目标价**: 160\n\n**理由**: 基本面稳健，技术面突破，资金持续流入，预计",
    "## 最终交易决策\n\n**研究方向**: 中性\n\n- 系统动作: 等待触发\n\n**触发价**: 11.50\n\n**说明**: 量能不足，需要等待放量确认后再",
    "## 最终交易决策\n\n**研究方向**: 中性\n\n**数据不足，无法判断",
)


class _NoModel:
    """The signal parser must get through these texts without asking a model."""

    def invoke(self, *args, **kwargs):
        raise RuntimeError("the parser must not call a model for these texts")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """The real client and nodes must never reach the network: fail loudly instead of hanging.

    socket-level too: with this machine's proxy variables httpx connects through asyncio's
    non-blocking socket.connect, which never goes through getaddrinfo or create_connection.
    """

    def _boom(*args, **kwargs):
        raise RuntimeError("network blocked by test")

    monkeypatch.setattr(socket, "getaddrinfo", _boom)
    monkeypatch.setattr(socket.socket, "connect", _boom)
    monkeypatch.setattr(socket.socket, "connect_ex", _boom)
    monkeypatch.setattr(
        "tradingagents.agents.managers.risk_manager.get_realtime_quotes",
        MagicMock(invoke=MagicMock(side_effect=_boom)),
    )


@pytest.fixture(autouse=True)
def _isolated_delta_log(tmp_path, monkeypatch):
    """The real risk-manager node records its conclusion in the C-005 delta log under the package
    tree, the same files the live service reads to detect a flipped conclusion. Test conclusions
    must stay out of them. (The suite-wide isolation is UPSTREAM-1215-006.)"""

    monkeypatch.setattr(
        "tradingagents.agents.utils.delta_check.DELTA_LOG_DIR", str(tmp_path / "delta_log")
    )


def _event(delta, finish_reason=None, model="glm-5.3-flash") -> str:
    chunk = {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }
    return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"


def _answer(*deltas: dict, finish_reason=None, done: bool = True) -> str:
    """A streamed answer; done=False drops the [DONE] terminator, the way a dropped connection does."""
    body = "".join(_event(delta) for delta in deltas)
    if finish_reason is not None:
        body += _event({}, finish_reason)
    return body + ("data: [DONE]\n\n" if done else "")


TEXT = ({"role": "assistant", "content": "前半段"}, {"content": "后半段"})
CUT_OFF = _answer(*TEXT, done=False)


def _llm(body: str, base_url: str = ZHIPU, model: str = "glm-5.3-flash") -> UnifiedChatOpenAI:
    """The real client with the production parameters, answering from a fake transport."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, request=request, headers={"content-type": "text/event-stream"}, content=body)

    kwargs = dict(model=model, max_retries=0, timeout=300.0, base_url=base_url, api_key="offline-test-key")
    if not UnifiedChatOpenAI._is_reasoning_model(model):  # the one rule get_llm applies to the parameters
        kwargs["temperature"] = 0
    return UnifiedChatOpenAI(
        **kwargs,
        http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _collect(agen) -> list:
    async def run():
        return [chunk async for chunk in agen]

    return asyncio.run(run())


def _text(chunks: list) -> str:
    return "".join(chunk.content for chunk in chunks)


class TestCutOffStreamIsFlagged:
    def test_clean_close_without_finish_reason_appends_the_notice(self):
        # No [DONE], no finish_reason, no exception: the library simply ends the stream.
        chunks = _collect(_llm(CUT_OFF).astream("x"))

        assert _text(chunks) == "前半段后半段" + INTERRUPTED_NOTICE
        assert isinstance(chunks[-1], AIMessageChunk)
        assert chunks[-1].content == INTERRUPTED_NOTICE
        # Like the truncation notice, it carries the last chunk's metadata rather than none.
        assert chunks[-1].response_metadata.get("model_provider") == "openai"
        assert TRUNCATED_NOTICE not in _text(chunks)

    def test_warning_is_logged(self, caplog):
        _collect(_llm(CUT_OFF).astream("x"))

        records = [record for record in caplog.records if "[LLM Interruption]" in record.getMessage()]
        assert [record.levelname for record in records] == ["WARNING"]
        assert "已在正文末尾标注" in caplog.text
        assert "glm-5.3-flash" in caplog.text and ZHIPU in caplog.text

    def test_done_marker_without_finish_reason_is_flagged_too(self):
        # What matters is that no finish_reason was ever seen, not whether [DONE] arrived.
        chunks = _collect(_llm(_answer(*TEXT, done=True)).astream("x"))

        assert _text(chunks) == "前半段后半段" + INTERRUPTED_NOTICE

    @pytest.mark.parametrize("finish_reason", ["stop", "content_filter", "tool_calls"])
    @pytest.mark.parametrize("done", [True, False])
    def test_finish_reason_seen_is_not_flagged(self, caplog, finish_reason, done):
        chunks = _collect(_llm(_answer(*TEXT, finish_reason=finish_reason, done=done)).astream("x"))

        assert _text(chunks) == "前半段后半段"
        assert "[LLM Interruption]" not in caplog.text

    def test_truncated_answer_keeps_the_truncation_notice_only(self):
        chunks = _collect(_llm(_answer(*TEXT, finish_reason="length")).astream("x"))

        assert _text(chunks) == "前半段后半段" + TRUNCATED_NOTICE
        assert INTERRUPTED_NOTICE not in _text(chunks)

    def test_deepseek_endpoint_is_flagged_too(self):
        chunks = _collect(_llm(CUT_OFF, base_url=DEEPSEEK, model="deepseek-flash").astream("x"))

        assert _text(chunks) == "前半段后半段" + INTERRUPTED_NOTICE

    @pytest.mark.filterwarnings("ignore:Pydantic serializer warnings.*")  # blocks in a str field
    def test_text_sent_as_content_blocks_counts_as_text(self):
        # Some OpenAI-compatible servers stream the text as an array of content blocks.
        def block(text):
            return [{"type": "text", "text": text}]

        body = _answer({"role": "assistant", "content": block("前半段")}, {"content": block("后半段")}, done=False)

        chunks = _collect(_llm(body).astream("x"))

        assert [chunk.content for chunk in chunks[1:2]] == [block("后半段")]
        assert chunks[-1].content == INTERRUPTED_NOTICE


class TestNothingWritten:
    def test_reasoning_only_answer_stays_empty(self, caplog):
        # The model wrote reasoning but no text before the connection dropped: a notice-only
        # body would be read downstream as a real report, so nothing is appended.
        body = _answer({"role": "assistant", "reasoning_content": "想了很久，还没开始写"}, done=False)

        chunks = _collect(_llm(body).astream("x"))

        assert _text(chunks) == ""
        records = [record for record in caplog.records if "[LLM Interruption]" in record.getMessage()]
        assert [record.levelname for record in records] == ["WARNING"]
        assert "正文为空" in caplog.text

    @pytest.mark.parametrize("body", ["", "data: [DONE]\n\n", "\n\n"], ids=["empty", "done-only", "blank-lines"])
    def test_response_without_any_generation_fails_loudly(self, caplog, body):
        # A response that carried no generation at all never reaches the interruption branch:
        # the library refuses it and the analysis fails. That is the wanted outcome — an empty
        # answer must not pass for a report — so it is pinned here rather than patched around.
        # A connection that fails before the first chunk fails the same way after one retry
        # (tests/test_upstream_1208_003_llm_resilience.py).
        with pytest.raises(ValueError, match="No generation chunks were returned"):
            _collect(_llm(body).astream("x"))

        assert "[LLM Interruption]" not in caplog.text


class TestScope:
    """The spellings marked False below (userinfo, port, http, bare query string, trailing dot) are a
    recorded boundary of UPSTREAM-1215-003: such an address is only warned about, never flagged."""

    @pytest.mark.parametrize(
        "base_url, flagged",
        [
            (ZHIPU, True),
            (ZHIPU + "/", True),
            ("https://open.bigmodel.cn/api/coding/paas/v4/", True),
            ("https://API.DEEPSEEK.COM", True),
            ("https://api.deepseek.com/v1", True),
            ("https://api.deepseek.com/v1/", True),
            (" https://api.deepseek.com/v1 ", True),
            ("https://api.deepseek.com.evil.invalid/v1", False),
            ("https://user@api.deepseek.com/v1", False),
            ("https://api.deepseek.com:443/v1", False),
            ("http://api.deepseek.com/v1", False),
            ("https://api.deepseek.com?x=1", False),
            ("https://api.deepseek.com./v1", False),
            ("https://open.bigmodel.cn/api/paas/v4", False),
            ("https://open.bigmodel.cn/api/coding", False),
            (MIMO, False),
            ("https://example.invalid/v1", False),
            ("", False),
            (None, False),
            (123, False),
        ],
        ids=[
            "zhipu", "zhipu-slash", "zhipu-slash-2", "deepseek-upper", "deepseek-v1", "deepseek-v1-slash",
            "deepseek-padded", "deepseek-lookalike", "deepseek-userinfo", "deepseek-port", "deepseek-http",
            "deepseek-bare-query", "deepseek-trailing-dot", "zhipu-general-endpoint", "zhipu-prefix-only", "mimo",
            "other", "empty", "none", "not-a-string",
        ],
    )
    def test_scope_is_decided_by_base_url(self, base_url, flagged):
        assert _flags_interruption(base_url) is flagged

    def test_out_of_scope_address_is_not_flagged(self, caplog):
        chunks = _collect(_llm(CUT_OFF, base_url=MIMO, model="mimo-v2.5").astream("x"))

        assert _text(chunks) == "前半段后半段"
        assert "[LLM Interruption]" in caplog.text
        assert "不在启用范围" in caplog.text

    def test_scope_follows_the_base_url_not_the_model_name(self):
        zhipu_model_elsewhere = _collect(_llm(CUT_OFF, base_url=MIMO, model="glm-5.3-flash").astream("x"))
        other_model_at_zhipu = _collect(_llm(CUT_OFF, base_url=ZHIPU, model="some-other-model").astream("x"))

        assert INTERRUPTED_NOTICE not in _text(zhipu_model_elsewhere)
        assert _text(other_model_at_zhipu).endswith(INTERRUPTED_NOTICE)

    @pytest.mark.parametrize("base_url, model", [(ZHIPU, "glm-5.3-flash"), (DEEPSEEK, "deepseek-flash")])
    def test_the_test_double_is_built_like_the_production_client(self, base_url, model):
        production = OpenAIClient(
            model=model, base_url=base_url, provider="openai", api_key="offline-test-key"
        ).get_llm()

        for attr in ("model_name", "temperature", "max_retries", "request_timeout", "openai_api_base"):
            assert getattr(production, attr) == getattr(_llm("", base_url, model), attr), attr


def _samples() -> dict[str, dict]:
    """The recorded real streams by label. Values in them are shape descriptors, not text."""
    data = json.loads(SAMPLES.read_text(encoding="utf-8"))
    return {sample["label"]: sample for sample in data if sample.get("http_status") == 200}


def _placeholder(value):
    """'str(len=N)' becomes a placeholder of the same length, so the replay keeps the shape."""
    if isinstance(value, str) and value.startswith("str(len=") and value.endswith(")"):
        return "字" * int(value[len("str(len="):-1])
    return value


def _replayed(sample: dict, *, cut: bool = False) -> str:
    events = [event for event in sample["events"] if "done_marker" not in event]
    done = any(event.get("done_marker") for event in sample["events"])
    if cut:
        # Drop the last data event — the one carrying finish_reason — and the terminator.
        events, done = events[:-1], False
    body = ""
    for event in events:
        chunk = {
            "id": "chatcmpl-replay",
            "object": event["object"],
            "created": 1,
            "model": sample["model"],
            "choices": [
                {
                    "index": 0,
                    "delta": {key: _placeholder(value) for key, value in event["delta"].items()},
                    "finish_reason": event["finish_reason"],
                }
            ],
        }
        if "usage" in event:
            chunk["usage"] = event["usage"]
        body += f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
    return body + ("data: [DONE]\n\n" if done else "")


class TestRealSamples:
    def test_the_samples_are_what_the_scope_rests_on(self):
        samples = _samples()

        assert set(samples) == {"zhipu-coding", "deepseek"}
        for sample in samples.values():
            assert sample["finish_reasons_seen"] == ["stop"]
            assert sample["delta_none_events"] == 0
            data_events = [event for event in sample["events"] if "done_marker" not in event]
            assert data_events[-1]["finish_reason"] == "stop"
            assert sample["events"][-1] == {"done_marker": True}

    @pytest.mark.parametrize("label", ["zhipu-coding", "deepseek"])
    def test_replayed_sample_ends_without_a_notice(self, label):
        sample = _samples()[label]

        chunks = _collect(_llm(_replayed(sample), base_url=sample["base_url"], model=sample["model"]).astream("x"))

        assert _text(chunks) == "字" * len(sample["content"])
        assert INTERRUPTED_NOTICE not in _text(chunks)
        assert TRUNCATED_NOTICE not in _text(chunks)

    @pytest.mark.parametrize("label", ["zhipu-coding", "deepseek"])
    def test_sample_cut_before_its_last_data_event_is_flagged(self, label):
        sample = _samples()[label]

        chunks = _collect(
            _llm(_replayed(sample, cut=True), base_url=sample["base_url"], model=sample["model"]).astream("x")
        )

        assert _text(chunks) == "字" * len(sample["content"]) + INTERRUPTED_NOTICE


class TestNoticeIsInert:
    def test_notice_does_not_read_as_a_verdict_or_a_gate_failure(self):
        from api.services.report_service import _extract_confidence_regex, _extract_verdict
        from tradingagents.agents.utils.agent_states import extract_verdict
        from tradingagents.graph.signal_processing import _has_gate_failure, _is_data_insufficient

        assert "输出中断" in INTERRUPTED_NOTICE
        assert INTERRUPTED_NOTICE != TRUNCATED_NOTICE
        body = "## 市场分析\n\n趋势向上，量能配合。"
        assert extract_verdict(body + INTERRUPTED_NOTICE) == extract_verdict(body)
        assert _is_data_insufficient(INTERRUPTED_NOTICE) is False
        assert _has_gate_failure(INTERRUPTED_NOTICE) is False
        assert _extract_verdict(INTERRUPTED_NOTICE) is None
        assert _extract_confidence_regex(INTERRUPTED_NOTICE) is None
        assert not set("{}[]<>") & set(INTERRUPTED_NOTICE)
        for has_position in (False, True, None):
            assert _extract_decision_keyword(INTERRUPTED_NOTICE.strip(), has_position=has_position) in {"HOLD", "UNKNOWN"}

    @pytest.mark.parametrize("has_position", [False, True])
    @pytest.mark.parametrize("decision", DECISIONS)
    def test_notice_does_not_change_the_parsed_signal(self, decision, has_position):
        """A cut-off decision parses to the same signal with and without the notice."""

        parser = SignalProcessor(_NoModel())

        parsed = parser.process_signal(decision, has_position=has_position)
        flagged = parser.process_signal(decision + INTERRUPTED_NOTICE, has_position=has_position)

        assert isinstance(parsed, str) and parsed
        assert flagged == parsed

    def test_the_parser_does_not_answer_the_same_for_every_text(self):
        """The comparison above would prove nothing if the parser gave one signal for all of them."""

        parser = SignalProcessor(_NoModel())

        answers = {
            parser.process_signal(decision, has_position=has_position)
            for decision in DECISIONS
            for has_position in (False, True)
        }
        assert len(answers) > 1


class TestPlanIsDowngraded:
    @pytest.mark.parametrize(
        "text, truncated",
        [
            ("方案正文" + INTERRUPTED_NOTICE, True),
            ("方案正文" + TRUNCATED_NOTICE, True),
            ("正文\n<!-- RISK_JUDGE: {\"verdict\":\"pass\"} -->" + INTERRUPTED_NOTICE, True),
            # The same text after a cleaner ate the newlines in front of the notice.
            ("正文\n<!-- RISK_JUDGE: {\"verdict\":\"pass\"} -->" + INTERRUPTED_NOTICE.strip(), True),
            ("方案正文", False),
            ("连接中断了，输出不完整。", False),
            ("【输出中断】", False),  # the heading alone is not the notice
        ],
    )
    def test_both_notices_make_an_incomplete_plan(self, text, truncated):
        assert _is_truncated_plan(text) is truncated

    def test_quality_check_blocks_an_interrupted_plan(self):
        for kwargs in (
            {"investment_plan": "方案" + INTERRUPTED_NOTICE},
            {"trader_plan": "最终交易决策：BUY" + INTERRUPTED_NOTICE},
            {"final_decision": "同意" + INTERRUPTED_NOTICE},
        ):
            check = build_trade_quality_check(user_context={"current_position": 0}, **kwargs)
            assert check["do_not_trade_if"][0] == TRUNCATED_PLAN_BLOCKER, kwargs
            assert check["action"] == "等待人工复核", kwargs


def _line(text: str, prefix: str) -> str:
    return [line for line in text.splitlines() if line.startswith(prefix)][0]


class _Memory:
    def get_memories(self, *args, **kwargs):
        return []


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


def _risk_manager_state(current_position: int | None = 0) -> dict:
    """current_position=None is the state of a scheduled analysis: no position info at all."""
    return {
        "company_of_interest": "002837.SZ",
        "trade_date": "2026-08-04",
        "market_report": "技术面报告",
        "sentiment_report": "情绪面报告",
        "news_report": "新闻报告",
        "fundamentals_report": "基本面报告",
        "investment_plan": "方案",
        "trader_investment_plan": "",
        "user_context": {} if current_position is None else {"current_position": current_position},
        "risk_feedback_state": {"retry_count": 0, "max_retries": 1},
        "risk_debate_state": _debate_state(),
        "investment_debate_state": _debate_state(),
    }


def _trader_sse(text: str, *, finish_reason=None, done: bool) -> str:
    pieces = [text[i : i + 5] for i in range(0, len(text), 5)]
    return _answer({"role": "assistant", "content": ""}, *({"content": piece} for piece in pieces),
                   finish_reason=finish_reason, done=done)


class TestRealStreamToFinalDecision:
    """真实的模型客户端（HTTP 是假的）→ 真实的交易员节点 → 真实的风控经理节点：标注从流里走到最终决策。"""

    def _final(self, trader_body: str, current_position: int | None = 0) -> dict:
        state = _risk_manager_state(current_position)
        trader = create_trader(_llm(trader_body, base_url=ZHIPU, model="glm-5.4"), _Memory())
        risk = create_risk_manager(_SingleChunkLLM(), _Memory())

        async def go():
            out = dict(state)
            out.update(await trader(out))
            out.update(await risk(out))
            return out

        return asyncio.run(go())

    def test_cut_stream_ends_in_waiting_for_human_review(self, tmp_path):
        half = PLAN[: len(PLAN) // 2]
        result = self._final(_trader_sse(half, done=False))

        assert result["trader_investment_plan"].endswith(INTERRUPTED_NOTICE)
        # The node did record its conclusion — in this test's own delta log, not next to the real ones.
        assert (tmp_path / "delta_log" / "002837.SZ.json").exists()
        blockers = result["metadata"]["trade_quality_check"]["do_not_trade_if"]
        assert TRUNCATED_PLAN_BLOCKER in blockers
        final = result["final_trade_decision"]
        assert "- 系统动作：WAIT/等待人工复核" in final
        assert _line(final, "- 报告等级：").endswith("· 交易方案被截断，待人工复核")
        assert _line(final, "- 允许动作：") == "- 允许动作：观察"
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert "条件候选" not in final
        assert _extract_decision_keyword(final, has_position=False) == "HOLD"

    def test_cut_stream_for_an_unknown_position_ends_in_waiting_for_human_review(self):
        result = self._final(_trader_sse(PLAN[: len(PLAN) // 2], done=False), current_position=None)
        final = result["final_trade_decision"]

        assert "- 系统动作：WAIT/等待人工复核" in final
        assert "- Buy Level：当前动作 WAIT/等待人工复核 | 参考等级：" in final
        assert "条件候选" not in final

    def _assert_not_downgraded_by_this_rule(self, result: dict) -> None:
        assert INTERRUPTED_NOTICE not in result["trader_investment_plan"]
        assert TRUNCATED_PLAN_BLOCKER not in result["metadata"]["trade_quality_check"]["do_not_trade_if"]
        # The state carries no quotes, so other rules may still hold the action back; this one must not.
        assert "- 系统动作：WAIT/等待人工复核" not in result["final_trade_decision"]

    def test_complete_stream_is_untouched(self):
        self._assert_not_downgraded_by_this_rule(self._final(_trader_sse(PLAN, finish_reason="stop", done=True)))

    def test_out_of_scope_cut_stream_is_not_downgraded(self):
        # Nothing marks the plan, so nothing can downgrade it: that is why the scope is
        # limited to providers with a sample, and why the card asks for a sample first.
        half = PLAN[: len(PLAN) // 2]
        state = _risk_manager_state(0)
        trader = create_trader(_llm(_trader_sse(half, done=False), base_url=MIMO), _Memory())
        risk = create_risk_manager(_SingleChunkLLM(), _Memory())

        async def go():
            out = dict(state)
            out.update(await trader(out))
            out.update(await risk(out))
            return out

        self._assert_not_downgraded_by_this_rule(asyncio.run(go()))


class TestKnownBoundaries:
    """库不让这段代码看见的两种收尾。用例钉住现状：库哪天变了，它们会变红。

    断流二：delta 为 null 的收尾分片被库整片丢弃，它带的 finish_reason 也跟着丢。
    UPSTREAM-1215-002 的复审员曾报告 finish_reason 被保留；在这个环境里实测不是。
    空串：finish_reason 为空串时库不把它放进 metadata，与没出现分不开。
    两种收尾在启用范围内都会落到中断标注上；样本里的两家都以 stop 收尾，碰不到。
    """

    def test_delta_null_final_chunk_falls_back_to_the_interruption_notice(self):
        body = _event({"role": "assistant", "content": "前半段"}) + _event(None, "length") + "data: [DONE]\n\n"

        chunks = _collect(_llm(body).astream("x"))

        assert _text(chunks) == "前半段" + INTERRUPTED_NOTICE
        assert TRUNCATED_NOTICE not in _text(chunks)
        # The plan is still incomplete as far as the quality check is concerned.
        assert _is_truncated_plan(_text(chunks)) is True

    def test_empty_string_finish_reason_is_not_surfaced_by_the_library(self):
        chunks = _collect(_llm(_answer(*TEXT, finish_reason="")).astream("x"))

        # The mechanism: no chunk carries the empty value, so nothing says how the answer ended.
        assert all(chunk.response_metadata.get("finish_reason") != "" for chunk in chunks)
        assert _text(chunks) == "前半段后半段" + INTERRUPTED_NOTICE


class TestNetworkGuard:
    """The guard has to hold on this machine, proxy or not."""

    TARGET = ("127.0.0.1", 1)

    def test_connect_is_stopped(self):
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.socket().connect(self.TARGET)
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.socket().connect_ex(self.TARGET)

    def test_name_resolution_and_create_connection_are_stopped(self):
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.getaddrinfo("example.invalid", 443)
        with pytest.raises(RuntimeError, match="network blocked by test"):
            socket.create_connection(self.TARGET)
