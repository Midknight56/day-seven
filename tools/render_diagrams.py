"""Render docs/diagrams/*.mmd to docs/pictures/*.png and *.pdf in the same cream, navy and seal red as the pages.

    python tools/render_diagrams.py

Needs node (npx) and the Chromium that Playwright holds. Nothing is downloaded except the mermaid command line tool
the first time (free, open source). The font is the one the pages use, read from the repo and written into a
temporary style sheet, so the pictures do not depend on a font installed on the PC.
"""
from __future__ import annotations

import base64
import glob
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "src" / "day_seven" / "web" / "static" / "fonts" / "SourceSans3-variable.woff2"
NAMES = ["architecture", "flow"]


def chromium() -> str:
    hits = sorted(glob.glob(str(Path.home() / "AppData" / "Local" / "ms-playwright" / "chromium-*" / "chrome-win64" / "chrome.exe")))
    if not hits:
        raise SystemExit("No Playwright Chromium found. Run: python -m playwright install chromium")
    return hits[-1]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="dayseven-diagrams-"))
    css = tmp / "diagram.css"
    data = base64.b64encode(FONT.read_bytes()).decode()
    css.write_text('@font-face { font-family: "Source Sans 3"; src: url("data:font/woff2;base64,%s") format("woff2"); font-weight: 200 900; }\n'
                   'html, body { background: #F3ECD9 !important; }\n'
                   '.node rect, .node polygon, .node path { stroke-width: 1.5px; }\n'
                   '.cluster-label span, .cluster-label text { font-weight: 700; }\n' % data, encoding="utf-8")
    pup = tmp / "puppeteer.json"
    pup.write_text(json.dumps({"executablePath": chromium(), "args": ["--no-sandbox"]}), encoding="utf-8")
    for name in NAMES:
        cmd = ["npx", "-y", "@mermaid-js/mermaid-cli", "-p", str(pup), "-c", str(ROOT / "docs" / "diagrams" / "mermaid-config.json"), "-C", str(css),
               "-i", str(ROOT / "docs" / "diagrams" / f"{name}.mmd"), "-o", str(ROOT / "docs" / "pictures" / f"{name}.png"),
               "--size", "1920", "-b", "#F3ECD9", "-q"]
        code = subprocess.run(cmd, shell=True).returncode
        if code:
            return code
        pdf = cmd[:cmd.index("-o") + 1] + [str(ROOT / "docs" / "pictures" / f"{name}.pdf")] + cmd[cmd.index("-o") + 2:]   # the PDF is one page, fitted to the diagram
        code = subprocess.run(pdf, shell=True).returncode
        if code:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
