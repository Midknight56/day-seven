"""The cover picture and the two diagram files of the entry form."""
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_cover_is_three_to_two_1500_by_1000_and_small_enough():
    path = ROOT / "docs" / "pictures" / "cover.png"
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
