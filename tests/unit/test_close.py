from datetime import datetime, timezone
from decimal import Decimal

import pytest

from day_seven import close, demo, deals, revenue_ops, usage
from day_seven.models import (APPROVED, AWAITING, CHECKED, FILED, MISSED, SEALED, SHEET_BUILT, CREATE)

DEC = "2026-12"


def src(month=DEC):
    return usage.TenantCsv(demo.DEMO_DIR / f"usage-{month}.csv")


def at(world, y, mo, d, h=12, mi=0, s=0):
    world.now.t = datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc)


@pytest.fixture
def world(world, now):
    world.now = now
    return world


def test_close_happy_path_states(world):
    assert close.build(world, DEC, src())["state"] == SHEET_BUILT
    rows = world.db.rows(DEC)
    assert len(rows) == 5 and all(r.action == CREATE for r in rows)
    assert sum(r.percent for r in rows) <= Decimal("100.00")
    assert close.check(world, DEC) == []
    assert world.db.get_close(DEC)["state"] == CHECKED
    close.send(world, DEC)
    assert world.db.get_close(DEC)["state"] == AWAITING
    close.approve(world, DEC, "Pat Owner", DEC)
    state = world.db.get_close(DEC)
    assert state["state"] == APPROVED and state["approved_by"] == "Pat Owner" and state["approved_utc"]


def test_build_stores_revision_and_total(world):
    close.build(world, DEC, src())
    row = world.db.get_close(DEC)
    assert row["total_usage_usd"] == "30002.00"
    assert row["revision_at_build"] == revenue_ops.latest_revision(world)


def test_build_percents_match_the_method(world):
    close.build(world, DEC, src())
    by = {r.customer_name: r.percent for r in world.db.rows(DEC)}
    # Worked by hand with exact fractions: the cut values are 42.79, 27.06, 14.63, 7.36, 3.20 (sum 95.04).
    # The whole is 95.06, so two cents go to the two largest leftovers: Harbour Loom (.898) and Tidewater (.867).
    assert [by[n] for n, _ in demo.CUSTOMERS] == [Decimal(x) for x in ("42.80", "27.06", "14.63", "7.37", "3.20")]
    assert sum(by.values()) == Decimal("95.06")


def test_approve_needs_typed_month(world):
    close.build(world, DEC, src()); close.check(world, DEC); close.send(world, DEC)
    with pytest.raises(ValueError, match="type the month"):
        close.approve(world, DEC, "Pat", "2027-01")
    assert world.db.get_close(DEC)["state"] == AWAITING


def test_approve_needs_a_name(world):
    close.build(world, DEC, src()); close.check(world, DEC); close.send(world, DEC)
    for who in ("", "   "):
        with pytest.raises(ValueError, match="name"):
            close.approve(world, DEC, who, DEC)


def test_approve_only_from_awaiting(world):
    close.build(world, DEC, src())
    with pytest.raises(close.StateError):
        close.approve(world, DEC, "Pat", DEC)


def test_send_needs_a_checked_close(world):
    close.build(world, DEC, src())
    with pytest.raises(close.StateError):
        close.send(world, DEC)


def test_blocking_finding_keeps_the_close_unchecked(world, tmp_path):
    from day_seven import sheet
    import openpyxl
    close.build(world, DEC, src())
    path = tmp_path / "c.xlsx"
    sheet.export(world.db, DEC, path)
    wb = openpyxl.load_workbook(path); ws = wb["Close"]
    ws.cell(2, 6).value = "99.00"; ws.cell(2, 10).value = "test"
    wb.save(path)
    close.import_sheet(world, DEC, path)
    found = close.check(world, DEC)
    assert "CAP" in {f.code for f in found}
    assert world.db.get_close(DEC)["state"] == SHEET_BUILT
    with pytest.raises(close.StateError):
        close.send(world, DEC)


def test_send_back_returns_to_sheet_built_with_the_note(world):
    close.build(world, DEC, src()); close.check(world, DEC); close.send(world, DEC)
    close.send_back(world, DEC, "Pat", "Northgate looks low")
    row = world.db.get_close(DEC)
    assert row["state"] == SHEET_BUILT and "Northgate looks low" in row["note"]


