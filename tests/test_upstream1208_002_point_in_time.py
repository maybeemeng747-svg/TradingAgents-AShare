"""[UPSTREAM-1208-002] point_in_time_honesty — 共享模块 / 工具层 / trading_graph 静态检查.

兜底数据源时点诚实：规则只写一份（point_in_time.py），两个 provider 共用。
本文件锁定共享模块语义、三个财报工具的 curr_date 必填 schema，
以及 trading_graph.py 文本写 open() 必须带 encoding="utf-8"（仅 ast 静态检查，
绝不执行写 eval_results/ 的方法）。全部不触网、不调用 LLM。
"""

from __future__ import annotations

import ast
import datetime as dt
import os
import time
from pathlib import Path

import pandas as pd
import pytest

from tradingagents.dataflows.providers import point_in_time
from tradingagents.dataflows.providers.point_in_time import (
    SNAPSHOT_NOTICE_PREFIX,
    THS_DEADLINE_HINT,
    cannot_judge_notice,
    date_digits,
    deadline_assumption_hint,
    epoch_to_beijing,
    is_historical,
    local_iso_to_beijing,
    none_visible_notice,
    parse_date_column,
    prepend_notice,
    report_deadline,
    resolve_as_of,
    sina_provenance_header,
    snapshot_notice,
    statement_available,
    statement_visibility,
    today_iso,
)

TODAY = "2026-12-08"

# 导入时留存真实实现：autouse fixture 会把 point_in_time.today_iso 换成固定值，
# 个别测试需要临时恢复真实函数（见 test_today_iso_delegates_to_cn_today_str）
_REAL_TODAY_ISO = point_in_time.today_iso


def _fmt(series: pd.Series) -> list:
    """datetime 序列 → 'YYYY-MM-DD HH:MM:SS' 字符串列表（NaT 保持 pd.NaT）。"""
    return [
        pd.NaT if pd.isna(value) else value.strftime("%Y-%m-%d %H:%M:%S")
        for value in series
    ]


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch):
    monkeypatch.setattr(point_in_time, "today_iso", lambda: TODAY)


# ---------------------------------------------------------------------------
# report_deadline
# ---------------------------------------------------------------------------


def test_report_deadline_statutory_month_end_rollover():
    report = pd.to_datetime(
        pd.Series(["2026-03-31", "2026-06-30", "2026-09-30", "2025-12-31", "2026-05-15"])
    )
    result = report_deadline(report)
    assert list(result.dt.strftime("%Y-%m-%d")) == [
        "2026-04-30", "2026-08-31", "2026-10-31", "2026-04-30", "2026-09-30",
    ]


def test_report_deadline_nat_passes_through():
    result = report_deadline(pd.Series([pd.NaT, None]))
    assert result.isna().all()


# ---------------------------------------------------------------------------
# date_digits / resolve_as_of / is_historical
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2026-07-15", "20260715"),
        ("2026/07/15", "20260715"),
        ("20260715", "20260715"),
        (20260715, "20260715"),
        (20260715.0, "20260715"),
        (dt.date(2026, 7, 15), "20260715"),
        (dt.datetime(2026, 7, 15, 10, 0), "20260715"),
        (None, None),
        ("", None),
        ("nan", None),
        ("2026-13-01", None),
        ("2026-07-15 10:00", None),
        (float("nan"), None),
        (pd.NaT, None),
    ],
)
def test_date_digits_accepts_and_rejects(value, expected):
    assert date_digits(value) == expected


def test_resolve_as_of_rejects_nat():
    # pd.NaT 是 datetime 实例：date_digits 必须先排除，resolve_as_of 走正常报错
    assert date_digits(pd.NaT) is None
    with pytest.raises(ValueError):
        resolve_as_of(pd.NaT)


def test_resolve_as_of_defaults_to_today_for_missing():
    assert resolve_as_of(None) == TODAY
    assert resolve_as_of("") == TODAY
    assert resolve_as_of("   ") == TODAY


@pytest.mark.parametrize(
    "value",
    ["2026-07-15", "2026/07/15", "20260715", dt.date(2026, 7, 15), 20260715],
)
def test_resolve_as_of_normalizes_recognizable_dates(value):
    assert resolve_as_of(value) == "2026-07-15"


@pytest.mark.parametrize("value", ["bad", "2026-13-01", "2026-07-15 10:00", "not-a-date"])
def test_resolve_as_of_raises_on_unrecognizable_dates(value):
    with pytest.raises(ValueError):
        resolve_as_of(value)


