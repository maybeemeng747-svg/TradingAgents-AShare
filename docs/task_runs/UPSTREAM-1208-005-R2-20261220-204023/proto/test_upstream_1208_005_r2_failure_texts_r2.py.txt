"""[UPSTREAM-1208-005-R2] failure_texts_recognized — cn_astock hands back eight English
sentences when a source fails (``News unavailable for …``, ``cn_astock failed to fetch K-line
for …`` and six more). The vendor router and the evidence snapshot did not know them: the
router took them for a hit — no fallback, cn_astock recorded as the vendor that answered —
and the snapshot filed them as HAS_DATA unless the exception name happened to contain
“error”. Two more places sort provider text with rules of their own, the freshness report
and the data health check, and did not know them either.

The sentences are read off the provider's own methods here (the fetch helpers are made to
raise; nothing is typed by hand), so a reworded sentence in the provider turns these tests
red instead of quietly reopening the gap. The sentences themselves are not changed by this
card. No test opens a connection.
"""
from __future__ import annotations

from contextlib import ExitStack
from unittest.mock import MagicMock, patch

import pytest

import tradingagents.dataflows.providers.cn_astock_provider as provider
from tradingagents.dataflows import health_check, source_freshness_report
from tradingagents.dataflows import interface
from tradingagents.dataflows.interface import (
    CN_ASTOCK_FAILURE_TEXTS,
    _FAILURE_RESULT_PATTERNS,
    _STRUCTURED_FAILURE_MARKERS,
    _is_failure_result,
    clear_current_thread_hit_vendor,
    get_current_thread_hit_vendor,
    route_to_vendor,
)
from tradingagents.dataflows.live_source_sampling import (
    SampleStock,
    _build_sample_diagnosis,
    _make_data_type_definitions,
    _sample_single,
    classify_sample_result,
)
from tradingagents.dataflows.source_freshness_report import SourceFreshnessStatus, classify_source_status
from tradingagents.graph.data_collector import DataCollector

SYMBOL, START, END, DATE = "600000.SH", "2026-12-01", "2026-12-20", "2026-12-20"


class Refused(Exception):
    """Its name carries neither “error” nor “timeout”: the snapshot's old “error” rule
    must not be the reason a sentence is filed as FAILED."""


def _boom(*args, **kwargs):
    raise Refused("connection was reset")


def _gives_up(*args, **kwargs):
    raise NotImplementedError("this vendor cannot serve the method")


# The eight sentences: the method that returns one, how it is called, the helpers that have
# to raise for it to give up, how the sentence opens, and a short name.
ROWS = [
    ("get_stock_data", (SYMBOL, START, END), ("_fetch_kline_baidu", "_fetch_kline_em"), "cn_astock failed to fetch K-line for ", "kline"),
    ("get_balance_sheet", (SYMBOL,), ("_sina_financial_report",), "Balance sheet unavailable for ", "balance-sheet"),
    ("get_cashflow", (SYMBOL,), ("_sina_financial_report",), "Cashflow unavailable for ", "cashflow"),
    ("get_income_statement", (SYMBOL,), ("_sina_financial_report",), "Income statement unavailable for ", "income-statement"),
    ("get_news", (SYMBOL, START, END), ("_em_get",), "News unavailable for ", "news"),
    ("get_global_news", (DATE,), (), "Global news unavailable: ", "global-news"),
    ("get_insider_transactions", (SYMBOL,), ("_eastmoney_datacenter",), "Insider transactions unavailable for ", "insider-transactions"),
    ("get_announcements", (SYMBOL,), (), "Announcements unavailable for ", "announcements"),
]
SENTENCES = [pytest.param(method, args, helpers, opening, id=name) for method, args, helpers, opening, name in ROWS]
OPENINGS = [opening for _, _, _, opening, _ in ROWS]
IDS = [name for *_, name in ROWS]
# The sentences an Eastmoney refusal lands on: the other four give up without asking Eastmoney.
EASTMONEY_BACKED = ("kline", "news", "global-news", "insider-transactions")
REFUSED = [case for case in SENTENCES if case.id in EASTMONEY_BACKED]


