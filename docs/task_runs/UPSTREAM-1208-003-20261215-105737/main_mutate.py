#!/usr/bin/env python3
"""Main-session mutation spot-check for UPSTREAM-1208-003.

Applies one textual mutation at a time to the two modules inside the out-of-tree
copy, runs the two relevant test files there, records which tests go red, and
restores the pristine prototype files afterwards.

Usage: mutate.py <copy_dir> <pristine_dir> <results_file>
"""
import subprocess
import sys
from pathlib import Path

COPY = Path(sys.argv[1])
PRISTINE = Path(sys.argv[2])
RESULTS = Path(sys.argv[3])
PY = "/Users/maybee/TradingAgents-AShare/.venv/bin/python"
FILES = {
    "rate_limiter.py": COPY / "tradingagents/llm_clients/rate_limiter.py",
    "openai_client.py": COPY / "tradingagents/llm_clients/openai_client.py",
}
TESTS = [
    "tests/test_upstream_1208_003_llm_resilience.py",
    "tests/test_llm_rate_limiter.py",
]


def _yield_tail():
    return """        yield first_chunk
        async for chunk in stream:
            yield chunk
        return
"""


MUTATIONS = [
    ("M01 base-class astream instead of the override", "openai_client.py",
     "    async def astream(self, input: Any, config: Any = None, **kwargs: Any) -> Any:",
     "    async def _astream_disabled(self, input: Any, config: Any = None, **kwargs: Any) -> Any:"),
    ("M02 retry after a chunk was already delivered", "rate_limiter.py",
     _yield_tail(),
     """        yield first_chunk
        try:
            async for chunk in stream:
                yield chunk
        except Exception as e:
            delay = _plan_retry(e, retries_done)
            if delay is None:
                raise
            await asyncio.sleep(delay)
            continue
        return
"""),
    ("M03 status code no longer decides on its own", "rate_limiter.py",
     "        return None\n\n    if isinstance(error, _TIMEOUT_ERROR_TYPES):",
     "        pass\n\n    if isinstance(error, _TIMEOUT_ERROR_TYPES):"),
    ("M04 408/409 not retried", "rate_limiter.py",
     "        if status_code in (408, 409):", "        if status_code in ():"),
    ("M05 connection errors not classified by type", "rate_limiter.py",
     "    if isinstance(error, _CONNECTION_ERROR_TYPES):", "    if False:"),
    ("M06 accept 0 as a concurrency limit", "rate_limiter.py",
     "    if value >= 1:", "    if value >= 0:"),
    ("M07 no warning for an invalid limit", "rate_limiter.py",
     "    _logger.warning(\n        f\"[RateLimiter] Invalid {ENV_MAX_CONCURRENCY}", "    _logger.debug(\n        f\"[RateLimiter] Invalid {ENV_MAX_CONCURRENCY}"),
    ("M08 env var ignored", "rate_limiter.py",
     "    return _parse_max_concurrency(os.environ.get(ENV_MAX_CONCURRENCY))",
     "    return DEFAULT_MAX_CONCURRENT"),
    ("M09 explicit setting no longer wins over env", "rate_limiter.py",
     "    if _max_concurrent is not None:\n        return _max_concurrent\n",
     ""),
    ("M10 only 'length' counts as truncation", "openai_client.py",
     '_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens", "token_limit"})',
     '_TRUNCATED_FINISH_REASONS = frozenset({"length"})'),
    ("M11 invoke does not flag truncation", "openai_client.py",
     "        result = invoke_with_retry(self, input, config=config, **kwargs)\n        _mark_truncated(result, self.model_name)\n",
     "        result = invoke_with_retry(self, input, config=config, **kwargs)\n"),
    ("M12 astream reads finish_reason off the last chunk only", "openai_client.py",
     "                if metadata.get(\"finish_reason\"):\n                    finish_reason = metadata[\"finish_reason\"]\n",
     "                finish_reason = metadata.get(\"finish_reason\")\n"),
    ("M13 notice chunk without metadata", "openai_client.py",
     "response_metadata=dict(last_metadata))", "response_metadata={})"),
    ("M14 notice wording trips the data-insufficient heuristic", "openai_client.py",
     "以上内容不是完整结论。", "以上内容不是完整结论，数据不足。"),
    ("M15 truncation not logged", "openai_client.py",
     "    _logger.warning(\n        f\"[LLM Truncation]", "    _logger.debug(\n        f\"[LLM Truncation]"),
    ("M16 astream retry counters reset on every attempt", "rate_limiter.py",
     "    retries_done = _fresh_counters()\n\n    while True:\n        stream = ChatOpenAI.astream(",
     "    while True:\n        retries_done = _fresh_counters()\n        stream = ChatOpenAI.astream("),
    ("M17 connection budget raised to 3 retries", "rate_limiter.py",
     '    "connection": {"max_retries": 1, "base_delay": 2.0, "backoff_factor": 1.0},',
     '    "connection": {"max_retries": 3, "base_delay": 2.0, "backoff_factor": 1.0},'),
    ("M18 truncation marked without touching the content", "openai_client.py",
     "        message.content += TRUNCATED_NOTICE", "        pass"),
    ("M19 first chunk dropped", "rate_limiter.py",
     "        yield first_chunk\n        async for chunk in stream:", "        async for chunk in stream:"),
    ("M20 mid-stream error swallowed", "rate_limiter.py",
     "        yield first_chunk\n        async for chunk in stream:\n            yield chunk\n        return\n",
     "        yield first_chunk\n        try:\n            async for chunk in stream:\n                yield chunk\n        except Exception:\n            pass\n        return\n"),
    ("M21 truncation check is case-sensitive", "openai_client.py",
     'finish_reason.strip().lower() in _TRUNCATED_FINISH_REASONS', 'finish_reason.strip() in _TRUNCATED_FINISH_REASONS'),
    ("M22 'stop' treated as truncation", "openai_client.py",
     '_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens", "token_limit"})',
     '_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens", "token_limit", "stop"})'),
    ("M23 wrong env var name", "rate_limiter.py",
     'ENV_MAX_CONCURRENCY = "TA_MAX_CONCURRENCY"', 'ENV_MAX_CONCURRENCY = "TA_MAX_CONCURRENCYY"'),
    ("M24 connection delay 1s", "rate_limiter.py",
     '    "connection": {"max_retries": 1, "base_delay": 2.0, "backoff_factor": 1.0},',
     '    "connection": {"max_retries": 1, "base_delay": 1.0, "backoff_factor": 1.0},'),
    ("M25 blank env value treated as invalid", "rate_limiter.py",
     "    if raw is None or not raw.strip():", "    if raw is None:"),
]


