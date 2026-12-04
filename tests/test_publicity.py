"""src/publicity.py: the day the platform issues the certificate of a record in 公示中.

The rule was read off the platform's own behaviour (2026-12, the laptop
archive): dataRegPublicStartTime is 00:00 of the first day, that day counts
as working day 1, and the certificate comes at about 01:00 the night after
working day 10 — State Council holidays off, 调休 weekends on.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from src import publicity
from web.deps import expect_class, expect_label, expect_note

BJ = timezone(timedelta(hours=8))

# (公示开始, 证书登记日期) of every record that went 公示中 → 登记成功 since the
# platform's current counting began (公示开始 2026-07-28 … 2026-11-19, 119
# records in 46 distinct pairs) — the platform's answers, not ours.
PLATFORM = [
    ("2026-07-28", "2026-08-11"), ("2026-07-29", "2026-08-12"), ("2026-07-31", "2026-08-14"), ("2026-08-03", "2026-08-15"),
    ("2026-08-04", "2026-08-18"), ("2026-08-05", "2026-08-19"), ("2026-08-06", "2026-08-20"), ("2026-08-12", "2026-08-26"),
    ("2026-08-20", "2026-09-03"), ("2026-08-21", "2026-09-04"), ("2026-08-24", "2026-09-05"), ("2026-08-27", "2026-09-10"),
    ("2026-08-28", "2026-09-11"), ("2026-08-31", "2026-09-12"), ("2026-09-08", "2026-09-21"), ("2026-09-09", "2026-09-22"),
    ("2026-09-11", "2026-09-24"), ("2026-09-14", "2026-09-25"), ("2026-09-15", "2026-09-29"), ("2026-09-17", "2026-10-01"),
    ("2026-09-20", "2026-10-10"), ("2026-09-21", "2026-10-11"), ("2026-09-23", "2026-10-14"), ("2026-09-28", "2026-10-16"),
    ("2026-09-29", "2026-10-17"), ("2026-09-30", "2026-10-20"), ("2026-10-15", "2026-10-29"), ("2026-10-16", "2026-10-30"),
    ("2026-10-19", "2026-10-31"), ("2026-10-22", "2026-11-05"), ("2026-10-23", "2026-11-06"), ("2026-10-27", "2026-11-10"),
    ("2026-10-28", "2026-11-11"), ("2026-10-29", "2026-11-12"), ("2026-10-30", "2026-11-13"), ("2026-11-02", "2026-11-14"),
    ("2026-11-03", "2026-11-17"), ("2026-11-05", "2026-11-19"), ("2026-11-06", "2026-11-20"), ("2026-11-10", "2026-11-24"),
    ("2026-11-11", "2026-11-25"), ("2026-11-12", "2026-11-26"), ("2026-11-16", "2026-11-28"), ("2026-11-17", "2026-12-01"),
    ("2026-11-18", "2026-12-02"), ("2026-11-19", "2026-12-03"),
]


def _ms(day: str, hour: int = 0) -> int:
    """00:00 Beijing of `day`, as the platform sends it (epoch milliseconds)."""
    return int(datetime.fromisoformat(day).replace(hour=hour, tzinfo=BJ).timestamp() * 1000)


def _record(start: str | None, status=3, **extra) -> dict:
    r = {"dataRegNo": "DIP-P1", "dataRegAuditStatus": status, **extra}
    if start is not None:
        r["dataRegPublicStartTime"] = _ms(start)
    return r


@pytest.mark.parametrize("start, issued", PLATFORM)
def test_matches_every_certificate_the_platform_issued(start, issued):
    e = publicity.expected_for(_record(start), today=date(2026, 12, 4))
    assert e.issue_on == date.fromisoformat(issued)
    assert not e.approx


@pytest.mark.parametrize("day, works", [
    ("2026-09-20", True),    # 周日，国庆调休上班
    ("2026-10-10", True),    # 周六，国庆调休上班
    ("2026-09-25", False),   # 周五，中秋
    ("2026-10-01", False), ("2026-10-07", False), ("2026-10-08", True),
    ("2026-12-05", False),   # 普通周六
    ("2026-12-07", True),    # 普通周一
    ("2027-01-01", False),   # 周五，元旦
    ("2027-01-31", True),    # 周日，春节调休上班
    ("2027-02-05", False), ("2027-02-12", False), ("2027-02-14", True),
    ("2027-06-09", False),   # 周三，端午
    ("2027-09-15", False),   # 周三，中秋
    ("2027-09-26", True), ("2027-10-09", True),
])
def test_holidays_and_adjusted_workdays(day, works):
    assert publicity.is_workday(date.fromisoformat(day)) is works


def test_arrangements_are_well_formed():
    """Copy mistakes the type system cannot catch: an adjusted workday that is
    not a weekend, a range out of order or in another year."""
    for year, a in publicity.ARRANGEMENTS.items():
        for first, last in a["off"]:
            f, la = date.fromisoformat(first), date.fromisoformat(last)
            assert f.year == la.year == year and f <= la
        for s in a["on"]:
            d = date.fromisoformat(s)
            assert d.year == year and d.weekday() >= 5, s
            assert not any(date.fromisoformat(f) <= d <= date.fromisoformat(la) for f, la in a["off"]), s


def test_the_start_day_counts_as_day_one():
    e = publicity.expected_for(_record("2026-12-03"), today=date(2026, 12, 4))   # 周四
    assert (e.start, e.last_day, e.issue_on) == (date(2026, 12, 3), date(2026, 12, 16), date(2026, 12, 17))
    monday = publicity.expected_for(_record("2026-11-23"), today=date(2026, 12, 4))
    assert (monday.last_day, monday.issue_on) == (date(2026, 12, 4), date(2026, 12, 5))  # 周五过完，周六凌晨


def test_a_start_on_a_rest_day_counts_from_the_next_workday():
    e = publicity.expected_for(_record("2026-11-28"), today=date(2026, 12, 4))   # 周六
    assert (e.last_day, e.issue_on) == (date(2026, 12, 11), date(2026, 12, 12))


def test_a_start_time_later_in_the_day_still_counts_that_day():
    r = _record(None, dataRegPublicStartTime=_ms("2026-12-03", hour=16))
    assert publicity.expected_for(r, today=date(2026, 12, 4)).issue_on == date(2026, 12, 17)


def test_across_new_year_the_next_years_arrangement_applies():
    e = publicity.expected_for(_record("2026-12-21"), today=date(2026, 12, 21))
    # 12-21…12-31 是 9 个工作日，2027-01-01 元旦放假，01-04 是第 10 个
    assert (e.last_day, e.issue_on, e.approx) == (date(2027, 1, 4), date(2027, 1, 5), False)


def test_a_year_without_its_arrangement_is_marked_approximate(monkeypatch):
    only_2026 = {2026: publicity.ARRANGEMENTS[2026]}
    monkeypatch.setattr(publicity, "ARRANGEMENTS", only_2026)
    off, on = publicity._expand(only_2026)
    monkeypatch.setattr(publicity, "_OFF", off)
    monkeypatch.setattr(publicity, "_ON", on)
    e = publicity.expected_for(_record("2026-12-21"), today=date(2026, 12, 21))
    assert (e.last_day, e.issue_on) == (date(2027, 1, 1), date(2027, 1, 2))   # 只扣周末，偏早
    assert e.approx and e.missing_years == (2027,)


def test_only_records_in_publicity_with_a_start_time_get_a_date():
    today = date(2026, 12, 4)
    assert publicity.expected_for(_record("2026-12-03", status=7), today) is None   # 登记成功
    assert publicity.expected_for(_record("2026-12-03", status=4), today) is None   # 异议：暂停
    assert publicity.expected_for(_record("2026-12-03", status="3"), today) is not None  # "3" 和 3 一样
    for raw in (None, 0, -5, "", "abc", 10 ** 20):
        r = {"dataRegAuditStatus": 3, "dataRegPublicStartTime": raw}
        assert publicity.expected_for(r, today) is None, raw
    assert publicity.expected_for({"dataRegAuditStatus": 3}, today) is None


def test_days_left_counts_from_today():
    r = _record("2026-12-03")   # → 2026-12-17
    assert publicity.expected_for(r, today=date(2026, 12, 4)).days_left == 13
    assert publicity.expected_for(r, today=date(2026, 12, 17)).days_left == 0
    assert publicity.expected_for(r, today=date(2026, 12, 19)).days_left == -2


def test_today_defaults_to_beijing_today(monkeypatch):
    monkeypatch.setattr(publicity, "today_local", lambda: date(2026, 12, 15))
    assert publicity.expected_for(_record("2026-12-03")).days_left == 2


def test_labels_and_colours():
    r = _record("2026-12-03")
    ahead = publicity.expected_for(r, today=date(2026, 12, 4))
    assert (expect_label(ahead), expect_class(ahead)) == ("预计 12-17 出证", "pill-info")
    assert "公示 12-03 起算，第 10 个工作日是 12-16" in expect_note(ahead)
    on_the_day = publicity.expected_for(r, today=date(2026, 12, 17))
    assert (expect_label(on_the_day), expect_class(on_the_day)) == ("预计今天出证", "pill-good")
    late = publicity.expected_for(r, today=date(2026, 12, 19))
    assert (expect_label(late), expect_class(late)) == ("预计 12-17 出证 · 已过 2 天", "pill-warn")
    assert "过了预计日还在公示中" in expect_note(late)
    guess = publicity.Expected(start=date(2027, 12, 20), last_day=date(2028, 1, 3), issue_on=date(2028, 1, 4),
                               days_left=10, missing_years=(2028,))
    assert expect_label(guess) == "约 01-04 出证" and "2028 年的放假安排还没录入" in expect_note(guess)