def test_is_historical_only_strictly_before_today():
    assert is_historical("2026-12-07")
    assert not is_historical(TODAY)
    assert not is_historical("2026-12-09")


# ---------------------------------------------------------------------------
# statement_available 锚点场景
# ---------------------------------------------------------------------------


def _series(*values) -> pd.Series:
    return pd.to_datetime(pd.Series(list(values)))


def test_published_before_cutoff_visible_after_invisible():
    report = _series("2026-09-30")
    published = _series("2026-10-31")
    updated = _series(pd.NaT)
    assert bool(statement_available(report, published, updated, "2026-11-01").iloc[0])
    assert not bool(statement_available(report, published, updated, "2026-10-15").iloc[0])


def test_published_equal_to_cutoff_invisible_but_update_previous_evening_visible():
    # 600519 三季报锚点：publish_date 20261031，update_time 1793356805（北京 2026-10-30 18:40:05）
    frame = pd.DataFrame({"u": [1793356805]})
    updated = epoch_to_beijing(frame, "u")
    report = _series("2026-09-30")
    published = _series("2026-10-31")
    assert bool(statement_available(report, published, updated, "2026-10-31").iloc[0])
    assert not bool(statement_available(report, published, updated, "2026-10-30").iloc[0])


def test_published_equal_to_cutoff_without_update_is_invisible():
    # 公告日等于分析日当天、入库时间缺失 → 当天不可见（严格小于），次日可见
    report = _series("2026-09-30")
    published = _series("2026-10-31")
    updated = _series(pd.NaT)
    assert not bool(statement_available(report, published, updated, "2026-10-31").iloc[0])
    assert bool(statement_available(report, published, updated, "2026-11-01").iloc[0])


def test_published_not_after_report_period_is_discarded():
    # 1998-12-31 这期 publish_date 也写成 19981231 → 当作没有公告日，按截止日推定
    report = _series("1998-12-31")
    published = _series("1998-12-31")
    updated = _series(pd.NaT)
    # 截止日 1999-04-30，今天（2026-12-08）已过 → 可见，但走的是截止日推定而非公告日
    assert bool(statement_available(report, published, updated, "2026-12-08").iloc[0])
    # 截止日之前不可见
    assert not bool(statement_available(report, published, updated, "1999-04-30").iloc[0])


def test_rewrite_one_year_later_falls_back_to_statutory_deadline():
    # 600519 2025 年三季报：publish_date 20261031、update_time 1793365804
    frame = pd.DataFrame({"u": [1793365804]})
    updated = epoch_to_beijing(frame, "u")
    assert list(updated.dt.strftime("%Y-%m-%d %H:%M:%S")) == ["2026-10-30 21:10:04"]
    report = _series("2025-09-30")
    published = _series("2026-10-31")
    # 截止日 2025-10-31 当天不可见，次日可见
    assert not bool(statement_available(report, published, updated, "2025-10-31").iloc[0])
    assert bool(statement_available(report, published, updated, "2025-11-01").iloc[0])


def test_late_disclosure_within_one_year_waits_for_publish_date():
    # 2023 年报与 2024 一季报都在 2024-07-05 才公布（两个日期都在报告期一年内）
    report = _series("2023-12-31", "2024-03-31")
    published = _series("2024-07-05", "2024-07-05")
    updated = _series(pd.NaT, pd.NaT)
    assert not statement_available(report, published, updated, "2024-05-15").any()
    assert statement_available(report, published, updated, "2024-07-06").all()


def test_sina_batch_import_day_shared_by_three_periods_uses_deadline():
    # 新浪 2020-03-13 批量入库，被 3 期及以上共用 → 按截止日放行
    day = "2020-03-13 10:00:00"
    report = _series("2019-09-30", "2019-06-30", "2019-03-31")
    published = _series(pd.NaT, pd.NaT, pd.NaT)
    updated = _series(day, day, day)
    # 2019Q3 截止日 2019-10-31：分析日 2019-11-01 可见（而不是等到 2020-03-14）
    assert bool(statement_available(report, published, updated, "2019-11-01").iloc[0])
    # 2019Q1 截止日 2019-04-30：2019-04-29 不可见
    assert not bool(statement_available(report, published, updated, "2019-04-29").iloc[2])