def test_rebuild_after_aws_moved_the_revision_is_clean(world):
    close.build(world, DEC, src()); close.check(world, DEC)
    # someone else files an entry, the revision moves
    from pckit import revenue
    revenue.start_allocations(world.settings, world.attribution_id, revenue_ops.latest_revision(world), [
        {"Action": "CREATE", "EntityType": "OPPORTUNITY", "EntityIdentifier": world.db.deals()[0].entity_id,
         "CustomerAwsAccountId": world.db.deals()[0].customer_account, "RevenueSharePercent": "1.00",
         "EffectiveFrom": "2026-12-01", "EffectiveUntil": "2026-12-31"}], "other", client=world.revenue)
    revenue.wait_task(world.settings, world.attribution_id, client=world.revenue)
    assert "REVISION_STALE" in {f.code for f in close.check(world, DEC)}
    close.build(world, DEC, src())
    assert close.check(world, DEC) == []


# ---- tick
def test_tick_marks_missed_after_lock(world):
    at(world, 2027, 1, 2)
    close.build(world, DEC, src())
    at(world, 2027, 1, 7, 23, 59, 59)
    assert close.tick(world).actions == []
    at(world, 2027, 1, 8, 0, 0, 0)
    result = close.tick(world)
    assert world.db.get_close(DEC)["state"] == MISSED
    assert any("missed" in a.lower() for a in result.actions)


def test_tick_seals_filed_close(world):
    from day_seven import filing
    at(world, 2027, 1, 2)
    close.build(world, DEC, src()); close.check(world, DEC); close.send(world, DEC); close.approve(world, DEC, "Pat", DEC)
    filing.file(world, DEC)
    assert world.db.get_close(DEC)["state"] == FILED
    at(world, 2027, 1, 7, 23)
    close.tick(world)
    assert world.db.get_close(DEC)["state"] == FILED
    at(world, 2027, 1, 8)
    close.tick(world)
    assert world.db.get_close(DEC)["state"] == SEALED


def test_tick_is_safe_to_repeat(world):
    at(world, 2027, 1, 2)
    close.build(world, DEC, src())
    at(world, 2027, 1, 9)
    first = close.tick(world)
    snapshot = (world.db.closes(), [r.status for r in world.db.rows(DEC)])
    for _ in range(3):
        again = close.tick(world)
        assert again.actions == []
    assert (world.db.closes(), [r.status for r in world.db.rows(DEC)]) == snapshot
    assert first.actions


def test_tick_alarms_on_days_5_6_7(world):
    at(world, 2027, 1, 2)
    close.build(world, DEC, src())
    for day, expect in ((1, False), (4, False), (5, True), (6, True), (7, True)):
        at(world, 2027, 1, day, 9)
        got = close.tick(world).alarms
        assert bool(got) is expect, day
    at(world, 2027, 1, 7, 9)
    assert "2026-12" in close.tick(world).alarms[0].message
    at(world, 2027, 1, 7, 23)
    assert "1 hour" in close.tick(world).alarms[0].message or "hour" in close.tick(world).alarms[0].message


def test_tick_alarm_stops_once_filed(world):
    from day_seven import filing
    at(world, 2027, 1, 2)
    close.build(world, DEC, src()); close.check(world, DEC); close.send(world, DEC); close.approve(world, DEC, "Pat", DEC)
    filing.file(world, DEC)
    at(world, 2027, 1, 6, 9)
    assert close.tick(world).alarms == []


def test_tick_builds_last_month_when_a_file_is_in_the_inbox(world):
    at(world, 2027, 1, 1, 6)
    world.inbox_dir.mkdir(parents=True)
    (world.inbox_dir / "usage-2026-12.csv").write_bytes((demo.DEMO_DIR / "usage-2026-12.csv").read_bytes())
    result = close.tick(world)
    assert world.db.get_close(DEC)["state"] == SHEET_BUILT
    assert any("built" in a.lower() for a in result.actions)
    assert close.tick(world).actions == []  # a second tick does not build again
