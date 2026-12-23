"""The small parts of the look that can say something false: the seal words, the time rule, the money format, the showcase switch."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from day_seven import demo
from day_seven.web.app import create_app, lock_info, money, month_name, seal_for

PORT = 8766


def at(day, hour=9, month=1, year=2027):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


@pytest.mark.parametrize("state", ["open", "sheet_built", "checked", "awaiting_approval", "approved", "filing", "needs_repair"])
def test_before_filing_the_seal_never_says_sealed_or_filed(state):
    seal = seal_for(state, locked=False)
    assert seal["kind"] == "open" and seal["main"] == "DAY 7" and "OPEN" in seal["small"]
    assert "SEAL" not in seal["main"] + seal["small"] and "FILED" not in seal["main"] + seal["small"]


def test_filed_before_the_lock_says_filed_not_sealed():
    seal = seal_for("filed", locked=False)
    assert (seal["kind"], seal["main"]) == ("filed", "FILED")


def test_sealed_only_after_the_lock_has_passed_and_tick_ran():
    assert seal_for("sealed", locked=True)["main"] == "SEALED"
    assert seal_for("missed", locked=True)["main"] == "MISSED"


def test_a_month_past_the_lock_that_tick_has_not_seen_says_locked_not_open():
    seal = seal_for("awaiting_approval", locked=True)
    assert seal["main"] == "LOCKED" and "OPEN" not in seal["small"]


def test_time_rule_progress_is_the_share_of_the_seven_days_gone():
    assert lock_info("2026-12", at(1, 0))["progress"] == 0
    assert lock_info("2026-12", at(5, 9))["progress"] == pytest.approx(4.375 / 7, abs=0.001)
    assert lock_info("2026-12", at(8, 0))["progress"] == 1
    assert lock_info("2026-12", datetime(2026, 12, 20, tzinfo=timezone.utc))["progress"] == 0     # before day 1
    assert lock_info("2026-12", at(20))["progress"] == 1                                            # long after the lock


@pytest.mark.parametrize("raw,shown", [("12840.55", "12,840.55"), ("30002.00", "30,002.00"), ("960.20", "960.20"), ("1000000", "1,000,000.00"),
                                       ("0", "0.00"), ("-1234.5", "-1,234.50"), (None, ""), ("", "")])
def test_money_has_thousands_commas_and_two_decimals(raw, shown):
    assert money(raw) == shown


def test_month_name():
    assert month_name("2026-12") == "December 2026"


def test_showcase_world_has_no_fictional_tag_and_the_normal_world_keeps_it(now, tmp_path):
    plain = demo.build_world(tmp_path / "a", now)
    shown = demo.build_world(tmp_path / "b", now, showcase=True)
    names = lambda c: [r["Customer"]["Account"]["CompanyName"] for r in c.fake.opportunities.values()]
    assert all("(fictional)" in n for n in names(plain))
    assert names(shown) and not any("fictional" in n.lower() for n in names(shown))


def test_showcase_close_rows_and_usage_have_no_tag(now, tmp_path):
    ctx = demo.build_world(tmp_path, now, showcase=True)
    demo.seed_scenario(ctx, "day5")
    assert [r.customer_name for r in ctx.db.rows("2026-12")][0] == "Harbour Loom Textiles"
    assert not any("fictional" in (u["customer_name"] or "").lower() for u in ctx.db.usage_rows("2026-12"))


def test_the_switch_can_come_from_the_environment(now, tmp_path, monkeypatch):
    monkeypatch.setenv("DAYSEVEN_SHOWCASE", "1")
    ctx = demo.build_world(tmp_path, now)
    assert not any("fictional" in r["Customer"]["Account"]["CompanyName"] for r in ctx.fake.opportunities.values())


def test_pages_in_showcase_carry_no_label_but_link_to_the_about_page(now, tmp_path):
    ctx = demo.build_world(tmp_path, now, showcase=True)
    demo.seed_scenario(ctx, "filed")
    c = TestClient(create_app(ctx, port=PORT, showcase=True), base_url=f"http://127.0.0.1:{PORT}")
    for path in ("/", "/close/2026-12", "/receipt/2026-12", "/drill", "/about", "/close/2030-01"):
        text = c.get(path).text
        assert "fictional" not in text.lower() and "demo" not in text.lower(), path
        assert "invented" not in text.replace("Customer names", "") or path == "/about", path       # no label on a work page
        assert 'href="/about"' in text and 'data-testid="about-link"' in text, path


def test_about_page_says_what_the_app_is_the_catalog_and_that_names_are_invented_in_showcase(now, tmp_path):
    ctx = demo.build_world(tmp_path, now, showcase=True)
    c = TestClient(create_app(ctx, port=PORT, showcase=True), base_url=f"http://127.0.0.1:{PORT}")
    r = c.get("/about")
    assert r.status_code == 200
    text = r.text
    assert "closes the monthly AWS revenue split" in text
    assert "Sandbox catalog" in text
    assert "The customer names on these pages are invented." in text


def test_about_page_without_the_switch_does_not_claim_the_names_are_invented(now, tmp_path):
    ctx = demo.build_world(tmp_path, now)
    c = TestClient(create_app(ctx, port=PORT, showcase=False), base_url=f"http://127.0.0.1:{PORT}")
    r = c.get("/about")
    assert r.status_code == 200 and "Sandbox catalog" in r.text
    assert "are invented" not in r.text
    assert "Customer names come from your own deals and usage file." in r.text
    assert 'data-testid="about-link"' in c.get("/").text
