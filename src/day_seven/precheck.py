"""Checks that run before anything is filed (they read from AWS first), and the verdict we expect from AWS for each row.

Each finding has a code, the row, and a plain sentence. Every finding blocks approval.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pckit import clock

from .models import ACCOUNT, CREATE, Finding, Key, NONE, RowDraft, UPDATE, parse_month, prev_month

PERCENT = re.compile(r"\d{1,3}(\.\d{1,2})?")
HUNDRED = Decimal("100")
CODES = ("CAP", "MONTH_LOCKED", "MONTH_TOO_OLD", "ENTITY_UNKNOWN", "NOT_LAUNCHED", "ACCOUNT_FORMAT", "PERCENT_FORMAT",
         "DUPLICATE_KEY", "REVISION_STALE", "MANUAL_NO_NOTE", "NEEDS_SPLIT")


@dataclass
class Facts:
    month: str
    now: datetime
    known: Callable[[str], bool]      # does this opportunity exist on the service
    existing: list[dict]              # AWS entries for the month (every status)
    latest_revision: str
    revision_at_build: str


def _pct(row: RowDraft) -> str:
    return format(row.percent, "f") if row.percent is not None else ""


def _month_state(month: str, now: datetime) -> str:
    """OPEN, LOCKED or OLD."""
    year, mon = parse_month(month)
    if (year, mon) < parse_month(f"{now.year:04d}-{now.month:02d}") and month != prev_month(f"{now.year:04d}-{now.month:02d}"):
        return "OLD"
    return "OPEN" if clock.is_open(now, year, mon) else "LOCKED"


def _active_total_after(rows: list[RowDraft], existing: list[dict]) -> Decimal:
    keys = {r.key for r in rows}
    total = sum((r.percent for r in rows if r.percent is not None), Decimal("0"))
    for entry in existing:
        if entry.get("Status") == "ACTIVE":
            key = (entry["EntityType"], entry["EntityIdentifier"], entry["CustomerAwsAccountId"])
            if key not in keys:
                total += Decimal(entry["RevenueSharePercent"])
    return total


def run(rows: list[RowDraft], facts: Facts) -> list[Finding]:
    out: list[Finding] = []
    state = _month_state(facts.month, facts.now)
    if state == "OLD":
        out.append(Finding("MONTH_TOO_OLD", f"{facts.month} is older than last month. AWS takes changes for last month only."))
    elif state == "LOCKED":
        out.append(Finding("MONTH_LOCKED", f"{facts.month} is locked. AWS stopped taking changes at the start of day 8."))
    if facts.latest_revision != facts.revision_at_build:
        out.append(Finding("REVISION_STALE", f"The attribution moved from revision {facts.revision_at_build} to "
                                             f"{facts.latest_revision} after the sheet was built. Build it again."))
    seen: set[Key] = set()
    for row in rows:
        who = dict(entity_id=row.entity_id, customer_account=row.customer_account)
        if row.key in seen:
            out.append(Finding("DUPLICATE_KEY", f"{row.entity_id} with account {_mask(row.customer_account)} is in the sheet twice.", **who))
        seen.add(row.key)
        if row.needs_split and row.percent is None:
            out.append(Finding("NEEDS_SPLIT", f"{row.entity_id} shares an AWS account with another deal. Give each deal its share and a note.", **who))
            continue
        if row.manual and not row.manual_note.strip():
            out.append(Finding("MANUAL_NO_NOTE", f"{row.entity_id}: you changed the share by hand. Write why in the note.", **who))
        if not ACCOUNT.fullmatch(row.customer_account):
            out.append(Finding("ACCOUNT_FORMAT", f"{row.entity_id}: the AWS account must have 12 digits.", **who))
        if row.percent is not None and (not PERCENT.fullmatch(_pct(row)) or row.percent > HUNDRED or row.percent < 0):
            out.append(Finding("PERCENT_FORMAT", f"{row.entity_id}: {_pct(row)} is not a share AWS takes. Use 0 to 100 with two decimals at most.", **who))
        if row.inactivate or row.action == NONE:
            continue
        if not facts.known(row.entity_id):
            out.append(Finding("ENTITY_UNKNOWN", f"{row.entity_id} is not on the service.", **who))
        elif row.stage and row.stage != "Launched":
            out.append(Finding("NOT_LAUNCHED", f"{row.entity_id} is {row.stage}. AWS takes a share only for a Launched opportunity.", **who))
    if _active_total_after(rows, facts.existing) > HUNDRED:
        out.append(Finding("CAP", f"The shares for {facts.month} add up to more than 100 percent."))
    return out


def _mask(account: str) -> str:
    return account[:4] + "\u2022\u2022\u2022\u2022" + account[-4:] if ACCOUNT.fullmatch(account) else account


def task_order(rows: list[RowDraft]) -> list[RowDraft]:
    """The order rows go to AWS: set INACTIVE first (frees share), then updates, then creates."""
    def rank(r: RowDraft) -> int:
        return 0 if r.inactivate else (1 if r.action == UPDATE else 2)
    return sorted([r for r in rows if r.action in (CREATE, UPDATE)], key=lambda r: (rank(r), r.entity_id, r.customer_account))


def predict(rows: list[RowDraft], facts: Facts) -> dict[Key, str]:
    """The verdict we expect from AWS for each row we would send: OK, an AWS error code, or NOT_SENT when the
    client refuses the row before it is sent. Same order as the service: not found, not launched, locked, cap."""
    state = {(e["EntityType"], e["EntityIdentifier"], e["CustomerAwsAccountId"]): dict(e)
             for e in facts.existing}
    by_id = {e["RevenueAttributionAllocationId"]: e for e in state.values()}
    month_state = _month_state(facts.month, facts.now)
    verdicts: dict[Key, str] = {}
    for row in task_order(rows):
        text = _pct(row)
        # the service definition fixes the account at exactly 12 characters: the client refuses any other length
        if (not PERCENT.fullmatch(text) or len(row.customer_account) != 12
                or (row.action == UPDATE and not row.allocation_id)):
            verdicts[row.key] = "NOT_SENT"
            continue
        target = None
        if row.action == UPDATE:
            target = by_id.get(row.allocation_id)
            if target is None:
                verdicts[row.key] = "RESOURCE_NOT_FOUND"
                continue
        else:
            if not facts.known(row.entity_id):
                verdicts[row.key] = "RESOURCE_NOT_FOUND"
                continue
            if row.stage and row.stage != "Launched":
                verdicts[row.key] = "INVALID_VALUE"
                continue
        if not ACCOUNT.fullmatch(row.customer_account):
            verdicts[row.key] = "INVALID_VALUE"
            continue
        if month_state != "OPEN":
            verdicts[row.key] = "IMMUTABLE_ALLOCATION"
            continue
        others = sum((Decimal(e["RevenueSharePercent"]) for e in state.values()
                      if e.get("Status") == "ACTIVE" and e is not target), Decimal("0"))
        if others + Decimal(text) > HUNDRED:
            verdicts[row.key] = "ALLOCATION_CAP_EXCEEDED"
            continue
        verdicts[row.key] = "OK"
        status = "INACTIVE" if row.inactivate else "ACTIVE"
        if target is not None:
            target.update(RevenueSharePercent=text, Status=status)
        else:
            state[row.key] = {"EntityType": row.entity_type, "EntityIdentifier": row.entity_id,
                              "CustomerAwsAccountId": row.customer_account, "RevenueSharePercent": text,
                              "Status": status, "RevenueAttributionAllocationId": f"new-{len(state)}"}
    return verdicts
