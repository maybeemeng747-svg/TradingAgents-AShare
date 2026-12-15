"""
LLM Rate Limiter & Retry

Provides three capabilities:
1. Retry with exponential backoff for 429/5xx/timeout/connection errors
2. Global semaphore to limit concurrent LLM calls (thread-safe for sync, asyncio for async)
3. Streaming with the same retry policy for errors raised before the first chunk
"""

import asyncio
import logging
import os
import threading
import time
from typing import Any, AsyncIterator, Optional

import httpx
import openai
from langchain_openai import ChatOpenAI

_logger = logging.getLogger(__name__)

# ── Global Concurrency Semaphore ──
# Controls max concurrent LLM calls across the entire process.
# We maintain separate semaphores for sync (threading) and async (asyncio) paths.
# Only invoke()/ainvoke() go through it; astream() is not limited.

DEFAULT_MAX_CONCURRENT = 3
# [UPSTREAM-1208-003] llm_resilience 并发上限的环境变量，首次创建信号量时读取
ENV_MAX_CONCURRENCY = "TA_MAX_CONCURRENCY"

_thread_semaphore: Optional[threading.Semaphore] = None
_semaphore_lock = threading.Lock()
# None = 没有显式设置过，首次使用时按环境变量解析
_max_concurrent: Optional[int] = None

# asyncio.Semaphore is created lazily per event-loop.
# We cache it on the module; since all async work runs in the same loop, this is safe.
_async_semaphore: Optional[asyncio.Semaphore] = None


def _parse_max_concurrency(raw: Optional[str]) -> int:
    """Parse the TA_MAX_CONCURRENCY value.

    Unset or blank means the default. Anything other than a positive integer
    also falls back to the default, with a warning.
    """
    if raw is None or not raw.strip():
        return DEFAULT_MAX_CONCURRENT
    try:
        value = int(raw.strip())
    except ValueError:
        value = 0
    if value >= 1:
        return value
    _logger.warning(
        f"[RateLimiter] Invalid {ENV_MAX_CONCURRENCY}={raw.strip()[:40]!r}, "
        f"using default {DEFAULT_MAX_CONCURRENT}"
    )
    return DEFAULT_MAX_CONCURRENT


def _resolve_max_concurrent() -> int:
    """An explicit set_max_concurrent()/configure_semaphore() wins, then the env var.

    The default is used when neither is set.
    """
    if _max_concurrent is not None:
        return _max_concurrent
    return _parse_max_concurrency(os.environ.get(ENV_MAX_CONCURRENCY))


def configure_semaphore(max_concurrent: int = 3) -> None:
    """Configure the global LLM concurrency semaphore.

    Must be called before any LLM calls. If called multiple times,
    only the first call takes effect.
    """
    global _thread_semaphore, _max_concurrent
    with _semaphore_lock:
        if _thread_semaphore is None:
            _max_concurrent = max_concurrent
            _thread_semaphore = threading.Semaphore(max_concurrent)
            _logger.info(f"[RateLimiter] Thread semaphore initialized: max={max_concurrent}")
        else:
            _logger.warning(
                f"[RateLimiter] Semaphore already initialized (max={_max_concurrent}), ignoring reconfigure"
            )


def get_semaphore() -> threading.Semaphore:
    """Get the global thread semaphore, initializing with defaults if needed."""
    global _thread_semaphore
    if _thread_semaphore is None:
        configure_semaphore(_resolve_max_concurrent())
    return _thread_semaphore


def _get_async_semaphore() -> asyncio.Semaphore:
    """Get or create the asyncio semaphore.

    Cached on the module. All async work in this process runs in the same
    event loop, so this is safe. Must be called from the async path (inside
    a running event loop).
    """
    global _async_semaphore, _max_concurrent
    if _async_semaphore is None:
        with _semaphore_lock:
            if _async_semaphore is None:
                # [UPSTREAM-1208-003] llm_resilience 记下解析值：线程信号量随后创建时沿用同一个上限
                _max_concurrent = _resolve_max_concurrent()
                _async_semaphore = asyncio.Semaphore(_max_concurrent)
    return _async_semaphore


