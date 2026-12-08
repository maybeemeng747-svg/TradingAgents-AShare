# [UPSTREAM-1208-001] backtest_submit_fix
"""Regression tests: _set() must accept a positional job_id together with a
job_id keyword, so submit() can store job_id inside the job dict without
raising TypeError (UPSTREAM-1208-001).

Also covers the follow-up hardening from the first independent review:
submit()-level argument validation, MAX_BACKTEST_DATES, and _run_backtest
turning unexpected exceptions into status=failed with a non-empty error."""

import pytest
from fastapi.testclient import TestClient

from api.services import backtest_service


# ---------------------------------------------------------------------------
# Service layer — _set() positional/keyword job_id
# ---------------------------------------------------------------------------

def test_set_accepts_positional_job_id_and_job_id_kwarg(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    backtest_service._set("abc", job_id="abc", status="pending")
    job = backtest_service._backtest_jobs["abc"]
    assert job["job_id"] == "abc"
    assert job["status"] == "pending"


def test_submit_registers_pending_job_without_typeerror(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    # No-op recorder: the daemon thread must never run a real backtest or
    # touch any model/data API.
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    job_id = backtest_service.submit(
        "600519.SH", "2026-01-05", "2026-01-06", ["market"], 5, 1, {}
    )
    assert isinstance(job_id, str)
    assert job_id != ""
    job = backtest_service.get_job(job_id)
    assert job is not None
    assert job["job_id"] == job_id
    assert job["symbol"] == "600519.SH"
    assert job["status"] == "pending"
    assert job["records"] == []
    assert job["stats"] is None


# ---------------------------------------------------------------------------
# Service layer — submit() argument validation
# ---------------------------------------------------------------------------

INVALID_SUBMIT_ARGS = [
    # sample_interval: 0 would dead-loop _get_trading_dates if validation were
    # skipped; here submit() must reject it before any date sampling happens.
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], 5, 0,
                 id="interval_0"),
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], 5, -1,
                 id="interval_negative"),
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], 5, 366,
                 id="interval_366"),
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], 5, True,
                 id="interval_bool"),
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], 0, 7,
                 id="hold_days_0"),
    pytest.param("600519.SH", "2026-01-05", "2026-03-30", ["market"], -1, 7,
                 id="hold_days_negative"),
    pytest.param("600519.SH", "not-a-date", "2026-03-30", ["market"], 5, 7,
                 id="bad_date"),
    pytest.param("600519.SH", "2026-01-05", "2026/01/05", ["market"], 5, 7,
                 id="slash_date"),
    pytest.param("600519.SH", "2026-1-5", "2026-03-30", ["market"], 5, 7,
                 id="unpadded_date"),
    pytest.param("600519.SH", "2026-03-30", "2026-01-05", ["market"], 5, 7,
                 id="reversed_range"),
    pytest.param("   ", "2026-01-05", "2026-03-30", ["market"], 5, 7,
                 id="blank_symbol"),
    # 37 years at interval 1 → far more sampled days than MAX_BACKTEST_DATES.
    pytest.param("600519.SH", "1990-01-01", "2026-12-31", ["market"], 5, 1,
                 id="too_many_dates"),
]


@pytest.mark.parametrize(
    "symbol,start_date,end_date,analysts,hold_days,sample_interval",
    INVALID_SUBMIT_ARGS,
)
def test_submit_invalid_args_rejected_before_registration(
    monkeypatch, symbol, start_date, end_date, analysts, hold_days, sample_interval
):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    thread_calls = []
    monkeypatch.setattr(
        backtest_service, "_run_backtest",
        lambda *args, **kwargs: thread_calls.append(args),
    )
    with pytest.raises(ValueError):
        backtest_service.submit(
            symbol, start_date, end_date, analysts, hold_days, sample_interval, {}
        )
    # 校验失败：什么都不登记、不起线程。
    assert backtest_service._backtest_jobs == {}
    assert thread_calls == []


