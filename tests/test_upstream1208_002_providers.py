"""[UPSTREAM-1208-002] point_in_time_honesty — 兜底 provider 层测试.

覆盖 cn_astock_provider / cn_akshare_provider：
- 三张财报表按公告日（或法定截止日）截断；
- 过滤后为空时的说明文案与降级约束；
- 实时快照接口（get_fundamentals / get_insider_transactions）历史日期告警；
- astock get_global_news 丢弃分析日之后的快讯；
- 本就按时点取数的接口（get_indicators / akshare get_global_news）补时点测试。

全部使用 fake 上游 / monkeypatch，不触网、不调用 LLM。“今天”固定为 2026-12-08。
"""

from __future__ import annotations

import datetime as dt
import os
import time
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from tradingagents.dataflows.providers import point_in_time
from tradingagents.dataflows.providers.cn_akshare_provider import (
    CnAkshareProvider,
    _NoPublishedAsOf,
)
from tradingagents.dataflows.providers.cn_astock_provider import CnAstockProvider
from tradingagents.dataflows.providers.point_in_time import THS_DEADLINE_HINT

TODAY = "2026-12-08"


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch):
    monkeypatch.setattr(point_in_time, "today_iso", lambda: TODAY)


@pytest.fixture
def _process_tz(request):
    """把测试进程时区切到 request.param，结束后恢复原 TZ（没有就删掉）。"""
    old_tz = os.environ.get("TZ")
    os.environ["TZ"] = request.param
    time.tzset()
    yield request.param
    if old_tz is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = old_tz
    if hasattr(time, "tzset"):
        time.tzset()


# ---------------------------------------------------------------------------
# astock：三张财报表按时点截断（patch _sina_financial_report）
# ---------------------------------------------------------------------------


def _astock_rows() -> list[dict]:
    return [
        {
            "report_date": "20260930",
            "_公告日": "20261031",        # 分析日 2026-10-15 之后公布 → 丢
            "_入库时间": 1793356805,      # 2026-10-30 18:40:05 北京（=2026-10-30 10:40:05 UTC）
            "营业总收入": "300",
            "净利润": "150",
        },
        {
            "report_date": "20260630",
            "_公告日": "20260828",        # 分析日之前公布 → 留
            "_入库时间": 1787839200,      # 2026-08-27 22:00:00 北京（=2026-08-27 14:00:00 UTC），
            "营业总收入": "200",          #   晚于报告期、不晚于公告日，自洽
            "净利润": "100",
        },
    ]


@pytest.mark.parametrize(
    "getter,report_type,title,no_data_marker",
    [
        ("get_balance_sheet", "fzb", "## Balance Sheet (600519.SH)", "No balance sheet data found"),
        ("get_cashflow", "llb", "## Cashflow (600519.SH)", "No cashflow data found"),
        ("get_income_statement", "lrb", "## Income Statement (600519.SH)", "No income statement data found"),
    ],
)
def test_astock_statements_drop_rows_published_after_analysis_day(
    monkeypatch, getter, report_type, title, no_data_marker
):
    provider = CnAstockProvider()
    captured: dict = {}

    def fake_report(code, rtype):
        captured["code"] = code
        captured["rtype"] = rtype
        return _astock_rows()

    monkeypatch.setattr(provider, "_sina_financial_report", fake_report)
    result = getattr(provider, getter)("600519.SH", curr_date="2026-10-15")
    assert captured["rtype"] == report_type
    assert "20260630" in result  # 已公布的报告期留下
    assert "20260930" not in result and "20261031" not in result  # 未公布的丢掉
    assert "20260828" not in result  # 公告日期列只用于判断，不得出现在表里
    assert "_公告日" not in result and "_入库时间" not in result  # 内部键不外泄
    assert "point_in_time=published -->" in result  # 全部按公告日可见
    assert "新浪财报里有" not in result  # 没有提示行
    assert f"<!-- source=sina_finance as_of=2026-10-15 point_in_time=published -->" in result
    assert result.startswith(title)
    assert no_data_marker not in result


def _statement_payload_status(raw: str):
    from tradingagents.dataflows.financial_fact_bundle import (
        NORMAL_NO_DATA,
        _statement_payload_status,
    )

    return _statement_payload_status(raw), NORMAL_NO_DATA


@pytest.mark.parametrize(
    "getter,noun,title",
    [
        ("get_balance_sheet", "balance sheet", "## Balance Sheet (600519.SH)"),
        ("get_cashflow", "cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "income statement", "## Income Statement (600519.SH)"),
    ],
)
def test_astock_statements_all_invisible_notice_is_recognized_no_data(
    monkeypatch, getter, noun, title
):
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20261231", "_公告日": "20270331", "_入库时间": None, "净利润": "9"},
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": None, "净利润": "8"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = getattr(provider, getter)("600519.SH", curr_date="2026-10-15")

    assert result.startswith(title)
    assert f"No {noun} data found for 600519.SH as of 2026-10-15" in result
    assert "2026-10-15" in result
    assert "没有已公布" in result
    assert "这不是" in result
    assert "只返回最近 20 期" in result
    status, expected = _statement_payload_status(result)
    assert status == expected  # 不得被判成 QUERY_FAILED


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_balance_sheet", "## Balance Sheet (600519.SH)"),
        ("get_cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "## Income Statement (600519.SH)"),
    ],
)
def test_astock_statements_today_without_internal_keys_marks_deadline_assumption(monkeypatch, getter, title):
    # 行里没有内部键（两个日期都缺）→ 全部按法定截止日推定：
    # 注释写 statutory_deadline 并带提示行（列出报告期）
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20260930", "营业总收入": "300", "净利润": "150"},
        {"report_date": "20260630", "营业总收入": "200", "净利润": "100"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = getattr(provider, getter)("600519.SH", curr_date=TODAY)

    lines = [line for line in result.splitlines() if line.strip()]
    assert lines[0] == title
    assert lines[1] == f"<!-- source=sina_finance as_of={TODAY} point_in_time=statutory_deadline -->"
    assert lines[2] == (
        "> 注意：新浪财报里有 2 期没有可用的公告日与入库时间"
        f"（报告期 20260930、20260630），这些期只按法定披露截止日推定："
        "截止日过了才当作已公布。所以提前披露的报表要等到截止日之后才看得到，"
        "逾期披露的则可能提前可见。"
    )
    assert "20260930" in result and "20260630" in result  # 当天分析各期都在
    assert "_公告日" not in result and "_入库时间" not in result


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_balance_sheet", "## Balance Sheet (600519.SH)"),
        ("get_cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "## Income Statement (600519.SH)"),
    ],
)
def test_astock_statements_today_with_publish_dates_only_one_comment_line(monkeypatch, getter, title):
    # 全部行都有公告日/入库时间且已公布 → 注释 published、没有提示行
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
        {"report_date": "20260630", "_公告日": "20260828", "_入库时间": 1787839200, "净利润": "100"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = getattr(provider, getter)("600519.SH", curr_date=TODAY)

    lines = [line for line in result.splitlines() if line.strip()]
    assert lines[0] == title
    assert lines[1] == f"<!-- source=sina_finance as_of={TODAY} point_in_time=published -->"
    assert sum("source=sina_finance" in line for line in lines) == 1
    assert "新浪财报里有" not in result  # 无提示行
    assert "20260930" in result and "20260630" in result
    assert "_公告日" not in result and "_入库时间" not in result


def test_astock_statements_without_report_date_column_returns_cannot_judge(monkeypatch):
    provider = CnAstockProvider()
    rows = [{"营业总收入": "300", "净利润": "150"}]  # V1 行列表分支：无 report_date
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_income_statement("600519.SH", curr_date="2026-10-15")

    assert result == (
        "## Income Statement (600519.SH)\n\n"
        "No income statement data found for 600519.SH as of 2026-10-15："
        "无法判断各期财报在分析日 2026-10-15 之前是否已公布"
        "（接口未返回可识别的报告期），按无数据处理。"
    )
    status, expected = _statement_payload_status(result)
    assert status == expected


@pytest.mark.parametrize("getter", ["get_balance_sheet", "get_cashflow", "get_income_statement"])
def test_astock_statements_invalid_curr_date_raises_value_error(monkeypatch, getter):
    provider = CnAstockProvider()
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: [])
    with pytest.raises(ValueError):
        getattr(provider, getter)("600519.SH", curr_date="bad-date")


def test_astock_income_anchor_600519_q3_visible_on_publish_day_not_before(monkeypatch):
    # 实测锚点：publish_date 20261031、update_time 1793356805（北京 2026-10-30 18:40:05）
    provider = CnAstockProvider()
    rows = [
        {
            "report_date": "20260930",
            "_公告日": "20261031",
            "_入库时间": 1793356805,
            "营业总收入": "300",
            "净利润": "150",
        }
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)
    assert "20260930" not in provider.get_income_statement("600519.SH", curr_date="2026-10-30")
    assert "20260930" in provider.get_income_statement("600519.SH", curr_date="2026-10-31")


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_balance_sheet", "## Balance Sheet (002409.SZ)"),
        ("get_cashflow", "## Cashflow (002409.SZ)"),
        ("get_income_statement", "## Income Statement (002409.SZ)"),
    ],
)
def test_astock_income_fallback_rows_without_internal_keys_use_deadline(monkeypatch, getter, title):
    # test_fund002 兼容：旧行（只有 report_date，两个日期都缺）→ 按法定截止日推定。
    # 三个 getter 都要断言到 statutory_deadline 标签与提示行。
    provider = CnAstockProvider()
    rows = [{"report_date": "20260331", "营业总收入": "1972760000", "净利润": "266687960"}]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = getattr(provider, getter)("002409.SZ")

    assert result.startswith(title)
    assert "20260331" in result  # 截止日 2026-04-30 已过 → 可见
    assert "source=sina_finance" in result
    assert "point_in_time=statutory_deadline" in result
    assert "报告期 20260331" in result
    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in result