def test_late_refile_sharing_a_normal_day_import_time_is_not_batch():
    # 逾期公司一次补发三期，同在 2024-09-20 22:10（北京时间）入库；
    # 公告日都被改写到 2025 年。2024-09-20 不是批量入库日：同一入库时间被
    # 三期共用不算批量，必须等到入库时间之后才可见。
    day = "2024-09-20 22:10:00"
    report = _series("2024-03-31", "2023-12-31", "2024-06-30")
    published = _series("2025-04-20", "2025-03-28", "2025-08-20")
    updated = _series(day, day, day)
    assert not statement_available(report, published, updated, "2024-06-15").any()
    assert not statement_available(report, published, updated, "2024-09-01").any()
    assert statement_available(report, published, updated, "2024-09-21").all()


def test_batch_day_shared_by_two_periods_only_is_not_batch():
    day = "2020-03-13 10:00:00"
    report = _series("2019-09-30", "2019-06-30")
    published = _series(pd.NaT, pd.NaT)
    updated = _series(day, day)
    # 不算批量 → 要等到入库时间 2020-03-13 之后
    assert not statement_available(report, published, updated, "2019-11-01").any()
    assert statement_available(report, published, updated, "2020-03-14").all()


def test_both_dates_missing_falls_back_to_statutory_deadline():
    report = _series("2026-03-31")
    published = _series(pd.NaT)
    updated = _series(pd.NaT)
    assert not bool(statement_available(report, published, updated, "2026-04-30").iloc[0])
    assert bool(statement_available(report, published, updated, "2026-05-01").iloc[0])


def test_unparseable_report_period_never_visible_and_empty_safe():
    report = _series(pd.NaT)
    published = _series(pd.NaT)
    updated = _series(pd.NaT)
    assert not statement_available(report, published, updated, TODAY).any()

    empty = pd.Series([], dtype="datetime64[ns]")
    result = statement_available(empty, empty, empty, TODAY)
    assert len(result) == 0

    all_nat = pd.Series([pd.NaT, pd.NaT])
    result = statement_available(all_nat, all_nat, all_nat, TODAY)
    assert not result.any()
    assert len(result) == 2


# ---------------------------------------------------------------------------
# statement_visibility：available + basis
# ---------------------------------------------------------------------------


def test_statement_visibility_basis_labels_and_index():
    # 行1 按公告日可见 → published；行2 日期全缺按截止日 → statutory_deadline；
    # 行3 不可见 → ""；索引与输入一致
    report = _series("2026-09-30", "2026-06-30", "2026-09-30")
    published = _series("2026-10-31", pd.NaT, "2026-12-01")
    updated = _series(pd.NaT, pd.NaT, pd.NaT)
    vis = statement_visibility(report, published, updated, "2026-11-01")
    assert list(vis["available"]) == [True, True, False]
    assert list(vis["basis"]) == ["published", "statutory_deadline", ""]
    assert vis.index.equals(report.index)
    # statement_available 保留原行为（等价于 visibility 的 available 列）
    assert list(statement_available(report, published, updated, "2026-11-01")) == [True, True, False]


def test_unparseable_report_period_not_saved_by_valid_update_time():
    # 报告期认不出时，即使入库时间有效也不得展示（basis 为空）
    report = _series(pd.NaT)
    published = _series(pd.NaT)
    updated = _series("2026-01-05 08:00:00")
    vis = statement_visibility(report, published, updated, "2026-12-08")
    assert not vis["available"].any()
    assert list(vis["basis"]) == [""]


# ---------------------------------------------------------------------------
# parse_date_column / epoch_to_beijing / local_iso_to_beijing
# ---------------------------------------------------------------------------


def test_parse_date_column_handles_common_shapes_and_missing_column():
    frame = pd.DataFrame(
        {
            "报告日": ["20260930", "2026-09-30", 20260630, 20260331.0, "garbage", None],
            "other": [1, 2, 3, 4, 5, 6],
        }
    )
    parsed = parse_date_column(frame, "报告日")
    assert [pd.NaT if pd.isna(v) else v.strftime("%Y-%m-%d") for v in parsed] == [
        "2026-09-30", "2026-09-30", "2026-06-30", "2026-03-31", pd.NaT, pd.NaT,
    ]
    missing = parse_date_column(pd.DataFrame({"x": [1, 2]}), "报告日")
    assert missing.isna().all()
    assert len(missing) == 2
    assert str(missing.dtype).startswith("datetime64")


