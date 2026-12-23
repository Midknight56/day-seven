"""The close sheet: a workbook for finance. It holds full account numbers, so it never leaves this PC."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

from .db import Db
from .models import CREATE, NONE, RowDraft, UPDATE

HEADER = ["Deal type", "Deal id", "Customer", "AWS account", "Usage USD", "Share %", "Last month %", "Change",
          "Status", "Note"]
HOW_TO = [
    "1. Look at the Share % column. It is each customer's part of all the usage, cut to two decimals.",
    "2. You may change only Share % and Note. Every other cell must stay as it is.",
    "3. If you change a share, write why in the Note on the same row.",
    "4. Save the file and import it with: dayseven sheet import <month> <file>.",
    "5. Then run dayseven check <month>. A share set by hand is marked and shown on the approval card.",
    "6. This file holds full AWS account numbers. Keep it on this PC. Do not email it or put it in a repo.",
]
EDITABLE = ("Share %", "Note")


def _change(row: RowDraft) -> str:
    if row.action == NONE:
        return "No change"
    if row.inactivate:
        return "Set inactive"
    return "New" if row.action == CREATE else "Change"


def _expected(row: RowDraft) -> list[str]:
    return [row.entity_type, row.entity_id, row.customer_name, row.customer_account,
            "" if row.usage_usd is None else format(row.usage_usd, "f"), row.percent_text,
            "" if row.prev_percent is None else format(row.prev_percent, "f"), _change(row), row.status, row.manual_note]


def export(db: Db, month: str, path: Path | str) -> Path:
    rows = db.rows(month)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Close"
    ws.append(HEADER)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(_expected(row))
    for line in ws.iter_rows(min_row=2):
        for cell in line:
            cell.number_format = "@"
    for column, width in zip("ABCDEFGHIJ", (14, 14, 38, 16, 14, 10, 14, 14, 12, 40)):
        ws.column_dimensions[column].width = width
    ev = wb.create_sheet("Evidence")
    ev.append(["File", "SHA-256", "Rows"])
    seen: dict[tuple[str, str], int] = {}
    for u in db.usage_rows(month):
        seen[(u["evidence_path"], u["evidence_sha256"])] = seen.get((u["evidence_path"], u["evidence_sha256"]), 0) + 1
    for (file, digest), count in seen.items():
        ev.append([file, digest, count])
    how = wb.create_sheet("How to")
    for line in HOW_TO:
        how.append([line])
    how.column_dimensions["A"].width = 110
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        value = repr(value)
    return str(value).strip()


def import_(db: Db, month: str, path: Path | str) -> list[RowDraft]:
    """Read the sheet back. Only Share % and Note may change. Returns the rows whose share changed."""
    wb = openpyxl.load_workbook(path, data_only=True)
    if "Close" not in wb.sheetnames:
        raise ValueError("The workbook has no Close sheet.")
    ws = wb["Close"]
    if [_text(c.value) for c in ws[1]][:len(HEADER)] != HEADER:
        raise ValueError("Close!A1: the header row was changed.")
    rows = db.rows(month)
    by_key = {r.key: r for r in rows}
    expected_by_pos = [_expected(r) for r in rows]
    seen: set = set()
    changed: list[RowDraft] = []
    for number in range(2, ws.max_row + 1):
        cells = [_text(ws.cell(number, col).value) for col in range(1, len(HEADER) + 1)]
        if not any(cells):
            continue
        key = (cells[0], cells[1], cells[3])
        row = by_key.get(key)
        if row is None:
            pos = expected_by_pos[number - 2] if number - 2 < len(expected_by_pos) else [""] * len(HEADER)
            col = next((c for c in (1, 0, 3) if cells[c] != pos[c]), 1)
            raise ValueError(f"Close!{'ABCDEFGHIJ'[col]}{number}: this deal key is not in the close. Keys cannot change.")
        seen.add(key)
        want = _expected(row)
        for col in (2, 4, 6, 7, 8):
            if cells[col] != want[col]:
                raise ValueError(f"Close!{'ABCDEFGHIJ'[col]}{number} was changed. Only Share % and Note may change.")
        note = cells[9]
        share = cells[5]
        if share != want[5]:
            if share == "":
                raise ValueError(f"Close!F{number}: give a share, or 0.00.")
            try:
                value = Decimal(share)
            except InvalidOperation:
                raise ValueError(f"Close!F{number}: {share!r} is not a number.") from None
            if not value.is_finite():
                raise ValueError(f"Close!F{number}: {share!r} is not a number.")
            if value.as_tuple().exponent >= -2:
                value = value.quantize(Decimal("0.01"))
            if not note:
                raise ValueError(f"Close!J{number}: you changed the share. Write why in the note.")
            row.percent, row.manual = value, True
            changed.append(row)
        row.manual_note = note
    missing = [k for k in by_key if k not in seen]
    if missing:
        raise ValueError(f"The sheet is missing the row for {missing[0][1]}. Rows cannot be removed.")
    db.replace_rows(month, rows)
    return changed
