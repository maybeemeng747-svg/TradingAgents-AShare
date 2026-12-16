"""
[UPSTREAM-1208-003] llm_resilience — model call resilience.

Covers: truncation flagging (invoke / ainvoke / astream), astream retry before
the first chunk, the retry classification aligned with the OpenAI SDK, and the
TA_MAX_CONCURRENCY environment variable. Everything runs offline against fakes.
"""

import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, call, patch

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage, AIMessageChunk

import tradingagents.llm_clients.openai_client as oc
import tradingagents.llm_clients.rate_limiter as rl
from tradingagents.llm_clients.openai_client import OpenAIClient, UnifiedChatOpenAI

CHAT_OPENAI_TARGET = "tradingagents.llm_clients.rate_limiter.ChatOpenAI"
REQUEST = httpx.Request("POST", "https://example.invalid/v1/chat/completions")


def _status_error(status_code: int, message: str = "") -> Exception:
    err = Exception(message or f"Error code: {status_code}")
    err.status_code = status_code
    return err


def _chunk(content: str, **metadata) -> AIMessageChunk:
    return AIMessageChunk(content=content, response_metadata=dict(metadata))


def _truncated_stream() -> list:
    """What the library yields for a streamed answer cut off at the length limit."""
    return [
        _chunk("前半段", model_name="glm-5.4"),
        _chunk("后半段", model_name="glm-5.4", finish_reason="length"),
        _chunk("", chunk_position="last"),
    ]


def _complete_stream() -> list:
    return [
        _chunk("前半段", model_name="glm-5.4"),
        _chunk("后半段", model_name="glm-5.4", finish_reason="stop"),
        _chunk("", chunk_position="last"),
    ]


class _FakeAstream:
    """Stands in for ChatOpenAI.astream: each call takes the next scripted outcome.

    An outcome is an exception (raised before any chunk) or a list whose items
    are chunks to yield or an exception to raise at that point in the stream.
    After 50 calls it raises on its own, so a retry loop that never ends fails
    the test instead of hanging it.
    """

    MAX_CALLS = 50

    def __init__(self, *outcomes):
        self.outcomes = outcomes
        self.calls = 0
        self.seen = []

    def __call__(self, _llm, input, config=None, **kwargs):
        if self.calls >= self.MAX_CALLS:
            raise RuntimeError("retry loop did not terminate")
        self.calls += 1
        self.seen.append((input, config, kwargs))
        outcome = self.outcomes[min(self.calls, len(self.outcomes)) - 1]
        return self._run(outcome)

    @staticmethod
    async def _run(outcome):
        if isinstance(outcome, BaseException):
            raise outcome
        for item in outcome:
            if isinstance(item, BaseException):
                raise item
            yield item


def _collect(agen) -> list:
    async def run():
        return [chunk async for chunk in agen]

    return asyncio.run(run())


def _llm() -> UnifiedChatOpenAI:
    return UnifiedChatOpenAI(
        model="glm-5.4", api_key="offline-test-key", base_url="https://example.invalid/v1"
    )


_RESET = (("_thread_semaphore", None), ("_async_semaphore", None), ("_max_concurrent", None))


@pytest.fixture(autouse=True)
def _reset_module_state(monkeypatch):
    monkeypatch.delenv("TA_MAX_CONCURRENCY", raising=False)
    for name, value in _RESET:
        setattr(rl, name, value)
    yield
    for name, value in _RESET:
        setattr(rl, name, value)


# ── Truncation: invoke / ainvoke ──

