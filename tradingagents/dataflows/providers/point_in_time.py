"""Point-in-time honesty helpers for fallback A-share data providers.  # [UPSTREAM-1208-002] point_in_time_honesty

回看历史日期（回测、复盘）时，兜底数据源不能把“分析日之后才公布的数据”
当成分析日当天已知的事实。本模块只写一份规则，供 cn_akshare_provider 与
cn_astock_provider 共同使用：

- 按时点截断：财报三表只保留“分析日之前已公布”的报告期；带日期的快讯
  丢弃分析日之后的条目。
- 实时快照并告警：无法截断的实时数据（估值画像、股东名单）在正文第一行
  加告警（见 snapshot_notice）。告警只在“给了分析日且早于今天”时出现；
  当天分析、不传日期的调用，输出内容保持不变。

公告日规则参考 simonlin1212/TradingAgents-astock v0.5.21（Apache-2.0）。
"""

from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from ..trade_calendar import cn_today_str  # [UPSTREAM-1208-002] point_in_time_honesty

# [UPSTREAM-1208-002] point_in_time_honesty
_DATE_RE = re.compile(r"^\d{8}$")
BEIJING = ZoneInfo("Asia/Shanghai")
# 新浪 2020-03-13 给全市场批量入库，被 3 期及以上共用这一天的不算原始入库时间
SINA_BATCH_IMPORT_DAY = pd.Timestamp("2020-03-13")
# 法定披露截止日：按报告期月末顺延（月 → 月数）
_REPORT_DEADLINE_MONTHS = {3: 1, 6: 2, 9: 1, 12: 4}
SNAPSHOT_NOTICE_PREFIX = "【数据时点提示】实时快照，不是分析日时点数据"
# epoch 秒下限：1990-01-01T00:00:00Z（A 股开市之前）。<= 此值的占位值
# （0 / -1 / "0" 等）一律当作未知，防止占位值被换算成 1970 年导致
# “updated < cutoff”恒成立、报告期对任何分析日永久可见。
_EPOCH_MIN_SECONDS = 631152000


def today_iso() -> str:
    """今天 'YYYY-MM-DD'（北京时间）。全模块只在这里取“今天”。

    委托 trade_calendar.cn_today_str（now_cn().date()，纯函数不联网）：
    若按本机时区取“今天”，部署在 UTC 机器上时北京时间 0 点到 8 点之间
    会把“昨天”当成今天。
    """
    return cn_today_str()


def date_digits(value) -> str | None:
    """任意输入 → 'YYYYMMDD'（真实日历日期）或 None。

    认：'2026-07-15'、'2026/07/15'、'20260715'、int 20260715、
    float 20260715.0（带 NaN 的列会是 float）、datetime.date/datetime。
    不认：None / pd.NaT / '' / 'nan' / '2026-13-01' / '2026-07-15 10:00'（14 位）。
    """
    if value is None or value is pd.NaT:
        # pd.NaT 也是 datetime 实例，必须先排除，否则 strftime 直接抛错
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y%m%d")
    if isinstance(value, date):
        return value.strftime("%Y%m%d")
    if isinstance(value, float):
        # str(20260715.0) 去掉非数字后是 9 位，需要先转 int；NaN 直接不认
        if value != value:  # NaN
            return None
        if float(value).is_integer():
            value = int(value)
    text = re.sub(r"\D", "", str(value))
    if not _DATE_RE.fullmatch(text):
        return None
    try:
        datetime.strptime(text, "%Y%m%d")
    except ValueError:
        return None
    return text


def resolve_as_of(curr_date) -> str:
    """分析日 → 'YYYY-MM-DD'。None 或纯空白字符串 → 今天；认不出 → ValueError。"""
    if curr_date is None:
        return today_iso()
    if isinstance(curr_date, str) and not curr_date.strip():
        return today_iso()
    digits = date_digits(curr_date)
    if digits is None:
        raise ValueError(f"invalid curr_date: {curr_date!r}")
    return f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"


def is_historical(as_of: str) -> bool:
    """分析日早于今天才算回看历史。"""
    return as_of < today_iso()


def keeps_unparseable_dates(as_of: str) -> bool:
    """快讯条目的日期认不出时，只在“分析日不早于今天”（当天分析）才保留。

    历史日期回看时一律丢弃，保证当天分析行为不变。规则只写这一份，
    provider 必须经由此函数取“今天”，以便测试 monkeypatch today_iso。
    """
    return as_of >= today_iso()


def snapshot_notice(as_of: str) -> str:
    """历史日期 → 一行 markdown 引用告警；当天/未传 → 空串。"""
    if not is_historical(as_of):
        return ""
    fetched_at = datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M")  # 与“今天”的北京口径一致
    return (
        f"> {SNAPSHOT_NOTICE_PREFIX}：分析日 {as_of}，"
        f"以下内容抓取于 {fetched_at}，均为抓取当下的状态，"
        "其中的数值与日期不得当作分析日已知的事实。"
    )