# ---------------------------------------------------------------------------
# akshare：三张财报表按时点截断（fake ak）
# ---------------------------------------------------------------------------


class _FakeAkshare:
    """记录调用并回放 fixture 帧；支撑财报三表 / fundamentals / 股东 / 新闻。"""

    def __init__(self):
        self.sina_calls: list[tuple] = []
        self.sina_frame: pd.DataFrame | None = None
        self.sina_error: Exception | None = None
        self.ths_calls: list[tuple] = []
        self.ths_frame: pd.DataFrame | None = None
        self.main_holder_frame: pd.DataFrame | None = None
        self.news_cctv_calls: list[str] = []
        self.news_by_date: dict[str, pd.DataFrame] = {}

    # ── 新浪财报宽表 ──
    def stock_financial_report_sina(self, stock=None, symbol=None):
        self.sina_calls.append((stock, symbol))
        if self.sina_error is not None:
            raise self.sina_error
        if self.sina_frame is None:
            raise ValueError("empty dataframe")
        return self.sina_frame

    # ── 同花顺摘要长表 ──
    def stock_financial_abstract_new_ths(self, symbol=None, indicator=None):
        self.ths_calls.append((symbol, indicator))
        if self.ths_frame is None:
            raise ValueError("empty dataframe")
        return self.ths_frame

    # ── 股东名单 ──
    def stock_main_stock_holder(self, stock=None):
        if self.main_holder_frame is None:
            raise ValueError("empty")
        return self.main_holder_frame

    # ── CCTV 新闻 ──
    def news_cctv(self, date: str):
        self.news_cctv_calls.append(date)
        frame = self.news_by_date.get(date)
        if frame is None:
            return pd.DataFrame()
        return frame

    # ── fundamentals 三源（默认全失败） ──
    def stock_individual_info_em(self, symbol=None):
        raise ConnectionError("em down")

    def stock_individual_basic_info_xq(self, symbol=None):
        raise ConnectionError("xq down")

    def stock_profile_cninfo(self, symbol=None):
        raise ConnectionError("cninfo down")

    def stock_financial_abstract(self, symbol=None):
        raise ConnectionError("abstract down")


def _akshare_with(fake: _FakeAkshare) -> CnAkshareProvider:
    provider = CnAkshareProvider()
    provider._ak = lambda: fake
    return provider


def _akshare_sina_wide(with_holder_cols: bool = True) -> pd.DataFrame:
    data = {
        "报告日": ["20260930", "20260630"],
        "货币资金": ["100", "90"],
        "资产总计": ["500", "480"],
        "负债合计": ["200", "190"],
        "短期借款": ["10", "9"],
        "应付账款": ["20", "18"],
        "存货": ["30", "28"],
    }
    if with_holder_cols:
        data["公告日期"] = ["20261031", "20260828"]
        data["更新日期"] = ["2026-10-30T18:40:05", "2026-08-28T09:00:00"]
    return pd.DataFrame(data)


def test_akshare_balance_sheet_filters_by_publish_date_and_drops_helper_columns():
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_sina_wide()
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-10-15")

    assert "20260630" in result  # 已公布保留
    assert "20260930" not in result  # 未公布丢弃
    assert "公告日期" not in result and "更新日期" not in result  # 判断列不得出现在表里
    assert "<!-- source=sina_finance as_of=2026-10-15 point_in_time=published -->" in result
    assert "新浪财报里有" not in result  # 没有提示行
    assert result.startswith("## Balance Sheet (600519.SH)")


def test_akshare_balance_sheet_non_priority_branch_still_drops_holder_columns():
    # 少于 6 个优先列 → 走“剔除全 NaN 列”分支，公告/更新列也不能出现在返回表里
    fake = _FakeAkshare()
    fake.sina_frame = pd.DataFrame(
        {
            "报告日": ["20260930", "20260630"],
            "货币资金": ["100", "90"],
            "公告日期": ["20261031", "20260828"],
            "更新日期": ["2026-10-30T18:40:05", "2026-08-28T09:00:00"],
        }
    )
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert "公告日期" not in result and "更新日期" not in result
    assert "20260930" in result and "20260630" in result  # 今天分析各期都在


def test_akshare_sina_empty_after_filter_does_not_fall_back_to_ths():
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_sina_wide()
    # 两期都在分析日之后才公布/入库
    fake.sina_frame["公告日期"] = ["20261031", "20261105"]
    fake.sina_frame["更新日期"] = ["2026-10-30T18:40:05", "2026-11-05T09:00:00"]
    fake.ths_frame = pd.DataFrame({"report_date": ["20251231"], "净利润": ["1"]})
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-10-15")

    assert fake.ths_calls == []  # 主源判定“分析日时尚未公布”不得降级到同花顺
    assert "No balance sheet data found for 600519.SH as of 2026-10-15" in result
    assert "分析日 2026-10-15 之前没有已公布的报告期" in result
    assert "新浪财报" in result
    assert "这不是" in result
    assert "20260930" not in result and "20260630" not in result
    status, expected = _statement_payload_status(result)
    assert status == expected


def _akshare_ths_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "report_date": ["20260930", "20260630", "20260331"],
            "净利润": ["150", "100", "80"],
        }
    )


def test_akshare_ths_fallback_uses_statutory_deadline_with_visible_hint():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = _akshare_ths_frame()
    provider = _akshare_with(fake)

    # 截止日：2026Q3→2026-10-31、2026Q2→2026-08-31、2026Q1→2026-04-30
    result = provider.get_balance_sheet("600519.SH", curr_date="2026-09-01")

    assert len(fake.ths_calls) == 1
    assert "<!-- source=ths_abstract as_of=2026-09-01 point_in_time=statutory_deadline -->" in result
    assert "注意：同花顺摘要不提供公告日期" in result
    assert "20260630" in result and "20260331" in result  # 截止日已过 → 可见
    assert "20260930" not in result  # 截止日未到 → 不可见


def test_akshare_ths_fallback_empty_after_filter_returns_notice():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = pd.DataFrame({"report_date": ["20260930"], "净利润": ["150"]})
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-07-01")

    assert "No balance sheet data found for 600519.SH as of 2026-07-01" in result
    assert "分析日 2026-07-01 之前没有已公布的报告期" in result
    assert "同花顺摘要" in result
    assert "注意：同花顺摘要不提供公告日期" not in result
    status, expected = _statement_payload_status(result)
    assert status == expected


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_balance_sheet", "## Balance Sheet (600519.SH)"),
        ("get_cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "## Income Statement (600519.SH)"),
    ],
)
def test_akshare_sina_frame_without_holder_columns_uses_deadline_estimate(getter, title):
    # 两个日期都缺 → 按法定截止日推定；2026Q3→2026-10-31、2026Q2→2026-08-31 均已过。
    # 三个 getter 都要断言到 statutory_deadline 标签与提示行
    # （get_cashflow/get_income_statement 走 _financial_report_sina 的调用方路径）。
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_sina_wide(with_holder_cols=False)
    provider = _akshare_with(fake)

    result = getattr(provider, getter)("600519.SH", curr_date="2026-11-15")

    assert result.startswith(title)
    assert "20260930" in result and "20260630" in result
    assert "<!-- source=sina_finance as_of=2026-11-15 point_in_time=statutory_deadline -->" in result
    assert "> 注意：新浪财报里有 2 期没有可用的公告日与入库时间" in result
    assert "报告期 20260930、20260630" in result


def test_akshare_balance_sheet_today_matches_old_format_plus_comment():
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_sina_wide()
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    lines = [line for line in result.splitlines() if line.strip()]
    assert lines[0] == "## Balance Sheet (600519.SH)"
    assert lines[1] == f"<!-- source=sina_finance as_of={TODAY} point_in_time=published -->"
    assert "20260930" in result and "20260630" in result


def test_akshare_cashflow_and_income_filters_and_notice():
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_sina_wide()
    provider = _akshare_with(fake)

    cash = provider.get_cashflow("600519.SH", curr_date="2026-10-15")
    assert cash.startswith("## Cashflow (600519.SH)")
    assert "20260930" not in cash and "20260630" in cash
    assert "<!-- source=sina_finance as_of=2026-10-15 point_in_time=published -->" in cash

    fake2 = _FakeAkshare()
    fake2.sina_frame = pd.DataFrame(
        {
            "报告日": ["20261231"],
            "公告日期": ["20270331"],
            "更新日期": ["2027-03-31T10:00:00"],
            "营业总收入": ["300"],
            "营业收入": ["300"],
            "营业总成本": ["150"],
            "营业成本": ["120"],
        }
    )
    income = _akshare_with(fake2).get_income_statement("600519.SH", curr_date="2026-10-15")
    assert income.startswith("## Income Statement (600519.SH)")
    assert "No income statement data found for 600519.SH as of 2026-10-15" in income
    assert "没有已公布的报告期" in income
    status, expected = _statement_payload_status(income)
    assert status == expected


