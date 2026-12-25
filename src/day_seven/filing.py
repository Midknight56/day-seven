"""File the approved close with AWS, in batches of 250, and keep the receipt facts."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from botocore.exceptions import ClientError
from pckit import clock, revenue

from . import precheck, revenue_ops, validate
from .context import Context
from .models import APPROVED, CREATE, FILED, FILING, Key, MISSED, NEEDS_REPAIR, RowDraft, UPDATE, parse_month

BATCH = 250
TRANSIENT = ("CONCURRENT_MODIFICATION", "INTERNAL_ERROR")
RETRIES = 3
WAITS = (2, 4, 8)


class NotApproved(RuntimeError):
    """Filing needs a close in state `approved`."""


@dataclass
class Outcome:
    status: str                 # filed, failed or missed
    code: str = ""
    message: str = ""


@dataclass
class SubmitResult:
    outcomes: dict[Key, Outcome] = field(default_factory=dict)
    task_ids: list[str] = field(default_factory=list)
    revision_before: str = ""
    revision_after: str = ""
    sent: int = 0                # how many tasks were started


@dataclass
class FilingReport:
    month: str
    state: str
    filed: int = 0
    failed: int = 0
    missed: int = 0
    task_ids: list[str] = field(default_factory=list)


def change_for(row: RowDraft, month: str) -> dict:
    first, last = revenue.month_bounds(*parse_month(month))
    change = {"Action": row.action, "EntityType": row.entity_type, "EntityIdentifier": row.entity_id,
              "CustomerAwsAccountId": row.customer_account, "RevenueSharePercent": format(row.percent, "f"),
              "EffectiveFrom": first, "EffectiveUntil": last}
    if row.action == UPDATE:
        change["RevenueAttributionAllocationId"] = row.allocation_id
        change["Status"] = "INACTIVE" if row.inactivate else "ACTIVE"
    return change


def _error_key(item: dict) -> Key:
    return (item.get("EntityType", ""), item.get("EntityId", ""), item.get("CustomerAwsAccountId", ""))


def _iso(value) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value or "")


def _same_share(given, wanted) -> bool:
    """42.8 and 42.80 are the same share: compare numbers, not text."""
    try:
        return wanted is not None and Decimal(str(given)) == Decimal(wanted)
    except InvalidOperation:
        return False


def _already_there(entries: list[dict], row: RowDraft) -> bool:
    """True when AWS holds this row's entry with the share we meant to send (and the status we meant to set)."""
    want = "INACTIVE" if row.inactivate else "ACTIVE"
    for e in entries:
        if ((e["EntityType"], e["EntityIdentifier"], e["CustomerAwsAccountId"]) == row.key and e.get("Status") == want
                and _same_share(e.get("RevenueSharePercent"), row.percent)):
            return True
    return False


