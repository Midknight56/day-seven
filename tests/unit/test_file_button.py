"""A button files the shares after the approval, so no command line is needed."""
import re

import pytest
from fastapi.testclient import TestClient

from day_seven import close, demo
from day_seven.web.app import create_app

DEC = "2026-12"
PORT = 8766
ORIGIN = {"Origin": f"http://127.0.0.1:{PORT}"}


def client(world):
    return TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def approved(world):
    demo.seed_scenario(world, "day5")
    close.approve(world, DEC, "Pat Owner", DEC)
    assert world.db.get_close(DEC)["state"] == "approved"
    return client(world)


def test_the_button_shows_only_for_an_approved_close(world):
    c = approved(world)
    html = c.get(f"/close/{DEC}").text
    assert 'data-testid="file-button"' in html and "File the shares" in html
    assert "Filing. AWS takes up to 250 shares in one batch." in text(html)
    for scenario in ("built", "day5", "cap", "filed", "sealed", "missed"):
        fresh = demo.build_world(world.settings.data_dir.parent / scenario, world.now)
        demo.seed_scenario(fresh, scenario)
        assert 'data-testid="file-button"' not in client(fresh).get(f"/close/{DEC}").text, scenario


def test_the_button_files_the_shares_and_the_page_shows_the_seal_and_the_receipt_link(world):
    c = approved(world)
    reply = c.post(f"/close/{DEC}/file", headers=ORIGIN, follow_redirects=False)
    assert reply.status_code == 303
    assert world.db.get_close(DEC)["state"] == "filed"
    html = c.get(f"/close/{DEC}").text
    assert 'data-testid="receipt-link"' in html and "FILED" in html
    assert 'data-testid="file-button"' not in html


@pytest.mark.parametrize("scenario", ["built", "day5", "cap", "filed", "sealed", "missed"])
def test_the_route_is_refused_in_every_state_but_approved(world, scenario):
    demo.seed_scenario(world, scenario)
    before = len(world.db.tasks(DEC))
    reply = client(world).post(f"/close/{DEC}/file", headers=ORIGIN)
    assert reply.status_code == 400
    assert "Filing needs a close that a person approved" in text(reply.text)
    assert len(world.db.tasks(DEC)) == before


def test_a_second_press_files_nothing_more(world):
    c = approved(world)
    assert c.post(f"/close/{DEC}/file", headers=ORIGIN, follow_redirects=False).status_code == 303
    tasks = len(world.db.tasks(DEC))
    again = c.post(f"/close/{DEC}/file", headers=ORIGIN)
    assert again.status_code == 400
    assert len(world.db.tasks(DEC)) == tasks == 1


def test_the_route_wants_the_same_origin(world):
    c = approved(world)
    assert c.post(f"/close/{DEC}/file").status_code == 403
    assert c.post(f"/close/{DEC}/file", headers={"Origin": "http://evil.example"}).status_code == 403
    assert world.db.get_close(DEC)["state"] == "approved"


def test_an_unknown_month_is_not_found(world):
    assert client(world).post("/close/2020-01/file", headers=ORIGIN).status_code == 404


def test_a_close_that_needs_repair_says_which_rows_aws_refused_and_why_and_the_next_step(world):
    demo.seed_scenario(world, "day5")
    row = world.db.rows(DEC)[0]
    world.db.update_row(DEC, row.key, status="failed", error_code="ALLOCATION_CAP_EXCEEDED",
                        error_message="The total is over 100 percent for account 123456789012.")
    world.db.upsert_close(DEC, state="needs_repair")
    html = client(world).get(f"/close/{DEC}").text
    assert 'data-testid="repair"' in html
    body = text(html)
    assert "Harbour Loom Textiles" in body and "ALLOCATION_CAP_EXCEEDED" in body and "over 100 percent" in body
    assert "build the close again" in body.lower()
    assert not re.search(r"(?<!\d)\d{12}(?!\d)", html)            # the account number in AWS's own words is masked
    assert 'data-testid="file-button"' not in html
