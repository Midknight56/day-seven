"""Deals: the Launched and Committed opportunities, joined to the month's usage by customer account."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from pckit import selling

from .context import Context
from .db import Db
from .models import Deal, Match, OPPORTUNITY, OVERHEAD, RowDraft, UsageLine


def refresh(ctx: Context) -> list[Deal]:
    """Read every Launched and Committed opportunity from the service and store it."""
    found: list[Deal] = []
    for summary in selling.list_opportunities(ctx.settings, stages=["Launched", "Committed"], client=ctx.selling):
        record = selling.get_opportunity(ctx.settings, summary["Id"], client=ctx.selling)
        account = ((record.get("Customer") or {}).get("Account") or {})
        found.append(Deal(entity_type=OPPORTUNITY, entity_id=record["Id"], customer_name=account.get("CompanyName", ""),
                          customer_account=str(account.get("AwsAccountId", "") or ""),
                          stage=(record.get("LifeCycle") or {}).get("Stage", "")))
    ctx.db.replace_deals(found)
    return found


def match(db: Db, month: str) -> Match:
    """Join the stored usage of `month` to the stored deals."""
    lines = [UsageLine(month, r["customer_account"], r["customer_name"], Decimal(r["amount_usd"]))
             for r in db.usage_rows(month)]
    by_account: dict[str, list[Deal]] = defaultdict(list)
    for deal in db.deals():
        by_account[deal.customer_account].append(deal)
    out = Match()
    used_accounts: set[str] = set()
    for line in lines:
        out.total += line.amount_usd
        if line.customer_account == OVERHEAD:
            out.overhead += line.amount_usd
            continue
        candidates = by_account.get(line.customer_account, [])
        if not candidates:
            out.no_deal.append(line)
            continue
        used_accounts.add(line.customer_account)
        for deal in candidates:
            out.rows.append(RowDraft(month=month, entity_type=deal.entity_type, entity_id=deal.entity_id,
                                     customer_account=deal.customer_account, customer_name=deal.customer_name,
                                     usage_usd=line.amount_usd, stage=deal.stage, needs_split=len(candidates) > 1))
    for account, deal_list in by_account.items():
        if account not in used_accounts:
            out.no_usage.extend(deal_list)
    return out
