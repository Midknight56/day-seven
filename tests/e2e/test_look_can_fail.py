"""The look checks must be able to fail. Each test breaks the page on purpose and expects the check to say so."""
import re

from tests.e2e.test_look import CONTRAST, SEAL_CLEAR, TILE_FIT, SIZES, marker_error, open_page


def test_contrast_check_catches_pale_text(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    page.add_style_tag(content=".muted, .sub { color: #B9B19A !important }")
    assert page.evaluate(CONTRAST)["bad"], "pale text got through"
    page.close()


def test_contrast_check_catches_a_pale_upcoming_tile(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    page.add_style_tag(content=".day-box[data-state=empty] { color: #D9D0B8 !important }")
    assert any("Upcoming" in b or "6" in b for b in page.evaluate(CONTRAST)["bad"])
    page.close()


def test_tile_check_catches_clipping_and_a_broken_row(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    page.add_style_tag(content=".day-box { height: 40px !important }")
    assert page.evaluate(TILE_FIT)
    page.close()
    page, _ = open_page(browser, s, "/close/2026-12", "phone")
    page.add_style_tag(content=".days { display: flex !important; flex-wrap: wrap } .day-box { flex: 0 0 120px }")
    assert any("not in one row" in b for b in page.evaluate(TILE_FIT))
    page.close()


def test_tile_check_catches_a_wrapped_word(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "phone")
    page.add_style_tag(content=".day-box[data-state=today] .day-cap { width: 20px !important; word-break: break-all }")
    assert any("wraps" in b or "sticks out" in b for b in page.evaluate(TILE_FIT))
    page.close()


def test_seal_check_catches_a_seal_on_top_of_text(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    page.add_style_tag(content=".seal { transform: translateY(150px) }")
    assert any("covers" in b for b in page.evaluate(SEAL_CLEAR))
    page.close()


def test_marker_check_catches_a_marker_in_the_wrong_place(browser, serve):
    s = serve("day5")
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    assert marker_error(page, s)[1] <= 1.5
    page.add_style_tag(content=".lock-track > svg { transform: translateX(120px) }")
    assert marker_error(page, s)[1] > 50
    page.close()


def test_showcase_check_can_fail(browser, serve):
    s = serve("day5")                                   # no switch: the names still carry the tag
    page, _ = open_page(browser, s, "/close/2026-12", "desktop")
    assert re.search(r"fictional|demo", page.content(), flags=re.I)
    page.close()