class TestTruncationNonStreaming:
    def test_invoke_flags_truncated_answer_in_content(self, caplog):
        message = AIMessage(content="前半段", response_metadata={"finish_reason": "length"})
        with patch.object(oc, "invoke_with_retry", return_value=message), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            result = _llm().invoke("x")

        assert result.content == "前半段" + oc.TRUNCATED_NOTICE
        assert "[LLM Truncation]" in caplog.text
        assert "finish_reason=length" in caplog.text

    def test_ainvoke_flags_truncated_answer_in_content(self):
        message = AIMessage(content="前半段", response_metadata={"finish_reason": "length"})
        with patch.object(oc, "ainvoke_with_retry", new=AsyncMock(return_value=message)):
            result = asyncio.run(_llm().ainvoke("x"))

        assert result.content == "前半段" + oc.TRUNCATED_NOTICE

    @pytest.mark.parametrize("finish_reason", ["stop", "tool_calls", "content_filter", None])
    def test_invoke_leaves_other_answers_untouched(self, caplog, finish_reason):
        message = AIMessage(content="完整", response_metadata={"finish_reason": finish_reason})
        with patch.object(oc, "invoke_with_retry", return_value=message), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            result = _llm().invoke("x")

        assert result.content == "完整"
        assert "[LLM Truncation]" not in caplog.text

    def test_invoke_tolerates_result_without_metadata(self):
        result = MagicMock()
        with patch.object(oc, "invoke_with_retry", return_value=result):
            assert _llm().invoke("x") is result

    @pytest.mark.parametrize("finish_reason", ["length", "LENGTH", " length ", "max_tokens", "token_limit"])
    def test_truncation_finish_reason_spellings(self, finish_reason):
        assert oc._is_truncated(finish_reason) is True

    @pytest.mark.parametrize("finish_reason", ["stop", "tool_calls", "sensitive", "", None, 7, ["length"]])
    def test_other_finish_reasons_are_not_truncation(self, finish_reason):
        assert oc._is_truncated(finish_reason) is False


# ── Truncation: astream ──

class TestTruncationStreaming:
    def test_astream_appends_notice_to_truncated_answer(self, caplog):
        fake = _FakeAstream(_truncated_stream())
        with patch.object(rl.ChatOpenAI, "astream", fake), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            chunks = _collect(_llm().astream("x"))

        assert [chunk.content for chunk in chunks] == ["前半段", "后半段", "", oc.TRUNCATED_NOTICE]
        # Agents concatenate chunk content into the report text.
        assert "".join(chunk.content for chunk in chunks).endswith(oc.TRUNCATED_NOTICE)
        assert "[LLM Truncation]" in caplog.text

    def test_astream_notice_chunk_keeps_model_metadata(self):
        fake = _FakeAstream(_truncated_stream())
        with patch.object(rl.ChatOpenAI, "astream", fake):
            chunks = _collect(_llm().astream("x"))

        # Agents read the actual model name off the last chunk.
        assert chunks[-1].response_metadata["model_name"] == "glm-5.4"

    def test_astream_leaves_complete_answer_unchanged(self, caplog):
        fake = _FakeAstream(_complete_stream())
        with patch.object(rl.ChatOpenAI, "astream", fake), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            chunks = _collect(_llm().astream("x"))

        assert [chunk.content for chunk in chunks] == ["前半段", "后半段", ""]
        assert "[LLM Truncation]" not in caplog.text

    def test_astream_copes_with_chunks_without_metadata(self):
        fake = _FakeAstream(
            [MagicMock(content="前半段"), _chunk("", finish_reason="length")]
        )
        with patch.object(rl.ChatOpenAI, "astream", fake):
            chunks = _collect(_llm().astream("x"))

        assert chunks[-1].content == oc.TRUNCATED_NOTICE


# ── Truncation: an answer that wrote nothing stays empty ──

def _stub_pool() -> dict:
    return {
        "stock_data": "close,volume\n100,1000",
        "indicators": {
            key: "50"
            for key in (
                "close_50_sma", "close_200_sma", "close_10_ema", "rsi", "macd",
                "boll", "boll_ub", "boll_lb", "atr", "vwma",
            )
        },
        "_data_window": "14天",
        "_horizon": "short",
    }


def _analyst_state() -> dict:
    return {
        "trade_date": "2026-03-12",
        "company_of_interest": "600519",
        "horizon": "short",
        "user_intent": {
            "raw_query": "test",
            "ticker": "600519",
            "horizons": ["short", "medium"],
            "focus_areas": [],
            "specific_questions": [],
        },
    }


