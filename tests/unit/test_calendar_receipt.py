import re
from datetime import datetime, timezone

import pytest

from day_seven import calendar_file, close, demo, filing, receipts, usage

DEC = "2026-12"


def test_ics_three_events_each_month_in_utc(tmp_path):
    path = tmp_path / "day-seven.ics"
    calendar_file.write_ics(path, months=12, start="2026-12")
    text = path.read_bytes().decode("utf-8")
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.rstrip().endswith("END:VCALENDAR")
    events = text.split("BEGIN:VEVENT\r\n")[1:]
    assert len(events) == 36
    starts = re.findall(r"DTSTART:(\d{8}T\d{6}Z)", text)
    assert len(starts) == 36 and all(s.endswith("Z") for s in starts)
    dec = [e for e in events if "DTSTART:202612" in e]
    assert len(dec) == 3
    days = sorted(re.search(r"DTSTART:\d{6}(\d{2})T(\d{6})Z", e).groups() for e in dec)
    assert days == [("01", "090000"), ("05", "090000"), ("07", "230000")]
    assert "SUMMARY:AWS locks last month in 1 hour" in text
    assert "SUMMARY:Build the close sheet" in text and "SUMMARY:Approve the close" in text


def test_ics_uids_are_unique_and_lines_are_short(tmp_path):
    path = tmp_path / "x.ics"
    calendar_file.write_ics(path, months=3, start="2027-01")
    text = path.read_bytes().decode("utf-8")
    uids = re.findall(r"UID:(.+)\r\n", text)
    assert len(uids) == len(set(uids)) == 9
    assert all(len(line) <= 75 for line in text.split("\r\n"))


@pytest.fixture
def filed(world, now):
    world.now = now
    now.t = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    close.check(world, DEC); close.send(world, DEC); close.approve(world, DEC, "Pat Owner", DEC)
    filing.file(world, DEC)
    return world


def test_receipt_masks_accounts(filed):
    data = receipts.receipt(filed.db, DEC)
    blob = repr(data) + receipts.render_text(data)
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", blob)
    assert "1234\u2022\u2022\u2022\u20229012" in blob


def test_receipt_states_margin_before_lock(filed):
    data = receipts.receipt(filed.db, DEC)
    assert data["margin_hours"] == 132
    assert "Filed 132 hours before the lock" in receipts.render_text(data)


def test_receipt_has_the_facts_a_reviewer_needs(filed):
    data = receipts.receipt(filed.db, DEC)
    assert data["month"] == DEC and data["attribution_id"] == filed.attribution_id
    assert data["approver"] == "Pat Owner" and data["approved_utc"]
    assert int(data["revision_after"]) > int(data["revision_before"])
    assert len(data["rows"]) == 5 and all(r["verdict"] == "filed" for r in data["rows"])
    assert data["task_ids"] and data["evidence"][0]["sha256"]
    assert data["lock_utc"].startswith("2027-01-08T00:00:00")


def test_receipt_for_an_unfiled_month_says_so(world):
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    data = receipts.receipt(world.db, DEC)
    assert data["margin_hours"] is None and data["state"] == "sheet_built"
    assert "not filed" in receipts.render_text(data).lower()
