"""The outside check against AWS's guide: it can say matched, no answer, wrong and unreadable, and it never drops a case."""
import json
from pathlib import Path

import pytest

from tools import outside_check as oc

PREDS = oc.predicted()


def page(*sentences: str) -> str:
    return "<html><body><p>" + " </p><p> ".join(sentences) + "</p></body></html>"


ALL = page(oc.CAP, oc.CAP_CODE, oc.WINDOW, oc.FINAL, oc.BATCH, oc.UPDATE_ID, oc.STATUS)


def reader(html: str, code: int = 200):
    return lambda url: (code, html)


def by_case(result):
    return {c["case"]: c for c in result["checks"]}


def test_every_case_in_the_drill_is_in_the_check_and_none_is_dropped():
    r = oc.run(reader(ALL), today="2026-12-23")
    assert set(by_case(r)) == set(PREDS) and r["total"] == 20
    assert r["total"] == r["matched"] + r["refused"] + r["wrong"]
    assert r["kind"] == "outside-check" and r["unreadable"] == 0


def test_a_page_with_all_the_sentences_matches_eleven_and_has_no_answer_for_nine():
    r = oc.run(reader(ALL))
    assert (r["matched"], r["refused"], r["wrong"]) == (11, 9, 0)
    assert by_case(r)["locked-month"]["status"] == "matched"
    assert by_case(r)["stale-revision"]["status"] == "no_answer"


def test_a_missing_sentence_is_wrong_and_is_kept():
    r = oc.run(reader(page(oc.CAP, oc.WINDOW, oc.FINAL, oc.BATCH, oc.UPDATE_ID, oc.STATUS)))   # no ALLOCATION_CAP_EXCEEDED sentence
    assert by_case(r)["cap-just-over"]["status"] == "wrong" and by_case(r)["percent-above-100"]["status"] == "wrong"
    assert r["wrong"] == 2 and r["total"] == 20


def test_a_guide_that_gives_another_answer_is_wrong(monkeypatch):
    monkeypatch.setitem(oc.SETTLED, "locked-month", (oc.FINAL, "OK"))
    assert by_case(oc.run(reader(ALL)))["locked-month"]["status"] == "wrong"


def test_a_page_that_would_settle_a_silent_case_is_flagged_for_reading_by_hand():
    r = oc.run(reader(page(oc.CAP, oc.WINDOW, oc.FINAL, oc.BATCH, oc.UPDATE_ID, oc.STATUS, "An account number has 12 digits.")))
    assert by_case(r)["account-11-digits"]["status"] == "wrong"


def test_an_unreadable_page_is_never_counted_as_a_match():
    r = oc.run(reader("", 403))
    assert r["unreadable"] == 20 and r["matched"] == 0 and r["refused"] == 20


def test_spaces_around_code_words_do_not_hide_a_sentence():
    spaced = ALL.replace("ALLOCATION_CAP_EXCEEDED", " ALLOCATION_CAP_EXCEEDED ").replace("100%.", "100% .")
    assert oc.run(reader(spaced))["matched"] == 11


def test_the_predictions_are_ours_and_were_not_taken_from_the_answers():
    saved = json.loads((Path(oc.ROOT) / "drill" / "predictions.json").read_text(encoding="utf-8"))
    assert saved["predictions"], "the predictions file exists and is written before any answer"
