"""
Backtest service — runs historical analysis for a symbol across a date range
and compares each decision against subsequent price performance.

Design: completely non-invasive. Reuses existing TradingAgentsGraph.propagate()
without touching any existing code.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

# ──────────────────────────────────────────────────────────────────────────────
# In-memory store (no additional DB table — results stored as JSON in the job)
# ──────────────────────────────────────────────────────────────────────────────
_backtest_jobs: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()

# [UPSTREAM-1208-001] backtest_submit_fix
# 单个回测任务的采样交易日数量上限：每个采样日都要跑一次完整分析。
MAX_BACKTEST_DATES = 30


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _set(job_id: str, /, **kwargs: Any) -> None:  # [UPSTREAM-1208-001] backtest_submit_fix
    with _lock:
        if job_id not in _backtest_jobs:
            _backtest_jobs[job_id] = {}
        _backtest_jobs[job_id].update(kwargs)


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    return _backtest_jobs.get(job_id)


def list_jobs() -> List[Dict[str, Any]]:
    with _lock:
        return sorted(_backtest_jobs.values(), key=lambda j: j.get("created_at", ""), reverse=True)


def delete_job(job_id: str) -> bool:
    with _lock:
        if job_id in _backtest_jobs:
            del _backtest_jobs[job_id]
            return True
        return False


# ──────────────────────────────────────────────────────────────────────────────
# Trading-day utilities (lightweight — no exchange dependency)
# ──────────────────────────────────────────────────────────────────────────────

def _get_trading_dates(start: str, end: str, interval_days: int) -> List[str]:
    """Return a list of weekday dates between start and end, sampled every interval_days."""
    if interval_days < 1:  # [UPSTREAM-1208-001] backtest_submit_fix
        raise ValueError(f"interval_days 必须不小于 1，当前值 {interval_days}")
    fmt = "%Y-%m-%d"
    cur = datetime.strptime(start, fmt)
    end_dt = datetime.strptime(end, fmt)
    dates = []
    # [UPSTREAM-1208-001] backtest_submit_fix
    # 采样日的星期模式最多 7 步一循环：若走了 7*(MAX_BACKTEST_DATES+1) 步还没
    # 触发上面的越界抛出，说明模式里没有工作日（如周末起点 + 7 的倍数间隔，
    # 采样日永远落不到周一至周五），继续走也产出不了采样日，直接停。
    max_steps = 7 * (MAX_BACKTEST_DATES + 1)
    steps = 0
    while cur <= end_dt:
        if cur.weekday() < 5:  # Mon–Fri only
            # [UPSTREAM-1208-001] backtest_submit_fix
            # 越界即抛：恰好 MAX_BACKTEST_DATES 个采样日被接受，第
            # MAX_BACKTEST_DATES+1 个采样日立即拒绝，不再继续枚举。
            if len(dates) >= MAX_BACKTEST_DATES:
                raise ValueError(
                    f"采样交易日数量超过上限 {MAX_BACKTEST_DATES}，"
                    "请缩小日期范围或加大采样间隔"
                )
            dates.append(cur.strftime(fmt))
        steps += 1
        if steps > max_steps:
            # 走满 217 步仍无越界，dates 必为空列表，返回值语义与跑完整个区间一致。
            break
        cur += timedelta(days=interval_days)
    return dates


def _validate_submit_args(
    symbol: str,
    start_date: str,
    end_date: str,
    hold_days: int,
    sample_interval: int,
) -> List[str]:  # [UPSTREAM-1208-001] backtest_submit_fix
    """校验回测提交参数，返回采样到的交易日列表；任一项不合法抛 ValueError。"""
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol 必须是非空字符串（不能是空白）")

    fmt = "%Y-%m-%d"
    for name, value in (("start_date", start_date), ("end_date", end_date)):
        if not isinstance(value, str):
            raise ValueError(f"{name} 必须是 YYYY-MM-DD 格式的字符串，例如 2026-01-05")
        try:
            parsed = datetime.strptime(value, fmt)
        except ValueError:
            raise ValueError(f"{name} 格式不合法，必须是 YYYY-MM-DD，例如 2026-01-05") from None
        if parsed.strftime(fmt) != value:
            raise ValueError(f"{name} 格式不合法，必须是 YYYY-MM-DD，例如 2026-01-05")

    if start_date > end_date:
        raise ValueError(f"start_date 不能晚于 end_date（当前 {start_date} > {end_date}）")

    for name, value in (("hold_days", hold_days), ("sample_interval", sample_interval)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} 必须是 1 到 365 之间的整数")
        if not 1 <= value <= 365:
            raise ValueError(f"{name} 必须是 1 到 365 之间的整数，当前值 {value}")

    # [UPSTREAM-1208-001] backtest_submit_fix
    # 采样日数量上限由 _get_trading_dates 在循环内越界即抛（恰好上限个被接受，
    # 第 MAX_BACKTEST_DATES+1 个采样日才拒绝），这里不再枚举后计数。
    return _get_trading_dates(start_date, end_date, sample_interval)


def _get_price_after(symbol: str, base_date: str, hold_days: int) -> Optional[float]:
    """Fetch closing price hold_days trading days after base_date using akshare."""
    try:
        import akshare as ak
        from tradingagents.dataflows.interface import route_to_vendor
        import pandas as pd

        fmt = "%Y-%m-%d"
        start_dt = datetime.strptime(base_date, fmt)
        # Fetch data starting from base_date + 1 day, extend window for hold_days
        fetch_start = (start_dt + timedelta(days=1)).strftime(fmt)
        fetch_end = (start_dt + timedelta(days=hold_days + 30)).strftime(fmt)

        csv_data = route_to_vendor("get_stock_data", symbol, fetch_start, fetch_end)
        if not csv_data:
            return None

        df = pd.read_csv(pd.io.common.StringIO(csv_data))
        # Find column for close price
        close_cols = [c for c in df.columns if "close" in c.lower() or "收盘" in c]
        date_cols = [c for c in df.columns if "date" in c.lower() or "日期" in c or "time" in c.lower()]
        if not close_cols or not date_cols:
            return None

        df = df.sort_values(date_cols[0]).reset_index(drop=True)
        if len(df) < hold_days:
            hold_days = len(df) - 1
        if hold_days < 1:
            return None
        return float(df[close_cols[0]].iloc[hold_days - 1])
    except Exception:
        return None


def _get_price_on(symbol: str, date: str) -> Optional[float]:
    """Fetch closing price on or just before date."""
    try:
        from tradingagents.dataflows.interface import route_to_vendor
        import pandas as pd

        fmt = "%Y-%m-%d"
        start = (datetime.strptime(date, fmt) - timedelta(days=5)).strftime(fmt)
        csv_data = route_to_vendor("get_stock_data", symbol, start, date)
        if not csv_data:
            return None
        df = pd.read_csv(pd.io.common.StringIO(csv_data))
        close_cols = [c for c in df.columns if "close" in c.lower() or "收盘" in c]
        date_cols = [c for c in df.columns if "date" in c.lower() or "日期" in c or "time" in c.lower()]
        if not close_cols or not date_cols:
            return None
        df = df.sort_values(date_cols[0]).reset_index(drop=True)
        return float(df[close_cols[0]].iloc[-1])
    except Exception:
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Core backtest runner
# ──────────────────────────────────────────────────────────────────────────────

def _run_single_analysis(symbol: str, trade_date: str, selected_analysts: List[str], config: Dict[str, Any]) -> Dict[str, Any]:
    """Run one full analysis without SSE. Returns final state dict."""
    from tradingagents.graph.trading_graph import TradingAgentsGraph
    from tradingagents.dataflows.config import set_config

    set_config(config)
    graph = TradingAgentsGraph(
        selected_analysts=selected_analysts,
        debug=False,
        config=config,
    )
    final_state, _ = graph.propagate(symbol, trade_date)
    decision_raw = final_state.get("final_trade_decision", "")
    decision = graph.process_signal(decision_raw)
    return {
        "final_trade_decision": decision_raw,
        "decision": decision,
    }


def _classify_decision(decision: str) -> str:
    """Classify decision as BUY / SELL / HOLD."""
    d = decision.upper()
    if any(k in d for k in ["BUY", "增持", "买入", "BULLISH"]):
        return "BUY"
    if any(k in d for k in ["SELL", "减持", "卖出", "BEARISH"]):
        return "SELL"
    return "HOLD"


def _compute_stats(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute win rate and average return from backtest records."""
    trades = [r for r in records if r.get("action") in ("BUY", "SELL") and r.get("return_pct") is not None]
    if not trades:
        return {"total_signals": 0, "win_rate": None, "avg_return_pct": None, "best_return_pct": None, "worst_return_pct": None}

    wins = 0
    returns = []
    for t in trades:
        ret = t["return_pct"]
        returns.append(ret)
        # Win = positive return for BUY, negative return for SELL
        if t["action"] == "BUY" and ret > 0:
            wins += 1
        elif t["action"] == "SELL" and ret < 0:
            wins += 1

    return {
        "total_signals": len(trades),
        "win_rate": round(wins / len(trades) * 100, 1),
        "avg_return_pct": round(sum(returns) / len(returns), 2),
        "best_return_pct": round(max(returns), 2),
        "worst_return_pct": round(min(returns), 2),
    }