def test_akshare_statements_invalid_curr_date_raises_value_error():
    provider = _akshare_with(_FakeAkshare())
    with pytest.raises(ValueError):
        provider.get_balance_sheet("600519.SH", curr_date="bad")
    with pytest.raises(ValueError):
        provider.get_cashflow("600519.SH", curr_date="bad")
    with pytest.raises(ValueError):
        provider.get_income_statement("600519.SH", curr_date="bad")


def test_no_published_as_of_carries_notice_attribute():
    exc = _NoPublishedAsOf("说明文本")
    assert exc.notice == "说明文本"


# ---------------------------------------------------------------------------
# B：两种说明（两个 provider × 三张表 × 两种说明）都必须被下游判为 NORMAL_NO_DATA
# ---------------------------------------------------------------------------


def _akshare_future_published_wide() -> pd.DataFrame:
    frame = _akshare_sina_wide()
    frame["公告日期"] = ["20261105", "20261106"]  # 两期都在分析日之后公布
    frame["更新日期"] = ["2026-11-05T10:00:00", "2026-11-06T10:00:00"]
    return frame


@pytest.mark.parametrize(
    "getter,noun",
    [
        ("get_balance_sheet", "balance sheet"),
        ("get_cashflow", "cashflow"),
        ("get_income_statement", "income statement"),
    ],
)
def test_notice_outputs_are_recognized_as_no_data_by_financial_fact_bundle(monkeypatch, getter, noun):
    # astock：一期都不可见 → none_visible_notice
    astock = CnAstockProvider()
    monkeypatch.setattr(
        astock,
        "_sina_financial_report",
        lambda code, rtype: [{"report_date": "20261231", "_公告日": "20270331", "_入库时间": None}],
    )
    astock_none = getattr(astock, getter)("600519.SH", curr_date="2026-10-15")
    assert f"No {noun} data found for 600519.SH as of 2026-10-15" in astock_none
    assert "没有已公布" in astock_none and "这不是" in astock_none
    status, expected = _statement_payload_status(astock_none)
    assert status == expected

    # astock：没有可识别报告期 → cannot_judge_notice
    monkeypatch.setattr(
        astock, "_sina_financial_report", lambda code, rtype: [{"净利润": "1"}]
    )
    astock_cannot = getattr(astock, getter)("600519.SH", curr_date="2026-10-15")
    assert f"No {noun} data found for 600519.SH as of 2026-10-15" in astock_cannot
    assert "无法判断" in astock_cannot and "按无数据处理" in astock_cannot
    status, expected = _statement_payload_status(astock_cannot)
    assert status == expected

    # akshare：一期都不可见（新浪主路径）→ none_visible_notice
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_future_published_wide()
    akshare_none = getattr(_akshare_with(fake), getter)("600519.SH", curr_date="2026-10-15")
    assert f"No {noun} data found for 600519.SH as of 2026-10-15" in akshare_none
    assert "没有已公布" in akshare_none and "这不是" in akshare_none
    status, expected = _statement_payload_status(akshare_none)
    assert status == expected

    # akshare：帧里没有可识别「报告日」→ cannot_judge_notice
    fake2 = _FakeAkshare()
    fake2.sina_frame = pd.DataFrame({"货币资金": ["100"], "资产总计": ["500"]})
    akshare_cannot = getattr(_akshare_with(fake2), getter)("600519.SH", curr_date="2026-10-15")
    assert f"No {noun} data found for 600519.SH as of 2026-10-15" in akshare_cannot
    assert "无法判断" in akshare_cannot and "按无数据处理" in akshare_cannot
    status, expected = _statement_payload_status(akshare_cannot)
    assert status == expected


def test_akshare_sina_frame_without_report_date_column_returns_cannot_judge():
    # C：帧里没有任何可识别「报告日」→ 说明必须是“无法判断”，不得谎称“没有一期公布”
    fake = _FakeAkshare()
    fake.sina_frame = pd.DataFrame({"货币资金": ["100"], "资产总计": ["500"]})
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-10-15")

    assert "No balance sheet data found for 600519.SH as of 2026-10-15" in result
    assert "无法判断各期财报在分析日 2026-10-15 之前是否已公布" in result
    assert "接口未返回可识别的报告期" in result
    assert "按无数据处理" in result
    assert "没有一期在分析日之前公布" not in result
    status, expected = _statement_payload_status(result)
    assert status == expected


# ---------------------------------------------------------------------------
# D：同花顺备用路径按报告期稳定降序
# ---------------------------------------------------------------------------


def _ths_shuffled_frame() -> pd.DataFrame:
    # 模拟同花顺实测乱序长表：最新一期夹在旧年份之间，每期两行（同报告期多科目）
    rows = []
    for period, markers in [
        ("20260930", ["A1", "A2"]),
        ("20170630", ["B1", "B2"]),
        ("20241231", ["C1", "C2"]),
        ("20191231", ["D1", "D2"]),
    ]:
        for marker in markers:
            rows.append({"report_date": period, "科目": marker, "数值": marker})
    return pd.DataFrame(rows)



def test_akshare_ths_fallback_sorts_filtered_rows_by_report_period_desc():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = _ths_shuffled_frame()
    provider = _akshare_with(fake)

    # 截止日均已过：2026Q3→2026-10-31、2024年报→2025-04-30、2019年报→2019-04-30、2017中报→2017-08-31，
    # 四期全部可见；但 _shrink_table(max_rows=6) 只展示前 6 行。
    # 降序排序后应是 2026Q3(A) → 2024年报(C) → 2019年报(D)；2017 中报(B) 被 head(6) 截掉。
    # 若去掉排序，head(6) 会把接口顺序最前的 2017 旧年份行(B1/B2)放进表里。
    result = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")

    markers = [m for m in ("A1", "A2", "B1", "B2", "C1", "C2", "D1", "D2") if m in result]
    assert markers == ["A1", "A2", "C1", "C2", "D1", "D2"]  # 报告期降序，同期内保持接口顺序
    assert "B1" not in result and "B2" not in result
    assert "20170630" not in result
    assert result.index("20260930") < result.index("20241231") < result.index("20191231")


def test_akshare_ths_fallback_today_output_matches_unsorted_interface_order():
    # 当天分析：接口把最新一期排在最前，排序后输出必须与“不排序”逐字相同
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    frame = _ths_shuffled_frame().sort_values("report_date", ascending=False, kind="stable").reset_index(drop=True)
    fake.ths_frame = frame
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    expected_table = CnAkshareProvider._shrink_table(frame, max_rows=6, max_cols=20).to_markdown(index=False)
    assert result.endswith(expected_table)

    # 排序归一化：同一批数据无论接口先给新还是先给旧，当天分析输出完全一致
    fake2 = _FakeAkshare()
    fake2.sina_error = ConnectionError("sina down")
    fake2.ths_frame = _ths_shuffled_frame()
    result_shuffled = _akshare_with(fake2).get_balance_sheet("600519.SH", curr_date=TODAY)
    assert result == result_shuffled


# ---------------------------------------------------------------------------
# 实时快照告警：get_fundamentals / get_insider_transactions
# ---------------------------------------------------------------------------


def _akshare_fundamentals_success(fake: _FakeAkshare) -> None:
    fake.stock_individual_info_em = lambda symbol=None: pd.DataFrame(
        {
            "item": ["股票代码", "股票简称", "所属行业", "主营业务"],
            "value": ["600519", "贵州茅台", "白酒", "酒类生产"],
        }
    )
    fake.stock_financial_abstract = lambda symbol=None: pd.DataFrame(
        {"选项": ["报告期"], "指标": ["营收"], "20260930": [1000.0]}
    )


def test_akshare_get_fundamentals_notice_on_historical_only():
    fake = _FakeAkshare()
    _akshare_fundamentals_success(fake)
    provider = _akshare_with(fake)

    historical = provider.get_fundamentals("600519.SH", curr_date="2026-10-15")
    lines = historical.splitlines()
    assert lines[0].startswith("> 【数据时点提示】实时快照，不是分析日时点数据")
    assert "2026-10-15" in lines[0]
    assert "抓取于" in lines[0]

    today = provider.get_fundamentals("600519.SH", curr_date=TODAY)
    assert not today.startswith(">")

    no_date = provider.get_fundamentals("600519.SH")
    assert not no_date.startswith(">")


def test_akshare_get_fundamentals_all_sources_failed_still_raises_not_implemented():
    provider = _akshare_with(_FakeAkshare())
    with pytest.raises(NotImplementedError):
        provider.get_fundamentals("600519.SH", curr_date="2026-10-15")