def test_epoch_to_beijing_anchor_and_bad_values():
    frame = pd.DataFrame({"u": [1793356805, None, "nope", float("nan")]})
    result = epoch_to_beijing(frame, "u")
    assert _fmt(result) == ["2026-10-30 18:40:05", pd.NaT, pd.NaT, pd.NaT]
    missing = epoch_to_beijing(pd.DataFrame({"x": [1]}), "u")
    assert missing.isna().all()


def test_epoch_to_beijing_placeholders_and_out_of_bounds_are_unknown():
    # 占位值（1970 年）与越界值都不得换算成可见时间，也不得抛异常
    frame = pd.DataFrame({"u": [0, -1, "0", 1, True, False, 9999999999, 1e18]})
    result = epoch_to_beijing(frame, "u")
    assert result.isna().all()


def test_local_iso_to_beijing_with_explicit_timezones_and_dst():
    frame = pd.DataFrame(
        {"u": ["2026-10-30T10:40:05", "2026-07-08T20:00:00", "2026-12-08T20:00:00", None]}
    )
    utc = local_iso_to_beijing(frame, "u", local_tz="UTC")
    assert _fmt(utc)[0] == "2026-10-30 18:40:05"

    # 缺列分支：返回与 frame 等长的全 NaT
    missing = local_iso_to_beijing(pd.DataFrame({"x": [1]}), "u")
    assert missing.isna().all()

    ny = local_iso_to_beijing(frame, "u", local_tz="America/New_York")
    assert _fmt(ny) == [
        "2026-10-30 22:40:05",
        "2026-07-09 08:00:00",   # 夏令时 EDT(-4)
        "2026-12-09 09:00:00",   # 冬令时 EST(-5)
        pd.NaT,
    ]


def test_local_iso_to_beijing_non_string_values_are_unknown():
    # 整数等非字符串值会被 pd.to_datetime 当成纳秒解析成 1970 年：必须返回 NaT
    frame = pd.DataFrame({"u": [12345, b"2026-10-30", 20261030, None]})
    result = local_iso_to_beijing(frame, "u")
    assert result.isna().all()


def test_local_iso_to_beijing_dst_gap_and_ambiguous_are_unknown_not_raised():
    # 纽约 2026-03-08 02:30 不存在（春季跳变）、2026-11-01 01:30 歧义（秋季回拨）：
    # tz_localize 抛 NonExistentTimeError/AmbiguousTimeError，这里必须归一成 NaT
    frame = pd.DataFrame({"u": ["2026-03-08T02:30:00", "2026-11-01T01:30:00"]})
    result = local_iso_to_beijing(frame, "u", local_tz="America/New_York")
    assert result.isna().all()


def test_local_iso_to_beijing_local_tz_none_uses_machine_timezone():
    # 本机时区偏移 +08:00（与北京壁钟一致）时，naive ISO 即北京壁钟
    frame = pd.DataFrame({"u": ["2026-10-30T18:40:05"]})
    result = local_iso_to_beijing(frame, "u")
    offset = dt.datetime.now().astimezone().utcoffset()
    if offset == dt.timedelta(hours=8):
        assert _fmt(result) == ["2026-10-30 18:40:05"]
    else:
        # 其它时区的机器只断言能解析出 naive 北京时间
        assert len(result) == 1


@pytest.fixture
def _ny_process_tz():
    """把测试进程时区切到 America/New_York，结束后恢复原 TZ（没有就删掉）。"""
    old_tz = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    yield
    if old_tz is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = old_tz
    if hasattr(time, "tzset"):
        time.tzset()


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="平台无 time.tzset，无法切换进程时区")
def test_local_iso_to_beijing_none_converts_from_process_tz(_ny_process_tz):
    # 进程时区为纽约：夏令时 2026-07-08T20:00 → 北京 2026-07-09 08:00，
    # 冬令时 2026-12-08T20:00 → 北京 2026-12-09 09:00
    frame = pd.DataFrame({"u": ["2026-07-08T20:00:00", "2026-12-08T20:00:00"]})
    result = local_iso_to_beijing(frame, "u")  # local_tz=None → 按进程时区理解
    assert _fmt(result) == ["2026-07-09 08:00:00", "2026-12-09 09:00:00"]


# ---------------------------------------------------------------------------
# snapshot_notice / prepend_notice / none_visible_notice
# ---------------------------------------------------------------------------


