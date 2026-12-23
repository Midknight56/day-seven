"""The fit measure must be able to fail. These tests break the page on purpose and expect the measure to say so."""
import pytest

from tests.e2e.conftest import check_fit


def test_measure_catches_thin_padding(browser, serve):
    s = serve("day5")
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.goto(f"{s.base}/close/2026-12")
    page.add_style_tag(content="button{padding:2px !important}")
    with pytest.raises(AssertionError, match="padding under 8px"):
        check_fit(page, "broken")
    page.close()


def test_measure_catches_buttons_too_close(browser, serve):
    s = serve("day5")
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.goto(f"{s.base}/close/2026-12")
    page.add_style_tag(content="header.top nav{gap:2px !important}")
    with pytest.raises(AssertionError, match="apart"):
        check_fit(page, "broken")
    page.close()


def test_measure_catches_sideways_scroll(browser, serve):
    s = serve("day5")
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(f"{s.base}/close/2026-12")
    page.add_style_tag(content="body{min-width:900px}")
    with pytest.raises(AssertionError, match="sideways|edge"):
        check_fit(page, "broken")
    page.close()