class TestTruncatedEmptyAnswer:
    """A model that spent its whole output budget on reasoning writes no text.

    The notice must not turn that into a body of its own: downstream reads any
    non-empty report as a real one (the research manager counts it as a neutral vote).
    """

    def test_invoke_keeps_an_empty_answer_empty(self, caplog):
        message = AIMessage(content="", response_metadata={"finish_reason": "length"})
        with patch.object(oc, "invoke_with_retry", return_value=message), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            result = _llm().invoke("x")

        assert result.content == ""
        assert "[LLM Truncation]" in caplog.text
        assert "未在正文标注" in caplog.text

    def test_astream_appends_no_notice_when_nothing_was_written(self, caplog):
        fake = _FakeAstream([_chunk("", finish_reason="length"), _chunk("", chunk_position="last")])
        with patch.object(rl.ChatOpenAI, "astream", fake), caplog.at_level(
            logging.WARNING, logger="tradingagents.llm_clients"
        ):
            chunks = _collect(_llm().astream("x"))

        assert [chunk.content for chunk in chunks] == ["", ""]
        assert "未在正文标注" in caplog.text

    def test_real_library_thinking_only_answer_stays_empty(self, caplog):
        provider = _FakeProvider(first_status=None, thinking_only=True)
        with caplog.at_level(logging.WARNING, logger="tradingagents.llm_clients"):
            chunks = _collect(provider.llm().astream("x"))

        assert [chunk.content for chunk in chunks if chunk.content] == []
        assert "[LLM Truncation]" in caplog.text

    def test_truncated_empty_report_is_not_a_vote_for_the_research_manager(self):
        from tradingagents.agents.analysts.market_analyst import create_market_analyst
        from tradingagents.agents.managers.research_manager import _build_consensus_block
        from tradingagents.graph.data_collector import DataCollector

        provider = _FakeProvider(first_status=None, thinking_only=True)
        collector = DataCollector()
        collector._cache["600519_2026-03-12"] = _stub_pool()
        node = create_market_analyst(provider.llm(), collector)

        report = asyncio.run(node(_analyst_state()))["market_report"]
        assert report == ""

        # [UPSTREAM-1215-001] Six other reports: three bullish, two bearish, one neutral. That is a
        # consensus. One more neutral vote — which is what a notice left in the empty report would
        # be — makes it three against two and the consensus disappears. So the equality below only
        # holds while the empty report is skipped.
        bull = '<!-- VERDICT: {"direction": "偏多", "reason": "测试"} -->\n正文'
        bear = '<!-- VERDICT: {"direction": "偏空", "reason": "测试"} -->\n正文'
        others = {
            "sentiment_report": bull,
            "news_report": bull,
            "smart_money_report": bull,
            "volume_price_report": bear,
            "game_theory_report": bear,
            "fundamentals_report": "正文",
        }
        assert _build_consensus_block(dict(others)) is not None
        assert _build_consensus_block({"market_report": "正文", **others}) is None
        # An empty report is skipped; it must not show up as a direction of its own.
        assert _build_consensus_block({"market_report": report, **others}) == _build_consensus_block(dict(others))


# ── astream retry ──

class TestAstreamRetry:
    def test_429_before_first_chunk_is_retried(self):
        fake = _FakeAstream(_status_error(429), _status_error(429), _complete_stream())
        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "astream", fake), patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(_llm().astream("x"))

        assert [chunk.content for chunk in chunks] == ["前半段", "后半段", ""]
        assert fake.calls == 3
        assert [call.args[0] for call in sleep.call_args_list] == [1.0, 2.0]

    def test_connection_error_before_first_chunk_is_retried(self):
        fake = _FakeAstream(
            openai.APIConnectionError(message="Connection error.", request=REQUEST), _complete_stream()
        )
        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "astream", fake), patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(_llm().astream("x"))

        assert [chunk.content for chunk in chunks] == ["前半段", "后半段", ""]
        assert fake.calls == 2
        assert [call.args[0] for call in sleep.call_args_list] == [2.0]

    def test_no_retry_once_a_chunk_was_delivered(self):
        fake = _FakeAstream([_chunk("前半段"), _status_error(429)])
        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "astream", fake), patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(Exception, match="429"):
                _collect(_llm().astream("x"))

        assert fake.calls == 1
        sleep.assert_not_called()

    @pytest.mark.parametrize("status_code", [400, 401, 422])
    def test_client_errors_are_not_retried(self, status_code):
        fake = _FakeAstream(_status_error(status_code))
        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "astream", fake), patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(Exception, match=str(status_code)):
                _collect(_llm().astream("x"))

        assert fake.calls == 1
        sleep.assert_not_called()

    def test_429_retries_are_bounded(self):
        fake = _FakeAstream(_status_error(429))
        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "astream", fake), patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(Exception, match="429"):
                _collect(_llm().astream("x"))

        assert fake.calls == 4  # 1 + 3 retries
        assert [call.args[0] for call in sleep.call_args_list] == [1.0, 2.0, 4.0]

    def test_empty_stream_yields_nothing(self):
        fake = _FakeAstream([])
        with patch.object(rl.ChatOpenAI, "astream", fake):
            assert _collect(_llm().astream("x")) == []
        assert fake.calls == 1

    def test_input_config_and_kwargs_reach_the_underlying_call(self):
        fake = _FakeAstream(_complete_stream())
        config = {"tags": ["unit-test"]}
        with patch.object(rl.ChatOpenAI, "astream", fake):
            _collect(_llm().astream("问题", config=config, stop=["。"]))

        assert fake.seen == [("问题", config, {"stop": ["。"]})]


