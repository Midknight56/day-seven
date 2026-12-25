"""Run `tick` once at the start and then every hour while `dayseven serve` runs. Never in a demo, whose clock stands still."""
from __future__ import annotations

import threading
from collections.abc import Callable

from pckit import redact

from . import close


class Ticker:
    def __init__(self, ctx, every_seconds: float = 3600.0, tick: Callable = close.tick, say: Callable[[str], None] = print):
        self.ctx, self.every, self.tick, self.say = ctx, every_seconds, tick, say
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> None:
        try:
            result = self.tick(self.ctx)
        except Exception as exc:        # a failed tick is said and the next one still runs
            self.say(f"Tick stopped: {type(exc).__name__}: {redact.mask_text(str(exc))[:200]}")
            return
        for action in result.actions:
            self.say(action)
        for alarm in result.alarms:
            self.say(f"ALARM day {alarm.day}: {alarm.message}")

    def start(self) -> None:
        self.run_once()
        self._thread = threading.Thread(target=self._loop, name="dayseven-tick", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.every):
            self.run_once()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
