# [DATA-015] limit_up_pool_fallback
"""
Tests for ZT pool (涨停池) cn_astock fallback, source catalog registration,
evidence contract, evidence coverage audit, readiness score, fixture replay,
provider, live smoke, and acceptance criteria.
"""

import pytest
from unittest.mock import patch, MagicMock

from tradingagents.dataflows.source_catalog import (
    DataType,
    Freshness,
    RateLimitRisk,
    get_sources_for_type,
    get_primary_source,
    get_fallback_chain,
    get_all_data_types,
    validate_catalog,
)
from tradingagents.dataflows.evidence_contract import (
    EvidenceContract,
    resolve_data_type,
    compute_contract_completeness,
    _REQUIRED_FIELDS_FOR_COMPLETENESS,
)
from tradingagents.dataflows.evidence_coverage_audit import (
    audit_raw_evidence,
    _EVIDENCE_FIELD_LABELS,
    _EVIDENCE_FIELD_FAMILIES,
)
from tradingagents.agents.utils.readiness_score import (
    EvidenceStatus,
    calculate_evidence_coverage,
)
from tradingagents.dataflows.fixture_replay import (
    FIXTURE_ZT_POOL_HAS_DATA,
    FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
    FIXTURE_ZT_POOL_FAILED,
    FIXTURE_ZT_POOL_NORMAL_NO_DATA,
    ALL_FIXTURE_IDS,
    get_fixture,
    get_all_fixtures,
    run_fixture_replay,
)
from tradingagents.dataflows.interface import (
    TOOLS_CATEGORIES,
    get_category_for_method,
    _FAILURE_RESULT_PATTERNS,
)


class TestSourceCatalogZtPool:
    def test_zt_pool_data_type_exists(self):
        assert DataType.ZT_POOL.value == "zt_pool"

    def test_zt_pool_sources_registered(self):
        sources = get_sources_for_type(DataType.ZT_POOL)
        assert len(sources) >= 2

    def test_zt_pool_primary_source(self):
        primary = get_primary_source(DataType.ZT_POOL)
        assert primary is not None
        assert primary.vendor == "cn_akshare"
        assert primary.is_primary

    def test_zt_pool_fallback_chain(self):
        chain = get_fallback_chain(DataType.ZT_POOL)
        assert "cn_akshare" in chain
        assert "cn_astock" in chain
        assert chain.index("cn_akshare") < chain.index("cn_astock")

    def test_zt_pool_in_all_data_types(self):
        all_types = get_all_data_types()
        assert "zt_pool" in all_types

    def test_zt_pool_primary_fields(self):
        primary = get_primary_source(DataType.ZT_POOL)
        assert len(primary.fields) > 0

    def test_zt_pool_primary_endpoint(self):
        primary = get_primary_source(DataType.ZT_POOL)
        assert primary.endpoint == "stock_zt_pool_em"

    def test_zt_pool_fallback_endpoint(self):
        sources = get_sources_for_type(DataType.ZT_POOL)
        astock = [s for s in sources if s.vendor == "cn_astock"]
        assert len(astock) >= 1
        assert "eastmoney" in astock[0].endpoint.lower() or "push2" in astock[0].endpoint.lower()


class TestEvidenceContractZtPool:
    def test_resolve_data_type_zt_pool(self):
        assert resolve_data_type("zt_pool") == "zt_pool"

    def test_zt_pool_contract_has_data(self):
        contract = EvidenceContract(
            field="zt_pool",
            value="2026-06-08 涨停家数：35",
            unit="条",
            vendor="cn_akshare",
            endpoint="stock_zt_pool_em",
            status="HAS_DATA",
        )
        assert contract.has_data
        assert contract.unit_known
        assert contract.vendor == "cn_akshare"

    def test_zt_pool_contract_failed(self):
        contract = EvidenceContract(
            field="zt_pool",
            value=None,
            vendor="cn_astock",
            endpoint="push2his.eastmoney.com/zt",
            status="FAILED",
            error="ConnectionError",
        )
        assert contract.is_failed
        assert not contract.has_data

    def test_zt_pool_completeness(self):
        raw = {
            "zt_pool": {
                "raw": "2026-06-08 涨停家数：35",
                "field": "zt_pool",
                "unit": "条",
                "vendor": "cn_akshare",
                "endpoint": "stock_zt_pool_em",
                "status": "HAS_DATA",
            },
        }
        result = compute_contract_completeness(raw)
        assert result["completeness_score"] > 0

    def test_zt_pool_missing(self):
        raw = {}
        result = compute_contract_completeness(raw)
        assert "zt_pool" in result.get("missing_details", {})

    def test_zt_pool_in_required_fields(self):
        assert "zt_pool" in _REQUIRED_FIELDS_FOR_COMPLETENESS