# ── Through the real library, with a fake HTTP transport ──

def _sse_event(chunk: dict) -> str:
    return f"data: {json.dumps(chunk)}\n\n"


def _sse(*chunks: dict) -> str:
    return "".join(_sse_event(chunk) for chunk in chunks) + "data: [DONE]\n\n"


def _stream_chunk(delta: dict, finish_reason=None) -> dict:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "glm-5.4",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }


def _sse_answer(*deltas: dict, finish_reason: str) -> str:
    """A streamed answer: the given deltas, then an empty delta carrying finish_reason."""
    return _sse(*(_stream_chunk(delta) for delta in deltas), _stream_chunk({}, finish_reason))


class _BrokenStream(httpx.AsyncByteStream):
    """A response body that delivers one event and then loses the connection."""

    def __init__(self, request: httpx.Request):
        self.request = request
        # No [DONE] terminator: the connection is lost after this one event.
        self.events = _sse_event(_stream_chunk({"content": "前半段"})).encode()

    async def __aiter__(self):
        yield self.events
        raise httpx.ReadError("Server disconnected", request=self.request)


class _FakeProvider:
    """Answers chat requests the way a provider does: 429 once, then a cut-off answer.

    first_status=None drops the 429. thinking_only makes the cut-off answer carry
    reasoning but no text: the model spent its whole output budget on thinking.
    """

    # The kwargs OpenAIClient.get_llm() passes in production. max_retries=0 is what
    # keeps the SDK's own retries from masking ours: without it the SDK retries the
    # 429 below by itself and the retry tests pass for the wrong reason.
    LLM_KWARGS = {
        "model": "glm-5.4",
        "temperature": 0,
        "max_retries": 0,
        "timeout": 300.0,
        "base_url": "https://example.invalid/v1",
        "api_key": "offline-test-key",
    }

    def __init__(self, *, first_status: int = 429, thinking_only: bool = False):
        self.first_status = first_status
        self.thinking_only = thinking_only
        self.requests = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        if self.first_status and len(self.requests) == 1:
            return httpx.Response(
                self.first_status, request=request, json={"error": {"code": "1302", "message": "rate limited"}}
            )
        if self.requests[-1].get("stream"):
            if self.thinking_only:
                deltas = ({"role": "assistant", "reasoning_content": "想了很久，还没开始写"},)
            else:
                deltas = ({"role": "assistant", "content": "前半段"}, {"content": "后半段"})
            return httpx.Response(
                200,
                request=request,
                headers={"content-type": "text/event-stream"},
                content=_sse_answer(*deltas, finish_reason="length"),
            )
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": "glm-5.4",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "前半段"},
                        "finish_reason": "length",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
            },
        )

    def llm(self) -> UnifiedChatOpenAI:
        return _llm_with(self.handler)


