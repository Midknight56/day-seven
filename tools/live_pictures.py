"""Pictures of the close card from your own live data folder (default .dayseven). Sends no agent message."""
from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from day_seven import retire
from day_seven.context import make_live
from day_seven.web.app import create_app

OUT = Path(sys.argv[1])
MONTH = sys.argv[2] if len(sys.argv) > 2 else "2026-12"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = make_live()
    with retire.retiring(ctx):   # this tool only reads; the scope closes anything that appears from our side
        _run(ctx)


def _run(ctx) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(ctx, port=port), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--mute-audio"])
        for label, size in (("desktop", (1920, 1080)), ("phone", (390, 844))):
            page = browser.new_page(viewport={"width": size[0], "height": size[1]})
            page.goto(f"http://127.0.0.1:{port}/close/{MONTH}")
            page.screenshot(path=str(OUT / f"close-live-agent-{label}.png"), full_page=True)
            page.close()
        browser.close()
    server.should_exit = True
    print("pictures written")


if __name__ == "__main__":
    main()
