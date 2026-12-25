"""The close chip is a link on every page. Where the Build a close card is not on the page, it points to the card on the Months page."""
from pathlib import Path

import jinja2

TEMPLATES = Path(__file__).resolve().parents[2] / "src" / "day_seven" / "web" / "templates"


def render(**context):
    env = jinja2.Environment(loader=jinja2.DictLoader({
        "base.html": (TEMPLATES / "base.html").read_text(encoding="utf-8"),
        "page.html": '{% extends "base.html" %}{% block body %}x{% endblock %}'}), autoescape=True)
    env.filters["mask_text"] = lambda text: text
    context.setdefault("close_link", None)
    return env.get_template("page.html").render(error=None, nav="months", **context)


def test_off_the_months_page_the_chip_links_to_the_card_on_the_months_page():
    html = render(close_month="2026-12", build_here=False)
    assert 'href="/#build-h" data-testid="close-month"' in html and "<span class=\"close-chip\"" not in html


def test_on_the_months_page_the_chip_links_to_the_card_on_the_same_page():
    assert 'href="#build-h" data-testid="close-month"' in render(close_month="2026-12", build_here=True)


def test_a_close_that_exists_still_links_to_its_close_page():
    assert 'href="/close/2026-12" data-testid="close-month"' in render(close_month="2026-12", build_here=False, close_link="/close/2026-12")
