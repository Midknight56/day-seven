"""The close page says how many checks ran and how many found something, and its usage column adds up to its total."""
import re
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from pathlib import Path

from day_seven import demo, precheck
from day_seven.web.app import create_app

HERE = Path(__file__).resolve().parents[2]
DEC = "2026-12"
PORT = 8766


def page(world, scenario):
    demo.seed_scenario(world, scenario)
    client = TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")
    return client.get(f"/close/{DEC}").text


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_there_are_eleven_kinds_of_check():
    assert len(precheck.CODES) == 11


def test_a_close_with_one_finding_says_eleven_ran_and_one_found_something(world):
    html = page(world, "cap")
    assert 'data-testid="checks-summary"' in html
    assert "11 checks ran. 1 found something." in plain(html)


def test_a_close_with_no_finding_says_eleven_ran_and_none_found_anything(world):
    html = page(world, "day5")
    assert "11 checks ran. None found anything." in plain(html)
    assert 'data-testid="no-findings"' in html
    assert "No findings." not in plain(html)      # it said the same thing twice
    assert 'data-testid="checks-summary"' not in html


def test_a_close_that_was_never_checked_does_not_say_checks_ran(world):
    html = page(world, "built")
    assert "checks ran" not in plain(html)
    assert 'data-testid="not-checked"' in html


@pytest.mark.parametrize("scenario", ["day5", "cap", "filed", "sealed"])
def test_the_usage_column_adds_up_to_the_total(world, scenario):
    html = page(world, scenario)
    cells = re.findall(r'data-label="Usage USD" class="num">([\d,]+\.\d\d)</td>', html)
    total = re.search(r'data-testid="total-usage">([\d,]+\.\d\d)<', html).group(1)
    assert len(cells) == 6, cells          # five customers and the row for use that belongs to no deal
    assert sum(Decimal(c.replace(",", "")) for c in cells) == Decimal(total.replace(",", ""))
    assert "1,480.40" in cells


def test_the_row_for_use_with_no_deal_says_it_is_not_filed(world):
    html = page(world, "day5")
    row = re.search(r'<tr[^>]*data-testid="row-no-deal".*?</tr>', html, flags=re.S).group(0)
    text = plain(row)
    assert "Usage with no deal" in text and "Shared costs, or a customer with no deal. No share is filed for it." in text
    assert "not filed" in text and "1,480.40" in text


def test_a_close_with_no_rows_has_no_such_row(world):
    html = page(world, "empty")
    assert 'data-testid="row-no-deal"' not in html


def test_the_approval_boxes_are_off_when_approve_is_off_and_on_when_it_is_on(world):
    blocked = page(world, "cap")
    assert re.search(r'data-testid="approver"[^>]*\bdisabled\b', blocked)
    assert re.search(r'data-testid="confirm-month"[^>]*\bdisabled\b', blocked)
    open_ = page(world, "day5")
    assert not re.search(r'data-testid="approver"[^>]*\bdisabled\b', open_)
    assert not re.search(r'data-testid="confirm-month"[^>]*\bdisabled\b', open_)


def test_a_box_that_is_off_looks_off():
    css = (HERE / "src/day_seven/web/static/app.css").read_text(encoding="utf-8")
    for kind in (r"input\[type=text\]:disabled", r"select:disabled"):
        rule = re.search(kind + r"[^{]*\{([^}]*)\}", css)
        assert rule, f"no style for an off box: {kind}"
        assert "--off-bg" in rule.group(1) and "--off-text" in rule.group(1)


def test_the_receipt_says_what_the_row_count_of_the_evidence_counts(world):
    demo.seed_scenario(world, "filed")
    client = TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")
    text = plain(client.get(f"/receipt/{DEC}").text)
    assert "6 usage lines in the file" in text           # five customers and the shared use; the table above lists the 5 filed shares
    assert "6 rows" not in text


def test_the_drill_page_says_in_the_row_when_day_seven_stops_a_case_before_it_sends(world, tmp_path):
    from day_seven import drill
    drill.run(tmp_path)
    client = TestClient(create_app(world, port=PORT, drill_results=tmp_path / "results.json"), base_url=f"http://127.0.0.1:{PORT}")
    html = client.get("/drill").text
    stopped = plain(re.search(r'<tr[^>]*data-testid="case-duplicate-key".*?</tr>', html, flags=re.S).group(0))
    assert "In normal use Day Seven stops it first (DUPLICATE_KEY)" in stopped
    normal = plain(re.search(r'<tr[^>]*data-testid="case-normal-five-customers".*?</tr>', html, flags=re.S).group(0))
    assert "In normal use" not in normal


def test_free_text_reaches_the_close_page_masked(world):
    """A note of the close, a note on a row, a refusal text and a finding never show a 12 digit number."""
    demo.seed_scenario(world, "day5")
    row = world.db.rows(DEC)[1]
    world.db.update_row(DEC, row.key, manual=1, manual_note="Asked by phone about 210987654321", error_code="X", error_message="Account 210987654321 refused")
    world.db.upsert_close(DEC, note="Built from the file of account 123456789012")
    world.db.replace_findings(DEC, [precheck_finding("CAP", "Check 345678901234 before filing")])
    client = TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")
    html = client.get(f"/close/{DEC}").text
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", html)
    assert "2109" in html and "4321" in html                     # masked, not dropped


def precheck_finding(code, message):
    from day_seven.models import Finding
    return Finding(code, message)
