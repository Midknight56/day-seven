"""The film plan, as plain data and small checks. No browser and no ffmpeg in this file.

The captions (docs/film/day-seven.srt) are the voice script. The shot list (docs/film/shots.json) ties each caption
to a screen, an action and the data it needs. The tests in tests/unit/test_film_plan.py read both through this file.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The steps the recorder knows. See "steps_legend" in shots.json.
STEPS = {"goto", "goto_abs", "click", "fill", "choose", "select", "hold", "skip_start", "skip_end", "expect", "move", "quote", "mask", "terminal", "real_terminal", "hook"}
LABEL_WORDS = r"\b(sandbox|demo|demos|sample|samples|invented|test|tests|tested|testing|fictional|simulated|fake|mock|stand.?in|made.?up|placeholder)\b"
NOT_REAL = r"\b(invented|made.?up|fictional|synthetic|fake|dummy|mock|placeholder|imaginary|example data|sample data)\b"  # as in film_check.py
PLACEHOLDERS = {"{TOTAL}": "20", "{OUTSIDE}": "11 agree with the guide. 9 are not in it. None is wrong."}


class NotChecked(Exception):
    """The numbers in the captions come only from a finished outside check, read from AWS's guide."""


@dataclass(frozen=True)
class Cue:
    n: int
    start: float
    end: float
    text: str


def secs(s) -> float:
    n = 0.0
    for part in str(s).replace(",", ".").split(":"):
        n = n * 60 + float(part)
    return n


def parse_srt(text: str) -> list[Cue]:
    cues = []
    for block in re.split(r"\r?\n\r?\n", text.strip()):
        lines = [x for x in block.splitlines() if x.strip()]
        if len(lines) < 3:
            continue
        m = re.match(r"([\d:,]+)\s*-->\s*([\d:,]+)", lines[1])
        cues.append(Cue(int(lines[0]), secs(m.group(1)), secs(m.group(2)), " ".join(lines[2:]).strip()))
    return cues


def words_per_second(cue: Cue) -> float:
    spoken = cue.text
    for p, sample in PLACEHOLDERS.items():
        spoken = spoken.replace(p, sample)
    return len(spoken.split()) / (cue.end - cue.start)


def banned(cues: list[Cue]) -> list[str]:
    out = []
    for c in cues:
        for m in re.finditer(LABEL_WORDS, c.text, re.I):
            out.append(f"cue {c.n}: label word {m.group(0)!r}")
        if re.search(r"\s[-\u2013\u2014]+\s|[\u2013\u2014]", c.text):
            out.append(f"cue {c.n}: a dash between words")
    return out


def load_raw(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_shots(path) -> list[dict]:
    return load_raw(path)["shots"]


def shot_spans(cues: list[Cue], shots: list[dict]) -> list[tuple[float, float]]:
    by = {c.n: c for c in cues}
    return [(by[s["cues"][0]].start, by[s["cues"][1]].end) for s in shots]


# Seconds that one action takes on screen (pointer travel plus the action itself). The recorder measures the real time.
COST = {"goto": 0.6, "goto_abs": 1.0, "click": 1.3, "choose": 1.4, "select": 0.8, "move": 0.9, "quote": 1.5, "mask": 0.0, "expect": 0.0, "hook": 0.0}


def estimate(shot: dict) -> float:
    total, skipping = 0.0, False
    for st in shot["steps"]:
        do = st["do"]
        if do == "skip_start":
            skipping = True
        elif do == "skip_end":
            skipping = False
        elif skipping:
            continue
        elif do == "hold":
            total += st["s"]
        elif do == "fill":
            total += 0.6 + 0.05 * len(st["text"])
        elif do == "terminal":
            total += 1.0 + 0.04 * len(st["cmd"])
        elif do == "real_terminal":
            total += 1.0 + 0.04 * len(st["cmd"]) + 0.08 * st.get("lines", 12)
        else:
            total += COST[do]
    return total


def outside_line(results: dict) -> str:
    wrong = results["wrong"]
    tail = "None is wrong." if wrong == 0 else (f"{wrong} is wrong." if wrong == 1 else f"{wrong} are wrong.")
    return f"{results['matched']} agree with the guide. {results['refused']} are not in it. {tail}"


def fill_numbers(srt: str, results: dict) -> str:
    """Put the numbers into the captions. They come only from drill/outside-check.json, and only when it is whole."""
    r = results
    if r.get("kind") != "outside-check":
        raise NotChecked("this is not an outside check file. Run `python tools/outside_check.py` first.")
    if r.get("unreadable"):
        raise NotChecked(f"{r['unreadable']} guide pages could not be read, so the count is not true.")
    if r["total"] != r["matched"] + r["refused"] + r["wrong"] or r["matched"] < 1:
        raise NotChecked("the counts do not add up, or nothing matched.")
    return srt.replace("{TOTAL}", str(r["total"])).replace("{OUTSIDE}", outside_line(r))


def norm(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"['\u2019]", "", s.lower())).split()


