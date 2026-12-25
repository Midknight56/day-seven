"""Turn docs/diagrams/architecture.svg and flow.svg into docs/pictures/*.png (3000 x 2000) and *.pdf (one page, 1500 x 1000).

    python tools/render_diagrams.py

The two drawings are SVG files of one sheet each (1500 x 1000) with their fonts inside and no outside address. This script only needs the
Chromium that Playwright holds (python -m playwright install chromium). Nothing is downloaded.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ["architecture", "flow"]


def picture_from_svg(svg: Path, png: Path, pdf: Path) -> None:
    """Write the picture (drawn twice as large) and its one page PDF from one SVG sheet of 1500 x 1000."""
    from playwright.sync_api import sync_playwright
    page_html = ("<!doctype html><style>@page { size: 1500px 1000px; margin: 0 } body { margin: 0 } svg { display: block }</style>"
                 + svg.read_text(encoding="utf-8"))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, device_scale_factor=2)
        page.set_content(page_html)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        page.screenshot(path=str(png))
        page.pdf(path=str(pdf), width="1500px", height="1000px", print_background=True, page_ranges="1")
        browser.close()


def main() -> int:
    for name in NAMES:
        picture_from_svg(ROOT / "docs" / "diagrams" / f"{name}.svg", ROOT / "docs" / "pictures" / f"{name}.png", ROOT / "docs" / "pictures" / f"{name}.pdf")
        print(f"{name}: docs/pictures/{name}.png and .pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