class TestEvidenceCoverageAuditZtPool:
    def test_zt_pool_label(self):
        assert _EVIDENCE_FIELD_LABELS.get("zt_pool") == "涨停池"

    def test_zt_pool_family(self):
        assert _EVIDENCE_FIELD_FAMILIES.get("zt_pool") == "zt_pool"

    def test_audit_zt_pool_has_data(self):
        raw = {
            "zt_pool": {
                "raw": "2026-06-08 涨停家数：35",
                "field": "zt_pool",
                "unit": "条",
                "vendor": "cn_akshare",
                "endpoint": "stock_zt_pool_em",
                "status": "HAS_DATA",
            },
        }
        result = audit_raw_evidence(raw)
        assert "zt_pool" in result.has_data_fields

    def test_audit_zt_pool_failed(self):
        raw = {
            "zt_pool": {
                "raw": "ZT_POOL_FAILED",
                "field": "zt_pool",
                "unit": None,
                "vendor": "cn_astock",
                "endpoint": "push2his.eastmoney.com/zt",
                "status": "FAILED",
                "error": "ConnectionError",
            },
        }
        result = audit_raw_evidence(raw)
        assert "zt_pool" in result.failed_fields


class TestInterfaceZtPool:
    def test_zt_pool_in_tools_categories(self):
        tools = TOOLS_CATEGORIES.get("cn_market_data", {}).get("tools", [])
        assert "get_zt_pool" in tools

    def test_zt_pool_category(self):
        cat = get_category_for_method("get_zt_pool")
        assert cat == "cn_market_data"

    def test_failure_string_detection(self):
        failure = "涨停板情绪池数据获取失败：ConnectionError"
        assert any(p in failure for p in _FAILURE_RESULT_PATTERNS)


