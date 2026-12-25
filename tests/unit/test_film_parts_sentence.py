"""The About page and the README say the same thing about the parts of the film that are real, and the number matches the list."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SENTENCE = ("Four parts of the film are real. They are AWS's own blog post and AWS's Partner Central guide page, shown as they are on AWS's site, "
            "one real draft deal of the AWS agent, from our run on the Sandbox on 25 December 2026 (its request and its answer are played back word for word "
            "in the app's own card), and the outside check, run on the day against AWS's guide.")


def flat(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


def test_the_about_page_and_the_readme_hold_the_same_sentence():
    about = flat((ROOT / "src" / "day_seven" / "web" / "templates" / "about.html").read_text(encoding="utf-8"))
    readme = flat((ROOT / "README.md").read_text(encoding="utf-8"))
    assert SENTENCE in about
    assert SENTENCE in readme


def test_the_number_of_parts_matches_the_parts_it_lists():
    number = {"Four": 4, "Five": 5}[SENTENCE.split()[0]]
    listed = SENTENCE.split("They are ")[1]
    # blog post, guide page, draft deal, outside check: four kinds, whatever the commas do
    kinds = ["blog post", "guide page", "real draft deal", "outside check"]
    assert number == len(kinds) == sum(k in listed for k in kinds)
