"""Small helpers over the kit's revenue calls: init, allocations of a month, latest revision."""
from __future__ import annotations

from pckit import revenue

from .context import Context
from .models import parse_month, prev_month


def init(ctx: Context, name: str, tenancy: str, description: str | None = None, attach: str | None = None) -> dict:
    """Make the revenue attribution once and remember it. A second call returns the stored one."""
    if ctx.db.get_setting("attribution_id"):
        return {"Id": ctx.db.get_setting("attribution_id"), "Name": ctx.db.get_setting("attribution_name")}
    if attach:  # use one that already exists: read it, make nothing
        got = revenue.get_attribution(ctx.settings, attach, client=ctx.revenue)
        ctx.db.set_setting("attribution_id", got["Id"])
        ctx.db.set_setting("attribution_name", got.get("Name") or name)
        ctx.db.set_setting("tenancy_model", got.get("TenancyModel") or tenancy)
        return got
    made = revenue.create_attribution(ctx.settings, name, tenancy, description or f"Monthly revenue split for {name}",
                                      client=ctx.revenue)
    ctx.db.set_setting("attribution_id", made["Id"])
    ctx.db.set_setting("attribution_name", name)
    ctx.db.set_setting("tenancy_model", tenancy)
    return made


def latest_revision(ctx: Context) -> str:
    got = revenue.get_attribution(ctx.settings, ctx.attribution_id, client=ctx.revenue)
    return str(got.get("LatestRevision") or got.get("Revision"))


def month_entries(ctx: Context, month: str) -> list[dict]:
    """AWS entries whose effective month is `month`, every status. Filtered here, so the edge of the date filter does not matter."""
    parse_month(month)
    first, _ = revenue.month_bounds(*parse_month(month))
    before_first = revenue.month_bounds(*parse_month(prev_month(month)))[1]
    found = revenue.list_allocations(ctx.settings, ctx.attribution_id, after_from=before_first, client=ctx.revenue)
    return [e for e in found if str(e["EffectiveFrom"])[:7] == month]