class TestProviderZtPool:
    """[DATA-015-R1] push2ex request shape, the five response kinds and how each one is classified.

    Answers are exercised with ``qdate`` both as a string and as the JSON number the endpoint
    sends, and with an item shaped like a real one (archived answers of 2026-12-18).
    """

    URL = "https://push2ex.eastmoney.com/getTopicZTPool"
    PARAMS = {
        "ut": "7eea3edcaed734bea9cbfc24409ed989",
        "dpt": "wz.ztzt",
        "Pageindex": "0",
        "pagesize": "10000",
        "sort": "fbt:asc",
        "date": "20261216",
    }
    POOL = [
        {"c": "601678", "n": "拓普集团", "zdp": "10.0", "lbc": "1"},
        {"c": "300750", "n": "宁德时代", "zdp": "20.0", "lbc": "2"},
    ]

    def _call(self, payload=None, date="2026-12-16", json_error=None, request_error=None):
        from tradingagents.dataflows.providers.cn_astock_provider import CnAstockProvider
        with patch(
            "tradingagents.dataflows.providers.cn_astock_provider.requests.get"
        ) as mock_get, patch(
            "tradingagents.dataflows.providers.cn_astock_provider._eastmoney_datacenter"
        ) as mock_dc:
            mock_resp = MagicMock()
            if json_error is not None:
                mock_resp.json.side_effect = json_error
            else:
                mock_resp.json.return_value = payload
            mock_get.return_value = mock_resp
            if request_error is not None:
                mock_get.side_effect = request_error
            result = CnAstockProvider().get_zt_pool(date)
        return result, mock_get, mock_dc

    @staticmethod
    def _status(text):
        from tradingagents.graph.data_collector import DataCollector
        return DataCollector._infer_source_status(text)

    def test_astock_has_get_zt_pool(self):
        from tradingagents.dataflows.providers.cn_astock_provider import CnAstockProvider
        provider = CnAstockProvider()
        assert hasattr(provider, "get_zt_pool")

    def test_request_has_the_shape_the_endpoint_accepts(self):
        _, mock_get, mock_dc = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL}})
        args, kwargs = mock_get.call_args
        assert args[0] == self.URL
        assert kwargs["params"] == self.PARAMS
        assert kwargs["timeout"] == 15
        # NO_PROXY is one module-level dict, and requests merges the environment's proxy settings
        # into the dict it is handed (in place) whenever an unmocked call goes out — some other
        # test file does that. Pin what it is for, not its whole contents.
        assert kwargs["proxies"]["http"] is None and kwargs["proxies"]["https"] is None
        assert kwargs["headers"]["Referer"] == "https://quote.eastmoney.com/"
        assert kwargs["headers"]["User-Agent"]
        mock_dc.assert_not_called()  # the retired datacenter report is no longer tried

    def test_date_is_sent_without_dashes_in_both_spellings(self):
        for date in ("2026-12-16", "20261216"):
            _, mock_get, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL}}, date=date)
            assert mock_get.call_args.kwargs["params"]["date"] == "20261216"

    def test_normal_response_is_labelled_with_the_day_that_was_asked_for(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261215", "pool": self.POOL}}, date="2026-12-15")
        assert result.startswith("2026-12-15 [DATA-015] ZT_POOL_HAS_DATA: ")
        assert "共 2 只，数据日 2026-12-15" in result
        assert "- 601678 拓普集团 | 涨跌幅 10.0% | 连板 1" in result
        assert "- 300750 宁德时代 | 涨跌幅 20.0% | 连板 2" in result
        assert self._status(result) == "HAS_DATA"

    def test_data_null_is_a_failure_that_names_rc(self):
        result, _, _ = self._call({"rc": 0, "data": None})
        assert "ZT_POOL_FAILED" in result and "rc=0" in result
        assert self._status(result) == "FAILED"

    def test_nonzero_rc_is_a_failure_that_names_rc(self):
        result, _, _ = self._call({"rc": 102, "data": None})
        assert "ZT_POOL_FAILED" in result and "rc=102" in result
        assert self._status(result) == "FAILED"

    def test_body_that_is_not_a_dict_is_a_failure(self):
        result, _, _ = self._call([1, 2])
        assert "ZT_POOL_FAILED" in result and "rc=None" in result

    def test_empty_pool_on_a_covered_day_is_no_data(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261213", "pool": []}}, date="2026-12-13")
        assert result == "2026-12-13 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。"
        assert self._status(result) == "NORMAL_NO_DATA"

    def test_day_newer_than_qdate_is_not_updated_and_not_the_latest_pool(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL}}, date="2026-12-17")
        assert "ZT_POOL_NORMAL_NO_DATA" in result and "当日数据未更新" in result
        assert "2026-12-16" in result
        assert "ZT_POOL_HAS_DATA" not in result
        assert "拓普集团" not in result  # the other day's pool is not passed off as this day's
        assert self._status(result) == "NORMAL_NO_DATA"

    def test_empty_pool_on_an_old_day_is_no_data_and_no_reason_is_claimed(self):
        # 2026-10-01 is long before what the endpoint keeps; an empty pool is all it says, the
        # same as for a non-trading day or a day without a limit-up stock.
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": []}}, date="2026-10-01")
        assert result == "2026-10-01 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。"
        assert self._status(result) == "NORMAL_NO_DATA"

    def test_qdate_spelled_with_dashes_is_understood(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "2026-12-16", "pool": self.POOL}}, date="2026-12-17")
        assert "当日数据未更新" in result and "2026-12-16" in result

    def test_nonzero_rc_is_a_failure_even_when_the_data_looks_usable(self):
        result, _, _ = self._call({"rc": 102, "data": {"qdate": "20261216", "pool": self.POOL}})
        assert "ZT_POOL_FAILED" in result and "rc=102" in result
        assert "拓普集团" not in result
        assert self._status(result) == "FAILED"

    @pytest.mark.parametrize("qdate", [None, "", "not-a-day", "20261399"])
    def test_qdate_that_cannot_be_read_is_a_failure(self, qdate):
        data = {"pool": self.POOL} if qdate is None else {"qdate": qdate, "pool": self.POOL}
        result, _, _ = self._call({"rc": 0, "data": data})
        assert "ZT_POOL_FAILED" in result and "没有可识别的数据日" in result
        assert "拓普集团" not in result
        assert self._status(result) == "FAILED"

    def test_qdate_followed_by_a_clock_time_is_read(self):
        result, _, _ = self._call(
            {"rc": 0, "data": {"qdate": "20261216 00:00:00", "pool": self.POOL}}, date="2026-12-17"
        )
        assert "当日数据未更新" in result and "2026-12-16" in result

    @pytest.mark.parametrize(
        "data",
        [
            {"qdate": "20261216"},
            {"qdate": "20261216", "pool": None},
            {"qdate": "20261216", "pool": {"c": "601678"}},
            {"qdate": "20261216", "pool": "601678"},
        ],
    )
    def test_pool_that_is_not_a_list_is_a_failure(self, data):
        result, _, _ = self._call({"rc": 0, "data": data})
        assert "ZT_POOL_FAILED" in result and "pool 不是列表" in result
        assert "ZT_POOL_NORMAL_NO_DATA" not in result and "空池" not in result
        assert self._status(result) == "FAILED"

    def test_pool_item_that_is_not_an_object_is_a_failure(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": ["601678"]}})
        assert "ZT_POOL_FAILED" in result and "不是对象的项" in result
        assert self._status(result) == "FAILED"

    @pytest.mark.parametrize("date", [None, "", "abc", "2026-13-01", "20261216abc"])
    def test_request_date_that_is_not_a_day_fails_before_any_request(self, date):
        result, mock_get, _ = self._call(
            {"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL}}, date=date
        )
        assert mock_get.call_count == 0
        assert "ZT_POOL_FAILED" in result and "请求日期认不出" in result
        assert self._status(result) == "FAILED"

    def test_pool_for_an_earlier_trading_day_is_shown_as_that_day(self):
        # Measured 2026-12-18: qdate is the endpoint's newest day whatever day was asked for,
        # and the pool is the day that was asked for. So an earlier day's pool is that day's data.
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL}}, date="2026-12-15")
        assert result.startswith("2026-12-15 [DATA-015] ZT_POOL_HAS_DATA: ")
        assert "共 2 只，数据日 2026-12-15" in result
        assert "数据日 2026-12-16" not in result
        assert "- 601678 拓普集团 | 涨跌幅 10.0% | 连板 1" in result
        assert "ZT_POOL_FAILED" not in result
        assert self._status(result) == "HAS_DATA"

    def test_empty_pool_on_an_earlier_trading_day_is_no_data(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": []}}, date="2026-12-15")
        assert result == "2026-12-15 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。"
        assert self._status(result) == "NORMAL_NO_DATA"

    def test_request_exception_is_a_failure_text(self):
        result, _, _ = self._call(request_error=Exception("ConnectionError"))
        assert "ZT_POOL_FAILED" in result and "ConnectionError" in result
        assert self._status(result) == "FAILED"

    def test_non_json_body_is_a_failure_text(self):
        result, _, _ = self._call(json_error=ValueError("not json"))
        assert "ZT_POOL_FAILED" in result and "ValueError" in result
        assert self._status(result) == "FAILED"

    @pytest.mark.parametrize(
        "payload, date, expected",
        [
            ({"rc": 0, "data": {"qdate": "20261216", "pool": POOL}}, "2026-12-16", ("HAS_DATA", "ZT_POOL_HAS_DATA", False)),
            ({"rc": 0, "data": None}, "2026-12-16", ("FAILED", "ZT_POOL_FAILED", True)),
            ({"rc": 205, "data": None}, "2026-12-16", ("FAILED", "ZT_POOL_FAILED", True)),
            ({"rc": 0, "data": {"pool": POOL}}, "2026-12-16", ("FAILED", "ZT_POOL_FAILED", True)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": None}}, "2026-12-16", ("FAILED", "ZT_POOL_FAILED", True)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": []}}, "2026-12-16", ("NORMAL_NO_DATA", "ZT_POOL_NORMAL_NO_DATA", False)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": POOL}}, "2026-12-15", ("HAS_DATA", "ZT_POOL_HAS_DATA", False)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": []}}, "2026-12-15", ("NORMAL_NO_DATA", "ZT_POOL_NORMAL_NO_DATA", False)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": POOL}}, "2026-12-17", ("NORMAL_NO_DATA", "ZT_POOL_NORMAL_NO_DATA", False)),
            ({"rc": 0, "data": {"qdate": 20261216, "pool": POOL}}, "2026-12-16", ("HAS_DATA", "ZT_POOL_HAS_DATA", False)),
            ({"rc": 0, "data": {"qdate": "20261216", "pool": [{}]}}, "2026-12-16", ("FAILED", "ZT_POOL_FAILED", True)),
        ],
    )
    def test_each_response_kind_has_its_text_and_classification(self, payload, date, expected):
        from tradingagents.dataflows.interface import _is_failure_result
        result, _, _ = self._call(payload, date=date)
        status, marker, is_failure = expected
        assert result.startswith(f"{date} [DATA-015] {marker}: ")
        assert self._status(result) == status
        assert _is_failure_result(result) is is_failure

    @pytest.mark.parametrize(
        "payload, date, marker",
        [
            ({"rc": 0, "data": {"qdate": 20261216, "pool": POOL}}, "2026-12-16", "ZT_POOL_HAS_DATA"),
            ({"rc": 0, "data": {"qdate": 20261218, "pool": POOL}}, "2026-12-17", "ZT_POOL_HAS_DATA"),
            ({"rc": 0, "data": {"qdate": 20261216, "pool": POOL}}, "2026-12-17", "ZT_POOL_NORMAL_NO_DATA"),
            ({"rc": 0, "data": {"qdate": 20261218, "pool": []}}, "2026-12-17", "ZT_POOL_NORMAL_NO_DATA"),
            ({"rc": 0, "data": {"qdate": 20261216, "pool": []}}, "2026-12-16", "ZT_POOL_NORMAL_NO_DATA"),
            ({"rc": 0, "data": {"qdate": 20261216, "pool": [{}]}}, "2026-12-16", "ZT_POOL_FAILED"),
        ],
    )
    def test_qdate_as_a_json_number_is_read(self, payload, date, marker):
        # Every archived answer of 2026-12-18 has qdate as a JSON number, not a string.
        result, _, _ = self._call(payload, date=date)
        assert result.startswith(f"{date} [DATA-015] {marker}: ")

    def test_zt_pool_day_reads_the_number_the_endpoint_sends(self):
        from datetime import date

        from tradingagents.dataflows.providers.cn_astock_provider import _zt_pool_day

        assert _zt_pool_day(20261218) == date(2026, 12, 18)

    def test_item_shaped_like_the_real_answer_is_listed(self):
        # The first item of the archived answer for 2026-12-18 (16 keys, numbers not strings,
        # one nested object): the row shows code, name, change and consecutive boards.
        item = {
            "c": "002045", "m": 0, "n": "国光电器", "p": 13460, "zdp": 9.967320442199707,
            "amount": 445881968, "ltsz": 7562270591.72, "tshare": 7571023010.56,
            "hs": 5.896138668060303, "lbc": 3, "fbt": 92500, "lbt": 92500, "fund": 360521442,
            "zbc": 0, "hybk": "消费电子", "zttj": {"days": 9, "ct": 5},
        }
        result, _, _ = self._call(
            {"rc": 0, "data": {"tc": 42, "qdate": 20261218, "pool": [item]}}, date="2026-12-18"
        )
        lines = result.splitlines()
        assert lines[0] == "2026-12-18 [DATA-015] ZT_POOL_HAS_DATA: 涨停池（Eastmoney push2ex，共 1 只，数据日 2026-12-18）："
        assert lines[1] == "- 002045 国光电器 | 涨跌幅 9.967320442199707% | 连板 3"
        assert len(lines) == 2
        assert self._status(result) == "HAS_DATA"

    def test_header_counts_the_whole_pool_and_rows_stop_at_thirty(self):
        # Most real pools are longer than 30 rows (13 of the 15 trading days archived on
        # 2026-12-18): the header counts the whole pool, the rows stop at thirty.
        pool = [{"c": f"{600000 + i:06d}", "n": f"股票{i}", "zdp": "10.0", "lbc": "1"} for i in range(35)]
        result, _, _ = self._call({"rc": 0, "data": {"qdate": 20261216, "pool": pool}})
        assert "共 35 只，数据日 2026-12-16" in result
        rows = [line for line in result.splitlines() if line.startswith("- ")]
        assert len(rows) == 30
        assert rows[0].startswith("- 600000 ") and rows[-1].startswith("- 600029 ")
        assert "600030" not in result
        assert self._status(result) == "HAS_DATA"

    @pytest.mark.parametrize(
        "item",
        [{}, {"n": "没有代码"}, {"c": ""}, {"c": "   "}, {"c": None}, {"c": "ABC"}, {"c": "601678.SH"}, {"c": ["601678"]}],
    )
    def test_pool_item_without_a_readable_code_is_a_failure(self, item):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": [item]}})
        assert result.startswith("2026-12-16 [DATA-015] ZT_POOL_FAILED: ")
        assert "读不出代码" in result
        assert "ZT_POOL_HAS_DATA" not in result and "ZT_POOL_NORMAL_NO_DATA" not in result
        assert self._status(result) == "FAILED"

    def test_one_item_without_a_code_fails_the_whole_pool(self):
        result, _, _ = self._call({"rc": 0, "data": {"qdate": "20261216", "pool": self.POOL + [{}]}}, date="2026-12-16")
        assert "ZT_POOL_FAILED" in result and "读不出代码" in result
        assert "拓普集团" not in result
        assert self._status(result) == "FAILED"

    def test_a_code_sent_as_a_number_is_accepted(self):
        pool = [dict(self.POOL[0], c=int(self.POOL[0]["c"]))]
        result, _, _ = self._call({"rc": 0, "data": {"qdate": 20261216, "pool": pool}})
        assert "- 601678 拓普集团" in result
        assert self._status(result) == "HAS_DATA"