def contains(words: list[str], phrase: list[str]) -> bool:
    return any(words[i:i + len(phrase)] == phrase for i in range(len(words) - len(phrase) + 1))


def ease(t: float) -> float:
    """Smoother step: slow at both ends. Used for the pointer and the zoom."""
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)


def zoom_box(w: int, h: int, scale: float, cx: float, cy: float) -> tuple[int, int]:
    """Top left corner of the window that is zoomed to, kept inside the picture."""
    cw, ch = w / scale, h / scale
    return int(min(max(cx - cw / 2, 0), w - cw)), int(min(max(cy - ch / 2, 0), h - ch))


def zoom_window(w: int, h: int, scale: float, cx: float, cy: float, start: float, dur: float, t: float) -> tuple[int, int]:
    """The same maths as zoom_filter, in Python: the top left of the crop window, in the scaled picture, at time t."""
    e = ease((t - start) / dur)
    z = 1 + (scale - 1) * e
    sw, sh = int(w * z / 2) * 2, int(h * z / 2) * 2
    vx = (w / 2 + (cx - w / 2) * e) * z - w / 2
    vy = (h / 2 + (cy - h / 2) * e) * z - h / 2
    return int(min(max(vx, 0), sw - w)), int(min(max(vy, 0), sh - h))


def zoom_filter(w: int, h: int, scale: float, cx: float, cy: float, start: float, dur: float) -> str:
    """One eased zoom in an ffmpeg filter. The zoom holds to the end of the shot. Time t is the time in the shot.

    The crop limit is worked out from the zoom, never from iw or ih: ffmpeg reads those once, at the first frame.
    """
    p = f"clip((t-{start:.3f})/{dur:.3f}\\,0\\,1)"
    e = f"({p}*{p}*{p}*({p}*({p}*6-15)+10))"
    z = f"(1+({scale}-1)*{e})"
    sw, sh = f"(trunc({w}*{z}/2)*2)", f"(trunc({h}*{z}/2)*2)"
    vx = f"(({w}/2+({cx:.1f}-{w}/2)*{e})*{z}-{w}/2)"
    vy = f"(({h}/2+({cy:.1f}-{h}/2)*{e})*{z}-{h}/2)"
    return (f"scale=w='{sw}':h='{sh}':eval=frame:flags=bicubic,"
            f"crop={w}:{h}:x='clip({vx}\\,0\\,{sw}-{w})':y='clip({vy}\\,0\\,{sh}-{h})'")


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def shotlist_md(cues: list[Cue], shots: list[dict], raw: dict) -> str:
    """The shot list as a file a person reads. The test keeps this file equal to what this function makes."""
    def clock(x: float) -> str:
        return f"{int(x // 60)}:{x % 60:04.1f}"
    by = {c.n: c for c in cues}
    spans = shot_spans(cues, shots)
    out = ["# Day Seven film: shot list", "",
           "Made by `python tools/film/plan.py shotlist`. Do not edit by hand: edit `docs/film/shots.json` and `docs/film/day-seven.srt`.", "",
           f"Length {clock(cues[-1].end)}. {len(cues)} caption lines, {len(shots)} shots. 1920 x 1080. Showcase switch on. "
           "Only our own screens and AWS's own page. Account numbers show the last 4 digits only.", "",
           "What a flag means:", ""]
    out += [f"- **{k}**: {v}" for k, v in raw["waits_legend"].items()]
    out += ["", "| Shot | Time | Captions | Waits on |", "| --- | --- | --- | --- |"]
    for s, (a, b) in zip(shots, spans):
        out.append(f"| {s['id']} {s['title']} | {clock(a)} to {clock(b)} | {s['cues'][0]} to {s['cues'][1]} | {', '.join(s['waits'])} |")
    out.append("")
    for s, (a, b) in zip(shots, spans):
        out += [f"## {s['id']} {s['title']} ({clock(a)} to {clock(b)})", "", f"**Waits on:** {', '.join(s['waits'])}", "",
                "**Captions:**", ""]
        out += [f"> {by[n].start:6.1f} s  {by[n].text}" for n in range(s["cues"][0], s["cues"][1] + 1)]
        out += ["", f"**Screen:** {s['screen']}", "", f"**Action:** {s['action']}", "", f"**Data it needs:** {s['data']}", ""]
        z = s.get("zoom")
        out += [f"**Zoom:** one, to {z['scale']} times, from {z['start']} s, over {z['dur']} s." if z else "**Zoom:** none. The whole screen stays.", ""]
    return "\n".join(out).rstrip() + "\n"