def _sentence(method, args, helpers):
    """Call the provider method with every transport and the named helpers raising.
    A helper is looked up on the class first, then on the module."""
    owner = provider.CnAstockProvider
    patches = [
        patch.object(provider, "_rate_limit", lambda *_args, **_kwargs: None),
        patch.object(provider, "requests", MagicMock(get=_boom, post=_boom)),
        patch.object(provider, "_em_get", _boom),
    ]
    patches += [patch.object(owner if hasattr(owner, helper) else provider, helper, _boom) for helper in helpers]
    with ExitStack() as stack:
        for item in patches:
            stack.enter_context(item)
        return getattr(owner(), method)(*args)


def _refusing_transport(monkeypatch, status):
    """Every GET answers ``status`` with a JSON body: the entry backs off twice, then raises."""
    answer = MagicMock(status_code=status)
    answer.json.return_value = {"code": status, "message": "refused"}
    answer.text = '{"code": 403, "message": "refused"}'
    monkeypatch.setattr(provider.requests, "get", MagicMock(return_value=answer))


class TestTheEightSentences:
    @pytest.mark.parametrize("method, args, helpers, opening", SENTENCES)
    def test_each_is_a_failure_for_the_router_and_for_the_snapshot(self, method, args, helpers, opening):
        text = _sentence(method, args, helpers)

        assert text.startswith(opening)
        # None of the old rules match: neither Chinese phrase, nor the word “error”.
        assert "获取失败" not in text and "不可用" not in text and "error" not in text.lower()
        assert _is_failure_result(text) is True
        assert DataCollector._infer_source_status(text) == "FAILED"

    def test_the_list_is_these_sentences_and_nothing_else(self):
        assert set(CN_ASTOCK_FAILURE_TEXTS) == set(OPENINGS)

    def test_the_list_sits_in_both_router_tables(self):
        for opening in OPENINGS:
            assert opening in _FAILURE_RESULT_PATTERNS
            assert opening in _STRUCTURED_FAILURE_MARKERS

    @pytest.mark.parametrize("status", [429, 403])
    @pytest.mark.parametrize("method, args, helpers, opening", REFUSED)
    def test_an_eastmoney_refusal_that_persists_ends_in_a_sentence_that_is_a_failure(
        self, monkeypatch, status, method, args, helpers, opening
    ):
        """The path the card started from, pinned from the refusal to the status."""
        _refusing_transport(monkeypatch, status)

        text = getattr(provider.CnAstockProvider(), method)(*args)

        assert text.startswith(opening)
        # ``get_global_news`` keeps only the type of each failure, the others its message.
        assert f"Eastmoney answered {status} 3 times in a row" in text or text.endswith("eastmoney: HTTPError")
        assert _is_failure_result(text) is True
        assert DataCollector._infer_source_status(text) == "FAILED"

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("Announcements unavailable for ", id="ends-with-the-opening"),
            pytest.param("  \nAnnouncements unavailable for \n", id="the-same-inside-whitespace"),
            pytest.param("Announcements unavailable for : ", id="opening-then-nothing"),
        ],
    )
    def test_a_text_that_ends_with_a_listed_opening_is_judged_the_same_by_both(self, text):
        """The snapshot strips the text before it reads it and the router does not, while
        an entry ends with a space: the two read the same, unstripped text."""
        assert _is_failure_result(text) is True
        assert DataCollector._infer_source_status(text) == "FAILED"

    def test_the_listings_are_read_as_substrings_wherever_they_sit(self):
        """The rule the card states: a listed opening anywhere in the text is a failure,
        inside a news body too. Pinned so that a quiet switch to “only at the start” —
        which would let this body through — fails here."""
        body = f"## {SYMBOL} 新闻（{START} 至 {END}）：\n\n### 公告 (source: 东财)\n公司称：News unavailable for {SYMBOL}，请稍后。"

        assert _is_failure_result(body) is True
        assert DataCollector._infer_source_status(body) == "FAILED"
        result = _route("get_news", [("first", _vendor({"get_news": body})), ("second", _vendor({"get_news": NEWS_GOOD}))], SYMBOL, START, END)
        assert result == NEWS_GOOD


