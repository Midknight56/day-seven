import re

import pytest

from day_seven import filing
from tests.e2e.conftest import VIEWPORTS, Watch, check_fit

DEC = "2026-12"


def new_page(browser, size):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]})
    page = ctx.new_page()
    return ctx, page, Watch(page)


@pytest.mark.parametrize("size", VIEWPORTS.values(), ids=VIEWPORTS.keys())
def test_e2e_close_happy(browser, serve, size):
    s = serve("day5")
    bctx, page, watch = new_page(browser, size)
    page.goto(f"{s.base}/")
    assert "Closing 2026-12" in page.content()
    assert page.get_by_test_id("day-box-5").get_attribute("data-state") == "today"
    check_fit(page, "home")
    page.goto(f"{s.base}/close/{DEC}")
    assert page.get_by_test_id("state").inner_text() == "Waiting for approval"
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", page.content())
    assert page.get_by_test_id("approve-button").is_enabled()
    check_fit(page, "close")
    page.get_by_test_id("approver").fill("Pat Owner")
    page.get_by_test_id("confirm-month").fill(DEC)
    page.get_by_test_id("approve-button").click()
    page.wait_for_selector("[data-testid=approved-by]")
    assert s.ctx.db.get_close(DEC)["state"] == "approved"
    filing.file(s.ctx, DEC)
    page.reload()
    assert page.get_by_test_id("state").inner_text() == "Filed"
    assert page.get_by_test_id("stamp").inner_text() == "FILED"
    page.get_by_test_id("receipt-link").click()
    page.wait_for_selector("[data-testid=margin]")
    assert "hours before the lock" in page.get_by_test_id("margin").inner_text()
    check_fit(page, "receipt")
    assert watch.errors == []
    bctx.close()


def test_e2e_wrong_month_shows_an_error(browser, serve):
    s = serve("day5")
    bctx, page, watch = new_page(browser, (1366, 768))
    page.goto(f"{s.base}/close/{DEC}")
    page.get_by_test_id("approver").fill("Pat Owner")
    page.get_by_test_id("confirm-month").fill("2027-01")
    page.get_by_test_id("approve-button").click()
    page.wait_for_selector("[data-testid=error]")
    assert "type the month" in page.get_by_test_id("error").inner_text()
    assert s.ctx.db.get_close(DEC)["state"] == "awaiting_approval"
    # the only console message allowed is the browser's note about the 400 answer
    assert [e for e in watch.errors if "400" not in e] == []
    bctx.close()


@pytest.mark.parametrize("size", [VIEWPORTS["desktop"], VIEWPORTS["phone"]], ids=["desktop", "phone"])
def test_e2e_cap_blocks_approval(browser, serve, size):
    s = serve("cap")
    bctx, page, watch = new_page(browser, size)
    page.goto(f"{s.base}/close/{DEC}")
    assert page.get_by_test_id("finding-CAP").is_visible()
    assert page.get_by_test_id("approve-button").is_disabled()
    assert page.get_by_test_id("blocked").is_visible()
    check_fit(page, "cap")
    assert watch.errors == []
    bctx.close()


def test_e2e_after_lock_shows_missed(browser, serve):
    s = serve("missed")
    bctx, page, watch = new_page(browser, (1366, 768))
    page.goto(f"{s.base}/close/{DEC}")
    assert page.get_by_test_id("state").inner_text() == "Missed"
    assert "locked" in page.get_by_test_id("hours-left").inner_text().lower()
    assert page.locator("[data-testid^=day-box-][data-state=done]").count() == 7
    assert page.get_by_test_id("approve-button").count() == 0
    page.goto(f"{s.base}/")
    assert page.get_by_test_id(f"state-{DEC}").inner_text() == "Missed"
    assert watch.errors == []
    bctx.close()


def test_e2e_sealed_month_has_the_stamp(browser, serve):
    s = serve("sealed")
    bctx, page, watch = new_page(browser, (1920, 1080))
    page.goto(f"{s.base}/")
    assert page.get_by_test_id(f"stamp-{DEC}").inner_text() == "SEALED"
    assert watch.errors == []
    bctx.close()


