"""Retire what a live run made. The Sandbox has no delete, so a record made during a run is closed (Closed Lost).

Only records that this run's own create calls made are closed. A record that existed before, a record another tool
makes at the same time, and any record of the seed set (its partner identifier starts with `sbw:`) are never touched.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from pckit import tidy

from .context import Context

SEED_PREFIX = "sbw:"


@dataclass
class Scope:
    made: list[str] = field(default_factory=list)       # ids this run created
    skipped: list[str] = field(default_factory=list)    # created here but in the seed set: left alone
    retired: list[dict] = field(default_factory=list)


class _Recorder:
    """Forwards every call to the real client and notes each opportunity that create_opportunity makes."""

    def __init__(self, inner: Any, scope: Scope):
        self._inner, self._scope = inner, scope

    def __getattr__(self, name: str):
        target = getattr(self._inner, name)
        if name != "create_opportunity":
            return target

        def create(**kw):
            result = target(**kw)
            if str(kw.get("PartnerOpportunityIdentifier", "")).startswith(SEED_PREFIX):
                self._scope.skipped.append(result["Id"])
            else:
                self._scope.made.append(result["Id"])
            return result
        return create


@contextmanager
def retiring(ctx: Context):
    scope = Scope()
    real = ctx.selling
    ctx.selling = _Recorder(real, scope)
    try:
        yield scope
    finally:
        ctx.selling = real
        if scope.made:
            records = [{"Id": oid} for oid in scope.made]
            scope.retired = tidy.close_many(ctx.settings, records, client=real, wait=lambda: ctx.sleep(1))
