"""Browser tests: headless, one at a time, silent. They read free memory first (floor 8 GB)."""
from __future__ import annotations

import ctypes
import re
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import uvicorn

from day_seven import demo
from day_seven.web.app import create_app

VIEWPORTS = {"laptop": (1366, 768), "desktop": (1920, 1080), "phone": (390, 844)}


def meminfo_gb(text: str) -> float:
    """Linux: the MemAvailable line of /proc/meminfo, in gigabytes."""
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024 / 2**30
    raise ValueError("no MemAvailable line")


def vm_stat_gb(text: str) -> float:
    """macOS: free, inactive and speculative pages from `vm_stat`, in gigabytes."""
    page = int(re.search(r"page size of (\d+) bytes", text).group(1))
    pages = sum(int(m.group(1)) for m in re.finditer(r"Pages (?:free|inactive|speculative):\s+(\d+)\.", text))
    return pages * page / 2**30


def free_gb() -> float:
    """Free memory in gigabytes. When this machine cannot say, answer infinity: the tests then run."""
    try:
        if sys.platform == "win32":
            class Mem(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                            ("ext", ctypes.c_ulonglong)]
            m = Mem(); m.l = ctypes.sizeof(Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return float(m.avail / 2**30)
        if sys.platform == "darwin":
            return float(vm_stat_gb(subprocess.run(["vm_stat"], capture_output=True, text=True, check=True).stdout))
        return float(meminfo_gb(Path("/proc/meminfo").read_text(encoding="utf-8")))
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return float("inf")


@pytest.fixture(scope="session")
def browser():
    if free_gb() < 8:
        pytest.skip("Less than 8 GB of memory is free. Browser tests wait.")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--mute-audio"])
        make_page = b.new_page

        def new_page(*args, **kwargs):        # a wrong page fails in 4 seconds, not 30
            page = make_page(*args, **kwargs)
            page.set_default_timeout(4000)
            return page
        b.new_page = new_page
        yield b
        b.close()


class Served:
    def __init__(self, ctx, port):
        self.ctx, self.port = ctx, port
        self.base = f"http://127.0.0.1:{port}"


@pytest.fixture
def serve(tmp_path):
    servers = []

    def start(scenario: str) -> Served:
        ctx = demo.build_world(tmp_path / scenario, demo.ManualClock(datetime(2026, 12, 3, 12, tzinfo=timezone.utc)))
        if scenario == "none":                      # no close yet: only the clock of day 5
            ctx.now.t = datetime(2027, 1, 5, 9, tzinfo=timezone.utc)
        else:
            demo.seed_scenario(ctx, scenario)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(ctx, port=port), host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        servers.append(server)
        return Served(ctx, port)

    yield start
    for server in servers:
        server.should_exit = True


MEASURE = """() => {
  const vw = document.documentElement.clientWidth;
  const els = [...document.querySelectorAll('button, a.button, header.top nav a')].filter(e => e.offsetParent !== null);
  const rects = els.map(e => ({e, r: e.getBoundingClientRect(), cs: getComputedStyle(e)}));
  const bad = [];
  for (const {e, r, cs} of rects) {
    const name = (e.getAttribute('data-testid') || e.textContent.trim()).slice(0, 30);
    if (parseFloat(cs.paddingLeft) < 8 || parseFloat(cs.paddingRight) < 8 || parseFloat(cs.paddingTop) < 8 || parseFloat(cs.paddingBottom) < 8) bad.push(name + ': padding under 8px');
    if (r.left < 16 || vw - r.right < 16) bad.push(name + ': closer than 16px to the screen edge');
    if (e.scrollWidth > e.clientWidth + 1) bad.push(name + ': text overflows its button');
  }
  for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
    const a = rects[i].r, b = rects[j].r;
    const dx = Math.max(b.left - a.right, a.left - b.right, 0), dy = Math.max(b.top - a.bottom, a.top - b.bottom, 0);
    const gap = Math.hypot(dx, dy);
    if (gap < 12) bad.push('buttons ' + (rects[i].e.textContent.trim().slice(0,20)) + ' and ' + (rects[j].e.textContent.trim().slice(0,20)) + ' are ' + Math.round(gap) + 'px apart');
  }
  return {bad, scrollW: document.documentElement.scrollWidth, vw};
}"""


class Watch:
    """Collects console errors and page errors. The test fails if there is one."""

    def __init__(self, page):
        self.errors = []
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.errors.append(str(e)))


def check_fit(page, label: str) -> None:
    result = page.evaluate(MEASURE)
    assert result["bad"] == [], f"{label}: {result['bad']}"
    assert result["scrollW"] <= result["vw"], f"{label}: the page scrolls sideways ({result['scrollW']} > {result['vw']})"


PHONE_AUDIT = """() => {
  const vw = document.documentElement.clientWidth, bad = [];
  const name = e => (e.getAttribute('data-testid') || e.textContent.trim()).slice(0, 28);
  document.querySelectorAll('a, button, input, select, textarea').forEach(e => {
    if (e.offsetParent === null) return;
    const r = e.getBoundingClientRect();
    if (r.height < 43.5 || r.width < 43.5) bad.push('touch target under 44px: ' + name(e) + ' (' + Math.round(r.width) + 'x' + Math.round(r.height) + ')');
  });
  document.querySelectorAll('body *').forEach(e => {
    if (e.offsetParent === null && getComputedStyle(e).position !== 'fixed') return;
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (r.width > 0 && (r.right > vw + 1 || r.left < -1)) bad.push('outside the screen: ' + e.tagName + ' ' + name(e));
    if (cs.overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 1) bad.push('cut text: ' + e.tagName + ' ' + name(e));
    if (cs.textOverflow === 'ellipsis' && e.type !== 'file') bad.push('ellipsis hides text: ' + e.tagName + ' ' + name(e));
  });
  if (document.documentElement.scrollWidth > vw) bad.push('the page scrolls sideways');
  return bad;
}"""


def check_phone(page, label: str) -> None:
    bad = page.evaluate(PHONE_AUDIT)
    assert bad == [], f"{label}: {bad}"
