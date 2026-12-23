"""The honest note that lives outside the film: which parts of the film run on real data and which do not, and why."""
import re

from fastapi.testclient import TestClient

from day_seven.web.app import create_app

PORT = 8766


def about(world):
    client = TestClient(create_app(world, port=PORT), base_url=f"http://127.0.0.1:{PORT}")
    return client.get("/about").text


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_about_page_says_what_runs_on_real_data_in_the_film(world):
    page = text(about(world))
    assert "What runs on real data in the film" in page
    for real in ("AWS's own blog post", "AWS's Partner Central guide", "the AWS agent", "the outside check"):
        assert real in page, real


def test_it_gives_the_reason_in_aws_own_words_that_anyone_can_reproduce(world):
    page = text(about(world))
    assert "S-1234567" in page and "added to the opportunity is not Valid" in page
    assert "The opportunity must be in the Launched stage." in page
    assert "Committed and Launched need a valid solution" in page


def test_it_tells_the_agent_answer_was_recorded_earlier_the_same_day_and_a_name_is_covered(world):
    page = text(about(world))
    assert "recorded earlier the same day" in page and "covered" in page


def test_it_never_mentions_a_support_case_or_a_label_word_or_a_dash_between_words(world):
    page = text(about(world)).lower()
    for bad in ("support case", "ticket", "our case"):
        assert bad not in page, bad
    assert not re.search(r"\s[-\u2013\u2014]\s|[\u2013\u2014]", page)
