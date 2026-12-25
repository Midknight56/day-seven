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
            if page.name == "about.html" and url == T.REPO_URL:      # the one address in the walk: the code
                continue
            assert not url.startswith(("/", "http:", "https:", "//")), (page.name, url)
            target = url.split("#")[0].split("?")[0]
            if target:
                assert (folder / target).is_file(), (page.name, url)
        assert 'method="post"' not in html and "/static/" not in html


def test_no_file_holds_a_web_address_a_local_path_or_a_real_looking_account_number(folder):
    for f in folder.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".css", ".js"):
            text = re.sub(r'xmlns="http://www\.w3\.org/2000/svg"', "", f.read_text(encoding="utf-8"))   # a name for the drawing format, not an address
            if f.name == "about.html":
                text = text.replace(T.REPO_URL, "")
            assert "http://" not in text and "https://" not in text, f.name
            assert not re.search(r"(?i)C:[\\/]+Users", text), f.name
            assert not re.search(r"(?<![\d•])\d{12}(?!\d)", text), f.name


def test_the_walk_bar_chains_the_steps_in_order(folder):
    for n in range(1, 10):
        name = "index.html" if n == 1 else f"step-{n}.html"
        html = (folder / name).read_text(encoding="utf-8")
        assert f"Step {n} of 9." in html
        nxt = "step-%d.html" % (n + 1) if n < 9 else "index.html"
        if n == 5:      # this step waits for a person: no Next, a link to the approval, and the approval goes to step 6
            assert 'data-testid="walk-go"' in html and 'action="step-6.html"' in html
        else:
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
    # the approval card is NOT filled in: a person types the name and the month
    five = (folder / "step-5.html").read_text(encoding="utf-8")
    assert 'value="Pat Owner"' not in five and 'value="2026-12" data-testid="confirm-month"' not in five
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



def plain(folder, name):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (folder / name).read_text(encoding="utf-8")))


def test_one_clock_day_5_until_the_month_is_filed_then_the_lock(folder):
    for name in ["index.html"] + [f"step-{n}.html" for n in range(2, 7)]:
        hours = re.findall(r"(\d+) hours to the lock", plain(folder, name))
        assert hours == ["63"], (name, hours)
    assert "Approved by Pat Owner at 2027-01-05 09:00 UTC" in plain(folder, "step-6.html")
    assert "63 hours before the lock" in plain(folder, "step-7.html")
    for name in ("step-8.html", "step-9.html"):
        assert "hours to the lock" not in plain(folder, name)
    assert "Locked" in plain(folder, "step-8.html")


def test_no_page_offers_a_file_box_that_ignores_the_file(folder):
    for page in pages(folder):
        assert 'type="file"' not in page.read_text(encoding="utf-8"), page.name
    one = (folder / "index.html").read_text(encoding="utf-8")
    assert "Chosen: usage-2026-12.csv" in plain(folder, "index.html")
    box = re.search(r'<input[^>]*data-testid="build-file"[^>]*>', one).group(0)
    assert " disabled" in box and 'value="usage-2026-12.csv"' in box


def test_the_boxes_that_are_off_on_step_3_are_off(folder):
    html = (folder / "step-3.html").read_text(encoding="utf-8")
    for tid in ("approver", "confirm-month"):
        box = re.search(r'<input[^>]*data-testid="%s"[^>]*>' % tid, html).group(0)
        assert " disabled" in box, tid
    css = (folder / "assets" / "app.css").read_text(encoding="utf-8")
    assert re.search(r"input\[type=text\]:disabled", css)


def test_the_about_page_links_the_repository(folder):
    html = (folder / "about.html").read_text(encoding="utf-8")
    assert f'<a href="{T.REPO_URL}"' in html
    for page in pages(folder):
        if page.name != "about.html":
            assert T.REPO_URL not in page.read_text(encoding="utf-8"), page.name


def test_step_5_waits_for_a_person_it_has_no_next_and_one_link_to_the_approval(folder):
    html = (folder / "step-5.html").read_text(encoding="utf-8")
    assert 'data-testid="walk-next"' not in html
    assert re.search(r'<a[^>]*href="#approve-h"[^>]*data-testid="walk-go"[^>]*>Go to the approval</a>', html)
    assert "This step waits for a person. Type your name and the month 2026-12, then press Approve." in plain(folder, "step-5.html")
    assert 'id="approve-h"' in html                                                    # the place the link jumps to, on a phone as well
    # the other steps keep their Next
    for n in (1, 2, 3, 4, 6, 7, 8):
        name = "index.html" if n == 1 else f"step-{n}.html"
        assert 'data-testid="walk-next"' in (folder / name).read_text(encoding="utf-8"), name


def test_both_approval_boxes_start_empty_and_the_page_checks_them_with_the_apps_own_words(folder):
    html = (folder / "step-5.html").read_text(encoding="utf-8")
    for tid in ("approver", "confirm-month"):
        box = re.search(r'<input[^>]*data-testid="%s"[^>]*>' % tid, html).group(0)
        assert "value=" not in box and "required" not in box, (tid, box)
    assert 'placeholder="Your name"' in html and 'placeholder="2026-12"' in html
    assert re.search(r'<form[^>]*data-walk-approve="2026-12"', html)
    js = (folder / "assets" / "walk.js").read_text(encoding="utf-8")
    assert "Say who approves. The name cannot be empty." in js and "To approve, type the month exactly: " in js


def test_the_name_that_was_typed_is_put_on_the_pages_after_the_approval(folder):
    for name in ("step-6.html", "step-7.html", "step-8.html"):
        html = (folder / name).read_text(encoding="utf-8")
        assert "data-walk-name" in html, name
        assert "Approved by" in plain(folder, name) or name == "step-8.html"
    js = (folder / "assets" / "walk.js").read_text(encoding="utf-8")
    assert "textContent" in js and "innerHTML" not in js.replace("// innerHTML is never used", "")      # the name is put in as text, never as markup
