"""Pictures of every page and state, at 1440 and 390 wide, from the running app on invented data.

    python tools/look_pictures.py <folder> [--showcase]

--showcase seeds the same customers without the word "(fictional)" (see DECISIONS 34). The drill picture with
live results uses a small made up file written into a temp folder, only to show how a skipped, stopped and missed
case look. It is not the result of a run.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SIZES = {"desktop": (1440, 900), "phone": (390, 844)}
LONG_READY = ("**What I found**\n- **Listings:** 0 found\n- **Subsidiary connections:** 0 found\n- No Product Code is attached.\n\n"
              "The account is not ready for Revenue Measurement yet.")
LAYOUT_TEST_ROWS_NOT_RESULTS = {     # made up, only to show how a skipped, stopped and missed case look on the drill page: layout test rows, not results
    "_note": "layout test rows, not results","ran": 3, "skipped": 1, "matched": 1, "missed": 1, "results": [
    {"case": "a", "title": "Shares add up to 99.99 percent", "match": True, "predicted_verdict": "OK", "actual_verdict": "OK", "run_live": True},
    {"case": "b", "title": "A share of 0.00 percent", "match": False, "predicted_verdict": "OK", "actual_verdict": "INVALID_VALUE", "run_live": True},
    {"case": "c", "title": "Two deals on one account", "match": None, "error": "RuntimeError: the network dropped", "run_live": True},
    {"case": "d", "title": "A close of 251 rows", "skipped": "needs 251 Launched opportunities, the Sandbox has 5", "match": None, "run_live": False}]}
# (name, scenario, path, extra)
SHOTS = [
    ("months-day5", "day5", "/", None), ("months-sealed", "sealed", "/", None), ("months-none", "none", "/", None),
    ("close-built", "built", "/close/2026-12", None), ("close-checked", "built", "/close/2026-12", "checked"),
    ("close-empty", "empty", "/close/2026-12", None), ("close-day5", "day5", "/close/2026-12", None),
    ("close-day5-agent", "day5", "/close/2026-12", "agent"), ("close-cap", "cap", "/close/2026-12", None),
    ("close-filed", "filed", "/close/2026-12", None), ("close-sealed", "sealed", "/close/2026-12", None),
    ("close-missed", "missed", "/close/2026-12", None), ("close-error", "day5", "/close/2026-12", "error"),
    ("receipt-filed", "filed", "/receipt/2026-12", None), ("receipt-sealed", "sealed", "/receipt/2026-12", None),
    ("receipt-empty", "day5", "/receipt/2026-12", None),
    ("drill", "day5", "/drill", None), ("drill-live", "day5", "/drill", "live"), ("not-found", "day5", "/close/2026-01", None), ("about", "day5", "/about", None),
]


def serve(scenario: str, drill_dir: Path | None):
    from day_seven import demo
    from day_seven.web.app import create_app
    ctx = demo.build_world(Path(tempfile.mkdtemp(prefix="dayseven-look-")), demo.ManualClock(datetime(2026, 12, 3, 12, tzinfo=timezone.utc)))
    if scenario != "none":
        demo.seed_scenario(ctx, scenario)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    kw = {"drill_results": drill_dir / "results.json"} if drill_dir else {}
    server = uvicorn.Server(uvicorn.Config(create_app(ctx, port=port, **kw), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return ctx, server, port


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--showcase" in sys.argv:
        os.environ["DAYSEVEN_SHOWCASE"] = "1"
    out = Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    drill_dir = Path(tempfile.mkdtemp(prefix="dayseven-drill-"))
    shutil.copy(ROOT / "drill" / "results.json", drill_dir / "results.json")
    live_dir = Path(tempfile.mkdtemp(prefix="dayseven-drill-live-"))
    shutil.copy(ROOT / "drill" / "results.json", live_dir / "results.json")
    (live_dir / "results-live.json").write_text(json.dumps(LAYOUT_TEST_ROWS_NOT_RESULTS), encoding="utf-8")
    from day_seven import close
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--mute-audio"])
        for name, scenario, path, extra in SHOTS:
            ctx, server, port = serve(scenario, live_dir if extra == "live" else drill_dir)
            if extra == "checked":
                close.check(ctx, "2026-12")
            if extra == "agent":
                ctx.db.add_note("2026-12", "ready", "2027-01-05T09:00:00+00:00", "s1", LONG_READY)
                ctx.db.add_note("2026-12", "crosscheck", "2027-01-05T09:01:00+00:00", "s1", "O16579401 is Launched.\nO16579402 is Launched.")
            for label, (w, h) in SIZES.items():
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(f"http://127.0.0.1:{port}{path}")
                if extra == "error":
                    page.get_by_test_id("approver").fill("Pat Owner")
                    page.get_by_test_id("confirm-month").fill("2026-11")
                    page.get_by_test_id("approve-button").click()
                    page.wait_for_selector("[data-testid=error]")
                page.wait_for_timeout(150)
                page.screenshot(path=str(out / f"{name}-{label}.png"), full_page=True)
                page.close()
            server.should_exit = True
        browser.close()
    print(f"{len(list(out.glob('*.png')))} pictures in {out}")


if __name__ == "__main__":
    main()