def _astock_with_sources(monkeypatch, info=None, quotes=None) -> CnAstockProvider:
    import tradingagents.dataflows.providers.cn_astock_provider as astock_module

    provider = CnAstockProvider()
    if info is None:
        monkeypatch.setattr(
            provider, "_eastmoney_stock_info", lambda code: (_ for _ in ()).throw(ConnectionError("em"))
        )
    else:
        monkeypatch.setattr(provider, "_eastmoney_stock_info", lambda code: info)
    if quotes is None:
        monkeypatch.setattr(
            provider, "_tencent_quote", lambda codes: (_ for _ in ()).throw(ConnectionError("tx"))
        )
    else:
        monkeypatch.setattr(provider, "_tencent_quote", lambda codes: quotes)
    monkeypatch.setattr(
        astock_module,
        "_cninfo_profile",
        lambda code: (_ for _ in ()).throw(ConnectionError("cninfo")),
    )
    return provider


def test_astock_get_fundamentals_notice_on_historical_only(monkeypatch):
    info = {"代码": "600519", "名称": "贵州茅台", "行业": "白酒", "主营业务": "酒类生产"}
    provider = _astock_with_sources(monkeypatch, info=info)

    historical = provider.get_fundamentals("600519.SH", curr_date="2026-10-15")
    assert historical.splitlines()[0].startswith("> 【数据时点提示】实时快照")
    assert "2026-10-15" in historical.splitlines()[0]

    today = provider.get_fundamentals("600519.SH", curr_date=TODAY)
    assert not today.startswith(">")

    no_date = provider.get_fundamentals("600519.SH")
    assert not no_date.startswith(">")


def test_astock_get_fundamentals_all_sources_failed_still_raises_not_implemented(monkeypatch):
    provider = _astock_with_sources(monkeypatch)
    with pytest.raises(NotImplementedError):
        provider.get_fundamentals("600519.SH", curr_date="2026-10-15")


def test_akshare_get_insider_transactions_notice_on_main_path_only():
    fake = _FakeAkshare()
    fake.main_holder_frame = pd.DataFrame(
        {
            "股东名称": ["张三"],
            "持股数量": [1000],
        }
    )
    provider = _akshare_with(fake)

    historical = provider.get_insider_transactions("600519.SH", curr_date="2026-10-15")
    assert historical.splitlines()[0].startswith("> 【数据时点提示】实时快照")
    assert "## Insider Transactions for 600519.SH" in historical

    today = provider.get_insider_transactions("600519.SH", curr_date=TODAY)
    assert today.startswith("## Insider Transactions for 600519.SH")


def test_astock_get_insider_transactions_notice_with_data_none_without(monkeypatch):
    import tradingagents.dataflows.providers.cn_astock_provider as astock_module

    provider = CnAstockProvider()
    data = [
        {"CHANGE_DATE": "2026-09-01", "HOLDER_NAME": "张三", "CHANGE_TYPE": "增持",
         "CHANGE_SHARES": 100, "AVG_PRICE": 10.0, "HOLD_SHARES_AFTER": 1000},
    ]
    monkeypatch.setattr(astock_module, "_eastmoney_datacenter", lambda *a, **k: data)

    historical = provider.get_insider_transactions("600519.SH", curr_date="2026-10-15")
    assert historical.splitlines()[0].startswith("> 【数据时点提示】实时快照")

    today = provider.get_insider_transactions("600519.SH", curr_date=TODAY)
    assert today.startswith("## Insider Transactions for 600519.SH")

    monkeypatch.setattr(astock_module, "_eastmoney_datacenter", lambda *a, **k: [])
    empty = provider.get_insider_transactions("600519.SH", curr_date="2026-10-15")
    assert empty == "No insider transaction data found for 600519.SH"


# ---------------------------------------------------------------------------
# astock get_global_news：按分析日丢弃未来快讯（patch requests.get）
# ---------------------------------------------------------------------------


class _FakeResp:
    def __init__(self, payload: dict):
        self._payload = payload

    def json(self):
        return self._payload


def _patch_global_news(monkeypatch, cls_items: list[dict], em_items: list[dict]) -> list[str]:
    import requests as requests_module

    urls: list[str] = []

    def fake_get(url, **kwargs):
        urls.append(url)
        if "cls.cn" in url:
            return _FakeResp({"data": {"roll_data": cls_items}})
        return _FakeResp({"data": {"fastNewsList": em_items}})

    monkeypatch.setattr(requests_module, "get", fake_get)
    return urls


def _cls_item(ctime_epoch: int, title: str) -> dict:
    return {"ctime": ctime_epoch, "title": title, "content": "内容", "brief": ""}


def _epoch_for(local_dt: dt.datetime) -> int:
    """按北京时间壁钟换算 epoch：快讯时间在代码里按北京时间过滤与显示，
    夹具的 epoch 必须与进程时区解耦，否则换一台机器/容器时区夹具就漂移。"""
    return int(local_dt.replace(tzinfo=ZoneInfo("Asia/Shanghai")).timestamp())


def test_astock_global_news_drops_items_after_analysis_day(monkeypatch):
    # cls epoch 项：都在分析日 2026-11-20 之后；em 字符串项：未来日期与怪格式
    cls_items = [
        _cls_item(_epoch_for(dt.datetime(2026, 11, 21, 10, 0)), "次日快讯"),
        _cls_item(_epoch_for(dt.datetime(2026, 11, 25, 10, 0)), "未来快讯"),
    ]
    em_items = [
        {"title": "未来7x24", "summary": "s", "showTime": "2026-11-25 09:00"},
        {"title": "怪格式7x24", "summary": "s", "showTime": "garbage"},
    ]
    _patch_global_news(monkeypatch, cls_items, em_items)
    provider = CnAstockProvider()

    result = provider.get_global_news("2026-11-20")

    assert "没有找到分析日 2026-11-20" in result
    assert "本次抓到 4 条" in result
    assert "次日快讯" not in result and "未来快讯" not in result
    assert "怪格式7x24" not in result  # 历史日期下日期认不出的条目也丢


def test_astock_global_news_keeps_items_on_or_before_analysis_day(monkeypatch):
    cls_items = [
        _cls_item(_epoch_for(dt.datetime(2026, 11, 20, 10, 0)), "当天快讯"),
        _cls_item(_epoch_for(dt.datetime(2026, 11, 25, 10, 0)), "未来快讯"),
    ]
    em_items = [
        {"title": "早间7x24", "summary": "s", "showTime": "2026-11-14 09:00"},
    ]
    _patch_global_news(monkeypatch, cls_items, em_items)
    provider = CnAstockProvider()

    result = provider.get_global_news("2026-11-20")

    assert "当天快讯" in result and "早间7x24" in result
    assert "未来快讯" not in result
    assert "## 全球市场新闻（2026-11-13 至 2026-11-20）" in result


def test_astock_global_news_today_keeps_unparseable_drops_future_dates(monkeypatch):
    cls_items = [_cls_item(_epoch_for(dt.datetime(2026, 12, 8, 9, 0)), "今天快讯")]
    em_items = [
        {"title": "怪格式7x24", "summary": "s", "showTime": "garbage"},
        {"title": "未来7x24", "summary": "s", "showTime": "2026-12-31 09:00"},
    ]
    _patch_global_news(monkeypatch, cls_items, em_items)
    provider = CnAstockProvider()

    result = provider.get_global_news(TODAY)

    # 当天分析：今天与怪格式的保留；日期认得出但不晚于分析日才保留 → 未来条目仍丢
    assert "今天快讯" in result and "怪格式7x24" in result
    assert "未来7x24" not in result
    assert result.startswith(f"## 全球市场新闻（2026-12-01 至 {TODAY}）：")


# ---------------------------------------------------------------------------
# 本就合规的接口：时点测试
# ---------------------------------------------------------------------------


def _hist_df(days: int = 60, end: str = "2026-10-30") -> pd.DataFrame:
    idx = pd.date_range(end=end, periods=days)
    return pd.DataFrame(
        {
            "Date": idx,
            "Open": 10.0,
            "High": 11.0,
            "Low": 9.5,
            "Close": 10.5,
            "Volume": 1000.0,
        }
    )


@pytest.fixture(autouse=True)
def _offline_trade_calendar(monkeypatch):
    # cn_no_data_reason → is_cn_trading_day → ak.tool_trade_date_hist_sina（联网）。
    # 测试里替换交易日加载器，走周末回退规则，保证完全不触网。
    import tradingagents.dataflows.trade_calendar as trade_calendar

    monkeypatch.setattr(trade_calendar, "_load_cn_trade_dates", lambda: ((), set()))


def test_akshare_get_indicators_fetch_window_ends_on_analysis_day(monkeypatch):
    provider = CnAkshareProvider()
    captured: dict = {}

    def fake_fetch(symbol, start_date, end_date):
        captured["start"] = start_date
        captured["end"] = end_date
        return _hist_df(end="2026-10-30")

    monkeypatch.setattr(provider, "_fetch_hist_df", fake_fetch)
    result = provider.get_indicators("600519.SH", "macd", "2026-10-30", 30)
    assert captured["end"] == "2026-10-30"
    assert "至 2026-10-30" in result


