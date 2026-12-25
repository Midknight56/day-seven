"""The close of one month: build, check, send, approve, then filing (see filing.py). `tick` keeps the clock."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pckit import clock, selling
from botocore.exceptions import ClientError

from . import deals, diff, precheck, revenue_ops, shares, usage as usage_mod
from .context import Context
from .models import (APPROVED, AWAITING, CHECKED, DONE_STATES, FILED, FILING, Finding, MISSED, NEEDS_REPAIR, SEALED,
                     SHEET_BUILT, parse_month, prev_month)

NO_REBUILD = (FILING, SEALED, MISSED)
EDITABLE_STATES = (SHEET_BUILT, CHECKED, AWAITING)


class StateError(RuntimeError):
    """The close is not in a state that allows this step."""


@dataclass
class Alarm:
    month: str
    day: int
    message: str


@dataclass
class TickResult:
    actions: list[str] = field(default_factory=list)
    alarms: list[Alarm] = field(default_factory=list)


def _state(ctx: Context, month: str) -> str:
    row = ctx.db.get_close(month)
    return row["state"] if row else "open"


def _need(ctx: Context, month: str, *states: str) -> dict:
    row = ctx.db.get_close(month)
    if row is None or row["state"] not in states:
        have = row["state"] if row else "not built"
        raise StateError(f"{month} is {have}. This step needs: {', '.join(states)}.")
    return row


def build(ctx: Context, month: str, source) -> dict:
    """Read deals and usage, work out the shares, compare with AWS, store the rows."""
    parse_month(month)
    if _state(ctx, month) in NO_REBUILD:
        raise StateError(f"{month} is {_state(ctx, month)} and cannot be built again.")
    deals.refresh(ctx)
    usage_mod.ingest(ctx.db, source, month)
    matched = deals.match(ctx.db, month)
    revision = revenue_ops.latest_revision(ctx)
    pct = shares.compute([(r.key, r.usage_usd) for r in matched.rows if not r.needs_split], matched.total)
    for row in matched.rows:
        if row.key in pct:
            from decimal import Decimal
            row.percent = Decimal(pct[row.key])
    rows = diff.apply(matched.rows, revenue_ops.month_entries(ctx, month), revenue_ops.month_entries(ctx, prev_month(month)))
    ctx.db.replace_rows(month, rows)
    ctx.db.replace_findings(month, [])
    notes = []
    if matched.total == 0:
        notes.append("no usage")
    if matched.no_deal:
        notes.append(f"{len(matched.no_deal)} usage line(s) with no deal")
    if matched.no_usage:
        notes.append(f"{len(matched.no_usage)} deal(s) with no usage")
    ctx.db.upsert_close(month, state=SHEET_BUILT, total_usage_usd=format(matched.total, "f"), revision_at_build=revision,
                        built_utc=ctx.now().isoformat(), approved_by=None, approved_utc=None, note="; ".join(notes))
    return {"month": month, "state": SHEET_BUILT, "rows": len(rows), "total": format(matched.total, "f"),
            "no_deal": matched.no_deal, "no_usage": matched.no_usage}


def _known(ctx: Context):
    known = {d.entity_id for d in ctx.db.deals()}
    missing: dict[str, bool] = {}

    def exists(entity_id: str) -> bool:
        if entity_id in known:
            return True
        if entity_id not in missing:
            try:
                selling.get_opportunity(ctx.settings, entity_id, client=ctx.selling)
                missing[entity_id] = True
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                    raise
                missing[entity_id] = False
        return missing[entity_id]
    return exists


def facts_for(ctx: Context, month: str) -> precheck.Facts:
    row = ctx.db.get_close(month)
    return precheck.Facts(month=month, now=ctx.now(), known=_known(ctx), existing=revenue_ops.month_entries(ctx, month),
                          latest_revision=revenue_ops.latest_revision(ctx),
                          revision_at_build=(row or {}).get("revision_at_build") or "")


def check(ctx: Context, month: str) -> list[Finding]:
    """Run the checks. With no blocking finding the close becomes `checked`."""
    _need(ctx, month, SHEET_BUILT, CHECKED, AWAITING)
    found = precheck.run(ctx.db.rows(month), facts_for(ctx, month))
    ctx.db.replace_findings(month, found)
    ctx.db.upsert_close(month, state=CHECKED if not any(f.blocking for f in found) else SHEET_BUILT)
    return found


def send(ctx: Context, month: str) -> None:
    _need(ctx, month, CHECKED)
    ctx.db.upsert_close(month, state=AWAITING)


def approve(ctx: Context, month: str, by: str, typed_month: str) -> None:
    if not by or not by.strip():
        raise ValueError("Say who approves. The name cannot be empty.")
    if typed_month != month:
        raise ValueError(f"To approve, type the month exactly: {month}")
    _need(ctx, month, AWAITING)
    if any(f.blocking for f in ctx.db.findings(month)):
        raise StateError("A blocking finding is open. Fix it first.")
    year, mon = parse_month(month)
    if not clock.is_open(ctx.now(), year, mon):
        raise StateError(f"{month} is locked. AWS no longer takes changes for it.")
    ctx.db.upsert_close(month, state=APPROVED, approved_by=by.strip(), approved_utc=ctx.now().isoformat())


def send_back(ctx: Context, month: str, by: str, note: str) -> None:
    if not by or not by.strip():
        raise ValueError("Say who sends it back. The name cannot be empty.")
    _need(ctx, month, AWAITING, CHECKED)
    ctx.db.upsert_close(month, state=SHEET_BUILT, note=f"Sent back by {by.strip()}: {note}")


def reapply(ctx: Context, month: str) -> None:
    """Work out the actions again after a share changed by hand."""
    rows = diff.apply(ctx.db.rows(month), revenue_ops.month_entries(ctx, month),
                      revenue_ops.month_entries(ctx, prev_month(month)))
    ctx.db.replace_rows(month, rows)


def import_sheet(ctx: Context, month: str, path: Path | str) -> int:
    """Take the person's edits from the sheet. The close goes back to `sheet_built` and must be checked again."""
    from . import sheet
    _need(ctx, month, *EDITABLE_STATES)
    changed = sheet.import_(ctx.db, month, path)
    reapply(ctx, month)
    ctx.db.replace_findings(month, [])
    ctx.db.upsert_close(month, state=SHEET_BUILT)
    return len(changed)


