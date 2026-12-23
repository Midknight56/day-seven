"""The try-it folder: a recorded walk that opens from its own files, with no network and no dead link."""
import re
from pathlib import Path

import pytest

from tools import build_try_it as T


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    out = tmp_path_factory.mktemp("try") / "try-it"
    T.build(out)
    return out


def pages(folder):
    return sorted(folder.glob("*.html"))


def test_the_walk_has_nine_steps_and_two_side_pages(folder):
    names = {p.name for p in pages(folder)}
    assert names == {"index.html", "about.html", "drill.html", *(f"step-{n}.html" for n in range(2, 10))}
    assert (folder / "assets" / "app.css").is_file() and (folder / "assets" / "walk.js").is_file()
    assert len(list((folder / "assets" / "fonts").glob("*.woff2"))) == 2


def test_every_link_and_form_points_at_a_saved_page_with_a_relative_path(folder):
    for page in pages(folder):
        html = page.read_text(encoding="utf-8")
        for attr, url in re.findall(r'\b(href|src|action)="([^"]*)"', html):
            assert not url.startswith(("/", "http:", "https:", "//")), (page.name, url)
            target = url.split("#")[0].split("?")[0]
            if target:
                assert (folder / target).is_file(), (page.name, url)
        assert 'method="post"' not in html and "/static/" not in html


def test_no_file_holds_a_web_address_a_local_path_or_a_real_looking_account_number(folder):
    for f in folder.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".css", ".js"):
            text = re.sub(r'xmlns="http://www\.w3\.org/2000/svg"', "", f.read_text(encoding="utf-8"))   # a name for the drawing format, not an address
            assert "http://" not in text and "https://" not in text, f.name
            assert not re.search(r"(?i)C:[\\/]+Users", text), f.name
            assert not re.search(r"(?<![\d•])\d{12}(?!\d)", text), f.name


def test_the_walk_bar_chains_the_steps_in_order(folder):
    for n in range(1, 10):
        name = "index.html" if n == 1 else f"step-{n}.html"
        html = (folder / name).read_text(encoding="utf-8")
        assert f"Step {n} of 9." in html
        nxt = "step-%d.html" % (n + 1) if n < 9 else "index.html"
        assert f'data-testid="walk-next"' in html and f'href="{nxt}"' in html
        if n > 1:
            back = "index.html" if n == 2 else f"step-{n - 1}.html"
            assert f'href="{back}" data-testid="walk-back"' in html


def test_each_step_keeps_one_control_of_the_app_on_and_switches_the_rest_off(folder):
    primary = {1: "build-button", 2: "check-button", 3: "check-button", 4: "send-button", 5: "approve-button"}
    for n, tid in primary.items():
        html = (folder / ("index.html" if n == 1 else f"step-{n}.html")).read_text(encoding="utf-8")
        button = re.search(r'<button[^>]*data-testid="%s"[^>]*>' % tid, html).group(0)
        assert " disabled" not in button, (n, tid)
        assert 'method="get"' in html
        nxt = "step-%d.html" % (n + 1)
        assert f'action="{nxt}"' in html, (n, nxt)
    # the approval card is filled in for the walk
    five = (folder / "step-5.html").read_text(encoding="utf-8")
    assert 'value="Pat Owner"' in five and 'value="2026-12"' in five
    # the send back form is not part of the walk
    sendback = re.search(r'<button[^>]*data-testid="sendback-button"[^>]*>', five).group(0)
    assert " disabled" in sendback


def test_the_about_page_says_in_plain_words_what_this_is(folder):
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (folder / "about.html").read_text(encoding="utf-8")))
    for phrase in ("recorded walk", "not the running app", "The customer names on these pages are invented", "in the repository",
                   "Nothing on this page leaves your computer"):
        assert phrase in text, phrase


def test_the_walk_style_uses_only_the_named_values_of_the_app(folder):
    css = (folder / "assets" / "app.css").read_text(encoding="utf-8")
    walk = css[css.index("/* the recorded walk bar"):]
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(|hsl", walk)
    assert 'url("fonts/' in css and "/static/" not in css


def test_the_pages_are_the_apps_own_states(folder):
    assert "Sheet built" in (folder / "step-2.html").read_text(encoding="utf-8")
    assert "CAP" in (folder / "step-3.html").read_text(encoding="utf-8")
    assert "Waiting for approval" in (folder / "step-5.html").read_text(encoding="utf-8")
    assert "FILED" in (folder / "step-6.html").read_text(encoding="utf-8")
    assert "SEALED" in (folder / "step-8.html").read_text(encoding="utf-8")
    assert "stamp-2026-12" in (folder / "step-9.html").read_text(encoding="utf-8")


def test_an_unknown_link_is_refused_and_not_left_dead():
    with pytest.raises(ValueError):
        T.links('<a href="/somewhere-else">x</a>', 1)


LABEL_WORDS = re.compile(r"stand.?in|simulat|synthetic|sample|fake|mock|dummy|pretend|fiction|scripted|for this (demo|film)|test (money|card|data)|placeholder", re.I)


def test_no_page_carries_a_label_word_and_only_about_names_the_sandbox_or_invented_names(folder):
    for page in pages(folder):
        text = re.sub(r"<[^>]+>", " ", page.read_text(encoding="utf-8"))
        assert not LABEL_WORDS.search(text), (page.name, LABEL_WORDS.search(text).group(0))
        if page.name != "about.html":
            assert not re.search(r"sandbox|invented", text, re.I), page.name