def prepend_notice(text: str, as_of: str) -> str:
    """snapshot_notice 非空时把告警放到正文第一行，否则原样返回。"""
    notice = snapshot_notice(as_of)
    if notice:
        return f"{notice}\n\n{text}"
    return text


def report_deadline(report: pd.Series) -> pd.Series:
    """报告期（datetime，NaT 允许）→ 法定披露截止日。

    报告期都是月末，按月末顺延：3 月末 +1 个月月末，6 月末 +2，
    9 月末 +1，12 月末 +4；其它月份（非标准报告期）保守 +4。NaT → NaT。
    """
    report = pd.to_datetime(report, errors="coerce")

    def _deadline(ts: pd.Timestamp):
        if pd.isna(ts):
            return pd.NaT
        months = _REPORT_DEADLINE_MONTHS.get(ts.month, 4)
        total = ts.year * 12 + (ts.month - 1) + months
        year, month0 = divmod(total, 12)
        month = month0 + 1
        return pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)

    return report.map(_deadline)


def statement_visibility(report, published, updated, as_of) -> pd.DataFrame:
    """各报告期在分析日 as_of 之前的可见性与判定依据。

    report/published/updated 是 datetime 序列（NaT = 未知；published/updated
    是北京时间壁钟时间），as_of 是 'YYYY-MM-DD'。返回与输入同索引的
    DataFrame：``available``（bool）与 ``basis``（str）。
    basis：可见且按公告日/入库时间判定 → ``"published"``；可见但只能按
    法定披露截止日推定 → ``"statutory_deadline"``；不可见 → ``""``。
    空序列、全 NaT 序列正常返回。
    """
    report = pd.to_datetime(pd.Series(report), errors="coerce")
    published = pd.to_datetime(pd.Series(published), errors="coerce")
    updated = pd.to_datetime(pd.Series(updated), errors="coerce")
    cutoff = pd.Timestamp(as_of)
    # 细则：公告日不晚于报告期的当作没有（上市前数据有写成报告期当天的）
    published = published.where(published > report)
    # 新浪 2020-03-13 给全市场批量入库，被 3 期及以上共用这一天的不算原始入库时间
    batch = (updated.dt.normalize() == SINA_BATCH_IMPORT_DAY) & (
        updated.map(updated.value_counts()) >= 3
    )
    year_later = report + pd.DateOffset(years=1)
    # 两个日期都晚于报告期一年以上或都缺：原始公布日已被后来的报表改写丢失，
    # 只能按法定截止日推定
    original_lost = (published.isna() | (published >= year_later)) & (
        updated.isna() | (updated >= year_later) | batch
    )
    by_date = (published < cutoff) | (updated < cutoff)
    by_deadline = original_lost & (report_deadline(report) < cutoff)
    # 报告期认不出的行一律不展示
    available = (by_date | by_deadline) & report.notna()
    basis = pd.Series("", index=report.index, dtype=object)
    basis[available & by_date] = "published"
    basis[available & ~by_date] = "statutory_deadline"
    return pd.DataFrame({"available": available, "basis": basis}, index=report.index)


def statement_available(report, published, updated, as_of) -> pd.Series:
    """各报告期在分析日 as_of 之前是否已公布（bool 序列）。

    report/published/updated 是 datetime 序列（NaT = 未知；published/updated
    是北京时间壁钟时间），as_of 是 'YYYY-MM-DD'。空序列、全 NaT 序列正常返回。
    """
    return statement_visibility(report, published, updated, as_of)["available"]


def parse_date_column(frame: pd.DataFrame, column: str) -> pd.Series:
    """用 date_digits 逐格解析 frame[column] → datetime 序列；列缺失 → 全 NaT。"""
    if column not in frame.columns:
        return pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")
    parsed = frame[column].map(date_digits)
    return pd.to_datetime(parsed, format="%Y%m%d", errors="coerce")


def epoch_to_beijing(frame: pd.DataFrame, column: str) -> pd.Series:
    """列里的 epoch 秒（UTC，可能混有 None/字符串）→ 北京时间壁钟 naive datetime。"""
    if column not in frame.columns:
        return pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")

    def _convert(value):
        if value is None or isinstance(value, bool):
            # bool 按未知处理（True/False 不是时间戳）
            return pd.NaT
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return pd.NaT
        if seconds != seconds:  # NaN
            return pd.NaT
        if seconds <= _EPOCH_MIN_SECONDS:
            # 0 / -1 / "0" 等占位值换算成 1970 年会让“updated < cutoff”恒成立，
            # 是未来数据泄露口：1990 年（A 股开市）之前一律当作未知
            return pd.NaT
        try:
            return (
                pd.Timestamp(seconds, unit="s", tz="UTC")
                .tz_convert(BEIJING)
                .tz_localize(None)
            )
        except Exception:
            # 9999999999 / 1e18 等越界值构造 Timestamp 会抛 OutOfBoundsDatetime：
            # 这里“认不出即未知”是正确的保守语义，不得让整个财报调用崩掉
            return pd.NaT

    return frame[column].map(_convert)


