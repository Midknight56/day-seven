"""`dayseven serve` runs tick by itself, and tick reads a Cost Explorer file as well as the Day Seven layout."""
import threading
import time
from datetime import datetime, timezone

import pytest

from day_seven import cli, close, demo, usage
from day_seven.ticker import Ticker

DEC = "2026-12"
COST_EXPLORER = ("Linked account,123456789012,210987654321,\n"
                 "Linked account name,Harbour Loom Textiles ($),Northgate Freight ($),Total costs ($)\n"
                 "Linked account total,100,50,150\n"
                 "2026-12-01,100,50,150\n")


def test_the_layout_is_read_from_the_first_line(tmp_path):
    tenant = tmp_path / "a.csv"
    tenant.write_text((demo.DEMO_DIR / "usage-2026-12.csv").read_text(encoding="utf-8"), encoding="utf-8")
    cost = tmp_path / "b.csv"
    cost.write_text("\ufeff" + COST_EXPLORER, encoding="utf-8")
    assert isinstance(usage.open_source(tenant), usage.TenantCsv)
    assert isinstance(usage.open_source(cost), usage.CostExplorerCsv)
    odd = tmp_path / "c.csv"
    odd.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="first line"):
        usage.open_source(odd)


def test_tick_builds_the_close_from_a_cost_explorer_file_waiting_in_the_inbox(world):
    world.now.t = datetime(2027, 1, 3, 9, 0, tzinfo=timezone.utc)
    world.inbox_dir.mkdir(parents=True, exist_ok=True)
    (world.inbox_dir / f"usage-{DEC}.csv").write_text(COST_EXPLORER, encoding="utf-8")
    result = close.tick(world)
    assert any("Built the close for 2026-12" in a for a in result.actions)
    assert world.db.get_close(DEC)["state"] == "sheet_built"


def test_a_file_tick_cannot_read_is_said_and_does_not_stop_the_other_work(world):
    world.now.t = datetime(2027, 1, 3, 9, 0, tzinfo=timezone.utc)
    world.inbox_dir.mkdir(parents=True, exist_ok=True)
    (world.inbox_dir / f"usage-{DEC}.csv").write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    result = close.tick(world)
    assert any("could not be read" in a for a in result.actions)
    assert world.db.get_close(DEC) is None


def test_the_ticker_runs_once_at_the_start_and_then_every_interval_and_stops():
    count, said = [0], []
    done = threading.Event()

    class Result:
        actions, alarms = ["did something"], []

    def tick(_ctx):
        count[0] += 1
        if count[0] >= 3:
            done.set()
        return Result()

    ticker = Ticker(object(), every_seconds=0.05, tick=tick, say=said.append)
    ticker.start()
    assert count[0] == 1                       # once at the start, before the first wait
    assert done.wait(2)
    ticker.stop()
    stopped_at = count[0]
    time.sleep(0.2)
    assert count[0] == stopped_at
    assert "did something" in said


def test_a_tick_that_fails_is_said_in_masked_words_and_the_ticker_goes_on():
    said, count = [], [0]

    def tick(_ctx):
        count[0] += 1
        raise RuntimeError("AWS said no for account 123456789012")

    ticker = Ticker(object(), every_seconds=0.05, tick=tick, say=said.append)
    ticker.start()
    time.sleep(0.3)
    ticker.stop()
    assert count[0] >= 2
    assert said and "RuntimeError" in said[0] and "123456789012" not in said[0]


def test_serve_starts_the_ticker_for_a_real_close_and_never_for_a_demo(world, monkeypatch):
    import uvicorn
    started = []

    class Spy:
        def __init__(self, ctx, **kw):
            started.append(kw.get("every_seconds", 3600.0))

        def start(self):
            started.append("start")

        def stop(self):
            started.append("stop")

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    monkeypatch.setattr(cli, "Ticker", Spy)
    assert cli.main(["serve", "--port", "8799"], ctx_factory=lambda a: world) == 0
    assert started == [3600.0, "start", "stop"]
    started.clear()
    assert cli.main(["serve", "--demo", "day5", "--port", "8799"]) == 0
    assert started == []