def _llm_with(handler) -> UnifiedChatOpenAI:
    return UnifiedChatOpenAI(
        **_FakeProvider.LLM_KWARGS,
        http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


class TestRealLibraryOffline:
    def test_the_test_double_is_built_like_the_production_client(self):
        production = OpenAIClient(
            model="glm-5.4", base_url="https://example.invalid/v1", provider="openai", api_key="offline-test-key"
        ).get_llm()

        for attr in ("model_name", "temperature", "max_retries", "request_timeout"):
            assert getattr(production, attr) == getattr(_FakeProvider().llm(), attr), attr

    def test_streamed_answer_is_retried_and_flagged(self):
        provider = _FakeProvider()
        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(provider.llm().astream("x"))

        assert len(provider.requests) == 2  # the 429, then the retry
        assert sleep.call_args_list == [call(1.0)]  # by astream_with_retry, not by the SDK
        assert "".join(chunk.content for chunk in chunks).endswith("前半段后半段" + oc.TRUNCATED_NOTICE)

    def test_non_streamed_answer_is_flagged(self):
        provider = _FakeProvider()

        result = provider.llm().invoke("x")

        assert result.content == "前半段" + oc.TRUNCATED_NOTICE


class TestRealLibraryErrors:
    """What the real library raises before and after the first chunk, and whether it retries."""

    @pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504, 408, 409])
    def test_transient_status_before_the_first_chunk_is_retried(self, status_code):
        provider = _FakeProvider(first_status=status_code)
        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(provider.llm().astream("x"))

        assert len(provider.requests) == 2
        assert "".join(chunk.content for chunk in chunks).endswith("前半段后半段" + oc.TRUNCATED_NOTICE)
        sleep.assert_called_once()

    @pytest.mark.parametrize("status_code", [400, 401, 403, 404, 422])
    def test_client_error_before_the_first_chunk_is_raised_at_once(self, status_code):
        provider = _FakeProvider(first_status=status_code)

        with pytest.raises(openai.APIStatusError):
            _collect(provider.llm().astream("x"))

        assert len(provider.requests) == 1

    def test_connection_error_before_the_first_chunk_is_retried(self):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if len(calls) == 1:
                raise httpx.ConnectError("All connection attempts failed", request=request)
            return httpx.Response(
                200,
                request=request,
                headers={"content-type": "text/event-stream"},
                content=_sse_answer({"content": "好了"}, finish_reason="stop"),
            )

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(_llm_with(handler).astream("x"))

        assert [chunk.content for chunk in chunks if chunk.content] == ["好了"]
        assert len(calls) == 2
        assert [item.args[0] for item in sleep.call_args_list] == [2.0]

    def test_disconnect_after_the_first_chunk_is_raised_not_retried(self):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(
                200,
                request=request,
                headers={"content-type": "text/event-stream"},
                stream=_BrokenStream(request),
            )

        with pytest.raises(httpx.ReadError):
            _collect(_llm_with(handler).astream("x"))

        assert len(calls) == 1


# ── Error classification ──

class TestClassifyError:
    @pytest.mark.parametrize(
        "error, expected",
        [
            (_status_error(408), "connection"),
            (_status_error(409), "connection"),
            (_status_error(429), "429"),
            (_status_error(503), "5xx"),
            (openai.APIConnectionError(message="Connection error.", request=REQUEST), "connection"),
            (httpx.ConnectError("All connection attempts failed", request=REQUEST), "connection"),
            (
                httpx.RemoteProtocolError(
                    "Server disconnected without sending a response.", request=REQUEST
                ),
                "connection",
            ),
            (ConnectionRefusedError("Connection refused"), "connection"),
            (openai.APITimeoutError(request=REQUEST), "timeout"),
            (httpx.ReadTimeout("Read timed out", request=REQUEST), "timeout"),
            (TimeoutError("timed out"), "timeout"),
            (Exception("Connection error."), "connection"),
            # Type is the only signal in these two: the text matches no pattern.
            (ConnectionAbortedError(53, "Software caused connection abort"), "connection"),
            (TimeoutError(), "timeout"),
        ],
    )
    def test_transient_errors_retry(self, error, expected):
        assert rl._classify_error(error) == expected

    @pytest.mark.parametrize("status_code", [400, 401, 403, 404, 422])
    def test_client_errors_are_final(self, status_code):
        assert rl._classify_error(_status_error(status_code)) is None

    @pytest.mark.parametrize("status_code", [400, 401, 404, 422])
    def test_status_code_outranks_transient_looking_message(self, status_code):
        err = _status_error(status_code, "Request timed out, rate limit 429, connection error")
        assert rl._classify_error(err) is None


# ── Retry loops (sync / async inner) ──

