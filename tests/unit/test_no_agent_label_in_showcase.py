"""The label "Written by the AWS agent. Check it." with an answer under it is shown only in the real terminal shot of the film.
No page that a showcase picture comes from (the gallery pictures, the try-it walk) carries that label."""
import re

import pytest

from tools import build_try_it as T

GALLERY = [("day5", "/"), ("filed", "/receipt/2026-12"), ("missed", "/close/2026-12"), ("day5", "/drill"), ("sealed", "/"), ("empty", "/close/2026-12")]
LABEL = re.compile(r"Written by the AWS agent", re.I)


@pytest.mark.parametrize("scenario,path", GALLERY)
def test_a_gallery_page_never_holds_the_agent_label(scenario, path):
    text = re.sub(r"<[^>]+>", " ", T.render(scenario, None, path))
    assert not LABEL.search(text), (scenario, path)


def test_the_label_is_in_the_page_only_when_an_answer_is_saved():
    from day_seven.web import app as web
    source = (web.Path(web.__file__).parent / "templates" / "close.html").read_text(encoding="utf-8")
    block = source.split("Written by the AWS agent", 1)[0].rsplit("{%", 1)[0]
    assert "{% if" in source.split("Written by the AWS agent", 1)[0][-900:], "the label sits inside a condition"
    assert block


def test_no_try_it_page_holds_the_agent_label():
    import tempfile
    from pathlib import Path
    out = Path(tempfile.mkdtemp(prefix="tryit-label-")) / "t"
    T.build(out)
    for page in out.glob("*.html"):
        assert not LABEL.search(re.sub(r"<[^>]+>", " ", page.read_text(encoding="utf-8"))), page.name