def _hours_left(now: datetime, month: str) -> int:
    seconds = (clock.lock_time(*parse_month(month)) - now).total_seconds()
    return max(0, int(-(-seconds // 3600)))


def tick(ctx: Context, now: datetime | None = None) -> TickResult:
    """Safe to run any number of times."""
    now = now or ctx.now()
    out = TickResult()
    last = prev_month(f"{now.year:04d}-{now.month:02d}")
    if now.day <= 7 and ctx.db.get_close(last) is None:
        candidate = ctx.inbox_dir / f"usage-{last}.csv"
        if candidate.exists():
            try:
                source = usage_mod.open_source(candidate)
                built = build(ctx, last, source)
                out.actions.append(f"Built the close for {last}: {built['rows']} rows from {candidate.name} ({source.name}).")
            except (ValueError, UnicodeDecodeError, OSError) as exc:
                out.actions.append(f"The file {candidate.name} could not be read: {str(exc)[:200]}")
    for row in ctx.db.closes():
        month, state = row["month"], row["state"]
        locked = now >= clock.lock_time(*parse_month(month))
        if locked and state not in DONE_STATES:
            ctx.db.upsert_close(month, state=MISSED, lock_utc=clock.lock_time(*parse_month(month)).isoformat())
            out.actions.append(f"{month} missed: AWS locked it before it was filed.")
        elif locked and state == FILED:
            ctx.db.upsert_close(month, state=SEALED)
            out.actions.append(f"{month} sealed: filed before the lock.")
    if 5 <= now.day <= 7:
        row = ctx.db.get_close(last)
        state = row["state"] if row else "not built"
        year, mon = parse_month(last)
        if clock.is_open(now, year, mon) and state not in DONE_STATES:
            left = _hours_left(now, last)
            unit = "hour" if left == 1 else "hours"
            out.alarms.append(Alarm(last, now.day, f"AWS locks {last} in {left} {unit}. Close state: {state}."))
    return out