NEWS_GOOD = f"## {SYMBOL} 新闻（{START} 至 {END}）：\n\n### 标题 (source: 东财)\n正文"


def _vendor(texts):
    """A registered, non-placeholder vendor whose methods return the given texts."""
    vendor = MagicMock()
    vendor.is_placeholder = False
    for method, text in texts.items():
        setattr(vendor, method, MagicMock(return_value=text))
    return vendor


def _vendor_without(method):
    """A registered, non-placeholder vendor that cannot serve ``method``."""
    vendor = MagicMock()
    vendor.is_placeholder = False
    setattr(vendor, method, MagicMock(side_effect=_gives_up))
    return vendor


def _route(method, vendors, *args):
    """Run ``route_to_vendor(method, *args)`` over ``vendors`` (name, vendor), the first one configured."""
    names = [name for name, _ in vendors]
    table = dict(vendors)
    registry = MagicMock()
    registry.get = lambda name: table.get(name)
    registry.list_names = MagicMock(return_value=names)
    interface._last_hit_vendor.clear()
    clear_current_thread_hit_vendor(method)
    with patch.object(interface, "_registry", registry), patch.object(interface, "get_vendor", return_value=names[0]):
        return route_to_vendor(method, *args)


class TestTheRouter:
    @pytest.mark.parametrize("opening", OPENINGS, ids=IDS)
    def test_a_sentence_makes_the_router_try_the_next_vendor(self, opening):
        failure = f"{opening}{SYMBOL}: connection was reset"

        result = _route("get_news", [("first", _vendor({"get_news": failure})), ("second", _vendor({"get_news": NEWS_GOOD}))], SYMBOL, START, END)

        assert result == NEWS_GOOD
        assert interface.get_last_hit_vendor("get_news") == "second"

    @pytest.mark.parametrize("opening", OPENINGS, ids=IDS)
    def test_when_every_vendor_fails_the_last_sentence_is_handed_back_and_nobody_is_the_hit(self, opening):
        earlier = f"{opening}{SYMBOL}: connection was reset"
        later = f"{opening}{SYMBOL}: Eastmoney answered 403 3 times in a row: https://example.invalid"

        result = _route("get_news", [("first", _vendor({"get_news": earlier})), ("second", _vendor({"get_news": later}))], SYMBOL, START, END)

        # The reason stays with the caller; it is not replaced by the generic
        # “No available vendor” text, and it is not raised either.
        assert result == later
        assert interface.get_last_hit_vendor("get_news") == ""
        assert get_current_thread_hit_vendor("get_news") == ""

    def test_a_failure_that_is_neither_marked_nor_listed_still_raises(self):
        """The two tables did not turn every failure into something that is handed back."""
        with pytest.raises(RuntimeError, match="No available vendor"):
            _route(
                "get_news",
                [("first", _vendor({"get_news": "数据获取失败：ProxyError"})), ("second", _vendor({"get_news": "数据获取失败：ReadTimeout"}))],
                SYMBOL, START, END,
            )


class TestTheLimitUpPoolSentence:
    def test_when_both_vendors_fail_the_sentence_with_the_reason_is_handed_back(self):
        # The real sentence: an unrecognised date fails before any request is made.
        sentence = provider.CnAstockProvider().get_zt_pool("not-a-date")
        assert sentence.startswith("not-a-date [DATA-015] ZT_POOL_FAILED: ")
        assert "[DATA-015] ZT_POOL_FAILED" in _STRUCTURED_FAILURE_MARKERS

        result = _route(
            "get_zt_pool",
            [("cn_akshare", _vendor({"get_zt_pool": "涨停板情绪池数据获取失败：ConnectionError"})), ("cn_astock", _vendor({"get_zt_pool": sentence}))],
            DATE,
        )

        assert result == sentence
        assert interface.get_last_hit_vendor("get_zt_pool") == ""
        assert DataCollector._infer_source_status(result) == "FAILED"


