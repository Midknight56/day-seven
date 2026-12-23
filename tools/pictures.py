"""One real picture of every page, at 1920x1080 and at a phone size, from the running app with the demo data."""
from __future__ import annotations

import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from day_seven import demo
from day_seven.web.app import create_app

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("pictures")
SIZES = {"desktop": (1920, 1080), "phone": (390, 844)}
# (file name, scenario, path)
SHOTS = [("close-built", "built", "/close/2026-12"), ("close-empty", "empty", "/close/2026-12"), ("months-day5", "day5", "/"), ("close-day5", "day5", "/close/2026-12"), ("close-cap", "cap", "/close/2026-12"),
         ("close-missed", "missed", "/close/2026-12"), ("close-filed", "filed", "/close/2026-12"),
         ("receipt-filed", "filed", "/receipt/2026-12"), ("months-sealed", "sealed", "/"), ("drill", "day5", "/drill")]


def serve(scenario: str):
    ctx = demo.build_world(Path(tempfile.mkdtemp(prefix="dayseven-pic-")), demo.ManualClock(datetime(2026, 12, 3, 12, tzinfo=timezone.utc)))
    demo.seed_scenario(ctx, scenario)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(ctx, port=port), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server, port


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--mute-audio"])
        servers: dict[str, tuple] = {}
        for name, scenario, path in SHOTS:
            if scenario not in servers:
                servers[scenario] = serve(scenario)
            port = servers[scenario][1]
            for label, (w, h) in SIZES.items():
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(f"http://127.0.0.1:{port}{path}")
                page.screenshot(path=str(OUT / f"{name}-{label}.png"), full_page=True)
                page.close()
        browser.close()
        for server, _ in servers.values():
            server.should_exit = True
    print(f"{len(list(OUT.glob('*.png')))} pictures in {OUT}")


if __name__ == "__main__":
    main()
