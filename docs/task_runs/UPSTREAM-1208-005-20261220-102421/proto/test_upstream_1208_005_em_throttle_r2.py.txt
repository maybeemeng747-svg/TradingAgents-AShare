"""[UPSTREAM-1208-005] em_throttle — every Eastmoney request of cn_astock_provider goes
through ``_em_get``, which lets requests through 1.1–1.5 s apart and backs off on a 429 or
a 403; a refusal that persists is raised, never handed back as if it were an answer.

The clock, the sleep and the jitter draw are replaced with fakes here (conftest has already
made the sleep a no-op for the rest of the suite). No test opens a connection: the
transport is replaced at ``requests.get`` and ``requests.Session``, the seams the provider
tests already use.
"""
from __future__ import annotations

import ast
import random
import re
import time
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
import requests

import tradingagents.dataflows.providers.cn_astock_provider as provider

URL = "https://push2.eastmoney.com/api/qt/stock/get"
REPORTS_URL = "https://reportapi.eastmoney.com/report/list"
PROVIDER_FILE = Path(provider.__file__)
# The module's own clock, sleep and jitter draw, read while this file is collected — before
# conftest has replaced the sleep for any test.
MODULE_CLOCK, MODULE_SLEEP, MODULE_UNIFORM = provider._em_clock, provider._em_sleep, provider._em_uniform


class _Clock:
    """A clock the test moves: sleeping advances it and records the wait."""

    def __init__(self) -> None:
        self.now = 0.0
        self.waits: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


class _Parked(Exception):
    """Raised by a fake sleep: the thread asked to be woken later and stops here."""


def _response(status: int) -> MagicMock:
    response = MagicMock(name=f"response_{status}")
    response.status_code = status
    return response


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    clock = _Clock()
    monkeypatch.setattr(provider, "_em_next_at", 0.0)
    monkeypatch.setattr(provider, "_em_clock", clock.monotonic)
    monkeypatch.setattr(provider, "_em_sleep", clock.sleep)
    return clock


def _transport(monkeypatch, clock: _Clock, answers, calls: list) -> None:
    """Replace ``requests.get``; ``answers`` is one response or one per call, an Exception
    being raised. Each call is recorded as (clock time, url, kwargs)."""

    def get(url, **kwargs):
        calls.append((clock.now, url, kwargs))
        answer = answers[len(calls) - 1] if isinstance(answers, list) else answers
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(provider.requests, "get", get)


# ── the pace ──


class TestPace:
    def test_the_first_request_waits_for_nothing(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)

        assert clock.waits == []
        assert len(calls) == 1

    @pytest.mark.parametrize("draw", [0.1, 0.3, 0.5])
    def test_back_to_back_requests_are_let_through_one_interval_plus_the_jitter_apart(self, clock, monkeypatch, draw):
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: draw)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        for _ in range(3):
            provider._em_get(URL)

        starts = [c[0] for c in calls]
        gap = 1.0 + draw
        assert starts == pytest.approx([0.0, gap, 2 * gap])
        assert clock.waits == pytest.approx([gap, gap])

    def test_every_gap_falls_between_1_1_and_1_5_seconds(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_em_uniform", random.uniform)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        for _ in range(60):
            provider._em_get(URL)

        starts = [c[0] for c in calls]
        gaps = [later - earlier for earlier, later in zip(starts, starts[1:])]
        assert len(gaps) == 59
        assert min(gaps) >= 1.1 - 1e-9
        assert max(gaps) <= 1.5 + 1e-9
        assert len({round(gap, 6) for gap in gaps}) > 1  # the jitter does vary

    def test_the_jitter_is_drawn_from_the_stated_range(self, clock, monkeypatch):
        seen = []
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: seen.append((low, high)) or 0.3)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)

        assert seen == [(0.1, 0.5)]
        assert provider._EM_MIN_INTERVAL == 1.0
        assert provider._EM_JITTER == (0.1, 0.5)

    def test_a_request_that_comes_later_waits_for_nothing(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)
        provider._em_get(URL)
        clock.now += 10.0

        provider._em_get(URL)

        assert [c[0] for c in calls] == [0.0, 10.0]
        assert clock.waits == []


# ── threads ──