NORMAL_TEXTS = [
    pytest.param(f"## Balance Sheet ({SYMBOL})\n\n| 报告日 | 资产总计 |\n|---|---|\n| 2025-09-30 | 1.0 |", id="balance-sheet-table"),
    pytest.param(f"No balance sheet data found for {SYMBOL}", id="no-balance-sheet"),
    pytest.param(f"No cashflow data found for {SYMBOL}", id="no-cashflow"),
    pytest.param(f"No income statement data found for {SYMBOL}", id="no-income-statement"),
    pytest.param(f"No data found for symbol '{SYMBOL}' between {START} and {END}", id="no-kline"),
    pytest.param(f"No news found for {SYMBOL} between {START} and {END}", id="no-news"),
    pytest.param("No global news found", id="no-global-news"),
    pytest.param(f"No insider transaction data found for {SYMBOL}", id="no-insider-transactions"),
    pytest.param(f"No announcements found for {SYMBOL}", id="no-announcements"),
    pytest.param(f"## Fundamentals ({SYMBOL})\n\n…leaving revenue growth, profit growth and ROE permanently unavailable.", id="akshare-notice"),
    pytest.param("<!-- data_quality=PARTIAL optional_endpoint_status=UNAVAILABLE optional_endpoints=fina_indicator -->\n| ts_code | end_date |\n| 600000.SH | 20250930 |", id="tushare-partial"),
    pytest.param("当前 cn_akshare 实现暂不支持全球新闻接口。", id="akshare-unsupported"),
    pytest.param(f"## {SYMBOL} 新闻（{START} 至 {END}）：\n\n### 公告 (source: 东财)\n公司称部分服务将 unavailable for two hours。", id="news-body-words"),
]


class TestNormalTextsAreNotFlagged:
    """Answers that merely talk about something being unavailable, and the “no data”
    sentences of the same methods, are neither failures nor reasons to fall back."""

    @pytest.mark.parametrize("text", NORMAL_TEXTS)
    def test_neither_the_router_nor_the_snapshot_sees_a_failure(self, text):
        assert _is_failure_result(text) is False
        assert DataCollector._infer_source_status(text) != "FAILED"


class TestTheOtherPlacesThatSortProviderText:
    """The freshness report — behind the live sampling and the tradeflow freshness API —
    keeps a failure list of its own; the health check sorts whatever the router hands
    back. Both know the sentences now."""

    def test_the_list_sits_in_the_freshness_report_failure_list(self):
        for opening in OPENINGS:
            assert opening in source_freshness_report._FAILURE_PATTERNS

    @pytest.mark.parametrize("method, args, helpers, opening", SENTENCES)
    def test_the_freshness_report_files_each_sentence_as_a_failure(self, method, args, helpers, opening):
        text = _sentence(method, args, helpers)

        assert classify_source_status(raw_value=text) == SourceFreshnessStatus.FAILED
        assert classify_sample_result(raw=text) == SourceFreshnessStatus.FAILED

    @pytest.mark.parametrize("text", NORMAL_TEXTS)
    def test_the_freshness_report_sorts_normal_texts_as_it_did(self, text):
        assert classify_source_status(raw_value=text) != SourceFreshnessStatus.FAILED

    def test_the_live_sampling_diagnosis_no_longer_calls_a_failed_announcement_normal(self):
        """The first review's probe: the announcement probe used to end in 公告正常."""
        sentence = _sentence("get_announcements", (SYMBOL,), ())
        notice = next(definition for definition in _make_data_type_definitions() if definition["data_type"] == "notice")

        result = _sample_single(
            lambda method, args, kwargs: sentence, notice, SampleStock(symbol=SYMBOL, name="浦发银行", category="large_cap"), DATE
        )

        assert result.status == SourceFreshnessStatus.FAILED
        assert result.error == "failure_string_detected"
        assert "接口失败" in _build_sample_diagnosis(result, notice)