def local_iso_to_beijing(
    frame: pd.DataFrame, column: str, local_tz: str | None = None
) -> pd.Series:
    """本机时区（或指定 IANA 时区）的 naive ISO 壁钟字符串 → 北京时间壁钟 naive datetime。

    akshare 用 datetime.fromtimestamp(...).isoformat() 生成本机时区壁钟字符串，
    例 '2026-10-30T18:40:05'。local_tz 为 None 时按本机时区理解；给了 IANA
    时区名（如 'America/New_York'）时按该时区理解（正确处理夏令时）。
    """
    if column not in frame.columns:
        return pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")

    def _convert(value):
        # 只接受字符串与 datetime：整数会被 pd.to_datetime 当成纳秒解析成
        # 1970 年，同样是占位值伪装成可见数据的口子
        if not isinstance(value, (str, datetime, pd.Timestamp)):
            return pd.NaT
        ts = pd.to_datetime(value, errors="coerce")
        if pd.isna(ts):
            return pd.NaT
        try:
            if ts.tzinfo is not None:
                beijing = ts.tz_convert(BEIJING)
            elif local_tz:
                beijing = ts.tz_localize(local_tz).tz_convert(BEIJING)
            else:
                # naive Timestamp 的 astimezone 不按本机时区理解（会抛 TypeError），
                # 转 datetime 后 astimezone 才是“按本机时区理解再换到北京”
                beijing = pd.Timestamp(ts.to_pydatetime().astimezone(BEIJING))
        except Exception:
            # 夏令时空档（NonExistentTimeError）/歧义时间（AmbiguousTimeError）
            # 等无法唯一定位壁钟的值，pytz 异常不是 ValueError 子类，
            # 这里统一按未知处理
            return pd.NaT
        return beijing.tz_localize(None)

    return frame[column].map(_convert)


THS_DEADLINE_HINT = (
    "> 注意：同花顺摘要不提供公告日期，这里只按法定披露截止日推定：截止日过了才当作已公布。"
    "所以提前披露的报表要等到截止日之后才看得到，逾期披露的则可能提前可见。"
)


def deadline_assumption_hint(periods, source: str) -> str:
    """某源部分报告期缺公告日与入库时间、只按截止日推定时的可见提示行。

    periods 是 'YYYYMMDD' 字符串列表；source 例：“新浪财报”。
    """
    periods = [str(p) for p in periods]
    return (
        f"> 注意：{source}里有 {len(periods)} 期没有可用的公告日与入库时间"
        f"（报告期 {'、'.join(periods)}），这些期只按法定披露截止日推定："
        "截止日过了才当作已公布。所以提前披露的报表要等到截止日之后才看得到，"
        "逾期披露的则可能提前可见。"
    )


def sina_provenance_header(as_of: str, assumed_periods) -> str:
    """新浪路径的溯源注释 + 可选截止日推定提示行（末尾带空行，直接接表格）。

    有任何按截止日推定的可见期时写 ``point_in_time=statutory_deadline`` 并
    列出这些报告期；全部按公告日可见时写 ``point_in_time=published`` 且不
    加提示。两个 provider（cn_akshare / cn_astock）共用，规则只写一份。
    """
    periods = [str(p) for p in assumed_periods]
    tag = "statutory_deadline" if periods else "published"
    lines = [f"<!-- source=sina_finance as_of={as_of} point_in_time={tag} -->"]
    if periods:
        lines.append(deadline_assumption_hint(periods, "新浪财报"))
    return "\n".join(lines) + "\n\n"


def none_visible_notice(
    as_of: str, total: int, source: str, *, noun: str, ticker: str
) -> str:
    """过滤后一行不剩时的说明。

    首句沿用 astock 改动前就有的英文无数据句（No {noun} data found for
    {ticker}），下游 financial_fact_bundle._statement_payload_status 靠它把
    这段文字判成 NORMAL_NO_DATA，而不是误报 QUERY_FAILED；中文部分说明
    原因是“分析日时点尚未公布”。
    """
    return (
        f"No {noun} data found for {ticker} as of {as_of}："
        f"分析日 {as_of} 之前没有已公布的报告期（{source}共返回 {total} 期，"
        "没有一期在分析日之前公布）。这不是“该公司没有财报”，"
        "而是回看历史日期时点尚未公布。"
    )


def cannot_judge_notice(as_of: str, *, noun: str, ticker: str) -> str:
    """接口没有可识别报告期、无法判断各期是否已公布时的说明。

    与 none_visible_notice 同理，首句必须是下游可识别的英文无数据句。
    """
    return (
        f"No {noun} data found for {ticker} as of {as_of}："
        f"无法判断各期财报在分析日 {as_of} 之前是否已公布"
        "（接口未返回可识别的报告期），按无数据处理。"
    )