class TestThreads:
    def _install(self, monkeypatch) -> dict:
        """A clock the test moves by hand, at one instant; returns the dict holding it."""
        state = {"now": 0.0}
        monkeypatch.setattr(provider, "_em_next_at", 0.0)
        monkeypatch.setattr(provider, "_em_clock", lambda: state["now"])
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        return state

    def test_threads_that_wake_together_are_still_let_through_one_per_interval(self, monkeypatch):
        """Three threads ask at one instant. The first is let through; the other two are
        parked until the interval has passed, so they wake together. They are still let
        through one per interval, because each reads the clock and the queue again after
        sleeping — also when the clock has jumped and they wake long after they meant to."""
        state = self._install(monkeypatch)
        parked, waits, let_through = [], [], []

        def park(seconds):
            waits.append(seconds)
            raise _Parked

        monkeypatch.setattr(provider, "_em_sleep", park)

        def thread(name):
            try:
                provider._em_wait()
            except _Parked:
                parked.append(name)
                return
            let_through.append((name, state["now"]))

        thread("first")
        thread("second")
        thread("third")
        assert let_through == [("first", 0.0)]
        assert parked == ["second", "third"]
        assert waits == pytest.approx([1.3, 1.3])

        state["now"] = 10.0  # the clock jumps: both wake now, long after they meant to
        thread("second")
        thread("third")
        assert let_through == [("first", 0.0), ("second", 10.0)]
        assert parked == ["second", "third", "third"]
        assert waits == pytest.approx([1.3, 1.3, 1.3])

        state["now"] = 11.3
        thread("third")
        assert let_through == [("first", 0.0), ("second", 10.0), ("third", 11.3)]

    def test_a_start_is_granted_with_the_lock_held(self, monkeypatch):
        seen = []
        self._install(monkeypatch)

        def uniform(low, high):
            seen.append(provider._em_lock.locked())
            return 0.3

        monkeypatch.setattr(provider, "_em_uniform", uniform)
        provider._em_wait()

        assert seen == [True]

    def test_sleeping_happens_with_the_lock_free(self, monkeypatch):
        seen = []
        self._install(monkeypatch)

        def sleep(seconds):
            seen.append(provider._em_lock.locked())
            raise _Parked

        monkeypatch.setattr(provider, "_em_sleep", sleep)
        provider._em_wait()
        with pytest.raises(_Parked):
            provider._em_wait()

        assert seen == [False]

    def test_a_thread_that_wakes_early_waits_out_the_rest(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        ends_early = [True]

        def sleep(seconds):
            if ends_early[0]:  # the first sleep ends halfway through
                ends_early[0] = False
                clock.waits.append(seconds)
                clock.now += seconds / 2
            else:
                clock.sleep(seconds)

        monkeypatch.setattr(provider, "_em_sleep", sleep)
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider._em_get(URL)
        provider._em_get(URL)

        assert [c[0] for c in calls] == pytest.approx([0.0, 1.3])
        assert clock.waits == pytest.approx([1.3, 0.65])


# ── a 429 or a 403 ──


class TestBackoff:
    @pytest.mark.parametrize("status", [429, 403])
    def test_a_limited_answer_is_asked_again_after_a_backoff(self, clock, monkeypatch, status):
        refused, answered = _response(status), _response(200)
        calls = []
        _transport(monkeypatch, clock, [refused, answered], calls)

        assert provider._em_get(URL) is answered

        assert len(calls) == 2
        assert clock.waits == pytest.approx([2.0])

    @pytest.mark.parametrize("status", [429, 403])
    def test_the_backoff_grows_and_a_refusal_that_persists_is_raised(self, clock, monkeypatch, status):
        answers = [_response(status), _response(status), _response(status)]
        calls = []
        _transport(monkeypatch, clock, answers, calls)

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(URL)

        assert str(raised.value) == f"Eastmoney answered {status} 3 times in a row: {URL}"
        assert raised.value.response is answers[-1]
        assert len(calls) == 3
        assert clock.waits == pytest.approx(list(provider._EM_BACKOFF_SECONDS))
        assert list(provider._EM_BACKOFF_SECONDS) == [2.0, 4.0]

    def test_a_retry_keeps_the_pace_too(self, clock, monkeypatch):
        monkeypatch.setattr(provider, "_EM_BACKOFF_SECONDS", (0.5,))
        monkeypatch.setattr(provider, "_em_uniform", lambda low, high: 0.3)
        calls = []
        _transport(monkeypatch, clock, [_response(429), _response(200)], calls)

        provider._em_get(URL)

        # first start at 0.0, back-off 0.5 s, and the retry still waits for its 1.3 s slot
        assert [c[0] for c in calls] == pytest.approx([0.0, 1.3])
        assert clock.waits == pytest.approx([0.5, 0.8])

    @pytest.mark.parametrize("status", [200, 404, 500, 503])
    def test_every_other_answer_is_returned_without_asking_again(self, clock, monkeypatch, status):
        calls = []
        _transport(monkeypatch, clock, _response(status), calls)

        assert provider._em_get(URL).status_code == status

        assert len(calls) == 1
        assert clock.waits == []

    def test_an_answer_without_a_status_is_returned_as_received(self, clock, monkeypatch):
        bare = object()
        calls = []
        _transport(monkeypatch, clock, bare, calls)

        assert provider._em_get(URL) is bare

        assert len(calls) == 1
        assert clock.waits == []

    def test_a_transport_error_is_raised_at_once_and_not_asked_again(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, ConnectionError("refused"), calls)

        with pytest.raises(ConnectionError, match="refused"):
            provider._em_get(URL)

        assert len(calls) == 1
        assert clock.waits == []


# ── sessions and arguments ──


class TestSessionAndArguments:
    def test_a_session_request_is_sent_by_that_session_and_paced_the_same(self, clock, monkeypatch):
        session = MagicMock()
        session.get.return_value = _response(200)
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        provider._em_get(REPORTS_URL, session=session, params={"pageNo": "1"}, timeout=30)
        provider._em_get(REPORTS_URL, session=session, params={"pageNo": "1"}, timeout=30)

        expected = call(REPORTS_URL, params={"pageNo": "1"}, timeout=30)
        assert session.get.call_args_list == [expected, expected]
        assert len(clock.waits) == 1
        assert 1.1 <= clock.waits[0] <= 1.5

    def test_a_session_shown_a_429_is_asked_again_too(self, clock, monkeypatch):
        session = MagicMock()
        refused, answered = _response(429), _response(200)
        session.get.side_effect = [refused, answered]
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        assert provider._em_get(REPORTS_URL, session=session, timeout=30) is answered

        assert session.get.call_count == 2
        assert clock.waits == pytest.approx([2.0])

    def test_a_session_that_keeps_refusing_raises_too(self, clock, monkeypatch):
        session = MagicMock()
        refused = _response(403)
        session.get.return_value = refused
        monkeypatch.setattr(provider.requests, "get", MagicMock(side_effect=AssertionError("requests.get used")))

        with pytest.raises(requests.HTTPError) as raised:
            provider._em_get(REPORTS_URL, session=session, timeout=30)

        assert raised.value.response is refused
        assert session.get.call_count == 3
        assert clock.waits == pytest.approx([2.0, 4.0])

    def test_arguments_reach_the_transport_untouched(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)
        kwargs = {
            "params": {"ut": "x"},
            "headers": {"User-Agent": "ua"},
            "timeout": 15,
            "proxies": {"http": None, "https": None},
        }
        url = "https://push2ex.eastmoney.com/getTopicZTPool"

        provider._em_get(url, **kwargs)

        assert len(calls) == 1
        assert calls[0][1] == url
        assert calls[0][2] == kwargs


# ── the provider's own methods ──

# The body the first review used: JSON, so a caller that reads the body without looking at
# the status would take it for an answer.
REFUSAL_BODY = {"code": 403, "message": "forbidden"}


def _refusing_transport(monkeypatch, status: int, body: str) -> list:
    """Every request, with or without a session, is answered with the same refusal — its
    body JSON, or not JSON at all. Returns the list the URLs asked for land in."""
    refused = MagicMock(name=f"refused_{status}")
    refused.status_code = status
    if body == "json":
        refused.json.return_value = REFUSAL_BODY
    else:
        refused.json.side_effect = ValueError("Expecting value: line 1 column 1 (char 0)")
    asked = []

    def get(url, **kwargs):
        asked.append(url)
        return refused

    session = MagicMock()
    session.get.side_effect = get
    monkeypatch.setattr(provider.requests, "get", get)
    monkeypatch.setattr(provider.requests, "Session", MagicMock(return_value=session))
    return asked


# Every method that asks Eastmoney: how it is called, what it says when the request
# failed, what it says when there is no data, how many requests one call makes.
REFUSED_CALLS = [
    ("research_report", lambda p: p.get_research_report("600519.SH"), "[DATA-011] REPORT_FAILED", "REPORT_NORMAL_NO_DATA", 3),
    ("ratings", lambda p: p.get_ratings("600519.SH"), "[DATA-012] RATINGS_FAILED", "RATINGS_NORMAL_NO_DATA", 3),
    ("insider_transactions", lambda p: p.get_insider_transactions("600519.SH", "2026-12-18"), "Insider transactions unavailable", "No insider transaction data found", 3),
    ("lhb_detail", lambda p: p.get_lhb_detail("600519.SH", "2026-12-18", force=True), "LHB_FAILED", "LHB_NORMAL_NO_DATA", 3),
    ("lhb_data", lambda p: p.get_lhb_data("2026-12-18"), "龙虎榜数据获取失败", "无龙虎榜数据", 3),
    ("margin_trading", lambda p: p.get_margin_trading("600519.SH"), "[DATA-010] MARGIN_FAILED", "MARGIN_NORMAL_NO_DATA", 3),
    ("buybacks", lambda p: p.get_buybacks("600519.SH"), "[DATA-013] BUYBACK_FAILED", "BUYBACK_NORMAL_NO_DATA", 3),
    ("hot_stocks", lambda p: p.get_hot_stocks(), "[DATA-016] HOT_STOCKS_FAILED", "HOT_STOCKS_NORMAL_NO_DATA", 3),
    ("zt_pool", lambda p: p.get_zt_pool("2026-12-18"), "ZT_POOL_FAILED", "ZT_POOL_NORMAL_NO_DATA", 3),
    ("news", lambda p: p.get_news("002138", "2026-01-01", "2026-01-10"), "News unavailable", None, 3),
    ("fund_flow", lambda p: p.get_individual_fund_flow("603629.SH"), "个股资金流向数据获取失败", "近期主力资金流向数据暂不可用", 3),
    ("board_fund_flow", lambda p: p.get_board_fund_flow(), "板块资金流向数据获取失败", "板块资金流向数据暂不可用", 3),
]


class TestProviderMethodsGoThroughTheEntry:
    def test_two_provider_calls_in_a_row_are_paced(self, clock, monkeypatch):
        calls = []
        _transport(monkeypatch, clock, _response(200), calls)

        provider.CnAstockProvider().get_zt_pool("2026-12-18")
        provider.CnAstockProvider().get_hot_stocks()

        assert len(calls) == 2
        assert len(clock.waits) == 1
        assert 1.1 <= clock.waits[0] <= 1.5

    @pytest.mark.parametrize("status", [429, 403])
    @pytest.mark.parametrize(
        "call, failed, no_data, asks",
        [pytest.param(call, failed, no_data, asks, id=name) for name, call, failed, no_data, asks in REFUSED_CALLS],
    )
    def test_a_refusal_whose_body_is_json_is_reported_as_a_failure_never_as_no_data(
        self, monkeypatch, status, call, failed, no_data, asks
    ):
        asked = _refusing_transport(monkeypatch, status, "json")

        result = call(provider.CnAstockProvider())

        assert failed in result
        assert f"Eastmoney answered {status} 3 times in a row" in result
        if no_data:
            assert no_data not in result
        assert len(asked) == asks

    def test_a_refusal_on_the_news_path_is_reported_as_unavailable(self, monkeypatch):
        """``get_global_news`` keeps only the error type for each source; the first source
        (财联社, not Eastmoney) reads the same JSON refusal as an answer with no items."""
        asked = _refusing_transport(monkeypatch, 403, "json")

        result = provider.CnAstockProvider().get_global_news("2026-12-18")

        assert result == "Global news unavailable: eastmoney: HTTPError"
        assert len(asked) == 4

    def test_a_refusal_whose_body_is_not_json_is_a_failure_too(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 403, "html")

        result = provider.CnAstockProvider().get_hot_stocks()

        assert "[DATA-016] HOT_STOCKS_FAILED" in result
        assert "HOT_STOCKS_NORMAL_NO_DATA" not in result
        assert len(asked) == 3

    def test_a_refusal_on_the_kline_path_lands_in_the_error_list(self, monkeypatch):
        asked = _refusing_transport(monkeypatch, 403, "json")

        with pytest.raises(NotImplementedError, match="eastmoney: HTTPError: Eastmoney answered 403 3 times in a row"):
            provider.CnAstockProvider()._fetch_hist_df("600519.SH", "2026-12-01", "2026-12-18")

        assert len(asked) == 4  # 百度 once: its refusal body reads as an empty answer; then 东财 three times


# ── the rest of the suite ──


class TestTheRestOfTheSuiteDoesNotWait:
    def test_without_a_clock_the_entry_does_not_sleep_for_real(self, monkeypatch):
        calls = []
        monkeypatch.setattr(provider.requests, "get", lambda url, **kwargs: calls.append(url) or _response(200))

        started = time.monotonic()
        for _ in range(5):
            provider._em_get(URL)
        elapsed = time.monotonic() - started

        assert len(calls) == 5
        assert elapsed < 1.0  # five paced starts would take at least 4.4 s


# ── the clock and sleep the module ships with ──


class TestTheRealClock:
    def test_the_module_waits_on_the_clock_and_sleep_it_ships_with(self, monkeypatch):
        """Every test above replaces the clock, the sleep or both, so none of them would
        notice the module being wired to the wrong function. This one uses the names read
        off the module before conftest touched anything, with the interval cut to 200 ms and
        the bound set at half of it: what is measured is the time between being let through
        and the request, which a busy machine can stretch by more than a few milliseconds."""
        assert MODULE_CLOCK is time.monotonic
        assert MODULE_SLEEP is time.sleep
        assert MODULE_UNIFORM is random.uniform
        monkeypatch.setattr(provider, "_em_clock", MODULE_CLOCK)
        monkeypatch.setattr(provider, "_em_sleep", MODULE_SLEEP)
        monkeypatch.setattr(provider, "_em_uniform", MODULE_UNIFORM)
        monkeypatch.setattr(provider, "_EM_MIN_INTERVAL", 0.2)
        monkeypatch.setattr(provider, "_EM_JITTER", (0.0, 0.0))
        starts = []
        monkeypatch.setattr(
            provider.requests, "get",
            lambda url, **kwargs: starts.append(MODULE_CLOCK()) or _response(200),
        )

        for _ in range(3):
            provider._em_get(URL)

        gaps = [later - earlier for earlier, later in zip(starts, starts[1:])]
        assert len(gaps) == 2
        assert min(gaps) >= 0.1  # a module that never sleeps lands near zero
        assert max(gaps) < 5.0


# ── every Eastmoney request goes through the entry ──

# Read off the syntax tree, not run: every call that could send a request has to be on
# the list below, and every function that asks Eastmoney has to go through the entry.
# The reader knows the usual shapes — ``requests.get``, a session, ``urllib``, a client
# library, ``getattr``, names imported from them under another name, AKShare's ``_em``
# functions. It is a guard against an ordinary mistake in a later edit, not against
# someone setting out to get round it.

# How a call can reach a transport: the attribute or the name it is called through.
WAYS = {"get", "post", "request", "head", "put", "delete", "patch", "urlopen", "open", "Session"}
TRANSPORT_NAME = re.compile(r"request|session|opener|http|client|urllib|aiohttp", re.I)
MAKES_A_TRANSPORT = re.compile(r"Session|build_opener|Client|PoolManager", re.I)
HTTP_LIBRARIES = {"requests", "urllib", "httpx", "aiohttp", "urllib3"}
HTTP_METHODS = {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"}
# The requests this file sends outside the entry — none of them to Eastmoney — and the two
# places a session is opened for the entry to use. The URL is the constant the call is
# given; None when it is built at run time.
OUTSIDE_THE_ENTRY = {
    ("_fetch_kline_baidu", "get", "https://finance.pae.baidu.com/selfselect/getstockquotation"),
    ("_sina_financial_report", "get", "https://quotes.sina.cn/cn/api/openapi.php/CompanyFinanceService.getFinanceReport2022"),
    ("get_global_news", "get", "https://www.cls.cn/nodeapi/telegraphList"),
    ("get_north_flow", "get", "https://data.hexin.cn/market/hsgtApi/method/dayChart/"),
    ("get_announcements", "post", "https://www.cninfo.com.cn/new/hisAnnouncement/query"),
    ("_tencent_quote", "open", None),  # urllib; the URL is joined from the codes asked for
    ("get_research_report", "Session", None),
    ("get_ratings", "Session", None),
}
# Every function that asks Eastmoney, and how many requests it sends through the entry.
ENTRY_CALLS = {
    "_eastmoney_datacenter": 1,  # 龙虎榜、融资融券、回购、股东变动……都走它
    "_fetch_kline_em": 1,
    "_eastmoney_stock_info": 1,
    "get_news": 1,
    "get_global_news": 1,
    "get_individual_fund_flow": 1,
    "get_board_fund_flow": 1,
    "get_research_report": 1,
    "get_ratings": 1,
    "get_zt_pool": 1,
    "get_hot_stocks": 1,
}


def _imported_as(tree: ast.AST) -> dict:
    """{name bound in this file: what it was imported as from an HTTP library} — ``import
    requests as rq`` gives ``rq: requests``, ``from requests import Session as S`` gives
    ``S: Session``."""

    def root(name: str) -> str:
        return name.split(".")[0]

    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if root(alias.name) in HTTP_LIBRARIES:
                    bound[alias.asname or root(alias.name)] = root(alias.name)
        if isinstance(node, ast.ImportFrom) and node.module and root(node.module) in HTTP_LIBRARIES:
            for alias in node.names:
                if alias.name in WAYS or MAKES_A_TRANSPORT.search(alias.name):
                    bound[alias.asname or alias.name] = alias.name
    return bound


def _way_of(call: ast.Call, imported_as: dict):
    """How a call might reach a transport, or None if it cannot. A transport is whatever
    is named like one or imported as one (``requests``, ``session``, ``opener``…), is made
    by a constructor named like one, or is asked to ``urlopen``; ``d.get("data")`` on
    anything else is a lookup."""
    target = call.func
    if isinstance(target, ast.Attribute):
        if target.attr == "urlopen":
            return "urlopen"
        if target.attr not in WAYS:
            if isinstance(target.value, ast.Name) and target.value.id == "ak" and target.attr.endswith("_em"):
                return f"ak.{target.attr}"  # AKShare's own Eastmoney requests
            return None
        if isinstance(target.value, ast.Call):
            made_by = target.value.func
            named = made_by.attr if isinstance(made_by, ast.Attribute) else getattr(made_by, "id", "")
            makes_one = named in imported_as or MAKES_A_TRANSPORT.search(named)
            return target.attr if makes_one else None
        object_named = [target.attr]
        node = target.value
        while isinstance(node, ast.Attribute):
            object_named.append(node.attr)
            node = node.value
        root_name = node.id if isinstance(node, ast.Name) else ""
        object_named.append(imported_as.get(root_name, root_name))
        return target.attr if TRANSPORT_NAME.search(" ".join(object_named)) else None
    if isinstance(target, ast.Name):
        if target.id in imported_as:
            return imported_as[target.id]
        return target.id if target.id in WAYS - {"open"} else None
    if isinstance(target, ast.Call) and isinstance(target.func, ast.Name) and target.func.id == "getattr":
        wanted = target.args[1] if len(target.args) >= 2 else None
        if isinstance(wanted, ast.Constant) and isinstance(wanted.value, str) and wanted.value in WAYS - {"open"}:
            return wanted.value
    return None


def _url_argument(call: ast.Call):
    """The argument a request is sent to: the first, unless an HTTP method comes first."""
    args = list(call.args)
    if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) and args[0].value.upper() in HTTP_METHODS:
        args = args[1:]
    return args[0] if args else None


def _requests_made(tree: ast.AST) -> tuple[list, dict]:
    """([(function, way, url)] for every call outside the entry that can reach a transport,
    {function: calls of `_em_get`}). A call's url is the constant it is given — when that
    looks like a URL — or the constant last assigned to that name above the call (in the
    function, or at module level); None when neither is found."""
    imported_as = _imported_as(tree)
    made: list = []
    entry: dict[str, int] = {}
    constants: dict[tuple[str, str], list[tuple[int, str]]] = {}

    def constant(node, function):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "://" in node.value:
            return node.value
        if isinstance(node, ast.Name):
            assigned = constants.get((function, node.id)) or constants.get(("<module>", node.id)) or []
            above = [value for line, value in assigned if line < node.lineno]
            if above:
                return above[-1]
        return None

    def visit(node, function):
        if isinstance(node, ast.FunctionDef):
            function = node.name
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants.setdefault((function, target.id), []).append((node.lineno, node.value.value))
        if isinstance(node, ast.Call):
            way = _way_of(node, imported_as)
            if way and function != "_em_get":  # inside the entry the transport is called, as it should be
                made.append((function, way, constant(_url_argument(node), function)))
            if isinstance(node.func, ast.Name) and node.func.id == "_em_get":
                entry[function] = entry.get(function, 0) + 1
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, "<module>")
    return made, entry