def test_astock_get_indicators_fetch_window_ends_on_analysis_day(monkeypatch):
    provider = CnAstockProvider()
    captured: dict = {}

    def fake_fetch(symbol, start_date, end_date):
        captured["start"] = start_date
        captured["end"] = end_date
        return _hist_df(end="2026-10-30")

    monkeypatch.setattr(provider, "_fetch_hist_df", fake_fetch)
    result = provider.get_indicators("600519.SH", "macd", "2026-10-30", 30)
    assert captured["end"] == "2026-10-30"
    assert "至 2026-10-30" in result


def test_akshare_get_global_news_queries_cctv_with_compact_analysis_date():
    fake = _FakeAkshare()
    fake.news_by_date["20261208"] = pd.DataFrame(
        {"title": ["国务院常务会议"], "content": ["部署措施"]}
    )
    provider = _akshare_with(fake)

    result = provider.get_global_news(TODAY, look_back_days=7, limit=30)

    assert fake.news_cctv_calls == ["20261208"]
    assert "国务院常务会议" in result
    assert f"至 {TODAY}" in result


# ---------------------------------------------------------------------------
# 六-4：新浪路径整体缺日期 / 混合情况（两个 provider）
# ---------------------------------------------------------------------------


def test_astock_sina_mixed_published_and_assumed_periods(monkeypatch):
    # 一行有真实公告日（published），一行缺内部键（按截止日推定）：
    # 注释为 statutory_deadline，提示只列被推定的那一期
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
        {"report_date": "20260630", "净利润": "100"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")

    assert "<!-- source=sina_finance as_of=2026-11-01 point_in_time=statutory_deadline -->" in result
    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in result
    assert "报告期 20260630" in result
    assert "报告期 20260630、20260930" not in result  # 只列被推定的期
    assert "20260930" in result and "20260630" in result


def test_akshare_sina_mixed_published_and_assumed_periods():
    # 公告/更新列整行缺失的一行按截止日推定，另一行按公告日可见
    fake = _FakeAkshare()
    frame = _akshare_sina_wide()
    frame.loc[1, "公告日期"] = None
    frame.loc[1, "更新日期"] = None
    fake.sina_frame = frame
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")

    assert "<!-- source=sina_finance as_of=2026-11-01 point_in_time=statutory_deadline -->" in result
    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in result
    assert "报告期 20260630" in result
    assert "公告日期" not in result and "更新日期" not in result  # 判断列不外泄


# ---------------------------------------------------------------------------
# 六-3：报告期认不出但入库时间有效 → 该行不展示
# ---------------------------------------------------------------------------


def test_astock_unparseable_report_period_not_shown_even_with_valid_update_time(monkeypatch):
    provider = CnAstockProvider()
    rows = [
        # report_date 垃圾值但入库时间有效（2026-01-01 08:00 北京 = 2026-01-01 00:00 UTC）
        {"report_date": "not-a-date", "_公告日": None, "_入库时间": 1767225600, "净利润": "999"},
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_income_statement("600519.SH", curr_date=TODAY)

    assert "999" not in result  # 报告期认不出的行不得展示
    assert "20260930" in result  # 正常行保留


# ---------------------------------------------------------------------------
# 六-2：同花顺截止日边界（截止日当天不可见、次日可见）
# ---------------------------------------------------------------------------


def test_ths_frame_as_of_deadline_boundary_day_invisible():
    provider = CnAkshareProvider()
    df = pd.DataFrame({"report_date": ["20260930"], "净利润": ["150"]})
    with pytest.raises(_NoPublishedAsOf):
        provider._ths_frame_as_of(df, "2026-10-31", noun="balance sheet", ticker="600519.SH")
    kept = provider._ths_frame_as_of(df, "2026-11-01", noun="balance sheet", ticker="600519.SH")
    assert len(kept) == 1 and "20260930" in list(kept["report_date"])


def test_akshare_balance_sheet_ths_fallback_deadline_boundary():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = pd.DataFrame({"report_date": ["20260930"], "净利润": ["150"]})
    provider = _akshare_with(fake)

    on_deadline = provider.get_balance_sheet("600519.SH", curr_date="2026-10-31")
    assert "20260930" not in on_deadline  # 截止日当天不可见
    assert "No balance sheet data found for 600519.SH as of 2026-10-31" in on_deadline

    next_day = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")
    assert "20260930" in next_day  # 次日可见
    assert THS_DEADLINE_HINT in next_day


# ---------------------------------------------------------------------------
# 六-5：THS_DEADLINE_HINT 出现在所有同花顺渲染处
# ---------------------------------------------------------------------------


def test_ths_deadline_hint_present_in_balance_sheet_ths_fallback():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = _akshare_ths_frame()
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-09-01")
    assert THS_DEADLINE_HINT in result


def test_ths_deadline_hint_present_in_cashflow_ths_fallback():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = _akshare_ths_frame()
    provider = _akshare_with(fake)

    result = provider.get_cashflow("600519.SH", curr_date="2026-09-01")
    assert "20260331" in result  # 截止日 2026-04-30 已过的期可见
    assert "<!-- source=ths_abstract as_of=2026-09-01 point_in_time=statutory_deadline -->" in result
    assert THS_DEADLINE_HINT in result


def test_ths_deadline_hint_present_in_income_statement_ths_fallback():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = _akshare_ths_frame()
    provider = _akshare_with(fake)

    result = provider.get_income_statement("600519.SH", curr_date="2026-09-01")
    assert "20260331" in result
    assert "<!-- source=ths_abstract as_of=2026-09-01 point_in_time=statutory_deadline -->" in result
    assert THS_DEADLINE_HINT in result


# ---------------------------------------------------------------------------
# 六-6：新浪路径按报告期稳定降序排序
# ---------------------------------------------------------------------------


def _astock_shuffled_rows() -> list[dict]:
    # 接口乱序：最新一期夹在旧年份之间；三行都有真实公告日/入库时间（published）
    return [
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
        {"report_date": "20170630", "_公告日": "20170828", "_入库时间": 1503921600, "净利润": "50"},
        {"report_date": "20241231", "_公告日": "20250415", "_入库时间": 1744682400, "净利润": "120"},
    ]


def test_astock_sina_rows_sorted_by_report_period_desc(monkeypatch):
    provider = CnAstockProvider()
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: _astock_shuffled_rows())

    # TODAY（2026-12-08）晚于三行的公告日 → 全部按公告日可见
    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert result.index("20260930") < result.index("20241231") < result.index("20170630")  # 报告期降序
    assert "point_in_time=published -->" in result


def test_astock_sina_today_newest_first_output_identical_to_unsorted(monkeypatch):
    # 当天分析且接口“最新在前”：排序是恒等变换，输出与不排序逐字相同
    provider = CnAstockProvider()
    # 接口实测“最新在前”：报告期 20260930 → 20241231 → 20170630（降序）
    rows = [
        _astock_shuffled_rows()[0],  # 20260930
        _astock_shuffled_rows()[2],  # 20241231
        _astock_shuffled_rows()[1],  # 20170630
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    original_frame = pd.DataFrame(rows).drop(columns=["_公告日", "_入库时间"])
    expected_table = CnAstockProvider._shrink_table(original_frame, max_rows=6, max_cols=20).to_markdown(index=False)
    assert result.endswith(expected_table)
    assert f"point_in_time=published -->\n\n{expected_table}" in result


def test_akshare_sina_rows_sorted_by_report_period_desc():
    fake = _FakeAkshare()
    frame = pd.DataFrame(
        {
            "报告日": ["20260930", "20170630", "20241231"],
            "货币资金": ["100", "50", "80"],
            "资产总计": ["500", "200", "400"],
            "负债合计": ["200", "90", "180"],
            "短期借款": ["10", "5", "8"],
            "应付账款": ["20", "9", "16"],
            "存货": ["30", "12", "25"],
            "公告日期": ["20261031", "20170828", "20250415"],
            "更新日期": ["2026-10-30T18:40:05", "2017-08-28T20:00:00", "2025-04-15T10:00:00"],
        }
    )
    fake.sina_frame = frame
    provider = _akshare_with(fake)

    # TODAY（2026-12-08）晚于三行的公告日 → 全部按公告日可见
    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert result.index("20260930") < result.index("20241231") < result.index("20170630")
    assert "point_in_time=published -->" in result


# ---------------------------------------------------------------------------
# 六-8：工具层空白 curr_date 校验失败
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["get_balance_sheet", "get_cashflow", "get_income_statement"])
def test_statement_tools_reject_blank_curr_date(name):
    from tradingagents.agents.utils import fundamental_data_tools as fdt
    tool = getattr(fdt, name)
    schema = tool.args_schema.model_json_schema()
    assert "curr_date" in schema["required"]  # 仍在必填里
    assert (
        schema["properties"]["curr_date"]["description"]
        == "current date you are trading at, yyyy-mm-dd"
    )  # 参数描述仍在
    with pytest.raises(Exception):
        tool.invoke({"ticker": "600519.SH", "curr_date": ""})
    with pytest.raises(Exception):
        tool.invoke({"ticker": "600519.SH", "curr_date": "   "})
    with pytest.raises(Exception):
        tool.invoke({"ticker": "600519.SH"})  # 缺参仍报错


# ---------------------------------------------------------------------------
# 一-1：astock _sina_financial_report 真实解析路径（只替换 requests.get）
# ---------------------------------------------------------------------------


_A2015_PUBLISH = "20260705"        # 逾期公司 2025 年报实际公告日
_A2015_UPDATE = 1783173600         # 2026-07-04 22:00 北京 = 2026-07-04 14:00 UTC
_AQ3_PUBLISH = "20251031"
_AQ3_UPDATE = 1761825600           # 2025-10-30 20:00 北京 = 2025-10-30 12:00 UTC


def _sina_api_payload() -> dict:
    """新浪 CompanyFinanceService.getFinanceReport2022 实测形态。"""
    def _items(value: str) -> list[dict]:
        return [{"item_title": "净利润", "item_value": value}]

    return {
        "result": {
            "data": {
                "report_count": 2,
                "report_date": ["20251231", "20250930"],
                "report_list": {
                    "20251231": {
                        "publish_date": _A2015_PUBLISH,
                        "update_time": _A2015_UPDATE,
                        "data": _items("9"),
                    },
                    "20250930": {
                        "publish_date": _AQ3_PUBLISH,
                        "update_time": _AQ3_UPDATE,
                        "data": _items("8"),
                    },
                },
            }
        }
    }


@pytest.mark.parametrize(
    "getter,report_type,title",
    [
        ("get_balance_sheet", "fzb", "## Balance Sheet (600519.SH)"),
        ("get_cashflow", "llb", "## Cashflow (600519.SH)"),
        ("get_income_statement", "lrb", "## Income Statement (600519.SH)"),
    ],
)
def test_astock_sina_real_parse_path_filters_by_publish_date(monkeypatch, getter, report_type, title):
    # 不打桩 _sina_financial_report，只替换 requests.get，走真实解析与截断逻辑
    import tradingagents.dataflows.providers.cn_astock_provider as astock_module

    captured: dict = {}

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    def fake_get(url, params=None, **kwargs):
        captured["params"] = params
        return _Resp(_sina_api_payload())

    monkeypatch.setattr(astock_module.requests, "get", fake_get)
    provider = CnAstockProvider()

    before = getattr(provider, getter)("600519.SH", curr_date="2026-05-15")
    after = getattr(provider, getter)("600519.SH", curr_date="2026-07-06")

    assert captured["params"]["source"] == report_type
    # 逾期 2025 年报（2026-07-05 才公布）：分析日 2026-05-15 不可见、2026-07-06 可见
    assert "20251231" not in before
    assert "20251231" in after
    assert "20250930" in before and "20250930" in after
    # 内部键名与入库时间戳不得出现在输出里
    for text in (before, after):
        assert "publish_date" not in text
        assert "update_time" not in text
        assert str(_A2015_UPDATE) not in text
        assert str(_AQ3_UPDATE) not in text


# ---------------------------------------------------------------------------
# 一-2c：接口乱序 + 混合有日期与无日期行（两个 provider 各一条）
# ---------------------------------------------------------------------------


def test_astock_sina_shuffled_mixed_rows_hint_lists_only_assumed_period(monkeypatch):
    # 接口乱序（20260331 排最前），只有 20260331 无日期 → 提示恰好列它，
    # 不含 20260930，且表格行按报告期降序
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20260331", "净利润": "80"},
        {"report_date": "20241231", "_公告日": "20250415", "_入库时间": 1744682400, "净利润": "120"},
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")

    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in result
    assert "报告期 20260331" in result
    assert "报告期 20260331、20260930" not in result
    assert "报告期 20260930" not in result
    # 只看表格部分（提示行里也有 20260331），断言行按报告期降序
    table = result[result.index("\n\n|") + 2:]
    assert table.index("20260930") < table.index("20260331") < table.index("20241231")  # 2026-09-30 > 2026-03-31 > 2024-12-31


def test_akshare_sina_shuffled_mixed_rows_hint_lists_only_assumed_period():
    fake = _FakeAkshare()
    fake.sina_frame = pd.DataFrame(
        {
            "报告日": ["20260331", "20241231", "20260930"],
            "货币资金": ["70", "80", "100"],
            "资产总计": ["300", "350", "500"],
            "负债合计": ["120", "140", "200"],
            "短期借款": ["6", "7", "10"],
            "应付账款": ["12", "13", "20"],
            "存货": ["18", "20", "30"],
            "公告日期": [None, "20250415", "20261031"],
            "更新日期": [None, "2025-04-15T10:00:00", "2026-10-30T18:40:05"],
        }
    )
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2026-11-01")

    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in result
    assert "报告期 20260331" in result
    assert "报告期 20260331、20260930" not in result
    assert "报告期 20260930" not in result
    # 只看表格部分（提示行里也有 20260331），断言行按报告期降序
    table = result[result.index("\n\n|") + 2:]
    assert table.index("20260930") < table.index("20260331") < table.index("20241231")  # 2026-09-30 > 2026-03-31 > 2024-12-31
    assert "公告日期" not in result and "更新日期" not in result


# ---------------------------------------------------------------------------
# 二-3：锁定 akshare 新浪路径 _pit_report_rank 的 drop（逐字比较 + 无临时列）
# ---------------------------------------------------------------------------


def _akshare_dated_two_period_frame() -> pd.DataFrame:
    # 只含 2 个优先列 → 走“剔除全 NaN 列”分支，列保持接口原顺序
    return pd.DataFrame(
        {
            "报告日": ["20260930", "20260630"],
            "货币资金": ["100", "90"],
            "备注": ["a", "b"],
            "公告日期": ["20261031", "20260828"],
            "更新日期": ["2026-10-30T18:40:05", "2026-08-28T09:00:00"],
        }
    )


def test_akshare_sina_balance_sheet_today_output_matches_unsorted_and_has_no_rank_column():
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_dated_two_period_frame()
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    expected = _akshare_dated_two_period_frame().drop(columns=["公告日期", "更新日期"])
    expected_table = CnAkshareProvider._shrink_table(expected, max_rows=6, max_cols=20).to_markdown(index=False)
    assert result.endswith(expected_table)  # 接口“最新在前”时排序是恒等变换
    assert "_pit_report_rank" not in result  # 临时列不得泄漏进输出


def test_akshare_sina_income_statement_today_output_matches_unsorted_and_has_no_rank_column():
    frame = pd.DataFrame(
        {
            "报告日": ["20260930", "20260630"],
            "货币资金": ["100", "90"],
            "备注": ["a", "b"],
            "公告日期": ["20261031", "20260828"],
            "更新日期": ["2026-10-30T18:40:05", "2026-08-28T09:00:00"],
        }
    )
    fake = _FakeAkshare()
    fake.sina_frame = frame
    provider = _akshare_with(fake)

    result = provider.get_income_statement("600519.SH", curr_date=TODAY)

    expected = frame.drop(columns=["公告日期", "更新日期"])
    expected_table = CnAkshareProvider._shrink_table(expected, max_rows=12, max_cols=20).to_markdown(index=False)
    assert result.endswith(expected_table)
    assert "_pit_report_rank" not in result


# ---------------------------------------------------------------------------
# 二-5：assumed_periods 只统计会渲染出来的前 max_rows 行
# ---------------------------------------------------------------------------


def _astock_seven_period_rows() -> list[dict]:
    # 7 期全部有公告日且已公布，只有最旧一期（第 7 行）缺日期：
    # 资产负债表 max_rows=6 会把它截掉 → 提示不列它、标签是 published
    rows = [
        {"report_date": "20260930", "_公告日": "20261031", "_入库时间": 1793356805, "净利润": "150"},
        {"report_date": "20260630", "_公告日": "20260828", "_入库时间": 1787839200, "净利润": "140"},
        {"report_date": "20260331", "_公告日": "20260425", "_入库时间": 1777118400, "净利润": "130"},
        {"report_date": "20251231", "_公告日": "20260328", "_入库时间": 1774702800, "净利润": "120"},
        {"report_date": "20250930", "_公告日": "20251031", "_入库时间": 1761825600, "净利润": "110"},
        {"report_date": "20250630", "_公告日": "20250828", "_入库时间": 1756342800, "净利润": "100"},
        {"report_date": "20250331", "净利润": "90"},  # 缺日期，且是会被截掉的最旧一期
    ]
    return rows


def test_astock_sina_assumed_periods_only_count_rendered_rows(monkeypatch):
    provider = CnAstockProvider()
    rows = _astock_seven_period_rows()
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert "20250331" not in result  # 表里没有它（被 max_rows 截掉）
    assert "新浪财报里有" not in result  # 提示里也不列它
    assert "point_in_time=published -->" in result  # 标签不被被截掉的期决定
    assert "20260930" in result and "20250630" in result


def test_akshare_sina_assumed_periods_only_count_rendered_rows():
    fake = _FakeAkshare()
    base = pd.DataFrame(
        {
            "报告日": ["20260930", "20260630", "20260331", "20251231", "20250930", "20250630", "20250331"],
            "货币资金": ["100", "90", "80", "70", "60", "50", "40"],
            "资产总计": ["500", "480", "460", "440", "420", "400", "380"],
            "负债合计": ["200", "190", "180", "170", "160", "150", "140"],
            "短期借款": ["10", "9", "8", "7", "6", "5", "4"],
            "应付账款": ["20", "18", "16", "14", "12", "10", "8"],
            "存货": ["30", "28", "26", "24", "22", "20", "18"],
            "公告日期": ["20261031", "20260828", "20260425", "20260328", "20251031", "20250828", None],
            "更新日期": [
                "2026-10-30T18:40:05", "2026-08-28T09:00:00", "2026-04-25T20:00:00",
                "2026-03-28T21:00:00", "2025-10-31T10:00:00", "2025-08-28T09:00:00", None,
            ],
        }
    )
    fake.sina_frame = base
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert "20250331" not in result
    assert "新浪财报里有" not in result
    assert "point_in_time=published -->" in result
    assert "公告日期" not in result and "更新日期" not in result


# ---------------------------------------------------------------------------
# 二-6：get_fundamentals 工具空白 curr_date 校验
# ---------------------------------------------------------------------------


def test_get_fundamentals_tool_rejects_blank_curr_date(monkeypatch):
    from tradingagents.agents.utils import fundamental_data_tools as fdt

    schema = fdt.get_fundamentals.args_schema.model_json_schema()
    assert "curr_date" in schema["required"]
    assert (
        schema["properties"]["curr_date"]["description"]
        == "current date you are trading at, yyyy-mm-dd"
    )
    for blank in ["", "   "]:
        with pytest.raises(Exception):
            fdt.get_fundamentals.invoke({"ticker": "600519.SH", "curr_date": blank})

    # 正常日期照常透传
    captured: list[tuple] = []

    def fake_route(method, *args, **kwargs):
        captured.append((method, args, kwargs))
        return "routed"

    monkeypatch.setattr(fdt, "route_to_vendor", fake_route)
    result = fdt.get_fundamentals.invoke({"ticker": "600519.SH", "curr_date": "2026-10-31"})
    assert result == "routed"
    assert captured == [("get_fundamentals", ("600519.SH", "2026-10-31"), {})]


# ---------------------------------------------------------------------------
# 二-A：财联社快讯的显示与过滤都按北京时间（进程时区无关）
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="平台无 time.tzset，无法切换进程时区")
@pytest.mark.parametrize("_process_tz", ["America/New_York", "UTC"], indirect=True)
def test_astock_global_news_cls_times_are_beijing_wall_clock(monkeypatch, _process_tz):
    # 分析日 2026-11-20；三条快讯的北京时间分别是 11-20 10:00、11-21 07:00、11-21 12:00。
    # 只保留第一条；Time: 行显示北京时间壁钟。
    def bj_epoch(y: int, mo: int, d: int, h: int, mi: int) -> int:
        return int(dt.datetime(y, mo, d, h, mi, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp())

    cls_items = [
        {"ctime": bj_epoch(2026, 11, 20, 10, 0), "title": "当日快讯", "content": "c1", "brief": ""},
        {"ctime": bj_epoch(2026, 11, 21, 7, 0), "title": "次日早间", "content": "c2", "brief": ""},
        {"ctime": bj_epoch(2026, 11, 21, 12, 0), "title": "次日午间", "content": "c3", "brief": ""},
    ]
    _patch_global_news(monkeypatch, cls_items, [])
    provider = CnAstockProvider()

    result = provider.get_global_news("2026-11-20")

    assert "当日快讯" in result
    assert "次日早间" not in result and "次日午间" not in result
    assert "Time: 2026-11-20 10:00" in result


# ---------------------------------------------------------------------------
# 二-B：“不可见行排在前面”的历史主场景（两个 provider）
# ---------------------------------------------------------------------------


def _astock_front_invisible_rows() -> list[dict]:
    # 接口最新在前：前 6 期都在分析日 2025-11-20 之后才公布（被丢掉）；
    # 尾部两行无日期、截止日已过（按推定可见）。尾部两行相对顺序不保证
    # 严格降序（接口现实如此），排序必须把它们归一成降序。
    dated = {
        "_公告日": "20251201",       # 分析日之后、且在报告期 +1 年之内 → 不可见
        "_入库时间": 1764590400,     # 2025-12-01 20:00 北京 = 2025-12-01 12:00 UTC
    }
    return [
        {"report_date": "20260630", **dated, "净利润": "1"},
        {"report_date": "20260331", **dated, "净利润": "2"},
        {"report_date": "20251231", **dated, "净利润": "3"},
        {"report_date": "20250930", **dated, "净利润": "4"},
        {"report_date": "20250630", **dated, "净利润": "5"},
        {"report_date": "20250331", **dated, "净利润": "6"},
        {"report_date": "20240930", "净利润": "7"},  # 无日期，截止日 2025-10-31 已过
        {"report_date": "20241231", "净利润": "8"},  # 无日期，截止日 2025-04-30 已过
    ]


def test_astock_sina_front_invisible_rows_render_only_assumed_tail(monkeypatch):
    provider = CnAstockProvider()
    rows = _astock_front_invisible_rows()
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date="2025-11-20")

    assert "point_in_time=statutory_deadline" in result
    assert "报告期 20241231、20240930" in result  # 恰好是被渲染的两期
    assert "新浪财报里有 2 期没有可用的公告日与入库时间" in result
    for dropped in ("20260630", "20260331", "20251231", "20250930", "20250630", "20250331"):
        assert dropped not in result  # 不可见的 6 期不出现
    table = result[result.index("\n\n|") + 2:]
    assert table.index("20241231") < table.index("20240930")  # 表格按报告期降序


