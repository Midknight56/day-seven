"""Make docs/pictures/cover.png (1500 x 1000, 3 to 2) from the app's own look and its own page.

    python tools/make_cover.py

The main screen on the cover is a picture of the app's filed month, saved from the try-it walk. The words and the seal are drawn
with the app's own styles and fonts. Nothing is downloaded and nothing leaves the PC.
"""
from __future__ import annotations

import base64
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "pictures" / "cover.png"

PAGE = """<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="assets/app.css">
<style>
html, body { margin: 0; width: 1500px; height: 1000px; overflow: hidden; }
body { background-color: var(--paper); position: relative; }
.rule { position: absolute; left: 56px; top: 0; bottom: 0; width: 8px; border-left: 2px solid var(--seal); border-right: 1px solid var(--seal); opacity: .6; }
.copy { position: absolute; left: 110px; top: 190px; width: 520px; }
.who { font: 700 26px/1 var(--font-sans); letter-spacing: .14em; color: var(--seal); margin: 0 0 22px; }
.name { font: 800 150px/1 var(--font-serif); margin: 0 0 34px; color: var(--ink); }
.line { font: 500 44px/1.22 var(--font-sans); margin: 0; color: var(--ink); }
.days { display: flex; gap: 12px; margin-top: 56px; }
.days i { width: 34px; height: 34px; border: 3px solid var(--ink); border-radius: 4px; display: block; }
.days i:last-child { border-color: var(--seal); }
.screen { position: absolute; left: 668px; top: 200px; width: 790px; border: 3px solid var(--ink); border-radius: 14px; overflow: hidden;
  background: var(--card); box-shadow: 0 30px 50px -28px rgba(21, 35, 62, .6); }
.screen img { display: block; width: 790px; }
</style>
<div class="rule"></div>
<div class="copy"><p class="who">FOR AWS PARTNER TEAMS</p><h1 class="name">Day Seven</h1>
<p class="line">Close last month's revenue split before day 7 ends.</p><div class="days"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
<div class="screen"><img alt="" src="data:image/png;base64,%(shot)s"></div>
"""


def main() -> int:
    from playwright.sync_api import sync_playwright

    from tools import build_try_it
    work = Path(tempfile.mkdtemp(prefix="dayseven-cover-"))
    build_try_it.build(work / "walk")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--mute-audio"])
        shot = browser.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=1)
        shot.goto((work / "walk" / "step-6.html").as_uri())
        shot.wait_for_timeout(300)
        png = work / "main-screen.png"
        box = shot.locator("main").first.bounding_box()
        shot.screenshot(path=str(png), clip={"x": box["x"], "y": box["y"], "width": box["width"], "height": 560})   # the page without the walk bar: the tiles, the shares and the seal
        shot.close()
        html = work / "walk" / "cover.html"
        html.write_text(PAGE.replace("%(shot)s", base64.b64encode(png.read_bytes()).decode()), encoding="utf-8")
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, device_scale_factor=1)
        page.goto(html.as_uri())
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT))
        browser.close()
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
