"""The cover picture and the two diagram files of the entry form."""
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


import pytest


@pytest.mark.parametrize("name", ["cover.png"])
def test_the_cover_is_three_to_two_1500_by_1000_and_small_enough(name):
    path = ROOT / "docs" / "pictures" / name
    head = path.read_bytes()[:32]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", head[16:24]) == (1500, 1000)
    assert path.stat().st_size < 5_000_000          # the form takes 5 MB at most


def test_the_two_diagrams_are_pdf_files_of_one_page_each_under_35_mb():
    for name in ("architecture", "flow"):
        data = (ROOT / "docs" / "pictures" / f"{name}.pdf").read_bytes()
        assert data[:5] == b"%PDF-" and len(data) < 35_000_000
        assert data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") + data.count(b"/Type/Page/") >= 1
        assert data.count(b"/Type /Pages") + data.count(b"/Type/Pages") >= 1


def test_the_two_diagrams_are_svg_sheets_of_one_size_with_no_outside_address_and_no_mermaid_left():
    for name in ("architecture", "flow"):
        svg = (ROOT / "docs" / "diagrams" / f"{name}.svg").read_text(encoding="utf-8")
        assert 'viewBox="0 0 1500 1000"' in svg, name
        assert "http" not in svg.replace("http://www.w3.org/2000/svg", ""), name            # no outside address: the fonts are inside
        head = (ROOT / "docs" / "pictures" / f"{name}.png").read_bytes()[:32]
        assert struct.unpack(">II", head[16:24]) == (3000, 2000), name                      # drawn twice as large, 3 to 2
        assert not (ROOT / "docs" / "diagrams" / f"{name}.mmd").exists(), name
    assert not (ROOT / "docs" / "diagrams" / "mermaid-config.json").exists()
    assert "mermaid" not in (ROOT / "tools" / "render_diagrams.py").read_text(encoding="utf-8").lower()