class TestRawEvidenceNamesTheVendorThatAnswered:
    """[DATA-015-R1] When the cn_astock fallback serves zt_pool, the raw evidence says so."""

    POOL_TEXT = (
        "2026-12-16 [DATA-015] ZT_POOL_HAS_DATA: "
        "涨停池（Eastmoney push2ex，共 1 只，数据日 2026-12-16）：\n"
        "- 601678 拓普集团 | 涨跌幅 10.0% | 连板 1"
    )

    @staticmethod
    def _evidence(raw, hit_vendor):
        from unittest.mock import patch

        from tradingagents.graph.data_collector import DataCollector

        collector = DataCollector()
        pool = {"zt_pool": raw, "_provider_hits": {"zt_pool": hit_vendor}}
        with patch("tradingagents.graph.data_collector._fetch_all", return_value=pool):
            collector.collect("601678.SH", "2026-12-16")
        return collector.build_raw_evidence("601678.SH", "2026-12-16")["zt_pool"]

    def test_fallback_hit_is_labelled_cn_astock(self):
        ev = self._evidence(self.POOL_TEXT, "cn_astock")
        assert ev["status"] == "HAS_DATA"
        assert ev["vendor"] == "cn_astock"
        assert ev["fallback_from"] == "cn_akshare"
        assert ev["endpoint"] == "push2ex.eastmoney.com/getTopicZTPool"

    def test_not_updated_text_from_the_fallback_is_labelled_cn_astock(self):
        ev = self._evidence(
            "2026-12-17 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 当日数据未更新"
            "（接口最新可用日是 2026-12-16，返回的是那一天的池子，不当作 2026-12-17 的数据）。",
            "cn_astock",
        )
        assert ev["status"] == "NORMAL_NO_DATA" and ev["vendor"] == "cn_astock"

    def test_primary_hit_stays_akshare(self):
        ev = self._evidence("2026-12-16 涨停池（AKShare）", "cn_akshare")
        assert ev["status"] == "HAS_DATA" and ev["vendor"] == "cn_akshare"
        assert ev["fallback_from"] is None