def set_max_concurrent(max_concurrent: int) -> None:
    """Set max concurrent calls (only effective before first use)."""
    global _max_concurrent
    _max_concurrent = max_concurrent


# ── Retry Configuration ──

RETRY_CONFIG = {
    "429": {"max_retries": 3, "base_delay": 1.0, "backoff_factor": 2.0},
    "5xx": {"max_retries": 1, "base_delay": 1.0, "backoff_factor": 1.0},
    "timeout": {"max_retries": 1, "base_delay": 2.0, "backoff_factor": 1.0},
    # [UPSTREAM-1208-003] llm_resilience 连接类错误与 HTTP 408/409
    "connection": {"max_retries": 1, "base_delay": 2.0, "backoff_factor": 1.0},
}

# [UPSTREAM-1208-003] llm_resilience 与 OpenAI SDK 的重试判据对齐。
# 类型优先于文案；超时排在连接前面，因为 APITimeoutError 是 APIConnectionError 的子类。
_TIMEOUT_ERROR_TYPES = (TimeoutError, httpx.TimeoutException, openai.APITimeoutError)
_CONNECTION_ERROR_TYPES = (openai.APIConnectionError, httpx.TransportError, ConnectionError)
# 没有状态码、也不是上面这些类型时，才看错误文案
_CONNECTION_MESSAGE_PATTERNS = (
    "connection error",
    "connection refused",
    "connection reset",
    "connection aborted",
    "failed to connect",
    "all connection attempts failed",
    "server disconnected",
    "nodename nor servname",
    "name or service not known",
    "network is unreachable",
    "no route to host",
)


def _classify_error(error: Exception) -> Optional[str]:
    """Classify an error to determine retry strategy.

    Returns one of: '429', '5xx', 'timeout', 'connection', or None (non-retryable).

    An integer status_code decides on its own, with the same rule as the OpenAI
    SDK: only 408, 409, 429 and 5xx retry, so a 400/401/404/422 is never retried
    because its message happens to look transient. The error text is only
    consulted when there is no status code.
    """
    status_code = getattr(error, "status_code", None)
    if isinstance(status_code, int):
        if status_code == 429:
            return "429"
        if status_code in (408, 409):
            return "connection"
        if 500 <= status_code < 600:
            return "5xx"
        return None

    if isinstance(error, _TIMEOUT_ERROR_TYPES):
        return "timeout"
    if isinstance(error, _CONNECTION_ERROR_TYPES):
        return "connection"

    error_str = str(error).lower()
    if "429" in error_str or "rate limit" in error_str or "rate_limit" in error_str:
        return "429"
    if any(
        code in error_str
        for code in ("500", "502", "503", "504", "server error", "internal server error")
    ):
        return "5xx"
    if "timeout" in error_str or "timed out" in error_str or "deadline" in error_str:
        return "timeout"
    if any(pattern in error_str for pattern in _CONNECTION_MESSAGE_PATTERNS):
        return "connection"

    return None


def _compute_delay(category: str, attempt: int) -> float:
    """Compute retry delay in seconds for given category and attempt (0-indexed)."""
    cfg = RETRY_CONFIG[category]
    delay = cfg["base_delay"] * (cfg["backoff_factor"] ** attempt)
    return delay


def _fresh_counters() -> dict:
    """Retry counters per category; adding a category to RETRY_CONFIG is enough."""
    return {category: 0 for category in RETRY_CONFIG}


