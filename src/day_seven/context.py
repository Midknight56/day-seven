"""Everything a step needs to talk to Partner Central, in one place.

Live, the clients are real. In tests and in the demo they are the kit's in memory stand in. The steps do not
know the difference, so the same code runs live with no change.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pckit import aws, clock
from pckit.approvals import ApprovalStore
from pckit.config import Settings, load_settings

from .db import Db

SOURCE_PRODUCT = "Day Seven"
SHOWCASE_ENV = "DAYSEVEN_SHOWCASE"


def showcase_on() -> bool:
    """The showcase switch: seed and show the same invented customers without the word "(fictional)"."""
    import os
    return os.environ.get(SHOWCASE_ENV, "") not in ("", "0")

AGENT_GAP_SECONDS = 35


class Pacer:
    """At least `gap` seconds between agent messages."""

    def __init__(self, gap: float = AGENT_GAP_SECONDS, monotonic: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.gap, self._mono, self._sleep = gap, monotonic, sleep
        self._last: float | None = None
        self.sent = 0

    def wait(self) -> None:
        if self._last is not None:
            left = self.gap - (self._mono() - self._last)
            if left > 0:
                self._sleep(left)
        self._last = self._mono()
        self.sent += 1


@dataclass
class Context:
    settings: Settings
    db: Db
    selling: Any
    revenue: Any
    s3: Any = None
    sts: Any = None
    agent: Any = None
    approvals: ApprovalStore | None = None
    now: Callable[[], datetime] = clock.utcnow
    sleep: Callable[[float], None] = time.sleep
    pacer: Pacer = field(default_factory=Pacer)
    fake: Any = None
    inbox: Path | None = None
    showcase: bool = False

    @property
    def attribution_id(self) -> str:
        value = self.db.get_setting("attribution_id")
        if not value:
            raise RuntimeError("No revenue attribution is set. Run: dayseven init --name \"<product>\" --tenancy MULTI_TENANT")
        return value

    @property
    def inbox_dir(self) -> Path:
        return self.inbox or (self.settings.data_dir / "inbox")


def make_live(data_dir: Path | str | None = None, env=None) -> Context:
    """The live context. Reads the key file named in the settings. Never prints it."""
    import os
    from pckit.mcp_client import McpClient
    env = dict(os.environ if env is None else env)
    if data_dir is not None:
        env["PCKIT_DATA_DIR"] = str(data_dir)
    env.setdefault("PCKIT_DATA_DIR", ".dayseven")
    settings = load_settings(SOURCE_PRODUCT, env)
    db = Db(settings.data_dir / "dayseven.db")
    return Context(settings=settings, db=db, selling=aws.client(settings, "partnercentral-selling"),
                   revenue=aws.client(settings, "partnercentral-revenue-measurement"), s3=aws.client(settings, "s3"), sts=aws.client(settings, "sts"),
                   agent=McpClient(settings), approvals=ApprovalStore(settings.data_dir))
