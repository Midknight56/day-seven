"""Usage sources. TenantCsv is the one that works today. The bill download and Cost Explorer are seams."""
from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .db import Db
from .models import ACCOUNT, MONTH, OVERHEAD, UsageLine

HEADER = ["month", "customer_aws_account_id", "customer_name", "amount_usd"]


def open_source(path: Path | str, overhead_accounts: tuple[str, ...] = ()):
    """The usage source for a file, with its layout read from the first line, as a person would: a Cost Explorer export starts with
    "Linked account", a Day Seven file starts with its own header."""
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        first = handle.readline().strip()
    if first.startswith("Linked account"):
        return CostExplorerCsv(path, overhead_accounts=overhead_accounts)
    if first.replace(" ", "").lower().startswith(",".join(HEADER[:3])):
        return TenantCsv(path)
    raise ValueError(f"The first line of {Path(path).name} is not a layout Day Seven reads. It starts a Cost Explorer export with 'Linked account' "
                     f"or a Day Seven file with '{','.join(HEADER)}'.")


class TenantCsv:
    """Your own per customer usage. Header: month,customer_aws_account_id,customer_name,amount_usd."""

    name = "TenantCsv"

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def rows(self) -> list[UsageLine]:
        with self.path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if [h.strip() for h in header or []] != HEADER:
                raise ValueError(f"The header must be exactly {','.join(HEADER)}")
            sums: dict[tuple[str, str], UsageLine] = {}
            for number, row in enumerate(reader, start=2):
                if not any(cell.strip() for cell in row):
                    continue
                if len(row) != 4:
                    raise ValueError(f"line {number}: expected 4 columns, got {len(row)}")
                month, account, name, amount = (cell.strip() for cell in row)
                if not MONTH.fullmatch(month):
                    raise ValueError(f"line {number}: month {month!r} is not like 2026-12")
                if account != OVERHEAD and not ACCOUNT.fullmatch(account):
                    raise ValueError(f"line {number}: account {account!r} must be 12 digits or {OVERHEAD}")
                try:
                    value = Decimal(amount)
                except InvalidOperation:
                    raise ValueError(f"line {number}: amount {amount!r} is not a number") from None
                if not value.is_finite() or value < 0:
                    raise ValueError(f"line {number}: amount {amount!r} must be zero or more")
                key = (month, account)
                if key in sums:
                    sums[key].amount_usd += value
                else:
                    sums[key] = UsageLine(month, account, name, value)
            return list(sums.values())


class CostExplorerCsv:
    """The free Cost Explorer page's "Download as CSV", grouped by linked account, monthly.

    Shape (read from a real export): a byte order mark; row 1 "Linked account" then one 12 digit account id for
    each column and an empty last cell; row 2 "Linked account name" with names ending in " ($)" and a last cell
    "Total costs ($)"; row 3 "Linked account total"; then one row for each month dated YYYY-MM-01 with one
    amount for each account. An empty cell means no cost. Amounts can be tiny negatives or in exponent form.

    A zero or negative amount for an account in a month files no row: a credit is not usage, and a share of
    nothing is not a share. Accounts in `overhead_accounts` (for example our own) count as OVERHEAD.
    """

    name = "CostExplorerCsv"

    def __init__(self, path: Path | str, overhead_accounts: tuple[str, ...] = ()):
        self.path = Path(path)
        self.overhead = set(overhead_accounts)

    def rows(self) -> list[UsageLine]:
        with self.path.open(newline="", encoding="utf-8-sig") as handle:
            table = list(csv.reader(handle))
        if len(table) < 4 or not table[0] or table[0][0].strip() != "Linked account":
            raise ValueError("line 1: this is not a Cost Explorer export by linked account (row 1 must start with 'Linked account').")
        accounts = [c.strip() for c in table[0][1:]]
        while accounts and accounts[-1] == "":
            accounts.pop()
        for index, account in enumerate(accounts):
            if not ACCOUNT.fullmatch(account):
                raise ValueError(f"line 1: column {index + 2} holds {account!r}, not a 12 digit account.")
        if not table[1] or table[1][0].strip() != "Linked account name":
            raise ValueError("line 2: row 2 must start with 'Linked account name'.")
        names = [(c.strip()[:-4].strip() if c.strip().endswith(" ($)") else c.strip()) for c in table[1][1:len(accounts) + 1]]
        out: dict[tuple[str, str], UsageLine] = {}
        for number, row in enumerate(table[2:], start=3):
            if not row or not row[0].strip() or row[0].strip() == "Linked account total":
                continue
            found = re.fullmatch(r"(\d{4}-\d{2})-01", row[0].strip())
            if not found:
                raise ValueError(f"line {number}: {row[0]!r} is not a month date like 2026-09-01.")
            month = found.group(1)
            for index, account in enumerate(accounts):
                cell = row[index + 1].strip() if index + 1 < len(row) else ""
                if cell == "":
                    continue
                try:
                    value = Decimal(cell)
                except InvalidOperation:
                    raise ValueError(f"line {number}: amount {cell!r} is not a number.") from None
                if not value.is_finite():
                    raise ValueError(f"line {number}: amount {cell!r} is not a number.")
                if value <= 0:
                    continue
                target = OVERHEAD if account in self.overhead else account
                key = (month, target)
                if key in out:
                    out[key].amount_usd += value
                else:
                    out[key] = UsageLine(month, target, "Shared use" if target == OVERHEAD else names[index], value)
        return list(out.values())


class CostExplorer:
    """Reads cost from the Cost Explorer API. OFF: every call costs money."""

    name = "CostExplorer"

    def __init__(self, allow_paid_calls: bool = False):
        self.allow_paid_calls = allow_paid_calls

    def rows(self, month: str) -> list[UsageLine]:
        if not self.allow_paid_calls:
            raise PermissionError("Cost Explorer costs US$0.01 for each call. Pass --allow-paid-calls to use it.")
        raise NotImplementedError("Cost Explorer is not wired in. Export the cost file from the console instead.")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ingest(db: Db, source, month: str) -> list[UsageLine]:
    """Store the rows of one month with the SHA-256 of the file they came from."""
    lines = [line for line in source.rows() if line.month == month]
    if not lines:
        raise ValueError(f"The usage source holds no rows for {month}.")
    path = getattr(source, "path", None)
    digest = sha256_of(path) if path else ""
    db.replace_usage(month, lines, source.name, str(path) if path else "", digest)
    return lines