def test_akshare_sina_front_invisible_rows_render_only_assumed_tail():
    fake = _FakeAkshare()
    fake.sina_frame = pd.DataFrame(
        {
            "报告日": ["20260630", "20260331", "20251231", "20250930", "20250630", "20250331", "20240930", "20241231"],
            "货币资金": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "资产总计": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "负债合计": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "短期借款": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "应付账款": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "存货": ["1", "2", "3", "4", "5", "6", "7", "8"],
            "公告日期": ["20251201"] * 6 + [None, None],
            "更新日期": ["2025-12-01T20:00:00"] * 6 + [None, None],
        }
    )
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date="2025-11-20")

    assert "point_in_time=statutory_deadline" in result
    assert "报告期 20241231、20240930" in result
    assert "新浪财报里有 2 期没有可用的公告日与入库时间" in result
    for dropped in ("20260630", "20260331", "20251231", "20250930", "20250630", "20250331"):
        assert dropped not in result
    table = result[result.index("\n\n|") + 2:]
    assert table.index("20241231") < table.index("20240930")
    assert "公告日期" not in result and "更新日期" not in result


# ---------------------------------------------------------------------------
# 二-B 补：无日期行正好落在最后一个渲染行（第 max_rows 行）
# ---------------------------------------------------------------------------


