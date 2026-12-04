"""预计出证日：公示中的申请，平台哪天出证。

规定：《浙江省数据知识产权登记办法（试行）》（浙市监知〔2023〕5号）在登记前公示，
「公示期为十个工作日」；「公示无异议或异议不成立的，登记平台在公示期满后颁发数据
知识产权登记电子证书」。

平台实际怎么数（2026-12 用本机归档核对：公示开始在 2026-07-28 以后、已经出证的
119 条全部吻合，日期对照见 tests/test_publicity.py）：记录里的
dataRegPublicStartTime 是公示开始那天的 0 点，这一天算第 1 个工作日；第 10 个工作日
过完，当晚 1 点左右平台自动登记出证，证书上的登记日期就是那一天。工作日按国务院的
放假安排算，调休上班的周六、周日也算。2026-08-11 以前平台不算开始那天，多等一个
工作日——平台的数法变过一次，再有出入时先拿归档里的实际出证日核对，再改这里。

放假安排由国务院每年 11 月前后公布下一年的，公布后在 ARRANGEMENTS 里照原文抄一年。
没录入的年份只扣周末，结果标成「约」（遇到节假日会偏早）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from .scraper import int_or_none

PUBLICITY_STATUS = 3  # 公示中
WORKDAYS = 10         # 公示期：十个工作日

_SHANGHAI_TZ = timezone(timedelta(hours=8))

# 国务院办公厅关于 YYYY 年部分节假日安排的通知，照原文抄：
#   off = 放假的日子（整段照抄，含其中的周末，好和原文对照）
#   on  = 调休上班的周六、周日
ARRANGEMENTS: dict[int, dict[str, list]] = {
    2026: {  # 国办发明电〔2025〕7号，2025-11-04
        "off": [
            ("2026-01-01", "2026-01-03"),  # 元旦
            ("2026-02-15", "2026-02-23"),  # 春节
            ("2026-04-04", "2026-04-06"),  # 清明节
            ("2026-05-01", "2026-05-05"),  # 劳动节
            ("2026-06-19", "2026-06-21"),  # 端午节
            ("2026-09-25", "2026-09-27"),  # 中秋节
            ("2026-10-01", "2026-10-07"),  # 国庆节
        ],
        "on": ["2026-01-04", "2026-02-14", "2026-02-28", "2026-05-09", "2026-09-20", "2026-10-10"],
    },
    2027: {  # 国办发明电〔2026〕10号，2026-11-05
        "off": [
            ("2027-01-01", "2027-01-03"),  # 元旦
            ("2027-02-05", "2027-02-13"),  # 春节
            ("2027-04-03", "2027-04-05"),  # 清明节
            ("2027-05-01", "2027-05-05"),  # 劳动节
            ("2027-06-09", "2027-06-09"),  # 端午节
            ("2027-09-15", "2027-09-15"),  # 中秋节
            ("2027-10-01", "2027-10-07"),  # 国庆节
        ],
        "on": ["2027-01-31", "2027-02-14", "2027-05-08", "2027-09-26", "2027-10-09"],
    },
}


def _expand(arrangements: dict[int, dict[str, list]]) -> tuple[frozenset[date], frozenset[date]]:
    off: set[date] = set()
    for a in arrangements.values():
        for first, last in a["off"]:
            d, end = date.fromisoformat(first), date.fromisoformat(last)
            while d <= end:
                off.add(d)
                d += timedelta(days=1)
    on = {date.fromisoformat(s) for a in arrangements.values() for s in a["on"]}
    return frozenset(off), frozenset(on)


_OFF, _ON = _expand(ARRANGEMENTS)


def today_local() -> date:
    return datetime.now(_SHANGHAI_TZ).date()


def is_workday(d: date) -> bool:
    """调休上班的周末算；放假的日子不算；其余周一到周五算。没录入的年份只看周末。"""
    if d in _ON:
        return True
    if d in _OFF:
        return False
    return d.weekday() < 5


def nth_workday(start: date, n: int) -> date:
    """从 start 起数第 n 个工作日，start 本身是工作日就算第 1 个。"""
    d, count = start, 0
    while True:
        if is_workday(d):
            count += 1
            if count >= n:
                return d
        d += timedelta(days=1)


@dataclass(frozen=True)
class Expected:
    start: date            # 公示开始（这天是休息日的话，从下一个工作日数起）
    last_day: date         # 第 10 个工作日
    issue_on: date         # 预计出证：第 10 个工作日的次日，凌晨 1 点左右
    days_left: int         # 离今天几天：0 = 今天，负数 = 过了还在公示中
    missing_years: tuple[int, ...] = ()  # 期间放假安排没录入的年份

    @property
    def approx(self) -> bool:
        return bool(self.missing_years)


def _start_date(ms) -> date | None:
    ms = int_or_none(ms)
    if not ms or ms <= 0:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000, tz=_SHANGHAI_TZ).date()
    except (ValueError, OverflowError, OSError):
        return None


def expected_for(record: dict, today: date | None = None) -> Expected | None:
    """公示中的记录的预计出证日；别的状态、平台没给公示开始时间的，None。"""
    if int_or_none(record.get("dataRegAuditStatus")) != PUBLICITY_STATUS:
        return None
    start = _start_date(record.get("dataRegPublicStartTime"))
    if start is None:
        return None
    last = nth_workday(start, WORKDAYS)
    issue = last + timedelta(days=1)
    today = today or today_local()
    missing = tuple(y for y in range(start.year, last.year + 1) if y not in ARRANGEMENTS)
    return Expected(start=start, last_day=last, issue_on=issue, days_left=(issue - today).days,
                    missing_years=missing)