def test_e2e_phone_card_fits(browser, serve):
    s = serve("day5")
    bctx, page, watch = new_page(browser, VIEWPORTS["phone"])
    for path in ("/", f"/close/{DEC}", "/drill"):
        page.goto(f"{s.base}{path}")
        check_fit(page, path)
    assert watch.errors == []
    bctx.close()


@pytest.mark.parametrize("size", [VIEWPORTS["desktop"], VIEWPORTS["phone"]], ids=["desktop", "phone"])
def test_e2e_a_person_can_close_a_month_without_the_command_line(browser, serve, size):
    s = serve("built")
    bctx, page, watch = new_page(browser, size)
    page.goto(f"{s.base}/close/{DEC}")
    assert page.get_by_test_id("send-button").is_disabled()
    check_fit(page, "built")
    page.get_by_test_id("check-button").click()
    page.wait_for_selector("[data-testid=no-findings]")
    assert s.ctx.db.get_close(DEC)["state"] == "checked"
    page.get_by_test_id("send-button").click()
    page.wait_for_selector("[data-testid=approve-button]:not([disabled])")
    page.get_by_test_id("approver").fill("Pat Owner")
    page.get_by_test_id("confirm-month").fill(DEC)
    page.get_by_test_id("approve-button").click()
    page.wait_for_selector("[data-testid=approved-by]")
    assert s.ctx.db.get_close(DEC)["state"] == "approved"
    assert "dayseven " not in page.content().lower()
    assert watch.errors == []
    bctx.close()


def test_e2e_agent_text_is_readable_and_never_runs(browser, serve):
    s = serve("day5")
    s.ctx.db.add_note(DEC, "ready", "2027-01-05T09:00:00+00:00", "s1",
                      "**Not ready**\n- **Listings:** 0 found\n- second\n\nSee https://example.com/x\n\n<script>window.__pwned = 1</script>")
    bctx, page, watch = new_page(browser, (1366, 768))
    page.goto(f"{s.base}/close/{DEC}")
    box = page.get_by_test_id("agent-ready-text")
    assert box.locator("strong").first.inner_text() == "Not ready"
    assert box.locator("li").count() == 2
    assert box.locator("a").first.get_attribute("href") == "https://example.com/x"
    assert "<script>window.__pwned" in box.inner_text()      # shown as text
    assert page.evaluate("window.__pwned") is None            # and never run
    assert watch.errors == []
    bctx.close()


def test_e2e_long_agent_answer_has_show_all(browser, serve):
    s = serve("day5")
    s.ctx.db.add_note(DEC, "ready", "2027-01-05T09:00:00+00:00", "s1",
                      "\n\n".join(f"Line number {i} of the answer." for i in range(30)))
    bctx, page, watch = new_page(browser, (1366, 768))
    page.goto(f"{s.base}/close/{DEC}")
    assert page.get_by_text("Line number 29 of the answer.").is_hidden()
    page.get_by_text("Show all", exact=False).click()
    assert page.get_by_text("Line number 29 of the answer.").is_visible()
    bctx.close()


def test_e2e_build_from_the_page(browser, serve, tmp_path):
    s = serve("day5")
    for m in (DEC,):
        pass
    bctx, page, watch = new_page(browser, (1366, 768))
    from day_seven import demo
    page.goto(f"{s.base}/")
    page.get_by_test_id("build-month").fill("2027-01")
    page.get_by_test_id("build-file").set_input_files(str(demo.DEMO_DIR / "usage-2027-01.csv"))
    page.get_by_test_id("build-button").click()
    page.wait_for_url(f"{s.base}/close/2027-01")
    assert page.get_by_test_id("state").inner_text() == "Sheet built"
    assert watch.errors == []
    bctx.close()


def test_e2e_empty_close_says_why(browser, serve):
    s = serve("empty")
    bctx, page, watch = new_page(browser, (1366, 768))
    page.goto(f"{s.base}/close/{DEC}")
    assert ("No Launched or Committed deals exist yet, so there is nothing to share out. "
            "The 5 usage lines wait for a deal.") in page.get_by_test_id("empty").inner_text()
    bctx.close()
