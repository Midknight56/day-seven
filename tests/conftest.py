"""Shared test setup. No test calls AWS or the network."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from pckit import clock as pc_clock


class Now:
    """A clock the test moves by hand."""

    def __init__(self, start: datetime):
        self.t = start

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kw) -> None:
        self.t = self.t + timedelta(**kw)


@pytest.fixture
def now() -> Now:
    clk = Now(datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc))
    pc_clock.set_clock(clk)
    yield clk
    pc_clock.reset_clock()


@pytest.fixture
def world(now, tmp_path):
    """A Context on the kit's in memory stand in, with five invented customers launched."""
    from day_seven import demo
    return demo.build_world(tmp_path, now)
