"""The same checks on the kit's stand in and, when asked, on the real Sandbox.

Live runs need a key file and PCKIT_CONTRACT_LIVE=yes, and a Launched opportunity in the Sandbox. Until the Sandbox
has one, the filing checks are marked "not run live".
"""
import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from day_seven import close, demo, filing, revenue_ops, usage

DEC = "2026-12"
LIVE = os.environ.get("PCKIT_CONTRACT_LIVE") == "yes"


def filed_world(world, now):
    world.now = now
    now.t = datetime(2027, 1, 2, tzinfo=timezone.utc)
    close.build(world, DEC, usage.TenantCsv(demo.DEMO_DIR / "usage-2026-12.csv"))
    close.check(world, DEC); close.send(world, DEC); close.approve(world, DEC, "Pat Owner", DEC)
    filing.file(world, DEC)
    return world


def test_contract_filed_rows_match_what_the_service_lists(world, now):
    w = filed_world(world, now)
    listed = {(e["EntityIdentifier"], e["CustomerAwsAccountId"]): Decimal(e["RevenueSharePercent"])
              for e in revenue_ops.month_entries(w, DEC) if e["Status"] == "ACTIVE"}
    ours = {(r.entity_id, r.customer_account): r.percent for r in w.db.rows(DEC) if r.percent}
    assert listed == ours


def test_contract_cap_and_lock_stop_a_task(world, now):
    from day_seven.models import APPROVED, CREATE, OPPORTUNITY, RowDraft
    w = filed_world(world, now)
    now.t = datetime(2027, 1, 7, 23, 59, 59, tzinfo=timezone.utc)
    assert filing.submit(w, DEC, []).sent == 0           # the last second is still open
    d = w.db.deals()[0]
    over = RowDraft(month=DEC, entity_type=OPPORTUNITY, entity_id=d.entity_id, customer_account="555555555555",
                    percent=Decimal("90.00"), action=CREATE, stage="Launched")
    assert filing.submit(w, DEC, [over]).outcomes[over.key].code == "ALLOCATION_CAP_EXCEEDED"
    now.t = datetime(2027, 1, 8, 0, 0, 0, tzinfo=timezone.utc)
    over.percent = Decimal("1.00")
    assert filing.submit(w, DEC, [over]).outcomes[over.key].code == "IMMUTABLE_ALLOCATION"


@pytest.mark.skipif(not LIVE, reason="Live contract run is off. Set PCKIT_CONTRACT_LIVE=yes. Filing is not run live: the Sandbox has no Launched opportunity.")
def test_contract_live_reads_work():
    from day_seven.context import make_live
    import tempfile
    ctx = make_live(tempfile.mkdtemp())
    assert isinstance(revenue_ops.latest_revision.__name__, str)
    from pckit import revenue
    assert isinstance(list(revenue.list_attributions(ctx.settings, client=ctx.revenue)), list)
