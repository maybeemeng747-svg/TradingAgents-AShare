"""[UPSTREAM-1215-001] llm_resilience_followup — test gaps left by UPSTREAM-1208-003's review.

Only tests change here. Everything pins the behaviour the code has today; nothing
under ``tradingagents/llm_clients/`` is touched. Everything runs offline: the cases
that go through the real library talk to a fake HTTP transport, and the client is
built with the kwargs ``OpenAIClient.get_llm()`` passes in production (the helpers
are shared with tests/test_upstream_1208_003_llm_resilience.py, which checks that).

Written down, not changed:
  - a chunk that carries finish_reason but an empty delta is dropped by the library,
    so that kind of cut-off gets no notice;
  - a truncated final decision is still parsed from its body (UPSTREAM-1215-002 made
    the trade plan wait for a human instead).
"""

import asyncio
import logging
import threading
import time
import types
from unittest.mock import AsyncMock, patch

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage

import tradingagents.llm_clients.openai_client as oc
import tradingagents.llm_clients.rate_limiter as rl
from tests.test_upstream_1208_003_llm_resilience import (
    _FakeAstream,
    _chunk,
    _collect,
    _llm,
    _llm_with,
    _sse_answer,
    _sse_event,
    _stream_chunk,
)
from tradingagents.agents.managers.research_manager import _build_consensus_block
from tradingagents.agents.utils.agent_states import extract_verdict
from tradingagents.llm_clients.openai_client import TRUNCATED_NOTICE

_RESET = (("_thread_semaphore", None), ("_async_semaphore", None), ("_max_concurrent", None))
LOGGER = "tradingagents.llm_clients"


@pytest.fixture(autouse=True)
def _reset_module_state(monkeypatch):
    monkeypatch.delenv("TA_MAX_CONCURRENCY", raising=False)
    for name, value in _RESET:
        setattr(rl, name, value)
    yield
    for name, value in _RESET:
        setattr(rl, name, value)


# ── Through the real library with a fake transport: timeouts, an error event, an empty body ──

_SSE_HEADERS = {"content-type": "text/event-stream"}
_ERROR_EVENT = {"error": {"message": "upstream exploded", "type": "server_error", "code": "500"}}


class TestRealLibraryTimeoutsAndBodies:
    @pytest.mark.parametrize(
        "timeout", [httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout, httpx.ConnectTimeout]
    )
    def test_timeout_before_the_first_chunk_is_retried_once(self, timeout):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if len(calls) == 1:
                raise timeout("timed out", request=request)
            return httpx.Response(
                200, request=request, headers=_SSE_HEADERS,
                content=_sse_answer({"content": "好了"}, finish_reason="stop"),
            )

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            chunks = _collect(_llm_with(handler).astream("x"))

        assert [chunk.content for chunk in chunks if chunk.content] == ["好了"]
        assert len(calls) == 2
        sleep.assert_called_once()

    def test_timeout_twice_gives_up_after_the_one_retry(self):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            raise httpx.ReadTimeout("timed out", request=request)

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(openai.APITimeoutError):
                _collect(_llm_with(handler).astream("x"))

        assert len(calls) == 2
        sleep.assert_called_once()

    def test_error_event_after_the_first_chunk_is_raised_as_is(self):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            body = (
                _sse_event(_stream_chunk({"content": "前半段"}))
                + _sse_event(_ERROR_EVENT)
                + "data: [DONE]\n\n"
            )
            return httpx.Response(200, request=request, headers=_SSE_HEADERS, content=body)

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(openai.APIError, match="upstream exploded"):
                _collect(_llm_with(handler).astream("x"))

        assert len(calls) == 1  # an error event is an answer, not a transport failure: no retry
        sleep.assert_not_called()

    def test_error_event_as_the_first_event_is_raised_as_is(self):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(
                200, request=request, headers=_SSE_HEADERS,
                content=_sse_event(_ERROR_EVENT) + "data: [DONE]\n\n",
            )

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep):
            with pytest.raises(openai.APIError, match="upstream exploded"):
                _collect(_llm_with(handler).astream("x"))

        assert len(calls) == 1
        sleep.assert_not_called()

    def test_empty_stream_body_is_raised_as_is(self, caplog):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, request=request, headers=_SSE_HEADERS, content="")

        sleep = AsyncMock()
        with patch.object(rl.asyncio, "sleep", sleep), caplog.at_level(logging.WARNING, logger=LOGGER):
            with pytest.raises(ValueError, match="No generation chunks were returned"):
                _collect(_llm_with(handler).astream("x"))

        assert len(calls) == 1
        sleep.assert_not_called()
        assert "[LLM Retry] Non-retryable error" in caplog.text
        assert "[LLM Interruption]" not in caplog.text  # nothing was written, so nothing is flagged


