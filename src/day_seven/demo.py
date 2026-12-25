"""The demo world: five invented customers on the kit's in memory stand in. Used by tests, pictures and `dayseven demo`.

Every company name ends with "(fictional)". Every account number below is made up. Every email ends in example.com.
"""
from __future__ import annotations

import time
from pathlib import Path

from pckit.approvals import ApprovalStore
from pckit.config import Settings
from pckit.fake import FakePartnerCentral

from . import revenue_ops
from .context import Context, Pacer
from .db import Db
from .models import OPPORTUNITY

DEMO_DIR = Path(__file__).resolve().parents[2] / "demo"
CUSTOMERS = [
    ("Harbour Loom Textiles (fictional)", "123456789012"),
    ("Northgate Freight (fictional)", "210987654321"),
    ("Quill and Anchor Books (fictional)", "345678901234"),
    ("Tidewater Clinics (fictional)", "456789012345"),
    ("Marlow Brewing Co (fictional)", "567890123456"),
]
PRODUCT = "Harbour Suite (fictional)"
TAG = " (fictional)"


def plain(name: str, showcase: bool) -> str:
    """The same name without the tag, when the showcase switch is on."""
    return name.replace(TAG, "") if showcase else name


class ManualClock:
    """A clock that is moved by hand. `t` is the time now, in UTC."""

    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t



def add_deal(ctx: Context, name: str, account: str, stage: str = "Launched") -> str:
    """Make one opportunity in the stand in, already at `stage` and approved by AWS. Returns its id."""
    import uuid
    created = ctx.fake.client("partnercentral-selling").create_opportunity(
        Catalog="Sandbox", ClientToken=str(uuid.uuid4()), PartnerOpportunityIdentifier=f"demo:{uuid.uuid4().hex[:12]}"[:64],  # the service wants each one unique
        Customer={"Account": {"CompanyName": name, "AwsAccountId": account, "WebsiteUrl": "https://example.com/",
                              "Address": {"CountryCode": "US"}}},
        Project={"Title": f"{name} on {PRODUCT}"}, LifeCycle={"Stage": stage, "ReviewStatus": "Approved"})
    return created["Id"]


def build_world(root: Path | str, clock, sleep=None, showcase: bool | None = None) -> Context:
    """A context on the stand in, with five launched customers and a revenue attribution.

    `showcase` (or the environment switch DAYSEVEN_SHOWCASE) leaves the word "(fictional)" off every name.
    """
    from .context import showcase_on
    showcase = showcase_on() if showcase is None else showcase
    root = Path(root)
    settings = Settings(key_file=None, profile=None, data_dir=root / "data", source_product="Day Seven")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    fake = FakePartnerCentral(clock=clock)
    ctx = Context(settings=settings, db=Db(settings.data_dir / "dayseven.db"),
                  selling=fake.client("partnercentral-selling"), revenue=fake.client("partnercentral-revenue-measurement"),
                  s3=fake.client("s3"), sts=fake.client("sts"), approvals=ApprovalStore(settings.data_dir, now=clock), now=clock,
                  sleep=sleep or (lambda s: None), pacer=Pacer(0, lambda: 0.0, lambda s: None), fake=fake, showcase=showcase)
    for name, account in CUSTOMERS:
        add_deal(ctx, plain(name, showcase), account)
    revenue_ops.init(ctx, plain(PRODUCT, showcase), "MULTI_TENANT")
    return ctx


def seed_scenario(ctx: Context, scenario: str, at=None) -> str:
    """Put the demo world into a state worth looking at. Returns the month it is about.

    built    December just built, not checked yet, 2 January.
    empty    December built while the service holds no Launched or Committed deal.
    day5     December, built and checked, waiting for approval, with 5 January in the clock.
    cap      December with a share set by hand so the total goes over 100, approval blocked.
    filed    December approved and filed, 3 January.
    sealed   December filed and sealed, 9 January.
    missed   December built but never filed, 9 January.

    `at` puts the clock at one moment for every state that is not about the lock (a walk that has one clock).
    """
    from datetime import datetime, timezone
    from . import close, filing, sheet, usage
    month = "2026-12"
    stamp = {"built": (2027, 1, 2), "empty": (2027, 1, 2), "day5": (2027, 1, 5), "cap": (2027, 1, 5), "filed": (2027, 1, 3), "sealed": (2027, 1, 3), "missed": (2027, 1, 3)}[scenario]
    ctx.now.t = at or datetime(*stamp, 9, 0, tzinfo=timezone.utc)
    if scenario == "empty":
        for record in ctx.fake.opportunities.values():
            record["LifeCycle"]["Stage"] = "Prospect"
    source = DEMO_DIR / "usage-2026-12.csv"
    if ctx.showcase:
        source = ctx.settings.data_dir / "usage-2026-12.csv"
        source.write_text(plain((DEMO_DIR / "usage-2026-12.csv").read_text(encoding="utf-8"), True), encoding="utf-8")
    close.build(ctx, month, usage.TenantCsv(source))
    if scenario in ("built", "empty"):
        return month
    if scenario == "cap":
        import openpyxl
        path = ctx.settings.data_dir / "cap.xlsx"
        sheet.export(ctx.db, month, path)
        wb = openpyxl.load_workbook(path)
        ws = wb["Close"]
        ws.cell(3, 6).value, ws.cell(3, 10).value = "65.00", "Copied from the order form."
        wb.save(path)
        close.import_sheet(ctx, month, path)
        close.check(ctx, month)
        return month
    if scenario == "missed":
        ctx.now.t = datetime(2027, 1, 9, 9, 0, tzinfo=timezone.utc)
        close.tick(ctx)
        return month
    close.check(ctx, month)
    close.send(ctx, month)
    if scenario == "day5":
        return month
    close.approve(ctx, month, "Pat Owner", month)
    filing.file(ctx, month)
    if scenario == "sealed":
        ctx.now.t = datetime(2027, 1, 9, 9, 0, tzinfo=timezone.utc)
        close.tick(ctx)
    return month