def submit(ctx: Context, month: str, rows: list[RowDraft], label: str = "Day Seven close") -> SubmitResult:
    """Send the rows that need sending. Retries only what can be retried. Never retries a hard error."""
    result = SubmitResult()
    ordered = precheck.task_order(rows)
    batches = [ordered[i:i + BATCH] for i in range(0, len(ordered), BATCH)]
    revision = revenue_ops.latest_revision(ctx)
    result.revision_before = revision
    for number, batch in enumerate(batches, start=1):
        description = f"{label} {month} batch {number} of {len(batches)}"
        pending = list(batch)
        tries = 0
        while pending:
            validate.check_task({"Catalog": ctx.settings.catalog, "RevenueAttributionIdentifier": ctx.attribution_id,
                                 "RevenueAttributionRevision": revision, "ClientToken": "x" * 16, "Description": description,
                                 "RevenueShareAllocations": [change_for(r, month) for r in pending]})
            try:
                start = revenue.start_allocations(ctx.settings, ctx.attribution_id, revision,
                                                  [change_for(r, month) for r in pending], description, client=ctx.revenue)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConflictException":
                    raise
                revision = revenue_ops.latest_revision(ctx)   # the revision moved: read it again, count a retry
                tries += 1
                if tries > RETRIES:
                    for r in pending:
                        result.outcomes[r.key] = Outcome("failed", "CONCURRENT_MODIFICATION", "The revision kept moving.")
                    break
                ctx.sleep(WAITS[tries - 1])
                continue
            result.sent += 1
            task = revenue.wait_task(ctx.settings, ctx.attribution_id, sleep=ctx.sleep, client=ctx.revenue)
            task_id = task.get("TaskId") or start.get("TaskId", "")
            result.task_ids.append(task_id)
            ctx.db.add_task(task_id, month, number, _iso(task.get("StartedAt") or start.get("StartedAt")),
                            _iso(task.get("EndedAt")), task["Status"], json.dumps(task, default=str))
            revision = (task.get("RevenueAttributionLatestRevision") or revenue_ops.latest_revision(ctx))
            if task["Status"] == "COMPLETE":
                for r in pending:
                    result.outcomes[r.key] = Outcome("filed")
                break
            errors = {_error_key(e): e for e in task.get("ErrorDetailList") or []}
            transient_left, rest = [], []
            for r in pending:
                err = errors.get(r.key)
                if err is None:
                    rest.append(r)
                elif err["ErrorCode"] == "IMMUTABLE_ALLOCATION":
                    result.outcomes[r.key] = Outcome("missed", err["ErrorCode"], err.get("ErrorMessage", ""))
                elif err["ErrorCode"] in TRANSIENT:
                    transient_left.append(r)
                else:
                    result.outcomes[r.key] = Outcome("failed", err["ErrorCode"], err.get("ErrorMessage", ""))
            if not errors:  # a failed task that names no row: treat all as a transient error
                transient_left, rest = list(pending), []
            if transient_left:
                tries += 1
                if tries > RETRIES:
                    for r in transient_left:
                        e = errors.get(r.key, {})
                        result.outcomes[r.key] = Outcome("failed", e.get("ErrorCode", "INTERNAL_ERROR"),
                                                         e.get("ErrorMessage", "The task failed with no detail."))
                    transient_left = []
                    # rows that had no error of their own were not applied either: send them once more
                else:
                    ctx.sleep(WAITS[tries - 1])
            # AWS does not document whether a failed task applies its clean rows, so nothing is assumed: the month is read again, a row
            # whose entry is there with the right share counts as filed, and only the rows that are not there are sent again.
            again = rest + transient_left
            if again:
                entries = revenue_ops.month_entries(ctx, month)
                for r in list(again):
                    if _already_there(entries, r):
                        result.outcomes[r.key] = Outcome("filed")
                        again.remove(r)
            pending = again
    result.revision_after = revenue_ops.latest_revision(ctx)
    return result


def file(ctx: Context, month: str) -> FilingReport:
    row = ctx.db.get_close(month)
    if row is None or row["state"] != APPROVED:
        have = row["state"] if row else "not built"
        raise NotApproved(f"{month} is {have}. Filing needs a close that a person approved.")
    ctx.db.upsert_close(month, state=FILING)
    rows = ctx.db.rows(month)
    try:
        result = submit(ctx, month, rows)
    except Exception as exc:
        ctx.db.upsert_close(month, state=NEEDS_REPAIR, note=f"Filing stopped: {type(exc).__name__}: {exc}")
        raise
    entries = {(e["EntityType"], e["EntityIdentifier"], e["CustomerAwsAccountId"]): e
               for e in revenue_ops.month_entries(ctx, month)}
    report = FilingReport(month=month, state=FILED, task_ids=result.task_ids)
    for r in rows:
        out = result.outcomes.get(r.key)
        if out is None:
            ctx.db.update_row(month, r.key, status="unchanged")
            continue
        fields = {"status": out.status, "error_code": out.code, "error_message": out.message}
        if out.status == "filed":
            entry = entries.get(r.key)
            fields["allocation_id"] = entry["RevenueAttributionAllocationId"] if entry else r.allocation_id
            report.filed += 1
        elif out.status == "missed":
            report.missed += 1
        else:
            report.failed += 1
        ctx.db.update_row(month, r.key, **fields)
    lock = clock.lock_time(*parse_month(month))
    if report.missed:
        report.state = MISSED
    elif report.failed:
        report.state = NEEDS_REPAIR
    fields = {"state": report.state, "revision_before": result.revision_before, "revision_after": result.revision_after,
              "lock_utc": lock.isoformat()}
    if report.state == FILED:
        fields["filed_utc"] = ctx.now().isoformat()
    ctx.db.upsert_close(month, **fields)
    return report