def test_snapshot_notice_only_for_historical_dates():
    assert snapshot_notice(TODAY) == ""
    assert prepend_notice("body", TODAY) == "body"
    notice = snapshot_notice("2026-10-31")
    assert notice.startswith("> ")
    assert notice.startswith(f"> {SNAPSHOT_NOTICE_PREFIX}")
    assert "2026-10-31" in notice
    assert "抓取于" in notice
    combined = prepend_notice("body", "2026-10-31")
    assert combined.splitlines()[0] == notice
    assert combined == f"{notice}\n\nbody"


def _statement_status(text: str):
    from tradingagents.dataflows.financial_fact_bundle import (
        NORMAL_NO_DATA,
        _statement_payload_status,
    )

    return _statement_payload_status(text), NORMAL_NO_DATA


def test_deadline_assumption_hint_and_ths_constant_wording():
    hint = deadline_assumption_hint(["20260930", "20260630"], "新浪财报")
    assert hint == (
        "> 注意：新浪财报里有 2 期没有可用的公告日与入库时间"
        "（报告期 20260930、20260630），这些期只按法定披露截止日推定："
        "截止日过了才当作已公布。所以提前披露的报表要等到截止日之后才看得到，"
        "逾期披露的则可能提前可见。"
    )
    assert THS_DEADLINE_HINT.startswith("> 注意：同花顺摘要不提供公告日期")
    assert "只按法定披露截止日推定：截止日过了才当作已公布" in THS_DEADLINE_HINT
    assert "提前披露的报表要等到截止日之后才看得到" in THS_DEADLINE_HINT
    assert "逾期披露的则可能提前可见" in THS_DEADLINE_HINT


def test_sina_provenance_header_published_vs_statutory():
    assert sina_provenance_header("2026-11-01", []) == (
        "<!-- source=sina_finance as_of=2026-11-01 point_in_time=published -->\n\n"
    )
    statutory = sina_provenance_header("2026-11-01", ["20260630"])
    assert statutory.startswith(
        "<!-- source=sina_finance as_of=2026-11-01 point_in_time=statutory_deadline -->\n"
    )
    assert "新浪财报里有 1 期没有可用的公告日与入库时间" in statutory
    assert "报告期 20260630" in statutory
    assert statutory.endswith("\n\n")


def test_today_iso_delegates_to_cn_today_str(monkeypatch):
    import inspect

    from tradingagents.dataflows.trade_calendar import cn_today_str

    # 撤掉 autouse fixture 的固定“今天”，恢复真实实现再断言
    monkeypatch.setattr(point_in_time, "today_iso", _REAL_TODAY_ISO)
    assert point_in_time.today_iso() == cn_today_str()
    # 实现必须委托 cn_today_str（北京时间），不得用本机时区取“今天”。
    # 断言返回表达式本身：docstring 里出现函数名不算委托。
    assert "return cn_today_str()" in inspect.getsource(_REAL_TODAY_ISO)
    assert "datetime.now()" not in inspect.getsource(_REAL_TODAY_ISO).split('"""')[-1]


def test_none_visible_notice_starts_with_recognizable_no_data_sentence():
    text = none_visible_notice(
        "2026-10-31", 20, "新浪财报", noun="balance sheet", ticker="600519.SH"
    )
    assert text.startswith("No balance sheet data found for 600519.SH as of 2026-10-31")
    assert "分析日 2026-10-31 之前没有已公布的报告期" in text
    assert "新浪财报" in text and "共返回 20 期" in text
    assert "这不是" in text
    status, expected = _statement_status(text)
    assert status == expected  # 下游按 NORMAL_NO_DATA 识别


def test_cannot_judge_notice_starts_with_recognizable_no_data_sentence():
    text = cannot_judge_notice(
        "2026-10-15", noun="cashflow", ticker="600519.SH"
    )
    assert text.startswith("No cashflow data found for 600519.SH as of 2026-10-15")
    assert "无法判断各期财报在分析日 2026-10-15 之前是否已公布" in text
    assert "接口未返回可识别的报告期" in text
    assert "按无数据处理" in text
    status, expected = _statement_status(text)
    assert status == expected


# ---------------------------------------------------------------------------
# 工具层：curr_date 必填（keyword-only）且原样透传
# ---------------------------------------------------------------------------


def _tool_module():
    from tradingagents.agents.utils import fundamental_data_tools as fdt

    return fdt