def test_astock_sina_assumed_row_on_last_rendered_slot(monkeypatch):
    # 第 6 行（= max_rows）无日期 → 提示只列它；第 7 行也无日期但被截掉 → 不列
    provider = CnAstockProvider()
    rows = [
        {"report_date": "20260630", "_公告日": "20260828", "_入库时间": 1787839200, "净利润": "1"},
        {"report_date": "20260331", "_公告日": "20260425", "_入库时间": 1777118400, "净利润": "2"},
        {"report_date": "20251231", "_公告日": "20260328", "_入库时间": 1774702800, "净利润": "3"},
        {"report_date": "20250930", "_公告日": "20251031", "_入库时间": 1761825600, "净利润": "4"},
        {"report_date": "20250630", "_公告日": "20250828", "_入库时间": 1756342800, "净利润": "5"},
        {"report_date": "20250331", "净利润": "6"},  # 无日期，截止日 2026-04-30 已过
        {"report_date": "20241231", "净利润": "7"},  # 无日期，但被 max_rows 截掉
    ]
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert "point_in_time=statutory_deadline" in result
    assert "报告期 20250331" in result
    assert "报告期 20250331、20241231" not in result  # 被截掉的一期不进提示
    assert "20241231" not in result


def test_akshare_sina_assumed_row_on_last_rendered_slot():
    fake = _FakeAkshare()
    fake.sina_frame = pd.DataFrame(
        {
            "报告日": ["20260630", "20260331", "20251231", "20250930", "20250630", "20250331", "20241231"],
            "货币资金": ["1", "2", "3", "4", "5", "6", "7"],
            "资产总计": ["1", "2", "3", "4", "5", "6", "7"],
            "负债合计": ["1", "2", "3", "4", "5", "6", "7"],
            "短期借款": ["1", "2", "3", "4", "5", "6", "7"],
            "应付账款": ["1", "2", "3", "4", "5", "6", "7"],
            "存货": ["1", "2", "3", "4", "5", "6", "7"],
            "公告日期": ["20260828", "20260425", "20260328", "20251031", "20250828", None, None],
            "更新日期": [
                "2026-08-28T09:00:00", "2026-04-25T20:00:00", "2026-03-28T21:00:00",
                "2025-10-31T10:00:00", "2025-08-28T09:00:00", None, None,
            ],
        }
    )
    provider = _akshare_with(fake)

    result = provider.get_balance_sheet("600519.SH", curr_date=TODAY)

    assert "point_in_time=statutory_deadline" in result
    assert "报告期 20250331" in result
    assert "20241231" not in result