# ── The async semaphore's first use from several threads at once ──

def _as_seen_by_the_limiter(module, semaphore):
    """A stand-in for ``module`` that differs only in its ``Semaphore``.

    Only rate_limiter looks at it. Patching ``threading.Semaphore`` or ``asyncio.Semaphore`` on
    the real modules would also catch the semaphores the libraries build for themselves.
    """
    namespace = types.SimpleNamespace(**{name: getattr(module, name) for name in dir(module)})
    namespace.Semaphore = semaphore
    return namespace


class TestAsyncSemaphoreFirstUse:
    @staticmethod
    def _first_use(barrier, results):
        async def create():
            # From inside a running loop, as production does.
            return await asyncio.get_running_loop().run_in_executor(None, rl._get_async_semaphore)

        barrier.wait()
        results.append(asyncio.run(create()))

    def test_simultaneous_first_use_gives_every_thread_the_one_semaphore(self, monkeypatch):
        made = []
        real_semaphore = asyncio.Semaphore

        def slow_semaphore(value):
            # Widen the window between "is it None?" and the write-back.
            time.sleep(0.2)
            semaphore = real_semaphore(value)
            made.append(semaphore)
            return semaphore

        monkeypatch.setattr(rl, "asyncio", _as_seen_by_the_limiter(asyncio, slow_semaphore))
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "4")
        thread_count = 4
        barrier = threading.Barrier(thread_count)
        results = []
        threads = [threading.Thread(target=self._first_use, args=(barrier, results)) for _ in range(thread_count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert not any(thread.is_alive() for thread in threads)  # no deadlock
        assert len(results) == thread_count
        assert len(made) == 1
        assert all(item is made[0] for item in results)
        assert all(item is rl._async_semaphore for item in results)
        assert rl._max_concurrent == 4
        assert rl.get_semaphore() is rl._thread_semaphore  # the thread side still works afterwards


class TestThreadSemaphoreFirstUse:
    """The thread side, and the two sides created at the same moment.

    The thread semaphore is made in configure_semaphore() under the same lock. Whichever side
    is created second follows the limit the first one resolved.
    """

    @staticmethod
    def _run(threads):
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        assert not any(thread.is_alive() for thread in threads)  # no deadlock

    def test_simultaneous_first_use_gives_every_thread_the_one_thread_semaphore(self, monkeypatch):
        made = []
        real_semaphore = rl.threading.Semaphore

        def slow_semaphore(value):
            # Same widened window as on the async side.
            time.sleep(0.2)
            semaphore = real_semaphore(value)
            made.append(semaphore)
            return semaphore

        monkeypatch.setattr(rl, "threading", _as_seen_by_the_limiter(threading, slow_semaphore))
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "4")
        barrier = threading.Barrier(4)
        results = []
        threads = [
            threading.Thread(target=lambda: (barrier.wait(), results.append(rl.get_semaphore())))
            for _ in range(4)
        ]
        self._run(threads)

        assert len(results) == 4
        assert len(made) == 1
        assert all(item is made[0] for item in results)
        assert all(item is rl._thread_semaphore for item in results)
        assert rl._max_concurrent == 4

    def test_both_sides_created_at_once_agree_on_one_limit(self, monkeypatch):
        made = {"thread": [], "async": []}
        real_thread_semaphore, real_async_semaphore = rl.threading.Semaphore, asyncio.Semaphore

        def slow_thread_semaphore(value):
            time.sleep(0.2)
            semaphore = real_thread_semaphore(value)
            made["thread"].append(semaphore)
            return semaphore

        def slow_async_semaphore(value):
            time.sleep(0.2)
            semaphore = real_async_semaphore(value)
            made["async"].append(semaphore)
            return semaphore

        monkeypatch.setattr(rl, "threading", _as_seen_by_the_limiter(threading, slow_thread_semaphore))
        monkeypatch.setattr(rl, "asyncio", _as_seen_by_the_limiter(asyncio, slow_async_semaphore))
        monkeypatch.setenv("TA_MAX_CONCURRENCY", "4")
        results = {"thread": [], "async": []}

        def thread_side(barrier):
            barrier.wait()
            results["thread"].append(rl.get_semaphore())

        def async_side(barrier):
            async def create():
                return await asyncio.get_running_loop().run_in_executor(None, rl._get_async_semaphore)

            barrier.wait()
            results["async"].append(asyncio.run(create()))

        barrier = threading.Barrier(4)
        threads = [threading.Thread(target=thread_side, args=(barrier,)) for _ in range(3)]
        threads.append(threading.Thread(target=async_side, args=(barrier,)))
        self._run(threads)

        assert len(made["thread"]) == 1 and len(made["async"]) == 1
        assert all(item is made["thread"][0] for item in results["thread"])
        assert results["async"][0] is made["async"][0]
        assert made["thread"][0] is rl._thread_semaphore and made["async"][0] is rl._async_semaphore
        for _ in range(4):
            assert made["thread"][0].acquire(timeout=1)
        assert not made["thread"][0].acquire(timeout=0.05)  # the fifth would wait: the limit is four
        for _ in range(4):
            made["thread"][0].release()
        assert rl._max_concurrent == 4


# ── Truncated answers whose body is not plain text ──

class TestTruncatedBlockContent:
    """Non-streamed content that is a list of blocks is left alone and not flagged.

    Production never sends one: get_llm() does not set output_version, so the body is
    always a string. Pinned so that a library upgrade that changes it is noticed.
    """

    BLOCKS = [{"type": "text", "text": "前半段"}]

    def test_invoke_leaves_block_content_untouched_and_logs_why(self, caplog):
        message = AIMessage(content=list(self.BLOCKS), response_metadata={"finish_reason": "length"})
        with patch.object(oc, "invoke_with_retry", return_value=message), caplog.at_level(
            logging.WARNING, logger=LOGGER
        ):
            result = _llm().invoke("x")

        assert result.content == self.BLOCKS
        assert "[LLM Truncation]" in caplog.text
        assert "未在正文标注" in caplog.text

    def test_real_library_block_content_is_not_flagged(self, caplog):
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "glm-5.4",
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": list(self.BLOCKS)}, "finish_reason": "length"}
                    ],
                },
            )

        # The library itself warns while building the message: its model declares the body as a string.
        with caplog.at_level(logging.WARNING, logger=LOGGER), pytest.warns(
            UserWarning, match="Pydantic serializer warnings"
        ):
            result = _llm_with(handler).invoke("x")

        assert result.content == self.BLOCKS
        assert "未在正文标注" in caplog.text


