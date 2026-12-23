from datetime import datetime, timezone
from decimal import Decimal

import pytest

from day_seven import close, demo, filing, revenue_ops, usage
from day_seven.models import APPROVED, FILED, MISSED, NEEDS_REPAIR, RowDraft, CREATE, OPPORTUNITY
from tests.helpers import Spy

DEC = "2026-12"


@pytest.fixture
def world(world, now):
    world.now = now
    return world


def approved(world, month=DEC):
    close.build(world, month, usage.TenantCsv(demo.DEMO_DIR / f"usage-{month}.csv"))
    assert close.check(world, month) == []
    close.send(world, month)
    close.approve(world, month, "Pat Owner", month)


def test_file_needs_approved_state(world):
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    with pytest.raises(filing.NotApproved):
        filing.file(world, DEC)


def test_file_happy_path_files_every_row(world):
    approved(world)
    report = filing.file(world, DEC)
    assert report.state == FILED and report.filed == 5
    state = world.db.get_close(DEC)
    assert state["state"] == FILED and state["filed_utc"] and state["lock_utc"].startswith("2027-01-08T00:00:00")
    assert state["revision_before"] and int(state["revision_after"]) > int(state["revision_before"])
    rows = world.db.rows(DEC)
    assert all(r.status == "filed" and r.allocation_id.startswith("alloc-") for r in rows)
    on_aws = revenue_ops.month_entries(world, DEC)
    assert len(on_aws) == 5 and sum(Decimal(e["RevenueSharePercent"]) for e in on_aws) <= Decimal("100")
    assert [t["status"] for t in world.db.tasks(DEC)] == ["COMPLETE"]


def test_file_twice_changes_nothing_the_second_time(world):
    approved(world)
    filing.file(world, DEC)
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    assert all(r.action == "NONE" for r in world.db.rows(DEC))


def many_rows(world, n, percent="0.01"):
    """n invented deals, all approved to file. Rows go straight in, so the batch logic is what is tested."""
    rows = []
    for i in range(n):
        acc = f"{900000000000 + i}"
        oid = demo.add_deal(world, f"Bulk {i} (fictional)", acc)
        rows.append(RowDraft(month=DEC, entity_type=OPPORTUNITY, entity_id=oid, customer_account=acc,
                             customer_name=f"Bulk {i} (fictional)", usage_usd=Decimal("1"), percent=Decimal(percent),
                             action=CREATE, stage="Launched"))
    world.db.replace_rows(DEC, rows)
    world.db.upsert_close(DEC, state=APPROVED, revision_at_build=revenue_ops.latest_revision(world))
    return rows


def test_file_batches_of_250(world):
    world.revenue = spy = Spy(world.revenue)
    many_rows(world, 300)
    report = filing.file(world, DEC)
    assert report.state == FILED
    assert [len(s["RevenueShareAllocations"]) for s in spy.starts] == [250, 50]
    assert [s["Description"] for s in spy.starts] == [f"Day Seven close {DEC} batch 1 of 2", f"Day Seven close {DEC} batch 2 of 2"]


def test_file_chains_revision(world):
    world.revenue = spy = Spy(world.revenue)
    many_rows(world, 300)
    filing.file(world, DEC)
    first, second = (int(s["RevenueAttributionRevision"]) for s in spy.starts)
    assert second == first + 1


def test_file_cap_error_goes_to_repair(world):
    many_rows(world, 3, percent="40.00")  # 120 in all
    report = filing.file(world, DEC)
    assert report.state == NEEDS_REPAIR
    state = world.db.get_close(DEC)
    assert state["state"] == NEEDS_REPAIR
    bad = [r for r in world.db.rows(DEC) if r.error_code]
    assert [r.error_code for r in bad] == ["ALLOCATION_CAP_EXCEEDED"] and bad[0].status == "failed"
    assert [t["status"] for t in world.db.tasks(DEC)][0] == "FAILED"


def test_file_good_rows_still_go_when_one_row_fails(world):
    many_rows(world, 3, percent="40.00")
    filing.file(world, DEC)
    rows = world.db.rows(DEC)
    assert sorted(r.status for r in rows) == ["failed", "filed", "filed"]


def test_file_concurrent_retries_three_times(world):
    waits = []
    world.sleep = waits.append
    world.revenue = spy = Spy(world.revenue, "CONCURRENT_MODIFICATION", fail_times=3)
    many_rows(world, 2, percent="10.00")
    report = filing.file(world, DEC)
    assert report.state == FILED and len(spy.starts) == 4
    assert [w for w in waits if w in (2, 4, 8)] == [2, 4, 8]


def test_file_gives_up_after_three_retries(world):
    world.sleep = lambda s: None
    world.revenue = spy = Spy(world.revenue, "INTERNAL_ERROR", fail_times=99)
    many_rows(world, 2, percent="10.00")
    report = filing.file(world, DEC)
    assert len(spy.starts) == 4 and report.state == NEEDS_REPAIR
    assert {r.error_code for r in world.db.rows(DEC)} == {"INTERNAL_ERROR"}


def test_file_immutable_marks_missed(world):
    many_rows(world, 2, percent="10.00")
    world.now.t = datetime(2027, 1, 8, 0, 0, 1, tzinfo=timezone.utc)
    report = filing.file(world, DEC)
    assert report.state == MISSED
    assert {r.status for r in world.db.rows(DEC)} == {"missed"}
    assert {r.error_code for r in world.db.rows(DEC)} == {"IMMUTABLE_ALLOCATION"}
    assert len(world.db.tasks(DEC)) == 1  # no retry


def test_file_sets_inactive_first(world):
    approved(world)
    filing.file(world, DEC)
    world.revenue = spy = Spy(world.revenue)
    # the next build has no usage for Marlow, so its entry on AWS must be set INACTIVE, and that goes first
    keep = [l for l in usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv").rows() if "Marlow" not in l.customer_name]
    path = world.settings.data_dir / "no-marlow.csv"
    path.write_text("month,customer_aws_account_id,customer_name,amount_usd\n" +
                    "".join(f"{l.month},{l.customer_account},{l.customer_name},{l.amount_usd}\n" for l in keep),
                    encoding="utf-8")
    close.build(world, DEC, usage.TenantCsv(path))
    assert close.check(world, DEC) == []
    close.send(world, DEC)
    close.approve(world, DEC, "Pat Owner", DEC)
    filing.file(world, DEC)
    sent = spy.starts[0]["RevenueShareAllocations"]
    assert sent[0]["Status"] == "INACTIVE" and sent[0]["CustomerAwsAccountId"] == demo.CUSTOMERS[4][1]
    assert all(c["Status"] == "ACTIVE" for c in sent[1:])
    on_aws = {e["CustomerAwsAccountId"]: e["Status"] for e in revenue_ops.month_entries(world, DEC)}
    assert on_aws[demo.CUSTOMERS[4][1]] == "INACTIVE"