def test_submit_registers_actual_sampled_total_dates(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    # 2026-01-05 至 2026-03-30、间隔 7：恰好 13 个采样日（每周一，共 13 周）。
    job_id = backtest_service.submit(
        "600519.SH", "2026-01-05", "2026-03-30", ["market"], 5, 7, {}
    )
    job = backtest_service.get_job(job_id)
    assert job["total_dates"] == 13


def test_get_trading_dates_rejects_interval_below_one(monkeypatch):
    with pytest.raises(ValueError):
        backtest_service._get_trading_dates("2026-01-05", "2026-01-06", 0)


@pytest.mark.parametrize(
    "sample_interval", [1, 365], ids=["extreme_span_1", "extreme_span_365"]
)
def test_submit_extreme_span_rejected_fast(monkeypatch, sample_interval):
    # 0001-01-01 至 9999-12-31：越界即抛让这种极端跨度在几十个采样日内结束，
    # 而不是先空转三百多万次再拒绝。不做计时断言，正常时间内跑完即是证据。
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    thread_calls = []
    monkeypatch.setattr(
        backtest_service, "_run_backtest",
        lambda *args, **kwargs: thread_calls.append(args),
    )
    with pytest.raises(ValueError):
        backtest_service.submit(
            "600519.SH", "0001-01-01", "9999-12-31", ["market"], 5, sample_interval, {}
        )
    assert backtest_service._backtest_jobs == {}
    assert thread_calls == []


def test_submit_accepts_boundary_30_dates(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    # 2026-01-05 至 2026-07-27、间隔 7：恰好 30 个周一采样日，等于上限，被接受。
    job_id = backtest_service.submit(
        "600519.SH", "2026-01-05", "2026-07-27", ["market"], 5, 7, {}
    )
    job = backtest_service.get_job(job_id)
    assert job["total_dates"] == 30


def test_submit_rejects_boundary_31st_date(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    # 结束日期再推 7 天 → 第 31 个采样日（2026-08-03，周一），立即拒绝。
    with pytest.raises(ValueError):
        backtest_service.submit(
            "600519.SH", "2026-01-05", "2026-08-03", ["market"], 5, 7, {}
        )
    assert backtest_service._backtest_jobs == {}


def test_weekend_start_interval_7_extreme_span_returns_empty(monkeypatch):
    # 0001-01-01 在 Python datetime 里是周一（间隔 7 会采样到周一并触发越界抛出），
    # 改用确认为周六的 0001-01-06：间隔 7 时采样日永远落在周六，一个工作日都
    # 收不到，日期上限判断永远不触发；步数上限让循环在 217 步内停下并返回空列表，
    # submit() 正常受理且 total_dates == 0。不做计时断言。
    assert backtest_service._get_trading_dates("0001-01-06", "9999-12-31", 7) == []
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    job_id = backtest_service.submit(
        "600519.SH", "0001-01-06", "9999-12-31", ["market"], 5, 7, {}
    )
    job = backtest_service.get_job(job_id)
    assert job["total_dates"] == 0
    assert job["status"] == "pending"


# ---------------------------------------------------------------------------
# Service layer — _run_backtest turns unexpected exceptions into failed
# ---------------------------------------------------------------------------

def test_run_backtest_marks_failed_on_unparseable_end_date(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    # Direct call: no thread involved, nothing touches a model or data API.
    backtest_service._run_backtest(
        "job-bad-end", "600519.SH", "2026-01-05", "not-a-date", ["market"], 5, 7, {}
    )
    job = backtest_service.get_job("job-bad-end")
    assert job["status"] == "failed"
    assert job["error"]
    assert job["finished_at"]


def test_run_backtest_marks_failed_when_compute_stats_raises(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(
        backtest_service, "_run_single_analysis",
        lambda *args, **kwargs: {"decision": "BUY", "final_trade_decision": "BUY"},
    )
    monkeypatch.setattr(backtest_service, "_get_price_on", lambda *args, **kwargs: 10.0)
    monkeypatch.setattr(backtest_service, "_get_price_after", lambda *args, **kwargs: 11.0)

    def _boom(records):
        raise RuntimeError("stats exploded")

    monkeypatch.setattr(backtest_service, "_compute_stats", _boom)
    backtest_service._run_backtest(
        "job-stats", "600519.SH", "2026-01-05", "2026-01-19", ["market"], 5, 7, {}
    )
    job = backtest_service.get_job("job-stats")
    assert job["status"] == "failed"
    assert "stats exploded" in job["error"]


# ---------------------------------------------------------------------------
# API layer — POST /v1/backtest maps invalid input to 422
# ---------------------------------------------------------------------------

def _get_client() -> TestClient:
    from api.main import app
    return TestClient(app, raise_server_exceptions=False)


def _auth(client: TestClient) -> str:
    """Register a test user and return a valid JWT token (same flow as test_api_smoke)."""
    from api.database import init_db

    init_db()  # same bootstrap as smoke's _auth_unique; this file may run standalone
    r = client.post("/v1/auth/request-code", json={"email": "apitest@test.com"})
    code = r.json()["dev_code"]
    r2 = client.post("/v1/auth/verify-code", json={"email": "apitest@test.com", "code": code})
    return r2.json()["access_token"]


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(
            {"symbol": "600519.SH", "start_date": "2026-01-05", "end_date": "2026-03-30",
             "hold_days": 5, "sample_interval": 0},
            id="api_interval_0",
        ),
        pytest.param(
            {"symbol": "600519.SH", "start_date": "2026-1-5", "end_date": "2026-03-30",
             "hold_days": 5, "sample_interval": 7},
            id="api_bad_date",
        ),
        pytest.param(
            {"symbol": "600519.SH", "start_date": "2026-03-30", "end_date": "2026-01-05",
             "hold_days": 5, "sample_interval": 7},
            id="api_reversed_range",
        ),
        pytest.param(
            {"symbol": "600519.SH", "start_date": "1990-01-01", "end_date": "2026-12-31",
             "hold_days": 5, "sample_interval": 1},
            id="api_too_many_dates",
        ),
        pytest.param(
            {"symbol": "   ", "start_date": "2026-01-05", "end_date": "2026-03-30",
             "hold_days": 5, "sample_interval": 7},
            id="api_blank_symbol",
        ),
    ],
)
def test_submit_backtest_invalid_request_returns_422(monkeypatch, payload):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    client = _get_client()
    token = _auth(client)
    r = client.post(
        "/v1/backtest",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 422
    # 校验失败：后端不登记任务、不起线程。
    assert backtest_service._backtest_jobs == {}


def test_submit_backtest_valid_request_returns_job_id(monkeypatch):
    monkeypatch.setattr(backtest_service, "_backtest_jobs", {})
    monkeypatch.setattr(backtest_service, "_run_backtest", lambda *args, **kwargs: None)
    client = _get_client()
    token = _auth(client)
    r = client.post(
        "/v1/backtest",
        json={"symbol": "600519.SH", "start_date": "2026-01-05", "end_date": "2026-03-30",
              "hold_days": 5, "sample_interval": 7},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body.get("job_id")
    job = backtest_service.get_job(body["job_id"])
    assert job is not None
    assert job["status"] == "pending"