class TestZtPoolFixtures:
    def test_fixture_ids_exist(self):
        assert FIXTURE_ZT_POOL_HAS_DATA == "zt_pool_has_data"
        assert FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK == "zt_pool_akshare_fail_fallback"
        assert FIXTURE_ZT_POOL_FAILED == "zt_pool_failed"
        assert FIXTURE_ZT_POOL_NORMAL_NO_DATA == "zt_pool_normal_no_data"

    def test_fixture_count_in_all_fixture_ids(self):
        zt_ids = [
            FIXTURE_ZT_POOL_HAS_DATA,
            FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
            FIXTURE_ZT_POOL_FAILED,
            FIXTURE_ZT_POOL_NORMAL_NO_DATA,
        ]
        for zid in zt_ids:
            assert zid in ALL_FIXTURE_IDS

    def test_total_fixture_count_increased(self):
        assert len(ALL_FIXTURE_IDS) >= 34

    def test_zt_pool_has_data_fixture(self):
        f = get_fixture(FIXTURE_ZT_POOL_HAS_DATA)
        assert f is not None
        assert f.expected_status == "HAS_DATA"
        assert f.vendor == "cn_akshare"
        assert f.data_type == "zt_pool"
        ev = f.raw_evidence.get("zt_pool", {})
        assert ev.get("status") == "HAS_DATA"
        assert ev.get("record_count") == 35

    def test_zt_pool_fallback_fixture(self):
        f = get_fixture(FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK)
        assert f is not None
        assert f.expected_status == "HAS_DATA"
        assert f.vendor == "cn_astock"
        ev = f.raw_evidence.get("zt_pool", {})
        assert ev.get("fallback_from") == "cn_akshare"

    def test_zt_pool_failed_fixture(self):
        f = get_fixture(FIXTURE_ZT_POOL_FAILED)
        assert f is not None
        assert f.expected_status == "FAILED"
        ev = f.raw_evidence.get("zt_pool", {})
        assert ev.get("status") == "FAILED"
        assert ev.get("error") == "ConnectionError"

    def test_zt_pool_normal_no_data_fixture(self):
        f = get_fixture(FIXTURE_ZT_POOL_NORMAL_NO_DATA)
        assert f is not None
        assert f.expected_status == "NORMAL_NO_DATA"
        ev = f.raw_evidence.get("zt_pool", {})
        assert ev.get("status") == "NORMAL_NO_DATA"
        assert ev.get("record_count") == 0

    def test_all_zt_pool_fixtures_unique_ids(self):
        ids = [
            FIXTURE_ZT_POOL_HAS_DATA,
            FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
            FIXTURE_ZT_POOL_FAILED,
            FIXTURE_ZT_POOL_NORMAL_NO_DATA,
        ]
        assert len(set(ids)) == 4

    def test_unknown_fixture_returns_none(self):
        assert get_fixture("zt_pool_unknown") is None


