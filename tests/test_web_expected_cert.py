"""预计出证日 on the console: the records table, the detail drawer and the CSV."""

import csv
import io
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from src import publicity
from tests.conftest import ADMIN, GROUP_B_USER

BJ = timezone(timedelta(hours=8))


def _ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=BJ).timestamp() * 1000)


@pytest.fixture
def publicity_records(fake_accounts, isolated_snapshots, monkeypatch):
    monkeypatch.setattr(publicity, "today_local", lambda: date(2026, 12, 4))
    isolated_snapshots.write("甲 公司", [
        {"dataRegNo": "P-AHEAD", "dataRegName": "还在公示", "dataRegAuditStatus": 3,
         "dataRegApplyTime": _ms("2026-09-13"), "dataRegPublicStartTime": _ms("2026-12-03")},   # → 12-17
        {"dataRegNo": "P-TODAY", "dataRegName": "今天出证", "dataRegAuditStatus": 3,
         "dataRegApplyTime": _ms("2026-09-12"), "dataRegPublicStartTime": _ms("2026-11-20")},   # → 12-04
        {"dataRegNo": "P-LATE", "dataRegName": "过了还在公示", "dataRegAuditStatus": 3,
         "dataRegApplyTime": _ms("2026-09-11"), "dataRegPublicStartTime": _ms("2026-11-16")},   # → 11-28
        {"dataRegNo": "P-DONE", "dataRegName": "已登记", "dataRegAuditStatus": 7,
         "dataRegApplyTime": _ms("2026-09-10"), "dataRegPublicStartTime": _ms("2026-11-02")},
        {"dataRegNo": "P-NOSTART", "dataRegName": "没给开始时间", "dataRegAuditStatus": 3,
         "dataRegApplyTime": _ms("2026-09-09")},
    ])
    isolated_snapshots.write("丙公司", [
        {"dataRegNo": "P-B", "dataRegName": "丙的公示", "dataRegAuditStatus": 3,
         "dataRegApplyTime": _ms("2026-09-08"), "dataRegPublicStartTime": _ms("2026-12-01")},
    ])


def _row(html: str, reg_no: str) -> str:
    start = html.index(f'value="{reg_no}"')
    return html[start:html.index("</tr>", start)]


def test_records_table_tags_each_record_in_publicity(publicity_records, web_client, login_as):
    html = login_as(web_client, *ADMIN).get("/records?account=ua1").text
    ahead = _row(html, "P-AHEAD")
    assert 'pill pill-xs pill-info"' in ahead and ">预计 12-17 出证<" in ahead
    assert "公示 12-03 起算，第 10 个工作日是 12-16" in ahead          # the title says how
    assert ">预计今天出证<" in _row(html, "P-TODAY") and "pill-good" in _row(html, "P-TODAY")
    late = _row(html, "P-LATE")
    assert ">预计 11-28 出证 · 已过 6 天<" in late and "pill-warn" in late
    assert "出证" not in _row(html, "P-DONE") and "出证" not in _row(html, "P-NOSTART")


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html))


def test_drawer_explains_the_count(publicity_records, web_client, login_as):
    html = login_as(web_client, *ADMIN).get("/partials/record?account=ua1&reg_no=P-AHEAD").text
    assert ">预计 12-17 出证<" in html                                  # next to the status pill
    text = _text(html)
    assert "公示从 2026-12-03（周四）算起，第 10 个工作日是 2026-12-16（周三）。" in text
    assert "平台在 2026-12-17（周四）凌晨 1 点左右出证" in text
    assert "<b><span class=\"nowrap\">2026-12-17（周四）</span>凌晨 1 点左右</b>" in html   # the date never wraps
    assert "已经过了预计出证日" not in text and "还没录入" not in text

    late = _text(login_as(web_client, *ADMIN).get("/partials/record?account=ua1&reg_no=P-LATE").text)
    assert "已经过了预计出证日 6 天，还是公示中" in late

    done = login_as(web_client, *ADMIN).get("/partials/record?account=ua1&reg_no=P-DONE").text
    assert "公示从" not in done and "出证" not in done


def test_csv_has_the_expected_date(publicity_records, web_client, login_as):
    text = login_as(web_client, *ADMIN).get("/records.csv?account=ua1").text
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    col = rows[0].index("预计出证")
    assert rows[0][col + 1] == "附件数"
    assert {r[2]: r[col] for r in rows[1:]} == {
        "P-AHEAD": "2026-12-17", "P-TODAY": "2026-12-04", "P-LATE": "2026-11-28",
        "P-DONE": "", "P-NOSTART": "",
    }


def test_other_groups_records_stay_hidden(publicity_records, web_client, login_as):
    html = login_as(web_client, *GROUP_B_USER).get("/records").text
    assert "P-AHEAD" not in html and ">预计 12-15 出证<" in _row(html, "P-B")   # 12-01 周二 → 12-15
