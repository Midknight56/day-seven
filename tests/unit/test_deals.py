from decimal import Decimal

from day_seven import deals, usage, demo
from day_seven.models import OPPORTUNITY


def load_usage(world, month="2026-12"):
    usage.ingest(world.db, usage.TenantCsv(demo.DEMO_DIR / f"usage-{month}.csv"), month)


def test_refresh_reads_launched_and_committed(world):
    demo.add_deal(world, "Late Pier Cafe (fictional)", "678901234567", stage="Committed")
    demo.add_deal(world, "Early Bird (fictional)", "789012345678", stage="Prospect")
    deals.refresh(world)
    stored = {d.entity_id: d for d in world.db.deals()}
    assert len(stored) == 6  # five launched and one committed, not the prospect
    assert all(d.entity_type == OPPORTUNITY for d in stored.values())
    assert {d.stage for d in stored.values()} == {"Launched", "Committed"}
    assert all(d.customer_account for d in stored.values())


def test_match_joins_usage_to_deals_by_account(world):
    deals.refresh(world)
    load_usage(world)
    m = deals.match(world.db, "2026-12")
    assert len(m.rows) == 5 and not m.no_deal and not m.no_usage
    assert m.overhead == Decimal("1480.40")
    assert m.total == Decimal("30002.00")
    assert all(r.usage_usd and r.usage_usd > 0 for r in m.rows)


def test_match_no_deal(world):
    deals.refresh(world)
    load_usage(world)
    world.db.replace_usage("2026-12", [usage.UsageLine("2026-12", "999999999999", "Stray (fictional)", Decimal("50"))],
                           "TenantCsv", "x", "h")
    m = deals.match(world.db, "2026-12")
    assert [u.customer_account for u in m.no_deal] == ["999999999999"]
    assert m.rows == [] or all(r.customer_account != "999999999999" for r in m.rows)


def test_match_no_usage(world):
    demo.add_deal(world, "Quiet Co (fictional)", "678901234567")
    deals.refresh(world)
    load_usage(world)
    m = deals.match(world.db, "2026-12")
    assert [d.customer_name for d in m.no_usage] == ["Quiet Co (fictional)"]


def test_match_two_deals_one_account_needs_split(world):
    demo.add_deal(world, "Harbour Loom Textiles (fictional)", demo.CUSTOMERS[0][1])  # a second deal, same account
    deals.refresh(world)
    load_usage(world)
    m = deals.match(world.db, "2026-12")
    split = [r for r in m.rows if r.needs_split]
    assert len(split) == 2 and {r.customer_account for r in split} == {demo.CUSTOMERS[0][1]}
    assert all(r.percent is None for r in split)
