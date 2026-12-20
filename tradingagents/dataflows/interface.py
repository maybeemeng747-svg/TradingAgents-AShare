import os
import threading

from .alpha_vantage_common import AlphaVantageRateLimitError
from .config import get_config
from .providers import build_default_registry

# Tools organized by category
TOOLS_CATEGORIES = {
    "core_stock_apis": {
        "description": "OHLCV stock price data",
        "tools": ["get_stock_data"],
    },
    "technical_indicators": {
        "description": "Technical analysis indicators",
        "tools": ["get_indicators"],
    },
    "fundamental_data": {
        "description": "Company fundamentals",
        "tools": [
            "get_fundamentals",
            "get_balance_sheet",
            "get_cashflow",
            "get_income_statement",
        ],
    },
    "news_data": {
        "description": "News and insider data",
        "tools": [
            "get_news",
            "get_global_news",
            "get_insider_transactions",
        ],
    },
    "realtime_data": {
        "description": "Real-time market quotes",
        "tools": ["get_realtime_quotes"],
    },
    "cn_market_data": {
        "description": "China A-share market sentiment and fund flow data",
        "tools": [
            "get_board_fund_flow",
            "get_individual_fund_flow",
            "get_lhb_detail",
            "get_zt_pool",
            "get_hot_stocks_xq",
            "get_announcements",  # [DATA-P0-603629] astock_source_fallback
            "get_margin_trading",  # [DATA-010] margin_trading_raw_evidence
            "get_research_report",  # [DATA-011] research_report_raw_evidence
            "get_ratings",  # [DATA-012] rating_raw_evidence
            "get_buybacks",  # [DATA-013] buyback_raw_evidence
        ],
    },
}

_registry = build_default_registry()

VENDOR_LIST = _registry.list_names()

# [N-003] cn_astock_raw_evidence: track which vendor last handled each method
_last_hit_vendor: dict[str, str] = {}
_thread_hit_vendors = threading.local()


def _thread_vendor_map() -> dict[str, str]:
    vendors = getattr(_thread_hit_vendors, "vendors", None)
    if vendors is None:
        vendors = {}
        _thread_hit_vendors.vendors = vendors
    return vendors


def _record_hit_vendor(method: str, vendor: str) -> None:
    # Keep the process-wide map for existing callers, while collection workers
    # consume the thread-local value so concurrent symbols cannot overwrite one
    # another's provenance.
    _last_hit_vendor[method] = vendor
    _thread_vendor_map()[method] = vendor


def get_last_hit_vendor(method: str) -> str:
    """Return the vendor name that most recently produced a successful hit for *method*."""
    return _last_hit_vendor.get(method, "")


def get_current_thread_hit_vendor(method: str) -> str:
    """Return the successful vendor recorded by this worker thread."""
    return _thread_vendor_map().get(method, "")


def clear_current_thread_hit_vendor(method: str | None = None) -> None:
    """Clear per-call provenance before a worker invokes a routed tool."""
    vendors = _thread_vendor_map()
    if method is None:
        vendors.clear()
    else:
        vendors.pop(method, None)


def _is_trace_enabled() -> bool:
    env_value = os.getenv("TA_TRACE")
    if env_value is not None:
        return env_value.strip().lower() in ("1", "true", "yes", "on")

    config = get_config()
    return bool(config.get("provider_trace", True))


def _trace(msg: str) -> None:
    if _is_trace_enabled():
        print(f"[provider-trace] {msg}", flush=True)


# [UPSTREAM-1208-005-R2] failure_texts_recognized
# cn_astock hands these back as plain strings when a source fails. Its other failure
# texts carry a [..]_FAILED marker and the other providers raise instead, so the router
# used to take these eight for data. Listed in both tables below: they send the router on
# to the next vendor, and when the whole chain has failed the last one is handed back so
# the caller keeps the reason (DataCollector._infer_source_status knows them too).
CN_ASTOCK_FAILURE_TEXTS = (
    "Balance sheet unavailable for ",
    "Cashflow unavailable for ",
    "Income statement unavailable for ",
    "News unavailable for ",
    "Global news unavailable: ",
    "Insider transactions unavailable for ",
    "Announcements unavailable for ",
    "cn_astock failed to fetch K-line for ",
)

_FAILURE_RESULT_PATTERNS = (
    "数据获取失败",
    "ProxyError",
    "ConnectionError",
    "Max retries exceeded",
    "Unable to connect",
    "暂不可用",
    "获取失败",
    "TimeoutError",
    "ConnectTimeout",
    "ReadTimeout",
    "LHB_FAILED",
    "BUYBACK_FAILED",
    "REPORT_FAILED",
    "RATINGS_FAILED",
    "FUND_FLOW_FAILED",
    "MARGIN_FAILED",
) + CN_ASTOCK_FAILURE_TEXTS

_STRUCTURED_FAILURE_MARKERS = (
    "[G-007] LHB_FAILED",
    "[DATA-011] REPORT_FAILED",
    "[DATA-012] RATINGS_FAILED",
    "[DATA-013] BUYBACK_FAILED",
    "[DATA-024] FUND_FLOW_FAILED",
    "[DATA-010] MARGIN_FAILED",
    "[DATA-015] ZT_POOL_FAILED",
) + CN_ASTOCK_FAILURE_TEXTS  # listed sentences too: handed back, the caller keeps the reason

_DEGRADED_RESULT_MARKERS = (
    "[DATA-024] FUND_FLOW_AGGREGATE_HAS_DATA",
)


