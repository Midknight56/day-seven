from decimal import Decimal

import openpyxl
import pytest

from day_seven import close, demo, sheet, usage


def built(world, month="2026-12"):
    close.build(world, month, usage.TenantCsv(demo.DEMO_DIR / f"usage-{month}.csv"))
    return world


def test_sheet_exports_three_sheets_with_full_accounts(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Close", "Evidence", "How to"]
    close_ws = wb["Close"]
    header = [c.value for c in close_ws[1]]
    assert header == ["Deal type", "Deal id", "Customer", "AWS account", "Usage USD", "Share %", "Last month %",
                      "Change", "Status", "Note"]
    accounts = {close_ws.cell(r, 4).value for r in range(2, close_ws.max_row + 1)}
    assert demo.CUSTOMERS[0][1] in accounts  # full number, not masked
    assert wb["Evidence"].max_row >= 2
    assert wb["How to"].max_row == 6


def test_sheet_round_trip(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)
    before = {r.key: r.percent for r in world.db.rows("2026-12")}
    changed = sheet.import_(world.db, "2026-12", path)
    assert changed == []
    assert {r.key: r.percent for r in world.db.rows("2026-12")} == before
    assert not any(r.manual for r in world.db.rows("2026-12"))


def edit(path, fn):
    wb = openpyxl.load_workbook(path)
    fn(wb["Close"])
    wb.save(path)


def test_sheet_refuses_changed_key(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)
    edit(path, lambda ws: ws.cell(2, 2).__setattr__("value", "O999"))
    with pytest.raises(ValueError, match="Close!B2"):
        sheet.import_(world.db, "2026-12", path)


def test_sheet_refuses_changed_usage_or_customer(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)
    edit(path, lambda ws: ws.cell(3, 5).__setattr__("value", "1.00"))
    with pytest.raises(ValueError, match="Close!E3"):
        sheet.import_(world.db, "2026-12", path)


def test_sheet_manual_needs_note(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)
    edit(path, lambda ws: ws.cell(2, 6).__setattr__("value", "10.00"))
    with pytest.raises(ValueError, match="Close!J2"):
        sheet.import_(world.db, "2026-12", path)


def test_sheet_manual_change_with_note_sets_manual(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)

    def fn(ws):
        ws.cell(2, 6).value = "10.00"
        ws.cell(2, 10).value = "Agreed with the customer"
    edit(path, fn)
    changed = sheet.import_(world.db, "2026-12", path)
    assert len(changed) == 1
    row = changed[0]
    assert row.manual and row.percent == Decimal("10.00") and row.manual_note == "Agreed with the customer"
    assert [r for r in world.db.rows("2026-12") if r.manual][0].percent == Decimal("10.00")


def test_sheet_refuses_a_percent_that_is_not_a_number(world, tmp_path):
    built(world)
    path = tmp_path / "close.xlsx"
    sheet.export(world.db, "2026-12", path)

    def fn(ws):
        ws.cell(2, 6).value = "lots"
        ws.cell(2, 10).value = "note"
    edit(path, fn)
    with pytest.raises(ValueError, match="Close!F2"):
        sheet.import_(world.db, "2026-12", path)