def run_tests():
    proc = subprocess.run(
        ["bash", "scripts/isolated_pytest.sh", *TESTS, "-q", "-rf"],
        cwd=COPY, capture_output=True, text=True,
        env={**__import__("os").environ, "PYTHON": PY, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    out = proc.stdout + proc.stderr
    failed = sorted(
        line.split(" - ")[0].split("::")[-1]
        for line in out.splitlines()
        if line.startswith(("FAILED tests/", "ERROR tests/"))
    )
    summary = [line for line in out.splitlines() if " passed" in line or " failed" in line or " error" in line]
    return proc.returncode, failed, (summary[-1] if summary else out[-300:])


def restore():
    for name, path in FILES.items():
        path.write_text((PRISTINE / name).read_text())


def main():
    lines = []
    only = set(sys.argv[4].split(",")) if len(sys.argv) > 4 and sys.argv[4] else None
    if len(sys.argv) > 5 and sys.argv[5]:
        TESTS[:] = sys.argv[5].split(",")
    rc, failed, summary = run_tests()
    lines.append(f"baseline: rc={rc} {summary}")
    for name, fname, old, new in MUTATIONS:
        if only and not any(name.startswith(prefix) for prefix in only):
            continue
        restore()
        path = FILES[fname]
        text = path.read_text()
        if text.count(old) != 1:
            lines.append(f"{name}: NOT APPLIED (anchor count={text.count(old)})")
            continue
        path.write_text(text.replace(old, new))
        rc, failed, summary = run_tests()
        lines.append(f"{name}: rc={rc} {summary}")
        for item in failed:
            lines.append(f"    red: {item}")
    restore()
    rc, failed, summary = run_tests()
    lines.append(f"restored: rc={rc} {summary}")
    RESULTS.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