# ---------------------------------------------------------------------------
# 二-C：12 行路径（现金流量表/利润表）钉住 max_rows=12 与 _shrink_table(12)
# ---------------------------------------------------------------------------


_THIRTEEN_PERIODS = [
    "20260930", "20260630", "20260331", "20251231", "20250930", "20250630",
    "20250331", "20241231", "20240930", "20240630", "20240331", "20231231", "20230331",
]
_THIRTEEN_PUBLISH = {
    "20260930": "20261031", "20260630": "20260828", "20260331": "20260425",
    "20251231": "20260328", "20250930": "20251031", "20250630": "20250828",
    "20250331": "20250425", "20241231": "20250415", "20240930": "20241031",
    "20240630": "20240828", "20240331": "20240425", "20231231": "20240328",
}
_DATED_ROWS_UPDATE_ANCHOR = 1793356805  # 2026-10-30 18:40 北京；已公布行的刷新入库时间共用


def _table_rows(text: str) -> int:
    """markdown 表格的数据行数（去掉表头与分隔行）。"""
    return len([line for line in text.splitlines() if line.strip().startswith("|")]) - 2


def _astock_thirteen_rows(missing: set[str]) -> list[dict]:
    rows = []
    for idx, period in enumerate(_THIRTEEN_PERIODS):
        row = {"report_date": period, "净利润": str(idx + 1)}
        if period not in missing:
            row["_公告日"] = _THIRTEEN_PUBLISH[period]
            row["_入库时间"] = _DATED_ROWS_UPDATE_ANCHOR
        rows.append(row)
    return rows


def _akshare_thirteen_frame(missing: set[str]) -> pd.DataFrame:
    records = []
    for idx, period in enumerate(_THIRTEEN_PERIODS):
        record = {"报告日": period, "货币资金": str(idx + 1), "资产总计": "1", "负债合计": "1"}
        if period not in missing:
            record["公告日期"] = _THIRTEEN_PUBLISH[period]
            record["更新日期"] = "2026-10-30T18:40:05"
        else:
            record["公告日期"] = None
            record["更新日期"] = None
        records.append(record)
    return pd.DataFrame(records)


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "## Income Statement (600519.SH)"),
    ],
)
def test_astock_twelve_row_paths_pin_max_rows(monkeypatch, getter, title):
    provider = CnAstockProvider()

    # 变体一：只有第 13 期无日期 → 被截掉：标签 published、无提示行、表格 12 行
    rows = _astock_thirteen_rows(missing={"20230331"})
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)
    result = getattr(provider, getter)("600519.SH", curr_date=TODAY)
    assert result.startswith(title)
    assert _table_rows(result) == 12
    assert "20230331" not in result
    assert "point_in_time=published -->" in result
    assert "新浪财报里有" not in result

    # 变体二：第 12 期也无日期 → 提示只列第 12 期；第 13 期仍被截掉
    rows = _astock_thirteen_rows(missing={"20231231", "20230331"})
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: rows)
    result = getattr(provider, getter)("600519.SH", curr_date=TODAY)
    assert _table_rows(result) == 12
    assert "20230331" not in result
    assert "报告期 20231231" in result
    assert "point_in_time=statutory_deadline" in result


@pytest.mark.parametrize(
    "getter,title",
    [
        ("get_cashflow", "## Cashflow (600519.SH)"),
        ("get_income_statement", "## Income Statement (600519.SH)"),
    ],
)
def test_akshare_twelve_row_paths_pin_max_rows(getter, title):
    # 变体一：只有第 13 期无日期
    fake = _FakeAkshare()
    fake.sina_frame = _akshare_thirteen_frame(missing={"20230331"})
    provider = _akshare_with(fake)
    result = getattr(provider, getter)("600519.SH", curr_date=TODAY)
    assert result.startswith(title)
    assert _table_rows(result) == 12
    assert "20230331" not in result
    assert "point_in_time=published -->" in result
    assert "新浪财报里有" not in result

    # 变体二：第 12 期也无日期
    fake2 = _FakeAkshare()
    fake2.sina_frame = _akshare_thirteen_frame(missing={"20231231", "20230331"})
    result2 = getattr(_akshare_with(fake2), getter)("600519.SH", curr_date=TODAY)
    assert _table_rows(result2) == 12
    assert "20230331" not in result2
    assert "报告期 20231231" in result2
    assert "point_in_time=statutory_deadline" in result2


# ---------------------------------------------------------------------------
# 二-D：真实 HTTP 载荷里“只有公告日”与“只有入库时间”的两期
# ---------------------------------------------------------------------------


_UPD_ONLY_UPDATE = 1787230800       # 2026-08-20 21:00 北京 = 2026-08-20 13:00 UTC
_UPD_ONLY_REPORT = "20250930"       # 截止日 2026-10-31，晚于入库日 → 截止日路径不会提前放行
_PUB_ONLY_REPORT = "20250630"
_PUB_ONLY_PUBLISH = "20250915"


def _sina_api_payload_single_dates() -> dict:
    """两期各只有一个日期：20250630 只有 publish_date；20250930 只有 update_time。"""

    def _items(value: str) -> list[dict]:
        return [{"item_title": "净利润", "item_value": value}]

    return {
        "result": {
            "data": {
                "report_count": 2,
                "report_date": ["20250630", "20250930"],
                "report_list": {
                    _PUB_ONLY_REPORT: {
                        "publish_date": _PUB_ONLY_PUBLISH,
                        "data": _items("7"),
                    },
                    _UPD_ONLY_REPORT: {
                        "update_time": _UPD_ONLY_UPDATE,
                        "data": _items("6"),
                    },
                },
            }
        }
    }


def test_astock_sina_real_parse_path_single_date_rows(monkeypatch):
    # 不打桩 _sina_financial_report：单删任一内部键赋值都应让本用例变红
    import tradingagents.dataflows.providers.cn_astock_provider as astock_module

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    monkeypatch.setattr(
        astock_module.requests, "get", lambda url, params=None, **kw: _Resp(_sina_api_payload_single_dates())
    )
    provider = CnAstockProvider()

    # 只有公告日：公告日当天不可见、次日可见
    on_publish = provider.get_income_statement("600519.SH", curr_date="2025-09-15")
    assert "20250630" not in on_publish
    after_publish = provider.get_income_statement("600519.SH", curr_date="2025-09-16")
    assert "20250630" in after_publish

    # 只有入库时间：入库当天不可见、次日可见
    on_update = provider.get_cashflow("600519.SH", curr_date="2026-08-20")
    assert "20250930" not in on_update
    after_update = provider.get_cashflow("600519.SH", curr_date="2026-08-21")
    assert "20250930" in after_update


# ---------------------------------------------------------------------------
# 二-E：同花顺备用路径的注释标签并入现金流量表/利润表提示用例（追加断言）
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# 自查清单补钉：空 items 早退、unavailable 兜底、双源失败 NotImplementedError
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "getter,marker",
    [
        ("get_balance_sheet", "No balance sheet data found for 600519.SH"),
        ("get_cashflow", "No cashflow data found for 600519.SH"),
        ("get_income_statement", "No income statement data found for 600519.SH"),
    ],
)
def test_astock_statements_empty_items_early_return_locked(monkeypatch, getter, marker):
    provider = CnAstockProvider()
    monkeypatch.setattr(provider, "_sina_financial_report", lambda code, rtype: [])
    result = getattr(provider, getter)("600519.SH")
    assert marker in result  # 空 items 的早退 return 不带时点说明


def test_astock_statements_unavailable_fallback_return_locked(monkeypatch):
    provider = CnAstockProvider()
    monkeypatch.setattr(
        provider,
        "_sina_financial_report",
        lambda code, rtype: (_ for _ in ()).throw(ValueError("boom")),
    )
    assert "Balance sheet unavailable for 600519.SH" in provider.get_balance_sheet("600519.SH")
    assert "Cashflow unavailable for 600519.SH" in provider.get_cashflow("600519.SH")
    assert "Income statement unavailable for 600519.SH" in provider.get_income_statement("600519.SH")


def test_akshare_statements_double_source_failure_raises_not_implemented():
    fake = _FakeAkshare()
    fake.sina_error = ConnectionError("sina down")
    fake.ths_frame = None  # 同花顺也空 → ValueError → NotImplementedError
    provider = _akshare_with(fake)
    with pytest.raises(NotImplementedError):
        provider.get_balance_sheet("600519.SH")
    with pytest.raises(NotImplementedError):
        provider.get_cashflow("600519.SH")
    with pytest.raises(NotImplementedError):
        provider.get_income_statement("600519.SH")


def test_astock_global_news_both_sources_failed_returns_unavailable(monkeypatch):
    import requests as requests_module

    def fail_get(url, **kwargs):
        raise ConnectionError("down")

    monkeypatch.setattr(requests_module, "get", fail_get)
    provider = CnAstockProvider()
    result = provider.get_global_news("2026-11-20")
    assert "Global news unavailable" in result
    assert "cls" in result  # 错误归类保留，不伪装成正常无数据
