"""The try-it folder, opened from disk in a browser that may not use the network."""
import re
from urllib.parse import urljoin

import pytest

from tests.e2e.test_no_cut_words import CUT
from tools import build_try_it as T

SIZES = {"laptop": (1366, 768), "desktop": (1920, 1080), "phone": (390, 844)}
NAMES = ["index.html", *[f"step-{n}.html" for n in range(2, 10)], "about.html", "drill.html"]
SEEN = {"cells": 0, "tokens": 0}


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    out = tmp_path_factory.mktemp("tryit") / "try-it"
    T.build(out)
    return out


def open_page(browser, folder, name, size, requests):
    page = browser.new_page(viewport={"width": SIZES[size][0], "height": SIZES[size][1]})
    page.on("request", lambda r: requests.append(r.url))
    page.goto((folder / name).as_uri())
    page.wait_for_load_state("load")
    return page


def test_the_walk_opens_offline_and_no_request_leaves_the_folder(browser, folder):
    requests = []
    ctx = browser.new_context(viewport={"width": 1366, "height": 768}, offline=True)
    page = ctx.new_page()
    page.set_default_timeout(4000)
    page.on("request", lambda r: requests.append(r.url))
    page.goto((folder / "index.html").as_uri())
    assert page.get_by_test_id("walk").inner_text().startswith("Step 1 of 9.")
    for n in range(2, 10):
        page.get_by_test_id("walk-next").click()
        page.wait_for_url(re.compile(rf"step-{n}\.html"))
    assert requests and all(u.startswith("file:///") for u in requests), [u for u in requests if not u.startswith("file:///")]
    ctx.close()


def test_the_walk_can_be_done_with_the_apps_own_buttons(browser, folder):
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.goto((folder / "index.html").as_uri())
    page.get_by_test_id("build-button").click()
    page.wait_for_url(re.compile(r"step-2\.html"))
    assert page.get_by_test_id("state").inner_text() == "Sheet built"
    page.get_by_test_id("check-button").click()
    page.wait_for_url(re.compile(r"step-3\.html"))
    assert page.get_by_test_id("finding-CAP").count() == 1 and page.get_by_test_id("approve-button").is_disabled()
    page.get_by_test_id("check-button").click()
    page.wait_for_url(re.compile(r"step-4\.html"))
    page.get_by_test_id("send-button").click()
    page.wait_for_url(re.compile(r"step-5\.html"))
    assert page.get_by_test_id("approver").input_value() == "Pat Owner"
    page.get_by_test_id("approve-button").click()
    page.wait_for_url(re.compile(r"step-6\.html"))
    assert page.get_by_test_id("stamp").inner_text().strip() == "FILED"
    page.get_by_test_id("receipt-link").click()
    page.wait_for_url(re.compile(r"step-7\.html"))
    page.close()


@pytest.mark.parametrize("name", NAMES)
def test_no_control_is_dead(browser, folder, name):
    """Every control that is switched on goes to another saved page, or to another place on the same page."""
    page = open_page(browser, folder, name, "laptop", [])
    here = page.url
    count = page.evaluate("""() => [...document.querySelectorAll('a[href], button[type=submit], input[type=file]')]
        .filter(e => e.offsetParent !== null && !e.disabled).length""")
    assert count > 0, name
    for i in range(count):
        page.goto(here)
        el = page.locator("a[href], button[type=submit], input[type=file]:not([disabled])").filter(visible=True).nth(i)
        if not el.is_enabled():
            continue
        if el.get_attribute("type") == "file":
            continue        # choosing a file shows its name: checked in its own test
        before = page.url
        href = el.get_attribute("href")
        el.click()
        page.wait_for_load_state("load")
        if href is not None:                 # a link must land on the page it names (a link to the page itself reloads it)
            assert page.url.split("#")[0] == urljoin(before, href).split("#")[0], f"{name}: {href} went to {page.url}"
        else:                                # a button must take the person to another saved page
            assert page.url.split("?")[0] != before.split("?")[0], f"{name}: a button that does nothing"
    page.close()


def test_choosing_a_file_shows_its_whole_name(browser, folder, tmp_path):
    f = tmp_path / "usage-2026-12.csv"
    f.write_text("a,b\n", encoding="utf-8")
    page = open_page(browser, folder, "index.html", "laptop", [])
    page.get_by_test_id("build-file").set_input_files(str(f))
    assert page.get_by_test_id("file-name").inner_text() == "Chosen: usage-2026-12.csv"
    page.close()


@pytest.mark.parametrize("size", list(SIZES))
@pytest.mark.parametrize("name", NAMES)
def test_no_word_is_cut_and_nothing_runs_sideways(browser, folder, name, size):
    page = open_page(browser, folder, name, size, [])
    got = page.evaluate(CUT)
    SEEN["cells"] += got["cells"]; SEEN["tokens"] += got["tokens"]
    assert got["bad"] == [], got["bad"]
    width = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], (name, size, width)
    page.close()


def test_the_cut_word_test_measured_something():
    assert SEEN["cells"] > 50 and SEEN["tokens"] > 200, SEEN


@pytest.mark.parametrize("name", NAMES)
def test_a_page_loads_in_under_two_seconds_with_both_fonts(browser, folder, name):
    page = open_page(browser, folder, name, "laptop", [])
    ms = page.evaluate("performance.timing.domContentLoadedEventEnd - performance.timing.navigationStart")
    assert 0 < ms < 2000, (name, ms)
    page.evaluate("document.fonts.ready")
    fonts = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    assert "Source Serif 4" in fonts and "Source Sans 3" in fonts, fonts
    page.close()
