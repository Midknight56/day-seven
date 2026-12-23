from decimal import Decimal

from day_seven import diff
from day_seven.models import RowDraft, CREATE, UPDATE, NONE

ACC = "123456789012"


def row(entity, pct, acc=ACC):
    return RowDraft(month="2026-12", entity_type="OPPORTUNITY", entity_id=entity, customer_account=acc,
                    percent=None if pct is None else Decimal(pct), usage_usd=Decimal("1"))


def entry(entity, pct, status="ACTIVE", acc=ACC, alloc=None, month="2026-12", etype="OPPORTUNITY"):
    return {"RevenueAttributionAllocationId": alloc or f"alloc-{entity}", "EntityType": etype, "EntityIdentifier": entity,
            "CustomerAwsAccountId": acc, "RevenueSharePercent": pct, "EffectiveFrom": f"{month}-01",
            "EffectiveUntil": f"{month}-28", "Status": status}


def test_diff_create_update_inactive():
    rows = [row("O1", "40.00"), row("O2", "30.00")]
    existing = [entry("O2", "25.00"), entry("O3", "10.00")]
    out = {r.entity_id: r for r in diff.apply(rows, existing, [])}
    assert out["O1"].action == CREATE
    assert out["O2"].action == UPDATE and out["O2"].allocation_id == "alloc-O2"
    assert out["O3"].action == UPDATE and out["O3"].inactivate and out["O3"].percent == Decimal("0.00")


def test_diff_none_when_same():
    out = diff.apply([row("O1", "40.00")], [entry("O1", "40.00")], [])
    assert out[0].action == NONE


def test_diff_zero_percent_with_no_entry_is_not_filed():
    out = diff.apply([row("O1", "0.00")], [], [])
    assert out[0].action == NONE


def test_diff_zero_percent_with_active_entry_sets_inactive():
    out = diff.apply([row("O1", "0.00")], [entry("O1", "5.00")], [])
    assert out[0].action == UPDATE and out[0].inactivate


def test_diff_inactive_entry_comes_back_as_update():
    out = diff.apply([row("O1", "40.00")], [entry("O1", "40.00", status="INACTIVE")], [])
    assert out[0].action == UPDATE and out[0].allocation_id == "alloc-O1"


def test_diff_prev_percent_from_last_month():
    prev = [entry("O1", "35.50", month="2026-11")]
    out = diff.apply([row("O1", "40.00")], [], prev)
    assert out[0].prev_percent == Decimal("35.50")


def test_diff_ignores_offer_entries_but_keeps_them_for_the_cap():
    existing = [entry("OFFER1", "20.00", etype="OFFER")]
    out = diff.apply([row("O1", "40.00")], existing, [])
    assert [r.entity_id for r in out] == ["O1"]
    assert [e["EntityIdentifier"] for e in diff.foreign(existing)] == ["OFFER1"]


def test_diff_row_with_no_percent_is_left_alone():
    out = diff.apply([row("O1", None)], [], [])
    assert out[0].action == NONE