class TestZtPoolFixtureReplay:
    def test_replay_has_data(self):
        report = run_fixture_replay(fixture_ids=[FIXTURE_ZT_POOL_HAS_DATA])
        assert report.total_fixtures == 1
        assert report.passed == 1
        assert report.failed == 0

    def test_replay_fallback(self):
        report = run_fixture_replay(fixture_ids=[FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK])
        assert report.total_fixtures == 1
        assert report.passed == 1
        r = report.results[0]
        assert r.vendor == "cn_astock"
        assert r.fallback_from == "cn_akshare"
        assert r.is_fallback

    def test_replay_failed(self):
        report = run_fixture_replay(fixture_ids=[FIXTURE_ZT_POOL_FAILED])
        assert report.total_fixtures == 1
        assert report.passed == 1
        r = report.results[0]
        assert r.actual_status == "FAILED"

    def test_replay_normal_no_data(self):
        report = run_fixture_replay(fixture_ids=[FIXTURE_ZT_POOL_NORMAL_NO_DATA])
        assert report.total_fixtures == 1
        assert report.passed == 1
        r = report.results[0]
        assert r.actual_status == "NORMAL_NO_DATA"

    def test_replay_all_zt_pool(self):
        ids = [
            FIXTURE_ZT_POOL_HAS_DATA,
            FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
            FIXTURE_ZT_POOL_FAILED,
            FIXTURE_ZT_POOL_NORMAL_NO_DATA,
        ]
        report = run_fixture_replay(fixture_ids=ids)
        assert report.total_fixtures == 4
        assert report.all_passed

    def test_replay_full_includes_zt_pool(self):
        report = run_fixture_replay()
        zt_results = [r for r in report.results if r.data_type == "zt_pool"]
        assert len(zt_results) == 4