class TestRetryLoops:
    @patch("tradingagents.llm_clients.rate_limiter.time.sleep")
    @patch(CHAT_OPENAI_TARGET)
    def test_sync_retries_connection_error_once(self, mock_cls, mock_sleep):
        mock_cls.invoke = MagicMock(
            side_effect=[ConnectionRefusedError("Connection refused"), MagicMock(content="ok")]
        )

        result = rl._invoke_with_retry_inner(MagicMock(), "test input")

        assert result.content == "ok"
        assert mock_cls.invoke.call_count == 2
        assert [call.args[0] for call in mock_sleep.call_args_list] == [2.0]

    @patch("tradingagents.llm_clients.rate_limiter.time.sleep")
    @patch(CHAT_OPENAI_TARGET)
    def test_sync_connection_retry_exhausted_raises(self, mock_cls, mock_sleep):
        mock_cls.invoke = MagicMock(side_effect=ConnectionRefusedError("Connection refused"))

        with pytest.raises(ConnectionError, match="refused"):
            rl._invoke_with_retry_inner(MagicMock(), "test input")

        assert mock_cls.invoke.call_count == 2  # 1 + 1 retry
        assert [call.args[0] for call in mock_sleep.call_args_list] == [2.0]

    @pytest.mark.parametrize("status_code", [400, 401, 422])
    @patch("tradingagents.llm_clients.rate_limiter.time.sleep")
    @patch(CHAT_OPENAI_TARGET)
    def test_sync_client_errors_fail_at_once(self, mock_cls, mock_sleep, status_code):
        mock_cls.invoke = MagicMock(side_effect=_status_error(status_code))

        with pytest.raises(Exception, match=str(status_code)):
            rl._invoke_with_retry_inner(MagicMock(), "test input")

        assert mock_cls.invoke.call_count == 1
        mock_sleep.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            httpx.ConnectError("All connection attempts failed", request=REQUEST),
            _status_error(408),
        ],
    )
    def test_async_retries_connection_error_and_408_once(self, error):
        pending = [error]

        async def fake_ainvoke(self, input, config=None, **kwargs):
            if pending:
                raise pending.pop(0)
            return MagicMock(content="ok")

        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "ainvoke", fake_ainvoke), patch.object(
            rl.asyncio, "sleep", sleep
        ):
            result = asyncio.run(rl._ainvoke_with_retry_inner(MagicMock(), "test input"))

        assert result.content == "ok"
        assert [call.args[0] for call in sleep.call_args_list] == [2.0]

    @pytest.mark.parametrize("status_code", [400, 401, 422])
    def test_async_client_errors_fail_at_once(self, status_code):
        calls = 0

        async def fake_ainvoke(self, input, config=None, **kwargs):
            nonlocal calls
            calls += 1
            raise _status_error(status_code)

        sleep = AsyncMock()
        with patch.object(rl.ChatOpenAI, "ainvoke", fake_ainvoke), patch.object(
            rl.asyncio, "sleep", sleep
        ):
            with pytest.raises(Exception, match=str(status_code)):
                asyncio.run(rl._ainvoke_with_retry_inner(MagicMock(), "test input"))

        assert calls == 1
        sleep.assert_not_called()

    @patch("tradingagents.llm_clients.rate_limiter.time.sleep")
    @patch(CHAT_OPENAI_TARGET)
    def test_total_retry_time_is_bounded(self, mock_cls, mock_sleep):
        """Each category has its own budget: at most 7 attempts and 12s of waiting."""
        connection = ConnectionRefusedError("Connection refused")
        mock_cls.invoke = MagicMock(
            side_effect=[
                _status_error(429),
                connection,
                TimeoutError("timed out"),
                _status_error(503),
                _status_error(429),
                _status_error(429),
                _status_error(429),
            ]
        )

        with pytest.raises(Exception, match="429"):
            rl._invoke_with_retry_inner(MagicMock(), "test input")

        assert mock_cls.invoke.call_count == 7
        delays = [call.args[0] for call in mock_sleep.call_args_list]
        assert delays == [1.0, 2.0, 2.0, 1.0, 2.0, 4.0]
        assert sum(delays) == 12.0


# ── TA_MAX_CONCURRENCY ──

