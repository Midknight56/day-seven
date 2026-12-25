"""Four app texts a new reader could not follow (25 Dec 2026): each says what is true of the page and names the real control."""
import re

from fastapi.testclient import TestClient

from day_seven import demo, drill
from day_seven.web.app import create_app

PORT = 8766


def page(world, path, **kw):
    return TestClient(create_app(world, port=PORT, **kw), base_url=f"http://127.0.0.1:{PORT}").get(path).text


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_agent_card_says_the_numbers_never_come_from_the_agent(world):
    demo.seed_scenario(world, "day5")
    text = plain(page(world, "/close/2026-12"))
    assert "Day Seven's own numbers never come from the agent." in text
    assert "Our own numbers come from the API." not in text


def test_the_drill_page_says_where_the_cases_ran_and_who_said_what(world, tmp_path):
    drill.run(tmp_path)
    html = page(world, "/drill", drill_results=tmp_path / "results.json")
    text = plain(html)
    assert "These cases ran on our stand in for AWS, not on AWS." in text
    assert "The stand in said" in text and "AWS side said" not in text
    assert "Run on the kit stand in" not in text


def test_a_case_that_day_seven_stops_says_in_normal_use_and_not_not_sent(world, tmp_path):
    drill.run(tmp_path)
    html = page(world, "/drill", drill_results=tmp_path / "results.json")
    stopped = plain(re.search(r'<tr[^>]*data-testid="case-duplicate-key".*?</tr>', html, flags=re.S).group(0))
    assert "In normal use Day Seven stops it first (DUPLICATE_KEY)." in stopped
    assert "Not sent" not in plain(html)


def test_a_blocked_close_names_the_real_controls_in_both_cards(world):
    demo.seed_scenario(world, "cap")
    html = page(world, "/close/2026-12")
    for testid in ("next-help", "blocked"):
        card = plain(re.search(rf'data-testid="{testid}"[^>]*>(.*?)</p>', html, flags=re.S).group(1))
        assert "workbook" in card and "usage file" in card and "check again" in card, (testid, card)
        assert "Fix it, build again" not in card and "Fix the finding, build again" not in card
    assert "dayseven " not in plain(html)             # a page shows no command line