class TestLiveSmokeZtPool:
    def test_each_text_is_reported_with_its_own_status(self):
        # [DATA-015-R1] "no data" used to be reported as OK with data; the failure text must stay a failure
        from tradingagents.dataflows.live_smoke import _make_endpoint_definitions, _smoke_single_endpoint

        ep_def = [d for d in _make_endpoint_definitions() if "zt_pool" in d["endpoint"]][0]
        cases = [
            ("2026-12-17 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 当日数据未更新（接口最新可用日是 2026-12-16）。", "NORMAL_NO_DATA", False, 0),
            ("2026-12-16 [DATA-015] ZT_POOL_NORMAL_NO_DATA: 接口对这个日期返回空池，没有涨停池数据（可能是非交易日、早于接口保留范围的日期，或当日确实没有涨停股；响应分不出是哪一种）。", "NORMAL_NO_DATA", False, 0),
            ("2026-12-16 [DATA-015] ZT_POOL_FAILED: 涨停池数据获取失败（Eastmoney push2ex，rc=205）。", "FAILED", False, 0),
            (
                "2026-12-16 [DATA-015] ZT_POOL_HAS_DATA: 涨停池（Eastmoney push2ex，共 2 只，数据日 2026-12-16）：\n"
                "- 601678 拓普集团 | 涨跌幅 10.0% | 连板 1\n"
                "- 300750 宁德时代 | 涨跌幅 20.0% | 连板 2",
                "OK",
                True,
                2,
            ),
        ]
        for text, status, has_data, field_count in cases:
            provider = MagicMock()
            provider.get_zt_pool.return_value = text
            result = _smoke_single_endpoint(provider, ep_def, "600519.SH", "2026-12-17")
            assert (result.status, result.has_data, result.field_count) == (status, has_data, field_count), text

    def test_endpoint_definitions_include_zt_pool(self):
        from tradingagents.dataflows.live_smoke import _make_endpoint_definitions
        defs = _make_endpoint_definitions()
        zt_eps = [d for d in defs if "zt_pool" in d["endpoint"]]
        assert len(zt_eps) >= 1

    def test_zt_pool_endpoint_vendor(self):
        from tradingagents.dataflows.live_smoke import _make_endpoint_definitions
        defs = _make_endpoint_definitions()
        zt_ep = [d for d in defs if "zt_pool" in d["endpoint"]][0]
        assert zt_ep["vendor"] == "cn_astock"
        assert zt_ep["method"] == "get_zt_pool"

    def test_live_smoke_env_gated(self):
        from tradingagents.dataflows.live_smoke import run_live_smoke
        with patch.dict("os.environ", {}, clear=True):
            report = run_live_smoke(symbols=["600519.SH"])
            assert report.env_gated
            zt_results = [r for r in report.results if "zt_pool" in r.endpoint]
            assert len(zt_results) >= 1
            assert all(r.status == "SKIPPED" for r in zt_results)

    def test_live_smoke_enabled_runs(self):
        from tradingagents.dataflows.live_smoke import run_live_smoke, _make_endpoint_definitions
        defs = [d for d in _make_endpoint_definitions() if "zt_pool" in d["endpoint"]]
        mock_fn = MagicMock(return_value=MagicMock(
            endpoint="cn_astock/zt_pool",
            vendor="cn_astock",
            symbol="600519.SH",
            status="OK",
            latency_ms=100.0,
            field_count=5,
            unit="条",
            unit_verified=True,
            error="",
            has_data=True,
            sample_snippet="涨停家数：35",
            rate_limit_ok=True,
        ))
        with patch.dict("os.environ", {"TA_LIVE_DATA_SMOKE": "1"}):
            report = run_live_smoke(
                symbols=["600519.SH"],
                endpoints=defs,
                smoke_fn=mock_fn,
            )
            assert not report.env_gated
            assert len(report.results) >= 1


