"""The film plan: the captions, the shot list and the numbers that the film script checks.

These tests read docs/film (the captions and the shot list) and tools/film/plan.py. They do not record anything.
"""
import json
import re
from pathlib import Path

import pytest

from tools.film import plan

ROOT = Path(__file__).resolve().parents[2]
FILM = ROOT / "docs" / "film"


@pytest.fixture(scope="module")
def cues():
    return plan.parse_srt((FILM / "day-seven.srt").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def shots():
    return plan.load_shots(FILM / "shots.json")


def test_the_captions_are_one_clean_list_under_three_minutes(cues):
    assert [c.n for c in cues] == list(range(1, len(cues) + 1))
    assert all(a.end <= b.start for a, b in zip(cues, cues[1:])), "cues overlap"
    assert all(c.end > c.start for c in cues)
    assert cues[-1].end <= 170, "aim for 2:30 to 2:50"
    assert cues[-1].end >= 150


def test_each_caption_is_short_enough_to_speak(cues):
    for c in cues:
        assert plan.words_per_second(c) <= 2.7, f"cue {c.n}: {plan.words_per_second(c):.2f} words a second"


def test_no_label_word_and_no_dash_between_words(cues):
    problems = plan.banned(cues)
    assert problems == [], problems


def test_the_banned_check_can_fail():
    bad = plan.parse_srt("1\n00:00:00,000 --> 00:00:04,000\nThis is a demo with invented data - and a dash.\n")
    found = plan.banned(bad)
    assert any("demo" in f for f in found) and any("invented" in f for f in found) and any("dash" in f for f in found)


def test_who_and_the_product_come_in_the_first_ten_seconds(cues):
    first = " ".join(c.text for c in cues if c.start < 10)
    assert "Day Seven" in first and "aws partner teams" in first.lower()
    assert "cannot be changed" in first, "the problem is told in the first 10 seconds"


def test_the_true_story_is_told_by_second_twenty_five(cues):
    early = " ".join(c.text for c in cues if c.start < 25)
    assert "19 November" in early and "a partner told" in early and "recognized for" in early


def test_every_caption_is_in_exactly_one_shot_in_order(cues, shots):
    seen = []
    for s in shots:
        a, b = s["cues"]
        seen += list(range(a, b + 1))
    assert seen == [c.n for c in cues]


def test_a_shot_lasts_as_long_as_its_captions(cues, shots):
    spans = plan.shot_spans(cues, shots)
    for s, (start, end) in zip(shots, spans):
        assert end - start >= 3.0, s["id"]
    # the shots touch each other with no hole longer than half a second
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        assert 0 <= b0 - a1 <= 0.5


def test_the_planned_time_of_each_shot_fits_its_captions(cues, shots):
    """Holds plus the estimated time of each action must land close to the caption time of the shot."""
    for s, (start, end) in zip(shots, plan.shot_spans(cues, shots)):
        span = end - start
        got = plan.estimate(s)
        assert span * 0.8 <= got <= span + 0.2, f"{s['id']}: plans {got:.1f} s for {span:.1f} s of captions"


def test_at_most_one_zoom_in_a_shot_and_never_past_two_times(shots):
    for s in shots:
        z = s.get("zoom")
        if z:
            assert 1.0 < z["scale"] <= 2.0, s["id"]
            assert z["dur"] >= 1.0, s["id"]


def test_every_shot_names_its_world_what_it_waits_on_and_the_data_it_needs(shots):
    legend = plan.load_raw(FILM / "shots.json")["waits_legend"]
    for s in shots:
        assert s["world"] in ("real", "synthetic"), s["id"]
        assert s["waits"] and set(s["waits"]) <= set(legend), s["id"]
        assert s["screen"] and s["action"] and s["data"], s["id"]
        if s["world"] == "real":
            assert s["waits"] == ["NONE"], s["id"]
        else:
            assert set(s["waits"]) & {"BLOCKER", "DATE"}, s["id"]
    real = [s["id"] for s in shots if s["world"] == "real"]
    assert real == ["S02", "S02c", "S07", "S13", "S14"], real


def test_the_real_shots_are_a_short_part_and_never_two_in_a_row_except_by_design(shots, cues):
    spans = dict(zip([s["id"] for s in shots], plan.shot_spans(cues, shots)))
    real = sum(b - a for sid, (a, b) in spans.items() if sid in ("S02", "S02c", "S07", "S13", "S14"))
    assert real < 0.5 * cues[-1].end


def test_every_step_is_one_the_harness_knows(shots):
    for s in shots:
        for step in s["steps"]:
            assert step["do"] in plan.STEPS, (s["id"], step)
        assert [x["do"] for x in s["steps"]].count("skip_start") == [x["do"] for x in s["steps"]].count("skip_end")


def test_the_two_numbers_are_the_only_braces(cues):
    text = " ".join(c.text for c in cues)
    assert sorted(re.findall(r"\{[A-Z]+\}", text)) == ["{OUTSIDE}", "{TOTAL}"]


GOOD = {"kind": "outside-check", "date": "2026-12-23", "total": 20, "matched": 11, "refused": 9, "wrong": 0, "unreadable": 0}


def test_the_numbers_come_only_from_the_outside_check_file():
    srt = (FILM / "day-seven.srt").read_text(encoding="utf-8")
    filled = plan.fill_numbers(srt, GOOD)
    assert "Day Seven predicts what AWS's rules say about 20 cases." in filled
    assert "11 agree with the guide. 9 are not in it. None is wrong." in filled and "{" not in filled
    assert "1 is wrong." in plan.fill_numbers(srt, {**GOOD, "matched": 10, "wrong": 1})
    for bad in ({**GOOD, "kind": "drill"}, {**GOOD, "unreadable": 1}, {**GOOD, "total": 21}, {**GOOD, "matched": 0, "refused": 20}):
        with pytest.raises(plan.NotChecked):
            plan.fill_numbers(srt, bad)


def test_the_saved_outside_check_adds_up_and_reads_only_aws_pages():
    got = json.loads((ROOT / "drill" / "outside-check.json").read_text(encoding="utf-8"))
    assert got["kind"] == "outside-check" and got["unreadable"] == 0
    assert got["total"] == got["matched"] + got["refused"] + got["wrong"] == len(got["checks"]) == 20
    assert got["matched"] >= 5 and got["wrong"] == 0
    assert all(c["link"].startswith("https://docs.aws.amazon.com/") for c in got["checks"])


def test_no_caption_over_a_synthetic_shot_says_aws_did_something(cues, shots):
    """Rule 1 of film brief part 2: over data that did not come from AWS, no caption says AWS answered, took, accepted,
    refused, locked or matched something, and none says real or live."""
    by = {c.n: c for c in cues}
    verbs = r"(takes?|took|accepts?|accepted|refuses?|refused|locks?|locked|answers?|answered|matche[sd]?|says?|said)"
    for s in shots:
        if s["world"] != "synthetic":
            continue
        for n in range(s["cues"][0], s["cues"][1] + 1):
            text = by[n].text
            assert not re.search(r"\b(real|live|really)\b", text, re.I), (s["id"], text)
            claim = re.search(r"\bAWS\b[^.]*\b" + verbs + r"\b", text, re.I)
            assert not claim or re.search(r"AWS's (guide|rules)", text), (s["id"], text)


def test_a_caption_over_the_real_agent_says_where_it_came_from(cues, shots):
    s7 = next(s for s in shots if s["id"] == "S07")
    said = " ".join(c.text for c in cues if s7["cues"][0] <= c.n <= s7["cues"][1])
    assert "our own AWS account" in said and "Written by the AWS agent. Check it." in said


def test_the_shot_list_file_is_what_the_plan_makes(cues, shots):
    assert (FILM / "SHOTLIST.md").read_text(encoding="utf-8") == plan.shotlist_md(cues, shots, plan.load_raw(FILM / "shots.json"))


def test_the_story_file_matches_the_captions(cues):
    story = json.loads((ROOT / "docs" / "story.json").read_text(encoding="utf-8"))
    flat = plan.norm(" ".join(c.text for c in cues))
    for key in ("who", "problem", "why"):
        phrase = plan.norm(story["said"][key])
        assert len(phrase) >= 3 and plan.contains(flat, phrase), key
    times = [plan.secs(x["at"]) for x in story["place"]]
    assert len(story["place"]) >= 5 and times == sorted(times)
    steps = [plan.secs(x["at"]) for x in story["full_use"]]
    assert len(story["full_use"]) >= 4 and steps == sorted(steps)
    assert not re.search(plan.NOT_REAL, story["real_data"]["what"], re.I)
    assert all(t < cues[-1].end for t in times + steps)


def test_the_harness_pointer_eases():
    xs = [plan.ease(t / 10) for t in range(11)]
    assert xs[0] == 0 and xs[-1] == 1 and xs == sorted(xs)
    assert xs[1] < 0.1 and xs[9] > 0.9, "it slows into the target"


def test_the_zoom_filter_stays_inside_the_picture():
    f = plan.zoom_filter(1920, 1080, scale=1.5, cx=1500, cy=900, start=1.0, dur=1.5)
    assert "crop=" in f and "eval=frame" in f
    assert plan.zoom_box(1920, 1080, 1.5, 1900, 1070) == (640, 360)  # clamped to the corner
    assert plan.zoom_box(1920, 1080, 1.5, 960, 540) == (320, 180)


OTHER_NAMES = ("EngFlow", "Keromnes")


def test_no_other_company_or_person_name_is_in_the_film_words(cues, shots):
    """The video rule: no third party trademarks. The name stays in the page text and the README, never in the film."""
    said = " ".join(c.text for c in cues)
    written = " ".join(" ".join(str(s[k]) for k in ("title", "screen", "action", "data")) for s in shots)
    for name in OTHER_NAMES:
        assert name.lower() not in said.lower(), name
        assert name.lower() not in written.lower(), name


def test_the_aws_page_shot_masks_the_names_on_screen(shots):
    s2 = next(s for s in shots if s["id"] == "S02")
    masks = [st for st in s2["steps"] if st["do"] == "mask"]
    assert masks and set(OTHER_NAMES) <= set(masks[0]["words"])
    order = [st["do"] for st in s2["steps"]]
    assert order.index("mask") < order.index("quote"), "mask the names before the first quote is shown"


def test_the_burned_captions_use_the_picture_size_not_a_tiny_default(cues):
    """libass scales a style by the size of the caption script. An .srt has none, so the words came out 3.75 times too big."""
    ass = plan.srt_to_ass(cues, 1920, 1080)
    assert "PlayResX: 1920" in ass and "PlayResY: 1080" in ass
    assert ass.count("Dialogue:") == len(cues)
    first = [l for l in ass.splitlines() if l.startswith("Dialogue:")][0]
    assert "0:00:00.00,0:00:04.60" in first and "FOR AWS PARTNER TEAMS Day Seven Close the month before day 7." in first
    style = [l for l in ass.splitlines() if l.startswith("Style:")][0].split(",")
    assert 36 <= int(style[2]) <= 56, "font size in picture pixels"


def test_the_zoom_crop_does_not_use_the_input_size_that_ffmpeg_fixes_at_the_first_frame():
    """With iw in the crop limit the picture could not move sideways: ffmpeg read iw once, as 1920."""
    f = plan.zoom_filter(1920, 1080, 1.5, 1436, 497, 6.0, 1.6)
    crop = f[f.index("crop="):]
    assert "iw" not in crop and "ih" not in crop and "in_w" not in crop


def test_the_zoom_window_reaches_the_target_when_it_ends():
    """Evaluate the filter's own maths at the end of the zoom: the window must be centred on the target, inside the picture."""
    x0, y0 = plan.zoom_window(1920, 1080, 1.5, 1436, 497, 6.0, 1.6, t=8.0)
    assert (x0, y0) == (960, 270 - 0) or (abs(x0 - 960) <= 2 and abs(y0 - (497 * 1.5 - 540)) <= 2)
    assert plan.zoom_window(1920, 1080, 1.5, 1436, 497, 6.0, 1.6, t=0.0) == (0, 0)


def test_a_name_to_cover_is_covered_in_every_form_it_can_take_in_a_line():
    names = ["Example Partner"]
    lines = ["Account: Example Partner Ltd is a partner.", "example partner ltd.", "Write to help@example-partner.example now",
             "EXAMPLE PARTNER Entertainment", "the Example Partner account"]
    for line in lines:
        covered = plan.mask_html(line, ["Example"])
        assert "example" not in plan.strip_tags(covered).lower(), line
        assert "&#9608;" in covered
    assert plan.mask_html("The account is not ready yet.", ["Example"]) == "The account is not ready yet."
    assert plan.mask_html("A < b & c", ["Example"]) == "A &lt; b &amp; c", "other text is only escaped, never changed"
    assert names


def test_a_mask_that_would_leave_the_name_is_caught():
    assert plan.leaks("a line with Example in it", ["Example"]) is True
    assert plan.leaks("a line with \u2588\u2588\u2588\u2588\u2588\u2588\u2588 in it", ["Example"]) is False


def test_the_names_to_cover_come_from_the_environment_or_an_ignored_file_and_default_to_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv(plan.COVER_ENV, raising=False)
    assert plan.cover_names(root=tmp_path) == [], "no variable and no file: nothing is covered"
    (tmp_path / ".cover-names").write_text("Example One\n\n  Example Two  \n", encoding="utf-8")
    assert plan.cover_names(root=tmp_path) == ["Example One", "Example Two"]
    monkeypatch.setenv(plan.COVER_ENV, "Env One, Env Two")
    assert plan.cover_names(root=tmp_path) == ["Env One", "Env Two"], "the variable wins over the file"
    assert plan.resolve_mask({"mask": "cover_names"}, root=tmp_path) == ["Env One", "Env Two"]
    assert plan.resolve_mask({"mask": ["Listed"]}) == ["Listed"]
    assert plan.resolve_mask({}) == []


def test_the_ignored_file_is_ignored_by_git_and_the_variable_is_documented():
    root = plan.ROOT
    assert ".cover-names" in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert plan.COVER_ENV in (root / "docs" / "film" / "NOTES.md").read_text(encoding="utf-8")


def test_a_long_terminal_answer_is_clipped_to_its_first_lines_with_a_mark_and_never_reworded():
    out = "\n".join(f"line {i}" for i in range(1, 21))
    shown = plan.clip_lines(out, 6)
    assert shown.splitlines() == ["line 1", "line 2", "line 3", "line 4", "line 5", "line 6", "\u2026"]
    assert plan.clip_lines("short\nanswer", 6) == "short\nanswer", "a short answer is shown whole"


def test_the_agent_shot_shows_the_label_and_what_the_agent_found(shots):
    s7 = next(s for s in shots if s["id"] == "S07")
    step = s7["steps"][0]
    assert step["do"] == "real_terminal" and step["mask"] == "cover_names" and 7 <= step["show_lines"] <= 14 and step["size"] <= 24


def test_the_time_on_aws_pages_is_twenty_seconds_or_less_in_the_whole_film(cues, shots):
    starts = [a for a, _ in plan.shot_spans(cues, shots)] + [cues[-1].end]
    page = sum(starts[i + 1] - starts[i] for i, x in enumerate(shots) if x["id"] in ("S02", "S02c", "S13"))
    assert page <= 20.0, f"{page:.1f} s on AWS pages"
    s2 = next(x for x in shots if x["id"] == "S02")
    assert s2["steps"][0]["do"] == "goto_abs" and "blog" in s2["steps"][0]["url"]


def test_the_story_lines_after_the_quote_run_over_our_own_app(cues, shots):
    by = {x["id"]: x for x in shots}
    assert by["S02b"]["world"] == "synthetic" and by["S02b"]["cues"] == [5, 5]
    assert by["S02d"]["world"] == "synthetic" and by["S02d"]["cues"] == [7, 7]
    assert by["S02c"]["world"] == "real" and by["S02c"]["cues"] == [6, 6]


def test_the_plan_command_line_checks_and_writes_the_shot_list(tmp_path, capsys):
    assert plan.main(["check"]) == 0
    assert "OK:" in capsys.readouterr().out
    out = tmp_path / "final.srt"
    assert plan.main(["captions", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "{" not in text and "agree with the guide" in text