class TestTheHealthCheck:
    """The health check filed whatever the router handed back as OK. For a failure text
    nobody hit, so it used to show the first of the chain as the vendor that answered —
    a vendor that may not even serve the method. A failure text handed back is a failed
    check now; the vendor stays the first of the chain, as when every vendor raised, and
    no fallback is counted for it."""

    @staticmethod
    def _patched_route(monkeypatch, vendors):
        names = [name for name, _ in vendors]
        table = dict(vendors)
        registry = MagicMock()
        registry.get = lambda name: table.get(name)
        registry.list_names = MagicMock(return_value=names)
        interface._last_hit_vendor.clear()
        monkeypatch.setattr(interface, "_registry", registry)
        # The route reads interface.get_vendor; the probe reads the name it imported itself.
        for module in (interface, health_check):
            monkeypatch.setattr(module, "get_vendor", lambda category, method=None: names[0])

    def test_a_sentence_handed_back_by_the_last_vendor_is_a_failed_check(self, monkeypatch):
        # The real provider, made to fail: its own sentence is what the router hands back.
        monkeypatch.setattr(provider.requests, "post", _boom)
        self._patched_route(monkeypatch, [("first", _vendor_without("get_announcements")), ("cn_astock", provider.CnAstockProvider())])

        check = health_check._probe_endpoint("get_announcements", ("_SYMBOL_",), {}, SYMBOL)

        assert check.status == health_check.STATUS_FAILED
        assert check.error == "failure_string_detected"
        assert check.chain == ["first", "cn_astock"]
        assert check.vendor == "first"

    def test_a_marker_failure_handed_back_is_a_failed_check_too(self, monkeypatch):
        """The six marker sentences were filed as OK before this card as well."""
        marker = f"{SYMBOL} [DATA-011] REPORT_FAILED: 研报数据获取失败（Eastmoney reportapi）：Timeout: timed out"
        self._patched_route(monkeypatch, [("first", _vendor({"get_research_report": marker}))])

        check = health_check._probe_endpoint("get_research_report", ("_SYMBOL_",), {}, SYMBOL)

        assert check.status == health_check.STATUS_FAILED
        assert check.error == "failure_string_detected"

    def test_a_normal_answer_is_still_an_ok_check_from_the_vendor_that_hit(self, monkeypatch):
        good = f"## Announcements for {SYMBOL} (2 total)\n\n- 2026-12-19 | 其他 | 关于召开股东大会的公告"
        self._patched_route(monkeypatch, [("first", _vendor({"get_announcements": "数据获取失败：ProxyError"})), ("second", _vendor({"get_announcements": good}))])

        check = health_check._probe_endpoint("get_announcements", ("_SYMBOL_",), {}, SYMBOL)

        assert check.status == health_check.STATUS_OK
        assert check.vendor == "second"

    def test_a_failed_check_is_not_counted_as_a_fallback(self, monkeypatch):
        monkeypatch.setattr(provider.requests, "post", _boom)
        self._patched_route(monkeypatch, [("first", _vendor_without("get_announcements")), ("cn_astock", provider.CnAstockProvider())])

        report = health_check.run_health_check(symbols=[SYMBOL], endpoints=[{"method": "get_announcements", "args": ("_SYMBOL_",), "kwargs": {}}])

        (check,) = report.checks
        assert check.status == health_check.STATUS_FAILED
        assert check.vendor == "first"
        assert check.fallback_from == ""
        assert report.summary[health_check.STATUS_FAILED] == 1
        assert report.summary["fallback_count"] == 0