class TestMaxConcurrencyEnv:
    def test_env_var_name_is_the_documented_one(self):
        assert rl.ENV_MAX_CONCURRENCY == "TA_MAX_CONCURRENCY"

    def test_env_var_sets_limit_before_first_use(self, monkeypatch):
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "5")

        assert rl.get_semaphore()._value == 5
        assert rl._get_async_semaphore()._value == 5

    @pytest.mark.parametrize("raw", ["abc", "0", "-1", "3.5", "three"])
    def test_invalid_value_falls_back_to_default_with_warning(self, monkeypatch, caplog, raw):
        monkeypatch.setenv("TA_MAX_CONCURRENCY", raw)
        with caplog.at_level(logging.WARNING, logger="tradingagents.llm_clients.rate_limiter"):
            assert rl.get_semaphore()._value == 3

        assert "TA_MAX_CONCURRENCY" in caplog.text

    @pytest.mark.parametrize("raw", [None, "", "   "])
    def test_unset_or_blank_means_default_without_warning(self, monkeypatch, caplog, raw):
        if raw is None:
            monkeypatch.delenv(rl.ENV_MAX_CONCURRENCY, raising=False)
        else:
            monkeypatch.setenv("TA_MAX_CONCURRENCY", raw)
        with caplog.at_level(logging.WARNING, logger="tradingagents.llm_clients.rate_limiter"):
            assert rl.get_semaphore()._value == 3

        assert "TA_MAX_CONCURRENCY" not in caplog.text

    def test_env_var_only_counts_before_the_semaphore_exists(self, monkeypatch):
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "5")
        sem = rl.get_semaphore()

        monkeypatch.setenv("TA_MAX_CONCURRENCY", "7")
        rl.configure_semaphore(9)

        assert rl.get_semaphore() is sem
        assert sem._value == 5

    def test_async_and_thread_semaphores_share_one_limit(self, monkeypatch):
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "5")
        assert rl._get_async_semaphore()._value == 5

        monkeypatch.setenv("TA_MAX_CONCURRENCY", "7")
        assert rl.get_semaphore()._value == 5

    def test_explicit_setting_wins_over_env_var(self, monkeypatch):
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "5")

        rl.set_max_concurrent(4)
        assert rl.get_semaphore()._value == 4

        rl._thread_semaphore = None
        rl._async_semaphore = None
        rl._max_concurrent = None
        rl.configure_semaphore(2)
        assert rl.get_semaphore()._value == 2
        assert rl._get_async_semaphore()._value == 2


# ── The notice must not be mistaken for a verdict ──

class TestNoticeWording:
    def test_notice_does_not_read_as_a_verdict_or_a_gate_failure(self):
        from api.services.report_service import _extract_confidence_regex, _extract_verdict
        from tradingagents.agents.utils.agent_states import extract_verdict
        from tradingagents.graph.signal_processing import _has_gate_failure, _is_data_insufficient

        notice = oc.TRUNCATED_NOTICE

        assert "输出被截断" in notice
        # The notice is only ever appended after a non-empty body (see TestTruncatedEmptyAnswer).
        body = "## 市场分析\n\n趋势向上，量能配合。"
        assert extract_verdict(body + notice) == extract_verdict(body)
        assert _is_data_insufficient(notice) is False
        assert _has_gate_failure(notice) is False
        assert _extract_verdict(notice) is None
        assert _extract_confidence_regex(notice) is None
        # Nothing a JSON or VERDICT-comment parser could latch onto.
        assert not set("{}[]<>") & set(notice)

    @pytest.mark.parametrize("has_position", [False, True])
    @pytest.mark.parametrize(
        "decision",
        [
            "## 最终交易决策\n\n**研究方向**: 看多\n\n**目标价**: 160\n\n**理由**: 基本面稳健，技术面突破，资金持续流入，预计",
            "## 最终交易决策\n\n**研究方向**: 中性\n\n- 系统动作: 等待触发\n\n**触发价**: 11.50\n\n**说明**: 量能不足，需要等待放量确认后再",
            "## 最终交易决策\n\n**研究方向**: 中性\n\n数据不足，无法判断",
        ],
    )
    def test_notice_does_not_change_the_parsed_signal(self, decision, has_position):
        """A cut-off decision parses to the same signal with and without the notice."""
        from tradingagents.graph.signal_processing import SignalProcessor

        class NoModel:
            def invoke(self, *args, **kwargs):
                raise RuntimeError("the parser must not call a model for these texts")

        parser = SignalProcessor(NoModel())

        parsed = parser.process_signal(decision, has_position=has_position)
        flagged = parser.process_signal(decision + oc.TRUNCATED_NOTICE, has_position=has_position)

        assert isinstance(parsed, str) and parsed
        assert flagged == parsed
