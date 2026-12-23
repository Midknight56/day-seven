"""Compare the sheet with what AWS already holds for the month."""
from __future__ import annotations

from decimal import Decimal

from .models import CREATE, NONE, OPPORTUNITY, RowDraft, UPDATE

ZERO = Decimal("0.00")


def _key(entry: dict) -> tuple[str, str, str]:
    return (entry["EntityType"], entry["EntityIdentifier"], entry["CustomerAwsAccountId"])


def foreign(existing: list[dict]) -> list[dict]:
    """ACTIVE entries that are not opportunities (Marketplace offers). They count toward the 100 percent cap."""
    return [e for e in existing if e["EntityType"] != OPPORTUNITY and e.get("Status") == "ACTIVE"]


def apply(rows: list[RowDraft], existing: list[dict], prev_entries: list[dict]) -> list[RowDraft]:
    """Set the action, the AWS allocation id and last month's percent on each row.
    ACTIVE opportunity entries that the sheet does not hold become rows that set them INACTIVE."""
    mine = [e for e in existing if e["EntityType"] == OPPORTUNITY]
    # an ACTIVE entry wins over an INACTIVE one of the same key
    by_key: dict[tuple, dict] = {}
    for entry in sorted(mine, key=lambda e: e.get("Status") != "ACTIVE", reverse=True):
        by_key.setdefault(_key(entry), entry)
    prev = {_key(e): e for e in prev_entries if e["EntityType"] == OPPORTUNITY and e.get("Status") == "ACTIVE"}
    seen = set()
    for row in rows:
        seen.add(row.key)
        entry = by_key.get(row.key)
        previous = prev.get(row.key)
        row.prev_percent = Decimal(previous["RevenueSharePercent"]) if previous else None
        row.allocation_id = entry["RevenueAttributionAllocationId"] if entry else ""
        row.inactivate = False
        wanted = row.percent
        if wanted is None:
            row.action = NONE
        elif wanted == 0:
            on_aws = entry is not None and entry.get("Status") == "ACTIVE"
            row.action, row.inactivate = (UPDATE, True) if on_aws else (NONE, False)
        elif entry is None:
            row.action = CREATE
        elif entry.get("Status") != "ACTIVE":
            row.action = UPDATE
        elif Decimal(entry["RevenueSharePercent"]) == wanted:
            row.action = NONE
        else:
            row.action = UPDATE
    out = list(rows)
    for key, entry in by_key.items():
        if key in seen or entry.get("Status") != "ACTIVE":
            continue
        out.append(RowDraft(month=rows[0].month if rows else entry["EffectiveFrom"][:7], entity_type=key[0],
                            entity_id=key[1], customer_account=key[2], usage_usd=ZERO, percent=ZERO,
                            prev_percent=Decimal(prev[key]["RevenueSharePercent"]) if key in prev else None,
                            action=UPDATE, allocation_id=entry["RevenueAttributionAllocationId"], inactivate=True))
    return out
