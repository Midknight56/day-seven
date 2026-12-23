"""Every page at 390 wide: no cut text, no sideways scroll, no touch target under 44 px."""
import pytest

from tests.e2e.conftest import VIEWPORTS, Watch, check_fit, check_phone

LONG = ("**What I found**\n- **Listings:** 0 found. See https://us-east-1.console.aws.amazon.com/partnercentral/analytics/attributed-revenue now\n"
        "- second\n\n" + "\n\n".join(f"Line {i} of a long answer that goes on and on for a while." for i in range(14)) +
        "\n\n1. one\n2. two <script>alert(1)</script>")
PAGES = [("built", "/close/2026-12"), ("empty", "/close/2026-12"), ("day5", "/"), ("day5", "/close/2026-12"), ("cap", "/close/2026-12"), ("filed", "/close/2026-12"),
         ("filed", "/receipt/2026-12"), ("missed", "/close/2026-12"), ("sealed", "/"), ("day5", "/drill"),
         ("day5", "/close/2026-01"), ("day5", "/about")]  # the close 2026-01 is a 404 page


@pytest.mark.parametrize("scenario,path", PAGES, ids=[f"{s}{p}" for s, p in PAGES])
def test_phone_page_is_clean(browser, serve, scenario, path):
    s = serve(scenario)
    if path == "/close/2026-12":
        s.ctx.db.add_note("2026-12", "ready", "2027-01-05T09:00:00+00:00", "s1", LONG)
        s.ctx.db.add_note("2026-12", "crosscheck", "2027-01-05T09:01:00+00:00", "s1", "O16579401 is Launched.\n" * 4)
    page = browser.new_page(viewport={"width": 390, "height": 844})
    watch = Watch(page)
    page.goto(f"{s.base}{path}")
    check_phone(page, path)
    if path not in ("/close/2026-01",):
        check_fit(page, path)
    assert [e for e in watch.errors if "404" not in e] == []
    page.close()
