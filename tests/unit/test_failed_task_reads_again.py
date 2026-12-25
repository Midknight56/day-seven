"""AWS does not say whether a failed task applies its clean rows. Day Seven reads the month again and sends only what is not there."""
from decimal import Decimal

import pytest

from day_seven import close, demo, filing, revenue_ops, usage
from day_seven.models import FILED, NEEDS_REPAIR

DEC = "2026-12"


@pytest.fixture
def world(world, now):
    world.now = now
    return world


def approved(world):
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    assert close.check(world, DEC) == []
    close.send(world, DEC)
    close.approve(world, DEC, "Pat Owner", DEC)


class AppliesTheGoodRows:
    """A stand in for a service that applies the clean rows of a task that fails (the other reading of the guide)."""

    def __init__(self, inner, fake):
        self._inner, self._fake = inner, fake

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def start_revenue_attribution_allocations_task(self, **kw):
        reply = self._inner.start_revenue_attribution_allocations_task(**kw)
        aid = kw["RevenueAttributionIdentifier"]
        first = self._fake.tasks[aid]
        final = first["final"]
        if final["Status"] == "FAILED":
            bad = {(e["EntityType"], e["EntityId"], e["CustomerAwsAccountId"]) for e in final["ErrorDetailList"]}
            good = [r for r in kw["RevenueShareAllocations"] if (r["EntityType"], r["EntityIdentifier"], r["CustomerAwsAccountId"]) not in bad]
            self._inner.start_revenue_attribution_allocations_task(**{**kw, "RevenueShareAllocations": good})
            self._fake.tasks[aid] = first
        return reply


def break_one_deal(world):
    """One deal leaves Launched after the check: AWS refuses its row, the other rows are clean."""
    record = next(iter(world.fake.opportunities.values()))
    record["LifeCycle"]["Stage"] = "Prospect"
    return record["Id"]


def test_when_the_service_applies_the_clean_rows_of_a_failed_task_they_are_counted_and_not_sent_again(world):
    approved(world)
    broken = break_one_deal(world)
    world.revenue = AppliesTheGoodRows(world.revenue, world.fake)
    report = filing.file(world, DEC)
    assert report.state == NEEDS_REPAIR and report.filed == 4 and report.failed == 1
    entries = revenue_ops.month_entries(world, DEC)
    keys = [(e["EntityIdentifier"], e["CustomerAwsAccountId"]) for e in entries if e["Status"] == "ACTIVE"]
    assert len(keys) == len(set(keys)) == 4, "a clean row was sent a second time"
    assert broken not in {k[0] for k in keys}
    assert sum(Decimal(e["RevenueSharePercent"]) for e in entries if e["Status"] == "ACTIVE") <= Decimal("100")
    assert len(world.db.tasks(DEC)) == 1
    by = {r.entity_id: r for r in world.db.rows(DEC)}
    assert by[broken].status == "failed" and sum(1 for r in by.values() if r.status == "filed") == 4


def test_when_the_service_applies_nothing_the_clean_rows_are_still_sent_in_a_new_task(world):
    approved(world)
    broken = break_one_deal(world)
    report = filing.file(world, DEC)                     # the kit's stand in applies nothing from a failed task
    assert report.state == NEEDS_REPAIR and report.filed == 4 and report.failed == 1
    entries = [e for e in revenue_ops.month_entries(world, DEC) if e["Status"] == "ACTIVE"]
    assert len(entries) == 4 and broken not in {e["EntityIdentifier"] for e in entries}
    assert len(world.db.tasks(DEC)) == 2                 # the failed task and the task with the clean rows


def test_an_entry_that_aws_gives_back_as_42_8_is_the_same_share_as_42_80():
    from decimal import Decimal
    from day_seven.models import CREATE, OPPORTUNITY, RowDraft
    row = RowDraft(month=DEC, entity_type=OPPORTUNITY, entity_id="O1", customer_account="123456789012", customer_name="A", usage_usd=Decimal("100"),
                   percent=Decimal("42.80"), action=CREATE)
    entry = {"EntityType": OPPORTUNITY, "EntityIdentifier": "O1", "CustomerAwsAccountId": "123456789012", "Status": "ACTIVE", "RevenueSharePercent": "42.8"}
    assert filing._already_there([entry], row)
    assert filing._already_there([{**entry, "RevenueSharePercent": "42.80"}], row)
    assert not filing._already_there([{**entry, "RevenueSharePercent": "42.81"}], row)
    assert not filing._already_there([{**entry, "Status": "INACTIVE"}], row)