def _plan_retry(error: Exception, retries_done: dict) -> Optional[float]:
    """Decide what to do after `error`: the delay before the next attempt, or None to raise it."""
    category = _classify_error(error)
    if category is None:
        _logger.error(f"[LLM Retry] Non-retryable error: {type(error).__name__}: {error}")
        return None

    cfg = RETRY_CONFIG[category]
    if retries_done[category] >= cfg["max_retries"]:
        _logger.error(
            f"[LLM Retry] {category} retries exhausted "
            f"({retries_done[category]}/{cfg['max_retries']}): "
            f"{type(error).__name__}: {error}"
        )
        return None

    delay = _compute_delay(category, retries_done[category])
    retries_done[category] += 1
    _logger.warning(
        f"[LLM Retry] {category} error (attempt {retries_done[category]}/{cfg['max_retries']}), "
        f"retrying in {delay:.1f}s: {type(error).__name__}: {error}"
    )
    return delay


# ── Core: invoke_with_retry (sync) ──

def invoke_with_retry(llm_instance: Any, input: Any, config: Any = None, **kwargs: Any) -> Any:
    """Call LLM invoke with retry logic and concurrency control.

    Uses threading.Semaphore for concurrency limiting.
    Retries on 429 (exponential backoff, 3 attempts), 5xx/timeout/connection (1 attempt each).
    Non-retryable errors (402, auth, other 4xx) fail immediately.
    On exhausted retries, raises the last error.
    """
    sem = get_semaphore()
    sem.acquire()
    try:
        return _invoke_with_retry_inner(llm_instance, input, config, **kwargs)
    finally:
        sem.release()


def _invoke_with_retry_inner(llm_instance: Any, input: Any, config: Any = None, **kwargs: Any) -> Any:
    """Inner retry loop for sync path."""
    retries_done = _fresh_counters()

    while True:
        try:
            result = ChatOpenAI.invoke(llm_instance, input=input, config=config, **kwargs)
            return result
        except Exception as e:
            delay = _plan_retry(e, retries_done)
            if delay is None:
                raise
            time.sleep(delay)


# ── Core: ainvoke_with_retry (async) ──

async def ainvoke_with_retry(llm_instance: Any, input: Any, config: Any = None, **kwargs: Any) -> Any:
    """Async version of invoke_with_retry.

    Uses asyncio.Semaphore for concurrency limiting (never blocks the event loop).
    Retries on 429 (exponential backoff, 3 attempts), 5xx/timeout/connection (1 attempt each).
    Non-retryable errors (402, auth, other 4xx) fail immediately.
    On exhausted retries, raises the last error.
    """
    sem = _get_async_semaphore()
    async with sem:
        return await _ainvoke_with_retry_inner(llm_instance, input, config, **kwargs)


async def _ainvoke_with_retry_inner(llm_instance: Any, input: Any, config: Any = None, **kwargs: Any) -> Any:
    """Async inner retry loop."""
    retries_done = _fresh_counters()

    while True:
        try:
            result = await ChatOpenAI.ainvoke(llm_instance, input=input, config=config, **kwargs)
            return result
        except Exception as e:
            delay = _plan_retry(e, retries_done)
            if delay is None:
                raise
            await asyncio.sleep(delay)


# ── Core: astream_with_retry (streaming) ──

# [UPSTREAM-1208-003] llm_resilience
async def astream_with_retry(
    llm_instance: Any, input: Any, config: Any = None, **kwargs: Any
) -> AsyncIterator[Any]:
    """Stream LLM astream, retrying only errors raised before the first chunk.

    Connection failures and HTTP status errors (429/5xx/408/409) happen when the
    request is made, which is before anything was yielded, so the same retry
    policy as ainvoke applies. Once a chunk has been yielded the caller has
    consumed part of the answer; a failure after that point is raised as is.
    Does not go through the concurrency semaphore, same as before.
    """
    retries_done = _fresh_counters()

    while True:
        stream = ChatOpenAI.astream(llm_instance, input, config=config, **kwargs)
        try:
            first_chunk = await anext(stream)
        except StopAsyncIteration:
            return
        except Exception as e:
            delay = _plan_retry(e, retries_done)
            if delay is None:
                raise
            await asyncio.sleep(delay)
            continue

        yield first_chunk
        async for chunk in stream:
            yield chunk
        return