@pytest.mark.parametrize("name", ["get_balance_sheet", "get_cashflow", "get_income_statement"])
def test_statement_tools_require_curr_date_in_schema(name):
    fdt = _tool_module()
    tool = getattr(fdt, name)
    required = tool.args_schema.model_json_schema()["required"]
    assert "curr_date" in required
    with pytest.raises(Exception) as excinfo:
        tool.invoke({"ticker": "600519.SH"})
    assert "curr_date" in str(excinfo.value)


@pytest.mark.parametrize(
    "name,method",
    [
        ("get_balance_sheet", "get_balance_sheet"),
        ("get_cashflow", "get_cashflow"),
        ("get_income_statement", "get_income_statement"),
    ],
)
def test_statement_tools_pass_curr_date_through_to_vendor(monkeypatch, name, method):
    fdt = _tool_module()
    calls: list[tuple] = []

    def fake_route(vendor_method, *args, **kwargs):
        calls.append((vendor_method, args, kwargs))
        return "routed"

    monkeypatch.setattr(fdt, "route_to_vendor", fake_route)
    result = getattr(fdt, name).invoke(
        {"ticker": "600519.SH", "freq": "annual", "curr_date": "2026-10-31"}
    )
    assert result == "routed"
    assert calls == [(method, ("600519.SH", "annual", "2026-10-31"), {})]


# ---------------------------------------------------------------------------
# trading_graph.py：文本写 open() 必须带 encoding="utf-8"（仅 ast 静态检查）
# ---------------------------------------------------------------------------


def test_trading_graph_text_write_open_calls_have_utf8_encoding():
    path = Path(__file__).resolve().parents[1] / "tradingagents" / "graph" / "trading_graph.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    offenders: list[str] = []
    write_calls = 0
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "open"
        ):
            continue
        mode = "r"
        if len(node.args) >= 2:
            try:
                mode = ast.literal_eval(node.args[1])
            except (ValueError, TypeError):
                continue
        for kw in node.keywords:
            if kw.arg == "mode":
                try:
                    mode = ast.literal_eval(kw.value)
                except (ValueError, TypeError):
                    pass
        if not isinstance(mode, str) or "w" not in mode or "b" in mode:
            continue
        write_calls += 1
        encodings = [kw for kw in node.keywords if kw.arg == "encoding"]
        if not encodings:
            offenders.append(f"line {node.lineno}: open(..., '{mode}') without encoding")
            continue
        try:
            value = ast.literal_eval(encodings[0].value)
        except (ValueError, TypeError):
            value = None
        if value != "utf-8":
            offenders.append(f"line {node.lineno}: encoding={value!r}")
    assert write_calls >= 2  # dual_horizon 与 full_states_log 两处
    assert offenders == []


# ---------------------------------------------------------------------------
# 二-F：钉住“只差一个时点”的两个存活变异
# ---------------------------------------------------------------------------


def test_published_exactly_one_year_after_report_counts_as_lost():
    # 公告日恰好等于“报告期 + 1 年”→ 视为原始公告日已被改写丢失，按法定截止日推定
    report = _series("2025-09-30")
    published = _series("2026-09-30")  # == year_later（边界含等号）
    updated = _series(pd.NaT)
    # 截止日 2025-10-31：之前不可见（按截止日推定）、之后可见
    assert not bool(statement_available(report, published, updated, "2025-10-01").iloc[0])
    assert bool(statement_available(report, published, updated, "2025-11-01").iloc[0])


def test_updated_exactly_on_cutoff_midnight_invisible_on_the_day():
    # 入库时间恰好是分析日当天零点 → 当天不可见（严格小于）、次日可见
    report = _series("2026-09-30")
    published = _series(pd.NaT)
    updated = _series("2026-10-31 00:00:00")
    assert not bool(statement_available(report, published, updated, "2026-10-31").iloc[0])
    assert bool(statement_available(report, published, updated, "2026-11-01").iloc[0])


# ---------------------------------------------------------------------------
# 二-G：snapshot_notice 的抓取时间是北京时间
# ---------------------------------------------------------------------------


def test_snapshot_notice_fetch_time_is_beijing(_ny_process_tz):
    import re

    notice = snapshot_notice("2026-11-20")
    match = re.search(r"抓取于 (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", notice)
    assert match, notice
    fetched = dt.datetime.strptime(
        match.group(1), "%Y-%m-%d %H:%M"
    ).replace(tzinfo=point_in_time.BEIJING)
    now_bj = dt.datetime.now(point_in_time.BEIJING)
    assert abs((now_bj - fetched).total_seconds()) <= 180