def _run_backtest(job_id: str, symbol: str, start_date: str, end_date: str,
                  selected_analysts: List[str], hold_days: int, sample_interval: int,
                  config: Dict[str, Any]) -> None:
    """Background thread: run backtest and store results."""
    _set(job_id, status="running", started_at=_utcnow_iso())

    try:  # [UPSTREAM-1208-001] backtest_submit_fix
        dates = _get_trading_dates(start_date, end_date, sample_interval)
        total = len(dates)
        _set(job_id, total_dates=total, completed_dates=0, records=[], error=None)

        records: List[Dict[str, Any]] = []

        for i, trade_date in enumerate(dates):
            record: Dict[str, Any] = {"date": trade_date, "action": "HOLD", "return_pct": None, "error": None}
            try:
                analysis = _run_single_analysis(symbol, trade_date, selected_analysts, config)
                action = _classify_decision(analysis["decision"])
                record["action"] = action
                record["decision_summary"] = analysis["final_trade_decision"][:200] if analysis.get("final_trade_decision") else ""

                if action in ("BUY", "SELL"):
                    entry_price = _get_price_on(symbol, trade_date)
                    exit_price = _get_price_after(symbol, trade_date, hold_days)
                    if entry_price and exit_price and entry_price > 0:
                        raw_return = (exit_price - entry_price) / entry_price * 100
                        record["entry_price"] = round(entry_price, 2)
                        record["exit_price"] = round(exit_price, 2)
                        record["return_pct"] = round(raw_return if action == "BUY" else -raw_return, 2)
            except Exception as exc:
                record["error"] = str(exc)[:200]

            records.append(record)
            _set(job_id, completed_dates=i + 1, records=list(records))

        stats = _compute_stats(records)
        _set(job_id,
             status="completed",
             finished_at=_utcnow_iso(),
             records=records,
             stats=stats)
    except Exception as exc:
        _set(job_id, status="failed", error=str(exc)[:300], finished_at=_utcnow_iso())


def submit(
    symbol: str,
    start_date: str,
    end_date: str,
    selected_analysts: List[str],
    hold_days: int,
    sample_interval: int,
    config: Dict[str, Any],
) -> str:
    """Submit a backtest job. Returns job_id."""
    dates = _validate_submit_args(  # [UPSTREAM-1208-001] backtest_submit_fix
        symbol, start_date, end_date, hold_days, sample_interval
    )
    job_id = uuid4().hex
    _set(job_id,
         job_id=job_id,
         symbol=symbol,
         start_date=start_date,
         end_date=end_date,
         selected_analysts=selected_analysts,
         hold_days=hold_days,
         sample_interval=sample_interval,
         status="pending",
         created_at=_utcnow_iso(),
         total_dates=len(dates),
         completed_dates=0,
         records=[],
         stats=None,
         error=None)

    thread = threading.Thread(
        target=_run_backtest,
        args=(job_id, symbol, start_date, end_date, selected_analysts, hold_days, sample_interval, config),
        daemon=True,
    )
    thread.start()
    return job_id