def srt_to_ass(cues: list[Cue], w: int, h: int, font: str = "Source Sans 3", size: int = 46) -> str:
    """The captions as an ASS script at the picture size, so the style is in picture pixels."""
    def t(x: float) -> str:
        cs = round(x * 100)
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
            "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Default,{font},{size},&H00FFFFFF,&H00FFFFFF,&H30231A12,&H30231A12,-1,0,0,0,100,100,0,0,3,14,0,2,260,260,52,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    return head + "".join(f"Dialogue: 0,{t(c.start)},{t(c.end)},Default,,0,0,0,,{c.text}\n" for c in cues)


COVER_ENV = "DAYSEVEN_COVER_NAMES"


def cover_names(root: Path | None = None) -> list[str]:
    """The names the film covers with an ink bar. They are not kept in the repo: the variable DAYSEVEN_COVER_NAMES (names
    separated by commas) wins; else the lines of the file .cover-names in the repo folder (git ignores it). Default: nothing."""
    import os
    raw = os.environ.get(COVER_ENV, "")
    if raw.strip():
        return [n.strip() for n in raw.split(",") if n.strip()]
    path = (root or ROOT) / ".cover-names"
    if path.is_file():
        return [n.strip() for n in path.read_text(encoding="utf-8").splitlines() if n.strip()]
    return []


def resolve_mask(step: dict, root: Path | None = None) -> list[str]:
    """The names to cover for one shot step: the shot list says "cover_names" (read from the variable or the file) or lists none."""
    mask = step.get("mask", [])
    return cover_names(root) if mask == "cover_names" else list(mask)


BAR = '<span style="background:#F3ECD9;color:#F3ECD9;border-radius:3px">{}</span>'


def mask_html(line: str, words: list[str]) -> str:
    """One line of terminal output as safe html, with each masked name (and a trailing Entertainment, Ltd or Inc) under an ink bar."""
    import html
    safe = html.escape(line, quote=False)
    if not words:
        return safe
    pattern = re.compile(r"\b\w*(?:" + "|".join(re.escape(w) for w in words) + r")\w*(?:\s+Entertainment)?(?:\s+Ltd\.?)?(?:\s+Inc\.?)?", re.I)
    return pattern.sub(lambda m: BAR.format("&#9608;" * max(5, len(m.group(0)) // 2)), safe)


def strip_tags(markup: str) -> str:
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def leaks(text: str, words: list[str]) -> bool:
    return any(w.lower() in text.lower() for w in words)


def clip_lines(text: str, n: int) -> str:
    """The first n lines of a long output, then a line holding only an ellipsis. A short output is shown whole."""
    lines = text.splitlines()
    return text if len(lines) <= n else "\n".join(lines[:n] + ["\u2026"])


def problems(raw: dict, cues: list[Cue]) -> list[str]:
    """What is wrong with the captions and the shot list, in plain lines. An empty list means the plan is sound."""
    out = banned(cues)
    shots = raw["shots"]
    if [n for s in shots for n in range(s["cues"][0], s["cues"][1] + 1)] != [c.n for c in cues]:
        out.append("the shots do not cover the captions in order")
    out += [f"cue {c.n}: {words_per_second(c):.2f} words a second" for c in cues if words_per_second(c) > 2.7]
    if cues[-1].end > 170:
        out.append(f"the film is {cues[-1].end:.0f} s, aim for 170 s or less")
    return out


def main(argv=None) -> int:
    """python tools/film/plan.py check | shotlist | captions --out FILE"""
    import argparse
    import sys
    root = Path(__file__).resolve().parents[2]
    film = root / "docs" / "film"
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("cmd", choices=("check", "shotlist", "captions"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    raw = load_raw(film / "shots.json")
    srt = (film / raw["captions"]).read_text(encoding="utf-8")
    cues = parse_srt(srt)
    if a.cmd == "check":
        found = problems(raw, cues)
        print("\n".join(found) or f"OK: {len(cues)} captions, {len(raw['shots'])} shots, {cues[-1].end:.1f} s")
        return 1 if found else 0
    if a.cmd == "shotlist":
        (film / "SHOTLIST.md").write_text(shotlist_md(cues, raw["shots"], raw), encoding="utf-8", newline="\n")
        print(film / "SHOTLIST.md")
        return 0
    results = json.loads((root / "drill" / "outside-check.json").read_text(encoding="utf-8"))
    try:
        Path(a.out).write_text(fill_numbers(srt, results), encoding="utf-8", newline="\n")
    except NotChecked as exc:
        print(f"BLOCKED: {exc}")
        return 2
    print(a.out)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