def _function_source(tree: ast.AST, name: str) -> str:
    lines = PROVIDER_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return "".join(lines[node.lineno - 1: node.end_lineno])
    raise AssertionError(f"no function {name}")


def test_nothing_reaches_a_transport_outside_the_entry_but_the_eight_listed_requests():
    tree = ast.parse(PROVIDER_FILE.read_text(encoding="utf-8"))

    made, _ = _requests_made(tree)

    assert sorted(made, key=repr) == sorted(OUTSIDE_THE_ENTRY, key=repr)
    assert "https://qt.gtimg.cn/q=" in _function_source(tree, "_tencent_quote")


def test_every_eastmoney_function_sends_through_the_entry():
    _, entry = _requests_made(ast.parse(PROVIDER_FILE.read_text(encoding="utf-8")))

    assert entry == ENTRY_CALLS


SENDING = [
    ("def fetch(url):\n    r = requests.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = session.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = requests.Session().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("def fetch(url):\n    r = requests.request('GET', url)\n", [("fetch", "request", None)]),
    ("def fetch(url):\n    r = getattr(requests, 'get')(url)\n", [("fetch", "get", None)]),
    ("from requests import get\n\ndef fetch(url):\n    r = get(url)\n", [("fetch", "get", None)]),
    ("from requests import get as _get\n\ndef fetch(url):\n    r = _get(url)\n", [("fetch", "get", None)]),
    ("import requests as rq\n\ndef fetch(url):\n    r = rq.get(url)\n", [("fetch", "get", None)]),
    ("from requests import Session\n\ndef fetch(url):\n    r = Session().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("from requests import Session as S\n\ndef fetch(url):\n    r = S().get(url)\n", [("fetch", "get", None), ("fetch", "Session", None)]),
    ("def fetch(url):\n    r = self.session.post(url, data=payload)\n", [("fetch", "post", None)]),
    ("def fetch(url):\n    r = urllib.request.urlopen(url)\n", [("fetch", "urlopen", None)]),
    ("def fetch(url):\n    r = urllib.request.build_opener().open(url)\n", [("fetch", "open", None)]),
    ("def fetch(url):\n    r = httpx.get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = httpx.Client().get(url)\n", [("fetch", "get", None)]),
    ("def fetch(url):\n    r = ak.stock_zt_pool_em(date='20261218')\n", [("fetch", "ak.stock_zt_pool_em", None)]),
]


@pytest.mark.parametrize("source, expected", SENDING, ids=[str(index) for index in range(len(SENDING))])
def test_the_reader_sees_every_way_of_sending_a_request(source, expected):
    made, _ = _requests_made(ast.parse(source))

    assert made == expected


NOT_SENDING = [
    "def read(path):\n    data = open(path)\n",  # the builtin
    "def read(answer):\n    rows = answer.get('data', {})\n",
    "def read(r):\n    body = r.json().get('data', {})\n",
    "def read(response):\n    after = response.headers.get('Retry-After')\n",
    "def read(df):\n    top = df.head()\n",
    "def read(path):\n    import zipfile\n    page = zipfile.ZipFile(path).open('a.txt')\n",
    "def read(url):\n    req = requests.Request(url)\n    error = requests.HTTPError('refused')\n",
    "def read(symbol):\n    profile = ak.stock_profile_cninfo(symbol)\n",
    "def read(url):\n    r = _em_get(url)\n",
]


@pytest.mark.parametrize("source", NOT_SENDING, ids=[str(index) for index in range(len(NOT_SENDING))])
def test_the_reader_leaves_alone_what_cannot_send_a_request(source):
    made, _ = _requests_made(ast.parse(source))

    assert made == []


def test_the_reader_reads_the_url_past_an_http_method():
    made, _ = _requests_made(ast.parse("def fetch():\n    r = requests.request('GET', 'https://x.cn/a')\n"))

    assert made == [("fetch", "request", "https://x.cn/a")]