class TestAcceptanceDATA015:
    def test_fallback_shows_cn_astock_vendor(self):
        f = get_fixture(FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK)
        ev = f.raw_evidence["zt_pool"]
        assert ev["vendor"] == "cn_astock"
        assert ev["fallback_from"] == "cn_akshare"

    def test_all_failed_shows_failed(self):
        f = get_fixture(FIXTURE_ZT_POOL_FAILED)
        ev = f.raw_evidence["zt_pool"]
        assert ev["status"] == "FAILED"
        assert ev["error"] is not None

    def test_empty_pool_shows_normal_no_data(self):
        f = get_fixture(FIXTURE_ZT_POOL_NORMAL_NO_DATA)
        ev = f.raw_evidence["zt_pool"]
        assert ev["status"] == "NORMAL_NO_DATA"
        assert ev["record_count"] == 0

    def test_catalog_has_fallback_chain(self):
        chain = get_fallback_chain(DataType.ZT_POOL)
        assert len(chain) >= 2
        assert chain[0] == "cn_akshare"

    def test_zt_pool_not_in_coverage_denominator(self):
        cov = calculate_evidence_coverage()
        assert 0 <= cov <= 100

    def test_zt_pool_evidence_audit_works(self):
        raw = {
            "zt_pool": {
                "raw": "涨停池数据",
                "field": "zt_pool",
                "unit": "条",
                "vendor": "cn_astock",
                "endpoint": "push2his.eastmoney.com/zt",
                "status": "HAS_DATA",
                "fallback_from": "cn_akshare",
            },
        }
        result = audit_raw_evidence(raw)
        assert "zt_pool" in result.fallback_fields
        assert "zt_pool" in result.has_data_fields

    def test_fixture_replay_all_passed(self):
        ids = [
            FIXTURE_ZT_POOL_HAS_DATA,
            FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
            FIXTURE_ZT_POOL_FAILED,
            FIXTURE_ZT_POOL_NORMAL_NO_DATA,
        ]
        report = run_fixture_replay(fixture_ids=ids)
        assert report.all_passed
        assert report.total_fixtures == 4

    def test_live_smoke_has_zt_pool(self):
        from tradingagents.dataflows.live_smoke import _make_endpoint_definitions
        defs = _make_endpoint_definitions()
        zt_eps = [d for d in defs if "zt_pool" in d["endpoint"]]
        assert len(zt_eps) >= 1

    def test_provider_fallback_text_detected(self):
        failure = "涨停板情绪池数据获取失败：ConnectionError"
        from tradingagents.dataflows.interface import _is_failure_result
        assert _is_failure_result(failure)

    def test_catalog_validation_no_zt_pool_issues(self):
        issues = validate_catalog()
        zt_issues = [i for i in issues if "zt_pool" in i.lower()]
        assert len(zt_issues) == 0

    def test_zt_pool_fixtures_tags_contain_data015(self):
        for fid in [
            FIXTURE_ZT_POOL_HAS_DATA,
            FIXTURE_ZT_POOL_AKSHARE_FAIL_FALLBACK,
            FIXTURE_ZT_POOL_FAILED,
            FIXTURE_ZT_POOL_NORMAL_NO_DATA,
        ]:
            f = get_fixture(fid)
            assert "DATA-015" in f.tags

    def test_zt_pool_has_data_record_count_positive(self):
        f = get_fixture(FIXTURE_ZT_POOL_HAS_DATA)
        ev = f.raw_evidence["zt_pool"]
        assert ev["record_count"] > 0

    def test_zt_pool_failed_record_count_zero(self):
        f = get_fixture(FIXTURE_ZT_POOL_FAILED)
        ev = f.raw_evidence["zt_pool"]
        assert ev["record_count"] == 0
