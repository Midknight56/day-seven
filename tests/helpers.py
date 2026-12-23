"""Test doubles."""
from __future__ import annotations

from datetime import datetime, timezone


class Spy:
    """Wraps the revenue client. Records every start call. Can fake a number of failed tasks first."""

    def __init__(self, inner, fail_code: str | None = None, fail_times: int = 0):
        self.inner, self.fail_code, self.fail_times = inner, fail_code, fail_times
        self.starts: list[dict] = []
        self._scripted: dict | None = None
        self.polls = 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def start_revenue_attribution_allocations_task(self, **kw):
        self.starts.append(kw)
        if self.fail_code and self.fail_times > 0:
            self.fail_times -= 1
            rows = kw["RevenueShareAllocations"]
            self._scripted = {"TaskId": f"raatask-script{len(self.starts):03d}", "Status": "FAILED", "Catalog": "Sandbox",
                              "StartedAt": datetime(2026, 12, 3, tzinfo=timezone.utc),
                              "EndedAt": datetime(2026, 12, 3, tzinfo=timezone.utc),
                              "ErrorDetailList": [{"EntityType": r["EntityType"], "EntityId": r["EntityIdentifier"],
                                                   "CustomerAwsAccountId": r["CustomerAwsAccountId"],
                                                   "Action": r["Action"], "ErrorCode": self.fail_code,
                                                   "ErrorMessage": "scripted"} for r in rows]}
            return {"TaskId": self._scripted["TaskId"], "Status": "IN_PROGRESS"}
        self._scripted = None
        return self.inner.start_revenue_attribution_allocations_task(**kw)

    def get_revenue_attribution_allocations_task(self, **kw):
        self.polls += 1
        if self._scripted is not None:
            return self._scripted
        return self.inner.get_revenue_attribution_allocations_task(**kw)
