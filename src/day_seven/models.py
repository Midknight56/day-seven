"""Plain data shapes and the month helpers. Money and percents are Decimal. No floats."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
ACCOUNT = re.compile(r"\d{12}")
OVERHEAD = "OVERHEAD"
OPPORTUNITY = "OPPORTUNITY"

OPEN, SHEET_BUILT, CHECKED, AWAITING, APPROVED = "open", "sheet_built", "checked", "awaiting_approval", "approved"
FILING, NEEDS_REPAIR, FILED, SEALED, MISSED = "filing", "needs_repair", "filed", "sealed", "missed"
STATES = (OPEN, SHEET_BUILT, CHECKED, AWAITING, APPROVED, FILING, NEEDS_REPAIR, FILED, SEALED, MISSED)
DONE_STATES = (FILED, SEALED, MISSED)

CREATE, UPDATE, NONE = "CREATE", "UPDATE", "NONE"
Key = tuple[str, str, str]  # entity type, entity id, customer account


def parse_month(month: str) -> tuple[int, int]:
    found = MONTH.fullmatch(month or "")
    if not found:
        raise ValueError(f"A month looks like 2026-12, got {month!r}")
    return int(found.group(1)), int(found.group(2))


def prev_month(month: str) -> str:
    year, mon = parse_month(month)
    return f"{year - 1:04d}-12" if mon == 1 else f"{year:04d}-{mon - 1:02d}"


def next_month(month: str) -> str:
    year, mon = parse_month(month)
    return f"{year + 1:04d}-01" if mon == 12 else f"{year:04d}-{mon + 1:02d}"


def money(value: str | int | Decimal) -> Decimal:
    return Decimal(str(value))


@dataclass
class Deal:
    entity_type: str
    entity_id: str
    customer_name: str
    customer_account: str
    stage: str


@dataclass
class UsageLine:
    month: str
    customer_account: str
    customer_name: str
    amount_usd: Decimal


@dataclass
class RowDraft:
    month: str
    entity_type: str
    entity_id: str
    customer_account: str
    customer_name: str = ""
    usage_usd: Decimal | None = None
    percent: Decimal | None = None
    prev_percent: Decimal | None = None
    manual: bool = False
    manual_note: str = ""
    action: str = NONE
    allocation_id: str = ""
    status: str = "pending"
    error_code: str = ""
    error_message: str = ""
    stage: str = ""
    needs_split: bool = False
    inactivate: bool = False  # an entry on AWS that the sheet drops

    @property
    def key(self) -> Key:
        return (self.entity_type, self.entity_id, self.customer_account)

    @property
    def percent_text(self) -> str:
        return "" if self.percent is None else format(self.percent, "f")


@dataclass
class Finding:
    code: str
    message: str
    entity_id: str = ""
    customer_account: str = ""
    blocking: bool = True


@dataclass
class Match:
    rows: list[RowDraft] = field(default_factory=list)
    no_deal: list[UsageLine] = field(default_factory=list)   # usage with no deal
    no_usage: list[Deal] = field(default_factory=list)       # deal with no usage
    overhead: Decimal = Decimal("0")
    total: Decimal = Decimal("0")                           # all usage: customers, overhead, unmatched