# ── Truncated answers whose text carries no direction of their own ──

_VERDICT = '<!-- VERDICT: {"direction": "偏多", "reason": "测试"} -->'
_BULL = '<!-- VERDICT: {"direction": "偏多", "reason": "测试"} -->\n正文'
_BEAR = '<!-- VERDICT: {"direction": "偏空", "reason": "测试"} -->\n正文'


def _truncated_bare_text(text: str, caplog) -> str:
    fake = _FakeAstream([
        _chunk(text, model_name="glm-5.4"),
        _chunk("", finish_reason="length"),
        _chunk("", chunk_position="last"),
    ])
    with patch.object(rl.ChatOpenAI, "astream", fake), caplog.at_level(logging.WARNING, logger=LOGGER):
        chunks = _collect(_llm().astream("x"))
    return "".join(chunk.content for chunk in chunks)


class TestTruncatedBareText:
    """Whitespace, punctuation or a lone VERDICT comment: flagged, and counted as before.

    The notice is appended like for any other cut-off answer, and it does not change
    what the research manager reads from the text — these still count as a vote.
    """

    OTHERS = {
        "sentiment_report": _BULL,
        "news_report": _BULL,
        "smart_money_report": _BULL,
        "volume_price_report": _BEAR,
        "game_theory_report": _BEAR,
    }

    @pytest.mark.parametrize(
        "text, direction",
        [("   \n\t", "中性"), ("。。。，", "中性"), (_VERDICT, "偏多")],
        ids=["whitespace", "punctuation", "verdict-comment-only"],
    )
    def test_bare_text_is_flagged_and_reads_the_same(self, text, direction, caplog):
        flagged = _truncated_bare_text(text, caplog)

        assert flagged == text + TRUNCATED_NOTICE
        assert "[LLM Truncation]" in caplog.text and "已在正文末尾标注" in caplog.text
        assert extract_verdict(flagged)[0] == extract_verdict(text)[0] == direction
        # Counted as a vote with and without the notice: the consensus block is the same text.
        with_notice = _build_consensus_block({"market_report": flagged, **self.OTHERS})
        without_notice = _build_consensus_block({"market_report": text, **self.OTHERS})
        without_report = _build_consensus_block(dict(self.OTHERS))
        assert with_notice is not None and without_notice is not None
        assert with_notice == without_notice
        assert with_notice != without_report  # the bare text is a vote of its own