def _is_failure_result(result) -> bool:
    if not isinstance(result, str):
        return False
    return any(p in result for p in _FAILURE_RESULT_PATTERNS)


def _is_degraded_result(result) -> bool:
    if not isinstance(result, str):
        return False
    return any(marker in result for marker in _DEGRADED_RESULT_MARKERS)


_TRACE_KEYS = ("symbol", "ticker", "start_date", "end_date", "curr_date", "indicator")


def _summarize_args(args: tuple, kwargs: dict) -> str:
    """格式化首参数（通常是 symbol）和常见日期/指标键，用于 trace 日志定位。"""
    parts = []
    if args:
        # 约定：所有 provider 方法首参数为 symbol/ticker
        parts.append(f"symbol={args[0]!r}")
        if len(args) >= 2:
            parts.append(f"arg2={args[1]!r}")
        if len(args) >= 3:
            parts.append(f"arg3={args[2]!r}")
    for k, v in kwargs.items():
        if k in _TRACE_KEYS:
            parts.append(f"{k}={v!r}")
    return " ".join(parts)


def get_category_for_method(method: str) -> str:
    """Get the category that contains the specified method."""
    for category, info in TOOLS_CATEGORIES.items():
        if method in info["tools"]:
            return category
    raise ValueError(f"Method '{method}' not found in any category")


def get_vendor(category: str, method: str = None) -> str:
    """Get configured vendor for category or tool method."""
    config = get_config()

    if method:
        tool_vendors = config.get("tool_vendors", {})
        if method in tool_vendors:
            return tool_vendors[method]

    return config.get("data_vendors", {}).get(category, "yfinance")


def _resolve_vendor_chain(method: str, configured_vendor: str) -> list[str]:
    configured = [v.strip() for v in configured_vendor.split(",") if v.strip()]
    fallback = configured.copy()

    for provider_name in _registry.list_names():
        if provider_name in fallback:
            continue
        provider = _registry.get(provider_name)
        # 占位 provider（如 cn_stub）不自动追加进 fallback chain，
        # 避免污染日志和兜底链；用户显式配置仍可强制使用。
        if getattr(provider, "is_placeholder", False):
            continue
        fallback.append(provider_name)

    return fallback


def route_to_vendor(method: str, *args, **kwargs):
    """Route method calls to provider implementations with fallback support."""
    category = get_category_for_method(method)
    vendor_config = get_vendor(category, method)
    fallback_vendors = _resolve_vendor_chain(method, vendor_config)
    args_summary = _summarize_args(args, kwargs)
    last_exc = None
    last_structured_failure = None
    degraded_result = None
    degraded_vendor = None
    _trace(
        f"method={method} {args_summary} category={category} "
        f"configured='{vendor_config}' chain={fallback_vendors}"
    )

    for vendor in fallback_vendors:
        provider = _registry.get(vendor)
        if provider is None:
            _trace(f"method={method} {args_summary} vendor={vendor} status=skip reason=not-registered")
            continue

        impl_func = getattr(provider, method, None)
        if impl_func is None:
            _trace(f"method={method} {args_summary} vendor={vendor} status=skip reason=not-implemented")
            continue

        try:
            result = impl_func(*args, **kwargs)
            if _is_failure_result(result):  # [DATA-P0-FUND-ROUTE] fund_flow_fallback_truth
                if isinstance(result, str) and any(
                    marker in result for marker in _STRUCTURED_FAILURE_MARKERS
                ):
                    last_structured_failure = result
                _trace(
                    f"method={method} {args_summary} vendor={vendor} status=fallback "
                    f"reason=failure-string-detected"
                )
                continue
            if _is_degraded_result(result):
                if degraded_result is None:
                    degraded_result = result
                    degraded_vendor = vendor
                _trace(
                    f"method={method} {args_summary} vendor={vendor} status=fallback "
                    "reason=degraded-result"
                )
                continue
            _record_hit_vendor(method, vendor)  # [N-003] cn_astock_raw_evidence
            _trace(f"method={method} {args_summary} vendor={vendor} status=hit")
            return result
        except (AlphaVantageRateLimitError, NotImplementedError) as exc:
            last_exc = exc
            # Try next provider for transient/routing issues or placeholder providers.
            _trace(
                f"method={method} {args_summary} vendor={vendor} status=fallback "
                f"reason={type(exc).__name__}: {exc}"
            )
            continue
        except Exception as exc:
            # Provider-specific runtime/parsing errors (e.g., schema changes, KeyError)
            # should not terminate the full chain; fall through to next vendor.
            last_exc = exc
            _trace(
                f"method={method} {args_summary} vendor={vendor} status=fallback "
                f"reason={type(exc).__name__}: {exc}"
            )
            continue

    if degraded_result is not None:
        _record_hit_vendor(method, degraded_vendor)
        _trace(
            f"method={method} {args_summary} vendor={degraded_vendor} "
            "status=degraded-hit"
        )
        return degraded_result

    if last_structured_failure is not None:
        _trace(
            f"method={method} {args_summary} status=failed "
            f"reason=structured-provider-failure"
        )
        return last_structured_failure

    _trace(f"method={method} {args_summary} status=failed reason=no-available-vendor")
    if last_exc is not None:
        raise RuntimeError(
            f"No available vendor for method '{method}'. "
            f"Configured chain: {fallback_vendors}. "
            f"Last error: {type(last_exc).__name__}: {last_exc}"
        ) from last_exc
    raise RuntimeError(
        f"No available vendor for method '{method}'. "
        f"Configured chain: {fallback_vendors}"
    )
